from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from ..auth import current_user
from ..db import get_session
from ..models import ChatRequest
from ..rate_limit import enforce_chat_rate_limit
from ..repositories.conversation_repository import ConversationRepository
from ..services.chat_service import ChatService

router = APIRouter(tags=["chat"])


def _chat_service(session: AsyncSession) -> ChatService:
    return ChatService(
        conversations=ConversationRepository(session),
    )


@router.post("/chat/stream")
async def chat_stream(
    body: ChatRequest,
    request: Request,
    user: dict = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> EventSourceResponse:
    await enforce_chat_rate_limit(request, user["sub"])
    return EventSourceResponse(
        _chat_service(session).stream(body=body, user=user, client_type="web")
    )
