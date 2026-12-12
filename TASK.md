# TASK.md — Close the recurring gaps
Plan: PLAN.md. Edited by the main session only. Tick a line only after its proof command passes.

- [x] 1. block-secret-file-writes.sh — verify: pipe '{"tool_input":{"file_path":".env"}}' into it → exit code 2
- [x] 2. Register the PreToolUse hook — verify: /hooks lists it under PreToolUse for Edit|Write|Bash (matcher widened 2026-12-13; re-check after restart, see 7b)
- [x] 3. issue-priority-scorer skill — verify: `uv run python skills/issue-priority-scorer/scripts/priority_score.py --issue-type pothole --duplicates 6 --days-open 4` → Final score 15.0, AUTO-ESCALATE (passed 2026-12-13)
- [x] 4. cityfix-docs-rag server — verify: /mcp shows it connected; get_stats → "3 policy document(s) indexed."
      2026-12-13: launch fixed (`uv run python`, MCP 2.x installed by `uv sync`). A real MCP client over stdio gets `get_stats` and `rag_query` answers (tests/harness/test_rag_server.py passes).
      Passed 2026-12-13 after restart: the server's tools are live in the session and get_stats → "3 policy document(s) indexed."
- [ ] 5. cityfix-toolkit plugin — verify: clean checkout, /plugin install, then /agents lists both agents
      2026-12-13: `claude plugin validate .` reports no errors (agents/skills moved to the repo root, author/owner are objects, hooks and MCP files exist).
      Still open: the clean-clone install itself, and the duplicate `.mcp.json` problem (item 40).

## Open
- [x] 6. Cover Bash writes to secret files — verify: pipe '{"tool_input":{"command":"echo KEY=x > .env"}}' into the hook → exit code 2 (passed 2026-12-13; matcher is now Edit|Write|Bash)
- [x] 7. Allow .env.example in the hook — verify: pipe '{"tool_input":{"file_path":".env.example"}}' → exit code 0 (passed 2026-12-13)
- [ ] 7b. Reload the session and confirm /hooks lists the hook under PreToolUse for Edit|Write|Bash, and the PostToolUse `uv run ruff format` and format-ui.sh hooks — needs a human; settings are read at session start
- [x] 8. Launch cityfix-docs-rag with uv — verify: see item 4. Config done 2026-12-13 (.mcp.json and mcp/cityfix-docs-rag.mcp.json); ticked with item 4.
- [ ] 9. Fix plugin layout and add hooks/hooks.json — verify: see item 5, plus /hooks shows the PreToolUse hook. Layout, hooks.json and manifests done 2026-12-13; tick together with item 5.
- [x] 10. Raise the RAG snippet limit — verify: rag_query("auto-escalate") returns the full escalation sentence plus the worked examples (passed 2026-12-13; snippets are whole paragraphs within SNIPPET_CHARS=1200)
- [x] 11. Add skills/issue-priority-scorer/reference/base-scores.md and keep it equal to triage-policy.md — verify: the file exists and its values match priority_score.py BASE_SCORES (passed 2026-12-13; tests/harness/test_priority_script.py fails on drift)
- [ ] 12. Confirm the "capped at 10" meaning with the policy owner — verify: policy owner replies; triage-policy.md wording matches priority_score.py

## CI and repository (decided 2026-12-13; see docs/HARNESS.md section 8)
- [ ] 40. Move the plugin into a subfolder (for example plugins/cityfix-toolkit/) so the project-scoped .mcp.json is not also loaded as a plugin file — verify: `claude plugin validate` lists only the plugin's own MCP server, and a clean-clone install registers cityfix-docs-rag once
- [ ] 41. Push and run .github/workflows/ci.yml on GitHub — verify: every job that applies is green on a pull request. Written 2026-12-13, not run yet; expect small fixes.
- [ ] 42. Require the CI checks in branch protection (GitHub setting) — verify: a pull request with a failing test cannot be merged
- [x] 43. Choose a LICENSE — verify: LICENSE file or `license` in plugin.json; `claude plugin validate .` no longer reports LICENSE_MISSING (passed 2026-12-13: MIT, LICENSE file, `license` set in plugin.json and pyproject.toml)
- [ ] 44. Add a local pre-commit secret scan — verify: committing a fake key is refused

