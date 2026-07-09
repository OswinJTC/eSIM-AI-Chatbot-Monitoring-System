"""db-skill: user-specific questions (eSIM status, orders, etc).

Flow:
  1. ask LLM which tool to call (from list_tools()) and with what params
  2. execute the tool via tool-service
  3. ask LLM to format the tool result as a friendly answer
"""

import json
import logging
import re
import time
from typing import Any, AsyncIterator

from app import prompts
from app.clients.tool_service import execute_tool, list_tools
from app.skills.base import SkillContext
from app.kafka_producer import emit_event
from app.observability import LlmCallName

log = logging.getLogger(__name__)
# Cap the tool result stored in the tool_call_end event payload (ClickHouse).
_MAX_RESULT_CHARS = 2000
DB_SKILL_TOOL_NAMES = {
    "get_user_profile",
    "get_esim_status",
    "get_order_history",
    "create_support_ticket",
    "update_user_preferences",
    "draft_esim_installation_email",
    "send_esim_customer_email",
}
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

def _format_tools(tools: list[dict]) -> str:
    return "\n".join(
        f"- {t['name']}({', '.join(t.get('input_schema', {}).get('required', []))}): {t['description']}"
        for t in tools
    )


def _extract_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        raise ValueError("no json in plan output")
    return json.loads(m.group(0))


def _tool_index(tools: list[dict]) -> dict[str, dict]:
    return {t["name"]: t for t in tools if isinstance(t.get("name"), str)}


def _db_tools(tools: list[dict]) -> list[dict]:
    by_name = _tool_index(tools)
    missing = sorted(DB_SKILL_TOOL_NAMES - set(by_name))
    if missing:
        log.warning("db-skill missing registered tools: %s", ", ".join(missing))
    return [by_name[name] for name in sorted(DB_SKILL_TOOL_NAMES) if name in by_name]


def _openai_tools(tools: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for tool in tools:
        exported = tool.get("openai_tool")
        if isinstance(exported, dict):
            rows.append(exported)
            continue
        rows.append(
            {
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool.get("description", ""),
                    "parameters": tool.get("input_schema", {"type": "object"}),
                },
            }
        )
    return rows


def _bind_authenticated_params(
    *,
    tool_meta: dict[str, Any],
    params: dict[str, Any],
    ctx: SkillContext,
) -> dict[str, Any]:
    bound = dict(params)
    properties = tool_meta.get("input_schema", {}).get("properties", {})
    if isinstance(properties, dict) and "user_id" in properties:
        # Never trust the model or user text for caller identity.
        bound["user_id"] = ctx.user_id
    return bound


def _parse_tool_arguments(tool_call: dict) -> dict[str, Any]:
    raw = tool_call.get("function", {}).get("arguments") or "{}"
    parsed = json.loads(raw) if str(raw).strip() else {}
    if not isinstance(parsed, dict):
        raise ValueError("tool arguments must be a JSON object")
    return parsed


def _with_skill_instructions(system_prompt: str, ctx: SkillContext) -> str:
    if not ctx.skill_instructions:
        return system_prompt
    return f"{system_prompt}\n\nSkill instructions:\n{ctx.skill_instructions}"


def _extract_customer_name(message: str) -> str:
    match = re.search(r"\bfor\s+([A-Z][A-Za-z0-9_-]{1,40})\b", message)
    if match:
        return match.group(1)
    return "customer"


