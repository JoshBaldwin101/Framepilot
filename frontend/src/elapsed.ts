const LIVE_ELAPSED_STATES = new Set(["countdown", "running", "held", "paused", "awaiting_input"]);

export function elapsedIsLive(state: string): boolean {
  return LIVE_ELAPSED_STATES.has(state);
}

export function displayedElapsedMs(elapsedMs: number, receivedAt: number, now: number, live: boolean): number {
  if (!live) return Math.max(0, elapsedMs);
  return Math.max(0, elapsedMs) + Math.max(0, now - receivedAt);
}

export function formatElapsed(ms: number): string {
  const total = Math.floor(Math.max(0, ms) / 1000);
  const m = String(Math.floor(total / 60)).padStart(2, "0");
  const s = String(total % 60).padStart(2, "0");
  return `${m}:${s}`;
}
