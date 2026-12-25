import { FormEvent, KeyboardEvent, PointerEvent, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { apiGet, apiSend, capturePreview, command, connectEvents, noteState, openSession, Snapshot } from "./api";
import { canEditConversationPrefix, canPause, canResume, canStart, canStop, startBlockedReason } from "./controls";
import {
  DETAILS_TEXT_LINE_HEIGHT,
  DETAILS_TEXT_SIZE_DEFAULT,
  DETAILS_TEXT_SIZES,
  clampDetailsTextSize,
  collapsedDetailsMaxHeight,
  persistDetailsTextSize,
  stepDetailsTextSize,
} from "./detailsTextSize";
import { detailsCopyLabel, detailsTabHasContent, detailsTabText } from "./detailsCopy";
import { shouldPreserveLocalDraft, withPreservedDraft } from "./draftSync";
import { displayedElapsedMs, elapsedIsLive, formatElapsed } from "./elapsed";
import { displayedLatencyMs, formatLatencyMs, LATENCY_TONE_CLASS, latencyTone } from "./latency";
import { responseDetails } from "./responseDetails";
import {
  SIDEBAR_DEFAULT_WIDTH,
  SIDEBAR_MIN_WIDTH,
  clampDetailsTab,
  clampSidebarWidth,
  clampTextareaHeight,
  layoutDiffersFromDefault,
  layoutFromRemote,
  layoutToRemote,
  type DetailsTab,
  type RemoteUiLayout,
  persistUiLayoutLocally,
  readStoredUiLayout,
  sidebarMaxWidth,
  type UiLayout,
} from "./uiLayout";

const CAPTURES = [
  { value: "360p", label: "360p · 640 × 360" },
  { value: "480p", label: "480p · 854 × 480" },
  { value: "540p", label: "540p · 960 × 540" },
  { value: "720p", label: "720p · 1280 × 720" },
  { value: "900p", label: "900p · 1600 × 900" },
  { value: "1080p", label: "1080p · 1920 × 1080" },
  { value: "1440p", label: "1440p · 2560 × 1440" },
  { value: "native", label: "native" },
];
const BUDGETS = [32000, 64000, 128000, 272000, 512000, 1050000];
const MODELS = [
  { slug: "gpt-6-luna", label: "gpt-6-luna" },
  { slug: "gpt-6.1-terra", label: "gpt-6.1-terra" },
  { slug: "gpt-6.2-sol", label: "gpt-6.2-sol" },
];
const BOTTOM_FALLBACK_MIN = 200;
const BOTTOM_VIEWER_MIN = 120;
const BOTTOM_SPLITTER_HEIGHT = 8;
const STORED_LAYOUT = readStoredUiLayout();

function effortsFor(model: string): string[] {
  return model === "gpt-6.2-sol" ? ["low", "medium", "high", "xhigh", "max"] : ["none", "low", "medium", "high", "xhigh", "max"];
}

function ElapsedClock({ elapsedMs, live }: { elapsedMs: number; live: boolean }) {
  const [now, setNow] = useState(() => Date.now());
  const anchor = useRef({ elapsedMs, live, receivedAt: Date.now() });
  if (anchor.current.elapsedMs !== elapsedMs || anchor.current.live !== live) {
    anchor.current = { elapsedMs, live, receivedAt: Date.now() };
  }

  useEffect(() => {
    if (!live) return;
    const id = window.setInterval(() => setNow(Date.now()), 250);
    setNow(Date.now());
    return () => window.clearInterval(id);
  }, [live]);

  const shown = displayedElapsedMs(anchor.current.elapsedMs, anchor.current.receivedAt, now, live);
  return <div className="text-[var(--muted)]">Elapsed {formatElapsed(shown)}</div>;
}

function LatencyClock({ latencyMs, waitingMs }: { latencyMs: number | null; waitingMs: number | null }) {
  const live = waitingMs != null;
  const [now, setNow] = useState(() => Date.now());
  const anchor = useRef({ latencyMs, waitingMs, receivedAt: Date.now() });
  if (anchor.current.latencyMs !== latencyMs || anchor.current.waitingMs !== waitingMs) {
    anchor.current = { latencyMs, waitingMs, receivedAt: Date.now() };
  }

  useEffect(() => {
    if (!live) return;
    const id = window.setInterval(() => setNow(Date.now()), 50);
    setNow(Date.now());
    return () => window.clearInterval(id);
  }, [live, waitingMs]);

  const shown = displayedLatencyMs(anchor.current.latencyMs, anchor.current.waitingMs, anchor.current.receivedAt, now);
  if (shown == null) return <span>Latency —</span>;
  return (
    <span>
      Latency{" "}
      <span className={`tabular-nums ${LATENCY_TONE_CLASS[latencyTone(shown)]}`}>{formatLatencyMs(shown)}</span>
    </span>
  );
}

function viewerImageFitStyle(width: number, height: number) {
  if (!(width > 0 && height > 0)) return undefined;
  return {
    aspectRatio: `${width} / ${height}`,
    width: `min(100cqw, calc(100cqh * ${width} / ${height}))`,
    height: `min(100cqh, calc(100cqw * ${height} / ${width}))`,
  };
}

function formatBudget(value: number): string {
  if (value === 1050000) return "1M";
  if (value >= 1000) return `${Math.round(value / 1000)}K`;
  return String(value);
}

function ResponsePanel({ details }: { details: Record<string, unknown> | undefined }) {
  const { summary, message } = responseDetails(details);
  if (!summary && !message) return null;
  return (
    <>
      {summary ? <span className="block text-[var(--muted)]">{summary}</span> : null}
      {message ? <span className={`block ${summary ? "mt-2" : ""}`}>{message}</span> : null}
    </>
  );
}

export default function App() {
  const [state, setState] = useState<Snapshot | null>(null);
  const [marker, setMarker] = useState("Framepilot");
  const [error, setError] = useState<string | null>(null);
  const [prefsOpen, setPrefsOpen] = useState(false);
  const [runsOpen, setRunsOpen] = useState(false);
  const [spendOpen, setSpendOpen] = useState(false);
  const [tab, setTab] = useState<DetailsTab>(STORED_LAYOUT.detailsTab);
  const [copyStatus, setCopyStatus] = useState<"idle" | "copied" | "failed">("idle");
  const [guidance, setGuidance] = useState("");
  const [confirmApply, setConfirmApply] = useState(false);
  const [spend, setSpend] = useState<Record<string, unknown> | null>(null);
  const [runs, setRuns] = useState<Record<string, unknown>[]>([]);
  const [keyInput, setKeyInput] = useState("");
  const [sidebarWidth, setSidebarWidth] = useState(STORED_LAYOUT.sidebarWidth);
  const [detailsTextSize, setDetailsTextSize] = useState(STORED_LAYOUT.detailsTextSize);
  const [bottomExtra, setBottomExtra] = useState(0);
  const [systemPromptHeight, setSystemPromptHeight] = useState<number | null>(STORED_LAYOUT.systemPromptHeight);
  const [initialUserMessageHeight, setInitialUserMessageHeight] = useState<number | null>(STORED_LAYOUT.initialUserMessageHeight);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewSize, setPreviewSize] = useState<{ width: number; height: number } | null>(null);
  const [previewBusy, setPreviewBusy] = useState(false);
  const [startBusy, setStartBusy] = useState(false);
  const sidebarWidthRef = useRef(sidebarWidth);
  const sidebarDrag = useRef<{ pointerId: number; startX: number; startWidth: number } | null>(null);
  const bottomExtraRef = useRef(bottomExtra);
  const bottomMinRef = useRef(0);
  const pendingBottomExtra = useRef<number | null>(STORED_LAYOUT.bottomExtra);
  const bottomStorageReady = useRef(false);
  const bottomDrag = useRef<{ pointerId: number; startY: number; startHeight: number; minHeight: number } | null>(null);
  const mainRef = useRef<HTMLElement | null>(null);
  const filmstripRef = useRef<HTMLDivElement | null>(null);
  const bottomPanelRef = useRef<HTMLDivElement | null>(null);
  const systemPromptRef = useRef<HTMLTextAreaElement | null>(null);
  const initialUserMessageRef = useRef<HTMLTextAreaElement | null>(null);
  const systemPromptDefaultHeight = useRef<number | null>(null);
  const initialUserMessageDefaultHeight = useRef<number | null>(null);
  const layoutRemoteReady = useRef(false);
  const layoutSaveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const copyStatusTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const layoutRef = useRef<UiLayout>(STORED_LAYOUT);
  const previewUrlRef = useRef<string | null>(null);
  const previewGen = useRef(0);
  const startBusyRef = useRef(false);
  const controllerId = useMemo(() => crypto.randomUUID(), []);

  sidebarWidthRef.current = sidebarWidth;
  bottomExtraRef.current = bottomExtra;
  layoutRef.current = {
    sidebarWidth,
    bottomExtra: bottomStorageReady.current ? bottomExtra : (pendingBottomExtra.current ?? bottomExtra),
    detailsTextSize,
    systemPromptHeight,
    initialUserMessageHeight,
    detailsTab: tab,
  };

  const draft = (state?.draft || {}) as Record<string, any>;
  const applied = (state?.applied || {}) as Record<string, any>;
  const draftRef = useRef(draft);
  const draftGeneration = useRef(0);
  const draftAckGeneration = useRef(0);
  const draftSaveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const draftSaveInFlight = useRef<Promise<void> | null>(null);
  if (!shouldPreserveLocalDraft(draftGeneration.current, draftAckGeneration.current)) {
    draftRef.current = draft;
  }

  useEffect(() => {
    document.title = marker;
  }, [marker]);

  function persistLayoutSoon() {
    persistUiLayoutLocally(layoutRef.current);
    persistDetailsTextSize(layoutRef.current.detailsTextSize);
    if (!layoutRemoteReady.current) return;
    if (layoutSaveTimer.current) clearTimeout(layoutSaveTimer.current);
    layoutSaveTimer.current = setTimeout(() => {
      layoutSaveTimer.current = null;
      void apiSend("/api/ui-layout", "PUT", layoutToRemote(layoutRef.current)).catch(() => undefined);
    }, 200);
  }

  function applyStoredLayout(layout: UiLayout) {
    applySidebarWidth(layout.sidebarWidth);
    setDetailsTextSize(clampDetailsTextSize(layout.detailsTextSize));
    setSystemPromptHeight(layout.systemPromptHeight);
    setInitialUserMessageHeight(layout.initialUserMessageHeight);
    setTab(clampDetailsTab(layout.detailsTab));
    if (bottomStorageReady.current) applyBottomExtra(layout.bottomExtra);
    else pendingBottomExtra.current = layout.bottomExtra;
    layoutRef.current = {
      ...layout,
      sidebarWidth: clampSidebarWidth(layout.sidebarWidth),
      detailsTextSize: clampDetailsTextSize(layout.detailsTextSize),
      detailsTab: clampDetailsTab(layout.detailsTab),
    };
    persistUiLayoutLocally(layoutRef.current);
  }

  useEffect(() => {
    persistDetailsTextSize(detailsTextSize);
    persistLayoutSoon();
  }, [sidebarWidth, detailsTextSize, bottomExtra, systemPromptHeight, initialUserMessageHeight, tab]);

  function applySidebarWidth(width: number) {
    const next = clampSidebarWidth(width);
    sidebarWidthRef.current = next;
    setSidebarWidth(next);
  }

  function onSidebarPointerDown(event: PointerEvent<HTMLDivElement>) {
    if (event.button !== 0) return;
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    sidebarDrag.current = { pointerId: event.pointerId, startX: event.clientX, startWidth: sidebarWidthRef.current };
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";
  }

  function onSidebarPointerMove(event: PointerEvent<HTMLDivElement>) {
    const drag = sidebarDrag.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    applySidebarWidth(drag.startWidth + (event.clientX - drag.startX));
  }

  function endSidebarDrag(event: PointerEvent<HTMLDivElement>) {
    const drag = sidebarDrag.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    sidebarDrag.current = null;
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
    document.body.style.cursor = "";
    document.body.style.userSelect = "";
  }

  function onSidebarKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const step = event.shiftKey ? 32 : 16;
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      applySidebarWidth(sidebarWidthRef.current - step);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      applySidebarWidth(sidebarWidthRef.current + step);
    } else if (event.key === "Home") {
      event.preventDefault();
      applySidebarWidth(SIDEBAR_MIN_WIDTH);
    } else if (event.key === "End") {
      event.preventDefault();
      applySidebarWidth(sidebarMaxWidth());
    }
  }

  function currentBottomMin(): number {
    return bottomMinRef.current > 0 ? bottomMinRef.current : BOTTOM_FALLBACK_MIN;
  }

  function bottomMaxHeight(): number {
    const main = mainRef.current;
    const minHeight = currentBottomMin();
    if (!main) return minHeight;
    const filmstrip = filmstripRef.current?.offsetHeight ?? 0;
    return Math.max(minHeight, main.clientHeight - filmstrip - BOTTOM_SPLITTER_HEIGHT - BOTTOM_VIEWER_MIN);
  }

  function clampBottomExtra(extra: number): number {
    const minHeight = currentBottomMin();
    const maxExtra = Math.max(0, bottomMaxHeight() - minHeight);
    return Math.min(maxExtra, Math.max(0, Math.round(extra)));
  }

  function applyBottomExtra(extra: number) {
    const next = clampBottomExtra(extra);
    bottomExtraRef.current = next;
    setBottomExtra(next);
  }

  function applyBottomHeight(height: number) {
    applyBottomExtra(height - currentBottomMin());
  }

  function onBottomPointerDown(event: PointerEvent<HTMLDivElement>) {
    if (event.button !== 0) return;
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    const minHeight = currentBottomMin();
    const startHeight = bottomPanelRef.current?.offsetHeight ?? minHeight + bottomExtraRef.current;
    bottomDrag.current = { pointerId: event.pointerId, startY: event.clientY, startHeight, minHeight };
    document.body.style.cursor = "row-resize";
    document.body.style.userSelect = "none";
  }

  function onBottomPointerMove(event: PointerEvent<HTMLDivElement>) {
    const drag = bottomDrag.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    applyBottomHeight(drag.startHeight - (event.clientY - drag.startY));
  }

  function endBottomDrag(event: PointerEvent<HTMLDivElement>) {
    const drag = bottomDrag.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    bottomDrag.current = null;
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
    document.body.style.cursor = "";
    document.body.style.userSelect = "";
  }

  function onBottomKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const step = event.shiftKey ? 32 : 16;
    if (event.key === "ArrowUp") {
      event.preventDefault();
      applyBottomExtra(bottomExtraRef.current + step);
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      applyBottomExtra(bottomExtraRef.current - step);
    } else if (event.key === "Home") {
      event.preventDefault();
      applyBottomExtra(0);
    } else if (event.key === "End") {
      event.preventDefault();
      applyBottomHeight(bottomMaxHeight());
    }
  }

  useLayoutEffect(() => {
    const panel = bottomPanelRef.current;
    if (!state || !panel) return;
    if (bottomExtraRef.current === 0) {
      bottomMinRef.current = panel.offsetHeight;
    }
    if (pendingBottomExtra.current != null) {
      const pending = pendingBottomExtra.current;
      pendingBottomExtra.current = null;
      bottomStorageReady.current = true;
      if (pending > 0) applyBottomExtra(pending);
      return;
    }
    if (bottomExtraRef.current > 0) {
      const clamped = clampBottomExtra(bottomExtraRef.current);
      if (clamped !== bottomExtraRef.current) applyBottomExtra(clamped);
    }
  }, [state, bottomExtra, detailsTextSize]);

  useEffect(() => {
    const onResize = () => {
      setSidebarWidth((current) => clampSidebarWidth(current));
      setBottomExtra((current) => clampBottomExtra(current));
    };
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  useEffect(() => {
    if (!state) return;
    const systemPrompt = systemPromptRef.current;
    const initialUserMessage = initialUserMessageRef.current;
    if (!systemPrompt || !initialUserMessage) return;

    const rememberDefault = (node: HTMLTextAreaElement, stored: number | null, fallback: { current: number | null }) => {
      if (stored == null && fallback.current == null) fallback.current = Math.round(node.offsetHeight);
    };
    rememberDefault(systemPrompt, systemPromptHeight, systemPromptDefaultHeight);
    rememberDefault(initialUserMessage, initialUserMessageHeight, initialUserMessageDefaultHeight);

    const observer = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const node = entry.target as HTMLTextAreaElement;
        const height = clampTextareaHeight(node.offsetHeight);
        if (node === systemPrompt) {
          const baseline = systemPromptHeight ?? systemPromptDefaultHeight.current;
          if (baseline != null && Math.abs(height - baseline) <= 1) continue;
          setSystemPromptHeight(height);
        } else if (node === initialUserMessage) {
          const baseline = initialUserMessageHeight ?? initialUserMessageDefaultHeight.current;
          if (baseline != null && Math.abs(height - baseline) <= 1) continue;
          setInitialUserMessageHeight(height);
        }
      }
    });
    observer.observe(systemPrompt);
    observer.observe(initialUserMessage);
    return () => observer.disconnect();
  }, [state, systemPromptHeight, initialUserMessageHeight]);

  function applyState(next: Snapshot, options?: { acceptDraft?: boolean }) {
    noteState(next);
    if (options?.acceptDraft) {
      draftAckGeneration.current = draftGeneration.current;
    }
    setState((current) => {
      const preserve = Boolean(current) && !options?.acceptDraft && shouldPreserveLocalDraft(draftGeneration.current, draftAckGeneration.current);
      const merged = withPreservedDraft(next, current?.draft, preserve);
      draftRef.current = merged.draft;
      return merged;
    });
  }

  function markLocalDraft(next: Record<string, unknown>) {
    draftGeneration.current += 1;
    draftRef.current = next;
    setState((current) => (current ? { ...current, draft: next } : current));
  }

  function scheduleDraftSave() {
    if (draftSaveTimer.current) clearTimeout(draftSaveTimer.current);
    draftSaveTimer.current = setTimeout(() => {
      draftSaveTimer.current = null;
      void persistLocalDraft();
    }, 200);
  }

  async function persistLocalDraft() {
    if (draftSaveTimer.current) {
      clearTimeout(draftSaveTimer.current);
      draftSaveTimer.current = null;
    }
    const previous = draftSaveInFlight.current ?? Promise.resolve();
    const pending = previous.catch(() => undefined).then(async () => {
      const generation = draftGeneration.current;
      if (!shouldPreserveLocalDraft(generation, draftAckGeneration.current)) return;
      const payload = { ...draftRef.current };
      try {
        setError(null);
        applyState(await command("update_draft", payload));
        if (draftGeneration.current === generation) draftAckGeneration.current = generation;
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
        try {
          applyState(await apiGet<Snapshot>("/api/state"));
        } catch {
          // Keep the current screen if the refresh fails.
        }
      }
    });
    draftSaveInFlight.current = pending;
    try {
      await pending;
    } finally {
      if (draftSaveInFlight.current === pending) draftSaveInFlight.current = null;
    }
  }

  function clearPreview() {
    previewGen.current += 1;
    if (previewUrlRef.current) {
      URL.revokeObjectURL(previewUrlRef.current);
      previewUrlRef.current = null;
    }
    setPreviewUrl(null);
    setPreviewSize(null);
  }

  async function takePreview() {
    const gen = previewGen.current;
    try {
      setError(null);
      setPreviewBusy(true);
      const blob = await capturePreview();
      if (gen !== previewGen.current) return;
      const url = URL.createObjectURL(blob);
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
      previewUrlRef.current = url;
      setPreviewUrl(url);
      setPreviewSize(null);
    } catch (err) {
      if (gen !== previewGen.current) return;
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setPreviewBusy(false);
    }
  }

  async function startRun() {
    if (startBusyRef.current) return;
    startBusyRef.current = true;
    setStartBusy(true);
    try {
      setError(null);
      await persistLocalDraft();
      await takePreview();
      const next = await command("start", { controller_id: controllerId });
      applyState(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      try {
        applyState(await apiGet<Snapshot>("/api/state"));
      } catch {
        // Keep the current screen if the refresh fails.
      }
    } finally {
      startBusyRef.current = false;
      setStartBusy(false);
    }
  }

  useEffect(() => {
    let socket: WebSocket | null = null;
    openSession()
      .then((session) => {
        setMarker(session.console_marker);
        applyState(session.state);
        const remote = layoutFromRemote(session.ui_layout as RemoteUiLayout | undefined);
        if (remote) applyStoredLayout(remote);
        else if (layoutDiffersFromDefault(layoutRef.current)) {
          void apiSend("/api/ui-layout", "PUT", layoutToRemote(layoutRef.current)).catch(() => undefined);
        }
        layoutRemoteReady.current = true;
        socket = connectEvents((event) => {
          if (event.state) applyState(event.state);
        });
      })
      .catch((err) => setError(String(err.message || err)));
    const onFocus = () => command("console_focus", { focused: true }).then(applyState).catch(() => undefined);
    const onBlur = () => command("console_focus", { focused: false }).then(applyState).catch(() => undefined);
    window.addEventListener("focus", onFocus);
    window.addEventListener("blur", onBlur);
    const flushDraft = () => {
      persistUiLayoutLocally(layoutRef.current);
      if (layoutRemoteReady.current) {
        void apiSend("/api/ui-layout", "PUT", layoutToRemote(layoutRef.current)).catch(() => undefined);
      }
      const current = draftRef.current;
      if (!current || current.model == null) return;
      void persistLocalDraft();
      void command("save_preferences", {
        display_id: current.display_id ?? null,
        capture: current.capture,
        model: current.model,
        effort: current.effort,
        fast_mode: Boolean(current.fast_mode),
        context_budget: current.context_budget,
        max_usd: current.max_usd ?? null,
        max_turns: current.max_turns ?? null,
        system_prompt: current.system_prompt ?? "",
        initial_user_message: current.initial_user_message ?? "",
      });
    };
    const onPageHide = () => flushDraft();
    const onVisibility = () => {
      if (document.visibilityState === "hidden") flushDraft();
    };
    window.addEventListener("pagehide", onPageHide);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      socket?.close();
      window.removeEventListener("focus", onFocus);
      window.removeEventListener("blur", onBlur);
      window.removeEventListener("pagehide", onPageHide);
      document.removeEventListener("visibilitychange", onVisibility);
      if (draftSaveTimer.current) clearTimeout(draftSaveTimer.current);
      if (layoutSaveTimer.current) clearTimeout(layoutSaveTimer.current);
      if (copyStatusTimer.current) clearTimeout(copyStatusTimer.current);
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
    };
  }, []);

  async function run(name: string, payload: Record<string, unknown> = {}) {
    try {
      setError(null);
      if (name !== "update_draft") await persistLocalDraft();
      const next = await command(name, payload);
      applyState(next, { acceptDraft: name === "reset_preferences" });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      try {
        applyState(await apiGet<Snapshot>("/api/state"));
      } catch {
        // Keep the current screen if the refresh fails.
      }
    }
  }

  async function updateDraft(patch: Record<string, unknown>, immediate = false) {
    const next = { ...draftRef.current, ...patch };
    if (patch.model && !effortsFor(String(patch.model)).includes(String(next.effort))) {
      next.effort = "low";
    }
    markLocalDraft(next);
    if (immediate) await persistLocalDraft();
    else scheduleDraftSave();
  }

  async function savePreference(patch: Record<string, unknown>) {
    markLocalDraft({ ...draftRef.current, ...patch });
    const generation = draftGeneration.current;
    await run("save_preferences", patch);
    if (draftGeneration.current === generation) draftAckGeneration.current = generation;
  }

  const selected = state?.frames.find((frame) => frame.id === state.selected_frame_id) || state?.frames.at(-1);
  const previewAvailable = Boolean(state && ["idle", "stopped", "paused"].includes(state.state));
  const previewVisible = Boolean(state && ["idle", "stopped", "paused", "countdown"].includes(state.state));
  const showingPreview = Boolean(previewUrl && previewVisible);

  useEffect(() => {
    if (state && !["idle", "stopped", "paused", "countdown"].includes(state.state)) clearPreview();
  }, [state?.state]);

  useEffect(() => {
    setCopyStatus("idle");
    if (copyStatusTimer.current) {
      clearTimeout(copyStatusTimer.current);
      copyStatusTimer.current = null;
    }
  }, [tab, state?.details]);

  const prefixEditable = canEditConversationPrefix(state?.state || "idle");
  const lockedPromptClass = prefixEditable
    ? "bg-[var(--panel-2)]"
    : "cursor-not-allowed bg-[var(--panel)] text-[var(--muted)] opacity-70";
  const systemPromptDirty =
    Boolean(state?.conversation_active) &&
    String(draft.system_prompt || "") !== String(applied.system_prompt || "");
  const initialUserMessageDirty =
    Boolean(state?.conversation_active) &&
    String(draft.initial_user_message || "") !== String(applied.initial_user_message || "");
  const prefixDirty = systemPromptDirty || initialUserMessageDirty;
  const dirtyConversation =
    state?.conversation_active &&
    (prefixDirty || draft.model !== applied.model || draft.effort !== applied.effort);
  const applyNeedsPause = prefixDirty && state?.state !== "paused";

  async function sendGuidance(event?: FormEvent) {
    event?.preventDefault();
    if (!guidance.trim()) return;
    await run("guidance", { text: guidance.trim() });
    setGuidance("");
  }

  if (!state) {
    return <div className="p-6 text-[var(--muted)]">{error || "Opening local session…"}</div>;
  }

  const startEnabled = canStart(state);
  const startTitle = startBlockedReason(state) || undefined;
  const stopEnabled = canStop(state.state);
  const openDetailsText = detailsTabText(tab, state.details);
  const canCopyOpenDetails = detailsTabHasContent(tab, state.details);

  function showCopyStatus(status: "copied" | "failed") {
    setCopyStatus(status);
    if (copyStatusTimer.current) clearTimeout(copyStatusTimer.current);
    copyStatusTimer.current = setTimeout(() => {
      copyStatusTimer.current = null;
      setCopyStatus("idle");
    }, 1500);
  }

  async function copyOpenDetails() {
    if (!canCopyOpenDetails) return;
    try {
      await navigator.clipboard.writeText(openDetailsText);
      showCopyStatus("copied");
    } catch {
      showCopyStatus("failed");
    }
  }

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-center gap-3 border-b border-[var(--border)] bg-[var(--panel)] px-3 py-2">
        <div className="font-semibold tracking-wide">Framepilot</div>
        <button className="rounded border border-[var(--border)] px-2 py-1" onClick={() => { setRunsOpen(true); apiGet<{ runs: Record<string, unknown>[] }>("/api/runs").then((body) => setRuns(body.runs)); }}>
          Runs{state.run_id ? ` / ${state.run_id.slice(0, 4)}` : ""}
        </button>
        <div className="flex items-center gap-2 text-[var(--muted)]">
          <span className={`inline-block h-2 w-2 rounded-full ${state.state === "running" ? "bg-[var(--mint)]" : "bg-[var(--muted)]"}`} />
          <span className="capitalize text-[var(--text)]">{state.state.replace("_", " ")}</span>
          {state.phase ? <span>· {state.phase.replace("_", " ")}</span> : null}
        </div>
        <ElapsedClock elapsedMs={state.elapsed_ms} live={elapsedIsLive(state.state)} />
        <div className="ml-auto flex items-center gap-2">
          <button
            className="flex items-center gap-1.5 rounded border border-[var(--border)] bg-[var(--panel-2)] px-3 py-1 disabled:opacity-50"
            onClick={() => { void takePreview(); }}
            disabled={!previewAvailable || previewBusy}
          >
            <svg aria-hidden="true" viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.4">
              <rect x="1.5" y="2.5" width="13" height="8.5" rx="1.2" />
              <path d="M5.5 13.5h5M8 11v2.5" />
            </svg>
            Preview
          </button>
          {state.state === "idle" || state.state === "stopped" ? (
            <button
              className="rounded bg-[var(--mint-dim)] px-3 py-1 disabled:opacity-50"
              onClick={() => { void startRun(); }}
              disabled={!startEnabled || previewBusy || startBusy}
              title={startTitle}
            >
              Start
            </button>
          ) : canResume(state.state) ? (
            <button className="rounded border border-[var(--border)] px-3 py-1 disabled:opacity-50" onClick={() => { clearPreview(); void run("resume"); }}>Resume</button>
          ) : (
            <button className="rounded border border-[var(--border)] px-3 py-1 disabled:opacity-50" onClick={() => run("pause")} disabled={!canPause(state.state)}>Pause</button>
          )}
          <span className="text-[var(--muted)]">Ctrl+Alt+F10</span>
          <button
            className="rounded bg-[var(--stop)] px-3 py-1 disabled:opacity-50"
            onClick={() => run("stop")}
            disabled={!stopEnabled}
            title={stopEnabled ? undefined : "Nothing is running"}
          >
            Stop
          </button>
          <button className="rounded border border-[var(--border)] px-2 py-1" onClick={() => setPrefsOpen(true)}>Preferences</button>
        </div>
      </header>

      {error || state.last_error ? <div className="border-b border-[var(--border)] bg-[#2a1c1c] px-3 py-1 text-[var(--stop)]">{error || state.last_error}</div> : null}
      {state.pause_reason ? <div className="border-b border-[var(--border)] px-3 py-1 text-[var(--warn)]">Paused: {state.pause_reason}</div> : null}
      {state.state === "held" ? <div className="border-b border-[var(--border)] px-3 py-1 text-[var(--warn)]">Held while the console has focus</div> : null}
      {state.safety_checks.length ? (
        <div className="flex items-center gap-2 border-b border-[var(--border)] px-3 py-1">
          <span>The provider requested a safety check. Nothing was acknowledged automatically.</span>
          <button className="rounded border border-[var(--border)] px-2 py-1" onClick={() => { clearPreview(); void run("ack_safety", { confirmed: true }); }}>Acknowledge and continue</button>
        </div>
      ) : null}

      <div className="flex min-h-0 flex-1">
        <aside className="flex shrink-0 flex-col gap-2 overflow-auto bg-[var(--panel)] p-3" style={{ width: sidebarWidth }}>
          <label className="text-[var(--muted)]">Display
            <select className="mt-1 w-full rounded border border-[var(--border)] bg-[var(--panel-2)] px-2 py-1" value={String(draft.display_id || "")} onChange={(e) => { void savePreference({ display_id: e.target.value }); }}>
              {state.displays.map((display) => <option key={display.id} value={display.id}>{display.label}</option>)}
            </select>
          </label>
          <label className="text-[var(--muted)]">Capture
            <select className="mt-1 w-full rounded border border-[var(--border)] bg-[var(--panel-2)] px-2 py-1" value={String(draft.capture || "1080p")} onChange={(e) => { void savePreference({ capture: e.target.value }); }}>
              {CAPTURES.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
            </select>
          </label>
          <label className="text-[var(--muted)]">Model
            <select className="mt-1 w-full rounded border border-[var(--border)] bg-[var(--panel-2)] px-2 py-1" value={String(draft.model)} onChange={(e) => { void updateDraft({ model: e.target.value }, true); }}>
              {MODELS.map((model) => <option key={model.slug} value={model.slug}>{model.label}</option>)}
            </select>
          </label>
          <div className="flex gap-2">
            <label className="flex-1 text-[var(--muted)]">Reasoning
              <select className="mt-1 w-full rounded border border-[var(--border)] bg-[var(--panel-2)] px-2 py-1" value={String(draft.effort)} onChange={(e) => { void updateDraft({ effort: e.target.value }, true); }}>
                {effortsFor(String(draft.model)).map((effort) => <option key={effort}>{effort}</option>)}
              </select>
            </label>
            <label className="flex items-end gap-2 pb-1 text-[var(--muted)]">Fast mode
              <input type="checkbox" checked={Boolean(draft.fast_mode)} onChange={(e) => { void savePreference({ fast_mode: e.target.checked }); }} />
            </label>
          </div>
          <label className="text-[var(--muted)]">Context budget
            <select className="mt-1 w-full rounded border border-[var(--border)] bg-[var(--panel-2)] px-2 py-1" value={Number(draft.context_budget)} onChange={(e) => { void savePreference({ context_budget: Number(e.target.value) }); }}>
              {BUDGETS.map((budget) => <option key={budget} value={budget}>{formatBudget(budget)}</option>)}
            </select>
          </label>
          <label className="text-[var(--muted)]">Maximum USD
            <input className="mt-1 w-full rounded border border-[var(--border)] bg-[var(--panel-2)] px-2 py-1" value={draft.max_usd ?? ""} onChange={(e) => updateDraft({ max_usd: e.target.value === "" ? null : Number(e.target.value) })} onBlur={(e) => run("save_preferences", { max_usd: e.currentTarget.value === "" ? null : Number(e.currentTarget.value) })} />
          </label>
          <label className="text-[var(--muted)]">Maximum turns
            <input className="mt-1 w-full rounded border border-[var(--border)] bg-[var(--panel-2)] px-2 py-1" value={draft.max_turns ?? ""} onChange={(e) => updateDraft({ max_turns: e.target.value === "" ? null : Number(e.target.value) })} onBlur={(e) => run("save_preferences", { max_turns: e.currentTarget.value === "" ? null : Number(e.currentTarget.value) })} />
          </label>
          <label className="text-[var(--muted)]">System Prompt
            <textarea
              ref={systemPromptRef}
              className={`mt-1 h-20 w-full resize-y rounded border border-[var(--border)] px-2 py-1 ${lockedPromptClass}`}
              style={systemPromptHeight ? { height: systemPromptHeight } : undefined}
              value={String(draft.system_prompt || "")}
              readOnly={!prefixEditable}
              aria-readonly={!prefixEditable}
              title={prefixEditable ? undefined : "Pause the run to edit the System Prompt"}
              onChange={(e) => {
                if (!prefixEditable) return;
                void updateDraft({ system_prompt: e.target.value });
              }}
              onBlur={(e) => {
                if (!prefixEditable) return;
                void savePreference({ system_prompt: e.currentTarget.value });
              }}
            />
          </label>
          <label className="text-[var(--muted)]">Initial User Message
            <textarea
              ref={initialUserMessageRef}
              className={`mt-1 h-20 w-full resize-y rounded border border-[var(--border)] px-2 py-1 ${lockedPromptClass}`}
              style={initialUserMessageHeight ? { height: initialUserMessageHeight } : undefined}
              placeholder="Task: Collect wood"
              value={String(draft.initial_user_message || "")}
              readOnly={!prefixEditable}
              aria-readonly={!prefixEditable}
              title={prefixEditable ? undefined : "Pause the run to edit the Initial User Message"}
              onChange={(e) => {
                if (!prefixEditable) return;
                void updateDraft({ initial_user_message: e.target.value });
              }}
              onBlur={(e) => {
                if (!prefixEditable) return;
                void savePreference({ initial_user_message: e.currentTarget.value });
              }}
            />
          </label>
          {systemPromptDirty ? (
            <p className="text-[var(--warn)]">Editing the System Prompt rewrites the conversation prefix and will miss the prompt cache.</p>
          ) : null}
          {initialUserMessageDirty ? (
            <p className="text-[var(--warn)]">Editing the Initial User Message rewrites the conversation prefix and will miss the prompt cache.</p>
          ) : null}
          {dirtyConversation ? (
            <div className="flex gap-2">
              <button className="flex-1 rounded border border-[var(--border)] px-2 py-1" onClick={() => { markLocalDraft({ ...applied }); void persistLocalDraft(); }}>Discard</button>
              <button
                className="flex-1 rounded bg-[var(--mint-dim)] px-2 py-1 disabled:opacity-50"
                onClick={() => setConfirmApply(true)}
                disabled={applyNeedsPause}
                title={applyNeedsPause ? "Pause the run to apply prompt changes" : undefined}
              >
                Apply
              </button>
            </div>
          ) : null}
          <button className="mt-auto rounded border border-[var(--border)] px-2 py-1" onClick={() => run("reset")}>Reset conversation</button>
        </aside>

        <div
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize sidebar"
          aria-valuemin={SIDEBAR_MIN_WIDTH}
          aria-valuemax={sidebarMaxWidth()}
          aria-valuenow={sidebarWidth}
          tabIndex={0}
          title="Drag to resize sidebar"
          className="group relative z-10 flex w-2 shrink-0 cursor-col-resize items-center justify-center bg-[var(--border)] after:absolute after:inset-y-0 after:-left-2 after:-right-2 after:content-['']"
          onPointerDown={onSidebarPointerDown}
          onPointerMove={onSidebarPointerMove}
          onPointerUp={endSidebarDrag}
          onPointerCancel={endSidebarDrag}
          onDoubleClick={() => applySidebarWidth(SIDEBAR_DEFAULT_WIDTH)}
          onKeyDown={onSidebarKeyDown}
        >
          <span aria-hidden="true" className="pointer-events-none flex h-8 w-3 items-center justify-center gap-0.5 rounded-sm border border-[var(--border)] bg-[var(--panel-2)] group-hover:border-[var(--muted)] group-focus-visible:border-[var(--muted)]">
            <span className="h-3.5 w-px bg-[var(--muted)] group-hover:bg-[var(--text)]" />
            <span className="h-3.5 w-px bg-[var(--muted)] group-hover:bg-[var(--text)]" />
          </span>
        </div>

        <main ref={mainRef} className="flex min-h-0 min-w-0 flex-1 flex-col">
          <div className="relative flex min-h-0 flex-1 items-center justify-center bg-[#0d0f12] p-3 [container-type:size]">
            {showingPreview && previewUrl ? (
              <>
                <img
                  src={previewUrl}
                  alt="Preview screenshot, not sent to the model"
                  className="max-h-full max-w-full rounded border border-dashed border-[var(--muted)] object-contain"
                  style={previewSize ? viewerImageFitStyle(previewSize.width, previewSize.height) : undefined}
                  onLoad={(event) => setPreviewSize({ width: event.currentTarget.naturalWidth, height: event.currentTarget.naturalHeight })}
                />
                <div className="pointer-events-none absolute left-4 top-4 rounded bg-black/70 px-2 py-1 text-xs text-[var(--text)]">
                  Preview - not sent to the model
                </div>
              </>
            ) : selected ? (
              <img
                src={`/api/frames/${selected.id}`}
                alt={`Observation ${selected.sequence}`}
                className="max-h-full max-w-full object-contain"
                style={viewerImageFitStyle(selected.width, selected.height)}
              />
            ) : (
              <div className="text-[var(--muted)]">No observation yet</div>
            )}
            {state.state === "countdown" ? (
              <div
                className="pointer-events-none absolute inset-0 z-20 flex items-center justify-center bg-black/45"
                role="status"
                aria-live="assertive"
                aria-atomic="true"
                aria-label={`Starting in ${state.countdown_remaining} seconds. Click anywhere to cancel`}
              >
                <div className="flex min-w-[12rem] flex-col items-center rounded-2xl bg-[#0d0f12]/95 px-12 py-8">
                  <div className="font-semibold leading-none tabular-nums text-[var(--mint)]" style={{ fontSize: "min(28vw, 12rem)" }}>
                    {state.countdown_remaining}
                  </div>
                  <div className="mt-4 text-xl tracking-wide text-[var(--text)]">Starting</div>
                  <div className="mt-2 text-sm text-[var(--muted)]">Click anywhere to cancel</div>
                </div>
              </div>
            ) : null}
          </div>
          <div ref={filmstripRef} className="flex gap-2 overflow-x-auto border-t border-[var(--border)] bg-[var(--panel)] p-2">
            {state.frames.map((frame) => (
              <button key={frame.id} className={`relative shrink-0 overflow-hidden rounded border ${!showingPreview && frame.id === state.selected_frame_id ? "border-[var(--mint)]" : "border-[var(--border)]"}`} onClick={() => { clearPreview(); void run("select_frame", { frame_id: frame.id }); }}>
                <img src={`/api/frames/${frame.id}?thumb=1`} alt="" className="h-16 w-auto object-contain" style={{ aspectRatio: `${frame.width} / ${frame.height}` }} />
                <span className="absolute bottom-0 left-0 bg-black/60 px-1 text-[10px]">{String(frame.sequence).padStart(3, "0")}</span>
              </button>
            ))}
            {!state.follow_latest || (showingPreview && state.frames.length > 0) ? <button className="self-center rounded border border-[var(--border)] px-2 py-1" onClick={() => { clearPreview(); void run("follow_latest"); }}>Return to latest</button> : null}
          </div>
          <div
            role="separator"
            aria-orientation="horizontal"
            aria-label="Resize execution details"
            aria-valuemin={currentBottomMin()}
            aria-valuemax={bottomMaxHeight()}
            aria-valuenow={currentBottomMin() + bottomExtra}
            tabIndex={0}
            title="Drag up to expand execution details"
            className="group relative z-10 flex h-2 shrink-0 cursor-row-resize items-center justify-center bg-[var(--border)] after:absolute after:inset-x-0 after:-top-2 after:-bottom-2 after:content-['']"
            onPointerDown={onBottomPointerDown}
            onPointerMove={onBottomPointerMove}
            onPointerUp={endBottomDrag}
            onPointerCancel={endBottomDrag}
            onDoubleClick={() => applyBottomExtra(0)}
            onKeyDown={onBottomKeyDown}
          >
            <span aria-hidden="true" className="pointer-events-none flex h-3 w-8 flex-col items-center justify-center gap-0.5 rounded-sm border border-[var(--border)] bg-[var(--panel-2)] group-hover:border-[var(--muted)] group-focus-visible:border-[var(--muted)]">
              <span className="h-px w-3.5 bg-[var(--muted)] group-hover:bg-[var(--text)]" />
              <span className="h-px w-3.5 bg-[var(--muted)] group-hover:bg-[var(--text)]" />
            </span>
          </div>
          <div
            ref={bottomPanelRef}
            className={`flex shrink-0 flex-col bg-[var(--panel)] ${bottomExtra > 0 ? "min-h-0 overflow-hidden" : ""}`}
            style={bottomExtra > 0 ? { height: currentBottomMin() + bottomExtra } : undefined}
          >
            <section className={`bg-[var(--panel)] ${bottomExtra > 0 ? "flex min-h-0 flex-1 flex-col" : ""}`}>
              <div className="flex w-full items-center justify-between px-3 py-2">
                <span>Execution details</span>
                <span className="text-[var(--mint)]">{state.details?.execution ? "Executed" : ""}</span>
              </div>
              <div className={`px-3 pb-2 ${bottomExtra > 0 ? "flex min-h-0 flex-1 flex-col" : ""}`}>
                <div className="mb-2 flex flex-wrap items-center gap-3 text-[var(--muted)]">
                  <button className={tab === "tool" ? "text-[var(--text)] underline" : ""} onClick={() => setTab("tool")}>Tool call</button>
                  <button className={tab === "response" ? "text-[var(--text)] underline" : ""} onClick={() => setTab("response")}>Response</button>
                  <button className={tab === "errors" ? "text-[var(--text)] underline" : ""} onClick={() => setTab("errors")}>Errors ({Array.isArray(state.details?.errors) ? state.details.errors.length : 0})</button>
                  <div className="ml-auto flex items-center gap-1">
                    <button
                      type="button"
                      className={`flex items-center justify-center rounded border border-[var(--border)] px-1.5 py-0.5 disabled:opacity-50 ${copyStatus === "copied" ? "text-[var(--mint)]" : copyStatus === "failed" ? "text-[var(--stop)]" : ""}`}
                      aria-label={copyStatus === "copied" ? "Copied" : copyStatus === "failed" ? "Copy failed" : detailsCopyLabel(tab)}
                      title={copyStatus === "copied" ? "Copied" : copyStatus === "failed" ? "Copy failed" : detailsCopyLabel(tab)}
                      disabled={!canCopyOpenDetails}
                      onClick={() => { void copyOpenDetails(); }}
                    >
                      {copyStatus === "copied" ? (
                        <svg aria-hidden="true" viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.4">
                          <path d="M3.5 8.2 6.4 11.2 12.5 4.8" />
                        </svg>
                      ) : copyStatus === "failed" ? (
                        <svg aria-hidden="true" viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.4">
                          <path d="M4.2 4.2 11.8 11.8M11.8 4.2 4.2 11.8" />
                        </svg>
                      ) : (
                        <svg aria-hidden="true" viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.4">
                          <rect x="5.5" y="5.5" width="8" height="8" rx="1.2" />
                          <path d="M10.5 5.5V3.7A1.2 1.2 0 0 0 9.3 2.5H3.7A1.2 1.2 0 0 0 2.5 3.7v5.6A1.2 1.2 0 0 0 3.7 10.5H5.5" />
                        </svg>
                      )}
                    </button>
                    <span className="sr-only" aria-live="polite">
                      {copyStatus === "copied" ? "Copied" : copyStatus === "failed" ? "Copy failed" : ""}
                    </span>
                    <button
                      type="button"
                      className="rounded border border-[var(--border)] px-1.5 py-0.5 disabled:opacity-50"
                      aria-label="Decrease details text size"
                      title="Decrease text size"
                      disabled={detailsTextSize === DETAILS_TEXT_SIZES[0]}
                      onClick={() => setDetailsTextSize((current) => stepDetailsTextSize(current, -1))}
                    >
                      A−
                    </button>
                    <label className="flex items-center gap-1">
                      <span className="sr-only">Details text size</span>
                      <select
                        className="rounded border border-[var(--border)] bg-[var(--panel-2)] px-1 py-0.5 text-[var(--text)]"
                        aria-label="Details text size"
                        value={detailsTextSize}
                        onChange={(event) => setDetailsTextSize(clampDetailsTextSize(Number(event.target.value)))}
                      >
                        {DETAILS_TEXT_SIZES.map((size) => (
                          <option key={size} value={size}>{size === DETAILS_TEXT_SIZE_DEFAULT ? `${size}px default` : `${size}px`}</option>
                        ))}
                      </select>
                    </label>
                    <button
                      type="button"
                      className="rounded border border-[var(--border)] px-1.5 py-0.5 disabled:opacity-50"
                      aria-label="Increase details text size"
                      title="Increase text size"
                      disabled={detailsTextSize === DETAILS_TEXT_SIZES[DETAILS_TEXT_SIZES.length - 1]}
                      onClick={() => setDetailsTextSize((current) => stepDetailsTextSize(current, 1))}
                    >
                      A+
                    </button>
                  </div>
                </div>
                <pre
                  className={`overflow-x-hidden overflow-y-auto whitespace-pre-wrap break-words rounded bg-[var(--panel-2)] p-2 ${bottomExtra > 0 ? "min-h-0 flex-1" : ""}`}
                  style={{
                    fontSize: `${detailsTextSize}px`,
                    lineHeight: DETAILS_TEXT_LINE_HEIGHT,
                    maxHeight: bottomExtra > 0 ? undefined : collapsedDetailsMaxHeight(detailsTextSize),
                    overflowWrap: "anywhere",
                  }}
                >
                  {tab === "tool" ? detailsTabText("tool", state.details) : null}
                  {tab === "response" ? <ResponsePanel details={state.details} /> : null}
                  {tab === "errors" ? detailsTabText("errors", state.details) : null}
                </pre>
              </div>
            </section>
            <form className="mt-auto flex gap-2 border-t border-[var(--border)] bg-[var(--panel)] p-2" onSubmit={sendGuidance}>
              <input className="flex-1 rounded border border-[var(--border)] bg-[var(--panel-2)] px-2 py-1" placeholder="Add guidance for the next turn…" value={guidance} onChange={(e) => setGuidance(e.target.value)} />
              <button className="rounded bg-[var(--mint)] px-3 py-1 text-black" type="submit">Send</button>
            </form>
          </div>
        </main>
      </div>

      <footer className="flex items-center gap-4 border-t border-[var(--border)] bg-[var(--panel)] px-3 py-1 text-[var(--muted)]">
        <span>Context {state.context.input_tokens ?? "—"} / {Number(state.context.budget).toLocaleString()}</span>
        <span>Cache hits {state.cache_hit_percent == null ? "unavailable" : `${state.cache_hit_percent.toFixed(0)}%`}</span>
        <span>Turn {state.turn_count}</span>
        <LatencyClock latencyMs={state.latency_ms} waitingMs={state.waiting_ms} />
        <button className="ml-auto text-[var(--text)]" onClick={() => { setSpendOpen(true); apiGet<Record<string, unknown>>("/api/spend").then(setSpend); }}>
          Run cost ${state.cost_usd}{state.cost_complete ? "" : " (partial)"}
        </button>
      </footer>

      {state.state === "countdown" ? (
        <button
          type="button"
          className="fixed inset-0 z-40 cursor-default bg-transparent"
          aria-label="Cancel countdown"
          onClick={() => { void run("stop"); }}
        />
      ) : null}

      {confirmApply ? (
        <div className="fixed inset-0 flex items-center justify-center bg-black/50">
          <div className="w-[420px] rounded border border-[var(--border)] bg-[var(--panel)] p-4">
            <p>
              {prefixDirty
                ? systemPromptDirty && initialUserMessageDirty
                  ? "Changing the System Prompt and Initial User Message rewrites the conversation prefix, which will miss the prompt cache and increase costs. Apply it to the next API request?"
                  : systemPromptDirty
                    ? "Changing the System Prompt rewrites the conversation prefix, which will miss the prompt cache and increase costs. Apply it to the next API request?"
                    : "Changing the Initial User Message rewrites the conversation prefix, which will miss the prompt cache and increase costs. Apply it to the next API request?"
                : "This change may reduce cache reuse and increase costs. Apply it to the next API request?"}
            </p>
            <div className="mt-3 flex justify-end gap-2">
              <button className="rounded border border-[var(--border)] px-3 py-1" onClick={() => setConfirmApply(false)}>Cancel</button>
              <button className="rounded bg-[var(--mint-dim)] px-3 py-1" onClick={() => { setConfirmApply(false); run("apply_edits", { confirmed: true }); }}>Apply changes</button>
            </div>
          </div>
        </div>
      ) : null}

      {prefsOpen ? (
        <div className="fixed inset-0 flex items-center justify-center bg-black/50">
          <div className="w-[460px] space-y-3 rounded border border-[var(--border)] bg-[var(--panel)] p-4">
            <h2 className="font-semibold">Preferences</h2>
            <div>Key: {state.key.configured ? `configured (${state.key.source})` : "not configured"}</div>
            <input className="w-full rounded border border-[var(--border)] bg-[var(--panel-2)] px-2 py-1" type="password" placeholder="OpenAI API key" value={keyInput} onChange={(e) => setKeyInput(e.target.value)} />
            <div className="flex gap-2">
              <button className="rounded border border-[var(--border)] px-2 py-1" onClick={async () => { await apiSend("/api/credentials", "POST", { key: keyInput }); setKeyInput(""); applyState(await apiGet<Snapshot>("/api/state")); }}>Save key</button>
              <button className="rounded border border-[var(--border)] px-2 py-1" onClick={async () => { const result = await apiSend<{ environment_still_applies: boolean }>("/api/credentials", "DELETE"); if (result.environment_still_applies) setError("Saved key removed. An environment value still applies."); applyState(await apiGet<Snapshot>("/api/state")); }}>Remove saved key</button>
            </div>
            <label className="block">Start countdown (seconds)
              <input className="mt-1 w-full rounded border border-[var(--border)] bg-[var(--panel-2)] px-2 py-1" type="number" value={Number(state.preferences.start_countdown_seconds)} onChange={(e) => run("save_preferences", { start_countdown_seconds: Number(e.target.value) })} />
            </label>
            <label className="block">Maximum Input Duration (seconds)
              <input className="mt-1 w-full rounded border border-[var(--border)] bg-[var(--panel-2)] px-2 py-1" type="number" value={Number(state.preferences.max_input_duration_seconds)} onChange={(e) => run("save_preferences", { max_input_duration_seconds: Number(e.target.value) })} />
            </label>
            <label className="block">Screenshot delay (milliseconds)
              <input className="mt-1 w-full rounded border border-[var(--border)] bg-[var(--panel-2)] px-2 py-1" type="number" min={0} max={30000} step={1} value={Number(state.preferences.screenshot_delay_ms ?? 1000)} onChange={(e) => run("save_preferences", { screenshot_delay_ms: Number(e.target.value) })} />
            </label>
            <div className="flex flex-wrap gap-2">
              <button className="rounded border border-[var(--border)] px-2 py-1" onClick={async () => { if (confirm("Clear all run folders and history? Spending records, prompts, preferences and credentials remain.")) { await apiSend("/api/history/clear", "POST", { confirmed: true }); } }}>Clear All Runs</button>
              <button
                className="rounded border border-[var(--border)] px-2 py-1"
                onClick={() => {
                  if (confirm("Reset all settings to defaults? Prompts, model, capture, limits, and other preferences will be restored. Your API key, run history, and spending records remain.")) {
                    void run("reset_preferences", { confirmed: true });
                  }
                }}
              >
                Reset settings
              </button>
            </div>
            <div className="flex justify-end"><button className="rounded border border-[var(--border)] px-3 py-1" onClick={() => setPrefsOpen(false)}>Close</button></div>
          </div>
        </div>
      ) : null}

      {spendOpen && spend ? (
        <div className="fixed inset-0 flex items-center justify-center bg-black/50">
          <div className="w-[480px] space-y-2 rounded border border-[var(--border)] bg-[var(--panel)] p-4">
            <h2 className="font-semibold">Spend</h2>
            <pre className="max-h-80 overflow-auto text-xs">{JSON.stringify(spend, null, 2)}</pre>
            <div className="flex justify-end"><button className="rounded border border-[var(--border)] px-3 py-1" onClick={() => setSpendOpen(false)}>Close</button></div>
          </div>
        </div>
      ) : null}

      {runsOpen ? (
        <div className="fixed inset-0 flex items-center justify-center bg-black/50">
          <div className="w-[520px] space-y-2 rounded border border-[var(--border)] bg-[var(--panel)] p-4">
            <h2 className="font-semibold">Runs</h2>
            <div className="max-h-80 overflow-auto text-sm">
              {runs.length === 0 ? <div className="text-[var(--muted)]">No saved runs</div> : runs.map((item) => (
                <div key={String(item.id)} className="border-b border-[var(--border)] py-1">{String(item.id).slice(0, 8)} · {String(item.state)} · {String(item.started_utc || "")}</div>
              ))}
            </div>
            <div className="flex justify-end"><button className="rounded border border-[var(--border)] px-3 py-1" onClick={() => setRunsOpen(false)}>Close</button></div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
