from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import current_user
from ..db import get_session
from ..repositories.conversation_repository import ConversationRepository
from ..services.conversation_service import ConversationService

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get("/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    user: dict = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    return await ConversationService(ConversationRepository(session)).get_conversation(
        conversation_id,
        user,
    )
