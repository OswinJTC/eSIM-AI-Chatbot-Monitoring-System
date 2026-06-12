from ..repositories import qdrant_repository
from ..clients.embedding import embed_one
from ..config import settings


async def retrieve(query: str) -> list[dict]:
    """Returns up to top_k chunks with score >= min_score."""
    try:
        vec = await embed_one(query, input_type="query")
    except Exception:
        return []
    return await qdrant_repository.search(
        vec,
        top_k=settings.retrieval_top_k,
        min_score=settings.retrieval_min_score,
    )
