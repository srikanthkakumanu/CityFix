# PROJECT.md — CityFix harness charter

## Purpose
CityFix lets residents report potholes, broken streetlights and other city issues,
and routes them to repair crews by priority. It has a FastAPI backend and a TypeScript + React
user interface. Users sign up with a username and password, then log in and log out using JWT, with
roles and password reset (docs/ARCHITECTURE.md, docs/SECURITY.md). Both are monitored (docs/MONITORING.md). Every part of the project, including the harness tooling, is covered by unit tests
and integration tests (docs/policies/testing-rules.md).

## What the harness must guarantee, for every engineer and every session
- No credential reaches a committed file — enforced by a PreToolUse hook
- Priority scores come from the documented formula, never hand arithmetic — enforced by the issue-priority-scorer skill
- Triage and retention rules are looked up, not remembered — enforced by the cityfix-docs-rag MCP server
- Layers depend only inward and no key is baked into an image — checked by the cityfix-issue-reviewer subagent
- A new engineer gets all of this with one command — enforced by the cityfix-toolkit plugin

Mechanism, proof command and known gaps for each guarantee: docs/HARNESS.md.

## How a guarantee counts as met
A guarantee is met only when its proof command in PLAN.md passes and its TASK.md line is ticked
by the main session. A failing proof re-opens the line.

## Not the harness's job
- Code formatting taste — ruff format runs automatically, humans review the rest
- Feature design — each feature gets its own plan, including the UI screens and the choice of UI tooling
- UI visual design and copy
- GitHub settings outside the repository (branch protection, notifications) and the on-call rotation

## Where things live
- Architecture and layer rules: docs/ARCHITECTURE.md
- Secrets and local environment: docs/SECURITY.md
- Policy source of truth: docs/policies/ (triage, data retention, testing rules)
- Test strategy: docs/policies/testing-rules.md
- UI look, feel and advanced features (draft requirements): docs/UI-REQUIREMENTS.md

## Glossary
- "priority score": base + 2 x duplicates - 0.5 x days open (age decay capped at 10), per docs/policies/triage-policy.md
- "auto-escalate": a score of 15 or more goes to the emergency response queue
- "harness": the rules, hook, skill, subagents, MCP server and plugin that constrain every session
- "proof": the command in PLAN.md that shows a control works
