"""Issue types and their base scores. BASE_SCORES is the one place the weights live."""

from enum import StrEnum


class IssueType(StrEnum):
    POTHOLE = "pothole"
    BROKEN_STREETLIGHT = "broken_streetlight"
    WATER_MAIN_LEAK = "water_main_leak"
    GRAFFITI = "graffiti"
    DOWNED_TREE = "downed_tree"


# docs/policies/triage-policy.md is the source of truth; tests/test_priority.py guards drift.
BASE_SCORES: dict[IssueType, float] = {
    IssueType.POTHOLE: 5,
    IssueType.BROKEN_STREETLIGHT: 4,
    IssueType.WATER_MAIN_LEAK: 9,
    IssueType.GRAFFITI: 2,
    IssueType.DOWNED_TREE: 8,
}
