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
