from fastapi import APIRouter, Depends

from ..auth import current_user
from ..clients.domain_service import DomainServiceClient
from ..config import settings
from ..models import PurchaseRequest

router = APIRouter(prefix="/marketplace", tags=["marketplace"])
domain = DomainServiceClient(settings.domain_service_url)


@router.get("/products")
async def products(user: dict = Depends(current_user)) -> dict:
    return await domain.get("/marketplace/products")


@router.get("/account")
async def account(user: dict = Depends(current_user)) -> dict:
    return await domain.get(f"/marketplace/account/{user['sub']}")


@router.post("/purchase")
async def purchase(body: PurchaseRequest, user: dict = Depends(current_user)) -> dict:
    return await domain.post(
        "/marketplace/purchase",
        json={"user_id": user["sub"], "product_id": str(body.product_id)},
    )

