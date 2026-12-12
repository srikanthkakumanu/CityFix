# Base scores per issue type

Source of truth: `docs/policies/triage-policy.md`. This table must equal the policy and the
`BASE_SCORES` mapping in `scripts/priority_score.py`; `tests/harness` fails if they drift.

| Issue type (script key) | Base score |
|---|---|
| pothole | 5 |
| broken_streetlight | 4 |
| water_main_leak | 9 |
| graffiti | 2 |
| downed_tree | 8 |

Formula: `base + 2 x duplicates - 0.5 x days_open` (the age decay is capped at 10).
A score of 15 or more is auto-escalated to the emergency response queue.
