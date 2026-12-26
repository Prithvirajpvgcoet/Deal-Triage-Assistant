"""MCP client: the only backend module that knows how to reach the MCP server."""

from __future__ import annotations

import json
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.core.schemas import Diagnosis


class MCPClientError(RuntimeError):
    """Raised when the MCP server returns an error or invalid payload."""


class MCPClient:
    """Thin client wrapping the official MCP Python SDK Streamable HTTP transport."""

    def __init__(self, server_url: str, timeout: float = 10.0) -> None:
        self.server_url = server_url
        self.timeout = timeout

    async def diagnose(self, deal_id: str, delay_ms: int | None = None) -> Diagnosis:
        """Call the deal_troubleshooting MCP tool for a single deal ID."""
        arguments: dict[str, Any] = {"deal_id": deal_id}
        if delay_ms is not None:
            arguments["delay_ms"] = delay_ms

        async with streamable_http_client(self.server_url) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                result = await session.call_tool("deal_troubleshooting", arguments=arguments)

        if getattr(result, "is_error", False):
            msg_parts = [
                getattr(item, "text", str(item)) for item in (result.content or [])
            ]
            raise MCPClientError("; ".join(msg_parts) or f"MCP tool error for {deal_id}")

        payload: dict[str, Any] | None = None
        structured = getattr(result, "structured_content", None)
        if structured and isinstance(structured, dict):
            payload = structured
        else:
            for item in result.content or []:
                text = getattr(item, "text", None)
                if text:
                    payload = json.loads(text)
                    break

        if not payload:
            raise MCPClientError(f"Empty diagnosis payload for {deal_id}")

        return Diagnosis(
            deal_id=deal_id,
            deal_info=payload["deal_info"],
            performance_summary=payload["performance_summary"],
            root_causes=payload.get("root_causes", []),
        )
