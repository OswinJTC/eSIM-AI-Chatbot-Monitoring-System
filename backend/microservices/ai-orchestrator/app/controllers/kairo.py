from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException

from ..services.kairo_service import KairoService

router = APIRouter(prefix="/kairo", tags=["kairo"])
service = KairoService()


@router.get("/overview")
async def overview(window_minutes: int = 60) -> dict:
    return service.overview(window_minutes=window_minutes)


@router.get("/traces")
async def list_traces(
    limit: int = 50,
    strategy: Optional[str] = None,
    status: Optional[str] = None,
    min_latency_ms: Optional[int] = None,
    search: Optional[str] = None,
    window_minutes: Optional[int] = None,
    sort: str = "recent",
) -> dict:
    return await service.list_traces(
        limit=limit,
        strategy=strategy,
        status=status,
        min_latency_ms=min_latency_ms,
        search=search,
        window_minutes=window_minutes,
        sort=sort,
    )


@router.get("/traces/{request_id}")
async def trace_detail(request_id: str) -> dict:
    result = await service.trace_detail(request_id)
    if result is None:
        raise HTTPException(404, f"no events for request_id={request_id}")
    return result


@router.get("/retrieval/stats")
async def retrieval_stats(window_minutes: int = 1440) -> dict:
    return service.retrieval_stats(window_minutes=window_minutes)


@router.get("/retrieval/low-confidence")
async def retrieval_low_conf(
    window_minutes: int = 1440,
    threshold: float = 0.5,
    limit: int = 50,
) -> dict:
    return service.retrieval_low_conf(
        window_minutes=window_minutes,
        threshold=threshold,
        limit=limit,
    )


@router.get("/tools/stats")
async def tools_stats(window_minutes: int = 1440) -> dict:
    return service.tool_stats(window_minutes=window_minutes)


@router.get("/tools/failures")
async def tools_failures(window_minutes: int = 1440, limit: int = 50) -> dict:
    return service.tool_failures(window_minutes=window_minutes, limit=limit)


@router.get("/tools/latency-series")
async def tools_latency(window_minutes: int = 1440) -> dict:
    return service.tool_latency_series(window_minutes=window_minutes)


@router.get("/gaps")
async def gaps(window_minutes: int = 1440, limit: int = 50) -> dict:
    return service.knowledge_gaps(window_minutes=window_minutes, limit=limit)


@router.get("/operations")
async def operations(window_minutes: int = 1440) -> dict:
    return service.operations(window_minutes=window_minutes)


@router.get("/vectors")
async def vector_chunks(doc_id: Optional[str] = None, limit: int = 100) -> dict:
    return await service.vector_chunks(doc_id=doc_id, limit=limit)
