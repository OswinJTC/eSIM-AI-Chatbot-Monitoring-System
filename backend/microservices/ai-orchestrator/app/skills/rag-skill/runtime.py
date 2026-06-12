"""rag-skill: retrieve top-k chunks from Qdrant, ask LLM to answer grounded in them."""

from typing import AsyncIterator

from app.config import settings
from app.skills.base import SkillContext
from app.kafka_producer import emit_event
from app.observability import LlmCallName
from app.services.rag_context_manager import build_rag_context_plan
from app.services.rag_retrieval_service import retrieve


async def _emit_retrieval_done(ctx: SkillContext, chunks: list[dict]) -> None:
    await emit_event(
        "rag_retrieval_done",
        {
            "retrieved_doc_ids": [c["payload"].get("doc_id") for c in chunks],
            "top_k": settings.retrieval_top_k,
            "scores": [c["score"] for c in chunks],
        },
        request_id=ctx.request_id,
        user_id=ctx.user_id,
        conversation_id=ctx.conversation_id,
    )


async def _emit_context_budget_applied(ctx: SkillContext, payload: dict) -> None:
    await emit_event(
        "context_budget_applied",
        payload,
        request_id=ctx.request_id,
        user_id=ctx.user_id,
        conversation_id=ctx.conversation_id,
    )


class RagSkill:
    name = "rag-skill"
    description = "FAQ / how-to questions about eSIM service, plans, activation, troubleshooting."

    def __init__(self, *, llm_client) -> None:
        self._llm = llm_client

    async def stream(self, ctx: SkillContext) -> AsyncIterator[dict]:
        chunks = await retrieve(ctx.message)
        await _emit_retrieval_done(ctx, chunks)
        context_plan = build_rag_context_plan(ctx, chunks)
        await _emit_context_budget_applied(ctx, context_plan.trace_payload)

        yield {"type": "strategy", "value": "rag"}
        yield {
            "type": "retrieval",
            "value": [
                {"doc_id": c["payload"].get("doc_id"), "title": c["payload"].get("title"), "score": c["score"]}
                for c in chunks
            ],
        }
        yield {"type": "context_budget", "value": context_plan.trace_payload}
        async for event in self._client().chat_stream_events(
            context_plan.messages,
            temperature=0.2,
            request_id=ctx.request_id,
            user_id=ctx.user_id,
            conversation_id=ctx.conversation_id,
            call_name=LlmCallName.RAG_GROUNDED_RESPONSE,
        ):
            yield event
        yield {"type": "done"}

    def _client(self):
        if self._llm is None:
            raise RuntimeError("LLM client has not been injected")
        return self._llm


def create_skill(*, llm_client) -> RagSkill:
    return RagSkill(llm_client=llm_client)
