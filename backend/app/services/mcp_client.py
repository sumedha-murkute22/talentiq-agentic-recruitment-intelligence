"""Real MCP Client wrapper using the official Python MCP SDK.

Provides tool discovery (`list_tools`) and structured invocation (`call_tool`)
directly against the TalentIQ FastMCP server instance.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

from app.services.mcp_server import mcp


async def discover_mcp_tools() -> List[Dict[str, Any]]:
    """Discover all registered tools directly from the official FastMCP server."""
    tools = await mcp.list_tools()
    return [
        {
            "name": t.name,
            "description": t.description or "",
            "input_schema": getattr(t, "input_schema", None) or getattr(t, "inputSchema", {}) or {},
        }
        for t in tools
    ]


async def invoke_mcp_tool(tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Invoke a tool through the official MCPServer dispatcher and parse structured output."""
    result = await mcp.call_tool(tool_name, arguments)
    # mcp 2.x returns CallToolResult with .content list; older versions return tuple/list
    blocks = getattr(result, "content", None)
    if blocks is None:
        blocks = result[0] if isinstance(result, tuple) else result
    if isinstance(blocks, (list, tuple)) and blocks:
        first = blocks[0]
        raw_text = getattr(first, "text", None)
        if raw_text is None and isinstance(first, dict):
            raw_text = first.get("text")
        if raw_text is not None:
            try:
                return {"tool_name": tool_name, "result": json.loads(raw_text)}
            except Exception:
                return {"tool_name": tool_name, "result": raw_text}
    if isinstance(result, str):
        try:
            return {"tool_name": tool_name, "result": json.loads(result)}
        except Exception:
            return {"tool_name": tool_name, "result": result}
    return {"tool_name": tool_name, "result": result}
