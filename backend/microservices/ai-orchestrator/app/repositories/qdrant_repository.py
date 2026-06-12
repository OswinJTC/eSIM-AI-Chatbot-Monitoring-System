"""Async wrapper around qdrant-client for the docs collection."""

import logging
from typing import Optional

from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qm

from ..config import settings

log = logging.getLogger(__name__)

_client: Optional[AsyncQdrantClient] = None


def get_client() -> AsyncQdrantClient:
    global _client
    if _client is None:
        _client = AsyncQdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key)
    return _client


async def ensure_collection() -> None:
    client = get_client()
    collections = (await client.get_collections()).collections
    names = {c.name for c in collections}
    if settings.qdrant_collection not in names:
        log.info("creating qdrant collection %s (dim=%d)", settings.qdrant_collection, settings.embedding_dim)
        await client.create_collection(
            collection_name=settings.qdrant_collection,
            vectors_config=qm.VectorParams(size=settings.embedding_dim, distance=qm.Distance.COSINE),
        )
    await ensure_payload_indexes()


async def ensure_payload_indexes() -> None:
    client = get_client()
    try:
        await client.create_payload_index(
            collection_name=settings.qdrant_collection,
            field_name="doc_id",
            field_schema=qm.PayloadSchemaType.KEYWORD,
        )
    except Exception as e:
        # Qdrant returns an error if the index already exists; startup should
        # remain idempotent.
        if "already exists" not in str(e).lower():
            log.warning("qdrant payload index ensure failed field=doc_id err=%s", e)


async def upsert_chunks(points: list[dict]) -> None:
    """points: [{id, vector, payload}]"""
    client = get_client()
    await client.upsert(
        collection_name=settings.qdrant_collection,
        points=[
            qm.PointStruct(id=p["id"], vector=p["vector"], payload=p["payload"]) for p in points
        ],
    )


async def search(query_vec: list[float], top_k: int = 4, min_score: float = 0.3) -> list[dict]:
    client = get_client()
    res = await client.search(
        collection_name=settings.qdrant_collection,
        query_vector=query_vec,
        limit=top_k,
        score_threshold=min_score,
    )
    return [{"id": str(r.id), "score": r.score, "payload": r.payload} for r in res]


async def list_chunks(doc_id: str | None = None, limit: int = 100) -> dict:
    client = get_client()
    qfilter = None
    if doc_id:
        qfilter = qm.Filter(
            must=[
                qm.FieldCondition(
                    key="doc_id",
                    match=qm.MatchValue(value=doc_id),
                )
            ]
        )
    try:
        points, _next = await client.scroll(
            collection_name=settings.qdrant_collection,
            limit=limit,
            with_payload=True,
            with_vectors=False,
            scroll_filter=qfilter,
        )
    except Exception as e:
        return {"error": str(e), "chunks": []}

    return {
        "collection": settings.qdrant_collection,
        "chunks": [
            {
                "id": str(p.id),
                "doc_id": (p.payload or {}).get("doc_id"),
                "title": (p.payload or {}).get("title"),
                "category": (p.payload or {}).get("category"),
                "source_type": (p.payload or {}).get("source_type"),
                "content": (p.payload or {}).get("content"),
                "chunk_index": (p.payload or {}).get("chunk_index"),
            }
            for p in points
        ],
    }


async def list_documents() -> list[dict]:
    """Aggregate chunks back into a docs list (group by doc_id)."""
    client = get_client()
    # scroll all points; for prototype scale this is fine
    docs: dict[str, dict] = {}
    next_offset = None
    while True:
        points, next_offset = await client.scroll(
            collection_name=settings.qdrant_collection,
            limit=256,
            offset=next_offset,
            with_payload=True,
            with_vectors=False,
        )
        for p in points:
            doc_id = (p.payload or {}).get("doc_id")
            if not doc_id:
                continue
            entry = docs.setdefault(
                doc_id,
                {
                    "doc_id": doc_id,
                    "title": (p.payload or {}).get("title"),
                    "source_type": (p.payload or {}).get("source_type"),
                    "updated_at": (p.payload or {}).get("updated_at"),
                    "chunk_count": 0,
                },
            )
            entry["chunk_count"] += 1
        if next_offset is None:
            break
    return list(docs.values())


async def delete_document(doc_id: str) -> int:
    client = get_client()
    res = await client.delete(
        collection_name=settings.qdrant_collection,
        points_selector=qm.FilterSelector(
            filter=qm.Filter(must=[qm.FieldCondition(key="doc_id", match=qm.MatchValue(value=doc_id))])
        ),
    )
    return getattr(res, "status", 0) or 0
