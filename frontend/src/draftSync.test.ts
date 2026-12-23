import { describe, expect, it } from "vitest";
import { shouldPreserveLocalDraft, withPreservedDraft } from "./draftSync";

describe("draft snapshot merge", () => {
  const incoming = {
    revision: 4,
    draft: { initial_user_message: "Collect woo", system_prompt: "Stay still." },
    state: "idle",
  };

  it("keeps in-progress local typing when a stale save snapshot arrives", () => {
    const localDraft = { initial_user_message: "Collect wo", system_prompt: "Stay still." };
    expect(shouldPreserveLocalDraft(3, 2)).toBe(true);
    expect(withPreservedDraft(incoming, localDraft, true)).toEqual({
      revision: 4,
      draft: localDraft,
      state: "idle",
    });
  });

  it("accepts the server draft after the latest local edit is acknowledged", () => {
    const localDraft = { initial_user_message: "Collect wo", system_prompt: "Stay still." };
    expect(shouldPreserveLocalDraft(3, 3)).toBe(false);
    expect(withPreservedDraft(incoming, localDraft, false)).toBe(incoming);
  });
});
