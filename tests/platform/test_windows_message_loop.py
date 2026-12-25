"""WindowsMessageLoop 唤醒窗口与停止语义测试"""

import sys
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows-specific platform tests",
)


class TestWakeWindowLifecycle:
    def test_unique_class_per_instance(self):
        from lyncui.platform.windows import WindowsMessageLoop
        from lyncui.platform.windows.message_loop import user32

        a = WindowsMessageLoop()
        b = WindowsMessageLoop()
        try:
            assert a._wake_hwnd and b._wake_hwnd
            assert a._wake_hwnd != b._wake_hwnd
            assert a._wake_class_name != b._wake_class_name
            assert user32.IsWindow(a._wake_hwnd)
            assert user32.IsWindow(b._wake_hwnd)
        finally:
            a.close()
            b.close()

        assert a._wake_hwnd is None
        assert b._wake_hwnd is None

    def test_recreate_after_destroy(self):
        from lyncui.platform.windows import WindowsMessageLoop
        from lyncui.platform.windows.message_loop import user32

        loop = WindowsMessageLoop()
        try:
            first = loop._wake_hwnd
            assert first and user32.IsWindow(first)

            loop._destroy_wake_window()
            second = loop._create_wake_window()
            assert second and user32.IsWindow(second)
        finally:
            loop.close()

    def test_close_is_idempotent(self):
        from lyncui.platform.windows import WindowsMessageLoop

        loop = WindowsMessageLoop()
        loop.close()
        loop.close()
        assert loop._wake_hwnd is None
        assert loop._wake_class_name is None
        assert loop.is_closed is True

    def test_register_failure_logs_error(self, monkeypatch):
        from lyncui.platform.windows import message_loop as loop_mod
        from lyncui.platform.windows import window_manager as wm_mod

        errors = []
        monkeypatch.setattr(
            wm_mod, "logger", SimpleNamespace(error=lambda msg, *a, **k: errors.append(msg % a if a else msg))
        )
        monkeypatch.setattr(loop_mod.user32, "RegisterClassExW", lambda ref: 0)

        loop = loop_mod.WindowsMessageLoop()
        try:
            assert loop._wake_hwnd is None
            assert any("RegisterClassExW failed" in e for e in errors)
        finally:
            loop.close()


class TestStopSemantics:
    def test_stop_marks_loop_and_wakes(self, monkeypatch):
        from lyncui.platform.windows import message_loop as loop_mod

        loop = loop_mod.WindowsMessageLoop()
        posted = []
        monkeypatch.setattr(
            loop_mod.user32,
            "PostMessageW",
            lambda hwnd, msg, wparam, lparam: posted.append((hwnd, msg)) or 1,
        )
        try:
            loop.stop()
            loop.stop()  # 幂等：不重复唤醒
            assert posted == [(loop._wake_hwnd, loop_mod._WM_WAKEUP)]
            assert loop.pump() is False
        finally:
            loop.close()

    def test_wake_is_noop_after_close(self):
        from lyncui.platform.windows import WindowsMessageLoop

        loop = WindowsMessageLoop()
        loop.close()
        loop.wake()  # 不应抛异常
