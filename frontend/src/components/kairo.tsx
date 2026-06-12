/** Shared building blocks used across Kairo pages. */
import { ReactNode } from "react";

export function KpiCard({
  label,
  value,
  sub,
  trend,
  intent,
}: {
  label: string;
  value: ReactNode;
  sub?: ReactNode;
  trend?: ReactNode;
  intent?: "ok" | "warn" | "err";
}) {
  const bar =
    intent === "err" ? "#e11d48" :
    intent === "warn" ? "#d97706" :
    intent === "ok" ? "#16a34a" : "#0f766e";
  return (
    <div className="kpi">
      <div className="kpi-bar" style={{ background: bar }} />
      <div className="kpi-body">
        <div className="kpi-label">{label}</div>
        <div className="kpi-value">{value}</div>
        {sub && <div className="kpi-sub">{sub}</div>}
        {trend && <div className="kpi-trend">{trend}</div>}
      </div>
    </div>
  );
}

export function Section({
  title,
  hint,
  right,
  children,
}: {
  title?: ReactNode;
  hint?: string;
  right?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="k-section">
      <header className="k-section-head">
        <div>
          {title && <h2>{title}</h2>}
          {hint && <span className="k-section-hint">{hint}</span>}
        </div>
        {right}
      </header>
      <div className="k-section-body">{children}</div>
    </section>
  );
}

export type PillTone =
  | "neutral" | "ok" | "warn" | "err"
  | "rag" | "tool" | "fallback" | "query" | "response" | "llm";

export function Pill({
  children,
  tone = "neutral",
  className,
}: {
  children: ReactNode;
  tone?: PillTone;
  className?: string;
}) {
  return <span className={`k-pill k-pill-${tone}${className ? ` ${className}` : ""}`}>{children}</span>;
}

export function WindowSelect({
  value,
  onChange,
  options = [
    { label: "1h", value: 60 },
    { label: "6h", value: 360 },
    { label: "24h", value: 1440 },
    { label: "7d", value: 10080 },
  ],
}: {
  value: number;
  onChange: (v: number) => void;
  options?: { label: string; value: number }[];
}) {
  return (
    <div className="k-windowsel">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={value === o.value}
          className={`btn ${value === o.value ? "primary" : ""}`}
          onClick={() => onChange(o.value)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function strategyTone(s: string | null | undefined) {
  if (!s) return "neutral" as const;
  if (s === "rag") return "rag" as const;
  if (s === "db") return "tool" as const;
  if (s === "chatting") return "fallback" as const;
  return "neutral" as const;
}
