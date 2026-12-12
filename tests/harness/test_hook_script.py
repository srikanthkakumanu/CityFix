"""Unit tests for .claude/scripts/block-secret-file-writes.sh (exit 2 = block, 0 = allow).

Inputs are built here, not typed as shell commands, because the hook itself blocks Bash commands
that write to secret-looking paths.
"""

import json
import shutil
import subprocess

import pytest

pytestmark = [
    pytest.mark.unit,
    pytest.mark.skipif(shutil.which("jq") is None, reason="jq is required by the hook"),
]

BLOCK, ALLOW = 2, 0

FILE_CASES = [
    (".env", BLOCK),
    (".env.production", BLOCK),
    ("config/secrets.json", BLOCK),
    ("deploy/credentials.yml", BLOCK),
    ("keys/mapbox_api_key.txt", BLOCK),
    ("certs/server.pem", BLOCK),
    ("keys/signing.key", BLOCK),
    (".env.example", ALLOW),
    ("ui/.env.sample", ALLOW),
    ("cityfix/domain/priority.py", ALLOW),
    ("README.md", ALLOW),
    # Deliberately conservative: not an allow-listed template name.
    (".env.example.bak", BLOCK),
]

COMMAND_CASES = [
    ("echo KEY=x > .env", BLOCK),
    ("echo KEY=x >> .env.production", BLOCK),
    ("cp a.txt config/secrets.json", BLOCK),
    ("echo hi | tee credentials.txt", BLOCK),
    ("sed -i s/a/b/ .env", BLOCK),
    ("cat .env.example", ALLOW),
    ("cat .env", ALLOW),  # reading is not blocked (documented gap)
    ("cp .env.example .env.example.bak", BLOCK),
    ("pytest tests 2>&1", ALLOW),
    ("ls", ALLOW),
]


def run_hook(repo, payload: dict, env=None) -> subprocess.CompletedProcess:
    script = repo / ".claude" / "scripts" / "block-secret-file-writes.sh"
    return subprocess.run(
        [shutil.which("bash"), str(script)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        env=env,
    )


@pytest.mark.parametrize(("path", "expected"), FILE_CASES)
def test_file_path_decisions(repo, path, expected):
    assert run_hook(repo, {"tool_input": {"file_path": path}}).returncode == expected


@pytest.mark.parametrize(("command", "expected"), COMMAND_CASES)
def test_bash_command_decisions(repo, command, expected):
    assert run_hook(repo, {"tool_input": {"command": command}}).returncode == expected


def test_input_without_path_or_command_is_allowed(repo):
    assert run_hook(repo, {"tool_input": {}}).returncode == ALLOW


def test_block_message_names_the_path_on_stderr(repo):
    result = run_hook(repo, {"tool_input": {"file_path": ".env"}})
    assert ".env" in result.stderr
    assert result.stdout == ""


def test_fails_closed_when_jq_is_missing(repo):
    result = run_hook(
        repo, {"tool_input": {"file_path": "README.md"}}, env={"PATH": "/nonexistent"}
    )
    assert result.returncode == BLOCK
    assert "jq" in result.stderr
