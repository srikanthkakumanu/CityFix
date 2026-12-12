"""Ports: what the application needs from the outside world. Infrastructure implements them."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from cityfix.domain.issue import Issue
from cityfix.domain.user import Role, User


class Clock(Protocol):
    def now(self) -> datetime: ...


class Events(Protocol):
    """Observability port. Business events only; attributes must be low-cardinality and free of
    personal data, passwords and tokens (adapters drop forbidden keys as a second defence)."""

    def emit(self, event: str, **attributes: str | int | float | bool) -> None: ...


class IssueRepository(Protocol):
    def add(self, issue: Issue) -> None: ...
    def get(self, issue_id: UUID) -> Issue | None: ...
    def save(self, issue: Issue) -> None: ...
    def list_all(self) -> list[Issue]: ...
    def list_by_reporter(self, reporter_id: UUID) -> list[Issue]: ...
    def list_unresolved(self) -> list[Issue]: ...
    def purge_contacts_resolved_before(self, cutoff: datetime) -> int: ...
    def detach_reporter(self, reporter_id: UUID) -> None: ...


class UserRepository(Protocol):
    def add(self, user: User) -> None: ...  # raises Conflict when the username exists
    def get(self, user_id: UUID) -> User | None: ...
    def get_by_username(self, username: str) -> User | None: ...
    def save(self, user: User) -> None: ...
    def list_all(self) -> list[User]: ...
    def count_by_role(self, role: Role) -> int: ...
    def list_inactive_since(self, cutoff: datetime) -> list[User]: ...
    def delete(self, user_id: UUID) -> None: ...


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...
    def verify(self, password: str, password_hash: str | None) -> bool:
        """Constant-ish work even when password_hash is None, so timing hides unknown usernames."""
        ...


SCOPE_FULL = "full"
SCOPE_CHANGE_PASSWORD = "change_password"


@dataclass(frozen=True)
class TokenClaims:
    user_id: UUID
    role: Role
    scope: str  # SCOPE_FULL or SCOPE_CHANGE_PASSWORD
    expires_at: datetime


class TokenService(Protocol):
    def issue_access_token(self, user_id: UUID, role: Role, scope: str) -> str: ...
    def verify_access_token(self, token: str) -> TokenClaims:
        """Raises NotAuthenticated for expired, malformed, wrong-audience or bad-signature tokens."""
        ...


class RefreshTokenStore(Protocol):
    def issue(self, user_id: UUID) -> str:
        """Start a new family and return the raw token (only a hash is stored)."""
        ...

    def rotate(self, raw: str) -> tuple[UUID, str]:
        """Return (user_id, new raw token). Reuse of a rotated token revokes the family and
        raises NotAuthenticated, as do unknown, expired and revoked tokens."""
        ...

    def revoke(self, raw: str) -> None: ...
    def revoke_all(self, user_id: UUID) -> None: ...
    def purge_dead(self, now: datetime) -> int: ...


@dataclass(frozen=True)
class Address:
    text: str


class Geocoder(Protocol):
    def reverse(self, latitude: float, longitude: float) -> Address | None:
        """Returns None when the gateway fails; callers must not depend on it."""
        ...
