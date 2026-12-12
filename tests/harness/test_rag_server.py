"""Tests for tools/cityfix-docs-rag/server.py (MCP Python SDK 2.0)."""

import asyncio
import importlib.util
import sys

import pytest

SERVER = "tools/cityfix-docs-rag/server.py"


@pytest.fixture(scope="module")
def server(repo):
    spec = importlib.util.spec_from_file_location("cityfix_docs_rag_server", repo / SERVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def docs(tmp_path, server, monkeypatch):
    (tmp_path / "triage.md").write_text(
        "# Triage\n\nScores are computed from the base score.\n\n"
        "Any issue scoring 15 or higher is auto-escalated to the emergency queue.\n\n"
        + "\n\n".join(
            f"Filler paragraph number {i} about unrelated crew rotas." for i in range(60)
        ),
        encoding="utf-8",
    )
    (tmp_path / "retention.md").write_text(
        "# Retention\n\nContact info is purged 90 days after an issue is resolved.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(server, "DOCS_DIR", tmp_path)
    return tmp_path


@pytest.mark.unit
def test_query_terms_drop_filler_words(server):
    assert server.query_terms("What is the escalation threshold?") == ["escalation", "threshold"]
    assert server.query_terms("the of") == ["the", "of"]  # never an empty query


@pytest.mark.unit
def test_snippet_keeps_the_relevant_paragraph_whole_and_stays_within_limit(server):
    raw = (
        "# Title\n\nunrelated opening paragraph.\n\n"
        "Any issue scoring 15 or higher is auto-escalated to the emergency queue.\n\n"
        + "\n\n".join(f"filler {i}" for i in range(500))
    )
    snippet = server.best_snippet(["escalated"], raw, limit=300)
    assert "Any issue scoring 15 or higher is auto-escalated to the emergency queue." in snippet
    assert snippet.startswith("# Title")
    assert len(snippet) <= 300 + len("\n\n[more in this file]")
    assert snippet.endswith("[more in this file]")


@pytest.mark.unit
def test_short_document_is_returned_without_a_truncation_marker(server):
    raw = "# Title\n\nOnly paragraph about escalation."
    snippet = server.best_snippet(["escalation"], raw)
    assert "[more in this file]" not in snippet
    assert "..." not in snippet


@pytest.mark.unit
def test_rag_query_returns_the_escalation_rule_from_a_long_file(server, docs):
    answer = server.rag_query("what score is auto-escalated")
    assert "### triage.md" in answer
    assert "15 or higher is auto-escalated" in answer


@pytest.mark.unit
def test_rag_query_with_no_match(server, docs):
    assert "No policy matched" in server.rag_query("zzzz qqqq")


@pytest.mark.unit
def test_get_stats_counts_markdown_files(server, docs):
    assert server.get_stats() == "2 policy document(s) indexed."


@pytest.mark.integration
def test_server_answers_through_a_real_mcp_client(repo):
    """Start the server over stdio and call both tools, as Claude Code does."""
    from mcp.client.stdio import stdio_client

    from mcp import ClientSession, StdioServerParameters

    params = StdioServerParameters(
        command=sys.executable,
        args=[str(repo / SERVER)],
        env={"DOCS_DIR": str(repo / "docs" / "policies")},
        cwd=repo,
    )

    async def exercise():
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                stats = await session.call_tool("get_stats", {})
                answer = await session.call_tool(
                    "rag_query", {"question": "what score auto-escalates an issue"}
                )
                return tools, stats, answer

    tools, stats, answer = asyncio.run(asyncio.wait_for(exercise(), timeout=60))
    assert {t.name for t in tools.tools} == {"rag_query", "get_stats"}
    documents = len(list((repo / "docs" / "policies").glob("*.md")))
    assert f"{documents} policy document(s) indexed." in stats.content[0].text
    assert "15 or higher" in answer.content[0].text
