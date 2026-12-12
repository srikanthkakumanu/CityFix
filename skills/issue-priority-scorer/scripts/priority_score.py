"""Computes an issue's priority score per docs/policies/triage-policy.md.

Referenced by SKILL.md so Claude runs it directly instead of estimating
the arithmetic itself.
"""

import argparse

BASE_SCORES = {
    "pothole": 5,
    "broken_streetlight": 4,
    "water_main_leak": 9,
    "graffiti": 2,
    "downed_tree": 8,
}

parser = argparse.ArgumentParser()
parser.add_argument("--issue-type", required=True, help="issue type key, e.g. pothole")
parser.add_argument("--duplicates", type=int, default=0, help="number of duplicate reports")
parser.add_argument("--days-open", type=float, default=0, help="days since first reported")
args = parser.parse_args()

base = BASE_SCORES.get(args.issue_type)
if base is None:
    raise SystemExit(f"Unknown issue type: {args.issue_type}")

bonus = args.duplicates * 2
decay = min(args.days_open * 0.5, 10)
score = base + bonus - decay

print(f"Base score:      {base:.1f}")
print(f"Duplicate bonus: +{bonus:.1f}")
print(f"Age decay:       -{decay:.1f}")
print(f"Final score:     {score:.1f}")
if score >= 15:
    print("AUTO-ESCALATE: score meets emergency response threshold")