## UI (tooling decided 2026-12-13; see docs/ARCHITECTURE.md#user-interface)
- [ ] 13. Write the UI plan (screens, hosting) — verify: PLAN-style doc approved by the platform lead. Tooling is decided: Vite, strict TypeScript, npm, ESLint, Prettier, Vitest, React Testing Library, Mock Service Worker, Mapbox GL JS.
- [x] 45. Scaffold ui/ with that tooling and the npm scripts typecheck, lint, test:unit, test:integration, build — verify: all five pass locally and the CI `ui` job turns on (passed 2026-12-13: typecheck, lint, test:unit, test:integration and build all pass locally; the CI ui job turns on because ui/package.json exists)
- [ ] 14. PostToolUse hook that formats ui/ TypeScript — verify: edit a .ts file with bad formatting → it is reformatted. Script and registration done 2026-12-13 (.claude/scripts/format-ui.sh); proof needs item 45. Add ESLint to it then.
- [ ] 15. Allow the UI test, type-check and lint commands in .claude/settings.json — verify: they run without a prompt (needs item 45)
- [ ] 16. Extend cityfix-issue-reviewer (or add a UI reviewer) for ui/: secrets, business rules, `any` — verify: a fixture with each defect is reported with file:line
- [ ] 17. Add a UI test-writer agent for unit and integration tests — verify: it writes a passing test for a sample component
- [x] 18. Decide the public map token and its per-environment config — verify: written down in docs/SECURITY.md (done 2026-12-13: separate `pk.` token, URL-restricted and read-only, one per environment, `VITE_MAPBOX_PUBLIC_TOKEN`, not committed)
- [ ] 46. Create the three per-environment Mapbox public tokens with URL restrictions and store them in the deployment environments — verify: the map loads in each environment; a request from another origin is refused (needs the real Mapbox account)

## Tests for the whole project (see docs/policies/testing-rules.md)
- [x] 18b. Create the uv project: pyproject.toml, .python-version, uv.lock — verify: `uv sync` then `uv run pytest --version` and `uv run ruff --version` (passed 2026-12-13; Python 3.15, mcp 2.x in the harness group, pytest and ruff in dev)
- [ ] 18c. Switch Python commands in .claude/settings.json to uv — verify: pytest runs without a prompt; editing a .py file reformats it. Done 2026-12-13: allow rules added, `ask: Bash(*)` removed, formatter hook uses `uv run ruff format` (it reformatted files this session). Tick after a human confirms in /hooks and /permissions (item 7b).
- [x] 19. Test scaffolding with markers `unit` and `integration` — verify: `uv run pytest -m unit` and `uv run pytest -m integration` each collect and pass (passed 2026-12-13: 36 unit, 9 integration; harness tests only until the backend exists)
- [x] 20. Integration database: Postgres + PostGIS in Docker on port 5433 for local tests — verify: an integration test inserts and queries a point, then leaves the database clean. CI already starts a PostGIS service on 5433; add docker-compose.yml for local use with no secrets in it. (passed 2026-12-13: docker-compose.yml, PostGIS on 5433, tests/integration/test_postgres.py inserts and queries a point and truncates after each test)
- [x] 21. Harness unit tests (hook script cases, priority_score.py, RAG server internals) — verify: `uv run pytest tests/harness` passes, including exit code 2 for .env and 0 for .env.example (passed 2026-12-13)
- [x] 22. Harness integration tests — verify: `get_stats` and `rag_query` answered through a real MCP client (passed 2026-12-13); the plugin install part is item 5
- [x] 23. tests/test_priority.py with the required cases (14 vs 15, low, high, decay cap) — verify: `uv run pytest tests/test_priority.py` passes (needs the domain priority code) (passed 2026-12-13: 14 vs 15, graffiti decay cap, water main leak, 20 tests in tests/test_priority.py)
- [ ] 24. Extend test-writer scope beyond tests/test_priority.py, or add agents per suite — verify: an agent writes a passing test in each suite
- [ ] 25. CI runs both suites on every pull request — verify: a failing test fails the PR check. Workflow written 2026-12-13; see items 41 and 42.