def _extract_after(message: str, label: str) -> str | None:
    match = re.search(rf"{label}\s*(?:is|:)\s*([^,.]+)", message, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return None


def _gmail_direct_plan(ctx: SkillContext, tools: list[dict]) -> tuple[str, dict[str, Any]] | None:
    message = ctx.message
    lowered = message.lower()
    if "email" not in lowered and "gmail" not in lowered:
        return None
    if "send_esim_customer_email" not in _tool_index(tools):
        return None
    email_match = _EMAIL_RE.search(message)
    if not email_match:
        return None

    to_email = email_match.group(0)
    customer_name = _extract_customer_name(message)
    is_installation = "installation" in lowered or "activation code" in lowered
    if is_installation:
        return (
            "send_esim_customer_email",
            {
                "to_email": to_email,
                "customer_name": customer_name,
                "email_type": "installation",
                "esim_plan": _extract_after(message, r"(?:plan|esim plan)") or "eSIM plan",
                "activation_code": _extract_after(message, r"activation code") or "",
            },
        )

    return (
        "send_esim_customer_email",
        {
            "to_email": to_email,
            "customer_name": customer_name,
            "email_type": "support",
            "issue_summary": message,
            "troubleshooting_steps": (
                "Restart the phone, confirm the eSIM is enabled, and turn on data roaming."
                if "data roaming" in lowered or "restart" in lowered
                else message
            ),
        },
    )


async def _execute_planned_tool(
    *,
    ctx: SkillContext,
    tool_name: str,
    params: dict[str, Any],
    planner: str,
) -> tuple[list[dict], str]:
    await emit_event(
        "tool_call_start",
        {"tool_name": tool_name, "input_params": params, "planner": planner},
        request_id=ctx.request_id,
        user_id=ctx.user_id,
        conversation_id=ctx.conversation_id,
    )
    started = time.time()
    try:
        result = await execute_tool(tool_name, params, caller_role="user")
        success = True
        error_message = None
    except Exception as e:
        result = {"error": str(e)}
        success = False
        error_message = str(e)
    latency_ms = int((time.time() - started) * 1000)
    result_json = json.dumps(result, default=str)
    if len(result_json) > _MAX_RESULT_CHARS:
        result_json = result_json[:_MAX_RESULT_CHARS] + f"…[+{len(result_json) - _MAX_RESULT_CHARS} chars]"
    await emit_event(
        "tool_call_end",
        {
            "tool_name": tool_name,
            "success": success,
            "latency_ms": latency_ms,
            "error_message": error_message,
            "result": result_json,
            "planner": planner,
        },
        request_id=ctx.request_id,
        user_id=ctx.user_id,
        conversation_id=ctx.conversation_id,
    )

    return (
        [{"tool": tool_name, "params": params, "result": result, "latency_ms": latency_ms}],
        json.dumps(result, default=str),
    )


async def _native_plan_and_execute(
    ctx: SkillContext,
    tools: list[dict],
    llm_client,
) -> tuple[list[dict], str]:
    available_tools = _openai_tools(tools)
    if not available_tools:
        return [], ""

    plan_out = await llm_client.chat(
        [
            {"role": "system", "content": _with_skill_instructions(prompts.db.tool_call_system, ctx)},
            {
                "role": "user",
                "content": prompts.db.tool_call_user.format(user_id=ctx.user_id, message=ctx.message),
            },
        ],
        temperature=0.0,
        max_tokens=200,
        tools=available_tools,
        tool_choice="auto",
        request_id=ctx.request_id,
        user_id=ctx.user_id,
        conversation_id=ctx.conversation_id,
        call_name=LlmCallName.DB_TOOL_SELECTOR,
    )
    tool_calls = plan_out.get("tool_calls") or []
    if not tool_calls:
        return [], ""

    tools_by_name = _tool_index(tools)
    tool_call = tool_calls[0]
    tool_name = tool_call.get("function", {}).get("name")
    if not isinstance(tool_name, str) or tool_name not in tools_by_name:
        allowed = ", ".join(sorted(tools_by_name))
        log.warning("db-skill blocked unregistered tool call: %s allowed=%s", tool_name, allowed)
        return [], ""

    params = _parse_tool_arguments(tool_call)
    params = _bind_authenticated_params(
        tool_meta=tools_by_name[tool_name],
        params=params,
        ctx=ctx,
    )
    return await _execute_planned_tool(
        ctx=ctx,
        tool_name=tool_name,
        params=params,
        planner="native_tool_call",
    )


async def _legacy_plan_and_execute(
    ctx: SkillContext,
    tools: list[dict],
    llm_client,
) -> tuple[list[dict], str]:
    plan_out = await llm_client.chat(
        [
            {"role": "system", "content": _with_skill_instructions(prompts.db.plan_system, ctx)},
            {
                "role": "user",
                "content": prompts.db.plan_user.format(
                    tools=_format_tools(tools),
                    user_id=ctx.user_id,
                    message=ctx.message,
                ),
            },
        ],
        temperature=0.0,
        max_tokens=200,
        request_id=ctx.request_id,
        user_id=ctx.user_id,
        conversation_id=ctx.conversation_id,
        call_name=LlmCallName.DB_TOOL_SELECTOR_FALLBACK,
    )
    try:
        plan = _extract_json(plan_out["text"])
    except Exception as e:
        log.warning("db-skill plan parse failed: %s", e)
        return [], ""

    tool_name = plan.get("tool")
    params = plan.get("params") or {}
    if not tool_name:
        return [], ""

    tools_by_name = _tool_index(tools)
    tool_meta = tools_by_name.get(tool_name)
    if tool_meta is None:
        log.warning("db-skill blocked unregistered legacy tool: %s", tool_name)
        return [], ""
    if not isinstance(params, dict):
        params = {}
    params = _bind_authenticated_params(
        tool_meta=tool_meta,
        params=params,
        ctx=ctx,
    )
    return await _execute_planned_tool(
        ctx=ctx,
        tool_name=tool_name,
        params=params,
        planner="legacy_json_plan",
    )


async def _plan_and_execute(ctx: SkillContext, llm_client) -> tuple[list[dict], str]:
    tools = _db_tools(await list_tools())
    direct_plan = _gmail_direct_plan(ctx, tools)
    if direct_plan is not None:
        tool_name, params = direct_plan
        return await _execute_planned_tool(
            ctx=ctx,
            tool_name=tool_name,
            params=params,
            planner="deterministic_gmail_email",
        )
    try:
        return await _native_plan_and_execute(ctx, tools, llm_client)
    except Exception as e:
        log.warning("db-skill native tool planning failed, falling back: %s", e)
        return await _legacy_plan_and_execute(ctx, tools, llm_client)


class DbSkill:
    name = "db-skill"
    description = "Personal account/order/eSIM-status questions requiring user-specific data lookups."

    def __init__(self, *, llm_client) -> None:
        self._llm = llm_client

    async def stream(self, ctx: SkillContext) -> AsyncIterator[dict]:
        yield {"type": "strategy", "value": "db"}
        tool_calls, raw_result = await _plan_and_execute(ctx, self._client())
        if tool_calls:
            yield {"type": "tool_call", "value": tool_calls[0]}
        if not tool_calls:
            async for event in self._client().chat_stream_events(
                [
                    {
                        "role": "system",
                        "content": _with_skill_instructions(prompts.db.stream_clarify_system, ctx),
                    },
                    {"role": "user", "content": ctx.message},
                ],
                temperature=0.3,
                max_tokens=120,
                request_id=ctx.request_id,
                user_id=ctx.user_id,
                conversation_id=ctx.conversation_id,
                call_name=LlmCallName.DB_CLARIFICATION_RESPONSE,
            ):
                yield event
        else:
            async for event in self._client().chat_stream_events(
                [
                    {
                        "role": "system",
                        "content": _with_skill_instructions(
                            prompts.db.answer_system.format(
                                message=ctx.message,
                                tool=tool_calls[0]["tool"],
                                result=raw_result,
                            ),
                            ctx,
                        ),
                    }
                ],
                temperature=0.3,
                request_id=ctx.request_id,
                user_id=ctx.user_id,
                conversation_id=ctx.conversation_id,
                call_name=LlmCallName.DB_TOOL_RESULT_RESPONSE,
            ):
                yield event
        yield {"type": "done"}

    def _client(self):
        if self._llm is None:
            raise RuntimeError("LLM client has not been injected")
        return self._llm


def create_skill(*, llm_client) -> DbSkill:
    return DbSkill(llm_client=llm_client)
