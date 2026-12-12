"""Tests for the issue-priority-scorer skill script and its agreement with the policy."""

import ast
import re
import subprocess
import sys

import pytest

SCRIPT = "skills/issue-priority-scorer/scripts/priority_score.py"


def run_script(repo, *args):
    return subprocess.run(
        [sys.executable, str(repo / SCRIPT), *args], text=True, capture_output=True
    )


def script_base_scores(repo) -> dict[str, int]:
    tree = ast.parse((repo / SCRIPT).read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "BASE_SCORES":
            return ast.literal_eval(node.value)
    raise AssertionError("BASE_SCORES not found in priority_score.py")


@pytest.mark.unit
@pytest.mark.parametrize(
    ("issue_type", "duplicates", "days", "final", "escalates"),
    [
        ("pothole", 6, 4, "15.0", True),  # PLAN.md proof
        ("pothole", 5, 2, "14.0", False),  # boundary: 14 does not escalate
        ("graffiti", 0, 30, "-8.0", False),  # age decay capped at 10
        ("water_main_leak", 4, 0, "17.0", True),
    ],
)
def test_scores_and_escalation(repo, issue_type, duplicates, days, final, escalates):
    result = run_script(
        repo,
        "--issue-type",
        issue_type,
        "--duplicates",
        str(duplicates),
        "--days-open",
        str(days),
    )
    assert result.returncode == 0
    assert f"Final score:     {final}" in result.stdout
    assert ("AUTO-ESCALATE" in result.stdout) is escalates


@pytest.mark.unit
def test_unknown_issue_type_fails(repo):
    result = run_script(repo, "--issue-type", "sinkhole")
    assert result.returncode != 0
    assert "Unknown issue type" in result.stderr


@pytest.mark.integration
def test_script_base_scores_match_triage_policy(repo):
    policy = (repo / "docs/policies/triage-policy.md").read_text(encoding="utf-8")
    segment = re.search(r"Base scores:(.*?)\.\s*\n\n", policy, re.S).group(1)
    segment = " ".join(segment.split())
    from_policy = {
        name.strip().replace(" ", "_"): int(value)
        for name, value in re.findall(r"([a-z][a-z ]*?)\s*=\s*(\d+)", segment)
    }
    assert from_policy, "no base scores parsed from triage-policy.md"
    assert script_base_scores(repo) == from_policy


@pytest.mark.integration
def test_skill_reference_table_matches_script(repo):
    reference = (repo / "skills/issue-priority-scorer/reference/base-scores.md").read_text(
        encoding="utf-8"
    )
    from_reference = {
        key: int(value)
        for key, value in re.findall(r"^\|\s*([a-z_]+)\s*\|\s*(\d+)\s*\|$", reference, re.M)
    }
    assert from_reference == script_base_scores(repo)
