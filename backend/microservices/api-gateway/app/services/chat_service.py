import json
import time
import uuid
from typing import AsyncIterator

from ..clients.ai_orchestrator import AiOrchestratorClient
from ..config import settings
from ..kafka_producer import emit_event
from ..models import ChatRequest
from ..repositories.conversation_repository import ConversationRepository


class ChatService:
    def __init__(
        self,
        *,
        conversations: ConversationRepository,
        orchestrator: AiOrchestratorClient | None = None,
    ) -> None:
        self._conversations = conversations
        self._orchestrator = orchestrator or AiOrchestratorClient(settings.ai_orchestrator_url)

    async def stream(self, *, body: ChatRequest, user: dict, client_type: str) -> AsyncIterator[dict]:
        request_id = str(uuid.uuid4())
        conversation_id, history = await self._prepare_turn(
            body=body,
            user_id=user["sub"],
            request_id=request_id,
            client_type=client_type,
            ip=None,
        )
        started = time.time()

        yield {
            "event": "message",
            "data": json.dumps(
                {
                    "type": "ready",
                    "conversation_id": conversation_id,
                    "request_id": request_id,
                    "expires_at": await self._conversations.expires_at(conversation_id),
                }
            ),
        }

        full_text_parts: list[str] = []
        strategy: str | None = None
        token_usage: dict | None = None
        async for line in self._orchestrator.stream_orchestrate(
            {
                "request_id": request_id,
                "user_id": user["sub"],
                "conversation_id": conversation_id,
                "message": body.message,
                "history": history,
            }
        ):
            yield {"event": "message", "data": line}
            try:
                obj = json.loads(line)
            except Exception:
                continue
            if obj.get("type") == "token":
                full_text_parts.append(obj.get("value", ""))
            elif obj.get("type") == "strategy":
                strategy = obj.get("value")
            elif obj.get("type") == "usage":
                token_usage = obj.get("value")

        latency_ms = int((time.time() - started) * 1000)
        full_text = "".join(full_text_parts)
        if full_text:
            await self._conversations.persist_message(conversation_id, "assistant", full_text)
            await self._emit_response_generated(
                request_id=request_id,
                user_id=user["sub"],
                conversation_id=conversation_id,
                strategy=strategy,
                response_text=full_text,
                latency_ms=latency_ms,
                token_usage=token_usage,
            )

        yield {
            "event": "message",
            "data": json.dumps(
                {
                    "type": "done",
                    "latency_ms": latency_ms,
                    "token_usage": token_usage,
                    "expires_at": await self._conversations.expires_at(conversation_id),
                }
            ),
        }

    async def _prepare_turn(
        self,
        *,
        body: ChatRequest,
        user_id: str,
        request_id: str,
        client_type: str,
        ip: str | None,
    ) -> tuple[str, list[dict]]:
        conversation_id = await self._conversations.ensure_conversation(user_id, body.conversation_id)
        history = await self._conversations.recent_history(conversation_id, limit=40)
        await self._conversations.persist_message(conversation_id, "user", body.message)
        payload = {"query_text": body.message, "client_type": client_type}
        if ip is not None:
            payload["ip"] = ip
        await emit_event(
            "query_received",
            payload,
            request_id=request_id,
            user_id=user_id,
            conversation_id=conversation_id,
        )
        return conversation_id, history

    @staticmethod
    async def _emit_response_generated(
        *,
        request_id: str,
        user_id: str,
        conversation_id: str,
        strategy: str | None,
        response_text: str,
        latency_ms: int,
        token_usage: dict | None,
    ) -> None:
        await emit_event(
            "response_generated",
            {
                "strategy": strategy,
                "response_text": response_text,
                "latency_total_ms": latency_ms,
                "token_usage": token_usage,
            },
            request_id=request_id,
            user_id=user_id,
            conversation_id=conversation_id,
        )