## Monitoring (application requirement, see docs/MONITORING.md)
- [ ] 26. Platform lead approves the monitoring stack and initial thresholds in docs/MONITORING.md — verify: approval recorded there. Decided 2026-12-13: OpenTelemetry to an ADOT sidecar, CloudWatch and X-Ray, SLOs and alert thresholds listed. Open: on-call rotation and channel.
- [x] 27. Observability port in application, adapters in infrastructure, middleware and health endpoints in interface — verify: unit tests with a fake port pass; `/health/ready` is not-ready when Postgres is down (passed 2026-12-13: Events port with FakeEvents in unit tests; /health/ready returns 503 when the readiness probe fails, and PostgresReadiness is false for a dead pool)
- [ ] 28. Structured logs with correlation ID and no PII or secrets — verify: integration test captures a request's logs, all carry the ID, none contain reporter contact info
- [ ] 29. Metrics for escalations, emergency queue depth, retention purge and Mapbox failures — verify: integration test shows the escalation counter rises for a score of 15 or more
- [ ] 30. Alerts for the emergency path and failed purges as infrastructure as code — verify: a simulated failure triggers each alert in a non-production environment
- [ ] 31. UI error and performance reporting with the correlation ID and no personal data — verify: UI integration test
- [ ] 32. Extend cityfix-issue-reviewer to flag PII or secrets in logs and observability imports in domain/application — verify: a fixture with each defect is reported with file:line

## Authentication (application requirement, see docs/SECURITY.md)
- [ ] 33. Platform lead approves the auth decisions in docs/SECURITY.md (reset value 123 and the 24-hour must-change limit are decided) — verify: approval recorded in docs/SECURITY.md. (Decided 2026-12-13: admin-only reset, residents-only self sign-up, token lifetimes, roles, no anonymous reporting, account retention.)
- [x] 34. Domain: User, Role, Username and Password rules (8-character minimum), permission rules per role; application: register_user (resident only), assign_role (admin only), login, logout, refresh_token, reset_password (admin only; standard value 123, must-change flag), change_password with ports (UserRepository, PasswordHasher, TokenService, RefreshTokenStore) — verify: `uv run pytest -m unit` passes the auth unit cases, including the 7-vs-8 character boundary and the token rejections (expired, bad signature, wrong audience, `none`) (passed 2026-12-13: tests/unit/test_domain.py, test_auth_service.py, test_adapters.py)
- [x] 35. Infrastructure: users and roles tables and migration, password hasher, JWT implementation with the signing key from the environment, hashed refresh token store with rotation — verify: integration test shows the stored value is a hash, not the plaintext, and no key is committed (passed 2026-12-13: users, refresh_tokens, issues migration; Argon2id hash and SHA-256 refresh digests asserted in tests/integration/test_postgres.py; the signing key is read only in settings.py (test_architecture.py))
- [x] 36. Interface: sign-up, login, logout, refresh, admin-only password-reset, role-assignment and change-password routes, auth and role dependencies, the one-off first-admin setup step from environment credentials, the limited-scope token for must-change accounts, rate limiting — verify: integration test covers sign up → login → protected route → logout → 401, a wrong role → 403, reset → login with 123 → only change-password allowed → new password → full access, and the rate limit (passed 2026-12-13: tests/integration/test_api.py on memory and PostGIS storage)
- [x] 37. UI: sign-up (resident only), login, logout, change-password screens and an admin screen for resets and role assignment, guarded routes and role-aware navigation — verify: UI unit and integration tests pass with the HTTP boundary mocked (passed 2026-12-13: ui/ unit and integration tests with only HTTP mocked)
- [ ] 38. Auth monitoring: counters and warn alert for failed logins, with no passwords or usernames in logs or labels — verify: integration test inspects captured logs and metrics
- [ ] 39. Extend cityfix-issue-reviewer to flag plaintext password handling, hashing or JWT code outside infrastructure, a committed signing key, and protected routes without a server-side role check — verify: a fixture with each defect is reported with file:line

