import httpx
from fastapi import HTTPException

from ..config import settings


class KairoProxyService:
    def __init__(self, upstream_base: str = settings.ai_orchestrator_url) -> None:
        self._upstream = upstream_base.rstrip("/")

    async def get(self, path: str, params: dict | None = None) -> dict:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(f"{self._upstream}/kairo{path}", params=params)
            if response.status_code >= 400:
                raise HTTPException(response.status_code, response.text)
            return response.json()
