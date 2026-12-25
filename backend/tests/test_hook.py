from framepilot.desktop.hook import emergency_hotkey_action
from framepilot.desktop import win32


def test_ctrl_alt_f10_pauses():
    assert emergency_hotkey_action(True, True, win32.VK_F10, True) == "pause"


def test_ctrl_alt_f9_toggles_pause():
    assert emergency_hotkey_action(True, True, win32.VK_F9, True) == "toggle"


def test_hotkeys_require_ctrl_alt_and_keydown():
    assert emergency_hotkey_action(True, True, win32.VK_F10, False) is None
    assert emergency_hotkey_action(True, False, win32.VK_F10, True) is None
    assert emergency_hotkey_action(False, True, win32.VK_F9, True) is None
