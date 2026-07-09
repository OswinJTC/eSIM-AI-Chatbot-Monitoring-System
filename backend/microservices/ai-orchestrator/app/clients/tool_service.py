"""gRPC client for tool-service.

The orchestrator never talks to Postgres directly. Data access goes through
registered tools, so we get auditing + RBAC while keeping the service boundary
explicit.
"""

import json
from typing import Any

import grpc

from app.grpc import tool_service_pb2, tool_service_pb2_grpc
from ..config import settings
from .gmail_mcp import execute_gmail_mcp_tool, is_gmail_mcp_tool, list_gmail_mcp_tools


async def list_tools() -> list[dict]:
    async with grpc.aio.insecure_channel(settings.tool_service_grpc_target) as channel:
        stub = tool_service_pb2_grpc.ToolServiceStub(channel)
        response = await stub.ListTools(
            tool_service_pb2.ListToolsRequest(),
            timeout=5.0,
        )
    internal_tools = [json.loads(row) for row in response.tools_json]
    return internal_tools + await list_gmail_mcp_tools()


async def execute_tool(name: str, params: dict[str, Any], caller_role: str = "user") -> dict:
    if is_gmail_mcp_tool(name):
        return await execute_gmail_mcp_tool(name, params)

    async with grpc.aio.insecure_channel(settings.tool_service_grpc_target) as channel:
        stub = tool_service_pb2_grpc.ToolServiceStub(channel)
        response = await stub.ExecuteTool(
            tool_service_pb2.ExecuteToolRequest(
                name=name,
                params_json=json.dumps(params, default=str),
                caller_role=caller_role,
            ),
            timeout=15.0,
        )
    return json.loads(response.result_json)
