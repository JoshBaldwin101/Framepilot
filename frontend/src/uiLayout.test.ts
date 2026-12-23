import { beforeEach, describe, expect, it } from "vitest";

function ensureLocalStorage() {
  if (typeof globalThis.localStorage !== "undefined") return;
  const store = new Map<string, string>();
  Object.defineProperty(globalThis, "localStorage", {
    value: {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => {
        store.set(key, String(value));
      },
      removeItem: (key: string) => {
        store.delete(key);
      },
      clear: () => {
        store.clear();
      },
    },
  });
}

ensureLocalStorage();
import {
  DETAILS_TAB_STORAGE_KEY,
  INITIAL_USER_MESSAGE_HEIGHT_STORAGE_KEY,
  SIDEBAR_STORAGE_KEY,
  SYSTEM_PROMPT_HEIGHT_STORAGE_KEY,
  clampDetailsTab,
  clampTextareaHeight,
  layoutDiffersFromDefault,
  layoutFromRemote,
  persistUiLayoutLocally,
  readStoredUiLayout,
} from "./uiLayout";

describe("console layout persistence", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("restores saved sidebar width and text box heights", () => {
    persistUiLayoutLocally({
      sidebarWidth: 420,
      bottomExtra: 90,
      detailsTextSize: 18,
      systemPromptHeight: 180,
      initialUserMessageHeight: 160,
      detailsTab: "response",
    });
    expect(localStorage.getItem(SIDEBAR_STORAGE_KEY)).toBe("420");
    expect(localStorage.getItem(SYSTEM_PROMPT_HEIGHT_STORAGE_KEY)).toBe("180");
    expect(localStorage.getItem(INITIAL_USER_MESSAGE_HEIGHT_STORAGE_KEY)).toBe("160");
    expect(localStorage.getItem(DETAILS_TAB_STORAGE_KEY)).toBe("response");
    expect(readStoredUiLayout()).toEqual({
      sidebarWidth: 420,
      bottomExtra: 90,
      detailsTextSize: 18,
      systemPromptHeight: 180,
      initialUserMessageHeight: 160,
      detailsTab: "response",
    });
  });

  it("treats a saved remote layout as the restored console size", () => {
    expect(layoutFromRemote({ saved: false, sidebar_width: 420 })).toBeNull();
    expect(
      layoutFromRemote({
        saved: true,
        sidebar_width: 400,
        bottom_extra: 64,
        details_text_size: 16,
        system_prompt_height: 150,
        initial_user_message_height: 140,
        details_tab: "errors",
      }),
    ).toEqual({
      sidebarWidth: 400,
      bottomExtra: 64,
      detailsTextSize: 16,
      systemPromptHeight: 150,
      initialUserMessageHeight: 140,
      detailsTab: "errors",
    });
  });

  it("keeps a locally stored details tab when the remote layout has none", () => {
    persistUiLayoutLocally({
      sidebarWidth: 256,
      bottomExtra: 0,
      detailsTextSize: 14,
      systemPromptHeight: null,
      initialUserMessageHeight: null,
      detailsTab: "response",
    });
    expect(
      layoutFromRemote({
        saved: true,
        sidebar_width: 256,
        bottom_extra: 0,
        details_text_size: 14,
      }),
    ).toMatchObject({ detailsTab: "response" });
  });

  it("clamps text box heights and notices a customized layout", () => {
    expect(clampTextareaHeight(12)).toBe(48);
    expect(clampTextareaHeight(900)).toBe(800);
    expect(
      layoutDiffersFromDefault({
        sidebarWidth: 256,
        bottomExtra: 0,
        detailsTextSize: 14,
        systemPromptHeight: null,
        initialUserMessageHeight: null,
        detailsTab: "tool",
      }),
    ).toBe(false);
    expect(
      layoutDiffersFromDefault({
        sidebarWidth: 320,
        bottomExtra: 0,
        detailsTextSize: 14,
        systemPromptHeight: 120,
        initialUserMessageHeight: null,
        detailsTab: "tool",
      }),
    ).toBe(true);
    expect(clampDetailsTab("response")).toBe("response");
    expect(clampDetailsTab("unknown")).toBe("tool");
    expect(
      layoutDiffersFromDefault({
        sidebarWidth: 256,
        bottomExtra: 0,
        detailsTextSize: 14,
        systemPromptHeight: null,
        initialUserMessageHeight: null,
        detailsTab: "errors",
      }),
    ).toBe(true);
  });
});
