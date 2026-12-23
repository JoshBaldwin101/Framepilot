"""SQLite schema and connection helpers."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from framepilot.storage.paths import database_path, ensure_data_root

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS preferences (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ui_layout (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    state TEXT NOT NULL,
    started_utc TEXT,
    ended_utc TEXT,
    elapsed_ms INTEGER NOT NULL DEFAULT 0,
    terminal_reason TEXT,
    folder TEXT NOT NULL,
    turn_count INTEGER NOT NULL DEFAULT 0,
    cost_nano INTEGER NOT NULL DEFAULT 0,
    cost_complete INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS segments (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    index_in_run INTEGER NOT NULL,
    started_utc TEXT NOT NULL,
    reset_marker INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (run_id) REFERENCES runs(id)
);

CREATE TABLE IF NOT EXISTS revisions (
    id TEXT PRIMARY KEY,
    run_id TEXT,
    segment_id TEXT,
    applied_system_prompt TEXT NOT NULL,
    applied_initial_message TEXT NOT NULL,
    model TEXT NOT NULL,
    effort TEXT NOT NULL,
    fast INTEGER NOT NULL,
    capture TEXT NOT NULL,
    context_budget INTEGER NOT NULL,
    created_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS frames (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    file_path TEXT NOT NULL,
    thumb_path TEXT,
    captured_utc TEXT NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    display_id TEXT NOT NULL,
    origin_l INTEGER NOT NULL,
    origin_t INTEGER NOT NULL,
    physical_w INTEGER NOT NULL,
    physical_h INTEGER NOT NULL,
    geometry_revision TEXT NOT NULL,
    detail TEXT NOT NULL,
    encoding TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    UNIQUE (run_id, sequence)
);

CREATE TABLE IF NOT EXISTS decisions (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    segment_id TEXT NOT NULL,
    turn INTEGER NOT NULL,
    source_frame_id TEXT,
    provider_response_id TEXT,
    visible_message TEXT,
    ordered_calls_json TEXT,
    status TEXT NOT NULL,
    latency_ms INTEGER,
    created_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS executions (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    turn INTEGER NOT NULL,
    call_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL,
    requested_json TEXT NOT NULL,
    mapped_json TEXT,
    started_utc TEXT,
    ended_utc TEXT,
    result_json TEXT,
    truncated INTEGER NOT NULL DEFAULT 0,
    interrupted INTEGER NOT NULL DEFAULT 0,
    resulting_frame_id TEXT,
    error TEXT,
    state TEXT NOT NULL,
    UNIQUE (run_id, turn, call_id, ordinal)
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    sequence INTEGER NOT NULL,
    kind TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ledger (
    response_id TEXT PRIMARY KEY,
    run_id TEXT,
    utc TEXT NOT NULL,
    model TEXT NOT NULL,
    served_tier TEXT,
    requested_tier TEXT,
    input_tokens INTEGER,
    output_tokens INTEGER,
    cached_tokens INTEGER,
    cache_write_tokens INTEGER,
    write_30m INTEGER,
    write_12h INTEGER,
    rate_revision TEXT NOT NULL,
    estimated_nano INTEGER,
    complete INTEGER NOT NULL,
    uncertain INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS replay_items (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    segment_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL,
    item_json TEXT NOT NULL,
    UNIQUE (run_id, segment_id, ordinal)
);
"""

_lock = threading.Lock()
_connection: sqlite3.Connection | None = None


def connect(path: Path | None = None) -> sqlite3.Connection:
    ensure_data_root()
    db_path = path or database_path()
    conn = sqlite3.connect(str(db_path), check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    return conn


def get_db() -> sqlite3.Connection:
    global _connection
    with _lock:
        if _connection is None:
            _connection = connect()
        return _connection


def close_db() -> None:
    global _connection
    with _lock:
        if _connection is not None:
            _connection.close()
            _connection = None


def reset_db_for_tests(path: Path) -> sqlite3.Connection:
    close_db()
    global _connection
    with _lock:
        _connection = connect(path)
        return _connection
