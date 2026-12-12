"""Integration checks that the cityfix-toolkit plugin manifest points at files that exist."""

import json
import os

import pytest

pytestmark = pytest.mark.integration


def load(repo, relative):
    return json.loads((repo / relative).read_text(encoding="utf-8"))


def test_plugin_manifest_paths_exist(repo):
    plugin = load(repo, ".claude-plugin/plugin.json")
    for agent in plugin["agents"]:
        assert (repo / agent).is_file(), agent
    for skill in plugin["skills"]:
        assert (repo / skill / "SKILL.md").is_file(), skill
    assert (repo / plugin["hooks"]).is_file()
    assert (repo / plugin["mcpServers"]).is_file()


def test_author_and_owner_are_objects(repo):
    assert isinstance(load(repo, ".claude-plugin/plugin.json")["author"], dict)
    assert isinstance(load(repo, ".claude-plugin/marketplace.json")["owner"], dict)


def test_marketplace_lists_the_plugin_at_the_repo_root(repo):
    marketplace = load(repo, ".claude-plugin/marketplace.json")
    plugin = load(repo, ".claude-plugin/plugin.json")
    entry = marketplace["plugins"][0]
    assert entry["name"] == plugin["name"] == "cityfix-toolkit"
    assert entry["source"] == "./"


def test_plugin_hook_runs_the_secret_script_and_it_is_executable(repo):
    hooks = load(repo, "hooks/hooks.json")["hooks"]["PreToolUse"][0]
    assert hooks["matcher"] == "Edit|Write|Bash"
    command = hooks["hooks"][0]["command"]
    assert "block-secret-file-writes.sh" in command
    script = repo / ".claude/scripts/block-secret-file-writes.sh"
    assert os.access(script, os.X_OK)


def test_project_settings_register_the_same_matcher(repo):
    settings = load(repo, ".claude/settings.json")
    assert settings["hooks"]["PreToolUse"][0]["matcher"] == "Edit|Write|Bash"


def test_agents_have_the_tools_the_docs_promise(repo):
    reviewer = (repo / "agents/cityfix-issue-reviewer.md").read_text(encoding="utf-8")
    assert "Write" not in reviewer.split("---")[1], "the reviewer must stay read-only"
