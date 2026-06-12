from fastapi import HTTPException, status

from ..repositories.conversation_repository import ConversationRepository


class ConversationService:
    def __init__(self, conversations: ConversationRepository) -> None:
        self._conversations = conversations

    async def get_conversation(self, conversation_id: str, user: dict) -> dict:
        owner_id = await self._conversations.owner_id(conversation_id)
        if owner_id is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "conversation not found")
        if await self._conversations.is_expired(conversation_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "conversation expired")
        if owner_id != user["sub"] and user.get("role") != "admin":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "not your conversation")

        return {
            "id": conversation_id,
            "messages": await self._conversations.messages(conversation_id),
        }
