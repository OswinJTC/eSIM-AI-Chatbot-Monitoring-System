from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find_profiles_by_ids(self, user_ids: list[str]) -> dict[str, dict]:
        ids = sorted({uid for uid in user_ids if uid})
        if not ids:
            return {}
        rows = (
            await self._session.execute(
                text(
                    "SELECT id::text AS id, name, avatar_storage_key "
                    "FROM users WHERE id::text = ANY(:ids)"
                ),
                {"ids": ids},
            )
        ).all()
        return {
            row.id: {
                "name": row.name,
                "avatar_url": f"/user/avatar/{row.id}" if row.avatar_storage_key else None,
            }
            for row in rows
        }
