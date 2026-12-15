"""Windows 键盘消息转换测试（不创建真实窗口）

覆盖：
- WM_KEYDOWN lParam bit 30 → KeyEvent.repeat
- WM_KEYUP 携带修饰键快照（ctrl / shift / alt）
- 平台事件默认 is_synthetic=False
"""

import sys
from types import SimpleNamespace

import pytest

from tiny_gui.core.events import EventType

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows-specific platform tests",
)

WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
REPEAT_BIT = 0x40000000


class _FakeUser32:
    def __init__(self, modifiers=(False, False, False), char=None):
        # modifiers 顺序与 KeyEvent 一致：(ctrl, shift, alt)
        self.modifiers = modifiers
        self.char = char

    def GetKeyState(self, vk):
        ctrl, shift, alt = self.modifiers
        pressed = {
            VK_CONTROL: ctrl,
            VK_SHIFT: shift,
            VK_MENU: alt,
        }.get(vk, False)
        return 0x8000 if pressed else 0

    def GetKeyboardState(self, buffer):
        return 1

    def ToUnicode(self, vk, scan, state, buffer, size, flags):
        if not self.char:
            return 0
        buffer.value = self.char
        return len(self.char)


def _make_window(monkeypatch, modifiers=(False, False, False), char=None):
    from tiny_gui.platform.windows import window as win_mod

    fake = _FakeUser32(modifiers=modifiers, char=char)
    monkeypatch.setattr(win_mod, "windll", SimpleNamespace(user32=fake))
    win = object.__new__(win_mod.WindowsWindow)
    win._hwnd = 0x1234
    win._scale_factor = 1.0
    monkeypatch.setattr(win, "get_dpi_scale", lambda: 1.0)
    return win


class TestWindowsKeyboardConversion:
    def test_key_down_repeat_flag_from_lparam(self, monkeypatch):
        win = _make_window(monkeypatch, modifiers=(True, False, True), char="a")

        first = win._convert_message_to_event(WM_KEYDOWN, 65, 0)
        repeat = win._convert_message_to_event(WM_KEYDOWN, 65, REPEAT_BIT)

        assert first.type == EventType.KEY_DOWN
        assert first.key.repeat is False
        assert first.key.is_synthetic is False
        assert repeat.key.repeat is True
        assert repeat.key.is_synthetic is False
        assert (first.key.ctrl, first.key.shift, first.key.alt) == (True, False, True)
        assert first.key.char == "a"

    def test_key_up_carries_modifier_snapshot(self, monkeypatch):
        win = _make_window(monkeypatch, modifiers=(False, True, True))

        event = win._convert_message_to_event(WM_KEYUP, 65, 0)

        assert event.type == EventType.KEY_UP
        assert event.key.repeat is False
        assert event.key.is_synthetic is False
        assert (event.key.ctrl, event.key.shift, event.key.alt) == (False, True, True)

    def test_char_input_carries_modifier_snapshot(self, monkeypatch):
        win = _make_window(monkeypatch, modifiers=(True, False, True))

        event = win._convert_message_to_event(0x0102, ord("a"), 0)

        assert event.type == EventType.CHAR_INPUT
        assert (event.key.ctrl, event.key.shift, event.key.alt) == (True, False, True)
