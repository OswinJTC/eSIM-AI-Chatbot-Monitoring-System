from pydantic import BaseModel, Field
from fastapi import APIRouter

from ..clients.tool_service import ToolServiceClient
from ..config import settings

router = APIRouter(prefix="/support", tags=["internal-support"])
tools = ToolServiceClient(settings.tool_service_url)


class SupportTicketCommand(BaseModel):
    user_id: str
    subject: str
    description: str
    priority: str = Field("normal", pattern="^(low|normal|high|urgent)$")
    caller_role: str = "user"


@router.post("/tickets")
async def create_ticket(body: SupportTicketCommand) -> dict:
    return await tools.execute_tool(
        "create_support_ticket",
        params={
            "user_id": body.user_id,
            "subject": body.subject,
            "description": body.description,
            "priority": body.priority,
        },
        caller_role=body.caller_role,
    )
