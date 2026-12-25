"""Phase 6.1: App 压力回归——反复创建/关闭窗口后进程级与窗口级资源归零。

覆盖：
- 50 次 open/close 后每个 renderer 只 cleanup + shutdown 一次（无双重释放）
- 主题监听、定时器、App 窗口注册表、active window、事件队列全部回到基线
- App.shutdown() 只停止消息循环一次，并清除 current app
"""

from lyncui import App, Column, Text
from lyncui.core import get_current_app
from lyncui.platform.headless import HeadlessMessageLoop
from lyncui.theme import theme_manager


class _FakePlatformWindow:
    _next_handle = 71000

    def __init__(self, *args, **kwargs):
        _FakePlatformWindow._next_handle += 1
        self.handle = _FakePlatformWindow._next_handle
        self.destroy_calls = 0
        self.show_calls = 0
        self.root_component = None

    def register_root_component(self, component):
        self.root_component = component

    def set_icon(self, icon, width=0, height=0):
        return True

    def set_title_bar_visible(self, visible):
        pass

    def set_corner_radius(self, radius):
        pass

    def set_position(self, x, y):
        self.position = (x, y)

    def show(self):
        self.show_calls += 1

    def destroy(self):
        self.destroy_calls += 1


class _CountingRenderer:
    def __init__(self):
        self.cleanup_calls = []
        self.shutdown_calls = 0

    def cleanup(self, hwnd):
        self.cleanup_calls.append(hwnd)

    def shutdown(self):
        self.shutdown_calls += 1


def test_repeated_create_close_balances_resources(monkeypatch):
    import lyncui.ui.window.window as window_mod

    renderers = []
    platform_windows = []

    def make_platform_window(*args, **kwargs):
        window = _FakePlatformWindow()
        platform_windows.append(window)
        return window

    def make_renderer(*args, **kwargs):
        renderer = _CountingRenderer()
        renderers.append(renderer)
        return renderer

    monkeypatch.setattr(window_mod, "PlatformWindow", make_platform_window)
    monkeypatch.setattr(window_mod, "PlatformRenderer", make_renderer)

    listeners_before = len(theme_manager._listeners)
    app = App(quit_on_last_window_closed=False, message_loop=HeadlessMessageLoop())

    try:
        for index in range(50):
            win = app.create_window(
                title=f"stress-{index}",
                width=160,
                height=120,
                child=Column(children=[Text(f"window {index}")]),
            )
            assert win.is_open

            # 长间隔定时器：验证 close() 会取消，而不是等它自然到期
            win.timer_manager.set_timer(lambda: None, 60_000)
            hwnd = win.hwnd
            renderer = win._renderer

            win.close()

            assert win._closed is True
            assert win.is_open is False
            assert app.windows == ()
            assert win.timer_manager.get_active_timer_count() == 0
            assert win._on_theme_changed not in theme_manager._listeners
            assert renderer.cleanup_calls == [hwnd]
            assert renderer.shutdown_calls == 1

        assert len(platform_windows) == 50
        assert len(renderers) == 50
        assert all(pw.destroy_calls == 1 for pw in platform_windows)
        assert all(r.shutdown_calls == 1 for r in renderers)
        assert len(theme_manager._listeners) == listeners_before
        assert app.windows == ()
        assert app.active_window is None
        assert app.event_loop.get_stats()["queue_size"] == 0
    finally:
        app.shutdown()

    assert app.is_shutdown is True
    assert app._message_loop.is_stopped is True
    assert app._message_loop.calls.count("stop") == 1
    assert get_current_app() is None
    assert len(theme_manager._listeners) == listeners_before
