from fastapi import APIRouter, Request

from ..services.kairo_proxy_service import KairoProxyService

router = APIRouter(prefix="/kairo", tags=["kairo"])
service = KairoProxyService()


def _query_params(request: Request) -> dict:
    return dict(request.query_params)


@router.get("/overview")
async def overview(request: Request) -> dict:
    return await service.get("/overview", _query_params(request))


@router.get("/traces")
async def list_traces(request: Request) -> dict:
    return await service.get("/traces", _query_params(request))


@router.get("/traces/{request_id}")
async def trace_detail(request_id: str) -> dict:
    return await service.get(f"/traces/{request_id}")


@router.get("/retrieval/stats")
async def retrieval_stats(request: Request) -> dict:
    return await service.get("/retrieval/stats", _query_params(request))


@router.get("/retrieval/low-confidence")
async def retrieval_low_conf(request: Request) -> dict:
    return await service.get("/retrieval/low-confidence", _query_params(request))


@router.get("/tools/stats")
async def tools_stats(request: Request) -> dict:
    return await service.get("/tools/stats", _query_params(request))


@router.get("/tools/failures")
async def tools_failures(request: Request) -> dict:
    return await service.get("/tools/failures", _query_params(request))


@router.get("/tools/latency-series")
async def tools_latency(request: Request) -> dict:
    return await service.get("/tools/latency-series", _query_params(request))


@router.get("/gaps")
async def gaps(request: Request) -> dict:
    return await service.get("/gaps", _query_params(request))


@router.get("/operations")
async def operations(request: Request) -> dict:
    return await service.get("/operations", _query_params(request))


@router.get("/vectors")
async def vectors(request: Request) -> dict:
    return await service.get("/vectors", _query_params(request))
