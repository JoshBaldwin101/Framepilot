import { describe, expect, it } from "vitest";
import { detailsCopyLabel, detailsTabHasContent, detailsTabText } from "./detailsCopy";

describe("execution details copy text", () => {
  const details = {
    tool_calls: [{ type: "computer_call", name: "click" }],
    execution: [{ action: "click", ok: true }],
    reasoning_summary: "Open the inventory.",
    response: "Need a hint?",
    errors: [{ code: "invalid_action" }],
  };

  it("copies the open tool call JSON", () => {
    expect(detailsTabText("tool", details)).toBe(JSON.stringify(details.tool_calls, null, 2));
  });

  it("falls back to execution when there are no tool calls", () => {
    expect(detailsTabText("tool", { execution: details.execution })).toBe(
      JSON.stringify(details.execution, null, 2),
    );
  });

  it("copies an empty tool call list as JSON", () => {
    expect(detailsTabText("tool", {})).toBe("[]");
    expect(detailsTabHasContent("tool", {})).toBe(true);
  });

  it("copies the reasoning summary and assistant message from the response tab", () => {
    expect(detailsTabText("response", details)).toBe("Open the inventory.\n\nNeed a hint?");
  });

  it("copies a response that only has a summary or only a message", () => {
    expect(detailsTabText("response", { reasoning_summary: "Click the tree." })).toBe("Click the tree.");
    expect(detailsTabText("response", { response: "Done." })).toBe("Done.");
  });

  it("treats an empty response as having nothing to copy", () => {
    expect(detailsTabText("response", {})).toBe("");
    expect(detailsTabHasContent("response", {})).toBe(false);
  });

  it("copies the open errors JSON", () => {
    expect(detailsTabText("errors", details)).toBe(JSON.stringify(details.errors, null, 2));
    expect(detailsTabText("errors", {})).toBe("[]");
  });

  it("names the copy action after the open tab", () => {
    expect(detailsCopyLabel("tool")).toBe("Copy tool call");
    expect(detailsCopyLabel("response")).toBe("Copy response");
    expect(detailsCopyLabel("errors")).toBe("Copy errors");
  });
});
