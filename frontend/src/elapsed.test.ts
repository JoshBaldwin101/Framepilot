import { describe, expect, it } from "vitest";
import { displayedElapsedMs, elapsedIsLive, formatElapsed } from "./elapsed";

describe("elapsed timer", () => {
  it("keeps counting between snapshots while a run is live", () => {
    expect(elapsedIsLive("running")).toBe(true);
    expect(elapsedIsLive("awaiting_input")).toBe(true);
    expect(displayedElapsedMs(1500, 1_000, 3_400, true)).toBe(3900);
  });

  it("holds the last snapshot value after the run stops", () => {
    expect(elapsedIsLive("stopped")).toBe(false);
    expect(elapsedIsLive("idle")).toBe(false);
    expect(displayedElapsedMs(4200, 1_000, 9_000, false)).toBe(4200);
  });

  it("formats whole seconds", () => {
    expect(formatElapsed(0)).toBe("00:00");
    expect(formatElapsed(1999)).toBe("00:01");
    expect(formatElapsed(61_000)).toBe("01:01");
  });
});
