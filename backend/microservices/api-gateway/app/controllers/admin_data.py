from fastapi import APIRouter, Depends

from ..auth import require_admin
from ..clients.domain_service import DomainServiceClient
from ..config import settings
from ..models import (
    AdminEsimProductCreate,
    AdminEsimProductUpdate,
    AdminEsimProfileCreate,
    AdminEsimProfileUpdate,
    AdminOrderCreate,
    AdminOrderUpdate,
    AdminUserCreate,
    AdminUserUpdate,
)

router = APIRouter(prefix="/admin/data", tags=["admin-data"])
domain = DomainServiceClient(settings.domain_service_url)


async def _list(resource: str, limit: int) -> dict:
    return await domain.get(f"/admin/data/{resource}", params={"limit": limit})


async def _create(resource: str, body) -> dict:
    return await domain.post(f"/admin/data/{resource}", json=body.model_dump(mode="json"))


async def _get(resource: str, row_id: str) -> dict:
    return await domain.get(f"/admin/data/{resource}/{row_id}")


async def _update(resource: str, row_id: str, body) -> dict:
    return await domain.patch(
        f"/admin/data/{resource}/{row_id}",
        json=body.model_dump(mode="json", exclude_none=True),
    )


async def _delete(resource: str, row_id: str) -> dict:
    return await domain.delete(f"/admin/data/{resource}/{row_id}")


@router.get("/users")
async def list_users(limit: int = 100, admin: dict = Depends(require_admin)) -> dict:
    return await _list("users", limit)


@router.post("/users")
async def create_user(body: AdminUserCreate, admin: dict = Depends(require_admin)) -> dict:
    return await _create("users", body)


@router.get("/users/{row_id}")
async def get_user(row_id: str, admin: dict = Depends(require_admin)) -> dict:
    return await _get("users", row_id)


@router.patch("/users/{row_id}")
async def update_user(
    row_id: str,
    body: AdminUserUpdate,
    admin: dict = Depends(require_admin),
) -> dict:
    return await _update("users", row_id, body)


@router.delete("/users/{row_id}")
async def delete_user(row_id: str, admin: dict = Depends(require_admin)) -> dict:
    return await _delete("users", row_id)


@router.get("/esim-profiles")
async def list_esim_profiles(limit: int = 100, admin: dict = Depends(require_admin)) -> dict:
    return await _list("esim-profiles", limit)


@router.post("/esim-profiles")
async def create_esim_profile(
    body: AdminEsimProfileCreate,
    admin: dict = Depends(require_admin),
) -> dict:
    return await _create("esim-profiles", body)


@router.get("/esim-profiles/{row_id}")
async def get_esim_profile(row_id: str, admin: dict = Depends(require_admin)) -> dict:
    return await _get("esim-profiles", row_id)


@router.patch("/esim-profiles/{row_id}")
async def update_esim_profile(
    row_id: str,
    body: AdminEsimProfileUpdate,
    admin: dict = Depends(require_admin),
) -> dict:
    return await _update("esim-profiles", row_id, body)


@router.delete("/esim-profiles/{row_id}")
async def delete_esim_profile(row_id: str, admin: dict = Depends(require_admin)) -> dict:
    return await _delete("esim-profiles", row_id)


@router.get("/orders")
async def list_orders(limit: int = 100, admin: dict = Depends(require_admin)) -> dict:
    return await _list("orders", limit)


@router.post("/orders")
async def create_order(body: AdminOrderCreate, admin: dict = Depends(require_admin)) -> dict:
    return await _create("orders", body)


@router.get("/orders/{row_id}")
async def get_order(row_id: str, admin: dict = Depends(require_admin)) -> dict:
    return await _get("orders", row_id)


@router.patch("/orders/{row_id}")
async def update_order(
    row_id: str,
    body: AdminOrderUpdate,
    admin: dict = Depends(require_admin),
) -> dict:
    return await _update("orders", row_id, body)


@router.delete("/orders/{row_id}")
async def delete_order(row_id: str, admin: dict = Depends(require_admin)) -> dict:
    return await _delete("orders", row_id)


@router.get("/esim-products")
async def list_esim_products(limit: int = 100, admin: dict = Depends(require_admin)) -> dict:
    return await _list("esim-products", limit)


@router.post("/esim-products")
async def create_esim_product(
    body: AdminEsimProductCreate,
    admin: dict = Depends(require_admin),
) -> dict:
    return await _create("esim-products", body)


@router.get("/esim-products/{row_id}")
async def get_esim_product(row_id: str, admin: dict = Depends(require_admin)) -> dict:
    return await _get("esim-products", row_id)


@router.patch("/esim-products/{row_id}")
async def update_esim_product(
    row_id: str,
    body: AdminEsimProductUpdate,
    admin: dict = Depends(require_admin),
) -> dict:
    return await _update("esim-products", row_id, body)


@router.delete("/esim-products/{row_id}")
async def delete_esim_product(row_id: str, admin: dict = Depends(require_admin)) -> dict:
    return await _delete("esim-products", row_id)

