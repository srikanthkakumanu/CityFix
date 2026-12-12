"""Postgres + PostGIS adapters for the repository and refresh-token ports."""

import hashlib
import secrets
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from psycopg import errors as pg_errors
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from cityfix.application.errors import Conflict, NotAuthenticated
from cityfix.application.ports import Clock
from cityfix.domain.issue import Issue, Location, Status
from cityfix.domain.issue_type import IssueType
from cityfix.domain.retention import REFRESH_TOKEN_GRACE
from cityfix.domain.user import Role, User, Username

_ISSUE_COLS = """id, issue_type, description, ST_Y(location::geometry) AS lat,
    ST_X(location::geometry) AS lng, address, reported_at, reporter_id, reporter_contact,
    duplicates, status, resolved_at, escalated_at"""


def _issue(r: dict) -> Issue:
    return Issue(
        id=r["id"],
        issue_type=IssueType(r["issue_type"]),
        description=r["description"],
        location=Location(r["lat"], r["lng"]),
        reported_at=r["reported_at"],
        reporter_id=r["reporter_id"],
        reporter_contact=r["reporter_contact"],
        address=r["address"],
        duplicates=r["duplicates"],
        status=Status(r["status"]),
        resolved_at=r["resolved_at"],
        escalated_at=r["escalated_at"],
    )


class PostgresIssueRepository:
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def add(self, issue: Issue) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                """INSERT INTO issues (id, issue_type, description, location, address, reported_at,
                       reporter_id, reporter_contact, duplicates, status, resolved_at, escalated_at)
                   VALUES (%s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                       %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    issue.id,
                    issue.issue_type.value,
                    issue.description,
                    issue.location.longitude,
                    issue.location.latitude,
                    issue.address,
                    issue.reported_at,
                    issue.reporter_id,
                    issue.reporter_contact,
                    issue.duplicates,
                    issue.status.value,
                    issue.resolved_at,
                    issue.escalated_at,
                ),
            )

    def save(self, issue: Issue) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                """UPDATE issues SET description=%s, address=%s, reporter_contact=%s,
                       duplicates=%s, status=%s, resolved_at=%s, escalated_at=%s,
                       reporter_id=%s WHERE id=%s""",
                (
                    issue.description,
                    issue.address,
                    issue.reporter_contact,
                    issue.duplicates,
                    issue.status.value,
                    issue.resolved_at,
                    issue.escalated_at,
                    issue.reporter_id,
                    issue.id,
                ),
            )

    def _query(self, where: str = "", params: tuple = ()) -> list[Issue]:
        with self._pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(f"SELECT {_ISSUE_COLS} FROM issues {where} ORDER BY reported_at", params)
            return [_issue(r) for r in cur.fetchall()]

    def get(self, issue_id: UUID) -> Issue | None:
        found = self._query("WHERE id = %s", (issue_id,))
        return found[0] if found else None

    def list_all(self) -> list[Issue]:
        return self._query()

    def list_by_reporter(self, reporter_id: UUID) -> list[Issue]:
        return self._query("WHERE reporter_id = %s", (reporter_id,))

    def list_unresolved(self) -> list[Issue]:
        return self._query("WHERE status <> 'resolved'")

    def purge_contacts_resolved_before(self, cutoff: datetime) -> int:
        with self._pool.connection() as conn:
            cur = conn.execute(
                """UPDATE issues SET reporter_contact = NULL
                   WHERE reporter_contact IS NOT NULL AND resolved_at IS NOT NULL
                     AND resolved_at <= %s""",
                (cutoff,),
            )
            return cur.rowcount

    def detach_reporter(self, reporter_id: UUID) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                "UPDATE issues SET reporter_id = NULL WHERE reporter_id = %s", (reporter_id,)
            )


def _user(r: dict) -> User:
    return User(
        id=r["id"],
        username=Username(r["username"]),
        password_hash=r["password_hash"],
        role=Role(r["role"]),
        created_at=r["created_at"],
        must_change_password=r["must_change_password"],
        reset_at=r["reset_at"],
        last_login_at=r["last_login_at"],
    )


class PostgresUserRepository:
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def add(self, user: User) -> None:
        try:
            with self._pool.connection() as conn:
                conn.execute(
                    """INSERT INTO users (id, username, password_hash, role, created_at,
                           must_change_password, reset_at, last_login_at)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        user.id,
                        user.username.value,
                        user.password_hash,
                        user.role.value,
                        user.created_at,
                        user.must_change_password,
                        user.reset_at,
                        user.last_login_at,
                    ),
                )
        except pg_errors.UniqueViolation as exc:
            raise Conflict("username already taken") from exc

    def save(self, user: User) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                """UPDATE users SET password_hash=%s, role=%s, must_change_password=%s,
                       reset_at=%s, last_login_at=%s WHERE id=%s""",
                (
                    user.password_hash,
                    user.role.value,
                    user.must_change_password,
                    user.reset_at,
                    user.last_login_at,
                    user.id,
                ),
            )

    def _query(self, where: str = "", params: tuple = ()) -> list[User]:
        with self._pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(f"SELECT * FROM users {where}", params)
            return [_user(r) for r in cur.fetchall()]

    def get(self, user_id: UUID) -> User | None:
        found = self._query("WHERE id = %s", (user_id,))
        return found[0] if found else None

    def get_by_username(self, username: str) -> User | None:
        found = self._query("WHERE username = %s", (username,))
        return found[0] if found else None

    def list_all(self) -> list[User]:
        return self._query()

    def count_by_role(self, role: Role) -> int:
        with self._pool.connection() as conn:
            row = conn.execute(
                "SELECT count(*) FROM users WHERE role = %s", (role.value,)
            ).fetchone()
            return int(row[0])

    def list_inactive_since(self, cutoff: datetime) -> list[User]:
        return self._query("WHERE COALESCE(last_login_at, created_at) <= %s", (cutoff,))

    def delete(self, user_id: UUID) -> None:
        with self._pool.connection() as conn:
            conn.execute("DELETE FROM users WHERE id = %s", (user_id,))


