from ..repositories.clickhouse_repository import KairoAnalytics, analytics


class MetricsService:
    def __init__(self, analytics_repository: KairoAnalytics = analytics) -> None:
        self._analytics = analytics_repository

    def summary(self, window_minutes: int = 60) -> dict:
        return self._analytics.metrics_summary(window_minutes)
