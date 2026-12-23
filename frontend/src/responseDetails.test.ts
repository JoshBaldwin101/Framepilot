import { describe, expect, it } from "vitest";
import { responseDetails } from "./responseDetails";

describe("response details", () => {
  it("keeps the reasoning summary ahead of the assistant message", () => {
    expect(
      responseDetails({
        reasoning_summary: "Open the inventory.",
        response: "Need a hint?",
      }),
    ).toEqual({
      summary: "Open the inventory.",
      message: "Need a hint?",
    });
  });

  it("allows a summary with no assistant message", () => {
    expect(responseDetails({ reasoning_summary: "Click the tree.", response: null })).toEqual({
      summary: "Click the tree.",
      message: "",
    });
  });

  it("allows an assistant message with no summary", () => {
    expect(responseDetails({ response: "Done." })).toEqual({
      summary: "",
      message: "Done.",
    });
  });
});
