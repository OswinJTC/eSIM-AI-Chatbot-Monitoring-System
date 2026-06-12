import json
import math
from datetime import datetime

import clickhouse_connect

from ..services.window_aggregator import p95, parse_ts

# Raw events arrive one-per-call at potentially high QPS. async_insert lets the
# ClickHouse server buffer them in memory and flush as a single part, avoiding
# the "too many small parts" merge pressure of per-row inserts — while staying
# near-real-time (flush within ~1s) so live trace debugging still sees the data.
#   wait_for_async_insert=1  -> insert() returns only once the row is flushed &
#                               queryable (trade a little latency for correctness)
#   async_insert_busy_timeout_ms=1000 -> flush at most 1s after the first buffered row
_ASYNC_INSERT_SETTINGS = {
    "async_insert": 1,
    "wait_for_async_insert": 1,
    "async_insert_busy_timeout_ms": 1000,
}


class ClickHouseRepository:
    def __init__(
        self,
        *,
        host: str,
        port: int,
        database: str,
        username: str,
        password: str,
    ) -> None:
        self._client = clickhouse_connect.get_client(
            host=host,
            port=port,
            database=database,
            username=username,
            password=password,
        )

    def insert_event(self, event: dict) -> None:
        self._client.insert(
            "ai_chat_events_raw",
            [
                [
                    event.get("event_id"),
                    event.get("event_type"),
                    event.get("request_id"),
                    event.get("user_id"),
                    event.get("conversation_id"),
                    json.dumps(event.get("payload") or {}),
                    parse_ts(event["created_at"]),
                ]
            ],
            column_names=[
                "event_id",
                "event_type",
                "request_id",
                "user_id",
                "conversation_id",
                "payload",
                "created_at",
            ],
            settings=_ASYNC_INSERT_SETTINGS,
        )

    def insert_window_metrics(self, bucket: datetime, window: dict) -> tuple[int, float, dict]:
        latencies = window["response_latencies"]
        latency_p95 = p95(latencies)
        success_rate = (
            window["tool_success_count"] / window["tool_total_count"]
            if window["tool_total_count"]
            else 0.0
        )
        self._client.insert(
            "ai_metrics_1m",
            [[bucket, window["query_count"], math.floor(latency_p95), float(success_rate)]],
            column_names=["window_start", "query_count", "latency_p95_ms", "tool_success_rate"],
        )
        strategies = dict(window["strategy_counts"])
        rows = [[bucket, strategy, count] for strategy, count in strategies.items()]
        if rows:
            self._client.insert(
                "ai_strategy_mix_1m",
                rows,
                column_names=["window_start", "strategy", "count"],
            )
        return math.floor(latency_p95), success_rate, strategies
