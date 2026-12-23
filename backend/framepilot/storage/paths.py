"""Local data locations. Never store credentials here."""

from __future__ import annotations

import os
from pathlib import Path


def data_root() -> Path:
    override = os.environ.get("FRAMEPILOT_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        raise RuntimeError("LOCALAPPDATA is not set; Framepilot requires a Windows user profile.")
    return Path(local) / "Framepilot"


def ensure_data_root() -> Path:
    root = data_root()
    root.mkdir(parents=True, exist_ok=True)
    (root / "runs").mkdir(parents=True, exist_ok=True)
    return root


def database_path() -> Path:
    return data_root() / "framepilot.db"


def runs_root() -> Path:
    return data_root() / "runs"


def run_dir(run_id: str) -> Path:
    if not run_id or any(part in run_id for part in ("/", "\\", "..")):
        raise ValueError("Invalid run id")
    return runs_root() / run_id


def safe_under(root: Path, candidate: Path) -> Path:
    resolved_root = root.resolve()
    resolved = candidate.resolve()
    try:
        resolved.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError("Path escapes the Framepilot data directory") from exc
    return resolved
