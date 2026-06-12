import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  kairoTraceDetail,
  kairoTraces,
  TraceEvent,
  TraceSummary,
} from "../../api/client";
import { Pill, PillTone, Section } from "../../components/kairo";
import { formatLatency } from "../../utils/format";

type StatusFilter = "" | "ok" | "error" | "fallback" | "low_confidence";
type StrategyFilter = "" | "rag" | "db" | "chatting";
type SortFilter =
  | "recent"
  | "oldest"
  | "latency_desc"
  | "latency_asc"
  | "confidence_asc"
  | "errors_first"
  | "fallback_first";

const SORT_OPTIONS: { value: SortFilter; label: string; short: string; group: string }[] = [
  { value: "recent", label: "Newest first", short: "Newest", group: "Time" },
  { value: "oldest", label: "Oldest first", short: "Oldest", group: "Time" },
  { value: "latency_desc", label: "Most latency", short: "Slowest", group: "Latency" },
  { value: "latency_asc", label: "Least latency", short: "Fastest", group: "Latency" },
  { value: "confidence_asc", label: "Low confidence", short: "Low confidence", group: "Attention" },
  { value: "errors_first", label: "Tool errors", short: "Errors", group: "Attention" },
  { value: "fallback_first", label: "Fallbacks", short: "Fallbacks", group: "Attention" },
];

