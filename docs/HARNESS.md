# CityFix harness

The harness is the set of controls that make every Claude Code session behave the same way.
Charter: [PROJECT.md](../PROJECT.md). Incidents and proofs: [PLAN.md](../PLAN.md).
Status of each control: [TASK.md](../TASK.md).

## Controls

### 1. Secret-file write blocker (hook)
- **Incident**: a session nearly committed the real Mapbox key to `.env.production`.
- **Mechanism**: PreToolUse hook, matcher `Edit|Write|Bash`, running
  `.claude/scripts/block-secret-file-writes.sh`. It is registered in `.claude/settings.json` and,
  for the plugin, in `hooks/hooks.json` (same script via `${CLAUDE_PLUGIN_ROOT}`).
  - Edit/Write: checks `tool_input.file_path`.
  - Bash: checks `tool_input.command` only when it contains a write operator (`>`, `>>`, `tee`,
    `cp`, `mv`, `install`, `ln`, `dd`, `truncate`, `touch`, `sed -i`, `perl -i`) and a token that
    looks like a secret path. Reads such as `cat .env.example` pass.
  - Secret-looking: `*.env`, `*.env.*`, `*secrets*`, `*credentials*`, `*mapbox*key*`, `*.pem`,
    `*.key`. Allowed templates: `*.env.example`, `*.env.sample`, `*.env.template`.
  - Exits 2 to block. Fails closed (exit 2) if `jq` is missing.
- **Proof**: `echo '{"tool_input":{"file_path":".env"}}' | .claude/scripts/block-secret-file-writes.sh; echo $?`
  prints `2`; `.env.example` and `cityfix/domain/priority.py` print `0`; a Bash command that
  redirects into `.env` prints `2`.
- **Known gaps**
  - The Bash check is a heuristic. It can be bypassed (shell variables, encoded payloads, a script
    that writes the file) and it also blocks commands that only mention a secret path next to a
    write operator, such as test fixtures. Run such tests from a script file.
  - False positives seen 2026-12-13 while building the backend: a heredoc whose text contained
    the word "credentials,", a command that used Python's `secrets` module, and a heredoc whose
    text said `cp .env.example .env` were all blocked as if they wrote a secret file. The block
    is on the command text, not the target path. Workarounds that stay inside the rules: use the
    Edit or Write tool (checked by path) for documentation, and `openssl rand` for throwaway
    values. Tightening the heuristic to check only redirect targets is an open improvement.
  - `.env.example.bak` and similar names are blocked on purpose.
  - Reading secret files (`cat .env`) is not blocked.
  - Needs `jq` on PATH.

### 2. Priority scorer (skill)
- **Incident**: three engineers hand-computed the score; two got the age decay wrong.
- **Mechanism**: skill `issue-priority-scorer` (`skills/issue-priority-scorer/`).
  `SKILL.md` tells Claude to run `scripts/priority_score.py` and show its output, and to
  auto-escalate any score of 15 or more. `reference/base-scores.md` lists the base scores.
- **Proof**: `uv run python skills/issue-priority-scorer/scripts/priority_score.py --issue-type pothole --duplicates 6 --days-open 4`
  prints `Final score: 15.0` and `AUTO-ESCALATE`. Verified 2026-12-13.
- **Tests**: `tests/harness/test_priority_script.py` checks four scores, the 14-vs-15 boundary,
  the decay cap, and that the script, `reference/base-scores.md` and
  [triage-policy.md](policies/triage-policy.md) agree on the base scores, so drift fails the suite.
- **Known gaps**
  - Base scores still live in three places (script, reference file, policy). The policy is the
    source of truth, and the test fails if the other two differ.

### 3. Policy lookup (MCP server)
- **Mechanism**: `tools/cityfix-docs-rag/server.py`, registered in `.mcp.json` as
  `cityfix-docs-rag` with `DOCS_DIR=./docs/policies`, launched with `uv run python`. Term-frequency
  keyword search, no embedding key. Tools: `rag_query(question)` and `get_stats()`.
  `rag_query` returns whole paragraphs, best matches first within `SNIPPET_CHARS` (default 1200),
  always with the document title, and adds `[more in this file]` only when paragraphs were left out.
  Built on the **MCP Python SDK 2.0** (`mcp>=2,<3`): it imports `MCPServer` from
  `mcp.server.mcpserver`. The 1.x import (`mcp.server.fastmcp.FastMCP`) is not used.
