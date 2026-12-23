"""Persistent console layout: sidebar width, panel sizes, text box heights, and details tab."""

from __future__ import annotations

import json
from typing import Any

from framepilot.storage.db import get_db

DETAILS_TEXT_SIZES = (12, 14, 16, 18, 20, 24)
DETAILS_TABS = ("tool", "response", "errors")

DEFAULTS: dict[str, Any] = {
    "sidebar_width": 256,
    "bottom_extra": 0,
    "details_text_size": 14,
    "system_prompt_height": None,
    "initial_user_message_height": None,
    "details_tab": "tool",
}

SIDEBAR_MIN_WIDTH = 200
SIDEBAR_MAX_WIDTH = 800
BOTTOM_EXTRA_MAX = 4000
TEXTAREA_MIN_HEIGHT = 48
TEXTAREA_MAX_HEIGHT = 800


def _as_int(value: Any, default: int) -> int:
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        return default
    return number


def _optional_height(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        return None
    return min(TEXTAREA_MAX_HEIGHT, max(TEXTAREA_MIN_HEIGHT, number))


def _details_tab(value: Any) -> str:
    if isinstance(value, str) and value in DETAILS_TABS:
        return value
    return DEFAULTS["details_tab"]


def normalize_layout(data: dict[str, Any] | None) -> dict[str, Any]:
    raw = data or {}
    sidebar = _as_int(raw.get("sidebar_width"), DEFAULTS["sidebar_width"])
    bottom = _as_int(raw.get("bottom_extra"), DEFAULTS["bottom_extra"])
    text_size = _as_int(raw.get("details_text_size"), DEFAULTS["details_text_size"])
    if text_size not in DETAILS_TEXT_SIZES:
        text_size = min(DETAILS_TEXT_SIZES, key=lambda option: abs(option - text_size))
    return {
        "sidebar_width": min(SIDEBAR_MAX_WIDTH, max(SIDEBAR_MIN_WIDTH, sidebar)),
        "bottom_extra": min(BOTTOM_EXTRA_MAX, max(0, bottom)),
        "details_text_size": text_size,
        "system_prompt_height": _optional_height(raw.get("system_prompt_height")),
        "initial_user_message_height": _optional_height(raw.get("initial_user_message_height")),
        "details_tab": _details_tab(raw.get("details_tab")),
    }


def load_ui_layout() -> dict[str, Any]:
    row = get_db().execute("SELECT value FROM ui_layout WHERE id = 1").fetchone()
    if not row:
        return {"saved": False, **DEFAULTS}
    try:
        parsed = json.loads(row["value"])
    except json.JSONDecodeError:
        return {"saved": False, **DEFAULTS}
    if not isinstance(parsed, dict):
        return {"saved": False, **DEFAULTS}
    return {"saved": True, **normalize_layout(parsed)}


def save_ui_layout(data: dict[str, Any]) -> dict[str, Any]:
    layout = normalize_layout(data)
    db = get_db()
    db.execute(
        "INSERT INTO ui_layout(id, value) VALUES(1, ?) ON CONFLICT(id) DO UPDATE SET value=excluded.value",
        (json.dumps(layout),),
    )
    return {"saved": True, **layout}
