from framepilot.core.limits import effective_ceiling
from framepilot.spend.pricing import estimate_nano, usd_from_nano


def terra_usage():
    return {
        "input_tokens": 10000,
        "output_tokens": 200,
        "input_tokens_details": {
            "cached_tokens": 8000,
            "cache_write_tokens": 1000,
            "cache_write_tokens_details": {"ttl_30m_tokens": 1000, "ttl_12h_tokens": 0},
        },
    }


def test_worked_fixture_standard():
    nano, complete, parsed = estimate_nano("gpt-6.1-terra", terra_usage(), fast=False)
    assert complete
    assert parsed.ordinary == 1000
    assert usd_from_nano(nano) == "0.00365"


def test_worked_fixture_fast():
    nano, complete, _parsed = estimate_nano("gpt-6.1-terra", terra_usage(), fast=True)
    assert complete
    assert usd_from_nano(nano) == "0.0073"


def test_long_context_boundary():
    short = {
        "input_tokens": 272000,
        "output_tokens": 0,
        "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0, "cache_write_tokens_details": {"ttl_30m_tokens": 0, "ttl_12h_tokens": 0}},
    }
    long = dict(short)
    long["input_tokens"] = 272001
    short_nano, _, _ = estimate_nano("gpt-6.1-terra", short, fast=False)
    long_nano, _, _ = estimate_nano("gpt-6.1-terra", long, fast=False)
    assert long_nano > short_nano * 1.9


def test_top_budget_ceiling():
    ceiling, reason = effective_ceiling("gpt-6.1-terra", 1_050_000)
    assert ceiling == 922_000
    assert "reserve" in reason or "maximum" in reason
