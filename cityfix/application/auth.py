"""Authentication and user-management use cases."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from cityfix.application.actor import Actor
from cityfix.application.errors import Conflict, Forbidden, NotAuthenticated, NotFound
from cityfix.application.ports import (
    SCOPE_CHANGE_PASSWORD,
    SCOPE_FULL,
    Clock,
    Events,
    PasswordHasher,
    RefreshTokenStore,
    TokenService,
    UserRepository,
)
from cityfix.domain.errors import ValidationError
from cityfix.domain.user import (
    STANDARD_RESET_PASSWORD,
    Password,
    Permission,
    Role,
    User,
    Username,
    is_standard_reset_value,
)


@dataclass(frozen=True)
class Session:
    access_token: str
    refresh_token: str | None  # None for the limited must-change session
    user_id: UUID
    role: Role
    must_change_password: bool


class AuthService:
    def __init__(
        self,
        users: UserRepository,
        hasher: PasswordHasher,
        tokens: TokenService,
        refresh_tokens: RefreshTokenStore,
        clock: Clock,
        events: Events,
    ) -> None:
        self._users = users
        self._hasher = hasher
        self._tokens = tokens
        self._refresh = refresh_tokens
        self._clock = clock
        self._events = events

    # --- accounts -----------------------------------------------------------------------

    def register(self, username: str, password: str, requested_role: str | None = None) -> User:
        """Self sign-up. Always creates a resident. A request naming crew or admin is rejected
        and audited as probing."""
        if requested_role is not None and requested_role != Role.RESIDENT.value:
            self._events.emit(
                "auth.signup_rejected_role", requested_role=_safe_role(requested_role)
            )
            raise Forbidden("self sign-up creates residents only")
        user = self._create(username, password, Role.RESIDENT)
        self._events.emit("auth.signup", role=user.role.value)
        return user

    def create_user(self, actor: Actor, username: str, password: str, role: Role) -> User:
        actor.require(Permission.MANAGE_USERS)
        user = self._create(username, password, role)
        self._events.emit(
            "auth.user_created",
            actor_id=str(actor.user_id),
            target_id=str(user.id),
            role=role.value,
        )
        return user

    def create_first_admin(self, username: str, password: str) -> User | None:
        """One-off setup from values in the environment. Does nothing if an admin already exists."""
        if self._users.count_by_role(Role.ADMIN) > 0:
            return None
        user = self._create(username, password, Role.ADMIN)
        self._events.emit("auth.first_admin_created", target_id=str(user.id))
        return user

    def _create(self, username: str, password: str, role: Role) -> User:
        name = Username.parse(username)
        chosen = Password.chosen(password)
        user = User(
            id=uuid4(),
            username=name,
            password_hash=self._hasher.hash(chosen.value),
            role=role,
            created_at=self._clock.now(),
        )
        self._users.add(user)  # Conflict if the username exists
        return user

    # --- sessions -----------------------------------------------------------------------

    def login(self, username: str, password: str) -> Session:
        now = self._clock.now()
        user = self._users.get_by_username(username.strip().lower())
        valid = self._hasher.verify(password, user.password_hash if user else None)
        if user is None or not valid:
            self._events.emit("auth.login_failed")
            raise NotAuthenticated("invalid login")
        if user.is_locked(now):
            self._events.emit("auth.login_locked", target_id=str(user.id))
            raise NotAuthenticated("invalid login")
        if user.must_change_password:
            self._events.emit("auth.login", limited=True, role=user.role.value)
            return self._limited_session(user)
        self._users.save(user.logged_in(now))
        self._events.emit("auth.login", limited=False, role=user.role.value)
        return self._full_session(user)

    def logout(self, refresh_token: str | None) -> None:
        if refresh_token:
            self._refresh.revoke(refresh_token)
        self._events.emit("auth.logout")

    def refresh(self, raw_refresh_token: str) -> Session:
        user_id, new_raw = self._refresh.rotate(raw_refresh_token)
        user = self._users.get(user_id)
        if user is None or user.must_change_password or user.is_locked(self._clock.now()):
            self._refresh.revoke(new_raw)
            raise NotAuthenticated("invalid token")
        self._events.emit("auth.refresh")
        return Session(
            access_token=self._tokens.issue_access_token(user.id, user.role, SCOPE_FULL),
            refresh_token=new_raw,
            user_id=user.id,
            role=user.role,
            must_change_password=False,
        )

    def change_password(self, actor: Actor, current_password: str, new_password: str) -> Session:
        user = self._users.get(actor.user_id)
        if user is None or not self._hasher.verify(current_password, user.password_hash):
            self._events.emit("auth.change_password_failed")
            raise NotAuthenticated("invalid login")
        if is_standard_reset_value(new_password):
            raise ValidationError("that password is not allowed")
        chosen = Password.chosen(new_password)
        updated = user.with_new_password(self._hasher.hash(chosen.value)).logged_in(
            self._clock.now()
        )
        self._users.save(updated)
        self._refresh.revoke_all(user.id)
        self._events.emit("auth.password_changed")
        return self._full_session(updated)

    # --- admin --------------------------------------------------------------------------

    def reset_password(self, actor: Actor, target_id: UUID) -> None:
        actor.require(Permission.MANAGE_USERS)
        if actor.user_id == target_id:
            raise Forbidden("an admin cannot reset their own password")
        target = self._users.get(target_id)
        if target is None:
            raise NotFound("user not found")
        reset = target.with_reset(self._hasher.hash(STANDARD_RESET_PASSWORD), self._clock.now())
        self._users.save(reset)
        self._refresh.revoke_all(target_id)
        self._events.emit(
            "auth.password_reset", actor_id=str(actor.user_id), target_id=str(target_id)
        )

    def assign_role(self, actor: Actor, target_id: UUID, role: Role) -> User:
        actor.require(Permission.MANAGE_USERS)
        target = self._users.get(target_id)
        if target is None:
            raise NotFound("user not found")
        if (
            target.role is Role.ADMIN
            and role is not Role.ADMIN
            and self._users.count_by_role(Role.ADMIN) <= 1
        ):
            raise Conflict("cannot demote the last admin")
        updated = target.with_role(role)
        self._users.save(updated)
        self._refresh.revoke_all(target_id)  # the new role applies from the next login
        self._events.emit(
            "auth.role_changed",
            actor_id=str(actor.user_id),
            target_id=str(target_id),
            old_role=target.role.value,
            new_role=role.value,
        )
        return updated

    def list_users(self, actor: Actor) -> list[User]:
        actor.require(Permission.MANAGE_USERS)
        return sorted(self._users.list_all(), key=lambda u: u.username.value)

    # --- identity for the interface -------------------------------------------------------

    def authenticate(self, access_token: str) -> Actor:
        """Verify a token, then re-read the user so a role change or lock applies immediately."""
        claims = self._tokens.verify_access_token(access_token)
        user = self._users.get(claims.user_id)
        if user is None or user.is_locked(self._clock.now()):
            raise NotAuthenticated("invalid token")
        scope = SCOPE_CHANGE_PASSWORD if user.must_change_password else claims.scope
        return Actor(user_id=user.id, role=user.role, scope=scope)

    def current_user(self, actor: Actor) -> User:
        user = self._users.get(actor.user_id)
        if user is None:
            raise NotAuthenticated("invalid token")
        return user

    # --- helpers ------------------------------------------------------------------------

    def _full_session(self, user: User) -> Session:
        return Session(
            access_token=self._tokens.issue_access_token(user.id, user.role, SCOPE_FULL),
            refresh_token=self._refresh.issue(user.id),
            user_id=user.id,
            role=user.role,
            must_change_password=False,
        )

    def _limited_session(self, user: User) -> Session:
        return Session(
            access_token=self._tokens.issue_access_token(user.id, user.role, SCOPE_CHANGE_PASSWORD),
            refresh_token=None,
            user_id=user.id,
            role=user.role,
            must_change_password=True,
        )


def _safe_role(raw: str) -> str:
    """Requested role as an event attribute: only known role names, never arbitrary input."""
    return raw if raw in {r.value for r in Role} else "undefined"
