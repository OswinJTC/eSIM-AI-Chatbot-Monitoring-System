from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..services.tool_execution_service import ExecuteRequest, ToolExecutionService

router = APIRouter(tags=["tools"])
service = ToolExecutionService()


@router.get("/tools")
async def list_tools() -> dict:
    return service.list_tools()


@router.post("/tools/{name}/execute")
async def execute(
    name: str,
    body: ExecuteRequest,
    session: AsyncSession = Depends(get_session),
) -> dict:
    return await service.execute(name, body, session)
