"""ClickHouse query layer for Kairo analytics — class-based.

All queries read from three tables populated by the stream processor:
  * ai_chat_events_raw     — append-only event log (JSON payload string)
  * ai_metrics_1m          — 1-min windowed KPIs (qps, p95, tool success)
  * ai_strategy_mix_1m     — 1-min strategy counts

JSONExtract* on payload gives us fields without a schema change. Anything that
ai_metrics_1m doesn't cover (per-tool stats, doc usage, knowledge gaps, etc.)
is computed on-the-fly from raw events — they're cheap because the table is
small and partitioned by day.

Usage:

    from ..repositories.clickhouse_repository import analytics
    overview = analytics.overview(window_minutes=60)

The module-level `analytics` is a singleton built from project settings; other
configurations can instantiate `KairoAnalytics(...)` directly.
"""

from __future__ import annotations

import json
import logging
import math
from typing import Any, Callable, TypeVar

import clickhouse_connect

from ..config import Settings, settings

log = logging.getLogger(__name__)

T = TypeVar("T")


def _i(v: Any) -> int:
    """ClickHouse quantile/avg return NaN on empty filtered sets — coerce to 0."""
    try:
        f = float(v) if v is not None else 0.0
        return 0 if math.isnan(f) else int(f)
    except (TypeError, ValueError):
        return 0


def _f(v: Any) -> float:
    try:
        f = float(v) if v is not None else 0.0
        return 0.0 if math.isnan(f) else f
    except (TypeError, ValueError):
        return 0.0


