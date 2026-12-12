"""The Issue entity and its lifecycle."""

from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from cityfix.domain.errors import InvalidTransition, ValidationError
from cityfix.domain.issue_type import IssueType
from cityfix.domain.priority import is_escalated, priority_score


class Status(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"


_ALLOWED = {
    Status.OPEN: {Status.IN_PROGRESS, Status.RESOLVED},
    Status.IN_PROGRESS: {Status.OPEN, Status.RESOLVED},
    Status.RESOLVED: set(),
}


@dataclass(frozen=True)
class Location:
    latitude: float
    longitude: float

    def __post_init__(self) -> None:
        if not -90 <= self.latitude <= 90:
            raise ValidationError("latitude must be between -90 and 90")
        if not -180 <= self.longitude <= 180:
            raise ValidationError("longitude must be between -180 and 180")


@dataclass(frozen=True)
class Issue:
    id: UUID
    issue_type: IssueType
    description: str
    location: Location
    reported_at: datetime
    reporter_id: UUID | None
    reporter_contact: str | None = None
    address: str | None = None
    duplicates: int = 0
    status: Status = Status.OPEN
    resolved_at: datetime | None = None
    escalated_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.description.strip():
            raise ValidationError("description is required")
        if self.duplicates < 0:
            raise ValidationError("duplicates cannot be negative")

    def days_open(self, now: datetime) -> float:
        end = self.resolved_at or now
        return max((end - self.reported_at).total_seconds() / 86400, 0.0)

    def score(self, now: datetime) -> float:
        return priority_score(self.issue_type, self.duplicates, self.days_open(now))

    def should_escalate(self, now: datetime) -> bool:
        return self.status is not Status.RESOLVED and is_escalated(self.score(now))

    def add_duplicate(self) -> Issue:
        if self.status is Status.RESOLVED:
            raise InvalidTransition("cannot add a duplicate to a resolved issue")
        return replace(self, duplicates=self.duplicates + 1)

    def change_status(self, new: Status, now: datetime) -> Issue:
        if new is self.status:
            return self
        if new not in _ALLOWED[self.status]:
            raise InvalidTransition(f"cannot move from {self.status} to {new}")
        return replace(self, status=new, resolved_at=now if new is Status.RESOLVED else None)

    def mark_escalated(self, now: datetime) -> Issue:
        return self if self.escalated_at else replace(self, escalated_at=now)

    def without_contact(self) -> Issue:
        return replace(self, reporter_contact=None)
