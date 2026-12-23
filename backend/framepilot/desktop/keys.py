"""Canonical key vocabulary and aliases."""

from __future__ import annotations

# Virtual-key codes for common keys. Letters and digits are filled below.
VK: dict[str, int] = {
    "backspace": 0x08,
    "tab": 0x09,
    "enter": 0x0D,
    "shift": 0x10,
    "ctrl": 0x11,
    "alt": 0x12,
    "pause": 0x13,
    "capslock": 0x14,
    "escape": 0x1B,
    "space": 0x20,
    "pageup": 0x21,
    "pagedown": 0x22,
    "end": 0x23,
    "home": 0x24,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "insert": 0x2D,
    "delete": 0x2E,
    "meta": 0x5B,
    "lshift": 0xA0,
    "rshift": 0xA1,
    "lctrl": 0xA2,
    "rctrl": 0xA3,
    "lalt": 0xA4,
    "ralt": 0xA5,
    "semicolon": 0xBA,
    "equals": 0xBB,
    "comma": 0xBC,
    "minus": 0xBD,
    "period": 0xBE,
    "slash": 0xBF,
    "backquote": 0xC0,
    "lbracket": 0xDB,
    "backslash": 0xDC,
    "rbracket": 0xDD,
    "quote": 0xDE,
}

for i, ch in enumerate("0123456789"):
    VK[ch] = 0x30 + i
for i, ch in enumerate("abcdefghijklmnopqrstuvwxyz"):
    VK[ch] = 0x41 + i
for i in range(1, 25):
    VK[f"f{i}"] = 0x70 + i - 1

ALIASES = {
    "control": "ctrl",
    "ctl": "ctrl",
    "option": "alt",
    "return": "enter",
    "esc": "escape",
    "arrowleft": "left",
    "arrowright": "right",
    "arrowup": "up",
    "arrowdown": "down",
    "cmd": "meta",
    "command": "meta",
    "win": "meta",
    "windows": "meta",
    "super": "meta",
    " ": "space",
    "spacebar": "space",
}

EXTENDED = {
    "left",
    "right",
    "up",
    "down",
    "insert",
    "delete",
    "home",
    "end",
    "pageup",
    "pagedown",
    "rctrl",
    "ralt",
    "meta",
}

RESERVED_CHORDS = (
    frozenset({"ctrl", "alt", "f9"}),
    frozenset({"ctrl", "alt", "f10"}),
)

MODIFIERS = {"shift", "ctrl", "alt", "meta", "lshift", "rshift", "lctrl", "rctrl", "lalt", "ralt"}


def normalize_key(name: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Key name is empty")
    key = name.strip().lower()
    key = ALIASES.get(key, key)
    if key not in VK:
        raise ValueError(f"Unknown key name: {name}")
    return key


def normalize_chord(keys: list[str]) -> list[str]:
    if not keys:
        raise ValueError("Key chord is empty")
    normalized = [normalize_key(k) for k in keys]
    if len(set(normalized)) != len(normalized):
        raise ValueError("Duplicate keys in chord")
    chord = frozenset(normalized)
    if chord in RESERVED_CHORDS or any(reserved <= chord for reserved in RESERVED_CHORDS):
        raise ValueError("Reserved emergency shortcut cannot be injected")
    return normalized


def virtual_key(name: str) -> int:
    return VK[normalize_key(name)]
