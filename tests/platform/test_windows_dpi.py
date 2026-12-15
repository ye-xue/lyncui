"""Windows DPI 消息转换回归测试（不创建真实窗口）

覆盖：
- WM_DPICHANGED 应用系统建议矩形后只投递一个 DPI_CHANGED（不再重复 WINDOW_RESIZE）
- DPI_CHANGED 携带按新系统 DPI × 自定义缩放换算后的逻辑客户区尺寸
"""

import ctypes
import sys
from ctypes import wintypes
from types import SimpleNamespace

import pytest

from tiny_gui.core.events import EventType

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows-specific platform tests",
)

WM_SIZE = 0x0005
WM_DPICHANGED = 0x02E0
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010


class _Root:
    def __init__(self):
        self.events = []

    def dispatch_event(self, event):
        self.events.append(event)


def _make_window(monkeypatch, *, client_size=(750, 600), scale_factor=1.0):
    from tiny_gui.platform.windows import window as win_mod

    win = object.__new__(win_mod.WindowsWindow)
    win._hwnd = 0x1234
    win._current_dpi = 96
    win._scale_factor = scale_factor
    win._in_dpi_change = False
    win._fullscreen_state = None
    win._frameless = False
    win._corner_radius = 0.0
    win._root_component = _Root()
    monkeypatch.setattr(win, "_apply_window_region", lambda: None)

    captured = {}

    def fake_set_window_pos(hwnd, insert_after, x, y, w, h, flags):
        captured["rect"] = (x, y, w, h)
        captured["flags"] = flags
        # 模拟 SetWindowPos 同步派发的 WM_SIZE：DPI 变化期间必须被抑制。
        win._dispatch_message(WM_SIZE, 0, (h << 16) | w)
        return 1

    def fake_get_client_rect(hwnd, ref):
        rect = ref._obj
        rect.left = 0
        rect.top = 0
        rect.right = client_size[0]
        rect.bottom = client_size[1]
        return 1

    fake_user32 = SimpleNamespace(
        SetWindowPos=fake_set_window_pos,
        GetClientRect=fake_get_client_rect,
        DefWindowProcW=lambda *args: 0,
    )
    monkeypatch.setattr(win_mod, "user32", fake_user32)
    return win, captured


class TestWindowsDpiConversion:
    def test_dpi_change_emits_single_event_with_logical_client_size(self, monkeypatch):
        win, captured = _make_window(monkeypatch, client_size=(750, 600))
        suggested = wintypes.RECT(0, 0, 800, 600)
        new_dpi = 144
        wparam = new_dpi | (new_dpi << 16)

        win._on_dpi_changed(wparam, ctypes.addressof(suggested))

        assert captured["rect"] == (0, 0, 800, 600)
        assert captured["flags"] == (SWP_NOZORDER | SWP_NOACTIVATE)
        assert win._current_dpi == new_dpi
        assert win._in_dpi_change is False

        events = win._root_component.events
        assert [event.type for event in events] == [EventType.DPI_CHANGED]
        data = events[0].dpi
        assert (data.old_dpi, data.new_dpi, data.scale) == (96, 144, 1.5)
        # 750 / 1.5 = 500, 600 / 1.5 = 400
        assert (data.width, data.height) == (500, 400)

    def test_dpi_size_respects_custom_scale_factor(self, monkeypatch):
        win, _ = _make_window(monkeypatch, client_size=(750, 600), scale_factor=1.25)
        suggested = wintypes.RECT(0, 0, 800, 600)
        new_dpi = 144

        win._on_dpi_changed(new_dpi | (new_dpi << 16), ctypes.addressof(suggested))

        data = win._root_component.events[0].dpi
        # 总缩放 = 144/96 × 1.25 = 1.875：750/1.875=400, 600/1.875=320
        assert (data.width, data.height) == (400, 320)

    def test_dpi_changed_special_message_returns_zero(self, monkeypatch):
        win, _ = _make_window(monkeypatch)
        suggested = wintypes.RECT(0, 0, 800, 600)
        new_dpi = 144

        result = win._handle_special_message(
            WM_DPICHANGED,
            new_dpi | (new_dpi << 16),
            ctypes.addressof(suggested),
        )

        assert result == 0
        assert [event.type for event in win._root_component.events] == [EventType.DPI_CHANGED]
