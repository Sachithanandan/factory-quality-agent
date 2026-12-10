"""Error categories shared by the MCP servers and the client wrapper.

Servers raise ToolError("<CODE>: message"). The client maps the code to a category so the
agent (and the eval report) can tell a tool problem from an agent or data problem.
"""

from __future__ import annotations

import re

AUTH = "AUTH"
NOT_FOUND = "NOT_FOUND"
TRANSIENT = "TRANSIENT"
INVALID = "INVALID"
UNKNOWN = "UNKNOWN"

_CODE = re.compile(r"\b(AUTH|NOT_FOUND|TRANSIENT|INVALID):")


class ToolCallError(RuntimeError):
    def __init__(self, tool: str, category: str, message: str, attempts: int = 1):
        super().__init__(f"{tool} failed [{category}] after {attempts} attempt(s): {message}")
        self.tool = tool
        self.category = category
        self.message = message
        self.attempts = attempts

    @property
    def retryable(self) -> bool:
        return self.category == TRANSIENT


def categorize(error_text: str) -> str:
    m = _CODE.search(error_text)
    if m:
        return m.group(1)
    lowered = error_text.lower()
    if "validation error" in lowered or "unknown tool" in lowered or "rejected arguments" in lowered:
        return INVALID
    if "timeout" in lowered or "temporarily" in lowered or "connection" in lowered:
        return TRANSIENT
    return UNKNOWN
