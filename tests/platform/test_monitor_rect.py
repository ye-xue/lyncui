"""MonitorInfo 矩形口径回归：Win32 RECT(left, top, right, bottom) 必须转换为 Rect(x, y, w, h)。"""

import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def test_monitor_rect_uses_xywh_for_non_origin_monitor(monkeypatch):
    from lyncui.core import Rect
    from lyncui.platform.windows import window_manager as wm

    class FakeUser32:
        @staticmethod
        def GetMonitorInfoW(hmon, info_ptr):
            mi = info_ptr._obj
            mi.rcMonitor.left = 1920
            mi.rcMonitor.top = 0
            mi.rcMonitor.right = 3840
            mi.rcMonitor.bottom = 1080
            mi.rcWork.left = 1920
            mi.rcWork.top = 0
            mi.rcWork.right = 3840
            mi.rcWork.bottom = 1040
            mi.dwFlags = 0
            mi.szDevice = r"\\.\DISPLAY2"
            return 1

    monkeypatch.setattr(wm, "user32", FakeUser32())
    monkeypatch.setattr(wm, "shcore", None)

    manager = object.__new__(wm.WindowsWindowManager)
    info = manager._build_monitor_info(1)

    assert info is not None
    assert info.monitor_rect == Rect(1920, 0, 1920, 1080)
    assert info.monitor_rect.right == 3840
    assert info.monitor_rect.bottom == 1080
    assert info.work_rect == Rect(1920, 0, 1920, 1040)
    assert info.work_rect.bottom == 1040
    assert info.is_primary is False
    assert info.name == r"\\.\DISPLAY2"
