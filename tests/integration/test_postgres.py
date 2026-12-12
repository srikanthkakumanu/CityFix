"""Repositories and jobs against a real Postgres + PostGIS with the real migrations."""

import subprocess
import sys
from uuid import uuid4

import pytest
from conftest import SETTINGS, TEST_DB, Stack
from fakes import T0

from cityfix.application.actor import Actor
from cityfix.application.errors import Conflict, NotAuthenticated
from cityfix.domain.issue import Status
from cityfix.domain.issue_type import IssueType
from cityfix.domain.user import Role, User, Username
from cityfix.infrastructure.database import PostgresReadiness, create_pool, migrate


@pytest.fixture
def pg(request) -> Stack:
    return Stack("postgres", request)


def test_migrations_are_idempotent_and_postgis_is_installed(pool):
    assert migrate(pool) == []
    with pool.connection() as conn:
        assert conn.execute("SELECT PostGIS_Version()").fetchone()[0]
        tables = {
            r[0] for r in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'")
        }
    assert {"users", "issues", "refresh_tokens", "schema_migrations"} <= tables


def test_location_is_stored_as_a_geography_point_and_can_be_queried_spatially(pg):
    user = pg.auth.register("alice", "password-1")
    view = pg.issues.report(
        Actor(user.id, Role.RESIDENT), IssueType.POTHOLE, "hole", 40.7128, -74.006
    )
    with pg.pool.connection() as conn:
        kind, lng, lat = conn.execute(
            "SELECT GeometryType(location::geometry), ST_X(location::geometry), ST_Y(location::geometry)"
            " FROM issues WHERE id = %s",
            (view.issue.id,),
        ).fetchone()
        near = conn.execute(
            "SELECT count(*) FROM issues WHERE ST_DWithin(location, "
            "ST_SetSRID(ST_MakePoint(-74.0061, 40.7129), 4326)::geography, 50)"
        ).fetchone()[0]
        far = conn.execute(
            "SELECT count(*) FROM issues WHERE ST_DWithin(location, "
            "ST_SetSRID(ST_MakePoint(-73.0, 40.0), 4326)::geography, 50)"
        ).fetchone()[0]
    assert (kind, lng, lat) == ("POINT", -74.006, 40.7128)
    assert (near, far) == (1, 0)
    loaded = pg.issue_repo.get(view.issue.id)
    assert (loaded.location.latitude, loaded.location.longitude) == (40.7128, -74.006)


def test_issue_round_trip_keeps_every_field(pg):
    user = pg.auth.register("alice", "password-1")
    actor = Actor(user.id, Role.RESIDENT)
    view = pg.issues.report(actor, IssueType.DOWNED_TREE, "tree", 1.5, 2.5, "555-0100")
    pg.issues.add_duplicate(actor, view.issue.id)
    pg.issues.change_status(Actor(uuid4(), Role.CREW), view.issue.id, Status.IN_PROGRESS)
    got = pg.issue_repo.get(view.issue.id)
    assert got.issue_type is IssueType.DOWNED_TREE and got.duplicates == 1
    assert got.status is Status.IN_PROGRESS and got.reporter_contact == "555-0100"
    assert got.address == "12 Elm St" and got.reporter_id == user.id
    assert pg.issue_repo.get(uuid4()) is None


def test_ninety_day_contact_purge_runs_on_real_rows(pg):
    user = pg.auth.register("alice", "password-1")
    actor = Actor(user.id, Role.RESIDENT)
    resolved = pg.issues.report(actor, IssueType.POTHOLE, "a", 1, 1, "555-0100")
    still_open = pg.issues.report(actor, IssueType.POTHOLE, "b", 1, 1, "555-0101")
    pg.issues.change_status(Actor(uuid4(), Role.CREW), resolved.issue.id, Status.RESOLVED)

    pg.clock.advance(days=89)
    assert pg.retention.purge().contacts_purged == 0
    pg.clock.advance(days=1)
    assert pg.retention.purge().contacts_purged == 1
    assert pg.issue_repo.get(resolved.issue.id).reporter_contact is None
    assert pg.issue_repo.get(still_open.issue.id).reporter_contact == "555-0101"
    assert "purge.completed" in pg.events.names()


