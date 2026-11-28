# PLAN.md — Close the two recurring gaps
Status: approved by the platform lead, 2026-08-12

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

## Ship order
1. Hook and script  2. Skill  3. Docs RAG server  4. Plugin bundle

## Out of scope
- Secret scanning in CI. That belongs to the pipeline team.

## Known gaps
- The hook matches Edit|Write only. A Bash command such as `echo KEY=x > .env` is not covered.
- cityfix-docs-rag returns the first 400 characters of each policy file.