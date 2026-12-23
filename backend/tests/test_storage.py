from framepilot.storage.paths import safe_under, runs_root
from framepilot.storage.runs import clear_all_runs, create_run, new_run_id
from framepilot.spend.accounting import record_usage


def test_clear_runs_preserves_ledger():
    run_id = new_run_id()
    create_run(run_id)
    record_usage(
        response_id="resp_keep",
        run_id=run_id,
        model="gpt-6.1-terra",
        usage={
            "input_tokens": 10000,
            "output_tokens": 200,
            "input_tokens_details": {
                "cached_tokens": 8000,
                "cache_write_tokens": 1000,
                "cache_write_tokens_details": {"ttl_30m_tokens": 1000, "ttl_12h_tokens": 0},
            },
        },
        served_tier="default",
        requested_tier="default",
    )
    result = clear_all_runs()
    assert result["ok"]
    from framepilot.storage.db import get_db

    row = get_db().execute("SELECT response_id FROM ledger WHERE response_id = 'resp_keep'").fetchone()
    assert row is not None


def test_path_escape_rejected(tmp_path):
    try:
        safe_under(runs_root(), tmp_path / ".." / "outside")
        assert False
    except ValueError:
        pass
