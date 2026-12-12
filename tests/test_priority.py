"""The priority formula: required cases from docs/policies/testing-rules.md and the triage policy."""

import pytest

from cityfix.domain.errors import ValidationError
from cityfix.domain.issue_type import BASE_SCORES, IssueType
from cityfix.domain.priority import ESCALATION_THRESHOLD, is_escalated, priority_score

pytestmark = pytest.mark.unit


def test_fourteen_is_not_escalated_and_fifteen_is():
    # The policy's worked examples: 5 + 10 - 1 = 14.0 and 5 + 12 - 2 = 15.0.
    fourteen = priority_score(IssueType.POTHOLE, duplicates=5, days_open=2)
    fifteen = priority_score(IssueType.POTHOLE, duplicates=6, days_open=4)
    assert (fourteen, fifteen) == (14.0, 15.0)
    assert not is_escalated(fourteen)
    assert is_escalated(fifteen)


def test_low_priority_graffiti_with_decay_cap():
    # 2 + 0 - 10 (decay capped at 10 although 30 days x 0.5 = 15) = -8.0; the score is not floored.
    score = priority_score(IssueType.GRAFFITI, duplicates=0, days_open=30)
    assert score == -8.0
    assert not is_escalated(score)


def test_high_priority_water_main_leak_escalates_on_its_own_with_duplicates():
    assert is_escalated(priority_score(IssueType.WATER_MAIN_LEAK, duplicates=3, days_open=0))


@pytest.mark.parametrize(
    ("days", "expected_decay"),
    [(0, 0), (1, 0.5), (19, 9.5), (20, 10), (21, 10), (365, 10)],
)
def test_age_decay_is_capped_at_ten(days, expected_decay):
    assert priority_score(IssueType.POTHOLE, 0, days) == 5 - expected_decay


@pytest.mark.parametrize(("issue_type", "base"), list(BASE_SCORES.items()))
def test_each_base_score_with_no_duplicates_and_no_age(issue_type, base):
    assert priority_score(issue_type, 0, 0) == base


def test_base_scores_match_the_policy_table():
    assert {t.value: v for t, v in BASE_SCORES.items()} == {
        "pothole": 5,
        "broken_streetlight": 4,
        "water_main_leak": 9,
        "graffiti": 2,
        "downed_tree": 8,
    }


def test_threshold_is_inclusive():
    assert ESCALATION_THRESHOLD == 15
    assert is_escalated(15.0) and not is_escalated(14.99)


@pytest.mark.parametrize("duplicates, days", [(-1, 0), (0, -1)])
def test_negative_inputs_are_rejected(duplicates, days):
    with pytest.raises(ValidationError):
        priority_score(IssueType.POTHOLE, duplicates, days)
