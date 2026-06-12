from fastapi import APIRouter

from ..services.metrics_service import MetricsService

router = APIRouter(prefix="/metrics", tags=["metrics"])
service = MetricsService()


@router.get("/summary")
def summary(window_minutes: int = 60) -> dict:
    return service.summary(window_minutes)
