"""chatting-skill: simple LLM passthrough for greetings, smalltalk, off-topic."""

from typing import AsyncIterator

from app.skills.base import SkillContext
from app.kafka_producer import emit_event
from app.observability import LlmCallName
from app.services.chat_memory_manager import build_chat_memory_plan


async def _emit_chat_memory_applied(ctx: SkillContext, payload: dict) -> None:
    await emit_event(
        "chat_memory_applied",
        payload,
        request_id=ctx.request_id,
        user_id=ctx.user_id,
        conversation_id=ctx.conversation_id,
    )


class ChattingSkill:
    name = "chatting-skill"
    description = "Greetings, small talk, and off-topic questions that don't need data lookups."

    def __init__(self, *, llm_client) -> None:
        self._llm = llm_client

    async def stream(self, ctx: SkillContext) -> AsyncIterator[dict]:
        memory_plan = build_chat_memory_plan(ctx)
        await _emit_chat_memory_applied(ctx, memory_plan.trace_payload)

        yield {"type": "strategy", "value": "chatting"}
        yield {"type": "chat_memory", "value": memory_plan.trace_payload}
        async for event in self._client().chat_stream_events(
            memory_plan.messages,
            temperature=0.6,
            max_tokens=200,
            request_id=ctx.request_id,
            user_id=ctx.user_id,
            conversation_id=ctx.conversation_id,
            call_name=LlmCallName.CHAT_FALLBACK_RESPONSE,
        ):
            yield event
        yield {"type": "done"}

    def _client(self):
        if self._llm is None:
            raise RuntimeError("LLM client has not been injected")
        return self._llm


def create_skill(*, llm_client) -> ChattingSkill:
    return ChattingSkill(llm_client=llm_client)