class KairoAnalytics:
    """All Kairo ClickHouse queries, grouped on one object."""

    def __init__(self, settings: Settings) -> None:
        self._host = settings.clickhouse_host
        self._port = settings.clickhouse_port
        self._db = settings.clickhouse_db
        self._user = settings.clickhouse_user
        self._password = settings.clickhouse_password

    # ----------------------------------------------------- internals ---

    def _client(self):
        return clickhouse_connect.get_client(
            host=self._host,
            port=self._port,
            database=self._db,
            username=self._user,
            password=self._password,
        )

    def _safe(self, fn: Callable[[], T], default: T) -> T:
        """Wrap any ClickHouse call; cold/empty tables shouldn't 500 the dashboard."""
        try:
            return fn()
        except Exception as e:
            log.warning("clickhouse query failed: %s", e)
            if isinstance(default, dict):
                d = dict(default)
                d["error"] = str(e)
                return d  # type: ignore[return-value]
            return default

    # -------------------------------------------------------- traces ---

    def list_traces(
        self,
        limit: int = 50,
        strategy: str | None = None,
        status: str | None = None,        # ok | error | fallback | low_confidence
        min_latency_ms: int | None = None,
        search: str | None = None,
        window_minutes: int | None = None,
        sort: str = "recent",
    ) -> list[dict]:
        """One row per request_id with computed status flags for filtering."""
        where = ["1 = 1"]
        params: dict[str, Any] = {"lim": limit}
        if window_minutes is not None:
            where.append("created_at >= now() - INTERVAL %(w)s MINUTE")
            params["w"] = window_minutes
        having: list[str] = []
        if strategy:
            having.append(
                "anyIf(JSONExtractString(payload,'strategy'),"
                "      event_type='response_generated') = %(strategy)s"
            )
            params["strategy"] = strategy
        if min_latency_ms is not None:
            having.append(
                "anyIf(JSONExtractUInt(payload,'latency_total_ms'),"
                "      event_type='response_generated') >= %(min_lat)s"
            )
            params["min_lat"] = min_latency_ms
        if search:
            having.append(
                "positionCaseInsensitive("
                "  anyIf(JSONExtractString(payload,'query_text'),"
                "        event_type='query_received'), %(q)s) > 0"
            )
            params["q"] = search
        if status == "error":
            having.append("countIf(event_type='tool_call_end' AND "
                          "JSONExtractBool(payload,'success')=0) > 0")
        elif status == "fallback":
            having.append("anyIf(JSONExtractString(payload,'strategy'),"
                          "      event_type='response_generated')='chatting'")
        elif status == "low_confidence":
            having.append(
                "anyIf(arrayMax(JSONExtract(payload,'scores','Array(Float64)')),"
                "      event_type='rag_retrieval_done') < 0.5"
            )
        elif status == "ok":
            having.append("countIf(event_type='tool_call_end' AND "
                          "JSONExtractBool(payload,'success')=0) = 0")
        order_by_options = {
            "recent": "start_ts DESC",
            "oldest": "start_ts ASC",
            "latency_desc": "latency_ms DESC NULLS LAST, start_ts DESC",
            "latency_asc": "latency_ms ASC NULLS LAST, start_ts DESC",
            "confidence_asc": "top_score ASC NULLS LAST, start_ts DESC",
            "errors_first": "tool_errors DESC, start_ts DESC",
            "fallback_first": "strategy = 'chatting' DESC, start_ts DESC",
        }
        order_by = order_by_options.get(sort, order_by_options["recent"])

        def _q():
            sql = f"""
                SELECT
                  request_id,
                  min(created_at) AS start_ts,
                  max(created_at) AS end_ts,
                  any(user_id) AS user_id,
                  any(conversation_id) AS conversation_id,
                  anyIf(JSONExtractString(payload, 'query_text'),
                        event_type = 'query_received') AS query_text,
                  anyIf(JSONExtractString(payload, 'strategy'),
                        event_type = 'response_generated') AS strategy,
                  anyIf(JSONExtractUInt(payload, 'latency_total_ms'),
                        event_type = 'response_generated') AS latency_ms,
                  count() AS event_count,
                  countIf(event_type = 'tool_call_end') AS tool_calls,
                  countIf(event_type = 'tool_call_end'
                          AND JSONExtractBool(payload,'success')=0) AS tool_errors,
                  countIf(event_type = 'rag_retrieval_done') AS rag_hits,
                  anyIf(arrayMax(JSONExtract(payload,'scores','Array(Float64)')),
                        event_type='rag_retrieval_done') AS top_score
                FROM ai_chat_events_raw
                WHERE {' AND '.join(where)}
                GROUP BY request_id
                {('HAVING ' + ' AND '.join(having)) if having else ''}
                ORDER BY {order_by}
                LIMIT %(lim)s
            """
            return self._client().query(sql, parameters=params).result_rows

        rows = self._safe(_q, [])
        if isinstance(rows, dict):
            return [rows]
        return [
            {
                "request_id": r[0],
                "start_ts": str(r[1]),
                "end_ts": str(r[2]),
                "user_id": r[3],
                "conversation_id": r[4],
                "query": r[5],
                "strategy": r[6],
                "latency_ms": r[7],
                "event_count": r[8],
                "tool_calls": r[9],
                "tool_errors": r[10],
                "rag_hits": r[11],
                "top_score": float(r[12]) if r[12] is not None else None,
            }
            for r in rows
        ]

    def trace_detail(self, request_id: str) -> list[dict]:
        """Full event timeline, ordered, payload parsed."""
        def _q():
            return self._client().query(
                """
                SELECT event_id, event_type, payload, toString(created_at) AS ts,
                       user_id, conversation_id
                FROM ai_chat_events_raw
                WHERE request_id = %(rid)s
                ORDER BY created_at
                """,
                parameters={"rid": request_id},
            ).result_rows

        rows = self._safe(_q, [])
        if isinstance(rows, dict):
            return [rows]
        out: list[dict] = []
        for r in rows:
            try:
                payload = json.loads(r[2]) if r[2] else {}
            except Exception:
                payload = {"_raw": r[2]}
            out.append({
                "event_id": r[0],
                "event_type": r[1],
                "payload": payload,
                "created_at": r[3],
                "user_id": r[4],
                "conversation_id": r[5],
            })
        return out

    # ------------------------------------------------------ overview ---

    def overview(self, window_minutes: int = 60) -> dict:
        """Headline KPIs + a few sparklines for the home dashboard."""
        base: dict[str, Any] = {
            "window_minutes": window_minutes,
            "totals": {
                "queries": 0,
                "p95_latency_ms": 0,
                "p50_latency_ms": 0,
                "tool_success_rate": 0.0,
                "fallback_rate": 0.0,
                "low_confidence_rate": 0.0,
                "error_rate": 0.0,
            },
            "qps_series": [],
            "latency_series": [],
            "strategy_mix": {},
            "events_per_minute": [],
        }

        def _kpis():
            rows = self._client().query(
                """
                SELECT
                  countIf(event_type='query_received')                AS queries,
                  countIf(event_type='response_generated')            AS responses,
                  countIf(event_type='response_generated'
                          AND JSONExtractString(payload,'strategy')='chatting')
                                                                      AS fallbacks,
                  countIf(event_type='tool_call_end')                 AS tool_calls,
                  countIf(event_type='tool_call_end'
                          AND JSONExtractBool(payload,'success')=0)   AS tool_errors,
                  quantileIf(0.50)(JSONExtractUInt(payload,'latency_total_ms'),
                                  event_type='response_generated')    AS p50,
                  quantileIf(0.95)(JSONExtractUInt(payload,'latency_total_ms'),
                                  event_type='response_generated')    AS p95
                FROM ai_chat_events_raw
                WHERE created_at >= now() - INTERVAL %(w)s MINUTE
                """,
                parameters={"w": window_minutes},
            ).result_rows[0]
            queries, responses, fallbacks, tool_calls, tool_errors, p50, p95 = rows

            lc = self._client().query(
                """
                SELECT
                  countIf(arrayMax(JSONExtract(payload,'scores','Array(Float64)')) < 0.5
                          AND event_type='rag_retrieval_done')
                    AS low_conf,
                  countIf(event_type='rag_retrieval_done') AS total
                FROM ai_chat_events_raw
                WHERE created_at >= now() - INTERVAL %(w)s MINUTE
                """,
                parameters={"w": window_minutes},
            ).result_rows[0]
            low_conf, lc_total = lc

            return {
                "queries": _i(queries),
                "p50_latency_ms": _i(p50),
                "p95_latency_ms": _i(p95),
                "tool_success_rate":
                    1.0 - (tool_errors / tool_calls) if tool_calls else 1.0,
                "fallback_rate":
                    (fallbacks / responses) if responses else 0.0,
                "error_rate":
                    (tool_errors / tool_calls) if tool_calls else 0.0,
                "low_confidence_rate":
                    (low_conf / lc_total) if lc_total else 0.0,
            }

        base["totals"] = self._safe(_kpis, base["totals"])

        def _qps():
            rows = self._client().query(
                """
                SELECT toStartOfMinute(created_at) AS m, count() AS c
                FROM ai_chat_events_raw
                WHERE event_type='query_received'
                  AND created_at >= now() - INTERVAL %(w)s MINUTE
                GROUP BY m ORDER BY m
                """,
                parameters={"w": window_minutes},
            ).result_rows
            return [{"minute": str(r[0]), "count": int(r[1])} for r in rows]

        base["qps_series"] = self._safe(_qps, [])

        def _latency_series():
            rows = self._client().query(
                """
                SELECT
                  toStartOfMinute(created_at) AS m,
                  floor(quantile(0.50)(JSONExtractUInt(payload,'latency_total_ms'))) AS p50,
                  floor(quantile(0.95)(JSONExtractUInt(payload,'latency_total_ms'))) AS p95
                FROM ai_chat_events_raw
                WHERE event_type='response_generated'
                  AND created_at >= now() - INTERVAL %(w)s MINUTE
                GROUP BY m ORDER BY m
                """,
                parameters={"w": window_minutes},
            ).result_rows
            return [
                {"minute": str(r[0]), "p50": _i(r[1]), "p95": _i(r[2])}
                for r in rows
            ]

        base["latency_series"] = self._safe(_latency_series, [])

        def _strat_mix():
            rows = self._client().query(
                """
                SELECT JSONExtractString(payload,'strategy') AS s, count() AS c
                FROM ai_chat_events_raw
                WHERE event_type='response_generated'
                  AND created_at >= now() - INTERVAL %(w)s MINUTE
                GROUP BY s
                """,
                parameters={"w": window_minutes},
            ).result_rows
            return {(r[0] or "unknown"): int(r[1]) for r in rows}

        base["strategy_mix"] = self._safe(_strat_mix, {})

        def _events_per_minute():
            rows = self._client().query(
                """
                SELECT toStartOfMinute(created_at) AS m, event_type, count() AS c
                FROM ai_chat_events_raw
                WHERE created_at >= now() - INTERVAL %(w)s MINUTE
                GROUP BY m, event_type ORDER BY m
                """,
                parameters={"w": window_minutes},
            ).result_rows
            return [{"minute": str(r[0]), "type": r[1], "count": int(r[2])} for r in rows]

        base["events_per_minute"] = self._safe(_events_per_minute, [])
        return base

    def metrics_summary(self, window_minutes: int = 60) -> dict:
        """Legacy admin dashboard contract — reads pre-aggregated tables."""
        base: dict[str, Any] = {
            "window_minutes": window_minutes,
            "qps_per_min": [],
            "latency_p95_ms": [],
            "tool_success_rate": [],
            "strategy_mix": {},
        }

        def _q():
            rows = self._client().query(
                """
                SELECT
                  toStartOfMinute(window_start) AS minute,
                  query_count,
                  latency_p95_ms,
                  tool_success_rate
                FROM ai_metrics_1m
                WHERE window_start >= now() - INTERVAL %(w)s MINUTE
                ORDER BY minute
                """,
                parameters={"w": window_minutes},
            ).result_rows
            base["qps_per_min"] = [{"minute": str(r[0]), "count": r[1]} for r in rows]
            base["latency_p95_ms"] = [{"minute": str(r[0]), "p95": r[2]} for r in rows]
            base["tool_success_rate"] = [{"minute": str(r[0]), "rate": r[3]} for r in rows]
            mix = self._client().query(
                """
                SELECT strategy, sum(count) AS total
                FROM ai_strategy_mix_1m
                WHERE window_start >= now() - INTERVAL %(w)s MINUTE
                GROUP BY strategy
                """,
                parameters={"w": window_minutes},
            ).result_rows
            base["strategy_mix"] = {r[0]: r[1] for r in mix}
            return None

        self._safe(_q, None)
        return base

    # ----------------------------------------------------- retrieval ---

    def retrieval_stats(self, window_minutes: int = 1440) -> dict:
        out: dict[str, Any] = {
            "window_minutes": window_minutes,
            "total_retrievals": 0,
            "avg_top_score": 0.0,
            "avg_top_score_series": [],
            "score_histogram": [],
            "top_docs": [],
        }

        def _totals():
            r = self._client().query(
                """
                SELECT
                  count() AS total,
                  avg(arrayMax(JSONExtract(payload,'scores','Array(Float64)'))) AS avg_top
                FROM ai_chat_events_raw
                WHERE event_type='rag_retrieval_done'
                  AND created_at >= now() - INTERVAL %(w)s MINUTE
                """,
                parameters={"w": window_minutes},
            ).result_rows[0]
            out["total_retrievals"] = _i(r[0])
            out["avg_top_score"] = _f(r[1])
            return None

        self._safe(_totals, None)

        def _series():
            rows = self._client().query(
                """
                SELECT
                  toStartOfMinute(created_at) AS m,
                  avg(arrayMax(JSONExtract(payload,'scores','Array(Float64)'))) AS avg_top
                FROM ai_chat_events_raw
                WHERE event_type='rag_retrieval_done'
                  AND created_at >= now() - INTERVAL %(w)s MINUTE
                GROUP BY m ORDER BY m
                """,
                parameters={"w": window_minutes},
            ).result_rows
            return [{"minute": str(r[0]), "avg_top_score": _f(r[1])} for r in rows]

        out["avg_top_score_series"] = self._safe(_series, [])

        def _hist():
            rows = self._client().query(
                """
                WITH scores AS (
                  SELECT
                    arrayMax(JSONExtract(payload,'scores','Array(Float64)')) AS s
                  FROM ai_chat_events_raw
                  WHERE event_type='rag_retrieval_done'
                    AND created_at >= now() - INTERVAL %(w)s MINUTE
                )
                SELECT
                  floor(s * 10) / 10 AS bucket,
                  count() AS c
                FROM scores
                GROUP BY bucket
                ORDER BY bucket
                """,
                parameters={"w": window_minutes},
            ).result_rows
            return [{"bucket": _f(r[0]), "count": _i(r[1])} for r in rows]

        out["score_histogram"] = self._safe(_hist, [])

        def _top_docs():
            rows = self._client().query(
                """
                WITH exploded AS (
                  SELECT
                    arrayJoin(arrayZip(
                      JSONExtract(payload,'retrieved_doc_ids','Array(String)'),
                      JSONExtract(payload,'scores','Array(Float64)')
                    )) AS pair
                  FROM ai_chat_events_raw
                  WHERE event_type='rag_retrieval_done'
                    AND created_at >= now() - INTERVAL %(w)s MINUTE
                )
                SELECT
                  pair.1 AS doc_id,
                  count() AS hits,
                  avg(pair.2) AS avg_score
                FROM exploded
                WHERE doc_id != ''
                GROUP BY doc_id
                ORDER BY hits DESC
                LIMIT 25
                """,
                parameters={"w": window_minutes},
            ).result_rows
            return [
                {"doc_id": r[0], "hits": _i(r[1]), "avg_score": _f(r[2])}
                for r in rows
            ]

        out["top_docs"] = self._safe(_top_docs, [])
        return out

    def low_confidence_retrievals(
        self, window_minutes: int = 1440, threshold: float = 0.5, limit: int = 50
    ) -> list[dict]:
        def _q():
            return self._client().query(
                """
                SELECT
                  r.request_id AS rid,
                  anyIf(JSONExtractString(payload,'query_text'),
                        event_type='query_received') AS query_text,
                  arrayMax(JSONExtract(r.payload,'scores','Array(Float64)')) AS top_score,
                  JSONExtract(r.payload,'retrieved_doc_ids','Array(String)') AS docs,
                  r.created_at AS ts
                FROM ai_chat_events_raw AS r
                LEFT JOIN ai_chat_events_raw AS q
                  ON q.request_id = r.request_id
                WHERE r.event_type = 'rag_retrieval_done'
                  AND r.created_at >= now() - INTERVAL %(w)s MINUTE
                  AND arrayMax(JSONExtract(r.payload,'scores','Array(Float64)')) < %(th)s
                GROUP BY rid, r.payload, r.created_at
                ORDER BY r.created_at DESC
                LIMIT %(lim)s
                """,
                parameters={"w": window_minutes, "th": threshold, "lim": limit},
            ).result_rows

        rows = self._safe(_q, [])
        if isinstance(rows, dict):
            return [rows]
        return [
            {
                "request_id": r[0],
                "query": r[1],
                "top_score": _f(r[2]),
                "retrieved_docs": list(r[3] or []),
                "created_at": str(r[4]),
            }
            for r in rows
        ]

    # --------------------------------------------------------- tools ---

    def tool_stats(self, window_minutes: int = 1440) -> dict:
        out: dict[str, Any] = {"window_minutes": window_minutes, "tools": []}

        def _q():
            rows = self._client().query(
                """
                SELECT
                  JSONExtractString(payload,'tool_name') AS tool,
                  count() AS calls,
                  countIf(JSONExtractBool(payload,'success')) AS successes,
                  floor(quantile(0.50)(JSONExtractUInt(payload,'latency_ms'))) AS p50,
                  floor(quantile(0.95)(JSONExtractUInt(payload,'latency_ms'))) AS p95,
                  max(created_at) AS last_call
                FROM ai_chat_events_raw
                WHERE event_type = 'tool_call_end'
                  AND created_at >= now() - INTERVAL %(w)s MINUTE
                GROUP BY tool
                ORDER BY calls DESC
                """,
                parameters={"w": window_minutes},
            ).result_rows
            return [
                {
                    "tool": r[0],
                    "calls": _i(r[1]),
                    "successes": _i(r[2]),
                    "success_rate": (r[2] / r[1]) if r[1] else 0.0,
                    "p50_latency_ms": _i(r[3]),
                    "p95_latency_ms": _i(r[4]),
                    "last_call": str(r[5]),
                }
                for r in rows
            ]

        out["tools"] = self._safe(_q, [])
        return out

    def tool_failures(self, window_minutes: int = 1440, limit: int = 50) -> list[dict]:
        def _q():
            return self._client().query(
                """
                SELECT
                  request_id,
                  JSONExtractString(payload,'tool_name')  AS tool,
                  JSONExtractString(payload,'error_message') AS err,
                  JSONExtractUInt(payload,'latency_ms')   AS latency_ms,
                  toString(created_at) AS ts
                FROM ai_chat_events_raw
                WHERE event_type='tool_call_end'
                  AND JSONExtractBool(payload,'success')=0
                  AND created_at >= now() - INTERVAL %(w)s MINUTE
                ORDER BY created_at DESC
                LIMIT %(lim)s
                """,
                parameters={"w": window_minutes, "lim": limit},
            ).result_rows

        rows = self._safe(_q, [])
        if isinstance(rows, dict):
            return [rows]
        return [
            {
                "request_id": r[0],
                "tool": r[1],
                "error": r[2],
                "latency_ms": _i(r[3]),
                "created_at": r[4],
            }
            for r in rows
        ]

    def tool_latency_series(self, window_minutes: int = 1440) -> list[dict]:
        def _q():
            return self._client().query(
                """
                SELECT
                  toStartOfMinute(created_at) AS m,
                  count() AS calls,
                  floor(quantile(0.95)(JSONExtractUInt(payload,'latency_ms'))) AS p95
                FROM ai_chat_events_raw
                WHERE event_type='tool_call_end'
                  AND created_at >= now() - INTERVAL %(w)s MINUTE
                GROUP BY m ORDER BY m
                """,
                parameters={"w": window_minutes},
            ).result_rows

        rows = self._safe(_q, [])
        if isinstance(rows, dict):
            return []
        return [{"minute": str(r[0]), "calls": _i(r[1]), "p95": _i(r[2])} for r in rows]

    # -------------------------------------------------- knowledge gaps -

    def knowledge_gaps(self, window_minutes: int = 1440, limit: int = 50) -> dict:
        out: dict[str, Any] = {
            "window_minutes": window_minutes,
            "counts": {},
            "rag_no_hits": [],
            "rag_low_score": [],
            "fallback": [],
            "tool_failed": [],
            "top_unanswered_queries": [],
        }

        def _counts():
            r = self._client().query(
                """
                SELECT
                  countIf(event_type='rag_retrieval_done'
                    AND length(JSONExtract(payload,'retrieved_doc_ids','Array(String)'))=0)
                    AS no_hits,
                  countIf(event_type='rag_retrieval_done'
                    AND arrayMax(JSONExtract(payload,'scores','Array(Float64)')) < 0.45)
                    AS low_score,
                  countIf(event_type='response_generated'
                    AND JSONExtractString(payload,'strategy')='chatting')
                    AS fallbacks,
                  countIf(event_type='tool_call_end'
                    AND JSONExtractBool(payload,'success')=0)
                    AS tool_fail
                FROM ai_chat_events_raw
                WHERE created_at >= now() - INTERVAL %(w)s MINUTE
                """,
                parameters={"w": window_minutes},
            ).result_rows[0]
            return {
                "rag_no_hits": _i(r[0]),
                "rag_low_score": _i(r[1]),
                "fallback": _i(r[2]),
                "tool_failed": _i(r[3]),
            }

        out["counts"] = self._safe(_counts, out["counts"])

        def _rag_no_hits():
            return self._client().query(
                """
                SELECT
                  r.request_id,
                  anyIf(JSONExtractString(payload,'query_text'),
                        event_type='query_received') AS q,
                  toString(r.created_at) AS ts
                FROM ai_chat_events_raw r
                WHERE r.event_type='rag_retrieval_done'
                  AND length(JSONExtract(r.payload,'retrieved_doc_ids','Array(String)'))=0
                  AND r.created_at >= now() - INTERVAL %(w)s MINUTE
                GROUP BY r.request_id, r.created_at
                ORDER BY r.created_at DESC
                LIMIT %(lim)s
                """,
                parameters={"w": window_minutes, "lim": limit},
            ).result_rows

        out["rag_no_hits"] = [
            {"request_id": r[0], "query": r[1], "created_at": r[2]}
            for r in (self._safe(_rag_no_hits, []) or [])
        ]

        def _rag_low():
            return self._client().query(
                """
                SELECT
                  r.request_id,
                  anyIf(JSONExtractString(payload,'query_text'),
                        event_type='query_received') AS q,
                  arrayMax(JSONExtract(r.payload,'scores','Array(Float64)')) AS top,
                  toString(r.created_at) AS ts
                FROM ai_chat_events_raw r
                WHERE r.event_type='rag_retrieval_done'
                  AND arrayMax(JSONExtract(r.payload,'scores','Array(Float64)')) < 0.45
                  AND length(JSONExtract(r.payload,'retrieved_doc_ids','Array(String)')) > 0
                  AND r.created_at >= now() - INTERVAL %(w)s MINUTE
                GROUP BY r.request_id, r.payload, r.created_at
                ORDER BY top ASC
                LIMIT %(lim)s
                """,
                parameters={"w": window_minutes, "lim": limit},
            ).result_rows

        out["rag_low_score"] = [
            {"request_id": r[0], "query": r[1], "top_score": _f(r[2]),
             "created_at": r[3]}
            for r in (self._safe(_rag_low, []) or [])
        ]

        def _fallback():
            return self._client().query(
                """
                SELECT
                  resp.request_id,
                  anyIf(JSONExtractString(payload,'query_text'),
                        event_type='query_received') AS q,
                  toString(resp.created_at) AS ts
                FROM ai_chat_events_raw resp
                WHERE resp.event_type='response_generated'
                  AND JSONExtractString(resp.payload,'strategy')='chatting'
                  AND resp.created_at >= now() - INTERVAL %(w)s MINUTE
                GROUP BY resp.request_id, resp.created_at
                ORDER BY resp.created_at DESC
                LIMIT %(lim)s
                """,
                parameters={"w": window_minutes, "lim": limit},
            ).result_rows

        out["fallback"] = [
            {"request_id": r[0], "query": r[1], "created_at": r[2]}
            for r in (self._safe(_fallback, []) or [])
        ]

        def _tool_failed():
            return self._client().query(
                """
                SELECT
                  t.request_id,
                  anyIf(JSONExtractString(payload,'query_text'),
                        event_type='query_received') AS q,
                  JSONExtractString(t.payload,'tool_name') AS tool,
                  JSONExtractString(t.payload,'error_message') AS err,
                  toString(t.created_at) AS ts
                FROM ai_chat_events_raw t
                WHERE t.event_type='tool_call_end'
                  AND JSONExtractBool(t.payload,'success')=0
                  AND t.created_at >= now() - INTERVAL %(w)s MINUTE
                GROUP BY t.request_id, t.payload, t.created_at
                ORDER BY t.created_at DESC
                LIMIT %(lim)s
                """,
                parameters={"w": window_minutes, "lim": limit},
            ).result_rows

        out["tool_failed"] = [
            {"request_id": r[0], "query": r[1], "tool": r[2], "error": r[3],
             "created_at": r[4]}
            for r in (self._safe(_tool_failed, []) or [])
        ]

        def _top_unanswered():
            return self._client().query(
                """
                WITH bad AS (
                  SELECT request_id
                  FROM ai_chat_events_raw
                  WHERE created_at >= now() - INTERVAL %(w)s MINUTE
                    AND (
                      (event_type='response_generated'
                       AND JSONExtractString(payload,'strategy')='chatting')
                      OR
                      (event_type='rag_retrieval_done'
                       AND arrayMax(JSONExtract(payload,'scores','Array(Float64)')) < 0.45)
                    )
                  GROUP BY request_id
                )
                SELECT
                  lower(JSONExtractString(payload,'query_text')) AS q,
                  count() AS n
                FROM ai_chat_events_raw
                WHERE event_type='query_received'
                  AND request_id IN bad
                  AND length(JSONExtractString(payload,'query_text')) > 0
                GROUP BY q
                ORDER BY n DESC
                LIMIT 15
                """,
                parameters={"w": window_minutes},
            ).result_rows

        out["top_unanswered_queries"] = [
            {"query": r[0], "count": int(r[1])}
            for r in (self._safe(_top_unanswered, []) or [])
        ]
        return out

    # ----------------------------------------------------- operations -

    def operations(self, window_minutes: int = 1440) -> dict:
        out: dict[str, Any] = {
            "window_minutes": window_minutes,
            "fallback_rate": 0.0,
            "fallback_series": [],
            "error_rate": 0.0,
            "error_series": [],
            "resolution_proxy": {
                "single_turn_resolution_rate": 0.0,
                "avg_turns_per_conversation": 0.0,
                "repeat_query_rate": 0.0,
            },
            "busiest_hours": [],
            "top_users": [],
        }

        def _fallback():
            r = self._client().query(
                """
                SELECT
                  countIf(event_type='response_generated'
                          AND JSONExtractString(payload,'strategy')='chatting') AS fb,
                  countIf(event_type='response_generated') AS total
                FROM ai_chat_events_raw
                WHERE created_at >= now() - INTERVAL %(w)s MINUTE
                """,
                parameters={"w": window_minutes},
            ).result_rows[0]
            fb, total = _i(r[0]), _i(r[1])
            return (fb / total) if total else 0.0

        out["fallback_rate"] = self._safe(_fallback, 0.0)

        def _fallback_series():
            rows = self._client().query(
                """
                SELECT
                  toStartOfMinute(created_at) AS m,
                  countIf(JSONExtractString(payload,'strategy')='chatting') AS fb,
                  count() AS total
                FROM ai_chat_events_raw
                WHERE event_type='response_generated'
                  AND created_at >= now() - INTERVAL %(w)s MINUTE
                GROUP BY m ORDER BY m
                """,
                parameters={"w": window_minutes},
            ).result_rows
            return [
                {"minute": str(r[0]), "rate": (r[1] / r[2]) if r[2] else 0.0}
                for r in rows
            ]

        out["fallback_series"] = self._safe(_fallback_series, [])

        def _err_rate():
            r = self._client().query(
                """
                SELECT
                  countIf(event_type='tool_call_end'
                          AND JSONExtractBool(payload,'success')=0) AS errs,
                  countIf(event_type='tool_call_end') AS total
                FROM ai_chat_events_raw
                WHERE created_at >= now() - INTERVAL %(w)s MINUTE
                """,
                parameters={"w": window_minutes},
            ).result_rows[0]
            errs, total = _i(r[0]), _i(r[1])
            return (errs / total) if total else 0.0

        out["error_rate"] = self._safe(_err_rate, 0.0)

        def _err_series():
            rows = self._client().query(
                """
                SELECT
                  toStartOfMinute(created_at) AS m,
                  countIf(JSONExtractBool(payload,'success')=0) AS errs,
                  count() AS total
                FROM ai_chat_events_raw
                WHERE event_type='tool_call_end'
                  AND created_at >= now() - INTERVAL %(w)s MINUTE
                GROUP BY m ORDER BY m
                """,
                parameters={"w": window_minutes},
            ).result_rows
            return [
                {"minute": str(r[0]), "rate": (r[1] / r[2]) if r[2] else 0.0}
                for r in rows
            ]

        out["error_series"] = self._safe(_err_series, [])

        def _res_proxy():
            r = self._client().query(
                """
                WITH by_conv AS (
                  SELECT
                    conversation_id,
                    countDistinctIf(request_id, event_type='query_received') AS turns,
                    countIf(event_type='response_generated'
                            AND JSONExtractString(payload,'strategy')='chatting') AS fbs,
                    countIf(event_type='tool_call_end'
                            AND JSONExtractBool(payload,'success')=0) AS tool_errs
                  FROM ai_chat_events_raw
                  WHERE created_at >= now() - INTERVAL %(w)s MINUTE
                    AND conversation_id IS NOT NULL
                  GROUP BY conversation_id
                )
                SELECT
                  countIf(turns = 1 AND fbs = 0 AND tool_errs = 0) AS resolved,
                  count() AS convs,
                  avg(turns) AS avg_turns,
                  countIf(turns >= 3) / nullIf(count(),0) AS repeat_rate
                FROM by_conv
                """,
                parameters={"w": window_minutes},
            ).result_rows[0]
            resolved, convs, avg_turns, repeat_rate = r
            return {
                "single_turn_resolution_rate":
                    (resolved / convs) if convs else 0.0,
                "avg_turns_per_conversation": _f(avg_turns),
                "repeat_query_rate": _f(repeat_rate),
            }

        out["resolution_proxy"] = self._safe(_res_proxy, out["resolution_proxy"])

        def _busiest():
            rows = self._client().query(
                """
                SELECT toHour(created_at) AS h, count() AS c
                FROM ai_chat_events_raw
                WHERE event_type='query_received'
                  AND created_at >= now() - INTERVAL %(w)s MINUTE
                GROUP BY h ORDER BY h
                """,
                parameters={"w": window_minutes},
            ).result_rows
            return [{"hour": int(r[0]), "count": int(r[1])} for r in rows]

        out["busiest_hours"] = self._safe(_busiest, [])

        def _top_users():
            rows = self._client().query(
                """
                SELECT user_id, count() AS c
                FROM ai_chat_events_raw
                WHERE event_type='query_received'
                  AND user_id IS NOT NULL
                  AND created_at >= now() - INTERVAL %(w)s MINUTE
                GROUP BY user_id
                ORDER BY c DESC
                LIMIT 10
                """,
                parameters={"w": window_minutes},
            ).result_rows
            return [{"user_id": r[0], "queries": int(r[1])} for r in rows]

        out["top_users"] = self._safe(_top_users, [])
        return out


# Singleton instance used across the orchestrator.
analytics = KairoAnalytics(settings)
