"""Validated input plans for native actions and local functions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from framepilot.desktop.geometry import FrameGeometry, map_point
from framepilot.desktop.keys import normalize_chord, normalize_key

BUTTONS = {"left", "right", "middle"}
NATIVE_TYPES = {
    "click",
    "double_click",
    "drag",
    "move",
    "scroll",
    "keypress",
    "type",
    "wait",
    "screenshot",
}
CUSTOM_FUNCTIONS = {"hold_keys", "hold_mouse", "move_mouse_relative", "input_sequence", "wait"}
TAP_MS = 60
WAIT_MS = 2000
SCROLL_UNIT = 100


@dataclass
class PlanEvent:
    at_ms: int
    kind: str
    key: str | None = None
    button: str | None = None
    x: int | None = None
    y: int | None = None
    dx: int | None = None
    dy: int | None = None
    text: str | None = None
    scroll_x: int | None = None
    scroll_y: int | None = None


@dataclass
class InputPlan:
    source: str
    events: list[PlanEvent] = field(default_factory=list)
    duration_ms: int = 0
    custom: bool = False
    screenshot_only: bool = False
    wait_only: bool = False


class PlanError(ValueError):
    pass


def _require_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise PlanError(f"{name} must be an integer")
    return value


def _require_key(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PlanError("key is required")
    return normalize_key(value)


def _button(value: Any) -> str:
    if value not in BUTTONS:
        raise PlanError("Mouse button must be left, right, or middle")
    return str(value)


def native_plan(action: dict[str, Any], geom: FrameGeometry) -> InputPlan:
    kind = action.get("type")
    if kind not in NATIVE_TYPES:
        raise PlanError(f"Unsupported native action: {kind}")
    keys = action.get("keys") or []
    modifiers = normalize_chord(keys) if keys else []

    def hold_modifiers(start: int) -> list[PlanEvent]:
        events = [PlanEvent(start, "key_down", key=k) for k in modifiers]
        return events

    def release_modifiers(end: int) -> list[PlanEvent]:
        return [PlanEvent(end, "key_up", key=k) for k in reversed(modifiers)]

    if kind == "screenshot":
        return InputPlan(source="native", screenshot_only=True)
    if kind == "wait":
        return InputPlan(source="native", wait_only=True, duration_ms=WAIT_MS, events=[PlanEvent(WAIT_MS, "wait")])
    if kind == "type":
        text = action.get("text")
        if not isinstance(text, str) or text == "":
            raise PlanError("type requires nonempty text")
        return InputPlan(source="native", events=[PlanEvent(0, "type", text=text)], duration_ms=TAP_MS)
    if kind == "keypress":
        chord = normalize_chord(list(action.get("keys") or []))
        events = [PlanEvent(0, "key_down", key=k) for k in chord]
        events += [PlanEvent(TAP_MS, "key_up", key=k) for k in reversed(chord)]
        return InputPlan(source="native", events=events, duration_ms=TAP_MS)
    if kind in {"click", "double_click", "move", "scroll"}:
        x = _require_int(action.get("x"), "x")
        y = _require_int(action.get("y"), "y")
        px, py = map_point(x, y, geom)
        events = hold_modifiers(0)
        events.append(PlanEvent(0, "move_abs", x=px, y=py))
        if kind == "click":
            button = _button(action.get("button") or "left")
            events += [PlanEvent(0, "mouse_down", button=button), PlanEvent(TAP_MS, "mouse_up", button=button)]
            events += release_modifiers(TAP_MS)
            return InputPlan(source="native", events=events, duration_ms=TAP_MS)
        if kind == "double_click":
            button = _button(action.get("button") or "left")
            events += [
                PlanEvent(0, "mouse_down", button=button),
                PlanEvent(TAP_MS, "mouse_up", button=button),
                PlanEvent(TAP_MS + 40, "mouse_down", button=button),
                PlanEvent(TAP_MS * 2 + 40, "mouse_up", button=button),
            ]
            events += release_modifiers(TAP_MS * 2 + 40)
            return InputPlan(source="native", events=events, duration_ms=TAP_MS * 2 + 40)
        if kind == "move":
            events += release_modifiers(0)
            return InputPlan(source="native", events=events, duration_ms=0)
        scroll_x = _require_int(action.get("scroll_x") or 0, "scroll_x")
        scroll_y = _require_int(action.get("scroll_y") or 0, "scroll_y")
        events.append(PlanEvent(0, "scroll", x=px, y=py, scroll_x=scroll_x, scroll_y=scroll_y))
        events += release_modifiers(0)
        return InputPlan(source="native", events=events, duration_ms=0)
    if kind == "drag":
        path = action.get("path") or []
        if not isinstance(path, list) or len(path) < 2:
            raise PlanError("drag requires at least two path points")
        mapped: list[tuple[int, int]] = []
        for point in path:
            if not isinstance(point, dict):
                raise PlanError("drag path points must be objects")
            mapped.append(map_point(_require_int(point.get("x"), "x"), _require_int(point.get("y"), "y"), geom))
        button = _button(action.get("button") or "left")
        events = hold_modifiers(0)
        events.append(PlanEvent(0, "move_abs", x=mapped[0][0], y=mapped[0][1]))
        events.append(PlanEvent(0, "mouse_down", button=button))
        step = 16
        t = step
        for px, py in mapped[1:]:
            events.append(PlanEvent(t, "move_abs", x=px, y=py))
            t += step
        events.append(PlanEvent(t, "mouse_up", button=button))
        events += release_modifiers(t)
        return InputPlan(source="native", events=events, duration_ms=t)
    raise PlanError(f"Unsupported native action: {kind}")


def custom_plan(name: str, arguments: dict[str, Any]) -> InputPlan:
    if name not in CUSTOM_FUNCTIONS:
        raise PlanError(f"Unknown function: {name}")
    if name == "hold_keys":
        keys = arguments.get("keys")
        duration = _require_int(arguments.get("duration_ms"), "duration_ms")
        if duration <= 0:
            raise PlanError("duration_ms must be positive")
        if not isinstance(keys, list):
            raise PlanError("keys must be an array")
        chord = normalize_chord(keys)
        events = [PlanEvent(0, "key_down", key=k) for k in chord]
        events += [PlanEvent(duration, "key_up", key=k) for k in reversed(chord)]
        return InputPlan(source=name, events=events, duration_ms=duration, custom=True)
    if name == "hold_mouse":
        button = _button(arguments.get("button"))
        duration = _require_int(arguments.get("duration_ms"), "duration_ms")
        if duration <= 0:
            raise PlanError("duration_ms must be positive")
        events = [PlanEvent(0, "mouse_down", button=button), PlanEvent(duration, "mouse_up", button=button)]
        return InputPlan(source=name, events=events, duration_ms=duration, custom=True)
    if name == "move_mouse_relative":
        dx = _require_int(arguments.get("dx"), "dx")
        dy = _require_int(arguments.get("dy"), "dy")
        return InputPlan(
            source=name,
            events=[PlanEvent(0, "move_rel", dx=dx, dy=dy)],
            duration_ms=0,
            custom=True,
        )
    if name == "wait":
        duration = _require_int(arguments.get("duration_ms"), "duration_ms")
        if duration <= 0:
            raise PlanError("duration_ms must be positive")
        return InputPlan(
            source=name,
            events=[PlanEvent(duration, "wait")],
            duration_ms=duration,
            custom=True,
            wait_only=True,
        )
    events_raw = arguments.get("events")
    if not isinstance(events_raw, list) or not events_raw:
        raise PlanError("input_sequence requires a nonempty events array")
    events: list[PlanEvent] = []
    last = -1
    held_keys: set[str] = set()
    held_buttons: set[str] = set()
    for item in events_raw:
        if not isinstance(item, dict):
            raise PlanError("sequence events must be objects")
        at_ms = _require_int(item.get("at_ms"), "at_ms")
        if at_ms < 0:
            raise PlanError("at_ms must be >= 0")
        if at_ms < last:
            raise PlanError("sequence offsets must be nondecreasing")
        last = at_ms
        kind = item.get("type")
        if kind == "key_down":
            key = _require_key(item.get("key"))
            normalize_chord([key])
            if key in held_keys:
                raise PlanError("duplicate key down")
            held_keys.add(key)
            events.append(PlanEvent(at_ms, "key_down", key=key))
        elif kind == "key_up":
            key = _require_key(item.get("key"))
            if key not in held_keys:
                raise PlanError("unmatched key release")
            held_keys.remove(key)
            events.append(PlanEvent(at_ms, "key_up", key=key))
        elif kind == "mouse_down":
            button = _button(item.get("button"))
            if button in held_buttons:
                raise PlanError("duplicate mouse down")
            held_buttons.add(button)
            events.append(PlanEvent(at_ms, "mouse_down", button=button))
        elif kind == "mouse_up":
            button = _button(item.get("button"))
            if button not in held_buttons:
                raise PlanError("unmatched mouse release")
            held_buttons.remove(button)
            events.append(PlanEvent(at_ms, "mouse_up", button=button))
        elif kind == "move_relative":
            events.append(
                PlanEvent(at_ms, "move_rel", dx=_require_int(item.get("dx"), "dx"), dy=_require_int(item.get("dy"), "dy"))
            )
        else:
            raise PlanError(f"Unsupported sequence event: {kind}")
    if held_keys or held_buttons:
        raise PlanError("sequence ends with keys or buttons still held")
    duration = events[-1].at_ms if events else 0
    return InputPlan(source=name, events=events, duration_ms=duration, custom=True)


def apply_duration_cap(plan: InputPlan, cap_ms: int) -> tuple[InputPlan, bool]:
    if not plan.custom or plan.duration_ms <= cap_ms:
        return plan, False
    kept = [event for event in plan.events if event.at_ms <= cap_ms]
    # Release anything still held at the cutoff.
    held_keys: list[str] = []
    held_buttons: list[str] = []
    for event in kept:
        if event.kind == "key_down" and event.key:
            held_keys.append(event.key)
        elif event.kind == "key_up" and event.key in held_keys:
            held_keys.remove(event.key)
        elif event.kind == "mouse_down" and event.button:
            held_buttons.append(event.button)
        elif event.kind == "mouse_up" and event.button in held_buttons:
            held_buttons.remove(event.button)
    for button in reversed(held_buttons):
        kept.append(PlanEvent(cap_ms, "mouse_up", button=button))
    for key in reversed(held_keys):
        kept.append(PlanEvent(cap_ms, "key_up", key=key))
    return InputPlan(
        source=plan.source,
        events=kept,
        duration_ms=cap_ms,
        custom=True,
        screenshot_only=plan.screenshot_only,
        wait_only=plan.wait_only,
    ), True