- **Proof**: `/mcp` shows it connected and `get_stats` returns `N policy document(s) indexed.`
  where N is the number of `*.md` files in `docs/policies/` (currently 3).
- **Tests**: `tests/harness/test_rag_server.py`. Unit tests cover query terms, snippets and both
  tools; an integration test starts the server over stdio and calls `list_tools`, `get_stats` and
  `rag_query` through a real MCP 2.x client. Verified 2026-12-13.
- **Known gaps**
  - Not yet confirmed inside Claude Code: restart the session and check that `/mcp` shows
    `cityfix-docs-rag` connected ([TASK.md](../TASK.md) item 4).
  - Keyword matching only: a question that shares no words with the policy returns no match.

### 4. Reviewer and test-writer (subagents)
- **`cityfix-issue-reviewer`**: read-only (Read, Grep, Glob). Run after any change under
  `cityfix/domain/` or `cityfix/application/`. Checks hardcoded weights against policy,
  PII kept past 90 days, missing escalation at 15+, outward imports, and keys in Docker, compose
  or ECS files. **Gap**: it does not yet check for PII or secrets in logs and metrics, for
  logging libraries imported in `domain` and `application` ([MONITORING.md](MONITORING.md)), or for
  plaintext password handling, hashing or JWT code outside `infrastructure`, a committed signing
  key, and protected routes without a server-side role check
  ([SECURITY.md](SECURITY.md#authentication-and-passwords)). Reports bullets with `file:line`; never edits.
- **`cityfix-test-writer`**: writes parametrized pytest cases in `tests/test_priority.py` only,
  per [testing-rules.md](policies/testing-rules.md). Runs pytest before reporting done.
- **Proof**: `/agents` lists both.

### 5. Plugin bundle (`cityfix-toolkit`)
- **Mechanism**: `.claude-plugin/plugin.json` and `marketplace.json`
  (`civic-platform-marketplace`, `source: "./"`, so the repo root is the plugin root). Layout:
  `agents/`, `skills/`, `hooks/hooks.json`, `mcp/cityfix-docs-rag.mcp.json`. One command:
  `/plugin install cityfix-toolkit@civic-platform-marketplace`.
- **Proof**: `claude plugin validate .` reports no errors (verified 2026-12-13); then, from a clean
  clone, install and check that `/agents` lists both agents.
- **Tests**: `tests/harness/test_plugin_manifest.py` checks that every manifest path exists, that
  `author` and `owner` are objects, that the hook is registered with the same matcher in settings
  and plugin, and that the reviewer stays read-only.
- **Known gaps**
  - A clean-clone `/plugin install` has not been run yet ([TASK.md](../TASK.md) item 5).
  - Because the repo root is the plugin root, the project-scoped `.mcp.json` (with the `github`
    server and relative paths) is also picked up as a plugin file, so an install registers
    `cityfix-docs-rag` twice and tries to start `github` without a token. Fixing it means moving
    the plugin into a subfolder (for example `plugins/cityfix-toolkit/`); not done yet.
  - `claude plugin validate .` also warns about `CLAUDE.md` and `CLAUDE.local.md` at the plugin
    root. The project is MIT licensed (`LICENSE`, and `license` in `plugin.json`).
  - The `github` MCP server needs each engineer's own `GITHUB_TOKEN`.

### 6. UI coverage (partly built)
The UI tooling is decided ([ARCHITECTURE.md](ARCHITECTURE.md#user-interface)) but `ui/` does not
exist yet. What is in place and what is not:
- **In place**: `.claude/scripts/format-ui.sh`, a PostToolUse hook that runs the UI project's own
  Prettier on edited files under `ui/`. It does nothing until `ui/node_modules` exists. The CI
  `ui` job runs typecheck, lint, both test suites and the build once `ui/package.json` exists,
  and fails if `MAPBOX_API_KEY` appears under `ui/`.
- **Not in place**:
  - `cityfix-issue-reviewer` checks Python layers. It does not check `ui/` for secrets, business
    rules in components, or `any`.
  - `cityfix-test-writer` writes only `tests/test_priority.py`. UI tests have no agent.
  - UI test, type-check and lint commands are not in the allowed permissions yet; they ask for
    approval.
  - The secret hook blocks secret-looking file names under `ui/` (for example
    `ui/.env.production`) but cannot see a key typed into a source file; the CI secret scan can.

### 7. Tests for the harness itself (built)
`tests/harness/` holds 45 tests (36 unit, 9 integration), run with `uv run pytest`:
- `test_hook_script.py`: 12 file-path cases, 10 Bash-command cases, the missing-`jq` case, and the
  block message.
- `test_priority_script.py`: scores, escalation boundary, decay cap, and drift between the script,
  the skill reference and the policy.
- `test_rag_server.py`: snippet and query logic, plus a real MCP client against the running server.
- `test_plugin_manifest.py`: the plugin manifest, hooks and settings agree.
`cityfix-test-writer` is limited to `tests/test_priority.py` and does not cover these suites.

### 8. Continuous integration
`.github/workflows/ci.yml` runs on every pull request and push to `main`; actions are pinned to
commit SHAs.

| Job | Runs |
|---|---|
| `secret-scan` | gitleaks over the full history |
| `python-unit` | `uv sync --locked`, `ruff check`, `ruff format --check`, `pytest -m unit` |
| `python-integration` | `pytest -m integration`, with a Postgres + PostGIS service on port 5433 |
| `ui` | Only when `ui/package.json` exists: `npm ci`, typecheck, lint, unit, integration, build |
| `image` | Only when a `Dockerfile` exists: build, and fail if a secret-looking value is in the image history |

- **Not yet verified**: the workflow has not run on GitHub. It parses as YAML, but a first run may
  need small fixes. The Python 3.15 interpreter and the `postgis/postgis:16-3.4` image are
  assumed available.
- **Not in this repository**: branch protection that requires these checks to pass, and who is
  notified of failures. Both are GitHub settings.

### 9. Session hygiene (settings)
- PostToolUse: `uv run ruff format` on edited `.py` files, then `format-ui.sh` for `ui/` files.
- Stop: reminder to tick TASK.md only for controls whose proof passed.
- Permissions: Read, Grep, Glob, `pytest`, `uv run pytest`, `uv run ruff` and `uv sync` are allowed.
  Edit and Write ask. Other Bash commands ask by default. The earlier explicit
  `ask: Bash(*)` rule was removed because a matching `ask` rule overrides an `allow` rule, which
  would have kept prompting for `pytest`.

## Working agreement
- PLAN.md says what and why; TASK.md says whether it is done.
- Only the main session ticks TASK.md, and only after running the proof command and seeing it pass.
  A control whose proof fails is re-opened, not left ticked.
- Subagents report; they do not tick boxes.

## When to use which
| Situation | Use |
|---|---|
| "What is the score for…" | `issue-priority-scorer` skill |
| "What does policy say about…" | `cityfix-docs-rag` (`rag_query`), or read `docs/policies/` |
| Changed `cityfix/domain` or `cityfix/application` | `cityfix-issue-reviewer` |
| Changed scoring logic | `cityfix-test-writer`, then `uv run pytest tests/test_priority.py` |
| Need to edit a secrets-looking file | Do it by hand; the hook blocks Claude on purpose |

## Troubleshooting
| Symptom | Likely cause and fix |
|---|---|
| `cityfix-docs-rag` failed to connect, `Executable not found in $PATH: python` | There is no bare `python`. The config launches `uv run python ...`; make sure `uv` is on the PATH of the shell that starts Claude Code. |
| Server starts then crashes on import | Run `uv sync` so `mcp` 2.x is installed (it is in the `harness` group of `pyproject.toml`). With 1.x the `mcp.server.mcpserver` import fails; do not "fix" it by switching to `FastMCP`. |
| `uv: command not found` | Install uv (`brew install uv`) and make sure it is on the PATH of the shell that launches Claude Code. |
| Hook does nothing | `jq` missing, or script not executable (`chmod +x`). Check `/hooks`. |
| `/plugin install` fails or shows no agents | See the plugin known gaps above. |
| `github` MCP server unauthorized | `GITHUB_TOKEN` is not exported in the shell that launched Claude Code. |