def _digest(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


class PostgresRefreshTokenStore:
    """Random 256-bit tokens, stored only as SHA-256 digests (the tokens are high-entropy, so a
    fast digest is appropriate). Rotated on every use; reuse revokes the whole family."""

    def __init__(self, pool: ConnectionPool, clock: Clock, lifetime: timedelta) -> None:
        self._pool = pool
        self._clock = clock
        self._lifetime = lifetime

    def _insert(self, conn, user_id: UUID, family_id: UUID) -> str:
        raw = secrets.token_urlsafe(32)
        now = self._clock.now()
        conn.execute(
            """INSERT INTO refresh_tokens (id, family_id, user_id, token_hash, created_at, expires_at)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (uuid4(), family_id, user_id, _digest(raw), now, now + self._lifetime),
        )
        return raw

    def issue(self, user_id: UUID) -> str:
        with self._pool.connection() as conn:
            return self._insert(conn, user_id, uuid4())

    def rotate(self, raw: str) -> tuple[UUID, str]:
        now = self._clock.now()
        with self._pool.connection() as conn:
            row = conn.execute(
                """SELECT id, family_id, user_id, expires_at, rotated_at, revoked_at
                   FROM refresh_tokens WHERE token_hash = %s FOR UPDATE""",
                (_digest(raw),),
            ).fetchone()
            if row is None:
                raise NotAuthenticated("invalid token")
            _id, family_id, user_id, expires_at, rotated_at, revoked_at = row
            if rotated_at is not None:
                conn.execute(
                    "UPDATE refresh_tokens SET revoked_at = COALESCE(revoked_at, %s) WHERE family_id = %s",
                    (now, family_id),
                )
            elif revoked_at is not None or expires_at <= now:
                pass
            else:
                conn.execute("UPDATE refresh_tokens SET rotated_at = %s WHERE id = %s", (now, _id))
                return user_id, self._insert(conn, user_id, family_id)
        # The family revoke above is committed when the block exits, then the caller is refused.
        raise NotAuthenticated("invalid token")

    def revoke(self, raw: str) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                """UPDATE refresh_tokens SET revoked_at = COALESCE(revoked_at, %s)
                   WHERE family_id = (SELECT family_id FROM refresh_tokens WHERE token_hash = %s)""",
                (self._clock.now(), _digest(raw)),
            )

    def revoke_all(self, user_id: UUID) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                "UPDATE refresh_tokens SET revoked_at = COALESCE(revoked_at, %s) WHERE user_id = %s",
                (self._clock.now(), user_id),
            )

    def purge_dead(self, now: datetime) -> int:
        cutoff = now - REFRESH_TOKEN_GRACE
        with self._pool.connection() as conn:
            cur = conn.execute(
                "DELETE FROM refresh_tokens WHERE expires_at <= %s OR revoked_at <= %s",
                (cutoff, cutoff),
            )
            return cur.rowcount
