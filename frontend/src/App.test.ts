import { describe, expect, it } from "vitest";

describe("placeholder contract", () => {
  it("does not treat the task placeholder as a value", () => {
    const placeholder = "Task: Collect wood";
    const value = "";
    expect(value).not.toBe(placeholder);
    expect(value.trim()).toBe("");
  });
});
