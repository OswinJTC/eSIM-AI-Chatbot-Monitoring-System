CREATE DATABASE IF NOT EXISTS ai_observability;

-- Raw archival of every chat-trace event
CREATE TABLE IF NOT EXISTS ai_observability.ai_chat_events_raw
(
    event_id        String,
    event_type      LowCardinality(String),
    request_id      String,
    user_id         Nullable(String),
    conversation_id Nullable(String),
    payload         String,   -- JSON string
    created_at      DateTime64(3, 'UTC')
)
ENGINE = MergeTree
PARTITION BY toYYYYMMDD(created_at)
ORDER BY (created_at, event_type);

-- 1-minute windowed metrics, written by stream-processor on window close
CREATE TABLE IF NOT EXISTS ai_observability.ai_metrics_1m
(
    window_start       DateTime('UTC'),
    query_count        UInt32,
    latency_p95_ms     UInt32,
    tool_success_rate  Float32
)
ENGINE = ReplacingMergeTree
PARTITION BY toYYYYMMDD(window_start)
ORDER BY window_start;

CREATE TABLE IF NOT EXISTS ai_observability.ai_strategy_mix_1m
(
    window_start DateTime('UTC'),
    strategy     LowCardinality(String),
    count        UInt32
)
ENGINE = SummingMergeTree(count)
PARTITION BY toYYYYMMDD(window_start)
ORDER BY (window_start, strategy);
