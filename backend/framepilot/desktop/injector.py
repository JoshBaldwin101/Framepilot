"""SendInput injector with an owned-input ledger."""

from __future__ import annotations

import ctypes
import time
from dataclasses import dataclass, field

from framepilot.desktop import win32
from framepilot.desktop.geometry import normalize_absolute
from framepilot.desktop.keys import EXTENDED, MODIFIERS, virtual_key
from framepilot.desktop.plans import SCROLL_UNIT, InputPlan, PlanEvent

BUTTON_FLAGS = {
    "left": (win32.MOUSEEVENTF_LEFTDOWN, win32.MOUSEEVENTF_LEFTUP),
    "right": (win32.MOUSEEVENTF_RIGHTDOWN, win32.MOUSEEVENTF_RIGHTUP),
    "middle": (win32.MOUSEEVENTF_MIDDLEDOWN, win32.MOUSEEVENTF_MIDDLEUP),
}


class InjectError(RuntimeError):
    pass


@dataclass
class Ledger:
    keys: list[str] = field(default_factory=list)
    buttons: list[str] = field(default_factory=list)

    def clear(self) -> None:
        self.keys.clear()
        self.buttons.clear()


class Injector:
    def __init__(self) -> None:
        self.ledger = Ledger()

    def _send(self, inputs: list[win32.INPUT]) -> None:
        if not inputs:
            return
        array = (win32.INPUT * len(inputs))(*inputs)
        sent = win32.user32.SendInput(len(inputs), array, ctypes.sizeof(win32.INPUT))
        if sent != len(inputs):
            raise InjectError("Windows accepted only part of the input batch")

    def _keyboard(self, key: str, up: bool) -> win32.INPUT:
        vk = virtual_key(key)
        scan = win32.user32.MapVirtualKeyW(vk, 0)
        flags = win32.KEYEVENTF_SCANCODE
        if key in EXTENDED:
            flags |= win32.KEYEVENTF_EXTENDEDKEY
        if up:
            flags |= win32.KEYEVENTF_KEYUP
        inp = win32.INPUT()
        inp.type = win32.INPUT_KEYBOARD
        inp.union.ki = win32.KEYBDINPUT(0, scan, flags, 0, 0)
        return inp

    def _unicode(self, char: str, up: bool) -> win32.INPUT:
        flags = win32.KEYEVENTF_UNICODE | (win32.KEYEVENTF_KEYUP if up else 0)
        inp = win32.INPUT()
        inp.type = win32.INPUT_KEYBOARD
        inp.union.ki = win32.KEYBDINPUT(0, ord(char), flags, 0, 0)
        return inp

    def _mouse_button(self, button: str, up: bool) -> win32.INPUT:
        down_flag, up_flag = BUTTON_FLAGS[button]
        inp = win32.INPUT()
        inp.type = win32.INPUT_MOUSE
        inp.union.mi = win32.MOUSEINPUT(0, 0, 0, up_flag if up else down_flag, 0, 0)
        return inp

    def move_absolute(self, physical_x: int, physical_y: int) -> None:
        left, top, width, height = win32.virtual_bounds()
        nx, ny = normalize_absolute(physical_x, physical_y, left, top, width, height)
        inp = win32.INPUT()
        inp.type = win32.INPUT_MOUSE
        inp.union.mi = win32.MOUSEINPUT(
            nx,
            ny,
            0,
            win32.MOUSEEVENTF_MOVE | win32.MOUSEEVENTF_ABSOLUTE | win32.MOUSEEVENTF_VIRTUALDESK,
            0,
            0,
        )
        self._send([inp])

    def move_relative(self, dx: int, dy: int) -> None:
        inp = win32.INPUT()
        inp.type = win32.INPUT_MOUSE
        inp.union.mi = win32.MOUSEINPUT(dx, dy, 0, win32.MOUSEEVENTF_MOVE, 0, 0)
        self._send([inp])

    def key_down(self, key: str) -> None:
        if win32.key_down_physical(virtual_key(key)) and key not in self.ledger.keys:
            return
        self._send([self._keyboard(key, False)])
        if key not in self.ledger.keys:
            self.ledger.keys.append(key)

    def key_up(self, key: str) -> None:
        if key not in self.ledger.keys:
            return
        self._send([self._keyboard(key, True)])
        if key in self.ledger.keys:
            self.ledger.keys.remove(key)

    def mouse_down(self, button: str) -> None:
        self._send([self._mouse_button(button, False)])
        if button not in self.ledger.buttons:
            self.ledger.buttons.append(button)

    def mouse_up(self, button: str) -> None:
        if button not in self.ledger.buttons:
            return
        self._send([self._mouse_button(button, True)])
        if button in self.ledger.buttons:
            self.ledger.buttons.remove(button)

    def type_text(self, text: str) -> None:
        inputs: list[win32.INPUT] = []
        for char in text:
            inputs.append(self._unicode(char, False))
            inputs.append(self._unicode(char, True))
        self._send(inputs)

    def scroll(self, scroll_x: int, scroll_y: int) -> None:
        inputs: list[win32.INPUT] = []
        if scroll_y:
            notches = max(1, abs(round(scroll_y / SCROLL_UNIT)))
            delta = 120 * notches * (1 if scroll_y > 0 else -1)
            # Windows wheel: positive is away from the user (scroll up). API positive scroll_y is down.
            inp = win32.INPUT()
            inp.type = win32.INPUT_MOUSE
            inp.union.mi = win32.MOUSEINPUT(0, 0, ctypes.c_uint32(-delta if scroll_y > 0 else abs(delta)).value, win32.MOUSEEVENTF_WHEEL, 0, 0)
            # Simpler signed conversion:
            wheel = -120 * notches if scroll_y > 0 else 120 * notches
            inp.union.mi.mouseData = wheel & 0xFFFFFFFF
            inputs.append(inp)
        if scroll_x:
            notches = max(1, abs(round(scroll_x / SCROLL_UNIT)))
            wheel = 120 * notches if scroll_x > 0 else -120 * notches
            inp = win32.INPUT()
            inp.type = win32.INPUT_MOUSE
            inp.union.mi = win32.MOUSEINPUT(0, 0, wheel & 0xFFFFFFFF, win32.MOUSEEVENTF_HWHEEL, 0, 0)
            inputs.append(inp)
        self._send(inputs)

    def release_owned(self) -> None:
        for button in reversed(list(self.ledger.buttons)):
            try:
                self.mouse_up(button)
            except InjectError:
                pass
        for key in reversed(list(self.ledger.keys)):
            try:
                self.key_up(key)
            except InjectError:
                pass

    def wait_for_physical_modifiers(self, timeout_s: float = 1.5) -> None:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if not any(win32.key_down_physical(vk) for vk in (win32.VK_CONTROL, win32.VK_MENU, win32.VK_SHIFT, win32.VK_LWIN)):
                return
            time.sleep(0.01)

    def apply_event(self, event: PlanEvent) -> None:
        if event.kind == "key_down" and event.key:
            self.key_down(event.key)
        elif event.kind == "key_up" and event.key:
            self.key_up(event.key)
        elif event.kind == "mouse_down" and event.button:
            self.mouse_down(event.button)
        elif event.kind == "mouse_up" and event.button:
            self.mouse_up(event.button)
        elif event.kind == "move_abs" and event.x is not None and event.y is not None:
            self.move_absolute(event.x, event.y)
        elif event.kind == "move_rel":
            self.move_relative(event.dx or 0, event.dy or 0)
        elif event.kind == "type" and event.text:
            self.type_text(event.text)
        elif event.kind == "scroll":
            self.scroll(event.scroll_x or 0, event.scroll_y or 0)
        elif event.kind == "wait":
            return
        else:
            raise InjectError(f"Unknown plan event {event.kind}")
