import { DETAILS_TEXT_SIZE_DEFAULT, clampDetailsTextSize } from "./detailsTextSize";

export const SIDEBAR_DEFAULT_WIDTH = 256;
export const SIDEBAR_MIN_WIDTH = 200;
export const SIDEBAR_MAX_WIDTH = 800;
export const SIDEBAR_STORAGE_KEY = "framepilot.sidebarWidth";
export const BOTTOM_STORAGE_KEY = "framepilot.bottomExtra";
export const SYSTEM_PROMPT_HEIGHT_STORAGE_KEY = "framepilot.systemPromptHeight";
export const INITIAL_USER_MESSAGE_HEIGHT_STORAGE_KEY = "framepilot.initialUserMessageHeight";
export const DETAILS_TAB_STORAGE_KEY = "framepilot.detailsTab";
export const TEXTAREA_MIN_HEIGHT = 48;
export const TEXTAREA_MAX_HEIGHT = 800;
export const BOTTOM_EXTRA_MAX = 4000;
export const DETAILS_TABS = ["tool", "response", "errors"] as const;
export type DetailsTab = (typeof DETAILS_TABS)[number];
export const DETAILS_TAB_DEFAULT: DetailsTab = "tool";

export type UiLayout = {
  sidebarWidth: number;
  bottomExtra: number;
  detailsTextSize: number;
  systemPromptHeight: number | null;
  initialUserMessageHeight: number | null;
  detailsTab: DetailsTab;
};

export type RemoteUiLayout = {
  saved?: boolean;
  sidebar_width?: unknown;
  bottom_extra?: unknown;
  details_text_size?: unknown;
  system_prompt_height?: unknown;
  initial_user_message_height?: unknown;
  details_tab?: unknown;
};

export function sidebarMaxWidth(): number {
  if (typeof window === "undefined") return SIDEBAR_MAX_WIDTH;
  return Math.min(SIDEBAR_MAX_WIDTH, Math.max(SIDEBAR_MIN_WIDTH, Math.floor(window.innerWidth * 0.7)));
}

export function clampSidebarWidth(width: number): number {
  return Math.min(sidebarMaxWidth(), Math.max(SIDEBAR_MIN_WIDTH, Math.round(width)));
}

export function clampBottomExtra(extra: number): number {
  if (!Number.isFinite(extra)) return 0;
  return Math.min(BOTTOM_EXTRA_MAX, Math.max(0, Math.round(extra)));
}

export function clampTextareaHeight(height: number): number {
  if (!Number.isFinite(height)) return TEXTAREA_MIN_HEIGHT;
  return Math.min(TEXTAREA_MAX_HEIGHT, Math.max(TEXTAREA_MIN_HEIGHT, Math.round(height)));
}

export function isDetailsTab(value: unknown): value is DetailsTab {
  return typeof value === "string" && (DETAILS_TABS as readonly string[]).includes(value);
}

export function clampDetailsTab(value: unknown): DetailsTab {
  return isDetailsTab(value) ? value : DETAILS_TAB_DEFAULT;
}

