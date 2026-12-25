"""P0-4: 窗口销毁路径生命周期测试

覆盖：
- close() 是唯一销毁入口且幂等（重复调用不重复销毁/退出）
- close() 只做窗口级 renderer.cleanup，不释放进程级 renderer.shutdown
- on_close handler 返回 False 时窗口不关闭；返回 True 时只调用一次
- run() 退出时统一 close() + renderer.shutdown() 各一次
- _on_destroy 幂等、不释放进程级资源、不销毁全局 system 单例
"""

from lyncui.core.events import EventType, WindowEvent, WindowInputEvent
from lyncui.ui import Window


class _FakePlatformWindow:
    def __init__(self, *args, **kwargs):
        self.handle = 4242
        self.destroy_calls = 0
        self.show_calls = 0
        self.set_icon_calls = 0
        self.root_component = None

    def register_root_component(self, component):
        self.root_component = component

    def show(self):
        self.show_calls += 1

    def set_icon(self, icon, width=0, height=0):
        self.set_icon_calls += 1
        return True

    def set_title_bar_visible(self, visible):
        pass

    def set_corner_radius(self, radius):
        pass

    def destroy(self):
        self.destroy_calls += 1

    def set_size(self, width, height):
        pass

    def get_size(self):
        return (100, 100)

    def get_dpi_scale(self):
        return 1.0


class _FakeMessageLoop:
    def __init__(self):
        self.stop_calls = 0

    def pump(self):
        return False

    def wake(self):
        pass

    def drain(self):
        return False

    def stop(self):
        self.stop_calls += 1

    def close(self):
        pass


class _FakeRenderer:
    def __init__(self):
        self.cleanup_calls = []
        self.shutdown_calls = 0

    def cleanup(self, hwnd):
        self.cleanup_calls.append(hwnd)

    def shutdown(self):
        self.shutdown_calls += 1


def _make_window():
    win = Window(title="CloseLifecycle", width=200, height=150)
    fake_pw = _FakePlatformWindow()
    fake_renderer = _FakeRenderer()
    win._platform_window = fake_pw
    win.hwnd = fake_pw.handle
    win._renderer = fake_renderer
    return win, fake_pw, fake_renderer


def _close_event():
    return WindowInputEvent(EventType.WINDOW_CLOSE, WindowEvent())


class TestCloseIdempotent:
    def test_close_twice_destroys_once(self):
        win, fake_pw, fake_renderer = _make_window()
        win.close()
        win.close()

        assert fake_pw.destroy_calls == 1
        assert fake_renderer.cleanup_calls == [4242]
        assert win._platform_window is None
        assert win.hwnd is None

    def test_close_releases_owned_renderer_once(self):
        """窗口 close 只释放自有 renderer；进程级 system 由 App 负责"""
        win, fake_pw, fake_renderer = _make_window()
        win.close()
        assert fake_renderer.shutdown_calls == 1

    def test_close_does_not_shutdown_injected_renderer(self):
        fake_renderer = _FakeRenderer()
        win = Window(title="Injected", width=200, height=150, renderer=fake_renderer)
        fake_pw = _FakePlatformWindow()
        win._platform_window = fake_pw
        win.hwnd = fake_pw.handle

        win.close()

        assert fake_renderer.cleanup_calls == [4242]
        assert fake_renderer.shutdown_calls == 0


class TestCloseHandler:
    def test_on_close_false_prevents_close(self):
        win, fake_pw, fake_renderer = _make_window()
        win.on_close(lambda: False)

        win.handle_event(_close_event())

        assert win._platform_window is fake_pw
        assert win.hwnd == 4242
        assert fake_pw.destroy_calls == 0
        assert fake_renderer.cleanup_calls == []

    def test_on_close_true_allows_close_and_called_once(self):
        win, fake_pw, fake_renderer = _make_window()
        calls = []
        win.on_close(lambda: calls.append(1) or True)

        win.handle_event(_close_event())

        assert calls == [1]
        assert fake_pw.destroy_calls == 1
        assert win._platform_window is None

    def test_handler_kept_in_ui_layer(self):
        """关闭策略归 UI 层：handler 只保存在 Window，不转发给平台窗口"""
        win, fake_pw, fake_renderer = _make_window()

        def handler():
            return True

        win.on_close(handler)
        assert win._close_handler is handler

        win.remove_close_handler()
        assert win._close_handler is None

    def test_removed_handler_restores_default_close(self):
        win, fake_pw, fake_renderer = _make_window()
        win.on_close(lambda: False)
        win.remove_close_handler()

        win.handle_event(_close_event())

        assert fake_pw.destroy_calls == 1
        assert win._platform_window is None


class TestRunShutdownPath:
    def test_run_shutdowns_renderer_once_and_closes(self, monkeypatch):
        import lyncui.platform as platform_mod
        import lyncui.ui.window.window as window_mod

        system_shutdown_calls = []
        monkeypatch.setattr(platform_mod, "shutdown_system", lambda: system_shutdown_calls.append(1))

        win = Window(title="RunExit", width=200, height=150)
        fake_pw = _FakePlatformWindow()
        fake_renderer = _FakeRenderer()
        fake_loop = _FakeMessageLoop()
        win._renderer = fake_renderer

        monkeypatch.setattr(window_mod, "PlatformWindow", lambda *a, **k: fake_pw)
        monkeypatch.setattr(platform_mod, "get_message_loop", lambda: fake_loop)
        monkeypatch.setattr(win.event_loop, "run", lambda: None)

        win.run()

        assert fake_pw.destroy_calls == 1
        assert fake_loop.stop_calls == 1
        assert fake_renderer.shutdown_calls == 1
        assert system_shutdown_calls == [1]
        assert win._platform_window is None

        # 生命周期内重复 close 不产生额外销毁
        win.close()
        assert fake_pw.destroy_calls == 1
        assert fake_renderer.shutdown_calls == 1


class TestOnDestroyPath:
    def test_on_destroy_idempotent_and_releases_owned_renderer(self):
        win, fake_pw, fake_renderer = _make_window()

        win._on_destroy()
        win._on_destroy()

        assert fake_renderer.cleanup_calls == [4242]
        assert fake_renderer.shutdown_calls == 1
        assert fake_pw.destroy_calls == 0  # _on_destroy 不做窗口销毁（平台已销毁）

    def test_on_destroy_does_not_shutdown_global_system(self, monkeypatch):
        import lyncui.platform as platform_mod

        calls = []
        monkeypatch.setattr(platform_mod, "shutdown_system", lambda: calls.append(1))

        win, fake_pw, fake_renderer = _make_window()
        win._on_destroy()

        assert calls == []
