import { describe, expect, it } from "vitest";
import { displayedLatencyMs, displayedWaitingMs, formatLatencyMs, latencyTone } from "./latency";

describe("latency wait timer", () => {
  it("keeps counting between snapshots while a response is in flight", () => {
    expect(displayedWaitingMs(1200, 1_000, 1_450, true)).toBe(1650);
    expect(displayedLatencyMs(800, 1200, 1_000, 1_450)).toBe(1650);
  });

  it("holds the last completed latency after the response arrives", () => {
    expect(displayedLatencyMs(4200, null, 1_000, 9_000)).toBe(4200);
    expect(displayedLatencyMs(null, null, 1_000, 9_000)).toBeNull();
  });

  it("colors the readout by wait duration", () => {
    expect(latencyTone(0)).toBe("muted");
    expect(latencyTone(2999)).toBe("muted");
    expect(latencyTone(3000)).toBe("mint");
    expect(latencyTone(8999)).toBe("mint");
    expect(latencyTone(9000)).toBe("warn");
    expect(latencyTone(14999)).toBe("warn");
    expect(latencyTone(15000)).toBe("stop");
  });

  it("formats whole milliseconds", () => {
    expect(formatLatencyMs(0)).toBe("0 ms");
    expect(formatLatencyMs(1800.9)).toBe("1800 ms");
  });
});
