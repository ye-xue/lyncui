"""P1-3: Windows 原生资源生命周期测试

覆盖：
- HICON 替换/销毁时释放（不持续增长）
- IME caret 释放且幂等
- WindowsWindowManager.cleanup 释放任务栏 COM + CoUninitialize（幂等）

消息循环的隐藏唤醒窗口生命周期见 ``test_windows_message_loop.py``。
"""

import sys
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows-specific platform tests",
)


def _make_window_stub():
    """不创建真实窗口的 WindowsWindow 实例（仅初始化资源相关字段）"""
    from lyncui.platform.windows.window import WindowsWindow

    win = object.__new__(WindowsWindow)
    win._hwnd = 0
    win._owned_icon = None
    win._ime_caret_created = False
    return win


class TestNativeResourceRelease:
    def test_track_owned_icon_releases_previous(self, monkeypatch):
        from lyncui.platform.windows import window as win_mod

        destroyed = []
        monkeypatch.setattr(win_mod.user32, "DestroyIcon", lambda h: destroyed.append(h))

        stub = _make_window_stub()
        stub._track_owned_icon(111)
        stub._track_owned_icon(222)

        assert destroyed == [111]

        stub._release_window_resources()
        assert destroyed == [111, 222]
        assert stub._owned_icon is None

    def test_external_handle_is_not_owned(self, monkeypatch):
        from lyncui.platform.windows import window as win_mod

        destroyed = []
        monkeypatch.setattr(win_mod.user32, "DestroyIcon", lambda h: destroyed.append(h))

        stub = _make_window_stub()
        stub._track_owned_icon(111)
        stub._track_owned_icon(None)  # 外部句柄：不接管

        assert destroyed == [111]
        assert stub._owned_icon is None

    def test_release_window_resources_idempotent(self, monkeypatch):
        from lyncui.platform.windows import window as win_mod

        caret_calls = []
        destroyed = []
        monkeypatch.setattr(win_mod.user32, "DestroyCaret", lambda: caret_calls.append(1))
        monkeypatch.setattr(win_mod.user32, "DestroyIcon", lambda h: destroyed.append(h))

        stub = _make_window_stub()
        stub._ime_caret_created = True
        stub._owned_icon = 333

        stub._release_window_resources()
        stub._release_window_resources()

        assert caret_calls == [1]
        assert destroyed == [333]
        assert stub._ime_caret_created is False
        assert stub._owned_icon is None


class TestWindowManagerComCleanup:
    def test_cleanup_releases_taskbar_com_and_uninitializes(self, monkeypatch):
        from lyncui.platform.windows import window_manager as wm_mod

        mgr = object.__new__(wm_mod.WindowsWindowManager)
        mgr._taskbar_list = 123
        mgr._com_initialized = True
        mgr._com_thread_id = wm_mod.current_thread_id()

        released = []
        com_released = []
        monkeypatch.setattr(mgr, "_release_com", lambda ptr: released.append(ptr))
        monkeypatch.setattr(
            wm_mod, "release_com_apartment", lambda: com_released.append(1) or True
        )

        mgr.cleanup()
        mgr.cleanup()  # 幂等

        assert released == [123]
        assert com_released == [1]
        assert mgr._taskbar_list is None
        assert mgr._com_initialized is False

    def test_cleanup_on_non_com_thread_skips_com_operations(self, monkeypatch):
        """错误线程不直接调用 COM Release / CoUninitialize（未定义行为）"""
        from lyncui.platform.windows import window_manager as wm_mod

        mgr = object.__new__(wm_mod.WindowsWindowManager)
        mgr._taskbar_list = 123
        mgr._com_initialized = True
        mgr._com_thread_id = -1  # 与当前线程不同

        released = []
        com_released = []
        monkeypatch.setattr(mgr, "_release_com", lambda ptr: released.append(ptr))
        monkeypatch.setattr(
            wm_mod, "release_com_apartment", lambda: com_released.append(1) or True
        )

        mgr.cleanup()

        assert released == []
        assert com_released == []
        assert mgr._taskbar_list is None
        assert mgr._com_initialized is False

    def test_shutdown_window_manager_resets_singleton(self, monkeypatch):
        from lyncui.platform.windows import window as win_mod

        cleaned = []
        fake = SimpleNamespace(cleanup=lambda: cleaned.append(1))
        monkeypatch.setattr(win_mod, "_window_manager_instance", fake)

        win_mod.shutdown_window_manager()

        assert cleaned == [1]
        assert win_mod._window_manager_instance is None
