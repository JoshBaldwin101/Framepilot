"""Low-level keyboard hook for emergency pause."""

from __future__ import annotations

import ctypes
import threading
import time
from collections.abc import Callable

from framepilot.desktop import win32

WM_QUIT = 0x0012


def emergency_hotkey_action(ctrl: bool, alt: bool, vk: int, down: bool) -> str | None:
    if not (down and ctrl and alt):
        return None
    if vk == win32.VK_F9:
        return "toggle"
    if vk == win32.VK_F10:
        return "pause"
    return None


class KeyboardHook:
    def __init__(self, on_toggle: Callable[[], None], on_pause: Callable[[], None]) -> None:
        self.on_toggle = on_toggle
        self.on_pause = on_pause
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._hook = None
        self._proc = None
        self._ready = threading.Event()
        self._ctrl = False
        self._alt = False
        self._last_f9 = 0.0
        self._last_f10 = 0.0
        self.healthy = False
        self._probe_seen = threading.Event()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="framepilot-hook", daemon=True)
        self._thread.start()
        if not self._ready.wait(2.0):
            raise RuntimeError("Emergency keyboard listener failed to start")

    def stop(self) -> None:
        if self._thread_id:
            win32.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread:
            self._thread.join(timeout=1.5)
        self.healthy = False

    def probe(self) -> bool:
        self._probe_seen.clear()
        inp_down = win32.INPUT()
        inp_down.type = win32.INPUT_KEYBOARD
        inp_down.union.ki = win32.KEYBDINPUT(win32.PROBE_VK, 0, 0, 0, 0)
        inp_up = win32.INPUT()
        inp_up.type = win32.INPUT_KEYBOARD
        inp_up.union.ki = win32.KEYBDINPUT(win32.PROBE_VK, 0, win32.KEYEVENTF_KEYUP, 0, 0)
        array = (win32.INPUT * 2)(inp_down, inp_up)
        win32.user32.SendInput(2, array, ctypes.sizeof(win32.INPUT))
        ok = self._probe_seen.wait(0.4)
        self.healthy = ok
        if not ok:
            self._reinstall()
        return self.healthy

    def _reinstall(self) -> None:
        self.stop()
        self.start()

    def _run(self) -> None:
        self._thread_id = win32.kernel32.GetCurrentThreadId()
        self._proc = win32.LowLevelKeyboardProc(self._callback)
        self._hook = win32.user32.SetWindowsHookExW(win32.WH_KEYBOARD_LL, self._proc, None, 0)
        self.healthy = bool(self._hook)
        self._ready.set()
        msg = win32.wintypes.MSG()
        while win32.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            win32.user32.TranslateMessage(ctypes.byref(msg))
            win32.user32.DispatchMessageW(ctypes.byref(msg))
        if self._hook:
            win32.user32.UnhookWindowsHookEx(self._hook)
            self._hook = None

    def _callback(self, ncode, wparam, lparam):
        if ncode >= 0:
            info = ctypes.cast(lparam, ctypes.POINTER(win32.KBDLLHOOKSTRUCT)).contents
            injected = bool(info.flags & win32.LLKHF_INJECTED)
            vk = int(info.vkCode)
            down = wparam in (win32.WM_KEYDOWN, win32.WM_SYSKEYDOWN)
            up = wparam in (win32.WM_KEYUP, win32.WM_SYSKEYUP)
            if vk == win32.PROBE_VK:
                self._probe_seen.set()
                return 1
            if not injected:
                if vk in (win32.VK_CONTROL, 0xA2, 0xA3):
                    self._ctrl = down or (self._ctrl and not up)
                    if up:
                        self._ctrl = False
                if vk in (win32.VK_MENU, 0xA4, 0xA5):
                    self._alt = down or (self._alt and not up)
                    if up:
                        self._alt = False
                now = time.monotonic()
                action = emergency_hotkey_action(self._ctrl, self._alt, vk, down)
                if action == "toggle":
                    if now - self._last_f9 > 0.35:
                        self._last_f9 = now
                        self.on_toggle()
                    return 1
                if action == "pause":
                    if now - self._last_f10 > 0.35:
                        self._last_f10 = now
                        self.on_pause()
                    return 1
        return win32.user32.CallNextHookEx(self._hook, ncode, wparam, lparam)
