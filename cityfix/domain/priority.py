"""Priority score and escalation rule (docs/policies/triage-policy.md).

score = base + 2 x duplicates - 0.5 x days open, where the age decay is capped at 10.
The final score itself is not capped. A score of 15 or more escalates.
"""

from cityfix.domain.errors import ValidationError
from cityfix.domain.issue_type import BASE_SCORES, IssueType

DUPLICATE_WEIGHT = 2.0
AGE_DECAY_PER_DAY = 0.5
AGE_DECAY_CAP = 10.0
ESCALATION_THRESHOLD = 15.0


def priority_score(issue_type: IssueType, duplicates: int, days_open: float) -> float:
    if duplicates < 0:
        raise ValidationError("duplicates cannot be negative")
    if days_open < 0:
        raise ValidationError("days_open cannot be negative")
    decay = min(days_open * AGE_DECAY_PER_DAY, AGE_DECAY_CAP)
    return BASE_SCORES[issue_type] + DUPLICATE_WEIGHT * duplicates - decay


def is_escalated(score: float) -> bool:
    return score >= ESCALATION_THRESHOLD
