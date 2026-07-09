"""Intent router. Uses the LLM as a classifier.

Only SKILL.md frontmatter name/description are used for routing. The markdown
body is injected later, after one skill has been selected.

Falls back to `chatting-skill` on any failure, so the chat path is never broken.
"""

import json
import logging
import re
from dataclasses import dataclass
from typing import Optional

from .. import prompts
from ..observability import LlmCallName
from .loader import SkillMeta, load_all

log = logging.getLogger(__name__)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


@dataclass(frozen=True)
class RouteDecision:
    skill: str
    reason: str
    matched_skills: list[str]


def _format_skills(metas: list[SkillMeta]) -> str:
    lines = []
    for m in metas:
        lines.append(f"- {m.name}: {m.description}")
    return "\n".join(lines)


def _format_history(history: list[dict] | None, limit: int = 4) -> str:
    rows = []
    for h in (history or [])[-limit:]:
        role = h.get("role")
        content = h.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and content.strip():
            rows.append(f"{role}: {content.strip()}")
    return "\n".join(rows) if rows else "(none)"


def _extract_json(text: str) -> dict:
    # Tolerate models that wrap JSON in ```json fences or trailing text.
    m = re.search(r"\{[^}]*\}", text, re.DOTALL)
    if not m:
        raise ValueError("no json object in router output")
    return json.loads(m.group(0))


async def route(
    message: str,
    *,
    llm_client,
    history: list[dict] | None = None,
    request_id: Optional[str] = None,
    user_id: Optional[str] = None,
    conversation_id: Optional[str] = None,
) -> RouteDecision:
    """Returns the selected skill plus all matched skills. Always safe."""
    metas = load_all()
    if not metas:
        return RouteDecision("chatting-skill", "no skills registered", ["chatting-skill"])
    names = {m.name for m in metas}
    lowered = message.lower()
    if "db-skill" in names and ("gmail" in lowered or "email" in lowered) and _EMAIL_RE.search(message):
        return RouteDecision(
            "db-skill",
            "deterministic route: email action request",
            ["db-skill"],
        )
    try:
        out = await llm_client.chat(
            [
                {"role": "system", "content": prompts.router.system},
                {
                    "role": "user",
                    "content": prompts.router.user.format(
                        skills=_format_skills(metas),
                        history=_format_history(history),
                        message=message,
                    ),
                },
            ],
            temperature=0.0,
            max_tokens=120,
            request_id=request_id,
            user_id=user_id,
            conversation_id=conversation_id,
            call_name=LlmCallName.INTENT_ROUTER,
        )
        parsed = _extract_json(out["text"])
        raw_skills = parsed.get("skills")
        if isinstance(raw_skills, list):
            matched_skills = [s for s in raw_skills if isinstance(s, str) and s in names]
        else:
            legacy_skill = parsed.get("skill")
            matched_skills = [legacy_skill] if isinstance(legacy_skill, str) and legacy_skill in names else []
        if not matched_skills:
            matched_skills = ["chatting-skill"]
        skill = matched_skills[0]
        if skill not in names:
            skill = "chatting-skill"
            matched_skills = [skill]
        return RouteDecision(skill, parsed.get("reason", ""), matched_skills)
    except Exception as e:
        log.warning("router fallback err=%s", e)
        return RouteDecision("chatting-skill", f"router error: {e}", ["chatting-skill"])
