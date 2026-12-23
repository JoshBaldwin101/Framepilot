export type Snapshot = {
  state: string;
  phase: string | null;
  run_id: string | null;
  revision: number;
  elapsed_ms: number;
  countdown_remaining: number;
  pause_reason: string | null;
  last_error: string | null;
  turn_count: number;
  frames: { id: string; sequence: number; width: number; height: number }[];
  selected_frame_id: string | null;
  follow_latest: boolean;
  details: Record<string, unknown>;
  guidance: { id: string; text: string; state: string }[];
  preferences: Record<string, unknown>;
  draft: Record<string, unknown>;
  applied: Record<string, unknown>;
  key: { configured: boolean; source: string | null; environment_still_applies: boolean };
  displays: { id: string; label: string; width: number; height: number }[];
  context: { input_tokens: number | null; budget: number; ceiling: number; ceiling_reason: string };
  cache_hit_percent: number | null;
  latency_ms: number | null;
  waiting_ms: number | null;
  cost_usd: string;
  cost_complete: boolean;
  safety_checks: { id: string; message?: string }[];
  conversation_active: boolean;
};

let csrf = "";
let latestRevision: number | undefined;
let commandQueue: Promise<void> = Promise.resolve();

export function noteState(state: { revision?: number } | null | undefined): void {
  if (state && typeof state.revision === "number") {
    latestRevision = state.revision;
  }
}

export function resetCommandClient(): void {
  csrf = "";
  latestRevision = undefined;
  commandQueue = Promise.resolve();
}

export async function openSession(): Promise<{
  csrf: string;
  console_marker: string;
  state: Snapshot;
  ui_layout?: Record<string, unknown>;
}> {
  const response = await fetch("/api/session", { credentials: "include" });
  if (!response.ok) throw new Error("Could not open a local session");
  const body = await response.json();
  csrf = body.csrf;
  commandQueue = Promise.resolve();
  noteState(body.state);
  return body;
}

async function refreshRevision(): Promise<void> {
  try {
    const state = await apiGet<Snapshot>("/api/state");
    noteState(state);
  } catch {
    // Keep the last known revision if the refresh itself fails.
  }
}

async function sendCommand(name: string, payload: Record<string, unknown>): Promise<Snapshot> {
  const response = await fetch("/api/commands", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", "x-framepilot-csrf": csrf },
    body: JSON.stringify({ id: crypto.randomUUID(), name, payload, revision: latestRevision }),
  });
  const body = await response.json();
  if (!response.ok) {
    await refreshRevision();
    throw new Error(body.detail || "Command failed");
  }
  noteState(body);
  return body;
}

export function command(name: string, payload: Record<string, unknown> = {}): Promise<Snapshot> {
  const result = commandQueue.then(() => sendCommand(name, payload));
  commandQueue = result.then(
    () => undefined,
    () => undefined,
  );
  return result;
}

async function sendPreview(): Promise<Blob> {
  const response = await fetch("/api/preview", {
    method: "POST",
    credentials: "include",
    headers: { "x-framepilot-csrf": csrf },
  });
  if (!response.ok) {
    let detail = "Preview failed";
    try {
      const body = await response.json();
      if (body.detail) detail = String(body.detail);
    } catch {
      // Keep the default message if the error body is not JSON.
    }
    throw new Error(detail);
  }
  return response.blob();
}

export function capturePreview(): Promise<Blob> {
  const result = commandQueue.then(() => sendPreview());
  commandQueue = result.then(
    () => undefined,
    () => undefined,
  );
  return result;
}

export async function apiGet<T>(path: string): Promise<T> {
  const response = await fetch(path, { credentials: "include" });
  if (!response.ok) throw new Error(`Request failed: ${path}`);
  return response.json();
}

export async function apiSend<T>(path: string, method: string, payload?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    credentials: "include",
    headers: { "Content-Type": "application/json", "x-framepilot-csrf": csrf },
    body: payload === undefined ? undefined : JSON.stringify(payload),
  });
  const body = await response.json();
  if (!response.ok) throw new Error(body.detail || "Request failed");
  return body;
}

export function connectEvents(onEvent: (event: { kind: string; state?: Snapshot }) => void): WebSocket {
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  const socket = new WebSocket(`${protocol}://${location.host}/api/events`);
  socket.onmessage = (message) => onEvent(JSON.parse(message.data));
  return socket;
}
