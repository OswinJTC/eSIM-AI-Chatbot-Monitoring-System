from typing import AsyncIterator

import httpx


class AiOrchestratorClient:
    def __init__(self, base_url: str) -> None:
        self._base_url = base_url.rstrip("/")

    async def ingest_document(self, filename: str, content: bytes, content_type: str) -> dict:
        async with httpx.AsyncClient(timeout=180.0) as client:
            response = await client.post(
                f"{self._base_url}/ingest",
                files={"file": (filename, content, content_type)},
            )
            response.raise_for_status()
            return response.json()

    async def delete_document(self, doc_id: str) -> dict:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.delete(f"{self._base_url}/ingest/documents/{doc_id}")
            response.raise_for_status()
            return response.json()

    async def metrics_summary(self) -> dict:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self._base_url}/metrics/summary")
            response.raise_for_status()
            return response.json()

    async def stream_orchestrate(self, payload: dict) -> AsyncIterator[str]:
        async with httpx.AsyncClient(timeout=300.0) as client:
            async with client.stream(
                "POST",
                f"{self._base_url}/orchestrate/stream",
                json=payload,
            ) as upstream:
                upstream.raise_for_status()
                async for line in upstream.aiter_lines():
                    if line:
                        yield line
