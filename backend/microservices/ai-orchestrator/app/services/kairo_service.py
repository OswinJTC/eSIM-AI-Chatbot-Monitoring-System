from __future__ import annotations

from ..db import SessionLocal
from ..repositories import qdrant_repository
from ..repositories.clickhouse_repository import KairoAnalytics, analytics
from ..repositories.conversation_repository import ConversationRepository
from ..repositories.user_repository import UserRepository


class KairoService:
    def __init__(self, analytics_repository: KairoAnalytics = analytics) -> None:
        self._analytics = analytics_repository

    def overview(self, window_minutes: int = 60) -> dict:
        return self._analytics.overview(window_minutes=window_minutes)

    async def list_traces(
        self,
        *,
        limit: int = 50,
        strategy: str | None = None,
        status: str | None = None,
        min_latency_ms: int | None = None,
        search: str | None = None,
        window_minutes: int | None = None,
        sort: str = "recent",
    ) -> dict:
        traces = self._analytics.list_traces(
            limit=limit,
            strategy=strategy,
            status=status,
            min_latency_ms=min_latency_ms,
            search=search,
            window_minutes=window_minutes,
            sort=sort,
        )
        return {"traces": await self._with_user_names(traces)}

    async def trace_detail(self, request_id: str) -> dict | None:
        events = self._analytics.trace_detail(request_id)
        if not events:
            return None
        enriched = await self._with_user_names(events)
        return {"request_id": request_id, "events": enriched}

    async def _with_user_names(self, rows: list[dict]) -> list[dict]:
        user_ids = [str(row.get("user_id")) for row in rows if row.get("user_id")]
        async with SessionLocal() as session:
            profiles = await UserRepository(session).find_profiles_by_ids(user_ids)
            previous_responses = await ConversationRepository(session).previous_assistant_by_trace(rows)
        return [
            {
                **row,
                "user_name": profiles.get(str(row.get("user_id")), {}).get("name")
                if row.get("user_id")
                else None,
                "avatar_url": profiles.get(str(row.get("user_id")), {}).get("avatar_url")
                if row.get("user_id")
                else None,
                "previous_agent_response": previous_responses.get(str(row.get("request_id"))),
            }
            for row in rows
        ]

    def retrieval_stats(self, window_minutes: int = 1440) -> dict:
        return self._analytics.retrieval_stats(window_minutes=window_minutes)

    def retrieval_low_conf(
        self,
        *,
        window_minutes: int = 1440,
        threshold: float = 0.5,
        limit: int = 50,
    ) -> dict:
        return {
            "threshold": threshold,
            "items": self._analytics.low_confidence_retrievals(
                window_minutes=window_minutes,
                threshold=threshold,
                limit=limit,
            ),
        }

    def tool_stats(self, window_minutes: int = 1440) -> dict:
        return self._analytics.tool_stats(window_minutes=window_minutes)

    def tool_failures(self, window_minutes: int = 1440, limit: int = 50) -> dict:
        return {
            "failures": self._analytics.tool_failures(
                window_minutes=window_minutes,
                limit=limit,
            )
        }

    def tool_latency_series(self, window_minutes: int = 1440) -> dict:
        return {"series": self._analytics.tool_latency_series(window_minutes=window_minutes)}

    def knowledge_gaps(self, window_minutes: int = 1440, limit: int = 50) -> dict:
        return self._analytics.knowledge_gaps(
            window_minutes=window_minutes,
            limit=limit,
        )

    def operations(self, window_minutes: int = 1440) -> dict:
        return self._analytics.operations(window_minutes=window_minutes)

    async def vector_chunks(self, doc_id: str | None = None, limit: int = 100) -> dict:
        return await qdrant_repository.list_chunks(doc_id=doc_id, limit=limit)
