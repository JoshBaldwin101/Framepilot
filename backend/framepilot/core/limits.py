"""Context ceiling and local run limits."""

from __future__ import annotations

from framepilot.provider.registry import get_model

OUTPUT_RESERVE = 128_000
WINDOW = 1_050_000


def effective_ceiling(model: str, budget: int) -> tuple[int, str]:
    info = get_model(model)
    ceiling = budget
    reason = "selected budget"
    window_cap = info.window - OUTPUT_RESERVE
    if window_cap < ceiling:
        ceiling = window_cap
        reason = "context window less output reserve"
    if info.max_input is not None and info.max_input < ceiling:
        ceiling = info.max_input
        reason = "model input maximum"
    return ceiling, reason


def would_exceed(projected: int, ceiling: int) -> bool:
    return projected > ceiling
