"""Build a stable Responses request. Prefix content never includes changing values."""

from __future__ import annotations

import base64
from typing import Any

from framepilot.provider.instructions import FIXED_INSTRUCTIONS
from framepilot.provider.registry import get_model, validate_model_effort
from framepilot.provider.tools import TOOLS


def image_data_url(png_bytes: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii")


def input_image(png_bytes: bytes) -> dict[str, Any]:
    return {"type": "input_image", "image_url": image_data_url(png_bytes), "detail": "original"}


def initial_items(
    system_prompt: str,
    initial_message: str,
    first_frame_png: bytes,
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = [
        {"role": "developer", "content": FIXED_INSTRUCTIONS},
    ]
    if system_prompt.strip():
        items.append({"role": "system", "content": system_prompt})
    items.append(
        {
            "role": "user",
            "content": [
                {"type": "input_text", "text": initial_message},
                input_image(first_frame_png),
            ],
        }
    )
    return items


def _without_none(value: dict[str, Any]) -> dict[str, Any]:
    return {key: nested for key, nested in value.items() if nested is not None}


def sanitize_input_item(item: dict[str, Any]) -> dict[str, Any]:
    """Keep replayed computer calls valid: exactly one of action or actions."""
    if not isinstance(item, dict) or item.get("type") != "computer_call":
        return item
    cleaned = _without_none(item)
    actions = cleaned.get("actions")
    action = cleaned.get("action")
    has_actions = isinstance(actions, list) and bool(actions)
    has_action = isinstance(action, dict)
    if has_actions:
        cleaned.pop("action", None)
        cleaned["actions"] = [_without_none(entry) if isinstance(entry, dict) else entry for entry in actions]
    elif has_action:
        cleaned.pop("actions", None)
        cleaned["action"] = _without_none(action)
    else:
        cleaned.pop("action", None)
        cleaned.pop("actions", None)
    return cleaned


def build_request(
    *,
    model: str,
    effort: str,
    fast: bool,
    items: list[dict[str, Any]],
    configuration_updates: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    validate_model_effort(model, effort)
    info = get_model(model)
    reasoning: dict[str, Any] = {"effort": effort, "summary": "auto"}
    if info.supports_all_turns:
        reasoning["context"] = "all_turns"
    request: dict[str, Any] = {
        "model": model,
        "input": [sanitize_input_item(item) for item in list(items) + list(configuration_updates or [])],
        "tools": TOOLS,
        "reasoning": reasoning,
        "service_tier": "fast" if fast else "default",
        "store": False,
        "truncation": "disabled",
    }
    if info.supports_image_compression:
        request["image"] = {"context_compression": "disabled"}
    return request


def prefix_signature(request: dict[str, Any], history_len: int) -> dict[str, Any]:
    """Canonical static settings used by cache-integrity tests."""
    return {
        "model": request["model"],
        "tools": request["tools"],
        "reasoning": request["reasoning"],
        "service_tier": request["service_tier"],
        "store": request["store"],
        "truncation": request["truncation"],
        "image": request.get("image"),
        "prefix": request["input"][:history_len],
    }
