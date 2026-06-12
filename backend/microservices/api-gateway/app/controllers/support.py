from fastapi import APIRouter, Depends

from ..auth import current_user
from ..clients.domain_service import DomainServiceClient
from ..config import settings
from ..models import TicketCreate

router = APIRouter(prefix="/support", tags=["support"])
domain = DomainServiceClient(settings.domain_service_url)


@router.post("/tickets")
async def create_ticket(body: TicketCreate, user: dict = Depends(current_user)) -> dict:
    return await domain.post(
        "/support/tickets",
        json={
            "user_id": user["sub"],
            "subject": body.subject,
            "description": body.description,
            "priority": body.priority,
            "caller_role": user.get("role", "user"),
        },
    )
