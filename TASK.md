# TASK.md — Close the two recurring gaps
Plan: PLAN.md. Edited by the main session only.

- [x] 1. block-secret-file-writes.sh — verify: pipe '{"tool_input":{"file_path":".env"}}' into it → exit code 2
- [x] 2. Register the PreToolUse hook — verify: /hooks lists it under PreToolUse for Edit|Write
- [x] 3. issue-priority-scorer skill — verify: `python scripts/priority_score.py --issue-type pothole --duplicates 6 --days-open 4` → Final score 15.0, AUTO-ESCALATE
- [x] 4. cityfix-docs-rag server — verify: /mcp shows it connected; get_stats → "2 policy document(s) indexed."
- [x] 5. cityfix-toolkit plugin — verify: clean checkout, /plugin install, then /agents lists both agents

## Open
- [ ] Cover Bash writes to secret files — verify when fixed: pipe '{"tool_input":{"command":"echo KEY=x > .env"}}' into the new hook → exit code 2
- [ ] Raise the RAG snippet limit above 400 characters before triage-policy.md outgrows one paragraph