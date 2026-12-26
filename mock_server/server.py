"""Mock PubMatic Deal Troubleshooting MCP Server (microservice)."""

from __future__ import annotations

import asyncio
import os
from typing import Any

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from mock_server.rules import evaluate_rules, load_deals

mcp = MCPServer(
    name="pubmatic-deal-troubleshooting-mock",
    description="Mock PubMatic Deal Troubleshooting MCP server serving synthetic deal diagnoses.",
)

_DEALS_CACHE: dict[str, dict[str, Any]] | None = None


def get_deals() -> dict[str, dict[str, Any]]:
    global _DEALS_CACHE
    if _DEALS_CACHE is None:
        _DEALS_CACHE = load_deals()
    return _DEALS_CACHE


@mcp.tool(name="deal_troubleshooting")
async def deal_troubleshooting(deal_id: str, delay_ms: int | None = None) -> dict[str, Any]:
    """Diagnose an advertising deal by ID and return deal_info, performance_summary, and root_causes."""
    effective_delay = delay_ms if delay_ms is not None else int(os.getenv("MOCK_DELAY_MS", "0"))
    if effective_delay > 0:
        await asyncio.sleep(effective_delay / 1000.0)

    fail_ids = {
        item.strip()
        for item in os.getenv("MOCK_FAIL_DEAL_IDS", "").split(",")
        if item.strip()
    }
    if deal_id in fail_ids:
        raise RuntimeError(f"Simulated upstream failure for deal '{deal_id}'")

    deals = get_deals()
    deal = deals.get(deal_id)
    if deal is None:
        raise ValueError(f"Deal '{deal_id}' not found")

    return evaluate_rules(deal)


def create_app():
    """Create the Starlette ASGI app for Streamable HTTP MCP transport."""
    return mcp.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )


if __name__ == "__main__":
    host = os.getenv("MCP_HOST", "0.0.0.0")
    port = int(os.getenv("MCP_PORT", "8001"))
    uvicorn.run(create_app(), host=host, port=port)