def test_inactive_account_deletion_keeps_reports_and_removes_the_author(pg):
    user = pg.auth.register("alice", "password-1")
    view = pg.issues.report(Actor(user.id, Role.RESIDENT), IssueType.GRAFFITI, "g", 1, 1)
    pg.clock.advance(days=731)
    assert pg.retention.purge().accounts_deleted == 1
    assert pg.user_repo.get(user.id) is None
    assert pg.issue_repo.get(view.issue.id).reporter_id is None


def test_username_is_unique(pg):
    pg.auth.register("alice", "password-1")
    dup = User(uuid4(), Username("alice"), "h", Role.RESIDENT, T0)
    with pytest.raises(Conflict):
        pg.user_repo.add(dup)


def test_only_a_hash_is_stored_never_the_plaintext(pg):
    pg.auth.register("alice", "password-1")
    pg.auth.login("alice", "password-1")
    with pg.pool.connection() as conn:
        (stored,) = conn.execute("SELECT password_hash FROM users").fetchone()
        dump = str(conn.execute("SELECT * FROM users").fetchall())
    assert stored.startswith("$argon2id$") and "password-1" not in dump


def test_refresh_tokens_are_stored_as_digests_and_rotate(pg):
    user = pg.auth.register("alice", "password-1")
    raw = pg.refresh.issue(user.id)
    with pg.pool.connection() as conn:
        rows = conn.execute("SELECT token_hash FROM refresh_tokens").fetchall()
    assert len(rows) == 1 and rows[0][0] != raw and raw not in str(rows)
    uid, newer = pg.refresh.rotate(raw)
    assert uid == user.id and newer != raw
    with pytest.raises(NotAuthenticated):  # reuse
        pg.refresh.rotate(raw)
    with pytest.raises(NotAuthenticated):  # the family was revoked by the reuse
        pg.refresh.rotate(newer)


def test_refresh_token_expiry_and_purge(pg):
    user = pg.auth.register("alice", "password-1")
    raw = pg.refresh.issue(user.id)
    pg.clock.advance(days=7, seconds=1)
    with pytest.raises(NotAuthenticated):
        pg.refresh.rotate(raw)
    pg.clock.advance(days=7)
    assert pg.refresh.purge_dead(pg.clock.now()) == 1


def test_revoke_all_kills_every_family_of_a_user(pg):
    user = pg.auth.register("alice", "password-1")
    a, b = pg.refresh.issue(user.id), pg.refresh.issue(user.id)
    pg.refresh.revoke_all(user.id)
    for raw in (a, b):
        with pytest.raises(NotAuthenticated):
            pg.refresh.rotate(raw)


def test_deleting_a_user_cascades_to_their_tokens(pg):
    user = pg.auth.register("alice", "password-1")
    pg.refresh.issue(user.id)
    pg.user_repo.delete(user.id)
    with pg.pool.connection() as conn:
        assert conn.execute("SELECT count(*) FROM refresh_tokens").fetchone()[0] == 0


def test_readiness_is_not_ready_when_postgres_is_down():
    class Dead:
        def connection(self, timeout=None):
            raise ConnectionError("down")

    assert PostgresReadiness(Dead()).ready() is False


def test_readiness_is_ready_with_a_live_database(pool):
    assert PostgresReadiness(pool).ready() is True


def test_jobs_cli_runs_the_purge_against_the_database(pool, clean_pool):
    env = {
        "DATABASE_URL": TEST_DB,
        "JWT_SIGNING_KEY": SETTINGS.jwt_signing_key,
        "PATH": "/usr/bin:/bin",
    }
    ok = subprocess.run(
        [sys.executable, "-m", "cityfix.interface.jobs", "purge"],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert ok.returncode == 0, ok.stderr
    assert '"event": "purge.completed"' in ok.stdout
    usage = subprocess.run(
        [sys.executable, "-m", "cityfix.interface.jobs", "bogus"],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert usage.returncode == 2


def test_create_pool_fails_fast_when_the_database_is_unreachable():
    with pytest.raises(Exception):  # noqa: B017 - any connection error is the point
        create_pool("postgresql://postgres@localhost:1/none", min_size=1, max_size=1, timeout=1)
