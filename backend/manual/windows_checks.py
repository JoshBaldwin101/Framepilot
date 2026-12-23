"""Deliberate Windows capture and input checks. Not part of ordinary tests."""

from __future__ import annotations

import argparse
import sys

from framepilot.desktop.displays import enumerate_displays
from framepilot.desktop.geometry import FrameGeometry, capture_size, map_point
from framepilot.desktop.windows_desktop import WindowsDesktop
from framepilot.desktop.plans import custom_plan


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--i-understand-this-captures-and-injects", action="store_true")
    args = parser.parse_args()
    if not args.i_understand_this_captures_and_injects:
        raise SystemExit("Refusing to run. Pass --i-understand-this-captures-and-injects")

    displays = enumerate_displays()
    print(f"Displays: {len(displays)}")
    for display in displays:
        print(f"  {display.label} origin=({display.left},{display.top})")
        width, height = capture_size(display.width, display.height, "1080p")
        geom = FrameGeometry(display.id, display.left, display.top, display.width, display.height, width, height, display.geometry_revision, "1080p")
        print("  center", map_point(width // 2, height // 2, geom))

    desktop = WindowsDesktop()
    desktop.start()
    try:
        desktop.display_id = displays[0].id
        png, geom = desktop.capture("1080p")
        print(f"Captured {geom.width}x{geom.height} bytes={len(png)}")
        plan = custom_plan("hold_keys", {"keys": ["shift"], "duration_ms": 50})
        print("Hold shift briefly on the current foreground window.")
        print(desktop.execute(plan, desktop.generation, 50))
    finally:
        desktop.stop()
    print("Windows checks finished. Inspect the results above; this script does not claim game support.")


if __name__ == "__main__":
    sys.exit(main())
