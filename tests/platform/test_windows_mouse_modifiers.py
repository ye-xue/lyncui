"""Windows 鼠标消息转换的修饰键快照测试（不创建真实窗口）。"""

import sys
from types import SimpleNamespace

import pytest

from tiny_gui.core.events import EventType, MouseEvent

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows-specific platform tests",
)


class _FakeUser32:
    def __init__(self, ctrl=False, shift=False, alt=False):
        self.ctrl = ctrl
        self.shift = shift
        self.alt = alt

    def GetKeyState(self, vk):
        pressed = {
            0x11: self.ctrl,
            0x10: self.shift,
            0x12: self.alt,
        }.get(vk, False)
        return 0x8000 if pressed else 0

    def ScreenToClient(self, hwnd, ref):
        return 1


def _make_window(monkeypatch, modifiers=(False, False, False)):
    from tiny_gui.platform.windows import window as win_mod

    fake = _FakeUser32(*modifiers)
    monkeypatch.setattr(win_mod, "windll", SimpleNamespace(user32=fake))
    win = object.__new__(win_mod.WindowsWindow)
    win._hwnd = 0x1234
    win._scale_factor = 1.0
    win._tracking_mouse_leave = False
    monkeypatch.setattr(win, "get_dpi_scale", lambda: 1.0)
    return win


class TestWindowsMouseModifierSnapshot:
    def test_mouse_button_event_carries_all_modifiers(self, monkeypatch):
        win = _make_window(monkeypatch, modifiers=(True, True, True))
        lparam = (30 << 16) | 20

        event = win._mouse_input(EventType.MOUSE_DOWN, lparam)

        assert (event.mouse.ctrl, event.mouse.shift, event.mouse.alt) == (True, True, True)
        assert isinstance(event.mouse, MouseEvent)

    def test_mouse_move_conversion_carries_all_modifiers(self, monkeypatch):
        win = _make_window(monkeypatch, modifiers=(False, True, True))
        monkeypatch.setattr(win, "_arm_mouse_leave_tracking", lambda: None)

        event = win._convert_message_to_event(0x0200, 0, (30 << 16) | 20)

        assert event.type == EventType.MOUSE_MOVE
        assert (event.mouse.ctrl, event.mouse.shift, event.mouse.alt) == (False, True, True)
