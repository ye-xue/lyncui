"""Phase 6.3: App 多窗口失败路径。

覆盖：
- on_ready 抛异常：open() 回滚 App 注册、销毁平台窗口、释放 renderer 与主题监听
- attach 阶段失败（register_root_component 抛异常）：同样回滚且不残留注册
- WM_DESTROY 在 close() 期间同步到达：清理/注销/renderer shutdown 各一次
- 平台先销毁、后调用 close()：不重复释放
- 事件回调内 quit() 重入：run() 正常退出，close_all / shutdown_system 各一次
"""

import pytest

from lyncui import App, Text
from lyncui.core import get_current_app
from lyncui.platform.headless import HeadlessMessageLoop, HeadlessRenderer, HeadlessRunner
from lyncui.theme import theme_manager


class _FakePlatformWindow:
    _next_handle = 73000

    def __init__(self, *args, **kwargs):
        _FakePlatformWindow._next_handle += 1
        self.handle = _FakePlatformWindow._next_handle
        self.destroy_calls = 0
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
        pass

    def destroy(self):
        self.destroy_calls += 1


class _FailingAttachPlatformWindow(_FakePlatformWindow):
    def register_root_component(self, component):
        raise RuntimeError("attach boom")


class _DestroyNotifyingPlatformWindow(_FakePlatformWindow):
    window = None

    def destroy(self):
        super().destroy()
        if self.window is not None:
            self.window._on_destroy()


class _CountingRenderer:
    def __init__(self):
        self.cleanup_calls = []
        self.shutdown_calls = 0

    def cleanup(self, hwnd):
        self.cleanup_calls.append(hwnd)

    def shutdown(self):
        self.shutdown_calls += 1


def _patch_window_factories(monkeypatch, platform_window_cls, platform_windows, renderers):
    import lyncui.ui.window.window as window_mod

    def make_platform_window(*args, **kwargs):
        window = platform_window_cls()
        platform_windows.append(window)
        return window

    def make_renderer(*args, **kwargs):
        renderer = _CountingRenderer()
        renderers.append(renderer)
        return renderer

    monkeypatch.setattr(window_mod, "PlatformWindow", make_platform_window)
    monkeypatch.setattr(window_mod, "PlatformRenderer", make_renderer)


def test_on_ready_failure_rolls_back_registration_and_resources(monkeypatch):
    platform_windows = []
    renderers = []
    _patch_window_factories(monkeypatch, _FakePlatformWindow, platform_windows, renderers)

    app = App(quit_on_last_window_closed=False, message_loop=HeadlessMessageLoop())
    calls = []

    def failing_on_ready(window):
        calls.append(window)
        raise RuntimeError("on_ready boom")

    win = app.create_window(open=False, title="bad", on_ready=failing_on_ready)
    try:
        with pytest.raises(RuntimeError, match="on_ready boom"):
            win.open()

        assert calls == [win]
        assert win._closed is True
        assert win.is_open is False
        assert win.hwnd is None
        assert app.windows == ()
        assert app.active_window is None
        assert platform_windows[0].destroy_calls == 1
        assert renderers[0].cleanup_calls == [platform_windows[0].handle]
        assert renderers[0].shutdown_calls == 1
        assert win._on_theme_changed not in theme_manager._listeners

        # 失败回滚不应破坏 App：后续窗口仍可正常打开/关闭
        good = app.create_window(title="good", width=120, height=80, child=Text("ok"))
        try:
            assert good.is_open is True
            assert app.windows == (good,)
        finally:
            good.close()
    finally:
        win.close()
        app.shutdown()


def test_attach_failure_rolls_back_without_registration(monkeypatch):
    platform_windows = []
    renderers = []
    _patch_window_factories(monkeypatch, _FailingAttachPlatformWindow, platform_windows, renderers)

    app = App(quit_on_last_window_closed=False, message_loop=HeadlessMessageLoop())
    win = app.create_window(open=False, title="bad-attach")
    try:
        with pytest.raises(RuntimeError, match="attach boom"):
            win.open()

        assert win._closed is True
        assert app.windows == ()
        assert platform_windows[0].destroy_calls == 1
        assert renderers[0].cleanup_calls == [platform_windows[0].handle]
        assert renderers[0].shutdown_calls == 1
        assert win._on_theme_changed not in theme_manager._listeners
    finally:
        win.close()
        app.shutdown()


def test_wm_destroy_during_close_cleans_up_once(monkeypatch):
    platform_windows = []
    renderers = []
    _patch_window_factories(monkeypatch, _DestroyNotifyingPlatformWindow, platform_windows, renderers)

    app = App(quit_on_last_window_closed=False, message_loop=HeadlessMessageLoop())
    win = app.create_window(open=False, title="race")
    win.open()
    fake_platform = platform_windows[0]
    fake_platform.window = win
    renderer = win._renderer

    try:
        win.close()

        assert fake_platform.destroy_calls == 1
        assert renderer.cleanup_calls == [fake_platform.handle]
        assert renderer.shutdown_calls == 1
        assert win._destroyed is True
        assert win._closed is True
        assert app.windows == ()
        assert win._on_theme_changed not in theme_manager._listeners

        # 重复销毁 / 重复 close 均不再释放
        win._on_destroy()
        win.close()
        assert renderer.shutdown_calls == 1
        assert fake_platform.destroy_calls == 1
    finally:
        app.shutdown()


def test_platform_destroy_before_close_is_not_repeated(monkeypatch):
    platform_windows = []
    renderers = []
    _patch_window_factories(monkeypatch, _FakePlatformWindow, platform_windows, renderers)

    app = App(quit_on_last_window_closed=False, message_loop=HeadlessMessageLoop())
    win = app.create_window(open=False, title="destroy-first")
    win.open()
    renderer = win._renderer
    fake_platform = platform_windows[0]

    try:
        win._on_destroy()

        assert fake_platform.destroy_calls == 0  # 平台已销毁，Window 不再调用 destroy
        assert renderer.cleanup_calls == [fake_platform.handle]
        assert renderer.shutdown_calls == 1
        assert app.windows == ()

        win.close()
        assert fake_platform.destroy_calls == 0
        assert renderer.shutdown_calls == 1
    finally:
        app.shutdown()


def test_quit_from_event_callback_shuts_down_once(monkeypatch):
    import lyncui.platform as platform_mod

    shutdown_calls = []
    monkeypatch.setattr(platform_mod, "shutdown_system", lambda: shutdown_calls.append(1))

    app = App(message_loop=HeadlessMessageLoop())
    win = app.create_window(
        open=False,
        title="quit",
        width=100,
        height=80,
        child=Text("x"),
        renderer=HeadlessRenderer(),
    )
    runner = HeadlessRunner(win)
    runner.setup()
    app.attach_window(win)

    try:
        app.event_loop.post_event(lambda: app.quit(7))

        code = app.run()

        assert code == 7
        assert shutdown_calls == [1]
        assert app.is_shutdown is True
        assert win._closed is True
        assert app.windows == ()
        assert app._message_loop.calls.count("stop") == 1

        # shutdown 后再 quit/shutdown 不重复释放
        app.quit()
        app.shutdown()
        assert shutdown_calls == [1]
        assert get_current_app() is None
    finally:
        runner.teardown()
