import asyncio
import logging

import httpx

from ..config import settings

log = logging.getLogger(__name__)

# A single uvicorn process serves all /ingest requests, so a module-level
# semaphore effectively bounds how many embedding calls hit Voyage at once.
# This is the first line of defence against 429s when many KB files are
# ingested concurrently; the retry loop below handles whatever still slips
# through.
_semaphore = asyncio.Semaphore(max(1, settings.embedding_max_concurrency))


def _retry_after_seconds(resp: httpx.Response, attempt: int) -> float:
    """Honour the provider's Retry-After header, else exponential backoff."""
    header = resp.headers.get("Retry-After")
    if header:
        try:
            return max(0.0, float(header))
        except ValueError:
            pass
    return settings.embedding_retry_base_delay * (2 ** attempt)


async def _post_embeddings(client: httpx.AsyncClient, payload: dict) -> httpx.Response:
    return await client.post(
        f"{settings.voyage_base_url.rstrip('/')}/embeddings",
        headers={
            "Authorization": f"Bearer {settings.voyage_api_key}",
            "Content-Type": "application/json",
        },
        json=payload,
    )


async def _embed_voyage(texts: list[str], input_type: str) -> list[list[float]]:
    if not settings.voyage_api_key:
        raise RuntimeError("VOYAGE_API_KEY is required for embeddings")

    payload: dict = {
        "input": texts,
        "model": settings.embedding_model,
        "input_type": input_type,
    }
    if settings.embedding_output_dimension:
        payload["output_dimension"] = settings.embedding_output_dimension

    last_exc: Exception | None = None
    async with _semaphore:
        async with httpx.AsyncClient(timeout=60.0) as client:
            for attempt in range(settings.embedding_max_retries + 1):
                try:
                    resp = await _post_embeddings(client, payload)
                except httpx.TransportError as exc:
                    last_exc = exc
                    if attempt >= settings.embedding_max_retries:
                        raise
                    delay = settings.embedding_retry_base_delay * (2 ** attempt)
                    log.warning(
                        "voyage embeddings transport error (attempt %d/%d), retrying in %.1fs: %s",
                        attempt + 1,
                        settings.embedding_max_retries,
                        delay,
                        exc,
                    )
                    await asyncio.sleep(delay)
                    continue

                # Retry on rate limiting and transient server errors.
                if resp.status_code == 429 or resp.status_code >= 500:
                    if attempt >= settings.embedding_max_retries:
                        resp.raise_for_status()
                    delay = _retry_after_seconds(resp, attempt)
                    log.warning(
                        "voyage embeddings %d (attempt %d/%d), retrying in %.1fs",
                        resp.status_code,
                        attempt + 1,
                        settings.embedding_max_retries,
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue

                resp.raise_for_status()
                data = resp.json()
                return [item["embedding"] for item in data["data"]]

    # Loop only exits via return/raise; this guards an unexpected fall-through.
    if last_exc:
        raise last_exc
    raise RuntimeError("voyage embeddings failed without a response")


async def embed(texts: list[str], *, input_type: str = "document") -> list[list[float]]:
    """Batch embed documents or queries.

    Voyage benefits from different input_type values for indexed documents and
    search queries.
    """
    if not texts:
        return []

    return await _embed_voyage(texts, input_type=input_type)


async def embed_one(text: str, *, input_type: str = "query") -> list[float]:
    vecs = await embed([text], input_type=input_type)
    return vecs[0]
