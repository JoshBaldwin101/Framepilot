"""Spend ledger independent of deletable run folders."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from framepilot.spend.pricing import RATE_REVISION, cache_hit_percent, estimate_nano, usd_from_nano
from framepilot.storage.db import get_db
from framepilot.storage.frames import utc_now


def record_usage(
    *,
    response_id: str,
    run_id: str | None,
    model: str,
    usage: dict | None,
    served_tier: str | None,
    requested_tier: str | None,
    uncertain: bool = False,
) -> dict[str, Any]:
    db = get_db()
    existing = db.execute("SELECT * FROM ledger WHERE response_id = ?", (response_id,)).fetchone()
    if existing:
        return dict(existing)
    fast = (served_tier or requested_tier) in {"fast", "priority"}
    nano, complete, parsed = estimate_nano(model, usage, fast=fast)
    details = (usage or {}).get("input_tokens_details") or {}
    write_details = details.get("cache_write_tokens_details") or {}
    db.execute(
        """
        INSERT INTO ledger(
            response_id, run_id, utc, model, served_tier, requested_tier,
            input_tokens, output_tokens, cached_tokens, cache_write_tokens,
            write_30m, write_12h, rate_revision, estimated_nano, complete, uncertain
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            response_id,
            run_id,
            utc_now(),
            model,
            served_tier,
            requested_tier,
            (usage or {}).get("input_tokens"),
            (usage or {}).get("output_tokens"),
            details.get("cached_tokens"),
            details.get("cache_write_tokens"),
            write_details.get("ttl_30m_tokens", parsed.write_30m),
            write_details.get("ttl_12h_tokens", parsed.write_12h),
            RATE_REVISION,
            nano,
            1 if complete and not uncertain else 0,
            1 if uncertain else 0,
        ),
    )
    if run_id and nano is not None:
        db.execute(
            "UPDATE runs SET cost_nano = cost_nano + ?, cost_complete = CASE WHEN ? = 1 THEN cost_complete ELSE 0 END WHERE id = ?",
            (nano, 1 if complete else 0, run_id),
        )
    elif run_id:
        db.execute("UPDATE runs SET cost_complete = 0 WHERE id = ?", (run_id,))
    return {"response_id": response_id, "estimated_nano": nano, "complete": complete}


def record_uncertain(run_id: str | None, model: str, requested_tier: str | None) -> None:
    fake_id = f"uncertain-{utc_now()}"
    record_usage(
        response_id=fake_id,
        run_id=run_id,
        model=model,
        usage=None,
        served_tier=None,
        requested_tier=requested_tier,
        uncertain=True,
    )


def _sum_between(start_utc: str | None, end_utc: str | None, run_id: str | None = None) -> dict[str, Any]:
    db = get_db()
    clauses = ["1=1"]
    args: list[Any] = []
    if run_id:
        clauses.append("run_id = ?")
        args.append(run_id)
    if start_utc:
        clauses.append("utc >= ?")
        args.append(start_utc)
    if end_utc:
        clauses.append("utc < ?")
        args.append(end_utc)
    where = " AND ".join(clauses)
    row = db.execute(
        f"""
        SELECT
            COALESCE(SUM(estimated_nano), 0) AS nano,
            COALESCE(SUM(input_tokens), 0) AS input_tokens,
            COALESCE(SUM(output_tokens), 0) AS output_tokens,
            COALESCE(SUM(cached_tokens), 0) AS cached_tokens,
            COALESCE(SUM(cache_write_tokens), 0) AS writes,
            SUM(CASE WHEN complete = 0 THEN 1 ELSE 0 END) AS incomplete
        FROM ledger WHERE {where}
        """,
        args,
    ).fetchone()
    models = db.execute(
        f"SELECT model, COALESCE(SUM(estimated_nano), 0) AS nano FROM ledger WHERE {where} GROUP BY model",
        args,
    ).fetchall()
    return {
        "usd": usd_from_nano(int(row["nano"])),
        "nano": int(row["nano"]),
        "input_tokens": int(row["input_tokens"]),
        "output_tokens": int(row["output_tokens"]),
        "cached_tokens": int(row["cached_tokens"]),
        "writes": int(row["writes"]),
        "incomplete": int(row["incomplete"] or 0) > 0,
        "cache_hit_percent": cache_hit_percent(int(row["cached_tokens"]), int(row["input_tokens"])),
        "models": [{"model": m["model"], "usd": usd_from_nano(int(m["nano"]))} for m in models],
    }


def breakdown(run_id: str | None) -> dict[str, Any]:
    local = datetime.now().astimezone()
    start_today = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()
    start_month = local.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()
    return {
        "run": _sum_between(None, None, run_id) if run_id else None,
        "today": _sum_between(start_today, None),
        "month": _sum_between(start_month, None),
        "lifetime": _sum_between(None, None),
        "rate_revision": RATE_REVISION,
    }


def run_cache_stats(run_id: str) -> dict[str, Any]:
    data = _sum_between(None, None, run_id)
    return {
        "cache_hit_percent": data["cache_hit_percent"],
        "input_tokens": data["input_tokens"],
        "cached_tokens": data["cached_tokens"],
    }
