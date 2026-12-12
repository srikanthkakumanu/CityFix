"""User, Role, Username and Password rules (docs/SECURITY.md). No hashing or JWT here."""

import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import UUID

from cityfix.domain.errors import ValidationError

# The standard value an admin reset sets. Defined here and nowhere else; never user-chosen.
STANDARD_RESET_PASSWORD = "123"
MUST_CHANGE_LIMIT = timedelta(hours=24)
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128  # protects the hasher; not a truncation


class Role(StrEnum):
    RESIDENT = "resident"
    CREW = "crew"
    ADMIN = "admin"


class Permission(StrEnum):
    REPORT_ISSUE = "report_issue"
    VIEW_OWN_ISSUES = "view_own_issues"
    VIEW_ALL_ISSUES = "view_all_issues"
    UPDATE_ISSUE_STATUS = "update_issue_status"
    VIEW_EMERGENCY_QUEUE = "view_emergency_queue"
    MANAGE_USERS = "manage_users"


_ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.RESIDENT: frozenset({Permission.REPORT_ISSUE, Permission.VIEW_OWN_ISSUES}),
    Role.CREW: frozenset(
        {
            Permission.REPORT_ISSUE,
            Permission.VIEW_OWN_ISSUES,
            Permission.VIEW_ALL_ISSUES,
            Permission.UPDATE_ISSUE_STATUS,
            Permission.VIEW_EMERGENCY_QUEUE,
        }
    ),
    Role.ADMIN: frozenset(Permission),
}


def has_permission(role: Role, permission: Permission) -> bool:
    return permission in _ROLE_PERMISSIONS[role]


_USERNAME = re.compile(r"[a-z0-9][a-z0-9_.-]{2,31}")


@dataclass(frozen=True)
class Username:
    value: str

    @classmethod
    def parse(cls, raw: str) -> Username:
        value = raw.strip().lower()
        if not _USERNAME.fullmatch(value):
            raise ValidationError(
                "username must be 3-32 characters: letters, digits, '_', '.' or '-'"
            )
        return cls(value)


@dataclass(frozen=True)
class Password:
    """A user-chosen password in memory only. repr is masked so it cannot leak into logs."""

    value: str = field(repr=False)

    @classmethod
    def chosen(cls, raw: str) -> Password:
        if len(raw) < MIN_PASSWORD_LENGTH:
            raise ValidationError(f"password must be at least {MIN_PASSWORD_LENGTH} characters")
        if len(raw) > MAX_PASSWORD_LENGTH:
            raise ValidationError(f"password must be at most {MAX_PASSWORD_LENGTH} characters")
        if raw == STANDARD_RESET_PASSWORD:
            raise ValidationError("that password is not allowed")
        return cls(raw)

    def __repr__(self) -> str:
        return "Password(***)"


def is_standard_reset_value(raw: str) -> bool:
    return raw == STANDARD_RESET_PASSWORD


@dataclass(frozen=True)
class User:
    id: UUID
    username: Username
    password_hash: str = field(repr=False)
    role: Role
    created_at: datetime
    must_change_password: bool = False
    reset_at: datetime | None = None
    last_login_at: datetime | None = None

    def is_locked(self, now: datetime) -> bool:
        """Must-change for more than 24 hours: locked until an admin resets again."""
        return (
            self.must_change_password
            and self.reset_at is not None
            and now - self.reset_at > MUST_CHANGE_LIMIT
        )

    def with_reset(self, password_hash: str, now: datetime) -> User:
        return replace(self, password_hash=password_hash, must_change_password=True, reset_at=now)

    def with_new_password(self, password_hash: str) -> User:
        return replace(self, password_hash=password_hash, must_change_password=False, reset_at=None)

    def with_role(self, role: Role) -> User:
        return replace(self, role=role)

    def logged_in(self, now: datetime) -> User:
        return replace(self, last_login_at=now)

    @property
    def last_activity(self) -> datetime:
        return self.last_login_at or self.created_at
