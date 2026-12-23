"""Uniform desktop interface over the worker client."""

from __future__ import annotations

from framepilot.desktop.client import WorkerClient
from framepilot.desktop.geometry import FrameGeometry
from framepilot.desktop.plans import InputPlan


class WorkerDesktop:
    def __init__(self) -> None:
        self.client = WorkerClient()
        self.display_id: str | None = None
        self.console_marker: str | None = None
        self.generation = 1
        self.console_focused = False

    def start(self) -> None:
        self.client.start()
        self.generation = self.client.generation

    def stop(self) -> None:
        self.client.stop()

    def set_hotkey_handler(self, handler) -> None:
        self.client.on_hotkey = handler

    def list_displays(self):
        return self.client.list_displays()

    def capture(self, preset: str, display_id: str | None = None) -> tuple[bytes, FrameGeometry]:
        self.client.configure(
            display_id=self.display_id,
            console_marker=self.console_marker,
        )
        return self.client.capture(preset, display_id)

    def execute(self, plan: InputPlan, generation: int, cap_ms: int | None = None) -> dict:
        return self.client.execute(plan, generation, cap_ms)

    def bump_generation(self) -> int:
        self.generation = self.client.bump()
        return self.generation

    def release_owned(self) -> None:
        self.client.release()
