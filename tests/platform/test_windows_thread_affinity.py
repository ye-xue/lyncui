"""T3.4: UI 线程亲和性守卫 / COM 套间集中管理 / 全屏与销毁幂等测试。

覆盖：
- 渲染器关键绘制方法在非 UI 线程被断言拒绝
- 窗口关键方法在非 UI 线程被断言拒绝
- COM 套间按线程引用计数（同一线程只在首次/末次调用初始化和反初始化）
- exit_fullscreen 不再使用 time.sleep 阻塞消息循环
- WindowsWindow.destroy 幂等（真实窗口冒烟）
"""

import sys
import threading
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows platform tests",
)


def _run_in_thread(fn) -> list:
    errors = []

    def target():
        try:
            fn()
        except BaseException as exc:
            errors.append(exc)

    thread = threading.Thread(target=target)
    thread.start()
    thread.join(timeout=5)
    assert not thread.is_alive()
    return errors


class TestUiThreadAssertions:
    def test_renderer_paint_rejects_non_ui_thread(self):
        from lyncui.platform.windows.d2d_renderer import D2DRenderer

        renderer = object.__new__(D2DRenderer)
        renderer._ui_thread_id = threading.get_ident()

        errors = _run_in_thread(lambda: renderer.begin_paint(1))

        assert len(errors) == 1
        assert isinstance(errors[0], AssertionError)
        assert "UI thread" in str(errors[0])

    def test_window_mutation_rejects_non_ui_thread(self):
        from lyncui.platform.windows.window import WindowsWindow

        window = object.__new__(WindowsWindow)
        window._ui_thread_id = threading.get_ident()
        window._hwnd = 1

        errors = _run_in_thread(window.show)

        assert len(errors) == 1
        assert isinstance(errors[0], AssertionError)
        assert "UI thread" in str(errors[0])

    def test_guard_is_noop_without_owner_thread_id(self):
        from lyncui.platform.windows.threading_support import assert_ui_thread

        # 半初始化对象（测试桩）没有 _ui_thread_id：不做校验
        assert_ui_thread(SimpleNamespace(), "any_method")


class TestComApartmentRefcount:
    def test_acquire_release_balanced_per_thread(self, monkeypatch):
        from lyncui.platform.windows import threading_support as ts

        calls = {"init": 0, "uninit": 0}

        class FakeOle32:
            @staticmethod
            def CoInitializeEx(*_args):
                calls["init"] += 1
                return 1  # S_FALSE：已初始化，仍需配对 CoUninitialize

            @staticmethod
            def CoUninitialize():
                calls["uninit"] += 1

        monkeypatch.setattr(ts, "ole32", FakeOle32())
        results = {}

        def work():
            results["a1"] = ts.acquire_com_apartment()
            results["a2"] = ts.acquire_com_apartment()
            results["r1"] = ts.release_com_apartment()
            results["r2"] = ts.release_com_apartment()
            results["r3"] = ts.release_com_apartment()

        thread = threading.Thread(target=work)
        thread.start()
        thread.join(timeout=5)

        assert not thread.is_alive()
        assert results == {"a1": True, "a2": True, "r1": True, "r2": True, "r3": False}
        assert calls == {"init": 1, "uninit": 1}


class TestExitFullscreenNonBlocking:
    def test_exit_fullscreen_does_not_sleep(self, monkeypatch):
        import time

        from lyncui.platform.windows import window as win_mod

        window = object.__new__(win_mod.WindowsWindow)
        window._ui_thread_id = win_mod.current_thread_id()
        window._hwnd = 1
        window._fullscreen_state = {
            "style": 0x00CF0000,
            "ex_style": 0,
            "rect": win_mod.wintypes.RECT(10, 20, 130, 120),
        }

        monkeypatch.setattr(win_mod, "_SetWindowLong", lambda *args: 0)
        monkeypatch.setattr(win_mod.user32, "ShowWindow", lambda *args: 1)
        monkeypatch.setattr(win_mod.user32, "SetWindowPos", lambda *args: 1)
        monkeypatch.setattr(win_mod.user32, "GetWindowRect", lambda *args: 1)
        monkeypatch.setattr(win_mod.user32, "InvalidateRect", lambda *args: 1)

        def fail_sleep(*args, **kwargs):
            raise AssertionError("exit_fullscreen must not block the UI thread with sleep")

        monkeypatch.setattr(time, "sleep", fail_sleep)

        window.exit_fullscreen()

        assert window._fullscreen_state is None


class TestRealWindowSmoke:
    def test_real_window_destroy_is_idempotent(self):
        from lyncui.platform.windows.window import WindowsWindow

        try:
            window = WindowsWindow("LyncUI T3.4 smoke", 120, 80)
        except RuntimeError as exc:
            pytest.skip(f"real window creation unavailable: {exc}")

        hwnd = window.handle
        assert hwnd

        window.destroy()
        assert window.handle is None

        # 第二次 destroy 不再向失效句柄发送消息
        window.destroy()
        assert window.handle is None
