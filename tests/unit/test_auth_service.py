from uuid import uuid4

import pytest
from fakes import FakeClock, FakeEvents, FakeHasher, FakeTokens

from cityfix.application.actor import Actor
from cityfix.application.auth import AuthService
from cityfix.application.errors import (
    Conflict,
    Forbidden,
    NotAuthenticated,
    NotFound,
    PasswordChangeRequired,
)
from cityfix.domain.errors import ValidationError
from cityfix.domain.user import MUST_CHANGE_LIMIT, STANDARD_RESET_PASSWORD, Permission, Role
from cityfix.infrastructure.memory import InMemoryRefreshTokenStore, InMemoryUserRepository


class Env:
    def __init__(self) -> None:
        self.clock = FakeClock()
        self.events = FakeEvents()
        self.users = InMemoryUserRepository()
        self.refresh = InMemoryRefreshTokenStore(self.clock)
        self.tokens = FakeTokens(self.clock)
        self.svc = AuthService(
            self.users, FakeHasher(), self.tokens, self.refresh, self.clock, self.events
        )

    def admin(self) -> Actor:
        user = self.svc.create_first_admin("root.admin", "correct-horse-1")
        return Actor(user.id, Role.ADMIN)

    def resident(self, name="alice", password="password-1"):
        return self.svc.register(name, password)


@pytest.fixture
def env() -> Env:
    return Env()


# --- sign up -----------------------------------------------------------------------------------


def test_signup_creates_a_resident(env):
    assert env.resident().role is Role.RESIDENT


def test_signup_rejects_duplicate_username(env):
    env.resident()
    with pytest.raises(Conflict):
        env.resident()


def test_signup_rejects_short_password_at_the_boundary(env):
    with pytest.raises(ValidationError):
        env.svc.register("bob.smith", "a" * 7)
    assert env.svc.register("bob.smith", "a" * 8)


@pytest.mark.parametrize("role", ["crew", "admin", "superuser", ""])
def test_signup_asking_for_a_privileged_or_undefined_role_is_rejected_and_audited(env, role):
    with pytest.raises(Forbidden):
        env.svc.register("mallory", "password-1", requested_role=role)
    assert env.users.get_by_username("mallory") is None
    assert "auth.signup_rejected_role" in env.events.names()


def test_signup_naming_resident_is_fine(env):
    assert env.svc.register("carol", "password-1", requested_role="resident").role is Role.RESIDENT


def test_standard_reset_value_is_not_accepted_at_signup(env):
    with pytest.raises(ValidationError):
        env.svc.register("dave", STANDARD_RESET_PASSWORD)


# --- first admin and role management -----------------------------------------------------------


def test_first_admin_is_created_once(env):
    assert env.svc.create_first_admin("root.admin", "correct-horse-1") is not None
    assert env.svc.create_first_admin("other.admin", "correct-horse-2") is None


def test_only_an_admin_can_create_crew_or_assign_roles(env):
    admin = env.admin()
    resident = env.resident()
    crew = env.svc.create_user(admin, "crew.one", "password-1", Role.CREW)
    assert crew.role is Role.CREW
    with pytest.raises(Forbidden):
        env.svc.create_user(Actor(resident.id, Role.RESIDENT), "x.y.z", "password-1", Role.CREW)
    with pytest.raises(Forbidden):
        env.svc.assign_role(Actor(crew.id, Role.CREW), resident.id, Role.ADMIN)
    assert env.svc.assign_role(admin, resident.id, Role.CREW).role is Role.CREW
    assert "auth.role_changed" in env.events.names()


def test_role_change_revokes_sessions(env):
    admin = env.admin()
    env.resident()
    session = env.svc.login("alice", "password-1")
    env.svc.assign_role(admin, session.user_id, Role.CREW)
    with pytest.raises(NotAuthenticated):
        env.svc.refresh(session.refresh_token)


def test_last_admin_cannot_be_demoted(env):
    admin = env.admin()
    with pytest.raises(Conflict):
        env.svc.assign_role(admin, admin.user_id, Role.RESIDENT)


def test_assign_role_to_unknown_user(env):
    with pytest.raises(NotFound):
        env.svc.assign_role(env.admin(), uuid4(), Role.CREW)


# --- login and logout --------------------------------------------------------------------------


def test_login_success_and_wrong_password_and_unknown_user_look_the_same(env):
    env.resident()
    assert env.svc.login("alice", "password-1").refresh_token
    with pytest.raises(NotAuthenticated) as wrong:
        env.svc.login("alice", "nope-nope-1")
    with pytest.raises(NotAuthenticated) as unknown:
        env.svc.login("ghost", "nope-nope-1")
    assert str(wrong.value) == str(unknown.value)
    assert env.events.names().count("auth.login_failed") == 2


def test_login_is_case_insensitive_on_username(env):
    env.resident()
    assert env.svc.login(" ALICE ", "password-1")


def test_logout_revokes_the_refresh_token(env):
    env.resident()
    session = env.svc.login("alice", "password-1")
    env.svc.logout(session.refresh_token)
    with pytest.raises(NotAuthenticated):
        env.svc.refresh(session.refresh_token)


def test_logout_without_a_token_is_fine(env):
    env.svc.logout(None)


def test_refresh_rotates_and_reuse_revokes_the_family(env):
    env.resident()
    first = env.svc.login("alice", "password-1")
    second = env.svc.refresh(first.refresh_token)
    assert second.refresh_token != first.refresh_token
    with pytest.raises(NotAuthenticated):  # the old token was used again
        env.svc.refresh(first.refresh_token)
    with pytest.raises(NotAuthenticated):  # so the family, including the newest token, is dead
        env.svc.refresh(second.refresh_token)


