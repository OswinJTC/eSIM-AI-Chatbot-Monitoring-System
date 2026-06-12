from fastapi import APIRouter

from ..clients.tool_service import ToolServiceClient
from ..config import settings

router = APIRouter(prefix="/orders", tags=["internal-orders"])
tools = ToolServiceClient(settings.tool_service_url)


@router.get("")
async def list_orders(user_id: str, caller_role: str = "user") -> dict:
    return await tools.execute_tool(
        "get_order_history",
        params={"user_id": user_id},
        caller_role=caller_role,
    )
