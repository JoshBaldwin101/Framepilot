"""Authoritative run coordinator."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from framepilot.core.limits import effective_ceiling, would_exceed
from framepilot.core.settings import (
    Preferences,
    load_preferences,
    preferences_from_mapping,
    reset_preferences,
    save_preferences,
    validate_preferences,
)
from framepilot.credentials import resolve_key, status as key_status
from framepilot.desktop.fake import FakeDesktop
from framepilot.desktop.geometry import FrameGeometry
from framepilot.desktop.plans import PlanError, apply_duration_cap, custom_plan, native_plan
from framepilot.provider.adapter import normalize_response
from framepilot.provider.errors import classify_exception
from framepilot.provider.fake import FakeProvider
from framepilot.provider.registry import validate_model_effort
from framepilot.provider.request import build_request, initial_items, input_image
from framepilot.spend.accounting import breakdown, record_uncertain, record_usage, run_cache_stats
from framepilot.spend.pricing import usd_from_nano
from framepilot.storage.db import get_db
from framepilot.storage.frames import utc_now, write_frame
from framepilot.storage.paths import ensure_data_root
from framepilot.storage.runs import create_run, mark_unfinished_interrupted, new_run_id, reconcile_missing_folders, update_run

RETRY_DELAYS = (1.0, 2.0, 4.0)
LIVE_ELAPSED_STATES = {"running", "held", "countdown", "paused", "awaiting_input"}


@dataclass
class GuidanceItem:
    id: str
    text: str
    state: str = "queued"


@dataclass
class RuntimeState:
    state: str = "idle"
    phase: str | None = None
    run_id: str | None = None
    segment_id: str | None = None
    revision: int = 0
    generation: int = 1
    elapsed_ms: int = 0
    started_monotonic: float | None = None
    countdown_remaining: int = 0
    pause_reason: str | None = None
    last_error: str | None = None
    turn_count: int = 0
    selected_frame_id: str | None = None
    follow_latest: bool = True
    frames: list[dict[str, Any]] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)
    guidance: list[GuidanceItem] = field(default_factory=list)
    history: list[dict[str, Any]] = field(default_factory=list)
    pending_actions: list[dict[str, Any]] = field(default_factory=list)
    last_usage: dict[str, Any] | None = None
    last_latency_ms: int | None = None
    request_started_monotonic: float | None = None
    last_input_tokens: int | None = None
    consecutive_rejections: int = 0
    safety_checks: list[dict[str, Any]] = field(default_factory=list)
    applied: dict[str, Any] = field(default_factory=dict)
    draft: dict[str, Any] = field(default_factory=dict)
    controller_id: str | None = None
    conversation_active: bool = False
    base_effort: str = "low"
    configuration_updates: list[dict[str, Any]] = field(default_factory=list)
    held_from: str | None = None
    cost_nano: int = 0
    cost_complete: bool = True


class Coordinator:
    def __init__(self, *, desktop: Any | None = None, provider: Any | None = None, use_fake: bool = False) -> None:
        ensure_data_root()
        mark_unfinished_interrupted()
        reconcile_missing_folders()
        self.use_fake = use_fake
        self.desktop = desktop or FakeDesktop()
        self.provider = provider or FakeProvider()
        self.prefs = load_preferences()
        self.runtime = RuntimeState()
        self._lock = asyncio.Lock()
        self._loop_task: asyncio.Task | None = None
        self._countdown_task: asyncio.Task | None = None
        self._seen_commands: set[str] = set()
        self._event_seq = 0
        self._listeners: list[asyncio.Queue] = []
        self._apply_prefs_to_draft()

    def _apply_prefs_to_draft(self) -> None:
        data = self.prefs.to_dict()
        self.runtime.draft = dict(data)
        self.runtime.applied = dict(data)
        self.runtime.base_effort = self.prefs.effort

    def _persist_draft_if_valid(self) -> None:
        try:
            prefs = preferences_from_mapping(self.runtime.draft, base=self.prefs)
            validate_preferences(prefs)
        except (TypeError, ValueError):
            return
        self.prefs = save_preferences(prefs)

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        self._listeners.append(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        if queue in self._listeners:
            self._listeners.remove(queue)

    async def emit(self, kind: str, payload: dict[str, Any] | None = None) -> None:
        self._event_seq += 1
        event = {"sequence": self._event_seq, "kind": kind, "payload": payload or {}, "state": self.snapshot()}
        for queue in list(self._listeners):
            await queue.put(event)

    def _current_elapsed_ms(self) -> int:
        if self.runtime.started_monotonic is not None and self.runtime.state in LIVE_ELAPSED_STATES:
            return max(0, int((time.monotonic() - self.runtime.started_monotonic) * 1000))
        return self.runtime.elapsed_ms

    def _current_waiting_ms(self) -> int | None:
        started = self.runtime.request_started_monotonic
        if started is None:
            return None
        return max(0, int((time.perf_counter() - started) * 1000))

    def _freeze_elapsed(self) -> None:
        self.runtime.elapsed_ms = self._current_elapsed_ms()

    def snapshot(self) -> dict[str, Any]:
        elapsed = self._current_elapsed_ms()
        cache = run_cache_stats(self.runtime.run_id) if self.runtime.run_id else {"cache_hit_percent": None}
        key = key_status()
        ceiling, reason = effective_ceiling(self.runtime.applied.get("model") or self.prefs.model, int(self.runtime.applied.get("context_budget") or self.prefs.context_budget))
        displays = []
        try:
            displays = [d.to_dict() if hasattr(d, "to_dict") else d.__dict__ for d in self.desktop.list_displays()]
        except Exception:
            displays = []
        return {
            "state": self.runtime.state,
            "phase": self.runtime.phase,
            "run_id": self.runtime.run_id,
            "revision": self.runtime.revision,
            "elapsed_ms": elapsed,
            "countdown_remaining": self.runtime.countdown_remaining,
            "pause_reason": self.runtime.pause_reason,
            "last_error": self.runtime.last_error,
            "turn_count": self.runtime.turn_count,
            "frames": [
                {
                    "id": frame["id"],
                    "sequence": frame["sequence"],
                    "width": frame["width"],
                    "height": frame["height"],
                }
                for frame in self.runtime.frames
            ],
            "selected_frame_id": self.runtime.selected_frame_id,
            "follow_latest": self.runtime.follow_latest,
            "details": self.runtime.details,
            "guidance": [item.__dict__ for item in self.runtime.guidance],
            "preferences": self.prefs.to_dict(),
            "draft": self.runtime.draft,
            "applied": self.runtime.applied,
            "key": {"configured": key.configured, "source": key.source, "environment_still_applies": key.environment_still_applies},
            "displays": displays,
            "context": {
                "input_tokens": self.runtime.last_input_tokens,
                "budget": self.runtime.applied.get("context_budget") or self.prefs.context_budget,
                "ceiling": ceiling,
                "ceiling_reason": reason,
            },
            "cache_hit_percent": cache.get("cache_hit_percent"),
            "latency_ms": self.runtime.last_latency_ms,
            "waiting_ms": self._current_waiting_ms(),
            "cost_usd": usd_from_nano(self.runtime.cost_nano) if self.runtime.run_id else "0",
            "cost_complete": self.runtime.cost_complete,
            "safety_checks": self.runtime.safety_checks,
            "conversation_active": self.runtime.conversation_active,
            "controller_id": self.runtime.controller_id,
        }

    async def command(self, command_id: str, expected_revision: int | None, name: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        async with self._lock:
            if command_id in self._seen_commands:
                return self.snapshot()
            if expected_revision is not None and expected_revision != self.runtime.revision:
                raise ValueError("Stale state revision")
            self._seen_commands.add(command_id)
            handler = getattr(self, f"_cmd_{name}", None)
            if handler is None:
                raise ValueError(f"Unknown command {name}")
            await handler(payload)
            self.runtime.revision += 1
        await self.emit("state")
        return self.snapshot()

    async def handle_hotkey(self, action: str) -> dict[str, Any]:
        async with self._lock:
            self._sync_desktop_generation()
            if action == "pause":
                await self._cmd_pause({"reason": "paused"})
            elif action == "toggle":
                if self.runtime.state == "paused":
                    try:
                        await self._cmd_resume({})
                    except ValueError:
                        pass
                else:
                    await self._cmd_pause({"reason": "paused"})
            self.runtime.revision += 1
        await self.emit("state")
        return self.snapshot()

    def _sync_desktop_generation(self) -> None:
        client = getattr(self.desktop, "client", None)
        if client is not None and hasattr(client, "generation"):
            self.desktop.generation = int(client.generation)
        desktop_generation = getattr(self.desktop, "generation", None)
        if desktop_generation is not None:
            self.runtime.generation = max(self.runtime.generation, int(desktop_generation))

    def _guard_prefix_edit(self, field: str, incoming: Any, label: str) -> None:
        if incoming == self.runtime.draft.get(field):
            return
        if self.runtime.state not in {"idle", "stopped", "paused"}:
            raise ValueError(f"Pause the run before editing the {label}")

    def _guard_system_prompt_edit(self, incoming: Any) -> None:
        self._guard_prefix_edit("system_prompt", incoming, "System Prompt")

    def _guard_initial_user_message_edit(self, incoming: Any) -> None:
        self._guard_prefix_edit("initial_user_message", incoming, "Initial User Message")

    def _rewrite_system_prompt(self, text: str) -> None:
        history = self.runtime.history
        if not history:
            return
        system_index = next((index for index, item in enumerate(history) if item.get("role") == "system"), None)
        if str(text or "").strip():
            item = {"role": "system", "content": text}
            if system_index is None:
                insert_at = 1 if history[0].get("role") == "developer" else 0
                history.insert(insert_at, item)
            else:
                history[system_index] = item
            return
        if system_index is not None:
            del history[system_index]

    def _rewrite_initial_user_message(self, text: str) -> None:
        for item in self.runtime.history:
            content = item.get("content")
            if item.get("role") != "user" or not isinstance(content, list):
                continue
            for part in content:
                if isinstance(part, dict) and part.get("type") == "input_text":
                    part["text"] = text
                    return

    async def _cmd_update_draft(self, payload: dict[str, Any]) -> None:
        if "system_prompt" in payload:
            self._guard_system_prompt_edit(payload.get("system_prompt"))
        if "initial_user_message" in payload:
            self._guard_initial_user_message_edit(payload.get("initial_user_message"))
        self.runtime.draft.update(payload)
        self._persist_draft_if_valid()

    async def _cmd_save_preferences(self, payload: dict[str, Any]) -> None:
        if "system_prompt" in payload:
            self._guard_system_prompt_edit(payload.get("system_prompt"))
        if "initial_user_message" in payload:
            self._guard_initial_user_message_edit(payload.get("initial_user_message"))
        prefs = preferences_from_mapping(payload, base=self.prefs)
        validate_preferences(prefs)
        self.prefs = save_preferences(prefs)
        immediate = (
            "start_countdown_seconds",
            "max_input_duration_seconds",
            "screenshot_delay_ms",
            "max_usd",
            "max_turns",
            "capture",
            "context_budget",
            "fast_mode",
            "display_id",
        )
        conversation_fields = ("system_prompt", "initial_user_message", "model", "effort")
        for key in immediate:
            if key in payload:
                value = getattr(self.prefs, key)
                self.runtime.applied[key] = value
                self.runtime.draft[key] = value
        for key in conversation_fields:
            if key in payload:
                value = getattr(self.prefs, key)
                if key == "system_prompt":
                    self._guard_system_prompt_edit(value)
                if key == "initial_user_message":
                    self._guard_initial_user_message_edit(value)
                self.runtime.draft[key] = value
                if not self.runtime.conversation_active:
                    self.runtime.applied[key] = value
                    if key == "effort":
                        self.runtime.base_effort = self.prefs.effort

    async def _cmd_reset_preferences(self, payload: dict[str, Any]) -> None:
        if not payload.get("confirmed"):
            raise ValueError("Resetting settings requires confirmation")
        if self.runtime.state not in {"idle", "stopped"}:
            raise ValueError("Stop the current run before resetting settings")
        self.prefs = reset_preferences()
        self._apply_prefs_to_draft()

    async def _cmd_apply_edits(self, payload: dict[str, Any]) -> None:
        if not payload.get("confirmed"):
            raise ValueError("Applying prompt, model, or effort changes requires confirmation")
        draft = self.runtime.draft
        validate_model_effort(draft["model"], draft["effort"])
        system_prompt = str(draft.get("system_prompt") or "")
        applied_system = str(self.runtime.applied.get("system_prompt") or "")
        system_changed = system_prompt != applied_system
        task = str(draft.get("initial_user_message") or "").strip()
        applied_task = str(self.runtime.applied.get("initial_user_message") or "")
        task_changed = task != applied_task
        if self.runtime.conversation_active and system_changed:
            if self.runtime.state != "paused":
                raise ValueError("Pause the run before editing the System Prompt")
            self._rewrite_system_prompt(system_prompt)
        if self.runtime.conversation_active and task_changed:
            if self.runtime.state != "paused":
                raise ValueError("Pause the run before editing the Initial User Message")
            if not task:
                raise ValueError("Initial User Message is required")
            self.runtime.draft["initial_user_message"] = task
            self._rewrite_initial_user_message(task)
        if self.runtime.conversation_active:
            if draft["effort"] != self.runtime.applied.get("effort"):
                self.runtime.configuration_updates.append({"type": "configuration_update", "reasoning": {"effort": draft["effort"]}})
            self.runtime.applied.update(
                {
                    "system_prompt": system_prompt if system_changed else applied_system,
                    "initial_user_message": task if task_changed else applied_task,
                    "model": draft["model"],
                    "effort": draft["effort"],
                }
            )
            self.runtime.draft["system_prompt"] = self.runtime.applied["system_prompt"]
            self.runtime.draft["initial_user_message"] = self.runtime.applied["initial_user_message"]
        else:
            if task:
                self.runtime.draft["initial_user_message"] = task
            self.runtime.applied.update(self.runtime.draft)
            self.runtime.base_effort = draft["effort"]
        self.prefs.system_prompt = draft.get("system_prompt", "")
        self.prefs.initial_user_message = self.runtime.draft.get("initial_user_message", "")
        self.prefs.model = draft["model"]
        self.prefs.effort = draft["effort"]
        save_preferences(self.prefs)
        self._persist_draft_if_valid()

    async def _cmd_start(self, payload: dict[str, Any]) -> None:
        if self.runtime.state not in {"idle", "stopped"}:
            raise ValueError("A run is already active")
        key, _source = resolve_key()
        if not self.use_fake and not key:
            raise ValueError("Configure an API key before starting")
        task = (self.runtime.draft.get("initial_user_message") or self.prefs.initial_user_message or "").strip()
        if not task:
            raise ValueError("Initial User Message is required")
        validate_model_effort(self.runtime.draft["model"], self.runtime.draft["effort"])
        displays = self.desktop.list_displays()
        if not displays:
            raise ValueError("No display is available")
        self.runtime.draft["initial_user_message"] = task
        self.runtime.applied = dict(self.runtime.draft)
        self.runtime.applied["initial_user_message"] = task
        self.runtime.base_effort = self.runtime.applied["effort"]
        self._persist_draft_if_valid()
        self.runtime.configuration_updates = []
        run_id = new_run_id()
        create_run(run_id)
        self.runtime.run_id = run_id
        self.runtime.segment_id = uuid.uuid4().hex
        self.runtime.frames = []
        self.runtime.history = []
        self.runtime.guidance = []
        self.runtime.turn_count = 0
        self.runtime.cost_nano = 0
        self.runtime.cost_complete = True
        self.runtime.conversation_active = True
        self.runtime.controller_id = payload.get("controller_id")
        self.runtime.pause_reason = None
        self.runtime.last_error = None
        self.runtime.elapsed_ms = 0
        self.runtime.started_monotonic = time.monotonic()
        countdown = int(self.runtime.draft.get("start_countdown_seconds", self.prefs.start_countdown_seconds))
        self.runtime.countdown_remaining = countdown
        self.runtime.state = "countdown"
        self.runtime.generation = getattr(self.desktop, "generation", 1)
        if hasattr(self.desktop, "display_id"):
            self.desktop.display_id = self.runtime.applied.get("display_id") or displays[0].id
        if hasattr(self.desktop, "selected_id"):
            self.desktop.selected_id = self.runtime.applied.get("display_id") or displays[0].id
        self._countdown_task = asyncio.create_task(self._countdown())

    async def _countdown(self) -> None:
        while self.runtime.countdown_remaining > 0 and self.runtime.state == "countdown":
            await self.emit("countdown", {"remaining": self.runtime.countdown_remaining})
            await asyncio.sleep(1)
            if self.runtime.state != "countdown":
                return
            self.runtime.countdown_remaining -= 1
        if self.runtime.state == "countdown":
            await self._begin_running()

    async def _begin_running(self) -> None:
        self.runtime.state = "running"
        self.runtime.phase = "capturing"
        update_run(self.runtime.run_id, state="running")
        await self._capture_and_seed()
        if self.runtime.state != "running":
            return
        self._loop_task = asyncio.create_task(self._run_loop())

    async def _wait_before_screenshot(self) -> None:
        delay_ms = int(self.prefs.screenshot_delay_ms)
        if delay_ms <= 0:
            return
        deadline = time.monotonic() + (delay_ms / 1000.0)
        generation = self.runtime.generation
        while self.runtime.state == "running" and self.runtime.generation == generation:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            await asyncio.sleep(min(0.05, remaining))

    async def _interruptible_wait(self, duration_ms: int, generation: int) -> bool:
        """Idle until duration_ms elapses. Return True if cancellation arrived first."""
        if duration_ms <= 0:
            return self.runtime.state != "running" or self.runtime.generation != generation
        deadline = time.monotonic() + (duration_ms / 1000.0)
        while True:
            if self.runtime.state != "running" or self.runtime.generation != generation:
                return True
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            await asyncio.sleep(min(0.01, remaining))

    async def _capture_observation(self) -> tuple[bytes, FrameGeometry]:
        await self._wait_before_screenshot()
        return await asyncio.to_thread(self.desktop.capture, self.runtime.applied.get("capture") or "1080p")

    async def _capture_and_seed(self) -> None:
        png, geom = await self._capture_observation()
        if self.runtime.state != "running":
            return
        frame = self._store_frame(png, geom)
        if not self.runtime.history:
            self.runtime.history = initial_items(
                self.runtime.applied.get("system_prompt") or "",
                self.runtime.applied.get("initial_user_message") or "",
                png,
            )
        self.runtime.selected_frame_id = frame["id"]
        self.runtime.details = {"frame_id": frame["id"], "tool_calls": [], "response": None, "reasoning_summary": None, "errors": []}

    def _store_frame(self, png: bytes, geom: FrameGeometry) -> dict[str, Any]:
        sequence = len(self.runtime.frames) + 1
        record = write_frame(self.runtime.run_id, sequence, png, geom)
        record["png"] = png
        self.runtime.frames.append(record)
        get_db().execute(
            """
            INSERT INTO frames(id, run_id, sequence, file_path, thumb_path, captured_utc, width, height,
                display_id, origin_l, origin_t, physical_w, physical_h, geometry_revision, detail, encoding, sha256)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["id"], record["run_id"], record["sequence"], record["abs_path"], record["abs_thumb"],
                record["captured_utc"], record["width"], record["height"], record["display_id"],
                record["origin_l"], record["origin_t"], record["physical_w"], record["physical_h"],
                record["geometry_revision"], record["detail"], record["encoding"], record["sha256"],
            ),
        )
        if self.runtime.follow_latest:
            self.runtime.selected_frame_id = record["id"]
        return record

    async def _cmd_pause(self, payload: dict[str, Any]) -> None:
        if self.runtime.state not in {"running", "held", "countdown", "awaiting_input"}:
            return
        await self._pause(payload.get("reason") or "paused")

    async def _pause(self, reason: str) -> None:
        self.runtime.generation = self._bump()
        self.runtime.state = "paused"
        self.runtime.phase = None
        self.runtime.pause_reason = reason
        self.runtime.held_from = None
        if self.runtime.run_id:
            update_run(self.runtime.run_id, state="paused")

    def _bump(self) -> int:
        if hasattr(self.desktop, "bump_generation"):
            return int(self.desktop.bump_generation())
        if hasattr(self.desktop, "bump"):
            return int(self.desktop.bump())
        self.desktop.generation = getattr(self.desktop, "generation", 1) + 1
        if hasattr(self.desktop, "release_owned"):
            self.desktop.release_owned()
        return self.desktop.generation

    async def _cmd_resume(self, payload: dict[str, Any]) -> None:
        if self.runtime.state != "paused":
            raise ValueError("Resume is only available while paused")
        reason = self.runtime.pause_reason or "interrupted"
        await self._await_loop_idle()
        if self.runtime.state != "paused":
            return
        self.runtime.pause_reason = None
        self.runtime.state = "running"
        self.runtime.phase = "capturing"
        await self._continue_after_hold(reason, note="Execution was interrupted. Continue from the latest observation.")
        if self.runtime.pending_actions:
            self.runtime.pending_actions = []

    async def _cmd_stop(self, payload: dict[str, Any]) -> None:
        if self.runtime.state in {"idle", "stopped"}:
            return
        self.runtime.generation = self._bump()
        self._freeze_elapsed()
        self.runtime.state = "stopped"
        self.runtime.phase = None
        self.runtime.conversation_active = False
        if self.runtime.run_id:
            update_run(
                self.runtime.run_id,
                state="stopped",
                ended_utc=utc_now(),
                elapsed_ms=self.runtime.elapsed_ms,
                terminal_reason=payload.get("reason") or "stopped",
            )

    async def _cmd_reset(self, payload: dict[str, Any]) -> None:
        if self.runtime.state in {"running", "held", "countdown"}:
            await self._pause("reset")
        self.runtime.generation = self._bump()
        self.runtime.history = []
        self.runtime.guidance = []
        self.runtime.pending_actions = []
        self.runtime.configuration_updates = []
        self.runtime.segment_id = uuid.uuid4().hex
        self.runtime.conversation_active = bool(self.runtime.run_id and self.runtime.state != "stopped")
        self.runtime.details = {}

    async def _cmd_guidance(self, payload: dict[str, Any]) -> None:
        text = str(payload.get("text") or "").strip()
        if not text:
            raise ValueError("Guidance is empty")
        item = GuidanceItem(id=uuid.uuid4().hex, text=text, state="queued")
        self.runtime.guidance.append(item)
        if self.runtime.state == "awaiting_input":
            self.runtime.state = "running"
            if self._loop_task is None or self._loop_task.done():
                self._loop_task = asyncio.create_task(self._run_loop())

    async def _cmd_select_frame(self, payload: dict[str, Any]) -> None:
        frame_id = payload.get("frame_id")
        self.runtime.selected_frame_id = frame_id
        latest = self.runtime.frames[-1]["id"] if self.runtime.frames else None
        self.runtime.follow_latest = frame_id == latest
        self.runtime.details = self._details_for(frame_id)

    async def _cmd_follow_latest(self, payload: dict[str, Any]) -> None:
        self.runtime.follow_latest = True
        if self.runtime.frames:
            self.runtime.selected_frame_id = self.runtime.frames[-1]["id"]
            self.runtime.details = self._details_for(self.runtime.selected_frame_id)

    async def _cmd_console_focus(self, payload: dict[str, Any]) -> None:
        focused = bool(payload.get("focused"))
        if hasattr(self.desktop, "console_focused"):
            self.desktop.console_focused = focused
        if focused and self.runtime.state == "running":
            self.runtime.held_from = "running"
            self.runtime.generation = self._bump()
            self.runtime.state = "held"
            self.runtime.phase = None
        elif not focused and self.runtime.state == "held":
            await self._await_loop_idle()
            if self.runtime.state != "held":
                return
            self.runtime.state = "running"
            self.runtime.phase = "capturing"
            await self._continue_after_hold("console hold ended")

    async def _cmd_ack_safety(self, payload: dict[str, Any]) -> None:
        if not payload.get("confirmed"):
            raise ValueError("Safety checks require explicit acknowledgement")
        self.runtime.safety_checks = []
        if self.runtime.state == "paused" and self.runtime.pause_reason == "safety_check":
            await self._cmd_resume({})

    async def _cmd_controller_lost(self, payload: dict[str, Any]) -> None:
        if self.runtime.state in {"running", "held", "countdown"}:
            await self._pause("controller disconnected")

    def _details_for(self, frame_id: str | None) -> dict[str, Any]:
        if not frame_id:
            return {}
        return self.runtime.details if self.runtime.details.get("frame_id") == frame_id else {"frame_id": frame_id}

    async def _run_loop(self) -> None:
        try:
            while self.runtime.state == "running":
                if self._limit_hit():
                    await self._pause(self.runtime.pause_reason or "limit")
                    await self.emit("state")
                    return
                await self._one_turn()
                await self.emit("state")
        except Exception as exc:
            self.runtime.last_error = str(exc)
            await self._pause("error")
            await self.emit("state")

    def _limit_hit(self) -> bool:
        max_turns = self.prefs.max_turns
        if max_turns is not None and self.runtime.turn_count >= max_turns:
            self.runtime.pause_reason = "maximum turns"
            return True
        if self.prefs.max_usd is not None:
            usd = self.runtime.cost_nano / 1_000_000_000
            if usd >= self.prefs.max_usd:
                self.runtime.pause_reason = "maximum cost"
                return True
            if not self.runtime.cost_complete:
                self.runtime.pause_reason = "cost unknown"
                return True
        return False

    async def _one_turn(self) -> None:
        generation = self.runtime.generation
        self.runtime.phase = "waiting_api"
        request = build_request(
            model=self.runtime.applied["model"],
            effort=self.runtime.base_effort,
            fast=bool(self.runtime.applied.get("fast_mode")),
            items=self.runtime.history,
            configuration_updates=self.runtime.configuration_updates,
        )
        ceiling, _reason = effective_ceiling(request["model"], int(self.runtime.applied.get("context_budget") or 272000))
        projected = (self.runtime.last_input_tokens or 0) + 3000
        if self.runtime.last_input_tokens and would_exceed(projected, ceiling) and projected > ceiling * 0.9:
            try:
                projected = await self.provider.count_tokens(request)
            except Exception:
                projected = ceiling + 1
        if would_exceed(projected, ceiling):
            self.runtime.pause_reason = f"context ceiling {ceiling}"
            await self._pause(self.runtime.pause_reason)
            return
        response = await self._call_with_retries(request, generation)
        if response is None:
            return
        if generation != self.runtime.generation or self.runtime.state != "running":
            # Bookkeeping already happened; do not dispatch.
            return
        self.runtime.turn_count += 1
        if self.runtime.run_id:
            update_run(self.runtime.run_id, turn_count=self.runtime.turn_count)
        output = response["output"]
        self.runtime.history.extend(output)
        visible = _visible_text(output)
        summary = _reasoning_summary(output)
        calls = [item for item in output if item.get("type") in {"computer_call", "function_call"}]
        self.runtime.details = {
            "frame_id": self.runtime.selected_frame_id,
            "tool_calls": calls,
            "response": visible,
            "reasoning_summary": summary,
            "errors": response.get("input_transformations") or [],
        }
        if response.get("status") == "incomplete":
            await self._pause("incomplete response")
            return
        safety = []
        for call in calls:
            safety.extend(call.get("pending_safety_checks") or [])
        if safety:
            self.runtime.safety_checks = safety
            await self._pause("safety_check")
            return
        if not calls:
            if hasattr(self.desktop, "release_owned"):
                self.desktop.release_owned()
            self.runtime.state = "awaiting_input"
            self.runtime.phase = None
            if self.runtime.run_id:
                update_run(self.runtime.run_id, state="awaiting_input")
            return
        self.runtime.phase = "applying_input"
        source_geom = self._current_geometry()
        outcomes: list[dict[str, Any]] = []
        stop_remaining = False
        stop_reason: str | None = None
        pause_after = False
        for call in calls:
            if stop_remaining or generation != self.runtime.generation or self.runtime.state != "running":
                if not stop_remaining:
                    stop_remaining = True
                    stop_reason = self.runtime.pause_reason or "interrupted"
                    pause_after = self.runtime.state == "running"
                outcomes.append(
                    {
                        "call": call,
                        "facts": json.dumps({"interrupted": True, "skipped": True, "reason": stop_reason or "interrupted"}),
                        "execution": [],
                    }
                )
                continue
            outcome = await self._run_call(call, generation, source_geom)
            outcomes.append(outcome)
            if outcome.get("interrupted") or outcome.get("pause"):
                stop_remaining = True
                stop_reason = str(outcome.get("reason") or "interrupted")
                pause_after = True
                if self.runtime.state == "running":
                    await self._pause(stop_reason)
        self.runtime.phase = "capturing"
        png, new_geom = await self._capture_observation()
        frame = self._store_frame(png, new_geom)
        image_indexes = _observation_indexes(outcomes)
        executed_facts: list[dict[str, Any]] = []
        for index, outcome in enumerate(outcomes):
            executed_facts.extend(outcome.get("execution") or [])
            attach = png if index in image_indexes else None
            self.runtime.history.append(_tool_output(outcome["call"], outcome["facts"], attach))
        self.runtime.details = {
            "frame_id": frame["id"],
            "tool_calls": calls,
            "response": visible,
            "reasoning_summary": summary,
            "errors": response.get("input_transformations") or [],
            "execution": executed_facts,
        }
        if pause_after:
            if self.runtime.state == "running":
                await self._pause(stop_reason or "interrupted")
            return
        await self._append_guidance()
        self.runtime.phase = None

    async def _call_with_retries(self, request: dict[str, Any], generation: int) -> dict[str, Any] | None:
        attempt = 0
        while True:
            if self.runtime.state != "running" or generation != self.runtime.generation:
                return None
            started = time.perf_counter()
            self.runtime.request_started_monotonic = started
            self.runtime.phase = "waiting_api"
            await self.emit("state")
            try:
                raw = await self.provider.create(request)
                if self.runtime.request_started_monotonic == started:
                    self.runtime.request_started_monotonic = None
                response = normalize_response(raw)
                self.runtime.last_latency_ms = int((time.perf_counter() - started) * 1000)
                usage = response.get("usage") or {}
                self.runtime.last_usage = usage
                self.runtime.last_input_tokens = usage.get("input_tokens")
                recorded = record_usage(
                    response_id=response["id"],
                    run_id=self.runtime.run_id,
                    model=request["model"],
                    usage=usage,
                    served_tier=response.get("service_tier"),
                    requested_tier=request.get("service_tier"),
                )
                if recorded.get("estimated_nano"):
                    self.runtime.cost_nano += int(recorded["estimated_nano"])
                if not recorded.get("complete", True):
                    self.runtime.cost_complete = False
                return response
            except Exception as exc:
                if self.runtime.request_started_monotonic == started:
                    self.runtime.request_started_monotonic = None
                failure = getattr(exc, "failure", None) or classify_exception(exc)
                if not failure.retryable or attempt >= 3:
                    record_uncertain(self.runtime.run_id, request["model"], request.get("service_tier"))
                    self.runtime.last_error = failure.message
                    await self._pause(failure.kind)
                    return None
                delay = failure.retry_after or RETRY_DELAYS[min(attempt, len(RETRY_DELAYS) - 1)]
                self.runtime.phase = "backing_off"
                await self.emit("state")
                await asyncio.sleep(delay)
                attempt += 1

    async def _run_call(self, call: dict[str, Any], generation: int, geom: FrameGeometry) -> dict[str, Any]:
        try:
            if call.get("type") == "computer_call":
                actions = call.get("actions") or ([call["action"]] if call.get("action") else [])
                plans = [native_plan(action, geom) for action in actions]
            else:
                arguments = json.loads(call.get("arguments") or "{}")
                plans = [custom_plan(call.get("name"), arguments)]
        except (PlanError, ValueError, json.JSONDecodeError) as exc:
            self.runtime.consecutive_rejections += 1
            pause = self.runtime.consecutive_rejections >= 3
            return {
                "call": call,
                "facts": f"Rejected: {exc}",
                "execution": [],
                "pause": pause,
                "reason": "repeated invalid actions" if pause else None,
            }
        self.runtime.consecutive_rejections = 0
        cap_ms = int(float(self.prefs.max_input_duration_seconds) * 1000)
        executed_facts = []
        for plan in plans:
            if plan.screenshot_only:
                continue
            if plan.wait_only:
                if not plan.custom:
                    await asyncio.sleep(plan.duration_ms / 1000)
                    continue
                requested_ms = plan.duration_ms
                wait_ms = min(requested_ms, cap_ms)
                truncated = requested_ms > cap_ms
                started = time.perf_counter()
                interrupted = await self._interruptible_wait(wait_ms, generation)
                result = {
                    "ok": not interrupted,
                    "interrupted": interrupted,
                    "truncated": truncated,
                    "executed": [],
                    "elapsed_ms": int((time.perf_counter() - started) * 1000),
                    "requested_ms": requested_ms,
                    "source": plan.source,
                    "reason": "interrupted" if interrupted else None,
                }
                executed_facts.append(result)
                if interrupted:
                    return {
                        "call": call,
                        "facts": json.dumps({"interrupted": True, "facts": executed_facts}),
                        "execution": executed_facts,
                        "interrupted": True,
                        "reason": "interrupted",
                    }
                continue
            capped, truncated = apply_duration_cap(plan, cap_ms)
            result = await asyncio.to_thread(self.desktop.execute, capped, generation, cap_ms if plan.custom else None)
            executed_facts.append({**result, "truncated": truncated or result.get("truncated"), "source": plan.source})
            if result.get("interrupted") or not result.get("ok", True):
                return {
                    "call": call,
                    "facts": json.dumps({"interrupted": True, "facts": executed_facts}),
                    "execution": executed_facts,
                    "interrupted": True,
                    "reason": result.get("reason") or "interrupted",
                }
        return {
            "call": call,
            "facts": json.dumps({"ok": True, "facts": executed_facts}),
            "execution": executed_facts,
        }

    async def _await_loop_idle(self) -> None:
        task = self._loop_task
        if task is not None and not task.done() and task is not asyncio.current_task():
            await task

    def _pending_calls(self) -> list[dict[str, Any]]:
        answered = {
            item.get("call_id")
            for item in self.runtime.history
            if item.get("type") in {"computer_call_output", "function_call_output"}
        }
        return [
            item
            for item in self.runtime.history
            if item.get("type") in {"computer_call", "function_call"} and item.get("call_id") not in answered
        ]

    def _close_pending_calls(self, png: bytes, reason: str) -> None:
        pending = self._pending_calls()
        if not pending:
            return
        outcomes = [
            {
                "call": call,
                "facts": json.dumps({"interrupted": True, "skipped": True, "reason": reason}),
                "execution": [],
            }
            for call in pending
        ]
        image_indexes = _observation_indexes(outcomes)
        for index, outcome in enumerate(outcomes):
            attach = png if index in image_indexes else None
            self.runtime.history.append(_tool_output(outcome["call"], outcome["facts"], attach))

    async def _continue_after_hold(self, reason: str, note: str | None = None) -> None:
        png, geom = await self._capture_observation()
        if self.runtime.state != "running":
            return
        self._store_frame(png, geom)
        # The computer tool accepts one user image for the conversation. Later
        # observations must be tool results, so never append another input_image.
        self._close_pending_calls(png, reason)
        if note:
            self.runtime.history.append({"role": "developer", "content": note})
        await self._append_guidance()
        if self._loop_task is None or self._loop_task.done():
            self._loop_task = asyncio.create_task(self._run_loop())

    def _current_geometry(self) -> FrameGeometry:
        frame = self.runtime.frames[-1]
        return FrameGeometry(
            display_id=frame["display_id"],
            origin_l=frame["origin_l"],
            origin_t=frame["origin_t"],
            physical_w=frame["physical_w"],
            physical_h=frame["physical_h"],
            width=frame["width"],
            height=frame["height"],
            geometry_revision=frame["geometry_revision"],
            capture=self.runtime.applied.get("capture") or "1080p",
        )

    async def _append_guidance(self) -> None:
        queued = [item for item in self.runtime.guidance if item.state == "queued"]
        for item in queued:
            self.runtime.history.append({"role": "user", "content": item.text})
            item.state = "included"

    async def preview(self) -> bytes:
        async with self._lock:
            if self.runtime.state not in {"idle", "stopped", "paused"}:
                raise ValueError("Preview is only available while idle or paused")
            displays = self.desktop.list_displays()
            if not displays:
                raise ValueError("No display is available")
            display_id = self.runtime.draft.get("display_id") or displays[0].id
            preset = self.runtime.draft.get("capture") or "1080p"
            try:
                png, _geom = await asyncio.to_thread(self.desktop.capture, preset, display_id)
            except Exception as exc:
                raise ValueError(str(exc) or "Capture failed") from exc
            return png

    def spend_breakdown(self) -> dict[str, Any]:
        return breakdown(self.runtime.run_id)


