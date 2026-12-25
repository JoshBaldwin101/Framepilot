"""Real Windows desktop adapter used by the coordinator."""

from __future__ import annotations

import threading
import time

from framepilot.desktop.capture import CaptureError, capture_display
from framepilot.desktop.displays import DisplayInfo, enumerate_displays, find_display
from framepilot.desktop.focus import (
    console_has_focus,
    point_hits_console,
)
from framepilot.desktop.geometry import FrameGeometry
from framepilot.desktop.hook import KeyboardHook
from framepilot.desktop.injector import InjectError, Injector
from framepilot.desktop.plans import InputPlan
from framepilot.desktop import win32


class WindowsDesktop:
    def __init__(self) -> None:
        win32.enable_dpi_awareness()
        self.injector = Injector()
        self.generation = 1
        self.display_id: str | None = None
        self.console_marker: str | None = None
        self._toggle_cb = None
        self._pause_cb = None
        self.hook = KeyboardHook(self._on_toggle, self._on_pause)
        self._mutex = None
        self._lock = threading.Lock()

    def start(self) -> None:
        self._acquire_mutex()
        self.hook.start()
        if not self.hook.probe():
            raise RuntimeError("Emergency keyboard listener is not healthy")

    def stop(self) -> None:
        self.injector.release_owned()
        self.hook.stop()

    def set_callbacks(self, on_toggle, on_pause) -> None:
        self._toggle_cb = on_toggle
        self._pause_cb = on_pause

    def _on_toggle(self) -> None:
        self.bump_generation()
        if self._toggle_cb:
            self._toggle_cb()

    def _on_pause(self) -> None:
        self.bump_generation()
        if self._pause_cb:
            self._pause_cb()

    def _acquire_mutex(self) -> None:
        handle = win32.kernel32.CreateMutexW(None, False, "Local\\FramepilotDesktopController")
        if not handle:
            raise RuntimeError("Could not create the desktop controller lock")
        if win32.kernel32.GetLastError() == win32.ERROR_ALREADY_EXISTS:
            raise RuntimeError("Another Framepilot process already owns the desktop controller")
        self._mutex = handle

    def list_displays(self) -> list[DisplayInfo]:
        return enumerate_displays()

    def current_display(self) -> DisplayInfo:
        display = find_display(self.display_id)
        if display is None:
            raise RuntimeError("Selected display is unavailable")
        return display

    def capture(self, preset: str, display_id: str | None = None) -> tuple[bytes, FrameGeometry]:
        if display_id is not None:
            display = find_display(display_id)
            if display is None:
                raise RuntimeError("Selected display is unavailable")
        else:
            display = self.current_display()
        frame = capture_display(display, preset)
        geom = FrameGeometry(
            display_id=display.id,
            origin_l=display.left,
            origin_t=display.top,
            physical_w=display.width,
            physical_h=display.height,
            width=frame.width,
            height=frame.height,
            geometry_revision=display.geometry_revision,
            capture=preset,
        )
        return frame.png_bytes, geom

    def bump_generation(self) -> int:
        with self._lock:
            self.generation += 1
            self.injector.release_owned()
            return self.generation

    def release_owned(self) -> None:
        self.injector.release_owned()

    def _guard(self, generation: int) -> str | None:
        if generation != self.generation:
            return "stale generation"
        if not self.hook.healthy:
            return "emergency listener unhealthy"
        if console_has_focus(self.console_marker):
            return "console focused"
        display = find_display(self.display_id)
        if display is None:
            return "display unavailable"
        return None

    def execute(self, plan: InputPlan, generation: int, cap_ms: int | None = None) -> dict:
        reason = self._guard(generation)
        if reason:
            self.injector.release_owned()
            return {"ok": False, "interrupted": True, "reason": reason, "executed": [], "elapsed_ms": 0}
        self.injector.wait_for_physical_modifiers()
        started = time.perf_counter()
        executed = []
        truncated = False
        try:
            origin = started
            for event in plan.events:
                reason = self._guard(generation)
                if reason:
                    self.injector.release_owned()
                    return {
                        "ok": False,
                        "interrupted": True,
                        "reason": reason,
                        "executed": executed,
                        "elapsed_ms": int((time.perf_counter() - started) * 1000),
                    }
                target = origin + event.at_ms / 1000
                while time.perf_counter() < target:
                    if generation != self.generation:
                        self.injector.release_owned()
                        return {
                            "ok": False,
                            "interrupted": True,
                            "reason": "interrupted",
                            "executed": executed,
                            "elapsed_ms": int((time.perf_counter() - started) * 1000),
                        }
                    if cap_ms is not None and (time.perf_counter() - started) * 1000 >= cap_ms:
                        truncated = True
                        break
                    time.sleep(0.001)
                if truncated:
                    break
                if event.kind == "move_abs" and event.x is not None and event.y is not None:
                    if point_hits_console(event.x, event.y, self.console_marker):
                        self.injector.release_owned()
                        return {
                            "ok": False,
                            "interrupted": True,
                            "reason": "console target",
                            "executed": executed,
                            "elapsed_ms": int((time.perf_counter() - started) * 1000),
                        }
                self.injector.apply_event(event)
                executed.append({"kind": event.kind, "at_ms": event.at_ms, "key": event.key, "button": event.button})
            if plan.duration_ms and not truncated:
                end = started + plan.duration_ms / 1000
                while time.perf_counter() < end:
                    if generation != self.generation or self._guard(generation):
                        self.injector.release_owned()
                        return {
                            "ok": False,
                            "interrupted": True,
                            "reason": "interrupted",
                            "executed": executed,
                            "elapsed_ms": int((time.perf_counter() - started) * 1000),
                        }
                    time.sleep(0.001)
        except (InjectError, CaptureError) as exc:
            self.injector.release_owned()
            return {"ok": False, "interrupted": False, "reason": str(exc), "executed": executed, "elapsed_ms": int((time.perf_counter() - started) * 1000)}
        self.injector.release_owned()
        return {
            "ok": True,
            "interrupted": False,
            "truncated": truncated,
            "executed": executed,
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            "requested_ms": plan.duration_ms,
        }
