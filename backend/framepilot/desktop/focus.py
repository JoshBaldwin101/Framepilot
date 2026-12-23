"""Foreground and console-guard checks."""

from __future__ import annotations

from dataclasses import dataclass

from framepilot.desktop import win32

CONSOLE_MARKER_PREFIX = "Framepilot · "


@dataclass
class TargetIdentity:
    hwnd: int
    pid: int
    start_time: int | None
    class_name: str
    title: str


def current_foreground() -> TargetIdentity | None:
    hwnd = win32.foreground_hwnd()
    if not hwnd:
        return None
    pid = win32.window_pid(hwnd)
    return TargetIdentity(
        hwnd=hwnd,
        pid=pid,
        start_time=win32.process_start_time(pid),
        class_name=win32.window_class(hwnd),
        title=win32.window_title(hwnd),
    )


def is_console_title(title: str, marker: str | None) -> bool:
    if marker and marker in title:
        return True
    return title.startswith("Framepilot")


def console_has_focus(marker: str | None) -> bool:
    ident = current_foreground()
    if ident is None:
        return False
    return is_console_title(ident.title, marker)


def point_hits_console(x: int, y: int, marker: str | None) -> bool:
    hwnd = win32.user32.WindowFromPoint(win32.POINT(x, y))
    if not hwnd:
        return False
    root = win32.user32.GetAncestor(hwnd, win32.GA_ROOT) or hwnd
    return is_console_title(win32.window_title(int(root)), marker)
