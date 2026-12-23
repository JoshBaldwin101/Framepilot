const STARTABLE_STATES = new Set(["idle", "stopped"]);
const STOPPABLE_STATES = new Set(["countdown", "running", "held", "paused", "awaiting_input"]);
const PAUSABLE_STATES = new Set(["countdown", "running", "held", "awaiting_input"]);
const PREFIX_EDITABLE_STATES = new Set(["idle", "stopped", "paused"]);

export type ControlSnapshot = {
  state: string;
  key: { configured: boolean };
  displays: unknown[];
  draft: Record<string, unknown>;
};

export function canStart(snapshot: ControlSnapshot): boolean {
  if (!STARTABLE_STATES.has(snapshot.state)) return false;
  if (!snapshot.key.configured) return false;
  if (!snapshot.displays.length) return false;
  return Boolean(String(snapshot.draft.initial_user_message || "").trim());
}

export function startBlockedReason(snapshot: ControlSnapshot): string | null {
  if (canStart(snapshot)) return null;
  if (!STARTABLE_STATES.has(snapshot.state)) return "A run is already active";
  if (!snapshot.key.configured) return "Configure an API key before starting";
  if (!snapshot.displays.length) return "No display is available";
  if (!String(snapshot.draft.initial_user_message || "").trim()) return "Initial User Message is required";
  return "Start is unavailable";
}

export function canStop(state: string): boolean {
  return STOPPABLE_STATES.has(state);
}

export function canPause(state: string): boolean {
  return PAUSABLE_STATES.has(state);
}

export function canResume(state: string): boolean {
  return state === "paused";
}

export function canEditConversationPrefix(state: string): boolean {
  return PREFIX_EDITABLE_STATES.has(state);
}

export function canEditInitialUserMessage(state: string): boolean {
  return canEditConversationPrefix(state);
}
