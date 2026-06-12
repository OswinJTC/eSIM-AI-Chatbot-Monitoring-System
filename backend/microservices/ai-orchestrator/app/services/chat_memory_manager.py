"""Token-buffer memory for general chat responses.

This is the non-RAG counterpart to the RAG context manager: keep the current
turn plus as much recent conversation history as fits before calling the LLM.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import tiktoken

from app import prompts
from app.config import settings
from app.skills.base import SkillContext

_enc = tiktoken.get_encoding("cl100k_base")


@dataclass(frozen=True)
class ChatMemoryPlan:
    messages: list[dict]
    history: list[dict]
    trace_payload: dict[str, Any]


def _count_tokens(text: str | None) -> int:
    if not text:
        return 0
    return len(_enc.encode(text))


def _message_tokens(message: dict) -> int:
    # ChatML wrappers vary by provider; this is a stable pre-call estimate.
    return 4 + _count_tokens(str(message.get("role") or "")) + _count_tokens(str(message.get("content") or ""))


def _messages_tokens(messages: list[dict]) -> int:
    return 3 + sum(_message_tokens(m) for m in messages)


def _clean_history(history: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for h in history or []:
        role = h.get("role")
        content = h.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and content.strip():
            rows.append({"role": role, "content": content.strip()})
    return rows


def _truncate_text_to_tokens(text: str, max_tokens: int) -> str:
    if max_tokens <= 0:
        return ""
    tokens = _enc.encode(text)
    if len(tokens) <= max_tokens:
        return text
    return _enc.decode(tokens[:max_tokens]).rstrip() + "\n[truncated to fit chat memory budget]"


def _truncate_message(message: dict, target_tokens: int) -> dict | None:
    role = str(message.get("role") or "")
    content = str(message.get("content") or "")
    overhead = 4 + _count_tokens(role)
    content_budget = target_tokens - overhead - 8
    if content_budget < settings.chat_memory_min_message_tokens:
        return None
    return {"role": role, "content": _truncate_text_to_tokens(content, content_budget)}


def _drop_leading_assistant(messages: list[dict]) -> tuple[list[dict], int]:
    if messages and messages[0].get("role") == "assistant":
        return messages[1:], 1
    return messages, 0


def _select_history(history: list[dict], available_tokens: int) -> tuple[list[dict], list[dict], int, list[dict]]:
    selected_reversed: list[tuple[int, dict]] = []
    dropped_indices: set[int] = set()
    clipped_originals: list[dict] = []
    used = 0

    for idx in range(len(history) - 1, -1, -1):
        message = history[idx]
        cost = _message_tokens(message)
        if used + cost <= available_tokens:
            selected_reversed.append((idx, message))
            used += cost
            continue

        remaining = available_tokens - used
        clipped = _truncate_message(message, remaining)
        if clipped is not None:
            selected_reversed.append((idx, clipped))
            clipped_originals.append(message)
            used += _message_tokens(clipped)
            dropped_indices.update(range(0, idx))
        else:
            dropped_indices.update(range(0, idx + 1))
        break

    selected_pairs = list(reversed(selected_reversed))
    selected = [message for _, message in selected_pairs]
    selected, removed_leading = _drop_leading_assistant(selected)
    if removed_leading and selected_pairs:
        dropped_indices.add(selected_pairs[0][0])
        used = _messages_tokens(selected) - 3 if selected else 0

    dropped_messages = [history[idx] for idx in sorted(dropped_indices)]
    return selected, dropped_messages, used, clipped_originals


def _preview(text: str | None, limit: int = 180) -> str:
    compact = " ".join(str(text or "").split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1].rstrip() + "..."


def _message_evidence(messages: list[dict], decision: str, reason: str) -> list[dict[str, Any]]:
    return [
        {
            "role": message.get("role"),
            "preview": _preview(message.get("content")),
            "tokens": _message_tokens(message),
            "decision": decision,
            "reason": reason,
        }
        for message in messages[:3]
    ]


def build_chat_memory_plan(ctx: SkillContext) -> ChatMemoryPlan:
    """Build chat prompt messages with a token-buffer memory policy."""
    clean_history = _clean_history(ctx.history)
    system_content = prompts.chatting.system
    if ctx.skill_instructions:
        system_content = f"{system_content}\n\nSkill instructions:\n{ctx.skill_instructions}"
    system_message = {"role": "system", "content": system_content}
    user_message = {"role": "user", "content": ctx.message}

    fixed_tokens = _messages_tokens([system_message, user_message])
    prompt_budget = max(settings.chat_memory_prompt_token_budget, fixed_tokens)
    history_budget = min(settings.chat_memory_history_token_budget, max(prompt_budget - fixed_tokens, 0))

    selected_history, dropped_history, history_tokens, clipped_history = _select_history(
        clean_history,
        history_budget,
    )
    messages = [system_message, *selected_history, user_message]
    estimated_prompt_tokens = _messages_tokens(messages)

    trace_payload: dict[str, Any] = {
        "policy": "token_buffer_recent_history",
        "budget": {
            "prompt_token_budget": prompt_budget,
            "history_token_budget": history_budget,
        },
        "tokens": {
            "estimated_prompt_tokens": estimated_prompt_tokens,
            "fixed_tokens": fixed_tokens,
            "history_tokens": history_tokens,
        },
        "history": {
            "candidate_messages": len(clean_history),
            "selected_messages": len(selected_history),
            "dropped_messages": len(dropped_history),
            "truncated_messages": len(clipped_history),
        },
        "evidence": {
            "memory": {
                "selected": _message_evidence(
                    selected_history,
                    "selected",
                    "Recent conversation turn kept inside the chat memory budget.",
                ),
                "dropped": _message_evidence(
                    dropped_history,
                    "dropped",
                    "Older conversation turn was excluded after the memory budget was filled.",
                ),
                "clipped": _message_evidence(
                    clipped_history,
                    "clipped",
                    "Long conversation turn was shortened to fit the remaining memory budget.",
                ),
            },
        },
    }

    return ChatMemoryPlan(
        messages=messages,
        history=selected_history,
        trace_payload=trace_payload,
    )
