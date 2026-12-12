"""Issue use cases: report, list, view, add duplicate, change status, emergency queue, rescore."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from cityfix.application.actor import Actor
from cityfix.application.errors import Forbidden, NotFound
from cityfix.application.ports import Clock, Events, Geocoder, IssueRepository
from cityfix.domain.issue import Issue, Location, Status
from cityfix.domain.issue_type import IssueType
from cityfix.domain.user import Permission, has_permission


@dataclass(frozen=True)
class IssueView:
    """An issue with the score the backend computed. The UI displays these numbers as given."""

    issue: Issue
    score: float
    escalated: bool


class IssueService:
    def __init__(
        self, issues: IssueRepository, geocoder: Geocoder, clock: Clock, events: Events
    ) -> None:
        self._issues = issues
        self._geocoder = geocoder
        self._clock = clock
        self._events = events

    def report(
        self,
        actor: Actor,
        issue_type: IssueType,
        description: str,
        latitude: float,
        longitude: float,
        reporter_contact: str | None = None,
    ) -> IssueView:
        actor.require(Permission.REPORT_ISSUE)
        now = self._clock.now()
        location = Location(latitude, longitude)
        address = self._geocoder.reverse(latitude, longitude)
        issue = Issue(
            id=uuid4(),
            issue_type=issue_type,
            description=description,
            location=location,
            reported_at=now,
            reporter_id=actor.user_id,
            reporter_contact=(reporter_contact or "").strip() or None,
            address=address.text if address else None,
        )
        self._issues.add(issue)
        self._events.emit(
            "issue.reported", issue_type=issue_type.value, priority_score=issue.score(now)
        )
        return self._escalate_if_needed(issue, now)

    def list_issues(self, actor: Actor) -> list[IssueView]:
        """Crew and admin see everything by priority; a resident sees only their own reports."""
        now = self._clock.now()
        if _can(actor, Permission.VIEW_ALL_ISSUES):
            issues = self._issues.list_all()
        else:
            actor.require(Permission.VIEW_OWN_ISSUES)
            issues = self._issues.list_by_reporter(actor.user_id)
        views = [self._view(i, now, actor) for i in issues]
        return sorted(views, key=lambda v: (-v.score, v.issue.reported_at))

    def get(self, actor: Actor, issue_id: UUID) -> IssueView:
        return self._view(self._load_visible(actor, issue_id), self._clock.now(), actor)

    def add_duplicate(self, actor: Actor, issue_id: UUID) -> IssueView:
        actor.require(Permission.REPORT_ISSUE)
        issue = self._load(issue_id).add_duplicate()
        self._issues.save(issue)
        self._events.emit("issue.duplicate_added", issue_type=issue.issue_type.value)
        return self._escalate_if_needed(issue, self._clock.now(), actor)

    def change_status(self, actor: Actor, issue_id: UUID, status: Status) -> IssueView:
        actor.require(Permission.UPDATE_ISSUE_STATUS)
        now = self._clock.now()
        issue = self._load(issue_id).change_status(status, now)
        self._issues.save(issue)
        self._events.emit("issue.status_changed", status=status.value)
        return self._view(issue, now, actor)

    def emergency_queue(self, actor: Actor) -> list[IssueView]:
        actor.require(Permission.VIEW_EMERGENCY_QUEUE)
        now = self._clock.now()
        queue = [i for i in self._issues.list_unresolved() if i.escalated_at is not None]
        views = [self._view(i, now, actor) for i in queue]
        return sorted(views, key=lambda v: (-v.score, v.issue.escalated_at or now))

    def rescore_all(self) -> int:
        """Sweep (scheduled): escalate issues whose score crossed the threshold as they aged or
        gained duplicates, and publish the emergency queue depth and the age of its oldest item."""
        now = self._clock.now()
        newly = 0
        depth = 0
        oldest_minutes = 0.0
        for issue in self._issues.list_unresolved():
            if issue.escalated_at is None and issue.should_escalate(now):
                issue = issue.mark_escalated(now)
                self._issues.save(issue)
                self._events.emit("issue.escalated", issue_type=issue.issue_type.value)
                newly += 1
            if issue.escalated_at is not None:
                depth += 1
                oldest_minutes = max(
                    oldest_minutes, (now - issue.escalated_at).total_seconds() / 60
                )
        self._events.emit(
            "emergency_queue.snapshot", depth=depth, oldest_age_minutes=round(oldest_minutes, 1)
        )
        return newly

    # --- helpers ------------------------------------------------------------------------

    def _load(self, issue_id: UUID) -> Issue:
        issue = self._issues.get(issue_id)
        if issue is None:
            raise NotFound("issue not found")
        return issue

    def _load_visible(self, actor: Actor, issue_id: UUID) -> Issue:
        issue = self._load(issue_id)
        if _can(actor, Permission.VIEW_ALL_ISSUES):
            return issue
        actor.require(Permission.VIEW_OWN_ISSUES)
        if issue.reporter_id != actor.user_id:
            raise NotFound("issue not found")  # do not reveal other residents' reports
        return issue

    def _escalate_if_needed(self, issue: Issue, now, actor: Actor | None = None) -> IssueView:
        if issue.escalated_at is None and issue.should_escalate(now):
            issue = issue.mark_escalated(now)
            self._issues.save(issue)
            self._events.emit("issue.escalated", issue_type=issue.issue_type.value)
        return self._view(issue, now, actor)

    def _view(self, issue: Issue, now, actor: Actor | None) -> IssueView:
        # Contact info is only for the people who act on the issue (and its own reporter).
        if actor is not None and not (
            _can(actor, Permission.VIEW_ALL_ISSUES) or issue.reporter_id == actor.user_id
        ):
            issue = issue.without_contact()
        score = issue.score(now)
        return IssueView(issue=issue, score=score, escalated=issue.escalated_at is not None)


def _can(actor: Actor, permission: Permission) -> bool:
    return actor.scope == "full" and has_permission(actor.role, permission)


__all__ = ["IssueService", "IssueView", "Forbidden"]