export function TracesPage() {
  const { requestId } = useParams<{ requestId?: string }>();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<StatusFilter>("");
  const [strategy, setStrategy] = useState<StrategyFilter>("");
  const [minLat, setMinLat] = useState<number | "">("");
  const [sort, setSort] = useState<SortFilter>(
    parseSort(searchParams.get("sort")),
  );

  async function refresh() {
    setLoading(true);
    setErr(null);
    try {
      const { traces } = await kairoTraces({
        limit: 100,
        strategy: strategy || undefined,
        status: status || undefined,
        min_latency_ms: minLat === "" ? undefined : Number(minLat),
        search: search || undefined,
        sort,
      });
      setTraces(traces);
    } catch (e) {
      setErr(String(e));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refresh();
  }, [status, strategy, minLat, sort]);

  useEffect(() => {
    const id = setTimeout(refresh, 300);
    return () => clearTimeout(id);
  }, [search]);

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Traces</h1>
          <p className="page-sub">
            Per-request event timelines reconstructed from the Kafka to ClickHouse
            pipeline. Drill into any chat turn to see routing, retrieval, tool
            calls, and response generation in order.
          </p>
        </div>
      </header>

      {err && <div className="error">{err}</div>}

      <div className="filter-row">
        <input
          className="text-input"
          placeholder="Search query text..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") refresh(); }}
        />
        <select className="text-input" value={strategy}
                onChange={(e) => setStrategy(e.target.value as StrategyFilter)}>
          <option value="">all strategies</option>
          <option value="rag">rag</option>
          <option value="db">db</option>
          <option value="chatting">chatting (fallback)</option>
        </select>
        <select className="text-input" value={status}
                onChange={(e) => setStatus(e.target.value as StatusFilter)}>
          <option value="">all statuses</option>
          <option value="ok">ok</option>
          <option value="error">tool error</option>
          <option value="fallback">fallback</option>
          <option value="low_confidence">low confidence</option>
        </select>
        <input
          className="text-input"
          type="number" placeholder="min latency ms"
          value={minLat}
          onChange={(e) => setMinLat(e.target.value === "" ? "" : Number(e.target.value))}
          style={{ maxWidth: 140 }}
        />
      </div>

      <div className="sort-strip" aria-label="Sort traces">
        <span>Sort by</span>
        <div className="sort-strip-options">
          {SORT_OPTIONS.map((option) => (
            <button
              key={option.value}
              type="button"
              className={`sort-strip-option ${option.value === sort ? "active" : ""}`}
              aria-pressed={option.value === sort}
              onClick={() => setSort(option.value)}
            >
              {option.short}
            </button>
          ))}
        </div>
      </div>

      <div className="trace-layout">
        <div className="trace-list">
          <div className="list-head">
            {loading ? "updating traces..." : `${traces.length} trace${traces.length === 1 ? "" : "s"}`}
          </div>
          <div className="trace-items">
            {traces.map((t) => (
              <button
                key={t.request_id}
                type="button"
                onClick={() => navigate(`/traces/${t.request_id}`)}
                className={`trace-row-card ${requestId === t.request_id ? "active" : ""}`}
              >
                <span className="trace-message-line">
                  <span className="trace-avatar">
                    {t.avatar_url ? (
                      <img src={t.avatar_url} alt={`${t.user_name || "User"} avatar`} />
                    ) : (
                      initials(t.user_name)
                    )}
                  </span>
                  <b>{t.user_name || "Unknown user"}</b>
                  <span className="trace-query" title={t.query || ""}>
                    {t.query || <em>-</em>}
                  </span>
                </span>
                {t.previous_agent_response && (
                  <span className="trace-prev-answer" title={t.previous_agent_response}>
                    <b>Previous message</b>
                    <span>{t.previous_agent_response}</span>
                  </span>
                )}
                <span className="trace-row-meta">
                  <span
                    className={`trace-strategy trace-strategy-${traceStrategyClass(t.strategy)}`}
                    title="chat type"
                  >
                    {t.strategy || "-"}
                  </span>
                  <span className="trace-latency">
                    {formatLatency(t.latency_ms)}
                  </span>
                  <TraceStatusPill trace={t} />
                </span>
              </button>
            ))}
            {traces.length === 0 && (
              <div className="trace-empty">no traces match these filters</div>
            )}
          </div>
        </div>

        <div className="trace-detail">
          {requestId ? (
            <TraceDetail requestId={requestId} />
          ) : (
            <div className="chart-empty">
              Pick a trace to see the full event timeline
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function TraceStatusPill({ trace }: { trace: TraceSummary }) {
  if (trace.tool_errors > 0) return <Pill className="trace-status-pill" tone="err">tool error</Pill>;
  if (trace.strategy === "chatting") return <Pill className="trace-status-pill" tone="fallback">fallback</Pill>;
  if (trace.top_score != null && trace.top_score < 0.5) {
    return <Pill className="trace-status-pill" tone="warn">low confidence</Pill>;
  }
  return <Pill className="trace-status-pill" tone="ok">ok</Pill>;
}

function initials(name: string | null): string {
  const parts = (name || "Unknown").trim().split(/\s+/).filter(Boolean);
  return (parts[0]?.[0] || "U").toUpperCase();
}

function traceStrategyClass(strategy: string | null | undefined): string {
  if (strategy === "rag") return "rag";
  if (strategy === "db") return "tool";
  if (strategy === "chatting") return "chatting";
  return "neutral";
}

function parseSort(raw: string | null): SortFilter {
  return SORT_OPTIONS.some((option) => option.value === raw)
    ? raw as SortFilter
    : "recent";
}

// -------------------------------------------------------- TraceDetail ----

function TraceDetail({ requestId }: { requestId: string }) {
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setEvents([]);
    setErr(null);
    kairoTraceDetail(requestId)
      .then((r) => !cancelled && setEvents(r.events))
      .catch((e) => !cancelled && setErr(String(e)));
    return () => { cancelled = true; };
  }, [requestId]);

  const base = events[0] ? eventTimeMs(events[0].created_at) : 0;
  const total = events.length > 0
    ? eventTimeMs(events[events.length - 1].created_at) - base
    : 0;

  const summary = useMemo(() => {
    const types = new Set(events.map((e) => e.event_type));
    const toolEnds = events.filter((e) => e.event_type === "tool_call_end");
    const tools = toolEnds.map((e) => (e.payload as any).tool_name);
    const query = events.find((e) => e.event_type === "query_received");
    const rag = events.find((e) => e.event_type === "rag_retrieval_done");
    const contextBudget = events.find((e) => e.event_type === "context_budget_applied");
    const chatMemory = events.find((e) => e.event_type === "chat_memory_applied");
    const resp = events.find((e) => e.event_type === "response_generated");
    const llmCalls = events
      .filter((e) => e.event_type === "llm_call")
      .map((e) => e.payload as any);
    const llmTotals = llmCalls.reduce(
      (acc, call) => {
        const usage = call.token_usage || {};
        acc.input += Number(usage.input_tokens ?? usage.prompt_tokens ?? 0);
        acc.output += Number(usage.output_tokens ?? usage.completion_tokens ?? 0);
        acc.total += Number(usage.total_tokens ?? 0);
        return acc;
      },
      { input: 0, output: 0, total: 0 },
    );
    return {
      eventCount: events.length,
      userId: events.find((e) => e.user_id)?.user_id ?? null,
      userName: events.find((e) => e.user_name)?.user_name ?? null,
      conversationId: events.find((e) => e.conversation_id)?.conversation_id ?? null,
      strategies: types,
      tools,
      question: traceQuestion(query?.payload),
      ragScores: (rag?.payload as any)?.scores as number[] | undefined,
      contextBudget: (contextBudget?.payload ?? chatMemory?.payload) as any,
      contextBudgetKind: contextBudget ? "rag" : chatMemory ? "chat" : null,
      response: resp?.payload as any,
      llmCalls,
      llmTotals,
    };
  }, [events]);
  const breakdown = useMemo(() => buildLatencyBreakdown(events), [events]);

  if (err) return <div className="error">{err}</div>;
  if (events.length === 0) return <div className="chart-empty">loading...</div>;

  return (
    <div>
      {summary.response && (
        <Section
          title={
            <div className="conversation-identity">
              <span className="conversation-avatar">
                {events.find((e) => e.avatar_url)?.avatar_url ? (
                  <img
                    src={events.find((e) => e.avatar_url)?.avatar_url || ""}
                    alt={`${summary.userName || "User"} avatar`}
                  />
                ) : (
                  initials(summary.userName)
                )}
              </span>
              <div className="conversation-identity-copy">
                <b>
                  {summary.userName || "Unknown user"}
                  {summary.userId && <span>({summary.userId})</span>}
                </b>
                <span title={requestId}>request_id: {requestId}</span>
                {summary.conversationId && (
                  <span title={summary.conversationId}>
                    conversation_id: {summary.conversationId}
                  </span>
                )}
              </div>
            </div>
          }
        >
          <div className="turn-card">
            <div className="turn-card-head">
              <span className="turn-title">User asked</span>
              <div className="turn-chips">
                <span>{summary.response.strategy}</span>
                <span>{formatLatency(summary.response.latency_total_ms)}</span>
                {summary.response.token_usage && (
                  <span>
                    {summary.response.token_usage.input_tokens}/{summary.response.token_usage.output_tokens} tokens
                  </span>
                )}
              </div>
            </div>
            <TurnText
              className="turn-question-text"
              empty="no question captured"
              maxChars={90}
              text={summary.question}
            />
            <TurnText
              className="turn-answer-text"
              empty="no answer text"
              maxChars={260}
              text={summary.response.response_text}
            />
          </div>
        </Section>
      )}

      <Section
        title="Latency breakdown"
        hint="event-to-event gaps; large gaps show where the request waited"
      >
        <div className="table-wrap">
            <table className="compact latency-breakdown-table">
            <thead>
              <tr>
                <th>Step</th>
                <th>At</th>
                <th>Duration</th>
                <th>Payload</th>
              </tr>
            </thead>
            <tbody>
              {breakdown.map((row, i) => (
                <tr key={`${row.event}-${i}`}>
                  <td><Pill tone={eventTone(row.event)}>{row.event}</Pill></td>
                  <td className="mono">+{formatLatency(row.offsetMs)}</td>
                  <td>{i === 0 ? "-" : formatLatency(row.deltaMs)}</td>
                  <td><PayloadCell event={row.traceEvent} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <Section title="Visual timeline" hint="event order proportional to wall-clock">
        <VisualTimeline events={events} base={base} total={total} />
      </Section>

      {summary.contextBudget && (
        <Section title="Context budget" hint="pre-call context and conversation memory selection">
          <div className="kv-row llm-cost-summary">
            <span>
              prompt budget: <b>{summary.contextBudget.budget?.prompt_token_budget ?? "-"}</b>
            </span>
            <span>
              estimated prompt: <b>{summary.contextBudget.tokens?.estimated_prompt_tokens ?? "-"}</b>
            </span>
            {summary.contextBudgetKind === "rag" && (
              <span>
                RAG context: <b>{summary.contextBudget.tokens?.rag_context_tokens ?? "-"}</b>
              </span>
            )}
            <span>
              history: <b>{summary.contextBudget.tokens?.history_tokens ?? "-"}</b>
            </span>
          </div>
          <div className="table-wrap llm-cost-table-wrap">
            <table className="llm-cost-table">
              <thead>
                <tr>
                  <th>Area</th>
                  <th>Candidate</th>
                  <th>Selected</th>
                  <th>Dropped</th>
                  <th>Notes</th>
                </tr>
              </thead>
              <tbody>
                {summary.contextBudgetKind === "rag" && (
                  <tr>
                    <td>RAG chunks</td>
                    <td>{summary.contextBudget.retrieval?.candidate_chunks ?? 0}</td>
                    <td>{summary.contextBudget.retrieval?.selected_chunks ?? 0}</td>
                    <td>{summary.contextBudget.retrieval?.dropped_chunks ?? 0}</td>
                    <td>
                      truncated: {(summary.contextBudget.retrieval?.truncated_doc_ids ?? []).join(", ") || "-"}
                    </td>
                  </tr>
                )}
                <tr>
                  <td>History</td>
                  <td>{summary.contextBudget.history?.candidate_messages ?? 0}</td>
                  <td>{summary.contextBudget.history?.selected_messages ?? 0}</td>
                  <td>{summary.contextBudget.history?.dropped_messages ?? 0}</td>
                  <td>
                    {summary.contextBudgetKind === "rag"
                      ? `selected docs: ${(summary.contextBudget.retrieval?.selected_doc_ids ?? []).join(", ") || "-"}`
                      : `truncated messages: ${summary.contextBudget.history?.truncated_messages ?? 0}`}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </Section>
      )}

      {summary.llmCalls.length > 0 && (
        <Section title="LLM cost" hint="all model calls in this request">
          <div className="kv-row llm-cost-summary">
            <span>calls: <b>{summary.llmCalls.length}</b></span>
            <span>input: <b>{summary.llmTotals.input}</b></span>
            <span>output: <b>{summary.llmTotals.output}</b></span>
            <span>total: <b>{summary.llmTotals.total}</b></span>
          </div>
          <div className="table-wrap llm-cost-table-wrap">
            <table className="llm-cost-table">
              <thead>
                <tr>
                  <th>Call</th>
                  <th>Model</th>
                  <th>Input</th>
                  <th>Output</th>
                  <th>Total</th>
                  <th>Latency</th>
                </tr>
              </thead>
              <tbody>
                {summary.llmCalls.map((call, i) => {
                  const usage = call.token_usage || {};
                  return (
                    <tr key={`${call.call_name || "llm"}-${i}`}>
                      <td>{call.call_name || "-"}</td>
                      <td>{call.model || "-"}</td>
                      <td>{usage.input_tokens ?? usage.prompt_tokens ?? 0}</td>
                      <td>{usage.output_tokens ?? usage.completion_tokens ?? 0}</td>
                      <td>{usage.total_tokens ?? 0}</td>
                      <td>{call.latency_ms ?? 0} ms</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Section>
      )}

    </div>
  );
}

function VisualTimeline({
  events, base, total,
}: { events: TraceEvent[]; base: number; total: number }) {
  if (events.length === 0 || total <= 0) {
    return <div className="chart-empty">single-point trace</div>;
  }
  const tones = Array.from(new Set(events.map((ev) => eventTone(ev.event_type))));
  const width = 900;
  const height = 164;
  const padLeft = 54;
  const padRight = 34;
  const axisY = 78;
  const plotWidth = width - padLeft - padRight;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((ratio) => {
    const value = Math.round(total * ratio);
    return {
      value,
      x: padLeft + ratio * plotWidth,
    };
  });
  return (
    <div className="visual-timeline">
      <svg className="timeline-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Event timeline plotted by elapsed milliseconds">
        <rect x="0" y="0" width={width} height={height} rx="8" className="timeline-chart-bg" />
        {ticks.map((tick) => (
          <g key={tick.value}>
            <line x1={tick.x} x2={tick.x} y1={34} y2={axisY + 24} className="timeline-grid" />
            <text x={tick.x} y={axisY + 47} textAnchor="middle" className="timeline-tick">
              +{formatLatency(tick.value)}
            </text>
          </g>
        ))}
        <line x1={padLeft} x2={width - padRight} y1={axisY} y2={axisY} className="timeline-axis-line" />
        <text x={padLeft} y={24} textAnchor="start" className="timeline-axis-caption">0 ms</text>
        <text x={width / 2} y={24} textAnchor="middle" className="timeline-axis-title">{events.length} events</text>
        <text x={width - padRight} y={24} textAnchor="end" className="timeline-axis-caption">
          {formatLatency(total)} total
        </text>
        {events.map((ev, i) => {
          const offset = eventTimeMs(ev.created_at) - base;
          const tone = eventTone(ev.event_type);
          const x = padLeft + (offset / total) * plotWidth;
          const y = axisY + eventLane(i);
          return (
            <g
              key={ev.event_id || i}
              className={`timeline-point timeline-point-${tone}`}
            >
              <line x1={x} x2={x} y1={axisY} y2={y} className="timeline-point-stem" />
              <circle cx={x} cy={y} r="8" className="timeline-point-ring" />
              <circle cx={x} cy={y} r="4" className="timeline-point-core" />
              <title>{`${eventLabel(ev.event_type)} @ +${formatLatency(offset)}`}</title>
            </g>
          );
        })}
      </svg>
      <div className="timeline-key">
        {tones.map((tone) => (
          <span className={`timeline-key-item timeline-event-${tone}`} key={tone}>
            <span />
            {eventGroupLabel(tone)}
          </span>
        ))}
      </div>
    </div>
  );
}

function eventLane(index: number): number {
  return index % 2 === 0 ? -24 : 24;
}

function eventLabel(event: string): string {
  if (event === "query_received") return "Query received";
  if (event === "rag_retrieval_done") return "RAG retrieval";
  if (event === "context_budget_applied") return "Context budget applied";
  if (event === "chat_memory_applied") return "Chat memory applied";
  if (event === "tool_call_start") return "Tool call start";
  if (event === "tool_call_end") return "Tool call end";
  if (event === "llm_call") return "LLM call";
  if (event === "response_generated") return "Response generated";
  return event.replace(/_/g, " ");
}

function eventGroupLabel(tone: PillTone): string {
  if (tone === "query") return "Query";
  if (tone === "rag") return "RAG";
  if (tone === "llm") return "LLM";
  if (tone === "tool") return "Tool";
  if (tone === "response") return "Response";
  return "Other";
}

function eventTimeMs(raw: string): number {
  const normalized = raw.includes("T") ? raw : raw.replace(" ", "T");
  const withZone = /(?:Z|[+-]\d{2}:?\d{2})$/.test(normalized) ? normalized : `${normalized}Z`;
  return new Date(withZone).getTime();
}

function traceQuestion(payload: TraceEvent["payload"] | undefined): string | null {
  if (!payload) return null;
  const raw = payload.query_text ?? payload.message ?? payload.question;
  return typeof raw === "string" && raw.trim() ? raw : null;
}

function TurnText({
  className,
  empty,
  maxChars,
  text,
}: {
  className: string;
  empty: string;
  maxChars: number;
  text: string | null | undefined;
}) {
  const [expanded, setExpanded] = useState(false);
  const value = typeof text === "string" && text.trim() ? text : "";
  if (!value) return <div className={className}><em>{empty}</em></div>;
  const isLong = value.length > maxChars;
  const visible = !isLong || expanded ? value : `${value.slice(0, maxChars).trimEnd()}...`;
  return (
    <div className={`${className}${isLong && !expanded ? " turn-text-collapsed" : ""}`}>
      <span className="turn-text-copy">{visible}</span>
      {isLong && (
        <div className="turn-expand-row">
          <button
            type="button"
            className="turn-expand"
            onClick={() => setExpanded((current) => !current)}
          >
            {expanded ? "Show less" : "Show more"}
          </button>
        </div>
      )}
    </div>
  );
}

function buildLatencyBreakdown(events: TraceEvent[]) {
  if (events.length === 0) return [];
  const base = eventTimeMs(events[0].created_at);
  return events.map((ev, i) => {
    const at = eventTimeMs(ev.created_at);
    const prev = i === 0 ? at : eventTimeMs(events[i - 1].created_at);
    return {
      event: ev.event_type,
      traceEvent: ev,
      offsetMs: at - base,
      deltaMs: at - prev,
    };
  });
}

function PayloadCell({ event }: { event: TraceEvent }) {
  const fullJson = JSON.stringify(event.payload, null, 2);
  const preview = compactPayloadPreview(event.payload);
  const isLong = fullJson.length > 180 || fullJson.split("\n").length > 5;
  return (
    <details className="payload-inline" open={!isLong}>
      <summary>
        <code>{preview}</code>
      </summary>
      <pre>{fullJson}</pre>
    </details>
  );
}

function compactPayloadPreview(payload: Record<string, unknown>): string {
  const text = JSON.stringify(payload);
  if (!text) return "{}";
  return text.length > 120 ? `${text.slice(0, 117)}...` : text;
}

function eventTone(t: string): PillTone {
  if (t.startsWith("query")) return "query";
  if (t.startsWith("rag")) return "rag";
  if (t.startsWith("context")) return "rag";
  if (t.startsWith("chat_memory")) return "llm";
  if (t.startsWith("llm")) return "llm";
  if (t.startsWith("tool")) return "tool";
  if (t.startsWith("response")) return "response";
  return "neutral";
}
