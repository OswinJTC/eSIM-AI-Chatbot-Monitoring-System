from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from fastapi import HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from ..repositories import tool_repository


class ExecuteRequest(BaseModel):
    params: dict[str, Any]
    caller_role: str = "user"


class ToolParams(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GetUserProfileParams(ToolParams):
    user_id: str = Field(description="The authenticated user's UUID.")


class GetEsimStatusParams(ToolParams):
    user_id: str = Field(description="The authenticated user's UUID.")


class GetOrderHistoryParams(ToolParams):
    user_id: str = Field(description="The authenticated user's UUID.")
    limit: int = Field(default=20, ge=1, le=100)


class CreateSupportTicketParams(ToolParams):
    user_id: str = Field(description="The authenticated user's UUID.")
    subject: str = Field(max_length=200)
    description: str = Field(max_length=4000)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"


class UpdateUserPreferencesParams(ToolParams):
    user_id: str = Field(description="The authenticated user's UUID.")
    preferences: dict[str, Any]


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    params_model: type[ToolParams]
    tier: str = "safe"
    allowed_roles: tuple[str, ...] = ("user", "admin")

    def as_response(self) -> dict[str, Any]:
        input_schema = self.params_model.model_json_schema()
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": input_schema,
            "output_schema": {},
            "allowed_roles": list(self.allowed_roles),
            "tier": self.tier,
            "openai_tool": {
                "type": "function",
                "function": {
                    "name": self.name,
                    "description": self.description,
                    "parameters": input_schema,
                },
            },
        }


TOOLS: dict[str, ToolDefinition] = {
    "get_user_profile": ToolDefinition(
        name="get_user_profile",
        description=(
            "Fetch only the caller's basic account profile: name, email, role, "
            "and account creation time. Do not use for eSIM plans, ICCID, data "
            "usage, remaining data, activation, expiry, or order questions."
        ),
        params_model=GetUserProfileParams,
    ),
    "get_esim_status": ToolDefinition(
        name="get_esim_status",
        description=(
            "List the caller's owned eSIM profiles, including country, plan name, "
            "ICCID, data usage, remaining data, activation status, and expiry date. "
            "Use for questions about whether a plan is active/expired or how much "
            "data remains."
        ),
        params_model=GetEsimStatusParams,
    ),
    "get_order_history": ToolDefinition(
        name="get_order_history",
        description="Return the caller's recent order history.",
        params_model=GetOrderHistoryParams,
    ),
    "create_support_ticket": ToolDefinition(
        name="create_support_ticket",
        description="Create a support ticket for the caller.",
        params_model=CreateSupportTicketParams,
        tier="dangerous",
    ),
    "update_user_preferences": ToolDefinition(
        name="update_user_preferences",
        description="Update the caller's stored preferences.",
        params_model=UpdateUserPreferencesParams,
        tier="dangerous",
    ),
}


class ToolExecutionService:
    @staticmethod
    def tool_count() -> int:
        return len(TOOLS)

    @staticmethod
    def list_tools() -> dict[str, Any]:
        return {"tools": [tool.as_response() for tool in TOOLS.values()]}

    @staticmethod
    async def execute(name: str, body: ExecuteRequest, session: AsyncSession) -> dict[str, Any]:
        tool = TOOLS.get(name)
        if tool is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"tool {name} not registered")
        if body.caller_role not in tool.allowed_roles:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"role {body.caller_role} not allowed for tool {name}",
            )

        try:
            params = tool.params_model.model_validate(body.params).model_dump()
        except ValidationError as e:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, e.errors()) from e

        if name == "get_user_profile":
            return await tool_repository.get_user_profile(session=session, **params)
        if name == "get_esim_status":
            return await tool_repository.get_esim_status(session=session, **params)
        if name == "get_order_history":
            return await tool_repository.get_order_history(session=session, **params)
        if name == "create_support_ticket":
            return await tool_repository.create_support_ticket(session=session, **params)
        if name == "update_user_preferences":
            return await tool_repository.update_user_preferences(session=session, **params)

        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, f"tool {name} has no executor")
