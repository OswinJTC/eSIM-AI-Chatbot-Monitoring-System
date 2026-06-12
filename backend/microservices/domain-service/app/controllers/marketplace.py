from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..domain.marketplace.service import MarketplaceService

router = APIRouter(prefix="/marketplace", tags=["internal-marketplace"])


class PurchaseBody(BaseModel):
    user_id: str
    product_id: str


@router.get("/products")
async def products(session: AsyncSession = Depends(get_session)) -> dict:
    return await MarketplaceService(session).products()


@router.get("/account/{user_id}")
async def account(user_id: str, session: AsyncSession = Depends(get_session)) -> dict:
    return await MarketplaceService(session).account({"sub": user_id})


@router.post("/purchase")
async def purchase(body: PurchaseBody, session: AsyncSession = Depends(get_session)) -> dict:
    return await MarketplaceService(session).purchase({"sub": body.user_id}, body.product_id)

