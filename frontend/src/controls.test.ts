import { describe, expect, it } from "vitest";
import { canEditConversationPrefix, canEditInitialUserMessage, canPause, canResume, canStart, canStop, startBlockedReason, type ControlSnapshot } from "./controls";

function snapshot(overrides: Partial<ControlSnapshot> = {}): ControlSnapshot {
  return {
    state: "idle",
    key: { configured: true },
    displays: [{ id: "DISPLAY1" }],
    draft: { initial_user_message: "Collect wood" },
    ...overrides,
  };
}

describe("run control enablement", () => {
  it("allows Start only when idle or stopped and a run can actually begin", () => {
    expect(canStart(snapshot({ state: "idle" }))).toBe(true);
    expect(canStart(snapshot({ state: "stopped" }))).toBe(true);
    expect(canStart(snapshot({ state: "running" }))).toBe(false);
    expect(canStart(snapshot({ key: { configured: false } }))).toBe(false);
    expect(canStart(snapshot({ displays: [] }))).toBe(false);
    expect(canStart(snapshot({ draft: { initial_user_message: "   " } }))).toBe(false);
  });

  it("explains why Start is blocked", () => {
    expect(startBlockedReason(snapshot({ key: { configured: false } }))).toBe("Configure an API key before starting");
    expect(startBlockedReason(snapshot({ draft: { initial_user_message: "" } }))).toBe("Initial User Message is required");
    expect(startBlockedReason(snapshot())).toBeNull();
  });

  it("allows Stop only while a run is active", () => {
    expect(canStop("idle")).toBe(false);
    expect(canStop("stopped")).toBe(false);
    expect(canStop("countdown")).toBe(true);
    expect(canStop("running")).toBe(true);
    expect(canStop("held")).toBe(true);
    expect(canStop("paused")).toBe(true);
    expect(canStop("awaiting_input")).toBe(true);
  });

  it("allows Pause and Resume only in the matching states", () => {
    expect(canPause("running")).toBe(true);
    expect(canPause("paused")).toBe(false);
    expect(canPause("idle")).toBe(false);
    expect(canResume("paused")).toBe(true);
    expect(canResume("running")).toBe(false);
  });

  it("locks conversation prefix prompts unless idle, stopped, or paused", () => {
    expect(canEditConversationPrefix("idle")).toBe(true);
    expect(canEditConversationPrefix("stopped")).toBe(true);
    expect(canEditConversationPrefix("paused")).toBe(true);
    expect(canEditConversationPrefix("countdown")).toBe(false);
    expect(canEditConversationPrefix("running")).toBe(false);
    expect(canEditConversationPrefix("held")).toBe(false);
    expect(canEditConversationPrefix("awaiting_input")).toBe(false);
    expect(canEditInitialUserMessage("running")).toBe(false);
    expect(canEditInitialUserMessage("paused")).toBe(true);
  });
});
