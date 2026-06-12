from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from pydantic import BaseModel

from ...auth import hash_password
from .repository import AdminDataRepository


class AdminDataService:
    TABLES = {
        "users": "users",
        "esim-profiles": "esim_profiles",
        "orders": "orders",
        "esim-products": "esim_products",
    }

    def __init__(self, repo: AdminDataRepository) -> None:
        self._repo = repo

    async def list_rows(self, resource: str, limit: int = 100) -> dict:
        table = self._table(resource)
        return {"items": await self._repo.list_rows(table, limit)}

    async def get_row(self, resource: str, row_id: str) -> dict:
        table = self._table(resource)
        row_id = self._uuid_for_route(resource, row_id)
        row = await self._repo.get_row(table, row_id)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"{resource} not found")
        return row

    async def create_row(self, resource: str, body: BaseModel) -> dict:
        table = self._table(resource)
        data = self._normalize_uuid_fields(resource, self._body(body))
        if resource == "users":
            password = data.pop("password")
            data["password_hash"] = hash_password(password)
        return await self._repo.create_row(table, data)

    async def update_row(self, resource: str, row_id: str, body: BaseModel) -> dict:
        table = self._table(resource)
        row_id = self._uuid_for_route(resource, row_id)
        data = self._normalize_uuid_fields(resource, self._body(body))
        if resource == "users" and "password" in data:
            password = data.pop("password")
            data["password_hash"] = hash_password(password)
        row = await self._repo.update_row(table, row_id, data)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"{resource} not found")
        return row

    async def delete_row(self, resource: str, row_id: str) -> dict:
        table = self._table(resource)
        row_id = self._uuid_for_route(resource, row_id)
        deleted = await self._repo.delete_row(table, row_id)
        if not deleted:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"{resource} not found")
        return {"deleted": True, "id": row_id}

    @classmethod
    def _table(cls, resource: str) -> str:
        table = cls.TABLES.get(resource)
        if not table:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"unknown resource {resource}")
        return table

    @staticmethod
    def _body(body: BaseModel) -> dict:
        return body.model_dump(exclude_none=True)

    @staticmethod
    def _uuid_for_route(resource: str, value: str) -> str:
        if resource not in {"users", "esim-profiles", "orders", "esim-products"}:
            return value
        return str(AdminDataService._parse_uuid(value, "id"))

    @staticmethod
    def _normalize_uuid_fields(resource: str, data: dict[str, Any]) -> dict[str, Any]:
        uuid_fields_by_resource = {
            "esim-profiles": {"user_id"},
            "orders": {"user_id"},
        }
        for field in uuid_fields_by_resource.get(resource, set()):
            if field in data:
                data[field] = str(AdminDataService._parse_uuid(data[field], field))
        return data

    @staticmethod
    def _parse_uuid(value: Any, field: str) -> UUID:
        try:
            return value if isinstance(value, UUID) else UUID(str(value))
        except (TypeError, ValueError):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                f"{field} must be a UUID",
            ) from None
