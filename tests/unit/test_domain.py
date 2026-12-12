from datetime import timedelta
from uuid import uuid4

import pytest
from fakes import T0

from cityfix.domain.errors import InvalidTransition, ValidationError
from cityfix.domain.issue import Issue, Location, Status
from cityfix.domain.issue_type import IssueType
from cityfix.domain.retention import (
    account_inactive,
    contact_purge_due,
    photo_identity_strip_due,
)
from cityfix.domain.user import (
    MUST_CHANGE_LIMIT,
    STANDARD_RESET_PASSWORD,
    Password,
    Permission,
    Role,
    User,
    Username,
    has_permission,
    is_standard_reset_value,
)


def make_issue(**kw) -> Issue:
    base = dict(
        id=uuid4(),
        issue_type=IssueType.POTHOLE,
        description="deep hole",
        location=Location(40.0, -74.0),
        reported_at=T0,
        reporter_id=uuid4(),
    )
    return Issue(**{**base, **kw})


def make_user(**kw) -> User:
    base = dict(
        id=uuid4(), username=Username("alice"), password_hash="h", role=Role.RESIDENT, created_at=T0
    )
    return User(**{**base, **kw})


# --- passwords and usernames -------------------------------------------------------------------


def test_seven_character_password_is_rejected_and_eight_accepted():
    with pytest.raises(ValidationError):
        Password.chosen("a" * 7)
    assert Password.chosen("a" * 8).value == "a" * 8


def test_password_upper_bound_protects_the_hasher():
    assert Password.chosen("a" * 128)
    with pytest.raises(ValidationError):
        Password.chosen("a" * 129)


def test_standard_reset_value_is_never_a_chosen_password():
    assert STANDARD_RESET_PASSWORD == "123"
    assert is_standard_reset_value("123") and not is_standard_reset_value("1234")
    with pytest.raises(ValidationError):
        Password.chosen(STANDARD_RESET_PASSWORD)


def test_password_repr_does_not_reveal_the_value():
    assert "hunter2hunter2" not in repr(Password.chosen("hunter2hunter2"))


def test_user_repr_does_not_reveal_the_hash():
    assert "secret-hash" not in repr(make_user(password_hash="secret-hash"))


@pytest.mark.parametrize("raw", ["ab", "a b c", "x" * 33, "-lead", "bad/char", ""])
def test_bad_usernames_are_rejected(raw):
    with pytest.raises(ValidationError):
        Username.parse(raw)


def test_username_is_trimmed_and_lowercased():
    assert Username.parse("  Alice.B-1 ").value == "alice.b-1"


# --- roles -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("role", "permission", "allowed"),
    [
        (Role.RESIDENT, Permission.REPORT_ISSUE, True),
        (Role.RESIDENT, Permission.VIEW_OWN_ISSUES, True),
        (Role.RESIDENT, Permission.VIEW_ALL_ISSUES, False),
        (Role.RESIDENT, Permission.UPDATE_ISSUE_STATUS, False),
        (Role.RESIDENT, Permission.VIEW_EMERGENCY_QUEUE, False),
        (Role.RESIDENT, Permission.MANAGE_USERS, False),
        (Role.CREW, Permission.VIEW_ALL_ISSUES, True),
        (Role.CREW, Permission.UPDATE_ISSUE_STATUS, True),
        (Role.CREW, Permission.VIEW_EMERGENCY_QUEUE, True),
        (Role.CREW, Permission.MANAGE_USERS, False),
        (Role.ADMIN, Permission.MANAGE_USERS, True),
    ],
)
def test_permissions_per_role(role, permission, allowed):
    assert has_permission(role, permission) is allowed


def test_admin_has_every_permission():
    assert all(has_permission(Role.ADMIN, p) for p in Permission)


# --- must-change lock --------------------------------------------------------------------------


def test_must_change_account_locks_after_24_hours():
    user = make_user().with_reset("new-hash", T0)
    assert user.must_change_password
    assert not user.is_locked(T0 + MUST_CHANGE_LIMIT)  # exactly 24h is still allowed
    assert user.is_locked(T0 + MUST_CHANGE_LIMIT + timedelta(seconds=1))


def test_changing_the_password_clears_the_flag_and_the_lock():
    user = make_user().with_reset("h1", T0).with_new_password("h2")
    assert not user.must_change_password and user.reset_at is None
    assert not user.is_locked(T0 + timedelta(days=30))


# --- issue lifecycle ---------------------------------------------------------------------------


def test_issue_score_uses_days_open():
    issue = make_issue(duplicates=6)
    assert issue.score(T0 + timedelta(days=4)) == 15.0
    assert issue.should_escalate(T0 + timedelta(days=4))
    assert not make_issue(duplicates=5).should_escalate(T0 + timedelta(days=2))


def test_resolved_issue_is_not_escalated_and_age_stops_at_resolution():
    issue = make_issue(duplicates=6).change_status(Status.RESOLVED, T0 + timedelta(days=4))
    assert issue.resolved_at == T0 + timedelta(days=4)
    assert not issue.should_escalate(T0 + timedelta(days=4))
    assert issue.days_open(T0 + timedelta(days=100)) == 4


def test_status_transitions():
    issue = make_issue()
    assert issue.change_status(Status.IN_PROGRESS, T0).status is Status.IN_PROGRESS
    resolved = issue.change_status(Status.RESOLVED, T0)
    with pytest.raises(InvalidTransition):
        resolved.change_status(Status.OPEN, T0)
    with pytest.raises(InvalidTransition):
        resolved.add_duplicate()


def test_issue_validation():
    with pytest.raises(ValidationError):
        make_issue(description="   ")
    with pytest.raises(ValidationError):
        Location(91, 0)
    with pytest.raises(ValidationError):
        Location(0, 181)


def test_escalation_time_is_set_once():
    first = make_issue().mark_escalated(T0)
    assert first.mark_escalated(T0 + timedelta(hours=1)).escalated_at == T0


# --- retention rules ---------------------------------------------------------------------------


@pytest.mark.parametrize(("days", "due"), [(89, False), (90, True), (91, True)])
def test_contact_and_photo_identity_rules_at_ninety_days(days, due):
    now = T0 + timedelta(days=days)
    assert contact_purge_due(T0, now) is due
    assert photo_identity_strip_due(T0, now) is due


def test_unresolved_issues_keep_contact_info():
    assert not contact_purge_due(None, T0 + timedelta(days=1000))


def test_inactive_accounts_after_24_months():
    assert not account_inactive(T0, T0 + timedelta(days=729))
    assert account_inactive(T0, T0 + timedelta(days=730))
