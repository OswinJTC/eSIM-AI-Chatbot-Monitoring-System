export function formatLatency(ms: number | null | undefined): string {
  if (ms == null) return "-";
  if (ms >= 10_000) return `${(ms / 1000).toFixed(1)}s`;
  return `${Math.round(ms)} ms`;
}
