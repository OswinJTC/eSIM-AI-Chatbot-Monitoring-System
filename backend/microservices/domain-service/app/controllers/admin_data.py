from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..domain.admin_data.repository import AdminDataRepository
from ..domain.admin_data.service import AdminDataService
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

router = APIRouter(prefix="/admin/data", tags=["internal-admin-data"])


def _service(session: AsyncSession) -> AdminDataService:
    return AdminDataService(AdminDataRepository(session))


CREATE_MODELS: dict[str, type[BaseModel]] = {
    "users": AdminUserCreate,
    "esim-profiles": AdminEsimProfileCreate,
    "orders": AdminOrderCreate,
    "esim-products": AdminEsimProductCreate,
}

UPDATE_MODELS: dict[str, type[BaseModel]] = {
    "users": AdminUserUpdate,
    "esim-profiles": AdminEsimProfileUpdate,
    "orders": AdminOrderUpdate,
    "esim-products": AdminEsimProductUpdate,
}


def _model_for(models: dict[str, type[BaseModel]], resource: str) -> type[BaseModel]:
    model = models.get(resource)
    if model is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"unknown resource {resource}")
    return model


@router.get("/{resource}")
async def list_rows(
    resource: str,
    limit: int = 100,
    session: AsyncSession = Depends(get_session),
) -> dict:
    return await _service(session).list_rows(resource, limit)


@router.post("/{resource}")
async def create_row(
    resource: str,
    body: dict,
    session: AsyncSession = Depends(get_session),
) -> dict:
    parsed = _model_for(CREATE_MODELS, resource).model_validate(body)
    return await _service(session).create_row(resource, parsed)


@router.get("/{resource}/{row_id}")
async def get_row(
    resource: str,
    row_id: str,
    session: AsyncSession = Depends(get_session),
) -> dict:
    return await _service(session).get_row(resource, row_id)


@router.patch("/{resource}/{row_id}")
async def update_row(
    resource: str,
    row_id: str,
    body: dict,
    session: AsyncSession = Depends(get_session),
) -> dict:
    parsed = _model_for(UPDATE_MODELS, resource).model_validate(body)
    return await _service(session).update_row(resource, row_id, parsed)


@router.delete("/{resource}/{row_id}")
async def delete_row(
    resource: str,
    row_id: str,
    session: AsyncSession = Depends(get_session),
) -> dict:
    return await _service(session).delete_row(resource, row_id)
