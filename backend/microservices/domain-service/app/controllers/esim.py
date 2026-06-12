from fastapi import APIRouter

from ..clients.tool_service import ToolServiceClient
from ..config import settings

router = APIRouter(prefix="/esim", tags=["internal-esim"])
tools = ToolServiceClient(settings.tool_service_url)


@router.get("/status")
async def esim_status(user_id: str, caller_role: str = "user") -> dict:
    return await tools.execute_tool(
        "get_esim_status",
        params={"user_id": user_id},
        caller_role=caller_role,
    )
