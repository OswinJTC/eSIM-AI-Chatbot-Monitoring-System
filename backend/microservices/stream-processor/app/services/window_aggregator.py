from collections import defaultdict
from datetime import datetime
from statistics import quantiles
from typing import Optional


def parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def minute_bucket(ts: datetime) -> datetime:
    return ts.replace(second=0, microsecond=0)


def p95(values: list[float]) -> float:
    if not values:
        return 0.0
    if len(values) == 1:
        return float(values[0])
    qs = quantiles(values, n=100, method="inclusive")
    return float(qs[94])


class WindowAggregator:
    """Holds 1-min aggregates keyed by minute bucket until grace period elapses."""

    def __init__(self, grace_seconds: int = 60) -> None:
        self.grace_seconds = grace_seconds
        self.windows: dict[datetime, dict] = defaultdict(
            lambda: {
                "query_count": 0,
                "response_latencies": [],
                "tool_success_count": 0,
                "tool_total_count": 0,
                "strategy_counts": defaultdict(int),
            }
        )
        self.high_watermark: Optional[datetime] = None

    def observe(self, event: dict) -> None:
        try:
            ts = parse_ts(event["created_at"])
        except Exception:
            return
        bucket = minute_bucket(ts)
        window = self.windows[bucket]
        event_type = event.get("event_type")
        payload = event.get("payload") or {}

        if event_type == "query_received":
            window["query_count"] += 1
        elif event_type == "response_generated":
            latency = payload.get("latency_total_ms")
            if isinstance(latency, (int, float)):
                window["response_latencies"].append(latency)
            strategy = payload.get("strategy")
            if strategy:
                window["strategy_counts"][strategy] += 1
        elif event_type == "tool_call_end":
            window["tool_total_count"] += 1
            if payload.get("success"):
                window["tool_success_count"] += 1

        if self.high_watermark is None or ts > self.high_watermark:
            self.high_watermark = ts

    def closed_windows(self) -> list[tuple[datetime, dict]]:
        if self.high_watermark is None:
            return []
        cutoff = self.high_watermark.timestamp() - self.grace_seconds
        out: list[tuple[datetime, dict]] = []
        for bucket in sorted(self.windows.keys()):
            window_end = bucket.timestamp() + 60
            if window_end <= cutoff:
                out.append((bucket, self.windows.pop(bucket)))
            else:
                break
        return out
