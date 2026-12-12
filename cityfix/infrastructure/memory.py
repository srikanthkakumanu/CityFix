"""In-memory adapters: used by unit tests and by local runs without a database."""

import hashlib
import secrets
from dataclasses import replace
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from cityfix.application.errors import Conflict, NotAuthenticated
from cityfix.application.ports import Clock
from cityfix.domain.issue import Issue
from cityfix.domain.retention import REFRESH_TOKEN_GRACE
from cityfix.domain.user import Role, User


class InMemoryIssueRepository:
    def __init__(self) -> None:
        self._items: dict[UUID, Issue] = {}

    def add(self, issue: Issue) -> None:
        self._items[issue.id] = issue

    def get(self, issue_id: UUID) -> Issue | None:
        return self._items.get(issue_id)

    def save(self, issue: Issue) -> None:
        self._items[issue.id] = issue

    def list_all(self) -> list[Issue]:
        return list(self._items.values())

    def list_by_reporter(self, reporter_id: UUID) -> list[Issue]:
        return [i for i in self._items.values() if i.reporter_id == reporter_id]

    def list_unresolved(self) -> list[Issue]:
        return [i for i in self._items.values() if i.resolved_at is None]

    def purge_contacts_resolved_before(self, cutoff: datetime) -> int:
        n = 0
        for i in list(self._items.values()):
            if i.reporter_contact and i.resolved_at is not None and i.resolved_at <= cutoff:
                self._items[i.id] = i.without_contact()
                n += 1
        return n

    def detach_reporter(self, reporter_id: UUID) -> None:
        for i in self.list_by_reporter(reporter_id):
            self._items[i.id] = replace(i, reporter_id=None)


class InMemoryUserRepository:
    def __init__(self) -> None:
        self._items: dict[UUID, User] = {}

    def add(self, user: User) -> None:
        if self.get_by_username(user.username.value):
            raise Conflict("username already taken")
        self._items[user.id] = user

    def get(self, user_id: UUID) -> User | None:
        return self._items.get(user_id)

    def get_by_username(self, username: str) -> User | None:
        return next((u for u in self._items.values() if u.username.value == username), None)

    def save(self, user: User) -> None:
        self._items[user.id] = user

    def list_all(self) -> list[User]:
        return list(self._items.values())

    def count_by_role(self, role: Role) -> int:
        return sum(1 for u in self._items.values() if u.role is role)

    def list_inactive_since(self, cutoff: datetime) -> list[User]:
        return [u for u in self._items.values() if u.last_activity <= cutoff]

    def delete(self, user_id: UUID) -> None:
        self._items.pop(user_id, None)


class InMemoryRefreshTokenStore:
    def __init__(self, clock: Clock, lifetime: timedelta = timedelta(days=7)) -> None:
        self._clock = clock
        self._lifetime = lifetime
        self._rows: dict[str, dict] = {}  # digest -> row

    @staticmethod
    def _digest(raw: str) -> str:
        return hashlib.sha256(raw.encode()).hexdigest()

    def _insert(self, user_id: UUID, family: UUID) -> str:
        raw = secrets.token_urlsafe(32)
        now = self._clock.now()
        self._rows[self._digest(raw)] = {
            "user": user_id,
            "family": family,
            "expires": now + self._lifetime,
            "rotated": None,
            "revoked": None,
        }
        return raw

    def issue(self, user_id: UUID) -> str:
        return self._insert(user_id, uuid4())

    def rotate(self, raw: str) -> tuple[UUID, str]:
        now = self._clock.now()
        row = self._rows.get(self._digest(raw))
        if row is None:
            raise NotAuthenticated("invalid token")
        if row["rotated"] is not None:
            for r in self._rows.values():
                if r["family"] == row["family"]:
                    r["revoked"] = r["revoked"] or now
            raise NotAuthenticated("invalid token")
        if row["revoked"] is not None or row["expires"] <= now:
            raise NotAuthenticated("invalid token")
        row["rotated"] = now
        return row["user"], self._insert(row["user"], row["family"])

    def revoke(self, raw: str) -> None:
        row = self._rows.get(self._digest(raw))
        if row:
            for r in self._rows.values():
                if r["family"] == row["family"]:
                    r["revoked"] = r["revoked"] or self._clock.now()

    def revoke_all(self, user_id: UUID) -> None:
        for r in self._rows.values():
            if r["user"] == user_id:
                r["revoked"] = r["revoked"] or self._clock.now()

    def purge_dead(self, now: datetime) -> int:
        cutoff = now - REFRESH_TOKEN_GRACE
        dead = [
            k
            for k, r in self._rows.items()
            if r["expires"] <= cutoff or (r["revoked"] and r["revoked"] <= cutoff)
        ]
        for k in dead:
            del self._rows[k]
        return len(dead)


class AlwaysReady:
    def ready(self) -> bool:
        return True