def _visible_text(output: list[dict[str, Any]]) -> str | None:
    texts = []
    for item in output:
        if item.get("type") == "message":
            for part in item.get("content") or []:
                if isinstance(part, dict) and part.get("text"):
                    texts.append(part["text"])
                elif isinstance(part, dict) and part.get("type") == "output_text":
                    texts.append(part.get("text") or "")
    return "\n".join(texts) if texts else None


def _reasoning_summary(output: list[dict[str, Any]]) -> str | None:
    texts = []
    for item in output:
        if item.get("type") != "reasoning":
            continue
        for part in item.get("summary") or []:
            if isinstance(part, dict):
                text = part.get("text")
                if text:
                    texts.append(str(text))
            elif isinstance(part, str) and part:
                texts.append(part)
    return "\n\n".join(texts) if texts else None


def _observation_indexes(outcomes: list[dict[str, Any]]) -> set[int]:
    computer_indexes = [index for index, outcome in enumerate(outcomes) if outcome["call"].get("type") == "computer_call"]
    if computer_indexes:
        # Each native call must return a screenshot. Reuse the single end-of-turn frame.
        return set(computer_indexes)
    if outcomes:
        return {len(outcomes) - 1}
    return set()


def _tool_output(call: dict[str, Any], facts: str, png: bytes | None) -> dict[str, Any]:
    if call.get("type") == "computer_call":
        output: dict[str, Any] = {"type": "computer_screenshot"}
        if png:
            from framepilot.provider.request import image_data_url

            output["image_url"] = image_data_url(png)
            output["detail"] = "original"
        return {"type": "computer_call_output", "call_id": call.get("call_id"), "output": output}
    content: list[dict[str, Any]] = [{"type": "input_text", "text": facts}]
    if png:
        content.append(input_image(png))
    return {"type": "function_call_output", "call_id": call.get("call_id"), "output": content}
