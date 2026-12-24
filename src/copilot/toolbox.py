"""Tool transports used by the agents: MCP over stdio (default) or direct in-process calls."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import sys
import time
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Protocol

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from copilot import tools
from copilot.config import Settings
from copilot.db import read_engine

logger = logging.getLogger(__name__)
MCP_START_TIMEOUT_S = 20


class Toolbox(Protocol):
    calls: list[dict]

    async def call(self, name: str, **args) -> dict: ...


class DirectToolbox:
    def __init__(self, settings: Settings):
        self._eng = read_engine(settings.db_path)
        self.calls: list[dict] = []

    async def call(self, name: str, **args) -> dict:
        if name not in tools.TOOL_NAMES:
            raise tools.ToolError(f"unknown tool {name}")
        t0 = time.perf_counter()
        out = getattr(tools, name)(self._eng, **args)
        self.calls.append({"tool": name, "args": args, "ms": round((time.perf_counter() - t0) * 1000, 1)})
        return out


class MCPToolbox:
    def __init__(self, session: ClientSession):
        self._session = session
        self.calls: list[dict] = []

    async def call(self, name: str, **args) -> dict:
        t0 = time.perf_counter()
        res = await self._session.call_tool(name, args)
        if res.isError:
            raise tools.ToolError(" ".join(getattr(c, "text", "") for c in res.content))
        data = res.structuredContent
        if isinstance(data, dict) and set(data) == {"result"}:
            data = data["result"]
        if data is None:
            data = json.loads(res.content[0].text)
        self.calls.append({"tool": name, "args": args, "ms": round((time.perf_counter() - t0) * 1000, 1)})
        return data


@asynccontextmanager
async def open_toolbox(settings: Settings):
    if settings.tool_transport == "direct":
        yield DirectToolbox(settings)
        return
    # Make the package importable in the server process even when it is not pip-installed
    # (for example on Streamlit Community Cloud, which only installs requirements.txt).
    src_dir = str(Path(__file__).resolve().parents[1])
    pythonpath = os.pathsep.join(p for p in (src_dir, os.environ.get("PYTHONPATH", "")) if p)
    env = {**os.environ, "COPILOT_DB": str(settings.db_path), "PYTHONPATH": pythonpath}
    params = StdioServerParameters(command=sys.executable, args=["-m", "copilot.mcp_server"], env=env)
    stack = AsyncExitStack()
    try:
        read, write = await stack.enter_async_context(stdio_client(params))
        session = await stack.enter_async_context(ClientSession(read, write))
        await asyncio.wait_for(session.initialize(), timeout=MCP_START_TIMEOUT_S)
    except Exception as exc:  # noqa: BLE001 - any start-up failure falls back to direct calls
        await _close_quietly(stack)
        if not settings.mcp_fallback_direct:
            raise
        logger.warning("MCP server failed to start (%s); falling back to direct tool calls", exc)
        yield DirectToolbox(settings)
        return
    try:
        yield MCPToolbox(session)
    finally:
        await stack.aclose()


async def _close_quietly(stack: AsyncExitStack) -> None:
    # Cleanup after a failed start must not mask the fallback.
    with contextlib.suppress(Exception):
        await stack.aclose()
