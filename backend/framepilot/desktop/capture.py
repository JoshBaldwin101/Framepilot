"""MSS capture behind a small interface."""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image

from framepilot.desktop.displays import DisplayInfo
from framepilot.desktop.geometry import assert_within_provider_limit, capture_size


@dataclass
class CapturedFrame:
    png_bytes: bytes
    width: int
    height: int
    display: DisplayInfo
    raw_rgb: bytes | None = None


class CaptureError(RuntimeError):
    pass


def capture_display(display: DisplayInfo, preset: str) -> CapturedFrame:
    try:
        import mss
    except ImportError as exc:
        raise CaptureError("MSS is not installed") from exc

    region = {"left": display.left, "top": display.top, "width": display.width, "height": display.height}
    try:
        with mss.mss() as sct:
            shot = sct.grab(region)
    except Exception as exc:
        raise CaptureError(f"Capture failed: {exc}") from exc

    image = Image.frombytes("RGB", shot.size, shot.rgb)
    width, height = capture_size(display.width, display.height, preset)
    if (width, height) != image.size:
        image = image.resize((width, height), Image.Resampling.LANCZOS)
    assert_within_provider_limit(width, height)
    from io import BytesIO

    buffer = BytesIO()
    image.save(buffer, format="PNG", optimize=False)
    png = buffer.getvalue()
    if not png:
        raise CaptureError("Capture produced an empty image")
    # Black-frame heuristic: exclusive fullscreen can return a near-black image.
    extrema = image.convert("L").getextrema()
    if extrema == (0, 0):
        raise CaptureError("Capture returned a black image. Use a borderless window and retry.")
    return CapturedFrame(png_bytes=png, width=width, height=height, display=display)
