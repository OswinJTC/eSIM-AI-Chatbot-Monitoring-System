from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find_auth_by_email(self, email: str):
        return (
            await self._session.execute(
                text("SELECT id, password_hash, role FROM users WHERE email = :email"),
                {"email": email},
            )
        ).first()

    async def find_auth_by_id(self, user_id: str):
        return (
            await self._session.execute(
                text("SELECT id, password_hash, role FROM users WHERE id = :id"),
                {"id": user_id},
            )
        ).first()

    async def find_profile_by_id(self, user_id: str):
        return (
            await self._session.execute(
                text(
                    "SELECT id, email, name, role, avatar_storage_key, created_at "
                    "FROM users WHERE id = :id"
                ),
                {"id": user_id},
            )
        ).first()

    async def update_avatar_key(self, user_id: str, storage_key: str) -> None:
        await self._session.execute(
            text("UPDATE users SET avatar_storage_key = :key WHERE id = :id"),
            {"id": user_id, "key": storage_key},
        )
        await self._session.commit()

    async def update_profile(self, user_id: str, *, email: str | None, name: str | None) -> None:
        updates = {}
        if email is not None:
            updates["email"] = email
        if name is not None:
            updates["name"] = name
        if not updates:
            return
        assignments = ", ".join(f"{key} = :{key}" for key in updates)
        await self._session.execute(
            text(f"UPDATE users SET {assignments} WHERE id = :id"),
            {**updates, "id": user_id},
        )
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()

    async def update_password_hash(self, user_id: str, password_hash: str) -> None:
        await self._session.execute(
            text("UPDATE users SET password_hash = :password_hash WHERE id = :id"),
            {"id": user_id, "password_hash": password_hash},
        )
        await self._session.commit()

    async def find_avatar_key(self, user_id: str) -> str | None:
        row = (
            await self._session.execute(
                text("SELECT avatar_storage_key FROM users WHERE id = :id"),
                {"id": user_id},
            )
        ).first()
        return row.avatar_storage_key if row else None
