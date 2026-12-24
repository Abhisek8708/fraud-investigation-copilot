# ADR 0003: Expose tools through an MCP server

**Status:** accepted

## Context
Tools could be plain Python functions bound to the agent. Enterprises increasingly standardise tool access so the same tools serve several agents and clients with one access policy.

## Decision
Implement tools once in `copilot/tools.py` and serve them with FastMCP over stdio (`copilot/mcp_server.py`). The workflow uses an MCP client session per investigation by default (`TOOL_TRANSPORT=mcp`); tests and bulk runs can use direct calls (`TOOL_TRANSPORT=direct`) with identical results.

## Consequences
The same server works with Claude Desktop, IDEs or other agents. Each investigation spawns a server process (about 1 second); in production the server would run as a long-lived service over streamable HTTP.
