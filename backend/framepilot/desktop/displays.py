"""Display enumeration with stable identifiers."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass

from framepilot.desktop import win32


@dataclass(frozen=True)
class DisplayInfo:
    id: str
    label: str
    device: str
    left: int
    top: int
    width: int
    height: int
    primary: bool
    geometry_revision: str

    def to_dict(self) -> dict:
        return asdict(self)


def _revision(device: str, left: int, top: int, width: int, height: int) -> str:
    raw = f"{device}:{left}:{top}:{width}:{height}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def enumerate_displays() -> list[DisplayInfo]:
    win32.enable_dpi_awareness()
    found: list[DisplayInfo] = []

    def callback(hmonitor, _hdc, _rect, _lparam):
        info = win32.MONITORINFOEXW()
        info.cbSize = ctypes_size()
        if not win32.user32.GetMonitorInfoW(hmonitor, win32.ctypes.byref(info)):
            return True
        left = int(info.rcMonitor.left)
        top = int(info.rcMonitor.top)
        width = int(info.rcMonitor.right - info.rcMonitor.left)
        height = int(info.rcMonitor.bottom - info.rcMonitor.top)
        device = info.szDevice
        primary = bool(info.dwFlags & win32.MONITORINFOF_PRIMARY)
        display_id = device or f"{left},{top},{width}x{height}"
        label = f"{device} · {width} × {height}"
        if primary:
            label += " · primary"
        found.append(
            DisplayInfo(
                id=display_id,
                label=label,
                device=device,
                left=left,
                top=top,
                width=width,
                height=height,
                primary=primary,
                geometry_revision=_revision(device, left, top, width, height),
            )
        )
        return True

    proc = win32.MonitorEnumProc(callback)
    win32.user32.EnumDisplayMonitors(None, None, proc, 0)
    found.sort(key=lambda item: (not item.primary, item.left, item.top))
    return found


def ctypes_size() -> int:
    return win32.ctypes.sizeof(win32.MONITORINFOEXW)


def find_display(display_id: str | None) -> DisplayInfo | None:
    displays = enumerate_displays()
    if not displays:
        return None
    if display_id:
        for item in displays:
            if item.id == display_id:
                return item
        return None
    for item in displays:
        if item.primary:
            return item
    return displays[0]
