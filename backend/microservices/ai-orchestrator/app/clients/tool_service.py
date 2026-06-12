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


async def list_tools() -> list[dict]:
    async with grpc.aio.insecure_channel(settings.tool_service_grpc_target) as channel:
        stub = tool_service_pb2_grpc.ToolServiceStub(channel)
        response = await stub.ListTools(
            tool_service_pb2.ListToolsRequest(),
            timeout=5.0,
        )
    return [json.loads(row) for row in response.tools_json]


async def execute_tool(name: str, params: dict[str, Any], caller_role: str = "user") -> dict:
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
