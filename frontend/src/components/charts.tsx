/**
 * Small, dependency-free SVG charts for the Kairo dashboards.
 *
 * Why not Recharts: keeping the deps surface minimal (the rest of the app is
 * vanilla React + custom CSS). These render fine for the time-series sizes
 * we work with here (≤ 1440 points = 24h @ 1-min buckets).
 */
import { useMemo, useState } from "react";

const COLORS = {
  primary: "#0f766e",
  primaryFill: "rgba(15,118,110,0.12)",
  secondary: "#4f46e5",
  secondaryFill: "rgba(79,70,229,0.10)",
  ok: "#16a34a",
  warn: "#d97706",
  err: "#e11d48",
  axis: "#9aa4b5",
  grid: "#edf1f6",
  text: "#677084",
};

type Pt = { x: number; y: number };

function pathD(points: Pt[]): string {
  if (points.length === 0) return "";
  return points
    .map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(2)},${p.y.toFixed(2)}`)
    .join(" ");
}

function areaD(points: Pt[], baseY: number): string {
  if (points.length === 0) return "";
  const head = `M${points[0].x.toFixed(2)},${baseY}`;
  const body = points
    .map((p) => `L${p.x.toFixed(2)},${p.y.toFixed(2)}`)
    .join(" ");
  const tail = `L${points[points.length - 1].x.toFixed(2)},${baseY} Z`;
  return `${head} ${body} ${tail}`;
}

function fmtNum(n: number): string {
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return Number.isInteger(n) ? String(n) : n.toFixed(2);
}

function parseTimestampMs(s: string): number | null {
  // Backend stores observability timestamps in UTC. ClickHouse often returns
  // "YYYY-MM-DD HH:mm:ss" without a zone suffix, so parse it explicitly as UTC.
  const match = s.match(
    /^(\d{4})-(\d{2})-(\d{2})(?:T|\s)(\d{2}):(\d{2})(?::(\d{2})(?:\.(\d{1,3}))?)?/,
  );
  if (!match) return null;
  return Date.UTC(
    Number(match[1]),
    Number(match[2]) - 1,
    Number(match[3]),
    Number(match[4]),
    Number(match[5]),
    Number(match[6] ?? 0),
    Number((match[7] ?? "0").padEnd(3, "0")),
  );
}

function taipeiParts(s: string): { date: string; time: string } | null {
  const ms = parseTimestampMs(s);
  if (ms == null) return null;
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: "Asia/Taipei",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(new Date(ms));
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  return {
    date: `${get("month")}/${get("day")}`,
    time: `${get("hour")}:${get("minute")}`,
  };
}

function fmtTime(s: string, withDate = false): string {
  const parsed = taipeiParts(s);
  if (!parsed) return s.slice(0, withDate ? 14 : 8);
  return withDate ? `${parsed.date} ${parsed.time}` : parsed.time;
}

function spansMultipleDays(xs: string[]): boolean {
  const dates = new Set(
    xs
      .map((x) => taipeiParts(x)?.date)
      .filter((date): date is string => Boolean(date)),
  );
  return dates.size > 1;
}

// ----------------------------------------------------- Sparkline ----------

export function Sparkline({
  values,
  color = COLORS.primary,
  height = 32,
  width = 120,
}: {
  values: number[];
  color?: string;
  height?: number;
  width?: number;
}) {
  if (values.length === 0) {
    return (
      <svg width={width} height={height}>
        <line x1={0} y1={height / 2} x2={width} y2={height / 2}
              stroke={COLORS.grid} strokeWidth={1} />
      </svg>
    );
  }
  const min = Math.min(...values, 0);
  const max = Math.max(...values, 1);
  const range = max - min || 1;
  const points: Pt[] = values.map((v, i) => ({
    x: (i / Math.max(values.length - 1, 1)) * width,
    y: height - ((v - min) / range) * (height - 2) - 1,
  }));
  return (
    <svg width={width} height={height}>
      <path d={areaD(points, height)} fill={color} opacity={0.12} />
      <path d={pathD(points)} stroke={color} strokeWidth={1.5} fill="none" />
    </svg>
  );
}

// ------------------------------------------------------ LineChart ---------

type Series = {
  name: string;
  color: string;
  data: { x: string; y: number }[];
};

export function LineChart({
  series,
  height = 220,
  yLabel,
  yFormat = fmtNum,
  area = true,
}: {
  series: Series[];
  height?: number;
  yLabel?: string;
  yFormat?: (n: number) => string;
  area?: boolean;
}) {
  const [hover, setHover] = useState<{ i: number; x: number } | null>(null);
  const PAD_L = 52, PAD_R = 18, PAD_T = 18, PAD_B = 36;

  // Collect the x-axis from the first non-empty series.
  const xs = useMemo(() => {
    const s = series.find((s) => s.data.length > 0);
    return s ? s.data.map((d) => d.x) : [];
  }, [series]);

  const maxY = useMemo(() => {
    let m = 0;
    for (const s of series) for (const d of s.data) m = Math.max(m, d.y);
    return m || 1;
  }, [series]);
  const showDates = useMemo(() => spansMultipleDays(xs), [xs]);

  if (xs.length === 0) {
    return (
      <div className="chart-empty" style={{ height }}>
        no data in window
      </div>
    );
  }

  return (
    <svg
      viewBox={`0 0 800 ${height}`}
      preserveAspectRatio="none"
      style={{ width: "100%", height }}
      onMouseLeave={() => setHover(null)}
      onMouseMove={(e) => {
        const rect = (e.currentTarget as SVGSVGElement).getBoundingClientRect();
        const xPx = ((e.clientX - rect.left) / rect.width) * 800;
        if (xPx < PAD_L || xPx > 800 - PAD_R) {
          setHover(null);
          return;
        }
        const inner = 800 - PAD_L - PAD_R;
        const frac = (xPx - PAD_L) / inner;
        const i = Math.round(frac * (xs.length - 1));
        setHover({ i: Math.max(0, Math.min(xs.length - 1, i)), x: xPx });
      }}
    >
      {/* gridlines + y labels */}
      {[0, 0.25, 0.5, 0.75, 1].map((f) => {
        const y = PAD_T + (1 - f) * (height - PAD_T - PAD_B);
        return (
          <g key={f}>
            <line
              x1={PAD_L} x2={800 - PAD_R} y1={y} y2={y}
              stroke={COLORS.grid} strokeWidth={1}
            />
            <text
              x={PAD_L - 6} y={y + 4}
              textAnchor="end" fontSize={10} fill={COLORS.text}
            >
              {yFormat(maxY * f)}
            </text>
          </g>
        );
      })}
      {/* x labels: keep ticks sparse so two-column dashboard cards do not overlap. */}
      {Array.from({ length: Math.min(xs.length, showDates ? 4 : 5) }, (_, tick) => {
        const last = xs.length - 1;
        const tickCount = Math.min(xs.length, showDates ? 4 : 5);
        const i = Math.round((tick / Math.max(tickCount - 1, 1)) * last);
        const x = xs[i];
        const cx = PAD_L + (i / Math.max(last, 1)) * (800 - PAD_L - PAD_R);
        const textAnchor = i === 0 ? "start" : i === last ? "end" : "middle";
        return (
          <text
            key={i} x={cx} y={height - 8}
            textAnchor={textAnchor} fontSize={10} fill={COLORS.text}
          >
            {fmtTime(x, showDates)}
          </text>
        );
      })}
      {/* y axis label */}
      {yLabel && (
        <text
          x={6} y={PAD_T - 2}
          fontSize={10} fill={COLORS.text} fontWeight={600}
        >
          {yLabel}
        </text>
      )}

      {series.length > 1 && (
        <g transform={`translate(${800 - PAD_R - series.length * 58}, ${PAD_T - 8})`}>
          {series.map((s, i) => (
            <g key={s.name} transform={`translate(${i * 58}, 0)`}>
              <line x1={0} x2={14} y1={0} y2={0} stroke={s.color} strokeWidth={2.4} />
              <text x={18} y={4} fontSize={10} fill={COLORS.text} fontWeight={700}>
                {s.name}
              </text>
            </g>
          ))}
        </g>
      )}

      {/* series */}
      {series.map((s) => {
        const pts: Pt[] = s.data.map((d, i) => ({
          x: PAD_L + (i / Math.max(xs.length - 1, 1)) * (800 - PAD_L - PAD_R),
          y: PAD_T + (1 - d.y / maxY) * (height - PAD_T - PAD_B),
        }));
        return (
          <g key={s.name}>
            {area && (
              <path
                d={areaD(pts, height - PAD_B)}
                fill={s.color} opacity={0.12}
              />
            )}
            <path d={pathD(pts)} stroke={s.color} strokeWidth={1.8} fill="none" />
          </g>
        );
      })}

      {/* hover crosshair + tooltip */}
      {hover && (
        <g>
          <line
            x1={hover.x} x2={hover.x} y1={PAD_T} y2={height - PAD_B}
            stroke={COLORS.axis} strokeDasharray="3 3" strokeWidth={1}
          />
          {series.map((s) => {
            const d = s.data[hover.i];
            if (!d) return null;
            const y = PAD_T + (1 - d.y / maxY) * (height - PAD_T - PAD_B);
            return (
              <circle
                key={s.name} cx={hover.x} cy={y} r={3}
                fill={s.color} stroke="#fff" strokeWidth={1}
              />
            );
          })}
          <g transform={`translate(${Math.min(hover.x + 8, 620)}, ${PAD_T + 4})`}>
            <rect
              width={170} height={20 + series.length * 14}
              rx={4} fill="#1a1f2e" opacity={0.95}
            />
            <text x={8} y={14} fill="#fff" fontSize={11} fontWeight={600}>
              {fmtTime(xs[hover.i], true)}
            </text>
            {series.map((s, i) => {
              const d = s.data[hover.i];
              if (!d) return null;
              return (
                <g key={s.name} transform={`translate(8, ${28 + i * 14})`}>
                  <rect width={8} height={8} fill={s.color} rx={1} y={-7} />
                  <text x={14} y={0} fontSize={10} fill="#cbd5e1">
                    {s.name}: <tspan fill="#fff" fontWeight={600}>{yFormat(d.y)}</tspan>
                  </text>
                </g>
              );
            })}
          </g>
        </g>
      )}
    </svg>
  );
}

// ------------------------------------------------------- BarChart ---------

export function BarChart({
  data,
  height = 200,
  barColor = COLORS.primary,
  yFormat = fmtNum,
  rotateLabels = false,
  yLabel,
}: {
  data: { label: string; value: number; color?: string }[];
  height?: number;
  barColor?: string;
  yFormat?: (n: number) => string;
  rotateLabels?: boolean;
  yLabel?: string;
}) {
  const PAD_L = 44, PAD_R = 12, PAD_T = 14, PAD_B = rotateLabels ? 56 : 28;
  if (data.length === 0)
    return <div className="chart-empty" style={{ height }}>no data</div>;
  const maxY = Math.max(...data.map((d) => d.value), 1);
  const W = 800;
  const innerW = W - PAD_L - PAD_R;
  const barW = (innerW / data.length) * 0.65;
  const stride = innerW / data.length;

  return (
    <svg viewBox={`0 0 ${W} ${height}`} style={{ width: "100%", height }}>
      {[0, 0.25, 0.5, 0.75, 1].map((f) => {
        const y = PAD_T + (1 - f) * (height - PAD_T - PAD_B);
        return (
          <g key={f}>
            <line x1={PAD_L} x2={W - PAD_R} y1={y} y2={y}
                  stroke={COLORS.grid} strokeWidth={1} />
            <text x={PAD_L - 6} y={y + 4} textAnchor="end"
                  fontSize={10} fill={COLORS.text}>
              {yFormat(maxY * f)}
            </text>
          </g>
        );
      })}
      {yLabel && (
        <text x={6} y={PAD_T - 2} fontSize={10} fill={COLORS.text} fontWeight={600}>
          {yLabel}
        </text>
      )}
      {data.map((d, i) => {
        const x = PAD_L + i * stride + (stride - barW) / 2;
        const h = (d.value / maxY) * (height - PAD_T - PAD_B);
        const y = height - PAD_B - h;
        const cx = x + barW / 2;
        const label = d.label;
        return (
          <g key={i}>
            <rect
              x={x} y={y} width={barW} height={Math.max(h, 0)}
              fill={d.color || barColor} rx={2}
            >
              <title>{`${label}: ${yFormat(d.value)}`}</title>
            </rect>
            {rotateLabels ? (
              <text
                x={cx} y={height - PAD_B + 12}
                fontSize={10} fill={COLORS.text}
                transform={`rotate(-30 ${cx} ${height - PAD_B + 12})`}
                textAnchor="end"
              >
                {label}
              </text>
            ) : (
              <text
                x={cx} y={height - PAD_B + 14}
                fontSize={10} fill={COLORS.text} textAnchor="middle"
              >
                {label}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}

// ----------------------------------------------------- DonutChart ---------

const PALETTE = [
  "#0f766e", "#4f46e5", "#d97706", "#e11d48",
  "#16a34a", "#0891b2", "#7c3aed", "#c2410c",
];

export function DonutChart({
  data,
  size = 160,
}: {
  data: { label: string; value: number }[];
  size?: number;
}) {
  const total = data.reduce((s, d) => s + d.value, 0);
  if (total === 0)
    return <div className="chart-empty" style={{ height: size }}>no data</div>;

  const r = size / 2 - 4;
  const cx = size / 2;
  const cy = size / 2;
  const innerR = r * 0.6;

  let angle = -Math.PI / 2;
  const arcs = data.map((d, i) => {
    const frac = d.value / total;
    const a0 = angle;
    const a1 = angle + frac * Math.PI * 2;
    angle = a1;
    const large = a1 - a0 > Math.PI ? 1 : 0;
    const x0 = cx + r * Math.cos(a0);
    const y0 = cy + r * Math.sin(a0);
    const x1 = cx + r * Math.cos(a1);
    const y1 = cy + r * Math.sin(a1);
    const xi1 = cx + innerR * Math.cos(a1);
    const yi1 = cy + innerR * Math.sin(a1);
    const xi0 = cx + innerR * Math.cos(a0);
    const yi0 = cy + innerR * Math.sin(a0);
    const d_ = [
      `M${x0},${y0}`,
      `A${r},${r} 0 ${large} 1 ${x1},${y1}`,
      `L${xi1},${yi1}`,
      `A${innerR},${innerR} 0 ${large} 0 ${xi0},${yi0}`,
      "Z",
    ].join(" ");
    return { d: d_, color: PALETTE[i % PALETTE.length], label: d.label, value: d.value, frac };
  });

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
      <svg width={size} height={size}>
        {arcs.map((a, i) => (
          <path key={i} d={a.d} fill={a.color}>
            <title>{`${a.label}: ${a.value} (${(a.frac * 100).toFixed(0)}%)`}</title>
          </path>
        ))}
        <text x={cx} y={cy - 2} textAnchor="middle" fontSize={20}
              fill={COLORS.text} fontWeight={600}>
          {total}
        </text>
        <text x={cx} y={cy + 14} textAnchor="middle" fontSize={10} fill={COLORS.text}>
          total
        </text>
      </svg>
      <ul style={{ listStyle: "none", padding: 0, margin: 0, fontSize: 12 }}>
        {arcs.map((a, i) => (
          <li key={i} style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 4 }}>
            <span style={{
              width: 10, height: 10, background: a.color,
              display: "inline-block", borderRadius: 2,
            }} />
            <span style={{ minWidth: 90 }}>{a.label}</span>
            <span style={{ fontWeight: 600, color: "#151821" }}>
              {a.value}
            </span>
            <span style={{ color: COLORS.text }}>
              ({(a.frac * 100).toFixed(0)}%)
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

// ----------------------------------------------------- HeatStrip ----------

/** Single-row heatmap: useful for hour-of-day busyness. */
export function HeatStrip({
  cells,
  height = 28,
  labels = true,
}: {
  cells: { label: string; value: number }[];
  height?: number;
  labels?: boolean;
}) {
  if (cells.length === 0)
    return <div className="chart-empty" style={{ height: height + 18 }}>no data</div>;
  const max = Math.max(...cells.map((c) => c.value), 1);
  return (
    <div>
      <div style={{ display: "flex", gap: 2, height }}>
        {cells.map((c, i) => {
          const intensity = c.value / max;
          const bg = `rgba(15,118,110,${0.08 + intensity * 0.85})`;
          return (
            <div
              key={i}
              title={`${c.label}: ${c.value}`}
              style={{
                flex: 1, background: bg, borderRadius: 2,
                position: "relative",
              }}
            />
          );
        })}
      </div>
      {labels && (
        <div style={{
          display: "flex", gap: 2, fontSize: 9, color: COLORS.text,
          marginTop: 4,
        }}>
          {cells.map((c, i) => (
            <div key={i} style={{ flex: 1, textAlign: "center" }}>
              {i % Math.max(1, Math.floor(cells.length / 12)) === 0
                ? c.label
                : ""}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------ Progress -----------

export function ProgressBar({
  value,
  max = 1,
  color = COLORS.primary,
  height = 6,
}: {
  value: number;
  max?: number;
  color?: string;
  height?: number;
}) {
  const pct = Math.max(0, Math.min(1, value / max));
  return (
    <div style={{
      width: "100%", height, background: COLORS.grid,
      borderRadius: height, overflow: "hidden",
    }}>
      <div style={{
        width: `${pct * 100}%`, height: "100%", background: color,
        transition: "width 0.3s",
      }} />
    </div>
  );
}
