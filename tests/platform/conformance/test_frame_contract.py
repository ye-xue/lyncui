"""IWindow 帧调度契约：每个垂直同步最多一次 ``on_animation_timer``。

契约（``IWindow.schedule_repaint`` / ``stop_animation_timer``）：

1. ``schedule_repaint()`` 后，下一次垂直同步恰好回调一次根组件帧回调；
2. 同一垂直同步内重复 ``schedule_repaint()`` 合并为一次；
3. ``stop_animation_timer()`` 之后不得再回调；
4. 空闲期（无请求）不唤醒根组件。

headless 通过 ``tick_frame()`` 手动驱动垂直同步；Windows 走 ``WM_TIMER``
回退路径（monkeypatch user32，不创建真实窗口）。
"""

import sys

import pytest

from lyncui.platform.headless import HeadlessWindow


class _Root:
    """记录 ``on_animation_timer`` 回调次数的假根组件。"""

    def __init__(self):
        self.frames = 0

    def on_animation_timer(self):
        self.frames += 1


@pytest.fixture
def headless_window():
    window = HeadlessWindow("frame-contract", 100, 100)
    root = _Root()
    window.register_root_component(root)
    return window, root


class TestHeadlessFrameContract:
    def test_schedule_delivers_exactly_one_frame(self, headless_window):
        window, root = headless_window
        window.schedule_repaint()

        assert window.tick_frame() is True
        assert root.frames == 1
        assert window.tick_frame() is False  # 已消费：下一次 vsync 不重复回调
        assert root.frames == 1

    def test_repeated_schedule_coalesces(self, headless_window):
        window, root = headless_window
        for _ in range(5):
            window.schedule_repaint()

        assert window.tick_frame() is True
        assert root.frames == 1
        assert window.tick_frame() is False

    def test_stop_cancels_pending_frame(self, headless_window):
        window, root = headless_window
        window.schedule_repaint()
        window.stop_animation_timer()

        assert window.tick_frame() is False
        assert root.frames == 0

    def test_idle_vsync_does_not_wake_root(self, headless_window):
        window, root = headless_window
        for _ in range(3):
            assert window.tick_frame() is False
        assert root.frames == 0

    def test_frame_then_reschedule_is_a_new_frame(self, headless_window):
        window, root = headless_window
        window.schedule_repaint()
        window.tick_frame()
        window.schedule_repaint()

        assert window.tick_frame() is True
        assert root.frames == 2


@pytest.mark.skipif(sys.platform != "win32", reason="Windows 后端仅在 win32 参与")
class TestWindowsFrameContract:
    """WM_TIMER 回退路径的帧契约（不创建真实窗口）。"""

    def _window(self, monkeypatch):
        from lyncui.platform.windows import window as win_mod

        invalidated = []
        monkeypatch.setattr(
            win_mod.user32, "SetTimer", lambda hwnd, tid, ms, cb: tid
        )
        monkeypatch.setattr(win_mod.user32, "KillTimer", lambda hwnd, tid: 1)
        monkeypatch.setattr(
            win_mod.user32,
            "InvalidateRect",
            lambda hwnd, rect, erase: invalidated.append(hwnd) or 1,
        )
        win = object.__new__(win_mod.WindowsWindow)
        win._hwnd = 123
        win._root_component = _Root()
        win._frame_timer_active = False
        win._frame_clock_enabled = False
        win.get_monitor_refresh_rate = lambda: 60
        return win, win._root_component, invalidated

    def test_schedule_delivers_exactly_one_frame(self, monkeypatch):
        win, root, _ = self._window(monkeypatch)
        win.schedule_repaint()
        win._handle_special_message(0x0113, 1, 0)  # WM_TIMER / ANIMATION_TIMER_ID

        assert root.frames == 1
        assert win._frame_timer_active is False

        win._handle_special_message(0x0113, 1, 0)  # 无在途帧：不重复回调
        assert root.frames == 1

    def test_repeated_schedule_coalesces(self, monkeypatch):
        win, root, _ = self._window(monkeypatch)
        for _ in range(5):
            win.schedule_repaint()
        win._handle_special_message(0x0113, 1, 0)
        assert root.frames == 1

    def test_stop_cancels_pending_frame(self, monkeypatch):
        win, root, _ = self._window(monkeypatch)
        win.schedule_repaint()
        win.stop_animation_timer()

        win._handle_special_message(0x0113, 1, 0)
        assert root.frames == 0

    def test_idle_timer_does_not_wake_root(self, monkeypatch):
        win, root, _ = self._window(monkeypatch)
        win._handle_special_message(0x0113, 1, 0)
        assert root.frames == 0
