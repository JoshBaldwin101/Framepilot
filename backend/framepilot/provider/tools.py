"""Native computer tool and five strict local function schemas."""

from __future__ import annotations

from typing import Any

HOLD_KEYS = {
    "type": "function",
    "name": "hold_keys",
    "description": "Press a nonempty key chord, hold it for duration_ms, then release in reverse order.",
    "strict": True,
    "parameters": {
        "type": "object",
        "additionalProperties": False,
        "required": ["keys", "duration_ms"],
        "properties": {
            "keys": {"type": "array", "items": {"type": "string"}, "minItems": 1},
            "duration_ms": {"type": "integer", "minimum": 1},
        },
    },
}

HOLD_MOUSE = {
    "type": "function",
    "name": "hold_mouse",
    "description": "Hold a mouse button at the current cursor or captured game target, then release.",
    "strict": True,
    "parameters": {
        "type": "object",
        "additionalProperties": False,
        "required": ["button", "duration_ms"],
        "properties": {
            "button": {"type": "string", "enum": ["left", "right", "middle"]},
            "duration_ms": {"type": "integer", "minimum": 1},
        },
    },
}

MOVE_RELATIVE = {
    "type": "function",
    "name": "move_mouse_relative",
    "description": "One signed Windows relative mouse motion. Positive dx is right; positive dy is down. Not screenshot-scaled.",
    "strict": True,
    "parameters": {
        "type": "object",
        "additionalProperties": False,
        "required": ["dx", "dy"],
        "properties": {
            "dx": {"type": "integer"},
            "dy": {"type": "integer"},
        },
    },
}

INPUT_SEQUENCE = {
    "type": "function",
    "name": "input_sequence",
    "description": "Execute an ordered input timeline against one monotonic clock so holds can overlap.",
    "strict": True,
    "parameters": {
        "type": "object",
        "additionalProperties": False,
        "required": ["events"],
        "properties": {
            "events": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    # Strict schemas require every property in `required`. Unused
                    # event fields are sent as null and ignored by local validation.
                    "required": ["at_ms", "type", "key", "button", "dx", "dy"],
                    "properties": {
                        "at_ms": {"type": "integer", "minimum": 0},
                        "type": {
                            "type": "string",
                            "enum": ["key_down", "key_up", "mouse_down", "mouse_up", "move_relative"],
                        },
                        "key": {"type": ["string", "null"]},
                        "button": {"type": ["string", "null"], "enum": ["left", "right", "middle", None]},
                        "dx": {"type": ["integer", "null"]},
                        "dy": {"type": ["integer", "null"]},
                    },
                },
            }
        },
    },
}

WAIT = {
    "type": "function",
    "name": "wait",
    "description": "Idle for duration_ms without injecting input. Queue with other actions in the same turn; calls run in order, then a screenshot is taken.",
    "strict": True,
    "parameters": {
        "type": "object",
        "additionalProperties": False,
        "required": ["duration_ms"],
        "properties": {
            "duration_ms": {"type": "integer", "minimum": 1},
        },
    },
}

TOOLS: list[dict[str, Any]] = [
    {"type": "computer"},
    HOLD_KEYS,
    HOLD_MOUSE,
    MOVE_RELATIVE,
    INPUT_SEQUENCE,
    WAIT,
]
