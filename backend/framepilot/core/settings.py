"""Persistent local preferences and applied conversation settings."""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from typing import Any

from framepilot.storage.db import get_db

CAPTURE_PRESETS = ("360p", "480p", "540p", "720p", "900p", "1080p", "1440p", "native")
CONTEXT_BUDGETS = (32_000, 64_000, 128_000, 272_000, 512_000, 1_050_000)
MODELS = ("gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol")
EFFORTS = ("none", "low", "medium", "high", "xhigh", "max")

DEFAULTS: dict[str, Any] = {
    "display_id": None,
    "capture": "1080p",
    "model": "gpt-6.1-terra",
    "effort": "low",
    "fast_mode": False,
    "context_budget": 272_000,
    "max_usd": None,
    "max_turns": None,
    "system_prompt": "",
    "initial_user_message": "",
    "start_countdown_seconds": 3,
    "max_input_duration_seconds": 10,
    "screenshot_delay_ms": 1000,
}


@dataclass
class Preferences:
    display_id: str | None = None
    capture: str = "1080p"
    model: str = "gpt-6.1-terra"
    effort: str = "low"
    fast_mode: bool = False
    context_budget: int = 272_000
    max_usd: float | None = None
    max_turns: int | None = None
    system_prompt: str = ""
    initial_user_message: str = ""
    start_countdown_seconds: int = 3
    max_input_duration_seconds: float = 10
    screenshot_delay_ms: int = 1000

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _load_raw() -> dict[str, Any]:
    db = get_db()
    rows = db.execute("SELECT key, value FROM preferences").fetchall()
    data = deepcopy(DEFAULTS)
    for row in rows:
        data[row["key"]] = json.loads(row["value"])
    return data


def _coerce_screenshot_delay_ms(value: Any) -> Any:
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return value


def _preferences_kwargs(data: dict[str, Any]) -> dict[str, Any]:
    values = {k: data.get(k, DEFAULTS[k]) for k in DEFAULTS}
    values["screenshot_delay_ms"] = _coerce_screenshot_delay_ms(values["screenshot_delay_ms"])
    return values


def load_preferences() -> Preferences:
    data = _load_raw()
    return Preferences(**_preferences_kwargs(data))


def preferences_from_mapping(data: dict[str, Any], *, base: Preferences | None = None) -> Preferences:
    merged = (base or Preferences()).to_dict()
    for key in DEFAULTS:
        if key in data:
            merged[key] = data[key]
    return Preferences(**_preferences_kwargs(merged))


def reset_preferences() -> Preferences:
    return save_preferences(Preferences())


def save_preferences(prefs: Preferences) -> Preferences:
    validate_preferences(prefs)
    db = get_db()
    db.execute("BEGIN")
    try:
        for key, value in prefs.to_dict().items():
            db.execute(
                "INSERT INTO preferences(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value)),
            )
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise
    return prefs


def validate_preferences(prefs: Preferences) -> None:
    if prefs.capture not in CAPTURE_PRESETS:
        raise ValueError("Unknown capture preset")
    if prefs.model not in MODELS:
        raise ValueError("Unknown model")
    if prefs.effort not in EFFORTS:
        raise ValueError("Unknown reasoning effort")
    if prefs.model == "gpt-6.2-sol" and prefs.effort == "none":
        raise ValueError("GPT-6.2 Sol does not allow reasoning effort none")
    if prefs.context_budget not in CONTEXT_BUDGETS:
        raise ValueError("Unknown context budget")
    if prefs.start_countdown_seconds < 0 or prefs.start_countdown_seconds > 30:
        raise ValueError("Start countdown must be between 0 and 30 seconds")
    if not (prefs.max_input_duration_seconds > 0) or prefs.max_input_duration_seconds > 120:
        raise ValueError("Maximum Input Duration must be a positive number of seconds up to 120")
    if isinstance(prefs.screenshot_delay_ms, bool) or not isinstance(prefs.screenshot_delay_ms, int):
        raise ValueError("Screenshot delay must be a whole number of milliseconds")
    if prefs.screenshot_delay_ms < 0 or prefs.screenshot_delay_ms > 30_000:
        raise ValueError("Screenshot delay must be between 0 and 30000 milliseconds")
    if prefs.max_usd is not None and prefs.max_usd <= 0:
        raise ValueError("Maximum USD must be positive when set")
    if prefs.max_turns is not None and prefs.max_turns <= 0:
        raise ValueError("Maximum turns must be positive when set")


def allowed_efforts(model: str) -> tuple[str, ...]:
    if model == "gpt-6.2-sol":
        return ("low", "medium", "high", "xhigh", "max")
    return EFFORTS
