import { Fragment, ReactNode, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  kairoTraceDetail,
  kairoTraces,
  TraceEvent,
  TraceSummary,
} from "../../api/client";
import { KpiCard, Pill, Section, WindowSelect } from "../../components/kairo";

type BudgetKind = "rag" | "chat";

type BudgetRow = {
  requestId: string;
  query: string | null;
  strategy: string | null;
  kind: BudgetKind;
  createdAt: string;
  payload: any;
  llmCallName: string | null;
  llmInputMessages: any[];
  llmInputTokens: number | null;
  llmTotalTokens: number | null;
};

export function ContextBudgetPage() {
  const [windowMin, setWindowMin] = useState(1440);
  const [rows, setRows] = useState<BudgetRow[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState<string | null>(null);

  async function refresh() {
    setLoading(true);
    try {
      const { traces } = await kairoTraces({
        limit: 40,
        window_minutes: windowMin,
        sort: "recent",
      });
      const details = await Promise.all(
        traces.map(async (trace) => {
          try {
            return { trace, events: (await kairoTraceDetail(trace.request_id)).events };
          } catch {
            return { trace, events: [] as TraceEvent[] };
          }
        }),
      );
      setRows(details.flatMap(toBudgetRows));
      setErr(null);
    } catch (e) {
      setErr(String(e));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 25_000);
    return () => clearInterval(id);
  }, [windowMin]);

  const summary = useMemo(() => {
    const promptEstimates = rows
      .map((r) => Number(r.payload?.tokens?.estimated_prompt_tokens ?? 0))
      .filter((n) => n > 0);
    const avgPrompt = promptEstimates.length
      ? Math.round(promptEstimates.reduce((a, b) => a + b, 0) / promptEstimates.length)
      : 0;
    const droppedHistory = rows.reduce(
      (sum, r) => sum + Number(r.payload?.history?.dropped_messages ?? 0),
      0,
    );
    const truncated = rows.reduce(
      (sum, r) =>
        sum +
        Number(r.payload?.history?.truncated_messages ?? 0) +
        Number((r.payload?.retrieval?.truncated_doc_ids ?? []).length),
      0,
    );
    return {
      total: rows.length,
      rag: rows.filter((r) => r.kind === "rag").length,
      chat: rows.filter((r) => r.kind === "chat").length,
      avgPrompt,
      droppedHistory,
      truncated,
    };
  }, [rows]);

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Context Budget</h1>
          <p className="page-sub">
            Before every LLM call, this shows what context existed, what the
            context manager kept, what it removed, and the final prompt size sent to the model.
          </p>
        </div>
        <WindowSelect value={windowMin} onChange={setWindowMin} />
      </header>

      {err && <div className="error">{err}</div>}

      <div className="kpi-grid">
        <KpiCard
          label="Budgeted Requests"
          value={summary.total}
          sub={`${summary.rag} RAG / ${summary.chat} chat`}
        />
        <KpiCard
          label="Avg Prompt Used"
          value={summary.avgPrompt}
          sub="estimated input tokens"
        />
        <KpiCard
          label="Removed Memory"
          value={summary.droppedHistory}
          sub="old messages not sent"
          intent={summary.droppedHistory > 0 ? "warn" : "ok"}
        />
        <KpiCard
          label="Clipped Context"
          value={summary.truncated}
          sub="long chunks/messages shortened"
          intent={summary.truncated > 0 ? "warn" : "ok"}
        />
      </div>

      <Section
        title="Recent pre-inference context decisions"
        hint="Open a row to see the exact before → decision → final LLM input flow"
        right={loading ? <span className="k-section-hint">refreshing...</span> : null}
      >
        <div className="context-budget-guide">
          <span><b>1. Available context</b> Conversation memory and, for RAG, retrieved chunks.</span>
          <span><b>2. Manager decision</b> Keep recent useful context, drop old context, clip long text.</span>
          <span><b>3. Final LLM input</b> A smaller prompt that stays under budget before inference.</span>
        </div>
        <div className="table-wrap">
          <table className="compact">
            <thead>
              <tr>
                <th style={{ width: "28%" }}>Request</th>
                <th>Mode</th>
                <th>Available</th>
                <th>Sent to LLM</th>
                <th>Prompt Size</th>
                <th>Removed</th>
                <th>Clipped</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const rowKey = `${row.requestId}-${row.kind}`;
                const isOpen = expanded === rowKey;
                return (
                  <Fragment key={rowKey}>
                    <tr
                      className={`row-click ${isOpen ? "row-active" : ""}`}
                      onClick={() => setExpanded(isOpen ? null : rowKey)}
                    >
                      <td>
                        <Link
                          to={`/traces/${row.requestId}`}
                          className="link"
                          onClick={(event) => event.stopPropagation()}
                        >
                          {row.query || row.requestId}
                        </Link>
                        <div className="mono" style={{ fontSize: 11, color: "#7b8496" }}>
                          {row.createdAt.slice(0, 19)}
                        </div>
                      </td>
                      <td>
                        <Pill tone={row.kind === "rag" ? "rag" : "llm"}>
                          {row.kind === "rag" ? "RAG" : "Chat"}
                        </Pill>
                      </td>
                      <td>
                        {availableContextLabel(row)}
                      </td>
                      <td>
                        {sentContextLabel(row)}
                      </td>
                      <td>
                        {row.payload?.tokens?.estimated_prompt_tokens ?? "-"} /{" "}
                        {row.payload?.budget?.prompt_token_budget ?? "-"} tokens
                      </td>
                      <td>{removedContextCount(row)}</td>
                      <td>{clippedContextCount(row)}</td>
                    </tr>
                    {isOpen && (
                      <tr>
                        <td colSpan={7}>
                          <ContextDecisionDetail row={row} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
              {rows.length === 0 && (
                <tr>
                  <td colSpan={7} style={{ textAlign: "center", color: "#9aa3b2" }}>
                    no context budget events in this window
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Section>
    </div>
  );
}

function toBudgetRows({ trace, events }: { trace: TraceSummary; events: TraceEvent[] }): BudgetRow[] {
  return events
    .filter((event) =>
      event.event_type === "context_budget_applied" ||
      event.event_type === "chat_memory_applied",
    )
    .map((event) => {
      const kind = event.event_type === "context_budget_applied" ? "rag" : "chat";
      const llmCall = findAnswerLlmCall(events, kind, event.created_at);
      const usage = llmCall?.payload?.token_usage as any;
      return {
        requestId: trace.request_id,
        query: trace.query,
        strategy: trace.strategy,
        kind,
        createdAt: event.created_at,
        payload: event.payload,
        llmCallName: String(llmCall?.payload?.call_name ?? "") || null,
        llmInputMessages: Array.isArray(llmCall?.payload?.input_messages)
          ? (llmCall?.payload?.input_messages as any[])
          : [],
        llmInputTokens: Number(usage?.input_tokens ?? usage?.prompt_tokens ?? 0) || null,
        llmTotalTokens: Number(usage?.total_tokens ?? 0) || null,
      };
    });
}

function findAnswerLlmCall(events: TraceEvent[], kind: BudgetKind, budgetCreatedAt: string) {
  const wanted = kind === "rag" ? "rag-grounded-response" : "chat-fallback-response";
  const llmCalls = events.filter((event) => event.event_type === "llm_call");
  return (
    llmCalls.find((event) => event.payload?.call_name === wanted) ??
    llmCalls.find((event) => event.created_at >= budgetCreatedAt) ??
    llmCalls[llmCalls.length - 1]
  );
}

function availableContextLabel(row: BudgetRow) {
  const history = Number(row.payload?.history?.candidate_messages ?? 0);
  if (row.kind === "rag") {
    const chunks = Number(row.payload?.retrieval?.candidate_chunks ?? 0);
    return `${history} memory + ${chunks} chunks`;
  }
  return `${history} memory messages`;
}

function sentContextLabel(row: BudgetRow) {
  const history = Number(row.payload?.history?.selected_messages ?? 0);
  if (row.kind === "rag") {
    const chunks = Number(row.payload?.retrieval?.selected_chunks ?? 0);
    return `${history} memory + ${chunks} chunks`;
  }
  return `${history} memory messages`;
}

function removedContextCount(row: BudgetRow) {
  return (
    Number(row.payload?.history?.dropped_messages ?? 0) +
    Number(row.payload?.retrieval?.dropped_chunks ?? 0)
  );
}

function clippedContextCount(row: BudgetRow) {
  return (
    Number(row.payload?.history?.truncated_messages ?? 0) +
    Number((row.payload?.retrieval?.truncated_doc_ids ?? []).length)
  );
}

function ContextDecisionDetail({ row }: { row: BudgetRow }) {
  const estimated = Number(row.payload?.tokens?.estimated_prompt_tokens ?? 0);
  const limit = Number(row.payload?.budget?.prompt_token_budget ?? 0);
  const promptPercent = limit > 0 ? Math.min(100, Math.round((estimated / limit) * 100)) : 0;
  const actualInput = Number(row.llmInputTokens ?? 0);
  const estimateDiff = estimated && actualInput ? estimated - actualInput : 0;
  const estimateDiffPercent = estimated && actualInput
    ? Math.round((Math.abs(estimateDiff) / estimated) * 100)
    : 0;
  const historyCandidate = Number(row.payload?.history?.candidate_messages ?? 0);
  const historySelected = Number(row.payload?.history?.selected_messages ?? 0);
  const historyDropped = Number(row.payload?.history?.dropped_messages ?? 0);
  const historyTruncated = Number(row.payload?.history?.truncated_messages ?? 0);
  const selectedChunks = Number(row.payload?.retrieval?.selected_chunks ?? 0);
  const candidateChunks = Number(row.payload?.retrieval?.candidate_chunks ?? 0);
  const droppedChunks = Number(row.payload?.retrieval?.dropped_chunks ?? 0);
  const clippedDocs = row.payload?.retrieval?.truncated_doc_ids ?? [];
  const selectedDocs = row.payload?.retrieval?.selected_doc_ids ?? [];
  const removedTotal = historyDropped + droppedChunks;
  const clippedTotal = historyTruncated + clippedDocs.length;

  return (
    <div className="context-proof">
      <div className="context-proof-head">
        <div>
          <span className="context-proof-kicker">pre-inference engineering</span>
          <h3>{row.kind === "rag" ? "RAG context was selected before inference" : "Chat memory was trimmed before inference"}</h3>
        </div>
        <Pill tone={row.kind === "rag" ? "rag" : "llm"}>
          {row.kind === "rag" ? "Context Selection" : "Memory Policy"}
        </Pill>
      </div>

      <div className="context-story">
        <ProofStage
          number="1"
          title="Available Context"
          description={
            row.kind === "rag"
              ? `${historyCandidate} history messages and ${candidateChunks} retrieved chunks were candidates.`
              : `${historyCandidate} conversation messages were candidates.`
          }
          rows={[
            ["memory candidates", `${historyCandidate} messages`],
            ...(row.kind === "rag" ? ([["RAG candidates", `${candidateChunks} chunks`]] as [string, string][]) : []),
          ]}
        />

        <ProofStage
          number="2"
          title="Context Manager Decision"
          description={
            row.kind === "rag"
              ? "The manager selected memory and RAG chunks that fit the prompt budget."
              : "The memory policy kept recent chat history and removed older turns when needed."
          }
          rows={[
            ["memory sent", `${historySelected} messages`],
            ["memory removed", `${historyDropped} messages`],
            ["memory clipped", `${historyTruncated} messages`],
            ...(row.kind === "rag"
              ? ([
                  ["RAG sent", `${selectedChunks} chunks`],
                  ["RAG removed", `${droppedChunks} chunks`],
                  ["RAG clipped", `${clippedDocs.length} chunks`],
                ] as [string, string][])
              : ([["RAG", "not used for chat mode"]] as [string, string][])),
          ]}
        />

        <ProofStage
          number="3"
          title="Final LLM Input"
          description="The local estimate is computed before the call; provider usage is the exact count returned after inference."
          rows={[
            ["local estimate", `${estimated || "-"} tokens`],
            ["budget limit", `${limit || "-"} tokens`],
            ["provider actual", `${row.llmInputTokens ?? "-"} tokens`],
            ["provider total", `${row.llmTotalTokens ?? "-"} tokens`],
            ["matched call", row.llmCallName ?? "-"],
          ]}
        >
          <div className="context-proof-meter">
            <div className="context-proof-meter-head">
              <span>Prompt budget usage</span>
              <b>{promptPercent}%</b>
            </div>
            <div className="context-proof-bar">
              <span style={{ width: `${promptPercent}%` }} />
            </div>
          </div>
          {estimated > 0 && actualInput > 0 && (
            <div className="context-token-reconcile">
              <b>{estimateDiff >= 0 ? "Conservative estimate" : "Provider counted more"}</b>
              <span>
                Difference: {Math.abs(estimateDiff)} tokens ({estimateDiffPercent}%).
                Local budgeting uses a pre-call tokenizer estimate; provider actual is model-specific
                usage from the matched answer call.
              </span>
            </div>
          )}
        </ProofStage>

        <ProofStage
          number="4"
          title="Impact"
          description="Smaller prompts reduce input token cost and usually lower model latency while preserving the most relevant context."
          rows={[
            ["cost control", `${removedTotal} items not sent`],
            ["latency control", `${clippedTotal} long items clipped`],
            ["quality guard", row.kind === "rag" ? `${selectedChunks} retrieved chunks kept` : `${historySelected} recent messages kept`],
          ]}
        />
      </div>

      <DecisionEvidence row={row} />

      <div className="context-proof-notes">
        <div className="context-note">
          <b>{row.kind === "rag" ? "RAG Selection Result" : "Chat Memory Policy"}</b>
          <span>
            {row.kind === "rag"
              ? "RAG rows show retrieval selection results: which chunks were kept, removed, or clipped."
              : "Chat rows show memory policy behavior: short-term conversation history was budgeted without an extra LLM summarization call."}
          </span>
        </div>
        <div className="context-note">
          <b>Trace Evidence</b>
          <span>
            This row is emitted before the LLM call; open the request link to compare it with the final LLM token usage.
          </span>
        </div>
      </div>

      {row.kind === "rag" && selectedDocs.length > 0 && (
        <div className="context-doc-list">
          <b>Selected docs</b>
          <span>{selectedDocs.join(", ")}</span>
        </div>
      )}
    </div>
  );
}

function DecisionEvidence({ row }: { row: BudgetRow }) {
  const memory = row.payload?.evidence?.memory ?? {};
  const rag = row.payload?.evidence?.rag ?? {};
  const selected = [
    ...normalizeEvidence(memory.selected, "Memory"),
    ...normalizeEvidence(rag.selected, "RAG"),
    ...fallbackSelectedEvidence(row),
  ].slice(0, 4);
  const dropped = [
    ...normalizeEvidence(memory.dropped, "Memory"),
    ...normalizeEvidence(rag.dropped, "RAG"),
  ].slice(0, 4);
  const clipped = [
    ...normalizeEvidence(memory.clipped, "Memory"),
    ...normalizeEvidence(rag.clipped, "RAG"),
  ].slice(0, 4);
  const hasEvidence = selected.length > 0 || dropped.length > 0 || clipped.length > 0;

  if (!hasEvidence) {
    return (
      <div className="context-evidence">
        <div className="context-evidence-head">
          <div>
            <span>decision evidence</span>
            <h3>No context was selected for this request</h3>
          </div>
        </div>
        <p className="context-evidence-empty">
          The context manager emitted no selected, removed, or clipped examples for this trace.
        </p>
      </div>
    );
  }

  return (
    <div className="context-evidence">
      <div className="context-evidence-head">
        <div>
          <span>decision evidence</span>
          <h3>Examples of what the Context Manager kept, removed, or clipped</h3>
        </div>
      </div>
      <div className="context-evidence-grid">
        <EvidenceColumn title="Kept for LLM" tone="selected" items={selected} />
        <EvidenceColumn title="Removed before LLM" tone="dropped" items={dropped} />
        <EvidenceColumn title="Clipped before LLM" tone="clipped" items={clipped} />
      </div>
    </div>
  );
}

type EvidenceItem = {
  source: string;
  title: string;
  preview: string;
  meta: string;
  reason: string;
};

function normalizeEvidence(rows: any[] | undefined, source: string): EvidenceItem[] {
  return (rows ?? []).map((item) => {
    const title = item.title || item.doc_id || item.role || source;
    const score = typeof item.score === "number" ? `score ${item.score.toFixed(3)}` : null;
    const tokens = typeof item.tokens === "number" ? `${item.tokens} tokens` : null;
    return {
      source,
      title: String(title),
      preview: String(item.preview || "(empty preview)"),
      meta: [source, score, tokens].filter(Boolean).join(" · "),
      reason: String(item.reason || "Selected by context manager policy."),
    };
  });
}

function fallbackSelectedEvidence(row: BudgetRow): EvidenceItem[] {
  if (row.payload?.evidence) return [];
  const messages = row.llmInputMessages.filter((message) => message?.role !== "system");
  return messages.slice(0, 3).map((message) => ({
    source: "Final prompt",
    title: String(message.role || "message"),
    preview: compactPreview(String(message.content || "")),
    meta: "Final prompt · selected",
    reason: "This message appears in the final LLM input captured by the matched answer call.",
  }));
}

function compactPreview(text: string, limit = 180) {
  const compact = text.replace(/\s+/g, " ").trim();
  if (compact.length <= limit) return compact || "(empty preview)";
  return `${compact.slice(0, limit - 1).trim()}...`;
}

function EvidenceColumn({
  title,
  tone,
  items,
}: {
  title: string;
  tone: "selected" | "dropped" | "clipped";
  items: EvidenceItem[];
}) {
  return (
    <div className={`context-evidence-col context-evidence-${tone}`}>
      <h4>{title}</h4>
      {items.length === 0 ? (
        <div className="context-evidence-none">{emptyEvidenceText(tone)}</div>
      ) : (
        items.map((item, index) => (
          <div className="context-evidence-item" key={`${item.source}-${item.title}-${index}`}>
            <div className="context-evidence-title">
              <b>{item.title}</b>
              <span>{item.meta}</span>
            </div>
            <p>{item.preview}</p>
            <em>{item.reason}</em>
          </div>
        ))
      )}
    </div>
  );
}

function emptyEvidenceText(tone: "selected" | "dropped" | "clipped") {
  if (tone === "selected") return "No context was selected in this category.";
  if (tone === "dropped") return "Nothing was removed; all candidates fit the budget.";
  return "Nothing was clipped; selected context fit without shortening.";
}

function ProofStage({
  number,
  title,
  description,
  rows,
  children,
}: {
  number: string;
  title: string;
  description: string;
  rows: [string, string][];
  children?: ReactNode;
}) {
  return (
    <div className="context-stage">
      <div className="context-stage-head">
        <span>{number}</span>
        <div>
          <h3>{title}</h3>
          <p>{description}</p>
        </div>
      </div>
      {rows.map(([label, value]) => (
        <div className="context-stage-row" key={label}>
          <span>{label}</span>
          <b>{value}</b>
        </div>
      ))}
      {children}
    </div>
  );
}