def test_unknown_refresh_token_is_rejected(env):
    with pytest.raises(NotAuthenticated):
        env.svc.refresh("not-a-token")


# --- authenticate ------------------------------------------------------------------------------


def test_authenticate_uses_current_role_not_the_token_role(env):
    admin = env.admin()
    env.resident()
    session = env.svc.login("alice", "password-1")
    env.svc.assign_role(admin, session.user_id, Role.CREW)
    assert env.svc.authenticate(session.access_token).role is Role.CREW


def test_authenticate_rejects_deleted_user_and_expired_token(env):
    env.resident()
    session = env.svc.login("alice", "password-1")
    env.clock.advance(minutes=16)
    with pytest.raises(NotAuthenticated):
        env.svc.authenticate(session.access_token)
    fresh = env.svc.login("alice", "password-1")
    env.users.delete(fresh.user_id)
    with pytest.raises(NotAuthenticated):
        env.svc.authenticate(fresh.access_token)


# --- password reset and change -----------------------------------------------------------------


def test_only_an_admin_can_reset_a_password(env):
    admin = env.admin()
    victim = env.resident()
    with pytest.raises(Forbidden):
        env.svc.reset_password(Actor(victim.id, Role.RESIDENT), victim.id)
    env.svc.create_user(admin, "crew.one", "password-1", Role.CREW)
    crew = env.users.get_by_username("crew.one")
    with pytest.raises(Forbidden):
        env.svc.reset_password(Actor(crew.id, Role.CREW), victim.id)


def test_admin_cannot_reset_their_own_password(env):
    admin = env.admin()
    with pytest.raises(Forbidden):
        env.svc.reset_password(admin, admin.user_id)


def test_reset_unknown_user(env):
    with pytest.raises(NotFound):
        env.svc.reset_password(env.admin(), uuid4())


def test_reset_sets_the_standard_value_flags_the_account_and_revokes_sessions(env):
    admin = env.admin()
    user = env.resident()
    session = env.svc.login("alice", "password-1")
    env.svc.reset_password(admin, user.id)
    stored = env.users.get(user.id)
    assert stored.must_change_password and stored.password_hash == FakeHasher().hash("123")
    with pytest.raises(NotAuthenticated):
        env.svc.refresh(session.refresh_token)
    event = next(a for n, a in env.events.items if n == "auth.password_reset")
    assert event == {"actor_id": str(admin.user_id), "target_id": str(user.id)}
    assert "alice" not in str(env.events.items)


def test_after_reset_login_with_123_gives_a_limited_session_only(env):
    admin = env.admin()
    user = env.resident()
    env.svc.reset_password(admin, user.id)
    session = env.svc.login("alice", "123")
    assert session.must_change_password and session.refresh_token is None
    actor = env.svc.authenticate(session.access_token)
    with pytest.raises(PasswordChangeRequired):
        actor.require(Permission.REPORT_ISSUE)


def test_change_password_clears_the_flag_and_gives_a_full_session(env):
    admin = env.admin()
    user = env.resident()
    env.svc.reset_password(admin, user.id)
    limited = env.svc.login("alice", "123")
    actor = env.svc.authenticate(limited.access_token)
    full = env.svc.change_password(actor, "123", "a-new-password")
    assert not full.must_change_password and full.refresh_token
    assert env.svc.login("alice", "a-new-password").refresh_token
    with pytest.raises(NotAuthenticated):
        env.svc.login("alice", "123")


@pytest.mark.parametrize("new", ["123", "short", "1234567"])
def test_change_password_rejects_the_standard_value_and_short_passwords(env, new):
    env.resident()
    session = env.svc.login("alice", "password-1")
    actor = env.svc.authenticate(session.access_token)
    with pytest.raises(ValidationError):
        env.svc.change_password(actor, "password-1", new)


def test_change_password_requires_the_current_password(env):
    env.resident()
    actor = env.svc.authenticate(env.svc.login("alice", "password-1").access_token)
    with pytest.raises(NotAuthenticated):
        env.svc.change_password(actor, "wrong-wrong", "a-new-password")


def test_change_password_revokes_other_sessions(env):
    env.resident()
    old = env.svc.login("alice", "password-1")
    actor = env.svc.authenticate(old.access_token)
    env.svc.change_password(actor, "password-1", "a-new-password")
    with pytest.raises(NotAuthenticated):
        env.svc.refresh(old.refresh_token)


def test_must_change_account_is_locked_after_24_hours(env):
    admin = env.admin()
    user = env.resident()
    env.svc.reset_password(admin, user.id)
    env.clock.advance(seconds=int(MUST_CHANGE_LIMIT.total_seconds()) + 1)
    with pytest.raises(NotAuthenticated):
        env.svc.login("alice", "123")
    assert "auth.login_locked" in env.events.names()
    env.svc.reset_password(admin, user.id)  # an admin reset reopens the window
    assert env.svc.login("alice", "123").must_change_password


def test_must_change_account_cannot_refresh(env):
    admin = env.admin()
    user = env.resident()
    session = env.svc.login("alice", "password-1")
    env.svc.reset_password(admin, user.id)
    with pytest.raises(NotAuthenticated):
        env.svc.refresh(session.refresh_token)


# --- no secrets in events ----------------------------------------------------------------------


def test_events_never_contain_passwords_or_usernames(env):
    admin = env.admin()
    env.resident("alice", "password-1")
    env.svc.login("alice", "password-1")
    env.svc.reset_password(admin, env.users.get_by_username("alice").id)
    dump = str(env.events.items)
    for forbidden in ("password-1", "alice", "root.admin", "correct-horse-1"):
        assert forbidden not in dump