## UI experience (requirements drafted 2026-12-13; see docs/UI-REQUIREMENTS.md)
Nothing below is built. Order follows the delivery phases in that document.
- [ ] 49. Owner approves docs/UI-REQUIREMENTS.md (scope, priorities, phases) — verify: approval recorded at the top of that document
- [ ] 50. Owner decides the open decisions (component library, brand, photo storage and retention clock, notifications channel, assignment, languages, offline scope, hosting) — verify: each row of the "Open decisions" table is filled in; the photo clock is also answered in docs/policies/data-retention.md
- [ ] 51. Phase 1: design system and restyle of the existing screens (DS-1 to DS-9, VIS-1 to VIS-4, responsive at 360/768/1280) — verify: `npm run test:unit`, `npm run test:integration` pass; the axe check reports no violations on every screen in both themes; visual baselines exist for each screen at three widths
- [ ] 52. Accessibility baseline (A11Y-1 to A11Y-7) — verify: axe check in the unit or integration suite, plus keyboard-only end-to-end flows for sign up, report, triage and update, and a password reset
- [ ] 53. Backend: list filters, sort and pagination (API-4), nearby issues (API-3), issue history (API-5), urgency tiers (API-8) — verify: backend unit and integration tests pass on in-memory and PostGIS storage; `uv run python tools/export_openapi.py --check` is clean
- [ ] 54. Phase 2: resident experience (RES-1, RES-3, RES-5, RES-6, RES-8, ALL-2, ALL-3) — verify: UI unit and integration tests; the Playwright journey "resident reports an issue, adds a duplicate, sees the timeline" passes
- [ ] 55. Phase 3: crew workbench (CRW-1 to CRW-5, DS-4, DS-10) — verify: UI tests; Playwright journey "crew filters the queue, opens an issue, marks it resolved"; the UI shows the API's order and score unchanged
- [ ] 56. Backend: admin user search and pagination (API-10), stored audit log (API-11), overview (API-12) — verify: backend tests incl. retention rule for the audit log; openapi check
- [ ] 57. Phase 4: admin console (ADM-1 to ADM-3, ADM-6, then ADM-4, ADM-5, ADM-7) — verify: UI tests; Playwright journey "admin resets a password and sees the 24-hour countdown"
- [ ] 58. Photos (RES-4, API-6) — verify: upload accepts only allowed image types and sizes, EXIF and GPS data are stripped, retention rules are tested; blocked until items 50 and the data-retention decisions are done
- [ ] 59. Notifications (RES-7, API-7) and bulk status (CRW-6, API-9) — verify: backend and UI tests; notifications contain no username or contact info
- [ ] 60. Field mode, installable app and shortcuts (CRW-8, ALL-5, CRW-7, ALL-4 language layer) — verify: tests for offline banner, queued status updates and shortcuts; the app installs from a browser
- [ ] 61. Playwright end-to-end suite and visual regression in CI — verify: the CI `ui` job (or a new `e2e` job) runs them against the real API and PostGIS; a deliberate layout break fails the job
- [ ] 62. Performance budgets in CI (PERF-1, PERF-2) — verify: a build over 250 KB gzipped of initial JavaScript, or a failing vital in the CI run, fails the job
- [ ] 63. Strict Content-Security-Policy and UI security additions (docs/UI-REQUIREMENTS.md section 9) — verify: the policy is served in the integration environment and the app runs with no CSP violation reported; no inline script
- [ ] 64. New UX measures reported without personal data (PERF-6) — verify: UI integration test shows route timing and report-flow step reported as names and numbers only

## Local run
- [x] 47. Start and stop scripts for the whole stack — verify: `scripts/start.sh` brings up PostGIS, the API and the UI and `/health/ready` answers 200; `scripts/stop.sh` frees the ports (passed 2026-12-13; `uv run pytest tests/harness/test_run_scripts.py`, 11 tests)

- [x] 48. Local Grafana, metrics and tracing collection in Docker Compose — verify: `scripts/start.sh`, send requests, Prometheus has `cityfix_events_total`, Tempo has `cityfix-api` traces with database spans, Grafana lists the CityFix overview dashboard (passed 2026-12-13 by hand; configuration and export path covered by `tests/unit/test_observability_config.py` and `tests/integration/test_otlp_export.py`)

## Documentation (no proof command; reviewed by a human)
- [x] CI, UI tooling, map token and monitoring stack decisions documented 2026-12-13 in HARNESS, ARCHITECTURE, SECURITY, MONITORING, testing-rules, PLAN, README, CLAUDE, PROJECT
- [x] Authentication requirement (JWT, 8-character minimum password, residents-only self sign-up, admin-only password reset to 123 with forced change, no anonymous reporting, account retention) documented 2026-12-13 in ARCHITECTURE, SECURITY, testing-rules, MONITORING, CLAUDE, PROJECT, README, HARNESS, data-retention
- [x] docs/MONITORING.md written and linked from ARCHITECTURE, SECURITY, testing-rules, README, CLAUDE, PROJECT, HARNESS 2026-12-13
- [x] README.md, docs/ARCHITECTURE.md, docs/HARNESS.md, docs/SECURITY.md, docs/policies/testing-rules.md written 2026-12-13
- [x] UI requirement (TypeScript + React, unit and integration tests) documented 2026-12-13 in README, CLAUDE, PROJECT, ARCHITECTURE, SECURITY, HARNESS, testing-rules
- [x] Whole-project unit and integration test requirement documented 2026-12-13 in testing-rules, CLAUDE, README, PROJECT, ARCHITECTURE, HARNESS
- [ ] Platform lead approves incidents 3–5 in PLAN.md
