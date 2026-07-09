"""MCP client adapter for Gmail customer-support tools.

The db-skill consumes one tool registry shape. This adapter hides MCP transport
details and exports Gmail MCP tools in the same shape as internal tool-service
tools.
"""

import json
import logging
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from ..config import settings

log = logging.getLogger(__name__)

GMAIL_MCP_TOOL_NAMES = {
    "draft_esim_installation_email",
    "send_esim_customer_email",
}


def is_gmail_mcp_tool(name: str) -> bool:
    return settings.gmail_mcp_enabled and name in GMAIL_MCP_TOOL_NAMES


def _model_to_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if hasattr(value, "model_dump"):
        return value.model_dump(by_alias=True, exclude_none=True)
    return {}


def _schema_from_tool(tool: Any) -> dict[str, Any]:
    schema = getattr(tool, "inputSchema", None)
    if schema is None:
        schema = getattr(tool, "input_schema", None)
    parsed = _model_to_dict(schema)
    return parsed or {"type": "object", "properties": {}}


def _result_to_dict(result: Any) -> dict[str, Any]:
    structured = getattr(result, "structuredContent", None)
    if structured is None:
        structured = getattr(result, "structured_content", None)
    if isinstance(structured, dict):
        return structured

    for item in getattr(result, "content", []) or []:
        text = getattr(item, "text", None)
        if not text:
            continue
        try:
            parsed = json.loads(text)
            return parsed if isinstance(parsed, dict) else {"value": parsed}
        except json.JSONDecodeError:
            return {"text": text}
    return {"status": "ok"}


async def list_gmail_mcp_tools() -> list[dict[str, Any]]:
    if not settings.gmail_mcp_enabled:
        return []
    try:
        async with streamablehttp_client(settings.gmail_mcp_url) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                response = await session.list_tools()
    except Exception as exc:
        log.warning("gmail mcp tools unavailable: %s", exc)
        return []

    tools: list[dict[str, Any]] = []
    for tool in response.tools:
        if tool.name not in GMAIL_MCP_TOOL_NAMES:
            continue
        input_schema = _schema_from_tool(tool)
        tools.append(
            {
                "name": tool.name,
                "description": tool.description or "",
                "input_schema": input_schema,
                "output_schema": {"type": "object"},
                "allowed_roles": ["user", "admin"],
                "source": "gmail-mcp",
                "openai_tool": {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description or "",
                        "parameters": input_schema,
                    },
                },
            }
        )
    return tools


async def execute_gmail_mcp_tool(name: str, params: dict[str, Any]) -> dict[str, Any]:
    if not is_gmail_mcp_tool(name):
        raise ValueError(f"not a Gmail MCP tool: {name}")
    async with streamablehttp_client(settings.gmail_mcp_url) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(name, arguments=params)
    return _result_to_dict(result)
