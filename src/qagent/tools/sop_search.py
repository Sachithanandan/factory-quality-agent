"""MCP server over the SOP document library (RAG).

Run standalone over stdio:   python -m qagent.tools.sop_search

Tools
- search_sops(query, k)   hybrid BM25 + dense retrieval, one hit per SOP
- get_sop(sop_id)         the full text of one SOP
"""

from __future__ import annotations

from functools import lru_cache

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ..config import SOP_DIR, TOOL_TOKEN
from ..rag import build_default_retriever

server = MCPServer("sop-search", instructions="Search and read standard operating procedures.",
                   log_level="ERROR")


@lru_cache(maxsize=1)
def _retriever():
    return build_default_retriever()


def _guard(auth_token: str) -> None:
    if auth_token != TOOL_TOKEN:
        raise ToolError("AUTH: invalid or missing token")


@server.tool()
def search_sops(query: str, k: int = 5, auth_token: str = "") -> dict:
    """Find the SOPs most relevant to a free-text query."""
    _guard(auth_token)
    if not query.strip():
        raise ToolError("INVALID: query is empty")
    hits = _retriever().search(query, k=max(1, min(k, 10)))
    return {"query": query, "hits": [
        {"sop_id": h.sop_id, "title": h.title, "snippet": h.snippet, "score": round(h.score, 4)}
        for h in hits]}


@server.tool()
def get_sop(sop_id: str, auth_token: str = "") -> dict:
    """Return the full text of one SOP, e.g. SOP-005."""
    _guard(auth_token)
    path = SOP_DIR / f"{sop_id}.md"
    if not path.is_file():
        raise ToolError(f"NOT_FOUND: no SOP {sop_id}")
    text = path.read_text()
    return {"sop_id": sop_id, "title": text.splitlines()[0].lstrip("# "), "text": text}


if __name__ == "__main__":
    server.run("stdio")
