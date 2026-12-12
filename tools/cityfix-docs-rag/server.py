#!/usr/bin/env python3
"""Term-frequency keyword search over local policy docs — no embedding API key required.

Built on the MCP Python SDK 2.0 (``mcp>=2,<3``): ``MCPServer`` from ``mcp.server.mcpserver``.
(The 1.x equivalent was ``mcp.server.fastmcp.FastMCP``; it is not used here.)
"""

import math
import os
import re
from collections import Counter
from pathlib import Path

from mcp.server.mcpserver import MCPServer

DOCS_DIR = Path(os.environ.get("DOCS_DIR", "docs/policies"))
SNIPPET_CHARS = int(os.environ.get("SNIPPET_CHARS", "1200"))
MAX_DOCS = 3
STOPWORDS = frozenset(
    "a an and are as at be by do does for from how i in is it of on or the to we what when "
    "which who why with".split()
)

mcp = MCPServer("cityfix-docs-rag")


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def query_terms(question: str) -> list[str]:
    """Tokens of the question without filler words ('what is the threshold' -> 'threshold')."""
    terms = [t for t in tokenize(question) if t not in STOPWORDS]
    return terms or tokenize(question)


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


def best_snippet(query_tokens: list[str], raw: str, limit: int = SNIPPET_CHARS) -> str:
    """Whole paragraphs most relevant to the query, in document order, within ``limit`` characters.

    The title (first paragraph) is always kept. Paragraphs are never cut mid-sentence; a trailing
    marker is added only when relevant paragraphs had to be left out.
    """
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
    if not paragraphs:
        return ""
    title, body = paragraphs[0], paragraphs[1:]
    if not body:
        return title

    def relevance(paragraph: str) -> int:
        counts = Counter(tokenize(paragraph))
        return sum(counts[t] for t in query_tokens)

    ranked = sorted(range(len(body)), key=lambda i: (-relevance(body[i]), i))
    chosen: list[int] = []
    used = len(title)
    for i in ranked:
        if relevance(body[i]) == 0 and chosen:
            break
        cost = len(body[i]) + 2
        if used + cost > limit and chosen:
            continue
        chosen.append(i)
        used += cost
    omitted = len(chosen) < len(body)
    parts = [title] + [body[i] for i in sorted(chosen)]
    if omitted:
        parts.append("[more in this file]")
    return "\n\n".join(parts)


@mcp.tool()
def rag_query(question: str) -> str:
    """Answers a question using CityFix's triage, data-retention and testing policies."""
    q = query_terms(question)
    ranked = sorted(((score(q, d), d) for d in load_corpus()), key=lambda p: p[0], reverse=True)
    hits = [(s, d) for s, d in ranked[:MAX_DOCS] if s > 0]
    if not hits:
        return f'No policy matched "{question}".'
    return "\n\n".join(f"### {d['file']}\n{best_snippet(q, d['raw'])}" for _, d in hits)


@mcp.tool()
def get_stats() -> str:
    """Returns how many policy documents are indexed."""
    return f"{len(load_corpus())} policy document(s) indexed."


if __name__ == "__main__":
    mcp.run()  # stdio transport by default
