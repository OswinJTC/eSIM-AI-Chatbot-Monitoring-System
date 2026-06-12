from __future__ import annotations

from typing import Any

import httpx
from fastapi import HTTPException, UploadFile, status


class DomainServiceClient:
    def __init__(self, base_url: str) -> None:
        self._base_url = base_url.rstrip("/")

    async def get(self, path: str, params: dict[str, Any] | None = None) -> dict:
        response = await self._request("GET", path, params=params)
        return response.json()

    async def post(self, path: str, json: dict[str, Any] | None = None) -> dict:
        response = await self._request("POST", path, json=json)
        return response.json()

    async def patch(self, path: str, json: dict[str, Any] | None = None) -> dict:
        response = await self._request("PATCH", path, json=json)
        return response.json()

    async def delete(self, path: str) -> dict:
        response = await self._request("DELETE", path)
        return response.json()

    async def upload_file(self, path: str, *, file: UploadFile, data: dict[str, str] | None = None) -> dict:
        content = await file.read()
        files = {
            "file": (
                file.filename or "upload.bin",
                content,
                file.content_type or "application/octet-stream",
            )
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(f"{self._base_url}{path}", data=data, files=files)
        self._raise_for_status(response)
        return response.json()

    async def stream(self, path: str) -> httpx.Response:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(f"{self._base_url}{path}")
        self._raise_for_status(response)
        return response

    async def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.request(method, f"{self._base_url}{path}", **kwargs)
        self._raise_for_status(response)
        return response

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        if response.status_code < 400:
            return
        try:
            detail = response.json().get("detail")
        except Exception:
            detail = response.text
        raise HTTPException(
            status_code=response.status_code or status.HTTP_502_BAD_GATEWAY,
            detail=detail or "domain service request failed",
        )

