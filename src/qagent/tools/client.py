"""Tool wrapper the agent uses to call MCP servers.

What it adds on top of a raw MCP call:
- auth: attaches the shared token to every call
- retries: exponential backoff on TRANSIENT errors only (never on AUTH/INVALID/NOT_FOUND)
- failure handling: every failure becomes a ToolCallError with a category
- a call log, so evals can attribute a failed case to the tool layer

A server can be an in-process MCPServer object (default, used by tests and the CLI) or
StdioServerParameters to launch it as a separate process, exactly as an MCP host would.
"""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import Any

from mcp import Client

from ..config import TOOL_TOKEN
from .errors import TRANSIENT, ToolCallError, categorize


@dataclass
class CallRecord:
    tool: str
    ok: bool
    attempts: int
    seconds: float
    category: str | None = None


@dataclass
class ToolClient:
    server: Any  # MCPServer instance or StdioServerParameters
    token: str = TOOL_TOKEN
    max_attempts: int = 3
    backoff_seconds: float = 0.1
    log: list[CallRecord] = field(default_factory=list)

    def call(self, tool: str, args: dict | None = None) -> dict:
        """Call a tool synchronously and return its JSON result as a dict."""
        payload = {**(args or {}), "auth_token": self.token}
        start = time.perf_counter()
        attempt = 0
        while True:
            attempt += 1
            try:
                result = asyncio.run(self._call_once(tool, payload))
                self.log.append(CallRecord(tool, True, attempt, time.perf_counter() - start))
                return result
            except ToolCallError as err:
                err.attempts = attempt
                if err.retryable and attempt < self.max_attempts:
                    time.sleep(self.backoff_seconds * 2 ** (attempt - 1))
                    continue
                self.log.append(CallRecord(tool, False, attempt, time.perf_counter() - start,
                                           err.category))
                raise

    async def _call_once(self, tool: str, payload: dict) -> dict:
        try:
            async with Client(self.server) as client:
                res = await client.call_tool(tool, payload)
        except Exception as exc:  # transport-level failure (process died, timeout, ...)
            raise ToolCallError(tool, TRANSIENT, str(exc)) from exc
        text = "".join(getattr(c, "text", "") for c in res.content)
        if res.is_error:
            raise ToolCallError(tool, categorize(text), text)
        if res.structured_content:
            return dict(res.structured_content)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return {"text": text}

    def failures(self) -> list[CallRecord]:
        return [r for r in self.log if not r.ok]
