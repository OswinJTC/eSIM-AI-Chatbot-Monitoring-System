import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  GapsResponse,
  kairoGaps,
  kairoLowConfidence,
  kairoRetrievalStats,
  LowConfItem,
  RetrievalStats,
} from "../../api/client";
import { BarChart, LineChart, ProgressBar } from "../../components/charts";
import { KpiCard, Pill, Section, WindowSelect } from "../../components/kairo";

export function RagHealthPage() {
  const [windowMin, setWindowMin] = useState(1440);
  const [stats, setStats] = useState<RetrievalStats | null>(null);
  const [gaps, setGaps] = useState<GapsResponse | null>(null);
  const [lowConf, setLowConf] = useState<LowConfItem[]>([]);
  const [err, setErr] = useState<string | null>(null);

  async function refresh() {
    try {
      const [retrievalStats, gapData, lowConfidence] = await Promise.all([
        kairoRetrievalStats(windowMin),
        kairoGaps(windowMin, 25),
        kairoLowConfidence(windowMin, 0.5, 12),
      ]);
      setStats(retrievalStats);
      setGaps(gapData);
      setLowConf(lowConfidence.items);
      setErr(null);
    } catch (e) {
      setErr(String(e));
    }
  }

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 25_000);
    return () => clearInterval(id);
  }, [windowMin]);

  const maxDocHits = Math.max(1, ...(stats?.top_docs ?? []).map((d) => d.hits));
  const avgTopScore = stats?.avg_top_score ?? 0;

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>RAG Health</h1>
          <p className="page-sub">
            A compact view of retrieval quality and knowledge gaps: confidence,
            weak queries, and the documents actually driving grounded answers.
          </p>
        </div>
        <WindowSelect value={windowMin} onChange={setWindowMin} />
      </header>

      {err && <div className="error">{err}</div>}

      <div className="kpi-grid">
        <KpiCard
          label="Retrievals"
          value={stats?.total_retrievals ?? 0}
          sub={`RAG searches in last ${windowMin} min`}
        />
        <KpiCard
          label="Avg Top Score"
          value={avgTopScore.toFixed(3)}
          sub="best chunk similarity"
          intent={avgTopScore < 0.3 ? "err" : avgTopScore < 0.5 ? "warn" : "ok"}
        />
        <KpiCard
          label="No-Hit Queries"
          value={gaps?.counts.rag_no_hits ?? 0}
          sub="retrieval returned 0 chunks"
          intent={(gaps?.counts.rag_no_hits ?? 0) > 0 ? "warn" : "ok"}
        />
        <KpiCard
          label="Low-Score Queries"
          value={gaps?.counts.rag_low_score ?? 0}
          sub="best chunk below 0.45"
          intent={(gaps?.counts.rag_low_score ?? 0) > 0 ? "warn" : "ok"}
        />
      </div>

      <div className="grid-2">
        <Section title="Retrieval confidence" hint="average top score per minute">
          <LineChart
            height={220}
            yLabel="score"
            yFormat={(n) => n.toFixed(2)}
            series={[{
              name: "avg top score",
              color: "#d97706",
              data: (stats?.avg_top_score_series ?? []).map((d) => ({
                x: d.minute,
                y: d.avg_top_score,
              })),
            }]}
          />
        </Section>

        <Section title="Score distribution" hint="retrieval confidence buckets">
          <BarChart
            height={220}
            yLabel="count"
            data={(stats?.score_histogram ?? []).map((b) => ({
              label: b.bucket.toFixed(1),
              value: b.count,
              color: b.bucket < 0.3 ? "#e11d48"
                : b.bucket < 0.5 ? "#d97706" : "#16a34a",
            }))}
          />
        </Section>
      </div>

      <div className="grid-2">
        <Section title="Low-confidence queries" hint="open trace to inspect retrieved docs and answer">
          <table className="compact">
            <thead>
              <tr>
                <th>Query</th>
                <th>Score</th>
              </tr>
            </thead>
            <tbody>
              {lowConf.map((item) => (
                <tr key={item.request_id}>
                  <td>
                    <Link to={`/traces/${item.request_id}`} className="link">
                      {item.query || <em>-</em>}
                    </Link>
                  </td>
                  <td>
                    <span
                      className="score-chip"
                      style={{ background: item.top_score < 0.3 ? "#fee2e2" : "#fef3c7" }}
                    >
                      {item.top_score.toFixed(2)}
                    </span>
                  </td>
                </tr>
              ))}
              {lowConf.length === 0 && (
                <tr>
                  <td colSpan={2} style={{ textAlign: "center", color: "#9aa3b2" }}>
                    no low-confidence queries in this window
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </Section>

        <Section title="Top knowledge gaps" hint="recurring weak or unanswered questions">
          <table className="compact">
            <thead>
              <tr>
                <th>Query</th>
                <th>Count</th>
              </tr>
            </thead>
            <tbody>
              {(gaps?.top_unanswered_queries ?? []).slice(0, 10).map((item, i) => (
                <tr key={`${item.query}-${i}`}>
                  <td>{item.query || <em>-</em>}</td>
                  <td><Pill tone="warn">{item.count}x</Pill></td>
                </tr>
              ))}
              {(!gaps || gaps.top_unanswered_queries.length === 0) && (
                <tr>
                  <td colSpan={2} style={{ textAlign: "center", color: "#9aa3b2" }}>
                    no recurring gaps in this window
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </Section>
      </div>

      <Section title="Most-used documents" hint="which knowledge base docs retrieval returns most often">
        <table className="compact">
          <thead>
            <tr>
              <th style={{ width: "55%" }}>Doc ID</th>
              <th>Hits</th>
              <th>Avg score</th>
              <th>Usage</th>
            </tr>
          </thead>
          <tbody>
            {(stats?.top_docs ?? []).slice(0, 10).map((doc) => (
              <tr key={doc.doc_id}>
                <td className="mono truncate" title={doc.doc_id}>
                  {doc.doc_id}
                </td>
                <td>{doc.hits}</td>
                <td>{doc.avg_score.toFixed(3)}</td>
                <td style={{ minWidth: 140 }}>
                  <ProgressBar value={doc.hits} max={maxDocHits} />
                </td>
              </tr>
            ))}
            {(!stats || stats.top_docs.length === 0) && (
              <tr>
                <td colSpan={4} style={{ textAlign: "center", color: "#9aa3b2" }}>
                  no retrievals in this window
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </Section>
    </div>
  );
}