function readNumber(key: string): number | null {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return null;
    const parsed = Number(raw);
    return Number.isFinite(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

function readString(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeValue(key: string, value: string | null): void {
  try {
    if (value == null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    // Ignore storage failures; the current layout still applies.
  }
}

export function defaultUiLayout(): UiLayout {
  return {
    sidebarWidth: SIDEBAR_DEFAULT_WIDTH,
    bottomExtra: 0,
    detailsTextSize: DETAILS_TEXT_SIZE_DEFAULT,
    systemPromptHeight: null,
    initialUserMessageHeight: null,
    detailsTab: DETAILS_TAB_DEFAULT,
  };
}

export function readStoredUiLayout(): UiLayout {
  const sidebar = readNumber(SIDEBAR_STORAGE_KEY);
  const bottom = readNumber(BOTTOM_STORAGE_KEY);
  const textSize = readNumber("framepilot.detailsTextSize");
  const systemHeight = readNumber(SYSTEM_PROMPT_HEIGHT_STORAGE_KEY);
  const taskHeight = readNumber(INITIAL_USER_MESSAGE_HEIGHT_STORAGE_KEY);
  const detailsTab = readString(DETAILS_TAB_STORAGE_KEY);
  return {
    sidebarWidth: sidebar == null ? SIDEBAR_DEFAULT_WIDTH : clampSidebarWidth(sidebar),
    bottomExtra: bottom == null ? 0 : clampBottomExtra(bottom),
    detailsTextSize: textSize == null ? DETAILS_TEXT_SIZE_DEFAULT : clampDetailsTextSize(textSize),
    systemPromptHeight: systemHeight == null ? null : clampTextareaHeight(systemHeight),
    initialUserMessageHeight: taskHeight == null ? null : clampTextareaHeight(taskHeight),
    detailsTab: clampDetailsTab(detailsTab),
  };
}

export function persistUiLayoutLocally(layout: UiLayout): void {
  writeValue(SIDEBAR_STORAGE_KEY, String(clampSidebarWidth(layout.sidebarWidth)));
  writeValue(BOTTOM_STORAGE_KEY, String(clampBottomExtra(layout.bottomExtra)));
  writeValue("framepilot.detailsTextSize", String(clampDetailsTextSize(layout.detailsTextSize)));
  writeValue(
    SYSTEM_PROMPT_HEIGHT_STORAGE_KEY,
    layout.systemPromptHeight == null ? null : String(clampTextareaHeight(layout.systemPromptHeight)),
  );
  writeValue(
    INITIAL_USER_MESSAGE_HEIGHT_STORAGE_KEY,
    layout.initialUserMessageHeight == null ? null : String(clampTextareaHeight(layout.initialUserMessageHeight)),
  );
  writeValue(DETAILS_TAB_STORAGE_KEY, clampDetailsTab(layout.detailsTab));
}

export function layoutFromRemote(remote: RemoteUiLayout | null | undefined): UiLayout | null {
  if (!remote || remote.saved !== true) return null;
  const sidebar = Number(remote.sidebar_width);
  const bottom = Number(remote.bottom_extra);
  const textSize = Number(remote.details_text_size);
  const systemHeight = remote.system_prompt_height == null ? null : Number(remote.system_prompt_height);
  const taskHeight = remote.initial_user_message_height == null ? null : Number(remote.initial_user_message_height);
  return {
    sidebarWidth: Number.isFinite(sidebar) ? clampSidebarWidth(sidebar) : SIDEBAR_DEFAULT_WIDTH,
    bottomExtra: Number.isFinite(bottom) ? clampBottomExtra(bottom) : 0,
    detailsTextSize: Number.isFinite(textSize) ? clampDetailsTextSize(textSize) : DETAILS_TEXT_SIZE_DEFAULT,
    systemPromptHeight: systemHeight == null || !Number.isFinite(systemHeight) ? null : clampTextareaHeight(systemHeight),
    initialUserMessageHeight: taskHeight == null || !Number.isFinite(taskHeight) ? null : clampTextareaHeight(taskHeight),
    detailsTab:
      remote.details_tab == null || remote.details_tab === ""
        ? readStoredUiLayout().detailsTab
        : clampDetailsTab(remote.details_tab),
  };
}

export function layoutToRemote(layout: UiLayout): Record<string, number | string | null> {
  return {
    sidebar_width: clampSidebarWidth(layout.sidebarWidth),
    bottom_extra: clampBottomExtra(layout.bottomExtra),
    details_text_size: clampDetailsTextSize(layout.detailsTextSize),
    system_prompt_height: layout.systemPromptHeight == null ? null : clampTextareaHeight(layout.systemPromptHeight),
    initial_user_message_height:
      layout.initialUserMessageHeight == null ? null : clampTextareaHeight(layout.initialUserMessageHeight),
    details_tab: clampDetailsTab(layout.detailsTab),
  };
}

export function layoutDiffersFromDefault(layout: UiLayout): boolean {
  const defaults = defaultUiLayout();
  return (
    layout.sidebarWidth !== defaults.sidebarWidth ||
    layout.bottomExtra !== defaults.bottomExtra ||
    layout.detailsTextSize !== defaults.detailsTextSize ||
    layout.systemPromptHeight != null ||
    layout.initialUserMessageHeight != null ||
    layout.detailsTab !== defaults.detailsTab
  );
}
