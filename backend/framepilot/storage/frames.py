"""Immutable frame files and thumbnails."""

from __future__ import annotations

import hashlib
import io
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from framepilot.desktop.geometry import FrameGeometry
from framepilot.storage.paths import run_dir, safe_under, runs_root


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_frame(run_id: str, sequence: int, png_bytes: bytes, geom: FrameGeometry) -> dict:
    folder = run_dir(run_id)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "frames").mkdir(exist_ok=True)
    (folder / "thumbs").mkdir(exist_ok=True)
    name = f"{sequence:04d}.png"
    path = folder / "frames" / name
    tmp = path.with_suffix(".png.tmp")
    tmp.write_bytes(png_bytes)
    tmp.replace(path)
    thumb_path = folder / "thumbs" / name
    image = Image.open(io.BytesIO(png_bytes))
    image.thumbnail((320, 180))
    image.save(thumb_path, format="PNG")
    digest = hashlib.sha256(png_bytes).hexdigest()
    return {
        "id": f"{run_id}-{sequence:04d}",
        "run_id": run_id,
        "sequence": sequence,
        "file_path": str(path.relative_to(runs_root().parent) if path.is_relative_to(runs_root().parent) else path),
        "thumb_path": str(thumb_path),
        "captured_utc": utc_now(),
        "width": geom.width,
        "height": geom.height,
        "display_id": geom.display_id,
        "origin_l": geom.origin_l,
        "origin_t": geom.origin_t,
        "physical_w": geom.physical_w,
        "physical_h": geom.physical_h,
        "geometry_revision": geom.geometry_revision,
        "detail": "original",
        "encoding": "png",
        "sha256": digest,
        "abs_path": str(path),
        "abs_thumb": str(thumb_path),
    }


def read_frame_bytes(path: str) -> bytes:
    target = Path(path)
    if not target.is_file():
        raise FileNotFoundError(path)
    return target.read_bytes()
