# PLAN.md — Close the recurring gaps
Status: incidents 1–2 approved by the platform lead, 2026-12-11. Incidents 3–5 added 2026-12-13, pending approval.

## Incident 1 — a session nearly committed the real Mapbox key to .env.production
- Gap: nothing enforced
- Control: PreToolUse hook that blocks Edit and Write on secret-looking paths
- Proof: echo '{"tool_input":{"file_path":".env"}}' | .claude/scripts/block-secret-file-writes.sh; echo $?
  → prints 2. A normal path such as cityfix/domain/priority.py prints 0.

## Incident 2 — three engineers hand-computed the priority score; two got the age decay wrong
- Gap: nothing discoverable
- Control: issue-priority-scorer skill, shipped in the cityfix-toolkit plugin
- Proof: from a clean checkout, install the plugin and ask for the score of a pothole with 6 duplicates open 4 days
  → the skill runs the script and prints "Final score: 15.0" and "AUTO-ESCALATE".

## Incident 3 — the policy server never connected (found in review, 2026-12-13)
- Gap: .mcp.json launched `python`, which is not on PATH on machines with only `python3` (ENOENT)
- Control: launch through uv (the project's package manager) and require the MCP Python SDK 2.0 (`mcp>=2,<3`),
  declared in pyproject.toml; documented in docs/HARNESS.md
- Proof: restart Claude Code; /mcp shows cityfix-docs-rag connected and get_stats → "3 policy document(s) indexed."
- Status 2026-12-13: config fixed; a real MCP client over stdio gets both tools answered (tests/harness). The /mcp
  check inside Claude Code is still to do after a restart.

## Incident 4 — the plugin cannot install from a clean checkout (found in review, 2026-12-13)
- Gap: plugin.json referenced files that did not exist; agents and skill sat under .claude-plugin/ while
  marketplace source "./" makes the repo root the plugin root; author and owner were strings
- Control: fix the plugin layout and add the missing files so the manifest resolves
- Proof: clean clone, /plugin install cityfix-toolkit@civic-platform-marketplace, then /agents lists both agents
  and /hooks shows the PreToolUse hook
- Status 2026-12-13: layout fixed, `claude plugin validate .` has no errors. The clean-clone install is still to do.
  New finding: the project-scoped .mcp.json is also loaded as a plugin file (TASK.md item 40).

## Incident 5 — the hook blocks the placeholder file and misses shell writes (found in review, 2026-12-13)
- Gap: `*.env.*` also matches .env.example; Bash redirects are not inspected
- Control: allow .env.example explicitly; extend the hook to the Bash command field
- Proof: pipe a .env.example path → exit 0; pipe '{"tool_input":{"command":"echo KEY=x > .env"}}' → exit 2
- Status 2026-12-13: shipped and covered by tests/harness/test_hook_script.py (22 cases, plus the missing-jq case).
  Registered for Edit|Write|Bash in .claude/settings.json and in hooks/hooks.json.

## Ship order
1. Hook and script  2. Skill  3. Docs RAG server  4. Plugin bundle  5. Fixes for incidents 3–5  6. CI
Documentation (docs/*.md, README.md) ships alongside and must match the state of the controls.

## Decisions taken on 2026-12-13 (on the owner's delegation)
- **UI tooling**: Vite, strict TypeScript, npm, ESLint, Prettier, Vitest, React Testing Library, Mock Service Worker,
  Mapbox GL JS, Playwright later (docs/ARCHITECTURE.md#user-interface).
- **Map token**: a separate public `pk.` token, URL-restricted and read-only, one per environment, delivered as
  `VITE_MAPBOX_PUBLIC_TOKEN`, not committed (docs/SECURITY.md).
- **Monitoring stack**: OpenTelemetry to an ADOT sidecar, CloudWatch and X-Ray, with initial SLOs and alert
  thresholds (docs/MONITORING.md).
- **CI**: GitHub Actions in .github/workflows/ci.yml: secret scan, Python lint and unit tests, integration tests
  against PostGIS on port 5433, and UI and image jobs that switch on when those files exist (docs/HARNESS.md section 8).

- **License**: MIT, copyright 2026 Srikanth Kakumanu (LICENSE; `license` in plugin.json and pyproject.toml).

## Out of scope
- Application code under cityfix/, ui/ and the backend tests. Each feature gets its own plan.
- GitHub settings that live outside the repository: branch protection, who is notified, the on-call rotation.

## Known gaps
- The hook inspects Bash commands heuristically (write operator plus a secret-looking token). It can be bypassed
  by obfuscation (variables, base64, scripts that write the file) and it blocks commands that merely mention
  a secret path next to a write operator, including test fixtures. The CI secret scan is the backstop.
- The plugin picks up the project-scoped .mcp.json too (TASK.md item 40), and the clean-clone install is untested.
- The CI workflow has not run on GitHub yet; branch protection does not require it yet.
- The "capped at 10" wording is clarified in triage-policy.md as the age decay cap; confirm with the policy owner.
- The TypeScript + React UI is decided but not scaffolded. Only the UI format hook and the CI job exist. No reviewer
  checks for ui/ and no UI test-writer. See docs/HARNESS.md section 6.
- The backend tests the docs require do not exist yet; only the 45 harness tests run. cityfix-test-writer covers
  tests/test_priority.py only.
- Application monitoring (docs/MONITORING.md) is decided but not built. cityfix-issue-reviewer does not check logs
  for PII or secrets. The on-call rotation and channel are open.
- Authentication is required but not built: JWT, sign up with username and a password of at least 8 characters,
  login, logout, self sign-up for residents only (admin assigns crew and admin), admin-only password reset to the
  standard value 123 with a forced change (docs/SECURITY.md). No auth design questions are open.
- Remaining risk: until the user changes it, a reset account has the publicly known password 123.
- cityfix-issue-reviewer does not check password, JWT or role handling.
- docs/policies/data-retention.md leaves the 2-year photo clock and field definitions open.
