# PROJECT.md — CityFix harness charter

## Purpose
CityFix lets residents report potholes, broken streetlights and other city issues,
and routes them to repair crews by priority.

## What the harness must guarantee, for every engineer and every session
- No credential reaches a committed file — enforced by a PreToolUse hook
- Priority scores come from the documented formula, never hand arithmetic — enforced by the issue-priority-scorer skill
- Triage and retention rules are looked up, not remembered — enforced by the cityfix-docs-rag MCP server
- Layers depend only inward and no key is baked into an image — checked by the cityfix-issue-reviewer subagent
- A new engineer gets all of this with one command — enforced by the cityfix-toolkit plugin

## Not the harness's job
- Code formatting taste — ruff format runs automatically, humans review the rest
- Feature design — each feature gets its own plan

## Glossary
- "priority score": base + 2 x duplicates - 0.5 x days open (capped at 10), per docs/policies/triage-policy.md
- "auto-escalate": a score of 15 or more goes to the emergency response queue