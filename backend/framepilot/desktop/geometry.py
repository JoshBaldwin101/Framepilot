"""Capture sizing and screenshot-to-physical coordinate mapping."""

from __future__ import annotations

import math
from dataclasses import dataclass

PRESET_BOXES = {
    "360p": (640, 360),
    "480p": (854, 480),
    "540p": (960, 540),
    "720p": (1280, 720),
    "900p": (1600, 900),
    "1080p": (1920, 1080),
    "1440p": (2560, 1440),
}

MAX_PATCHES = 30_000


@dataclass(frozen=True)
class FrameGeometry:
    display_id: str
    origin_l: int
    origin_t: int
    physical_w: int
    physical_h: int
    width: int
    height: int
    geometry_revision: str
    capture: str


def capture_size(physical_w: int, physical_h: int, preset: str) -> tuple[int, int]:
    if physical_w <= 0 or physical_h <= 0:
        raise ValueError("Display size must be positive")
    if preset == "native":
        return physical_w, physical_h
    if preset not in PRESET_BOXES:
        raise ValueError(f"Unknown capture preset: {preset}")
    box_w, box_h = PRESET_BOXES[preset]
    if physical_h > physical_w:
        box_w, box_h = box_h, box_w
    scale = min(1.0, box_w / physical_w, box_h / physical_h)
    width = max(1, int(round(physical_w * scale)))
    height = max(1, int(round(physical_h * scale)))
    return width, height


def patch_count(width: int, height: int) -> int:
    return math.ceil(width / 32) * math.ceil(height / 32)


def assert_within_provider_limit(width: int, height: int) -> None:
    if patch_count(width, height) > MAX_PATCHES:
        raise ValueError(
            "The captured frame exceeds the provider image limit. Reduce capture resolution and retry."
        )


def map_point(x: float, y: float, geom: FrameGeometry) -> tuple[int, int]:
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError("Coordinates must be finite")
    if x < 0 or y < 0 or x >= geom.width or y >= geom.height:
        raise ValueError("Coordinates are outside the supplied frame")
    physical_x = geom.origin_l + min(geom.physical_w - 1, math.floor(x * geom.physical_w / geom.width))
    physical_y = geom.origin_t + min(geom.physical_h - 1, math.floor(y * geom.physical_h / geom.height))
    return physical_x, physical_y


def normalize_absolute(
    physical_x: int,
    physical_y: int,
    virtual_left: int,
    virtual_top: int,
    virtual_width: int,
    virtual_height: int,
) -> tuple[int, int]:
    if virtual_width <= 1 or virtual_height <= 1:
        raise ValueError("Virtual desktop bounds are invalid")
    nx = int(round((physical_x - virtual_left) * 65535 / (virtual_width - 1)))
    ny = int(round((physical_y - virtual_top) * 65535 / (virtual_height - 1)))
    return max(0, min(65535, nx)), max(0, min(65535, ny))
