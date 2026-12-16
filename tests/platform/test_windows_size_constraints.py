"""Windows 窗口大小约束：逻辑客户区约束 → WM_GETMINMAXINFO 物理外框约束。"""

import ctypes
import sys
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows-specific platform tests",
)


def _make_window(monkeypatch, *, dpi_scale=1.0, scale_factor=1.0, frameless=False):
    from tiny_gui.platform.windows import window as win_mod

    win = object.__new__(win_mod.WindowsWindow)
    win._hwnd = 123
    win._scale_factor = scale_factor
    win._frameless = frameless
    win._frame_visible = True
    win._current_dpi = int(96 * dpi_scale)
    win._fullscreen_state = None
    monkeypatch.setattr(win, "get_dpi_scale", lambda: dpi_scale)
    monkeypatch.setattr(
        win_mod,
        "_GetWindowLong",
        lambda hwnd, index: 0x00CF0000 if index == win_mod.GWL_STYLE else 0,
    )

    def fake_adjust_for_dpi(rect_ref, style, has_menu, ex_style, dpi):
        rect = rect_ref._obj
        rect.left = 0
        rect.top = 0
        rect.right += 10
        rect.bottom += 40
        return 1

    monkeypatch.setattr(
        win_mod,
        "user32",
        SimpleNamespace(AdjustWindowRectExForDpi=fake_adjust_for_dpi),
    )
    return win, win_mod


def _track_info(win, win_mod, **initial):
    info = win_mod.MINMAXINFO()
    if "ptMinTrackSize" in initial:
        info.ptMinTrackSize.x, info.ptMinTrackSize.y = initial["ptMinTrackSize"]
    if "ptMaxTrackSize" in initial:
        info.ptMaxTrackSize.x, info.ptMaxTrackSize.y = initial["ptMaxTrackSize"]
    win._on_get_min_max_info(ctypes.addressof(info))
    return info


class TestWindowsSizeConstraints:
    def test_constraints_convert_logical_client_to_physical_outer(self, monkeypatch):
        win, win_mod = _make_window(monkeypatch, dpi_scale=1.5)
        win.set_size_constraints(400, 300, 1000, 700)

        info = _track_info(win, win_mod)

        # 客户区 400×1.5=600、300×1.5=450；外框各加 10 / 40
        assert (info.ptMinTrackSize.x, info.ptMinTrackSize.y) == (610, 490)
        assert (info.ptMaxTrackSize.x, info.ptMaxTrackSize.y) == (1510, 1090)

    def test_dpi_change_rescales_existing_constraints(self, monkeypatch):
        win, win_mod = _make_window(monkeypatch, dpi_scale=1.0)
        win.set_size_constraints(400, 300)
        assert _track_info(win, win_mod).ptMinTrackSize.x == 410

        monkeypatch.setattr(win, "get_dpi_scale", lambda: 2.0)
        info = _track_info(win, win_mod)
        assert (info.ptMinTrackSize.x, info.ptMinTrackSize.y) == (810, 640)

    def test_custom_scale_factor_included(self, monkeypatch):
        win, win_mod = _make_window(monkeypatch, dpi_scale=2.0, scale_factor=1.5)
        win.set_size_constraints(100, 100)

        info = _track_info(win, win_mod)

        # 100 × (2.0×1.5) = 300，外框各加 10 / 40
        assert (info.ptMinTrackSize.x, info.ptMinTrackSize.y) == (310, 340)

    def test_frameless_constraints_use_client_size_without_chrome(self, monkeypatch):
        win, win_mod = _make_window(monkeypatch, dpi_scale=1.5, frameless=True)
        win.set_size_constraints(400, 300)

        info = _track_info(win, win_mod)

        assert (info.ptMinTrackSize.x, info.ptMinTrackSize.y) == (600, 450)

    def test_zero_axes_leave_system_defaults_untouched(self, monkeypatch):
        win, win_mod = _make_window(monkeypatch)
        win.set_size_constraints(min_width=400)

        info = _track_info(
            win,
            win_mod,
            ptMinTrackSize=(111, 222),
            ptMaxTrackSize=(333, 444),
        )

        assert info.ptMinTrackSize.x == 410
        assert info.ptMinTrackSize.y == 222
        assert (info.ptMaxTrackSize.x, info.ptMaxTrackSize.y) == (333, 444)

    def test_clear_constraints_stops_overriding(self, monkeypatch):
        win, win_mod = _make_window(monkeypatch)
        win.set_size_constraints(400, 300)
        win.clear_size_constraints()

        info = _track_info(win, win_mod, ptMinTrackSize=(111, 222))

        assert (info.ptMinTrackSize.x, info.ptMinTrackSize.y) == (111, 222)
