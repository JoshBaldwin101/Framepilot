"""Backend client for the desktop worker process."""

from __future__ import annotations

import base64
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

from framepilot.desktop.displays import DisplayInfo
from framepilot.desktop.geometry import FrameGeometry
from framepilot.desktop.plans import InputPlan
from framepilot.desktop.protocol import decode, encode


class WorkerClient:
    def __init__(self) -> None:
        self.proc: subprocess.Popen[str] | None = None
        self._lock = threading.Lock()
        self._pending: dict[int, dict[str, Any]] = {}
        self._next_id = 1
        self._reader: threading.Thread | None = None
        self.generation = 1
        self.on_hotkey: Callable[[str], None] | None = None
        self.hook_healthy = False

    def start(self) -> None:
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "framepilot.desktop.worker"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self._reader = threading.Thread(target=self._read_loop, name="framepilot-worker-reader", daemon=True)
        self._reader.start()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if self.hook_healthy:
                return
            if self.proc.poll() is not None:
                err = self.proc.stderr.read() if self.proc.stderr else ""
                raise RuntimeError(f"Desktop worker exited during startup: {err}")
            time.sleep(0.05)
        raise RuntimeError("Desktop worker did not become ready")

    def stop(self) -> None:
        if not self.proc:
            return
        try:
            self.request({"cmd": "shutdown"}, timeout=1.5)
        except Exception:
            pass
        if self.proc.poll() is None:
            self.proc.terminate()
        self.proc = None

    def _read_loop(self) -> None:
        assert self.proc and self.proc.stdout
        for line in self.proc.stdout:
            try:
                message = decode(line)
            except Exception:
                continue
            if message.get("type") == "ready":
                self.hook_healthy = bool(message.get("hook_healthy"))
            elif message.get("type") == "hotkey":
                self.generation = int(message.get("generation") or self.generation)
                if self.on_hotkey:
                    self.on_hotkey(str(message.get("action")))
            elif message.get("type") == "result":
                req = message.get("id")
                if req in self._pending:
                    self._pending[req] = message

    def request(self, payload: dict[str, Any], timeout: float = 10.0) -> dict[str, Any]:
        if not self.proc or not self.proc.stdin:
            raise RuntimeError("Desktop worker is not running")
        with self._lock:
            req = self._next_id
            self._next_id += 1
            self._pending[req] = {}
            payload = dict(payload)
            payload["id"] = req
            self.proc.stdin.write(encode(payload))
            self.proc.stdin.flush()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            result = self._pending.get(req) or {}
            if result:
                self._pending.pop(req, None)
                return result
            time.sleep(0.01)
        self._pending.pop(req, None)
        raise TimeoutError("Desktop worker timed out")

    def heartbeat(self) -> None:
        self.request({"cmd": "heartbeat"}, timeout=1.0)

    def list_displays(self) -> list[DisplayInfo]:
        result = self.request({"cmd": "list_displays"})
        displays = []
        for item in result.get("displays") or []:
            displays.append(DisplayInfo(**item))
        return displays

    def configure(self, **kwargs: Any) -> None:
        self.request({"cmd": "configure", **kwargs})

    def capture(self, preset: str, display_id: str | None = None) -> tuple[bytes, FrameGeometry]:
        payload: dict[str, Any] = {"cmd": "capture", "preset": preset}
        if display_id is not None:
            payload["display_id"] = display_id
        result = self.request(payload, timeout=15)
        if not result.get("ok"):
            raise RuntimeError(result.get("reason") or "Capture failed")
        png = base64.b64decode(result["png_b64"])
        geom = FrameGeometry(**result["geometry"])
        return png, geom

    def execute(self, plan: InputPlan, generation: int, cap_ms: int | None = None) -> dict[str, Any]:
        payload = {
            "cmd": "execute",
            "generation": generation,
            "cap_ms": cap_ms,
            "plan": {
                "source": plan.source,
                "duration_ms": plan.duration_ms,
                "custom": plan.custom,
                "screenshot_only": plan.screenshot_only,
                "wait_only": plan.wait_only,
                "events": [event.__dict__ for event in plan.events],
            },
        }
        timeout = 15 + ((cap_ms or plan.duration_ms or 0) / 1000)
        return self.request(payload, timeout=timeout)

    def bump(self) -> int:
        result = self.request({"cmd": "bump"})
        self.generation = int(result.get("generation") or self.generation + 1)
        return self.generation

    def release(self) -> None:
        self.request({"cmd": "release"})
