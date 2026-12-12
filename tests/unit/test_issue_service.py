from uuid import uuid4

import pytest
from fakes import FakeClock, FakeEvents, FakeGeocoder

from cityfix.application.actor import Actor
from cityfix.application.errors import Forbidden, NotFound, PasswordChangeRequired
from cityfix.application.issues import IssueService
from cityfix.application.ports import SCOPE_CHANGE_PASSWORD
from cityfix.application.retention import RetentionService
from cityfix.domain.errors import InvalidTransition
from cityfix.domain.issue import Status
from cityfix.domain.issue_type import IssueType
from cityfix.domain.user import Role, User, Username
from cityfix.infrastructure.memory import (
    InMemoryIssueRepository,
    InMemoryRefreshTokenStore,
    InMemoryUserRepository,
)


class Env:
    def __init__(self, address="1 Main St") -> None:
        self.clock = FakeClock()
        self.events = FakeEvents()
        self.repo = InMemoryIssueRepository()
        self.geo = FakeGeocoder(address)
        self.svc = IssueService(self.repo, self.geo, self.clock, self.events)
        self.resident = Actor(uuid4(), Role.RESIDENT)
        self.other = Actor(uuid4(), Role.RESIDENT)
        self.crew = Actor(uuid4(), Role.CREW)
        self.admin = Actor(uuid4(), Role.ADMIN)

    def report(self, actor=None, issue_type=IssueType.POTHOLE, contact="555-0100"):
        return self.svc.report(
            actor or self.resident, issue_type, "hole", 40.7, -74.0, reporter_contact=contact
        )


@pytest.fixture
def env() -> Env:
    return Env()


def test_report_stores_the_issue_with_address_and_score(env):
    view = env.report()
    assert view.issue.address == "1 Main St"
    assert view.score == 5.0 and not view.escalated
    assert env.events.names() == ["issue.reported"]


def test_report_survives_a_geocoder_failure():
    env = Env(address=None)
    assert env.report().issue.address is None


def test_report_requires_a_logged_in_reporter_with_a_full_session(env):
    limited = Actor(uuid4(), Role.RESIDENT, SCOPE_CHANGE_PASSWORD)
    with pytest.raises(PasswordChangeRequired):
        env.report(limited)


def test_blank_contact_is_stored_as_none(env):
    assert env.report(contact="   ").issue.reporter_contact is None


def test_fourteen_stays_out_of_the_queue_and_the_next_duplicate_escalates(env):
    view = env.report()
    env.clock.advance(days=2)
    for _ in range(5):  # reported at day 2 of the issue's life: 5 + 10 - 1 = 14.0
        view = env.svc.add_duplicate(env.other, view.issue.id)
    assert view.score == 14.0 and not view.escalated
    assert env.svc.rescore_all() == 0
    view = env.svc.add_duplicate(env.other, view.issue.id)  # 5 + 12 - 1 = 16.0
    assert view.score == 16.0 and view.escalated
    assert env.events.names().count("issue.escalated") == 1
    assert env.svc.rescore_all() == 0  # already escalated, nothing new


def test_escalation_happens_immediately_when_the_report_already_scores_15(env):
    view = env.report(issue_type=IssueType.WATER_MAIN_LEAK)
    for _ in range(3):
        view = env.svc.add_duplicate(env.other, view.issue.id)
    assert view.score == 15.0 and view.escalated
    queue = env.svc.emergency_queue(env.crew)
    assert [v.issue.id for v in queue] == [view.issue.id]


def test_rescore_publishes_queue_depth_and_age(env):
    view = env.report(issue_type=IssueType.WATER_MAIN_LEAK)
    for _ in range(3):
        env.svc.add_duplicate(env.other, view.issue.id)
    env.clock.advance(minutes=45)
    env.svc.rescore_all()
    name, attrs = env.events.items[-1]
    assert name == "emergency_queue.snapshot"
    assert attrs == {"depth": 1, "oldest_age_minutes": 45.0}


def test_resolving_removes_from_the_emergency_queue(env):
    view = env.report(issue_type=IssueType.WATER_MAIN_LEAK)
    for _ in range(3):
        env.svc.add_duplicate(env.other, view.issue.id)
    env.svc.change_status(env.crew, view.issue.id, Status.RESOLVED)
    assert env.svc.emergency_queue(env.crew) == []


