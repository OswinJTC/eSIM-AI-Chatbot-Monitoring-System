from typing import Any

import httpx
from fastapi import HTTPException


class ToolServiceClient:
    def __init__(self, base_url: str) -> None:
        self._base_url = base_url.rstrip("/")

    async def execute_tool(
        self,
        name: str,
        *,
        params: dict[str, Any],
        caller_role: str = "user",
    ) -> dict:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{self._base_url}/tools/{name}/execute",
                json={"params": params, "caller_role": caller_role},
            )
        if response.status_code >= 400:
            raise HTTPException(status_code=response.status_code, detail=response.text)
        return response.json()
