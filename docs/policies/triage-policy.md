# Issue triage policy

Priority score = (base score by issue type) + (2 × number of duplicate reports)
− (0.5 × days since first reported, capped at 10).

The cap applies to the age decay term: the amount subtracted never exceeds 10. The final score
itself is not capped.

Base scores: pothole = 5, broken streetlight = 4, water main leak = 9, graffiti = 2,
downed tree = 8.

Any issue scoring 15 or higher is auto-escalated to the emergency response queue.

## Worked examples
- Pothole, 6 duplicates, open 4 days: 5 + 12 − 2 = 15.0 → auto-escalated.
- Pothole, 5 duplicates, open 2 days: 5 + 10 − 1 = 14.0 → not escalated.
- Graffiti, 0 duplicates, open 30 days: 2 + 0 − 10 (decay capped) = −8.0 → not escalated.
