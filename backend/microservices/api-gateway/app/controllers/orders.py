from fastapi import APIRouter, Depends

from ..auth import current_user
from ..clients.domain_service import DomainServiceClient
from ..config import settings

router = APIRouter(prefix="/orders", tags=["orders"])
domain = DomainServiceClient(settings.domain_service_url)


@router.get("")
async def list_orders(user: dict = Depends(current_user)) -> dict:
    return await domain.get(
        "/orders",
        params={"user_id": user["sub"], "caller_role": user.get("role", "user")},
    )
