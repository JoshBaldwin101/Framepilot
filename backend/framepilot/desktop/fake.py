"""In-memory desktop used by automated tests. Never injects real input."""

from __future__ import annotations

import io
import time
from dataclasses import dataclass, field

from PIL import Image, ImageDraw

from framepilot.desktop.displays import DisplayInfo
from framepilot.desktop.geometry import FrameGeometry, capture_size
from framepilot.desktop.plans import InputPlan


def fake_display(
    display_id: str = "DISPLAY1",
    left: int = 0,
    top: int = 0,
    width: int = 1920,
    height: int = 1080,
    primary: bool = True,
) -> DisplayInfo:
    return DisplayInfo(
        id=display_id,
        label=f"{display_id} · {width} × {height}",
        device=display_id,
        left=left,
        top=top,
        width=width,
        height=height,
        primary=primary,
        geometry_revision=f"{display_id}-{width}x{height}-{left}-{top}",
    )


@dataclass
class FakeDesktop:
    displays: list[DisplayInfo] = field(default_factory=lambda: [fake_display()])
    selected_id: str = "DISPLAY1"
    events: list[dict] = field(default_factory=list)
    generation: int = 1
    console_focused: bool = False
    held_keys: list[str] = field(default_factory=list)
    held_buttons: list[str] = field(default_factory=list)
    cursor: tuple[int, int] = (100, 100)
    hook_healthy: bool = True
    elevated_foreground: bool = False
    frame_counter: int = 0

    def list_displays(self) -> list[DisplayInfo]:
        return list(self.displays)

    def current_display(self) -> DisplayInfo:
        for item in self.displays:
            if item.id == self.selected_id:
                return item
        raise RuntimeError("Selected display is unavailable")

    def capture(self, preset: str, display_id: str | None = None) -> tuple[bytes, FrameGeometry]:
        if display_id is not None:
            display = next((item for item in self.displays if item.id == display_id), None)
            if display is None:
                raise RuntimeError("Selected display is unavailable")
        else:
            display = self.current_display()
        width, height = capture_size(display.width, display.height, preset)
        self.frame_counter += 1
        image = Image.new("RGB", (width, height), (32, 48, 64))
        draw = ImageDraw.Draw(image)
        draw.rectangle((8, 8, min(width - 8, 240), 40), fill=(80, 180, 140))
        draw.text((16, 14), f"frame {self.frame_counter}", fill=(10, 20, 16))
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        geom = FrameGeometry(
            display_id=display.id,
            origin_l=display.left,
            origin_t=display.top,
            physical_w=display.width,
            physical_h=display.height,
            width=width,
            height=height,
            geometry_revision=display.geometry_revision,
            capture=preset,
        )
        return buffer.getvalue(), geom

    def execute(self, plan: InputPlan, generation: int, cap_ms: int | None = None) -> dict:
        if generation != self.generation:
            return {"ok": False, "interrupted": True, "reason": "stale generation", "executed": [], "elapsed_ms": 0}
        if self.console_focused:
            return {"ok": False, "interrupted": True, "reason": "console focused", "executed": [], "elapsed_ms": 0}
        if self.elevated_foreground:
            return {"ok": False, "interrupted": True, "reason": "elevated window", "executed": [], "elapsed_ms": 0}
        started = time.perf_counter()
        executed = []
        truncated = False
        deadline = None if cap_ms is None else started + cap_ms / 1000
        for event in plan.events:
            if generation != self.generation:
                self.release_owned()
                return {
                    "ok": False,
                    "interrupted": True,
                    "reason": "interrupted",
                    "executed": executed,
                    "elapsed_ms": int((time.perf_counter() - started) * 1000),
                }
            if deadline is not None and time.perf_counter() > deadline:
                truncated = True
                break
            record = {"kind": event.kind, "at_ms": event.at_ms, "key": event.key, "button": event.button, "dx": event.dx, "dy": event.dy, "x": event.x, "y": event.y}
            executed.append(record)
            self.events.append(record)
            if event.kind == "key_down" and event.key:
                self.held_keys.append(event.key)
            elif event.kind == "key_up" and event.key in self.held_keys:
                self.held_keys.remove(event.key)
            elif event.kind == "mouse_down" and event.button:
                self.held_buttons.append(event.button)
            elif event.kind == "mouse_up" and event.button in self.held_buttons:
                self.held_buttons.remove(event.button)
            elif event.kind == "move_abs" and event.x is not None and event.y is not None:
                self.cursor = (event.x, event.y)
            elif event.kind == "move_rel":
                self.cursor = (self.cursor[0] + (event.dx or 0), self.cursor[1] + (event.dy or 0))
        if truncated or plan.custom:
            self.release_owned()
        elapsed = int((time.perf_counter() - started) * 1000)
        if plan.duration_ms and not truncated:
            # Tests should not sleep the full duration; record the requested hold.
            elapsed = max(elapsed, 0)
        return {
            "ok": True,
            "interrupted": False,
            "truncated": truncated,
            "executed": executed,
            "elapsed_ms": elapsed,
            "requested_ms": plan.duration_ms,
        }

    def release_owned(self) -> None:
        for button in reversed(self.held_buttons):
            self.events.append({"kind": "mouse_up", "button": button, "release": True})
        for key in reversed(self.held_keys):
            self.events.append({"kind": "key_up", "key": key, "release": True})
        self.held_buttons.clear()
        self.held_keys.clear()

    def bump_generation(self) -> int:
        self.generation += 1
        self.release_owned()
        return self.generation
