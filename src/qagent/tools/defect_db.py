"""MCP server over the incident database (SQLite).

Run standalone over stdio:   python -m qagent.tools.defect_db

Tools
- get_incident(incident_id)              one incident, without the QA label
- search_incidents(part, limit)          recent incidents for a part
- defect_history(part, days)             how often each defect type hit this part

Every tool checks the shared token, and errors carry a code (AUTH, NOT_FOUND, INVALID,
TRANSIENT) that the client wrapper uses for retries and reporting.
"""

from __future__ import annotations

import os
import random
import sqlite3
from contextlib import closing

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ..config import DB_PATH, TOOL_TOKEN
from ..domain import PARTS

server = MCPServer("defect-db", instructions="Read-only access to the plant incident database.",
                   log_level="ERROR")

# For tests and demos: fail this fraction of calls with a TRANSIENT error.
FLAKY_RATE = float(os.getenv("QAGENT_FLAKY_RATE", "0"))
_rng = random.Random(0)


def _guard(auth_token: str) -> None:
    if auth_token != TOOL_TOKEN:
        raise ToolError("AUTH: invalid or missing token")
    if FLAKY_RATE and _rng.random() < FLAKY_RATE:
        raise ToolError("TRANSIENT: database temporarily unavailable")


def _query(sql: str, params: tuple) -> list[dict]:
    with closing(sqlite3.connect(DB_PATH)) as con:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(sql, params).fetchall()]


_PUBLIC = "incident_id, reported_on, line, stage, part, description, qty_affected"


@server.tool()
def get_incident(incident_id: str, auth_token: str = "") -> dict:
    """Fetch one incident by ID, e.g. INC-0042."""
    _guard(auth_token)
    if not incident_id.startswith("INC-"):
        raise ToolError(f"INVALID: incident_id must look like INC-0001, got {incident_id!r}")
    rows = _query(f"SELECT {_PUBLIC} FROM incidents WHERE incident_id = ?", (incident_id,))
    if not rows:
        raise ToolError(f"NOT_FOUND: no incident {incident_id}")
    return rows[0]


@server.tool()
def search_incidents(part: str, limit: int = 5, auth_token: str = "") -> dict:
    """Most recent incidents reported on a part."""
    _guard(auth_token)
    if part not in PARTS:
        raise ToolError(f"INVALID: unknown part {part!r}; expected one of {', '.join(PARTS)}")
    rows = _query(f"SELECT {_PUBLIC} FROM incidents WHERE part = ? ORDER BY reported_on DESC LIMIT ?",
                  (part, max(1, min(limit, 20))))
    return {"part": part, "incidents": rows}


@server.tool()
def defect_history(part: str, auth_token: str = "") -> dict:
    """Count of past incidents per defect type for a part (uses QA-confirmed labels)."""
    _guard(auth_token)
    if part not in PARTS:
        raise ToolError(f"INVALID: unknown part {part!r}")
    rows = _query("SELECT qa_label AS defect_type, COUNT(*) AS n FROM incidents WHERE part = ? "
                  "GROUP BY qa_label ORDER BY n DESC", (part,))
    return {"part": part, "history": rows}


if __name__ == "__main__":
    server.run("stdio")
