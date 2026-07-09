import { useEffect, useRef, useState } from "react";
import {
  adminDeleteDoc,
  adminListDocs,
  adminMetrics,
  adminUploadDoc,
} from "../api/client";
import { KpiCard, Pill, Section } from "../components/kairo";

type Metrics = Awaited<ReturnType<typeof adminMetrics>>;
type Doc = Awaited<ReturnType<typeof adminListDocs>>["documents"][number];

export function AdminPage() {
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  async function refresh() {
    try {
      const [m, d] = await Promise.all([adminMetrics(), adminListDocs()]);
      setMetrics(m);
      setDocs(d.documents);
      setErr(null);
    } catch (e) {
      setErr(String(e));
    }
  }

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 15000);
    return () => clearInterval(id);
  }, []);

  async function onUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files ?? []);
    if (files.length === 0) return;
    setUploading(true);
    setErr(null);
    try {
      const results = await Promise.allSettled(
        files.map((file) => adminUploadDoc(file)),
      );
      if (fileRef.current) fileRef.current.value = "";
      await refresh();
      const failures = results.filter(
        (r): r is PromiseRejectedResult => r.status === "rejected",
      );
      if (failures.length > 0) {
        setErr(
          `${failures.length} of ${files.length} uploads failed: ${failures
            .map((f) => String(f.reason))
            .join("; ")}`,
        );
      }
    } catch (e) {
      setErr(String(e));
    } finally {
      setUploading(false);
    }
  }

  async function onDelete(doc: Doc) {
    if (!confirm(`Delete ${doc.title}?`)) return;
    setDeletingId(doc.id);
    setErr(null);
    try {
      await adminDeleteDoc(doc.id);
      await refresh();
    } catch (e) {
      setErr(String(e));
    } finally {
      setDeletingId(null);
    }
  }

  const totalQueries =
    metrics?.qps_per_min.reduce((s, r) => s + r.count, 0) ?? 0;
  const lastP95 =
    metrics?.latency_p95_ms[metrics.latency_p95_ms.length - 1]?.p95 ?? 0;
  const lastToolRate =
    metrics?.tool_success_rate[metrics.tool_success_rate.length - 1]?.rate ?? 0;
  const strategyMix = Object.entries(metrics?.strategy_mix ?? {});

  return (
    <div className="page admin">
      <header className="page-head">
        <div>
          <h1>RAG Documents</h1>
          <p className="page-sub">
            Upload and manage source files for retrieval. Files are stored in
            MinIO, tracked in Postgres, and indexed into Qdrant.
          </p>
        </div>
      </header>

      {err && <div className="error">{err}</div>}

      <div className="kpi-grid">
        <KpiCard
          label="Queries"
          value={totalQueries}
          sub="last 60 minutes"
        />
        <KpiCard
          label="Latency P95"
          value={`${lastP95} ms`}
          sub="latest minute"
          intent={lastP95 > 3000 ? "warn" : "ok"}
        />
        <KpiCard
          label="Tool Success"
          value={`${(lastToolRate * 100).toFixed(0)}%`}
          sub="latest minute"
          intent={lastToolRate < 0.95 ? "warn" : "ok"}
        />
        <KpiCard
          label="Strategy Mix"
          value={<StrategyMixValue entries={strategyMix} />}
          sub="latest aggregate"
        />
      </div>

      <Section
        title="Knowledge base files"
        hint="original files in MinIO, metadata in Postgres, vectors in Qdrant"
      >
        <div className="upload-panel">
          <div>
            <div className="upload-title">Upload source documents</div>
            <div className="upload-copy">PDF, Markdown, or text. Select one or more files. Queued files become searchable RAG context after indexing.</div>
          </div>
          <label className={`upload-button ${uploading ? "is-disabled" : ""}`}>
            {uploading ? "Queueing..." : "Choose files"}
            <input
              ref={fileRef}
              type="file"
              accept=".pdf,.md,.txt"
              multiple
              disabled={uploading}
              onChange={onUpload}
            />
          </label>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Document</th>
                <th>Status</th>
                <th>Chunks</th>
                <th>Storage</th>
                <th>Vector doc</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {docs.map((d) => (
                <tr key={d.id}>
                  <td>
                    <div className="doc-title">{d.title}</div>
                    <div className="doc-updated">{formatDate(d.updated_at)}</div>
                    {d.error_message && (
                      <div className="doc-error">
                        {cleanError(d.error_message)}
                      </div>
                    )}
                  </td>
                  <td><DocStatus status={d.status} /></td>
                  <td>{d.chunk_count}</td>
                  <td className="mono admin-path">
                    {d.storage_bucket}/{d.storage_key}
                  </td>
                  <td className="mono admin-path">
                    {d.doc_id}
                  </td>
                  <td>
                    <button
                      className="btn"
                      disabled={deletingId === d.id}
                      onClick={() => onDelete(d)}
                    >
                      {deletingId === d.id ? "Deleting..." : "Delete"}
                    </button>
                  </td>
                </tr>
              ))}
              {docs.length === 0 && (
                <tr>
                  <td colSpan={6} style={{ textAlign: "center", color: "#9099aa" }}>
                    No documents indexed.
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

function StrategyMixValue({ entries }: { entries: [string, number][] }) {
  if (entries.length === 0) return <span>-</span>;
  return (
    <div className="strategy-mix">
      {entries.map(([name, count]) => (
        <span key={name} className="strategy-mix-chip">
          <span>{name}</span>
          <b>{count}</b>
        </span>
      ))}
    </div>
  );
}

function formatDate(value: string | null) {
  if (!value) return "";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString();
}

function cleanError(value: string) {
  return value
    .replace(/^Server error '\d+ [^']+' for url '[^']+'\s*/i, "")
    .replace(/For more information check:\s*\S+/i, "")
    .replace(/^document ingest failed:\s*/i, "")
    .trim() || value;
}

function DocStatus({ status }: { status: Doc["status"] }) {
  if (status === "ready") return <Pill tone="ok">ready</Pill>;
  if (status === "failed") return <Pill tone="err">failed</Pill>;
  if (status === "processing") return <Pill tone="warn">processing</Pill>;
  if (status === "uploaded") return <Pill tone="neutral">queued</Pill>;
  return <Pill tone="neutral">{status}</Pill>;
}
