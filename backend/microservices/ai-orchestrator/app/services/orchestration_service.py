import json
from typing import AsyncIterator

from ..clients.llm import OpenAICompatibleLLMClient
from ..skills.base import SkillContext
from ..skills.dispatcher import get as get_skill
from ..skills.loader import load_one
from ..skills.router import route


class OrchestrationService:
    def __init__(self, llm_client: OpenAICompatibleLLMClient) -> None:
        self._llm = llm_client

    async def stream(
        self,
        *,
        request_id: str,
        user_id: str,
        conversation_id: str,
        message: str,
        history: list[dict],
    ) -> AsyncIterator[str]:
        skill_name, reason, matched_skills, skill, ctx = await self._resolve_skill(
            request_id=request_id,
            user_id=user_id,
            conversation_id=conversation_id,
            message=message,
            history=history,
        )
        yield json.dumps(
            {"type": "router", "skill": skill_name, "matched_skills": matched_skills, "reason": reason}
        ) + "\n"
        if len(set(matched_skills)) > 1:
            yield json.dumps({"type": "strategy", "value": "multi_intent"}) + "\n"
            yield json.dumps(
                {
                    "type": "token",
                    "value": (
                        "我偵測到你這次同時提出多個不同類型的請求。"
                        "請先拆成一個問題，我再幫你處理。"
                    ),
                }
            ) + "\n"
            yield json.dumps({"type": "done"}) + "\n"
            return
        async for event in skill.stream(ctx):
            yield json.dumps(event) + "\n"

    async def _resolve_skill(
        self,
        *,
        request_id: str,
        user_id: str,
        conversation_id: str,
        message: str,
        history: list[dict],
    ):
        decision = await route(
            message,
            llm_client=self._llm,
            history=history,
            request_id=request_id,
            user_id=user_id,
            conversation_id=conversation_id,
        )
        skill_name = decision.skill
        skill = get_skill(skill_name, llm_client=self._llm)
        skill_meta = load_one(skill_name)
        ctx = SkillContext(
            request_id=request_id,
            user_id=user_id,
            conversation_id=conversation_id,
            message=message,
            history=history,
            skill_instructions=skill_meta.instructions if skill_meta else "",
        )
        return skill_name, decision.reason, decision.matched_skills, skill, ctx
