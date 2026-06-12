from __future__ import annotations

import json
import logging
from typing import Any

import grpc
from fastapi import HTTPException, status

from .config import settings
from .db import SessionLocal
from .grpc import tool_service_pb2, tool_service_pb2_grpc
from .services.tool_execution_service import ExecuteRequest, ToolExecutionService

log = logging.getLogger(__name__)


def _http_to_grpc_status(status_code: int) -> grpc.StatusCode:
    if status_code == status.HTTP_400_BAD_REQUEST:
        return grpc.StatusCode.INVALID_ARGUMENT
    if status_code == status.HTTP_401_UNAUTHORIZED:
        return grpc.StatusCode.UNAUTHENTICATED
    if status_code == status.HTTP_403_FORBIDDEN:
        return grpc.StatusCode.PERMISSION_DENIED
    if status_code == status.HTTP_404_NOT_FOUND:
        return grpc.StatusCode.NOT_FOUND
    if status_code == status.HTTP_422_UNPROCESSABLE_ENTITY:
        return grpc.StatusCode.INVALID_ARGUMENT
    return grpc.StatusCode.INTERNAL


def _error_detail(exc: Exception) -> str:
    if isinstance(exc, HTTPException):
        return json.dumps(exc.detail, default=str) if not isinstance(exc.detail, str) else exc.detail
    return str(exc)


class ToolGrpcService(tool_service_pb2_grpc.ToolServiceServicer):
    def __init__(self, service: ToolExecutionService | None = None) -> None:
        self._service = service or ToolExecutionService()

    async def ListTools(self, request, context):
        tools = self._service.list_tools()["tools"]
        return tool_service_pb2.ListToolsResponse(
            tools_json=[json.dumps(tool, default=str) for tool in tools],
        )

    async def ExecuteTool(self, request, context):
        try:
            params: dict[str, Any] = json.loads(request.params_json or "{}")
            if not isinstance(params, dict):
                raise ValueError("params_json must decode to a JSON object")
            body = ExecuteRequest(
                params=params,
                caller_role=request.caller_role or "user",
            )
            async with SessionLocal() as session:
                result = await self._service.execute(request.name, body, session)
            return tool_service_pb2.ExecuteToolResponse(
                result_json=json.dumps(result, default=str),
            )
        except HTTPException as exc:
            await context.abort(_http_to_grpc_status(exc.status_code), _error_detail(exc))
        except (json.JSONDecodeError, ValueError) as exc:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(exc))
        except Exception as exc:
            log.exception("tool gRPC execution failed")
            await context.abort(grpc.StatusCode.INTERNAL, _error_detail(exc))


async def start_grpc_server() -> grpc.aio.Server:
    server = grpc.aio.server()
    tool_service_pb2_grpc.add_ToolServiceServicer_to_server(ToolGrpcService(), server)
    bind_addr = f"0.0.0.0:{settings.grpc_port}"
    server.add_insecure_port(bind_addr)
    await server.start()
    log.info("tool-service gRPC server listening on %s", bind_addr)
    return server
