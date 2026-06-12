from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Protocol


@dataclass
class SkillContext:
    request_id: str
    user_id: str
    conversation_id: str
    message: str
    history: list[dict] = field(default_factory=list)  # prior turns from conversation
    skill_instructions: str = ""


@dataclass
class SkillResult:
    strategy: str          # "rag" | "db" | "chatting"
    answer: str
    citations: list[dict] = field(default_factory=list)
    tool_calls: list[dict] = field(default_factory=list)
    token_usage: dict[str, Any] | None = None


class Skill(Protocol):
    name: str
    description: str

    async def stream(self, ctx: SkillContext) -> AsyncIterator[dict]:
        """Yield events: {type, value}. Implementations may default to non-stream + emit one token."""
        ...
