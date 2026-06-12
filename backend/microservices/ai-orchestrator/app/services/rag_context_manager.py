"""Token-budgeted context assembly for RAG responses.

This module is intentionally deterministic: retrieval already ranked the
candidate chunks, so the context manager only decides what can fit into this
LLM call before money/latency are spent.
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
class RagContextPlan:
    messages: list[dict]
    chunks: list[dict]
    history: list[dict]
    trace_payload: dict[str, Any]


def _count_tokens(text: str | None) -> int:
    if not text:
        return 0
    return len(_enc.encode(text))


def _message_tokens(message: dict) -> int:
    # ChatML wrappers vary by provider, but this is close enough for budgeting.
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


def _format_context(chunks: list[dict]) -> str:
    parts = []
    for c in chunks:
        p = c["payload"]
        parts.append(f"[doc:{p.get('doc_id')}] {p.get('title','')}\n{p.get('content','')}")
    return "\n\n".join(parts) if parts else "(no relevant documents found)"


def _chunk_tokens(chunk: dict) -> int:
    return _count_tokens(_format_context([chunk]))


def _truncate_text_to_tokens(text: str, max_tokens: int) -> str:
    if max_tokens <= 0:
        return ""
    tokens = _enc.encode(text)
    if len(tokens) <= max_tokens:
        return text
    return _enc.decode(tokens[:max_tokens]).rstrip() + "\n[truncated to fit context budget]"


def _truncate_chunk(chunk: dict, target_tokens: int) -> dict | None:
    payload = dict(chunk.get("payload") or {})
    content = str(payload.get("content") or "")
    if not content:
        return None

    overhead_payload = dict(payload)
    overhead_payload["content"] = ""
    overhead_chunk = {**chunk, "payload": overhead_payload}
    overhead = _chunk_tokens(overhead_chunk)
    content_budget = target_tokens - overhead - 12
    if content_budget < settings.rag_min_chunk_tokens:
        return None

    payload["content"] = _truncate_text_to_tokens(content, content_budget)
    return {**chunk, "payload": payload}


def _select_chunks(chunks: list[dict], available_tokens: int) -> tuple[list[dict], list[dict], int, list[dict]]:
    selected: list[dict] = []
    dropped: list[dict] = []
    truncated_chunks: list[dict] = []
    used = 0

    for i, chunk in enumerate(chunks):
        cost = _chunk_tokens(chunk)
        if used + cost <= available_tokens:
            selected.append(chunk)
            used += cost
            continue

        remaining = available_tokens - used
        truncated = _truncate_chunk(chunk, remaining)
        if truncated is not None:
            selected.append(truncated)
            truncated_chunks.append(chunk)
            used += _chunk_tokens(truncated)
            dropped.extend(chunks[i + 1:])
        else:
            dropped.extend(chunks[i:])
        break

    return selected, dropped, used, truncated_chunks


def _select_history(history: list[dict], available_tokens: int) -> tuple[list[dict], list[dict], int]:
    selected_reversed: list[dict] = []
    dropped_reversed: list[dict] = []
    used = 0

    for message in reversed(history):
        cost = _message_tokens(message)
        if used + cost <= available_tokens:
            selected_reversed.append(message)
            used += cost
        else:
            dropped_reversed.append(message)

    selected = list(reversed(selected_reversed))
    dropped = list(reversed(dropped_reversed))
    return selected, dropped, used


def _doc_ids(chunks: list[dict]) -> list[str | None]:
    return [c.get("payload", {}).get("doc_id") for c in chunks]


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


def _chunk_evidence(chunks: list[dict], decision: str, reason: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for chunk in chunks[:3]:
        payload = chunk.get("payload") or {}
        rows.append(
            {
                "doc_id": payload.get("doc_id"),
                "title": payload.get("title"),
                "score": chunk.get("score"),
                "preview": _preview(payload.get("content")),
                "tokens": _chunk_tokens(chunk),
                "decision": decision,
                "reason": reason,
            }
        )
    return rows


def build_rag_context_plan(ctx: SkillContext, chunks: list[dict]) -> RagContextPlan:
    """Build prompt messages while enforcing token budgets before the LLM call."""
    clean_history = _clean_history(ctx.history)

    user_message = {"role": "user", "content": ctx.message}
    instruction_prefix = f"Skill instructions:\n{ctx.skill_instructions}\n\n" if ctx.skill_instructions else ""
    empty_system = {"role": "system", "content": instruction_prefix + prompts.rag.system.format(context="")}
    fixed_tokens = _messages_tokens([empty_system, user_message])

    prompt_budget = max(settings.rag_prompt_token_budget, fixed_tokens)
    variable_budget = max(prompt_budget - fixed_tokens, 0)
    chunk_budget = min(settings.rag_chunk_token_budget, variable_budget)

    selected_chunks, dropped_chunks, chunk_tokens, truncated_chunks = _select_chunks(chunks, chunk_budget)
    remaining_budget = max(variable_budget - chunk_tokens, 0)
    history_budget = min(settings.rag_history_token_budget, remaining_budget)
    selected_history, dropped_history, history_tokens = _select_history(clean_history, history_budget)

    system_message = {
        "role": "system",
        "content": instruction_prefix + prompts.rag.system.format(context=_format_context(selected_chunks)),
    }
    messages = [system_message, *selected_history, user_message]
    estimated_prompt_tokens = _messages_tokens(messages)

    trace_payload: dict[str, Any] = {
        "budget": {
            "prompt_token_budget": prompt_budget,
            "chunk_token_budget": chunk_budget,
            "history_token_budget": history_budget,
        },
        "tokens": {
            "estimated_prompt_tokens": estimated_prompt_tokens,
            "fixed_tokens": fixed_tokens,
            "rag_context_tokens": chunk_tokens,
            "history_tokens": history_tokens,
        },
        "history": {
            "candidate_messages": len(clean_history),
            "selected_messages": len(selected_history),
            "dropped_messages": len(dropped_history),
        },
        "retrieval": {
            "candidate_chunks": len(chunks),
            "selected_chunks": len(selected_chunks),
            "dropped_chunks": max(len(chunks) - len(selected_chunks), 0),
            "candidate_doc_ids": _doc_ids(chunks),
            "selected_doc_ids": _doc_ids(selected_chunks),
            "dropped_doc_ids": _doc_ids(dropped_chunks),
            "truncated_doc_ids": _doc_ids(truncated_chunks),
            "top_score": chunks[0].get("score") if chunks else None,
        },
        "evidence": {
            "memory": {
                "selected": _message_evidence(
                    selected_history,
                    "selected",
                    "Recent conversation history kept inside the RAG memory budget.",
                ),
                "dropped": _message_evidence(
                    dropped_history,
                    "dropped",
                    "Older conversation history was excluded after the memory budget was filled.",
                ),
                "clipped": [],
            },
            "rag": {
                "selected": _chunk_evidence(
                    selected_chunks,
                    "selected",
                    "Retrieved chunk fit the RAG context budget in rank order.",
                ),
                "dropped": _chunk_evidence(
                    dropped_chunks,
                    "dropped",
                    "Chunk was not sent because the RAG context budget was exhausted.",
                ),
                "clipped": _chunk_evidence(
                    truncated_chunks,
                    "clipped",
                    "Chunk content was shortened to use the remaining RAG context budget.",
                ),
            },
        },
    }

    return RagContextPlan(
        messages=messages,
        chunks=selected_chunks,
        history=selected_history,
        trace_payload=trace_payload,
    )
