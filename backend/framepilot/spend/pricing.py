"""Versioned price table. Completed runs are never repriced."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

RATE_REVISION = "2026-12-22"
NANO = 1_000_000_000
LONG_CONTEXT_THRESHOLD = 272_000

# USD per million tokens, Standard, short context. Stored as nano-dollars per token
# after conversion: rate_usd_per_million * 1000 nano per token? 
# 1 USD / 1e6 tokens = 1000 nano-dollars per token when rate is 1.00.
# nano_per_token = usd_per_million * 1000


@dataclass(frozen=True)
class Rates:
    ordinary: Decimal
    cached: Decimal
    write_30m: Decimal
    write_12h: Decimal
    output: Decimal


STANDARD_SHORT: dict[str, Rates] = {
    "gpt-6-luna": Rates(Decimal("0.10"), Decimal("0.01"), Decimal("0.125"), Decimal("0.25"), Decimal("0.50")),
    "gpt-6.1-terra": Rates(Decimal("1.00"), Decimal("0.05"), Decimal("1.25"), Decimal("2.50"), Decimal("5.00")),
    "gpt-6.2-sol": Rates(Decimal("2.00"), Decimal("0.10"), Decimal("2.50"), Decimal("5.00"), Decimal("10.00")),
}


def _scale(rates: Rates, fast: bool, long_context: bool) -> Rates:
    ordinary = rates.ordinary
    cached = rates.cached
    write_30m = rates.write_30m
    write_12h = rates.write_12h
    output = rates.output
    if long_context:
        ordinary *= 2
        cached *= 2
        write_30m *= 2
        write_12h *= 2
        output *= Decimal("1.5")
    if fast:
        ordinary *= 2
        cached *= 2
        write_30m *= 2
        write_12h *= 2
        output *= 2
    return Rates(ordinary, cached, write_30m, write_12h, output)


def nano_from_usd(amount: Decimal) -> int:
    return int((amount * NANO).to_integral_value(rounding=ROUND_HALF_UP))


def usd_from_nano(nano: int | None) -> str | None:
    if nano is None:
        return None
    value = (Decimal(nano) / Decimal(NANO)).quantize(Decimal("0.00000001"))
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


@dataclass
class UsageBreakdown:
    ordinary: int
    cached: int
    write_30m: int
    write_12h: int
    output: int
    complete: bool
    reason: str | None = None


def parse_usage(usage: dict | None) -> UsageBreakdown:
    if not usage:
        return UsageBreakdown(0, 0, 0, 0, 0, False, "missing usage")
    try:
        input_tokens = int(usage["input_tokens"])
        output_tokens = int(usage["output_tokens"])
        details = usage.get("input_tokens_details") or {}
        cached = int(details.get("cached_tokens") or 0)
        writes = int(details.get("cache_write_tokens") or 0)
        write_details = details.get("cache_write_tokens_details") or {}
        write_30m = write_details.get("ttl_30m_tokens")
        write_12h = write_details.get("ttl_12h_tokens")
        if write_30m is None and write_12h is None:
            write_30m = writes
            write_12h = 0
        else:
            write_30m = int(write_30m or 0)
            write_12h = int(write_12h or 0)
        if write_30m + write_12h != writes and writes:
            return UsageBreakdown(0, 0, 0, 0, output_tokens, False, "inconsistent cache write split")
        ordinary = input_tokens - cached - (write_30m + write_12h)
        if ordinary < 0:
            return UsageBreakdown(0, cached, write_30m, write_12h, output_tokens, False, "inconsistent token counters")
        return UsageBreakdown(ordinary, cached, write_30m, write_12h, output_tokens, True)
    except (KeyError, TypeError, ValueError):
        return UsageBreakdown(0, 0, 0, 0, 0, False, "unreadable usage")


def estimate_nano(
    model: str,
    usage: dict | None,
    *,
    fast: bool,
    input_tokens: int | None = None,
) -> tuple[int | None, bool, UsageBreakdown]:
    parsed = parse_usage(usage)
    if model not in STANDARD_SHORT:
        return None, False, parsed
    if not parsed.complete:
        return None, False, parsed
    total_input = input_tokens if input_tokens is not None else (
        parsed.ordinary + parsed.cached + parsed.write_30m + parsed.write_12h
    )
    rates = _scale(STANDARD_SHORT[model], fast=fast, long_context=total_input > LONG_CONTEXT_THRESHOLD)
    usd = (
        Decimal(parsed.ordinary) * rates.ordinary
        + Decimal(parsed.cached) * rates.cached
        + Decimal(parsed.write_30m) * rates.write_30m
        + Decimal(parsed.write_12h) * rates.write_12h
        + Decimal(parsed.output) * rates.output
    ) / Decimal(1_000_000)
    return nano_from_usd(usd), True, parsed


def cache_hit_percent(cached_sum: int, input_sum: int) -> float | None:
    if input_sum <= 0:
        return None
    return cached_sum / input_sum * 100.0


def net_savings_nano(model: str, usage: dict | None, *, fast: bool) -> int | None:
    estimated, complete, parsed = estimate_nano(model, usage, fast=fast)
    if not complete or estimated is None:
        return None
    total_input = parsed.ordinary + parsed.cached + parsed.write_30m + parsed.write_12h
    rates = _scale(STANDARD_SHORT[model], fast=fast, long_context=total_input > LONG_CONTEXT_THRESHOLD)
    uncached = (Decimal(total_input) * rates.ordinary + Decimal(parsed.output) * rates.output) / Decimal(1_000_000)
    return nano_from_usd(uncached) - estimated
