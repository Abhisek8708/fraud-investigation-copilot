"""MCP server exposing the investigation tools over stdio.

Run standalone:  python -m copilot.mcp_server
Any MCP client (the copilot itself, Claude Desktop, an IDE) can connect to it.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from copilot import tools
from copilot.config import get_settings
from copilot.db import read_engine

mcp = FastMCP("fraud-investigation-tools", log_level="WARNING")
_engine = None


def _eng():
    global _engine
    if _engine is None:
        _engine = read_engine(get_settings().db_path)
    return _engine


@mcp.tool()
def get_alert(alert_id: str) -> dict:
    """Alert record: score, status, linked transaction id and the model's top reasons."""
    return tools.get_alert(_eng(), alert_id)


@mcp.tool()
def get_transaction(txn_id: str) -> dict:
    """Transaction details with merchant, masked card, customer home country, device and IP country."""
    return tools.get_transaction(_eng(), txn_id)


@mcp.tool()
def get_card_history(card_id: str, as_of: str, hours: int = 72) -> dict:
    """Card activity in the `hours` before `as_of` (ISO timestamp): velocity, devices, countries."""
    return tools.get_card_history(_eng(), card_id, as_of, hours)


@mcp.tool()
def get_linked_entities(card_id: str) -> dict:
    """Cards linked to this card through shared devices or disposable email domains."""
    return tools.get_linked_entities(_eng(), card_id)


@mcp.tool()
def get_model_reasons(alert_id: str) -> dict:
    """Plain-language reasons behind the alert score."""
    return tools.get_model_reasons(_eng(), alert_id)


if __name__ == "__main__":
    mcp.run()
