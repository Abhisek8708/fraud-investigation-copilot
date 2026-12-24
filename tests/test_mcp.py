import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from copilot.tools import TOOL_NAMES


async def test_mcp_server_lists_and_serves_tools(settings):
    env = {**os.environ, "COPILOT_DB": str(settings.db_path)}
    params = StdioServerParameters(command=sys.executable, args=["-m", "copilot.mcp_server"], env=env)
    async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
        await session.initialize()
        listed = {t.name for t in (await session.list_tools()).tools}
        assert set(TOOL_NAMES) <= listed
        res = await session.call_tool("get_alert", {"alert_id": "A-0001"})
        assert not res.isError


async def test_toolbox_falls_back_to_direct_when_mcp_cannot_start(settings, monkeypatch):
    from dataclasses import replace

    from copilot import toolbox

    monkeypatch.setattr(toolbox.sys, "executable", sys.executable + "-missing")
    async with toolbox.open_toolbox(replace(settings, tool_transport="mcp", mcp_fallback_direct=True)) as box:
        assert isinstance(box, toolbox.DirectToolbox)


async def test_toolbox_fails_fast_when_fallback_disabled(settings, monkeypatch):
    from dataclasses import replace

    import pytest

    from copilot import toolbox

    monkeypatch.setattr(toolbox.sys, "executable", sys.executable + "-missing")
    with pytest.raises(BaseException):  # noqa: B017 - any start-up error must surface
        async with toolbox.open_toolbox(replace(settings, tool_transport="mcp", mcp_fallback_direct=False)):
            pass


async def test_toolbox_uses_real_mcp_server(settings):
    from dataclasses import replace

    from copilot import toolbox

    async with toolbox.open_toolbox(replace(settings, tool_transport="mcp", mcp_fallback_direct=False)) as box:
        assert isinstance(box, toolbox.MCPToolbox)
        assert (await box.call("get_alert", alert_id="A-0001"))["alert_id"] == "A-0001"