def test_resident_sees_only_their_own_reports_but_crew_sees_all_by_priority(env):
    mine = env.report(env.resident, IssueType.GRAFFITI)
    theirs = env.report(env.other, IssueType.DOWNED_TREE)
    assert [v.issue.id for v in env.svc.list_issues(env.resident)] == [mine.issue.id]
    assert [v.issue.id for v in env.svc.list_issues(env.crew)] == [
        theirs.issue.id,
        mine.issue.id,
    ]


def test_resident_cannot_open_another_residents_report(env):
    theirs = env.report(env.other)
    with pytest.raises(NotFound):
        env.svc.get(env.resident, theirs.issue.id)


def test_contact_info_is_hidden_from_other_residents_but_shown_to_crew_and_owner(env):
    view = env.report(env.resident)
    env.svc.add_duplicate(env.other, view.issue.id)  # another resident files a duplicate
    assert env.svc.get(env.crew, view.issue.id).issue.reporter_contact == "555-0100"
    assert env.svc.get(env.resident, view.issue.id).issue.reporter_contact == "555-0100"
    assert env.svc.add_duplicate(env.other, view.issue.id).issue.reporter_contact is None


def test_only_crew_and_admin_change_status_and_see_the_queue(env):
    view = env.report()
    with pytest.raises(Forbidden):
        env.svc.change_status(env.resident, view.issue.id, Status.IN_PROGRESS)
    with pytest.raises(Forbidden):
        env.svc.emergency_queue(env.resident)
    assert env.svc.change_status(env.crew, view.issue.id, Status.IN_PROGRESS).issue.status is (
        Status.IN_PROGRESS
    )
    assert env.svc.change_status(env.admin, view.issue.id, Status.RESOLVED).issue.resolved_at


def test_illegal_transition_and_unknown_issue(env):
    view = env.report()
    env.svc.change_status(env.crew, view.issue.id, Status.RESOLVED)
    with pytest.raises(InvalidTransition):
        env.svc.change_status(env.crew, view.issue.id, Status.OPEN)
    with pytest.raises(NotFound):
        env.svc.get(env.crew, uuid4())


def test_events_carry_no_personal_data(env):
    env.report()
    assert "555-0100" not in str(env.events.items)


# --- retention ---------------------------------------------------------------------------------


def test_retention_purges_contacts_after_90_days_and_old_accounts_after_24_months():
    clock, events = FakeClock(), FakeEvents()
    issues, users = InMemoryIssueRepository(), InMemoryUserRepository()
    refresh = InMemoryRefreshTokenStore(clock)
    svc = IssueService(issues, FakeGeocoder(), clock, events)
    retention = RetentionService(issues, users, refresh, clock, events)

    old = User(uuid4(), Username("old.user"), "h", Role.RESIDENT, clock.now())
    users.add(old)
    keep = User(uuid4(), Username("keeper"), "h", Role.RESIDENT, clock.now())
    users.add(keep)
    actor = Actor(old.id, Role.RESIDENT)
    resolved = svc.report(actor, IssueType.POTHOLE, "a", 1, 1, "555-0100")
    open_one = svc.report(actor, IssueType.POTHOLE, "b", 1, 1, "555-0101")
    svc.change_status(Actor(uuid4(), Role.CREW), resolved.issue.id, Status.RESOLVED)

    clock.advance(days=89)
    assert retention.purge().contacts_purged == 0
    clock.advance(days=1)
    assert retention.purge().contacts_purged == 1
    assert issues.get(resolved.issue.id).reporter_contact is None
    assert issues.get(open_one.issue.id).reporter_contact == "555-0101"
    assert retention.purge().contacts_purged == 0  # idempotent

    users.save(keep.logged_in(clock.now()))
    clock.advance(days=700)
    result = retention.purge()
    assert result.accounts_deleted == 1  # only the account idle for 24 months
    assert users.get(old.id) is None
    assert issues.get(open_one.issue.id) is not None  # reports stay
    assert issues.get(open_one.issue.id).reporter_id is None  # author reference removed
    assert events.names().count("purge.completed") == 4


def test_retention_failure_emits_purge_failed():
    clock, events = FakeClock(), FakeEvents()

    class Broken(InMemoryIssueRepository):
        def purge_contacts_resolved_before(self, cutoff):
            raise RuntimeError("db down")

    retention = RetentionService(
        Broken(), InMemoryUserRepository(), InMemoryRefreshTokenStore(clock), clock, events
    )
    with pytest.raises(RuntimeError):
        retention.purge()
    assert events.names() == ["purge.failed"]
