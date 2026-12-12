"""Test doubles for the application's ports."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID

from cityfix.application.errors import NotAuthenticated
from cityfix.application.ports import Address, TokenClaims
from cityfix.domain.user import Role

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


class FakeClock:
    def __init__(self, start: datetime = T0) -> None:
        self.current = start

    def now(self) -> datetime:
        return self.current

    def advance(self, **kwargs) -> None:
        self.current += timedelta(**kwargs)


class FakeEvents:
    def __init__(self) -> None:
        self.items: list[tuple[str, dict]] = []

    def emit(self, event: str, **attributes) -> None:
        self.items.append((event, attributes))

    def names(self) -> list[str]:
        return [n for n, _ in self.items]


class FakeHasher:
    """Reversible stand-in so unit tests stay fast. The real adapter is tested separately."""

    def hash(self, password: str) -> str:
        return f"hashed:{password[::-1]}"

    def verify(self, password: str, password_hash: str | None) -> bool:
        return password_hash is not None and password_hash == self.hash(password)


@dataclass
class FakeTokens:
    clock: FakeClock
    issued: dict[str, TokenClaims] = field(default_factory=dict)

    def issue_access_token(self, user_id: UUID, role: Role, scope: str) -> str:
        token = f"tok-{len(self.issued)}"
        self.issued[token] = TokenClaims(
            user_id, role, scope, self.clock.now() + timedelta(minutes=15)
        )
        return token

    def verify_access_token(self, token: str) -> TokenClaims:
        claims = self.issued.get(token)
        if claims is None or claims.expires_at <= self.clock.now():
            raise NotAuthenticated("invalid token")
        return claims


class FakeGeocoder:
    def __init__(self, text: str | None = "1 Main St") -> None:
        self.text = text
        self.calls = 0

    def reverse(self, latitude: float, longitude: float) -> Address | None:
        self.calls += 1
        return Address(self.text) if self.text else None
