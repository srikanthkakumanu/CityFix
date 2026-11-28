---
name: issue-priority-scorer
description: Use when asked to compute or explain an issue's priority score for triage.
---

# Issue Priority Scoring Playbook

Given issue type, duplicate report count, and days since first reported, run
`scripts/priority_score.py` rather than estimating the arithmetic by hand:

    python scripts/priority_score.py --issue-type pothole --duplicates 6 --days-open 4

1. Any score of 15 or higher must trigger auto-escalation — never suppress this.
2. Always show the script's output, not just the final number.

See `reference/base-scores.md` for the documented base score per issue type.