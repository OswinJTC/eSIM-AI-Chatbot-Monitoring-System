from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class AdminDataRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_rows(self, table: str, limit: int = 100) -> list[dict]:
        sql = self._select_sql(table) + " ORDER BY created_at DESC LIMIT :limit"
        rows = (await self._session.execute(text(sql), {"limit": limit})).mappings().all()
        return [self._public(table, dict(row)) for row in rows]

    async def get_row(self, table: str, row_id: str) -> dict | None:
        rows = (
            await self._session.execute(
                text(self._select_sql(table) + " WHERE id::text = :id"),
                {"id": row_id},
            )
        ).mappings().all()
        return self._public(table, dict(rows[0])) if rows else None

    async def create_row(self, table: str, data: dict[str, Any]) -> dict:
        cols = list(data.keys())
        values = [f":{col}" for col in cols]
        sql = f"""
            INSERT INTO {table} ({", ".join(cols)})
            VALUES ({", ".join(values)})
            RETURNING *
        """
        row = (await self._session.execute(text(sql), data)).mappings().first()
        await self._session.commit()
        return self._public(table, dict(row))

    async def update_row(self, table: str, row_id: str, data: dict[str, Any]) -> dict | None:
        if not data:
            return await self.get_row(table, row_id)
        assignments = [f"{col} = :{col}" for col in data]
        if table == "esim_products":
            assignments.append("updated_at = NOW()")
        sql = f"""
            UPDATE {table}
            SET {", ".join(assignments)}
            WHERE id::text = :id
            RETURNING *
        """
        params = {**data, "id": row_id}
        row = (await self._session.execute(text(sql), params)).mappings().first()
        await self._session.commit()
        return self._public(table, dict(row)) if row else None

    async def delete_row(self, table: str, row_id: str) -> bool:
        result = await self._session.execute(
            text(f"DELETE FROM {table} WHERE id::text = :id"),
            {"id": row_id},
        )
        await self._session.commit()
        return result.rowcount > 0

    @staticmethod
    def _select_sql(table: str) -> str:
        if table == "users":
            return (
                "SELECT id, email, name, role, avatar_storage_key, created_at "
                "FROM users"
            )
        return f"SELECT * FROM {table}"

    @staticmethod
    def _public(table: str, row: dict[str, Any]) -> dict:
        out = {}
        for key, value in row.items():
            if key == "password_hash":
                continue
            if hasattr(value, "isoformat"):
                out[key] = value.isoformat()
            elif isinstance(value, Decimal):
                out[key] = float(value)
            else:
                out[key] = str(value) if key.endswith("id") and value is not None else value
        if table == "users":
            out["avatar_url"] = f"/user/avatar/{out['id']}" if out.get("avatar_storage_key") else None
        return out
