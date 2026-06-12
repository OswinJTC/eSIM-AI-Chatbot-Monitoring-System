from fastapi import APIRouter, Depends

from ..auth import current_user
from ..clients.domain_service import DomainServiceClient
from ..config import settings

router = APIRouter(prefix="/esim", tags=["esim"])
domain = DomainServiceClient(settings.domain_service_url)


@router.get("/status")
async def esim_status(user: dict = Depends(current_user)) -> dict:
    return await domain.get(
        "/esim/status",
        params={"user_id": user["sub"], "caller_role": user.get("role", "user")},
    )
