import httpx

from ..config import settings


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

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            f"{settings.voyage_base_url.rstrip('/')}/embeddings",
            headers={
                "Authorization": f"Bearer {settings.voyage_api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
    return [item["embedding"] for item in data["data"]]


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
