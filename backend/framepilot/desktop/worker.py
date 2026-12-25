"""Desktop worker process. Owns capture, injection, and the emergency hook."""

from __future__ import annotations

import sys
import threading
import time

from framepilot.desktop.geometry import FrameGeometry
from framepilot.desktop.plans import InputPlan, PlanEvent
from framepilot.desktop.protocol import decode, encode
from framepilot.desktop.windows_desktop import WindowsDesktop


def _plan_from_dict(data: dict) -> InputPlan:
    events = [PlanEvent(**event) for event in data.get("events") or []]
    return InputPlan(
        source=data.get("source") or "plan",
        events=events,
        duration_ms=int(data.get("duration_ms") or 0),
        custom=bool(data.get("custom")),
        screenshot_only=bool(data.get("screenshot_only")),
        wait_only=bool(data.get("wait_only")),
    )


def main() -> None:
    desktop = WindowsDesktop()
    out_lock = threading.Lock()

    def emit(message: dict) -> None:
        with out_lock:
            sys.stdout.write(encode(message))
            sys.stdout.flush()

    def on_toggle() -> None:
        emit({"type": "hotkey", "action": "toggle", "generation": desktop.generation})

    def on_pause() -> None:
        emit({"type": "hotkey", "action": "pause", "generation": desktop.generation})

    desktop.set_callbacks(on_toggle, on_pause)
    try:
        desktop.start()
        emit({"type": "ready", "hook_healthy": desktop.hook.healthy})
    except Exception as exc:
        emit({"type": "error", "message": str(exc)})
        return

    last_heartbeat = time.monotonic()
    stop = threading.Event()

    def watchdog() -> None:
        while not stop.wait(0.5):
            if time.monotonic() - last_heartbeat > 3.0:
                desktop.injector.release_owned()
                emit({"type": "watchdog", "reason": "lost heartbeat"})

    threading.Thread(target=watchdog, name="framepilot-watchdog", daemon=True).start()

    for line in sys.stdin:
        last_heartbeat = time.monotonic()
        try:
            message = decode(line)
        except Exception:
            emit({"type": "error", "message": "invalid worker message"})
            continue
        cmd = message.get("cmd")
        req = message.get("id")
        try:
            if cmd == "heartbeat":
                emit({"type": "result", "id": req, "ok": True})
            elif cmd == "list_displays":
                emit({"type": "result", "id": req, "ok": True, "displays": [d.to_dict() for d in desktop.list_displays()]})
            elif cmd == "configure":
                desktop.display_id = message.get("display_id")
                desktop.console_marker = message.get("console_marker")
                emit({"type": "result", "id": req, "ok": True})
            elif cmd == "capture":
                png, geom = desktop.capture(message.get("preset") or "1080p", message.get("display_id"))
                emit(
                    {
                        "type": "result",
                        "id": req,
                        "ok": True,
                        "png_b64": __import__("base64").b64encode(png).decode("ascii"),
                        "geometry": geom.__dict__,
                    }
                )
            elif cmd == "execute":
                plan = _plan_from_dict(message["plan"])
                result = desktop.execute(plan, int(message["generation"]), message.get("cap_ms"))
                emit({"type": "result", "id": req, **result})
            elif cmd == "release":
                desktop.release_owned()
                emit({"type": "result", "id": req, "ok": True})
            elif cmd == "bump":
                generation = desktop.bump_generation()
                emit({"type": "result", "id": req, "ok": True, "generation": generation})
            elif cmd == "probe":
                emit({"type": "result", "id": req, "ok": desktop.hook.probe(), "healthy": desktop.hook.healthy})
            elif cmd == "shutdown":
                emit({"type": "result", "id": req, "ok": True})
                break
            else:
                emit({"type": "result", "id": req, "ok": False, "reason": "unknown command"})
        except Exception as exc:
            emit({"type": "result", "id": req, "ok": False, "reason": str(exc)})

    stop.set()
    desktop.stop()


if __name__ == "__main__":
    main()
