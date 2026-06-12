import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

CONVERSATION_TTL = timedelta(minutes=5)


class ConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def ensure_conversation(self, user_id: str, conversation_id: Optional[str]) -> str:
        if conversation_id:
            row = (
                await self._session.execute(
                    text(
                        """
                        SELECT
                            c.user_id,
                            COALESCE(MAX(m.created_at), c.created_at) AS last_activity_at
                        FROM conversations c
                        LEFT JOIN messages m ON m.conversation_id = c.id
                        WHERE c.id = :id
                        GROUP BY c.id, c.user_id, c.created_at
                        """
                    ),
                    {"id": conversation_id},
                )
            ).first()
            if row and str(row.user_id) == user_id and row.last_activity_at + CONVERSATION_TTL > self._now():
                return conversation_id
        new_id = str(uuid.uuid4())
        await self._session.execute(
            text(
                "INSERT INTO conversations (id, user_id, created_at) "
                "VALUES (:id, :user_id, NOW())"
            ),
            {"id": new_id, "user_id": user_id},
        )
        await self._session.commit()
        return new_id

    async def expires_at(self, conversation_id: str) -> str | None:
        row = (
            await self._session.execute(
                text(
                    """
                    SELECT COALESCE(MAX(m.created_at), c.created_at) AS last_activity_at
                    FROM conversations c
                    LEFT JOIN messages m ON m.conversation_id = c.id
                    WHERE c.id = :id
                    GROUP BY c.id, c.created_at
                    """
                ),
                {"id": conversation_id},
            )
        ).first()
        if row is None:
            return None
        return (row.last_activity_at + CONVERSATION_TTL).isoformat()

    async def is_expired(self, conversation_id: str) -> bool:
        row = (
            await self._session.execute(
                text(
                    """
                    SELECT COALESCE(MAX(m.created_at), c.created_at) AS last_activity_at
                    FROM conversations c
                    LEFT JOIN messages m ON m.conversation_id = c.id
                    WHERE c.id = :id
                    GROUP BY c.id, c.created_at
                    """
                ),
                {"id": conversation_id},
            )
        ).first()
        return row is None or row.last_activity_at + CONVERSATION_TTL <= self._now()

    async def persist_message(self, conversation_id: str, role: str, content: str) -> None:
        await self._session.execute(
            text(
                "INSERT INTO messages (id, conversation_id, role, content, created_at) "
                "VALUES (:id, :cid, :role, :content, NOW())"
            ),
            {
                "id": str(uuid.uuid4()),
                "cid": conversation_id,
                "role": role,
                "content": content,
            },
        )
        await self._session.commit()

    async def recent_history(self, conversation_id: str, limit: int = 10) -> list[dict]:
        rows = (
            await self._session.execute(
                text(
                    "SELECT role, content FROM messages "
                    "WHERE conversation_id = :cid "
                    "ORDER BY created_at DESC LIMIT :lim"
                ),
                {"cid": conversation_id, "lim": limit},
            )
        ).all()
        return [{"role": row[0], "content": row[1]} for row in reversed(rows)]

    async def owner_id(self, conversation_id: str) -> str | None:
        row = (
            await self._session.execute(
                text("SELECT user_id FROM conversations WHERE id = :id"),
                {"id": conversation_id},
            )
        ).first()
        return str(row.user_id) if row else None

    async def messages(self, conversation_id: str) -> list[dict]:
        rows = (
            await self._session.execute(
                text(
                    "SELECT id, role, content, created_at FROM messages "
                    "WHERE conversation_id = :cid ORDER BY created_at ASC"
                ),
                {"cid": conversation_id},
            )
        ).all()
        return [
            {
                "id": str(row.id),
                "role": row.role,
                "content": row.content,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]

    @staticmethod
    def _now():
        return datetime.now(timezone.utc)
