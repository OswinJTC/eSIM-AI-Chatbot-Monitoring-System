"""LLM client wrapper for OpenAI-compatible chat APIs."""

import time
from typing import Any, AsyncIterator, Optional

from openai import AsyncOpenAI

from ..kafka_producer import emit_event

# Cap text fields stored in ClickHouse so prompts/responses don't bloat the
# event payload. Truncated values get a trailing marker so it's visible in the UI.
_MAX_TEXT_CHARS = 2000


def _truncate(text: Optional[str]) -> Optional[str]:
    if text is None:
        return None
    if len(text) <= _MAX_TEXT_CHARS:
        return text
    return text[:_MAX_TEXT_CHARS] + f"…[+{len(text) - _MAX_TEXT_CHARS} chars]"


def _truncate_messages(messages: list[dict]) -> list[dict]:
    """Keep role + (truncated) content for trace readability; drop heavy extras."""
    rows: list[dict] = []
    for m in messages or []:
        content = m.get("content")
        if not isinstance(content, str):
            content = str(content) if content is not None else None
        rows.append({"role": m.get("role"), "content": _truncate(content)})
    return rows


def _usage_dict(usage: Any) -> dict[str, int | None]:
    prompt_tokens = getattr(usage, "prompt_tokens", None)
    completion_tokens = getattr(usage, "completion_tokens", None)
    total_tokens = getattr(usage, "total_tokens", None)
    if isinstance(usage, dict):
        prompt_tokens = usage.get("prompt_tokens", prompt_tokens)
        completion_tokens = usage.get("completion_tokens", completion_tokens)
        total_tokens = usage.get("total_tokens", total_tokens)
    return {
        "input_tokens": prompt_tokens,
        "output_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
    }


def _tool_call_dicts(tool_calls: Any) -> list[dict]:
    rows: list[dict] = []
    for tc in tool_calls or []:
        if isinstance(tc, dict):
            function = tc.get("function") or {}
            rows.append(
                {
                    "id": tc.get("id"),
                    "type": tc.get("type", "function"),
                    "function": {
                        "name": function.get("name") if isinstance(function, dict) else None,
                        "arguments": function.get("arguments", "{}") if isinstance(function, dict) else "{}",
                    },
                }
            )
            continue
        function = getattr(tc, "function", None)
        rows.append(
            {
                "id": getattr(tc, "id", None),
                "type": getattr(tc, "type", "function"),
                "function": {
                    "name": getattr(function, "name", None),
                    "arguments": getattr(function, "arguments", "{}"),
                },
            }
        )
    return rows


class OpenAICompatibleLLMClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        default_model: str,
        provider: str = "openai-compatible",
    ) -> None:
        self._client = AsyncOpenAI(base_url=base_url, api_key=api_key)
        self._default_model = default_model
        self._provider = provider

    async def chat(
        self,
        messages: list[dict],
        *,
        temperature: float = 0.3,
        max_tokens: Optional[int] = 800,
        model: Optional[str] = None,
        tools: Optional[list[dict]] = None,
        tool_choice: Optional[Any] = None,
        request_id: Optional[str] = None,
        user_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        call_name: Optional[str] = None,
    ) -> dict:
        """One-shot chat. Returns {text, tool_calls, usage}."""
        selected_model = model or self._default_model
        started = time.time()
        if tools:
            resp = await self._client.chat.completions.create(
                model=selected_model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                tools=tools,
                tool_choice=tool_choice or "auto",
            )
        else:
            resp = await self._client.chat.completions.create(
                model=selected_model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        message = resp.choices[0].message
        token_usage = _usage_dict(resp.usage) if resp.usage else None
        await self._emit_observability_event(
            request_id=request_id,
            user_id=user_id,
            conversation_id=conversation_id,
            call_name=call_name,
            model=selected_model,
            token_usage=token_usage,
            latency_ms=int((time.time() - started) * 1000),
            streaming=False,
            input_messages=messages,
            output_text=message.content or "",
        )
        return {
            "text": message.content or "",
            "tool_calls": _tool_call_dicts(getattr(message, "tool_calls", None)),
            "usage": token_usage,
        }

    async def chat_stream_events(
        self,
        messages: list[dict],
        *,
        temperature: float = 0.3,
        max_tokens: Optional[int] = 800,
        model: Optional[str] = None,
        request_id: Optional[str] = None,
        user_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        call_name: Optional[str] = None,
    ) -> AsyncIterator[dict]:
        """Streaming chat. Yields token events and the final usage event when provided."""
        selected_model = model or self._default_model
        started = time.time()

        stream = await self._client.chat.completions.create(
            model=selected_model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
            stream_options={"include_usage": True},
        )

        usage_emitted = False
        output_parts: list[str] = []
        async for chunk in stream:
            delta = chunk.choices[0].delta.content if chunk.choices else None
            if delta:
                output_parts.append(delta)
                yield {"type": "token", "value": delta}
            usage = getattr(chunk, "usage", None)
            if usage and not usage_emitted:
                usage_emitted = True
                token_usage = _usage_dict(usage)
                await self._emit_observability_event(
                    request_id=request_id,
                    user_id=user_id,
                    conversation_id=conversation_id,
                    call_name=call_name,
                    model=selected_model,
                    token_usage=token_usage,
                    latency_ms=int((time.time() - started) * 1000),
                    streaming=True,
                    input_messages=messages,
                    output_text="".join(output_parts),
                )
                yield {"type": "usage", "value": token_usage}

    async def _emit_observability_event(
        self,
        *,
        request_id: Optional[str],
        user_id: Optional[str],
        conversation_id: Optional[str],
        call_name: Optional[str],
        model: str,
        token_usage: Optional[dict],
        latency_ms: int,
        streaming: bool,
        input_messages: Optional[list[dict]] = None,
        output_text: Optional[str] = None,
    ) -> None:
        if not request_id or not token_usage:
            return
        await emit_event(
            "llm_call",
            {
                "provider": self._provider,
                "model": model,
                "call_name": call_name or "unknown",
                "streaming": streaming,
                "latency_ms": latency_ms,
                "token_usage": token_usage,
                "input_messages": _truncate_messages(input_messages or []),
                "output_text": _truncate(output_text),
            },
            request_id=request_id,
            user_id=user_id,
            conversation_id=conversation_id,
        )
