"""Run index, history clearing, and startup recovery."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from framepilot.storage.db import get_db
from framepilot.storage.frames import utc_now
from framepilot.storage.paths import run_dir, runs_root, safe_under


def new_run_id() -> str:
    return uuid.uuid4().hex


def create_run(run_id: str) -> None:
    folder = run_dir(run_id)
    folder.mkdir(parents=True, exist_ok=True)
    db = get_db()
    db.execute(
        "INSERT INTO runs(id, state, started_utc, folder) VALUES (?, ?, ?, ?)",
        (run_id, "countdown", utc_now(), str(folder)),
    )


def update_run(run_id: str, **fields) -> None:
    if not fields:
        return
    assignments = ", ".join(f"{key} = ?" for key in fields)
    values = list(fields.values()) + [run_id]
    get_db().execute(f"UPDATE runs SET {assignments} WHERE id = ?", values)


def list_runs() -> list[dict]:
    rows = get_db().execute("SELECT * FROM runs ORDER BY started_utc DESC").fetchall()
    return [dict(row) for row in rows]


def get_run(run_id: str) -> dict | None:
    row = get_db().execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    return dict(row) if row else None


def mark_unfinished_interrupted() -> None:
    get_db().execute(
        """
        UPDATE runs
        SET state = 'interrupted', ended_utc = ?, terminal_reason = 'backend exit'
        WHERE state NOT IN ('stopped', 'interrupted')
        """,
        (utc_now(),),
    )


def reconcile_missing_folders() -> None:
    db = get_db()
    for row in db.execute("SELECT id, folder FROM runs").fetchall():
        if not Path(row["folder"]).exists():
            db.execute("UPDATE runs SET terminal_reason = COALESCE(terminal_reason, 'folder missing') WHERE id = ?", (row["id"],))


def clear_all_runs() -> dict:
    root = runs_root()
    failures: list[str] = []
    db = get_db()
    for row in db.execute("SELECT id, folder FROM runs").fetchall():
        folder = Path(row["folder"])
        try:
            safe_under(root, folder)
            if folder.exists():
                shutil.rmtree(folder)
        except Exception as exc:
            failures.append(f"{row['id']}: {exc}")
    db.execute("DELETE FROM executions")
    db.execute("DELETE FROM decisions")
    db.execute("DELETE FROM frames")
    db.execute("DELETE FROM replay_items")
    db.execute("DELETE FROM segments")
    db.execute("DELETE FROM revisions")
    db.execute("DELETE FROM events")
    db.execute("DELETE FROM runs")
    return {"ok": not failures, "failures": failures}
