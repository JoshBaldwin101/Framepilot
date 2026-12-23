export type LatencyTone = "muted" | "mint" | "warn" | "stop";

export function displayedWaitingMs(waitingMs: number, receivedAt: number, now: number, live: boolean): number {
  if (!live) return Math.max(0, waitingMs);
  return Math.max(0, waitingMs) + Math.max(0, now - receivedAt);
}

export function displayedLatencyMs(latencyMs: number | null, waitingMs: number | null, receivedAt: number, now: number): number | null {
  if (waitingMs != null) return displayedWaitingMs(waitingMs, receivedAt, now, true);
  if (latencyMs == null) return null;
  return Math.max(0, latencyMs);
}

export function latencyTone(ms: number): LatencyTone {
  if (ms < 3000) return "muted";
  if (ms < 9000) return "mint";
  if (ms < 15000) return "warn";
  return "stop";
}

export function formatLatencyMs(ms: number): string {
  return `${Math.floor(Math.max(0, ms))} ms`;
}

export const LATENCY_TONE_CLASS: Record<LatencyTone, string> = {
  muted: "text-[var(--muted)]",
  mint: "text-[var(--mint)]",
  warn: "text-[var(--warn)]",
  stop: "text-[var(--stop)]",
};
