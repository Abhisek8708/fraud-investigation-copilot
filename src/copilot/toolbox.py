"""Tool transports used by the agents: MCP over stdio (default) or direct in-process calls."""

from __future__ import annotations

import json
import os
import sys
import time
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Protocol

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from copilot import tools
from copilot.config import Settings
from copilot.db import read_engine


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
    env = {**os.environ, "COPILOT_DB": str(settings.db_path)}
    params = StdioServerParameters(command=sys.executable, args=["-m", "copilot.mcp_server"], env=env)
    async with AsyncExitStack() as stack:
        read, write = await stack.enter_async_context(stdio_client(params))
        session = await stack.enter_async_context(ClientSession(read, write))
        await session.initialize()
        yield MCPToolbox(session)
