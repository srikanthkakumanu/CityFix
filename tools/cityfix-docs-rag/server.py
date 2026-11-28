#!/usr/bin/env python3
"""Term-frequency keyword search over local policy docs — no embedding API key required."""
import math
import os
import re
from collections import Counter
from pathlib import Path

from mcp.server.mcpserver import MCPServer  # mcp 1.x: from mcp.server.fastmcp import FastMCP

DOCS_DIR = Path(os.environ.get("DOCS_DIR", "docs/policies"))
mcp = MCPServer("cityfix-docs-rag")


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def load_corpus() -> list[dict]:
    docs = []
    for path in sorted(DOCS_DIR.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        tokens = tokenize(raw)
        docs.append({"file": path.name, "raw": raw, "freq": Counter(tokens), "size": len(tokens)})
    return docs


def score(query_tokens: list[str], doc: dict) -> float:
    hits = sum(doc["freq"][t] for t in query_tokens)
    return hits / math.sqrt(doc["size"] or 1)


@mcp.tool()
def rag_query(question: str) -> str:
    """Answers a question using CityFix's triage and data-retention policies."""
    q = tokenize(question)
    ranked = sorted(((score(q, d), d) for d in load_corpus()), key=lambda p: p[0], reverse=True)
    hits = [(s, d) for s, d in ranked[:3] if s > 0]
    if not hits:
        return f'No policy matched "{question}".'
    return "\n\n".join(f"### {d['file']}\n{d['raw'][:400]}..." for _, d in hits)


@mcp.tool()
def get_stats() -> str:
    """Returns how many policy documents are indexed."""
    return f"{len(load_corpus())} policy document(s) indexed."


if __name__ == "__main__":
    mcp.run()  # stdio transport by default