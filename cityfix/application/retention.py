"""Scheduled retention purge (docs/policies/data-retention.md)."""

from dataclasses import dataclass

from cityfix.application.ports import (
    Clock,
    Events,
    IssueRepository,
    RefreshTokenStore,
    UserRepository,
)
from cityfix.domain.retention import CONTACT_RETENTION, INACTIVE_ACCOUNT_RETENTION


@dataclass(frozen=True)
class PurgeResult:
    contacts_purged: int
    accounts_deleted: int
    refresh_tokens_purged: int


class RetentionService:
    def __init__(
        self,
        issues: IssueRepository,
        users: UserRepository,
        refresh_tokens: RefreshTokenStore,
        clock: Clock,
        events: Events,
    ) -> None:
        self._issues = issues
        self._users = users
        self._refresh = refresh_tokens
        self._clock = clock
        self._events = events

    def purge(self) -> PurgeResult:
        """Idempotent. Emits purge.completed or purge.failed so the alarm can see both."""
        now = self._clock.now()
        try:
            contacts = self._issues.purge_contacts_resolved_before(now - CONTACT_RETENTION)
            deleted = 0
            for user in self._users.list_inactive_since(now - INACTIVE_ACCOUNT_RETENTION):
                self._issues.detach_reporter(user.id)  # reports stay, author reference removed
                self._users.delete(user.id)
                deleted += 1
            tokens = self._refresh.purge_dead(now)
        except Exception:
            self._events.emit("purge.failed")
            raise
        self._events.emit(
            "purge.completed",
            issues_purged=contacts,
            accounts_deleted=deleted,
            sessions_purged=tokens,
        )
        return PurgeResult(contacts, deleted, tokens)
