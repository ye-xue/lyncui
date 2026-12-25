"""P1-2: 平台层与 UI 根组件解耦（IRootHost 窄接口）测试

覆盖：
- Window 实现 IRootHost 协议
- 平台层只通过公开接口驱动 UI（源码扫描：platform/windows/ 不出现 UI 私有协议名）
- on_paint_requested / on_animation_timer / on_timer / on_pointer_leave / on_capture_lost
- attach_platform / detach_platform 公开接入（headless 无私有属性注入）
"""

from pathlib import Path

from lyncui.core.events import EventType, WindowEvent, WindowInputEvent
from lyncui.platform import IRootHost
from lyncui.ui import Window


class _FakePlatformWindow:
    def __init__(self):
        self.handle = 777
        self.invalidate_calls = 0
        self.root_component = None

    def register_root_component(self, component):
        self.root_component = component

    def invalidate_rect(self, rect=None):
        self.invalidate_calls += 1


class TestRootHostInterface:
    def test_window_implements_iroothost(self):
        win = Window(title="Host", width=200, height=150)
        assert isinstance(win, IRootHost)

    def test_on_paint_requested_delegates_to_paint(self, monkeypatch):
        win = Window(title="Host", width=200, height=150)
        calls = []
        monkeypatch.setattr(win, "_on_paint", lambda hwnd: calls.append(hwnd))

        win.on_paint_requested(123)

        assert calls == [123]

    def test_dispatch_event_posts_to_event_loop(self):
        win = Window(title="Host", width=200, height=150)
        received = []
        win.handle_event = lambda event: received.append(event)  # type: ignore[method-assign]
        event = WindowInputEvent(EventType.WINDOW_CLOSE, WindowEvent())

        win.dispatch_event(event)
        assert received == []

        win.event_loop.process_events()
        assert received == [event]

    def test_on_animation_timer_resets_flag_and_invalidates(self):
        win = Window(title="Host", width=200, height=150)
        fake = _FakePlatformWindow()
        win._platform_window = fake
        win._frame_scheduled = True

        win.on_animation_timer()

        assert win._frame_scheduled is False
        assert fake.invalidate_calls == 1

    def test_on_animation_timer_without_platform_window(self):
        win = Window(title="Host", width=200, height=150)
        win._frame_scheduled = True

        win.on_animation_timer()  # 不应抛异常

        assert win._frame_scheduled is False

    def test_on_timer_delegates(self, monkeypatch):
        win = Window(title="Host", width=200, height=150)
        received = []
        monkeypatch.setattr(win, "_on_timer", lambda timer_id: received.append(timer_id))

        win.on_timer(5)

        assert received == [5]

    def test_on_pointer_leave_posts_to_event_loop(self):
        win = Window(title="Host", width=200, height=150)
        called = []
        win.handle_mouse_leave = lambda: called.append(1)  # type: ignore[method-assign]

        win.on_pointer_leave()
        assert called == []  # 先投递
        win.event_loop.process_events()
        assert called == [1]

    def test_on_capture_lost_posts_to_event_loop(self):
        win = Window(title="Host", width=200, height=150)
        called = []
        win.handle_capture_lost = lambda: called.append(1)  # type: ignore[method-assign]

        win.on_capture_lost()
        win.event_loop.process_events()

        assert called == [1]


class TestPlatformSourceDoesNotTouchPrivateProtocol:
    """验收：platform/windows/ 不再出现 UI 私有协议名"""

    _FORBIDDEN = ["_on_paint", "_frame_scheduled", "_on_timer", "handle_mouse_leave", "handle_capture_lost"]

    def test_platform_windows_source_clean(self):
        import lyncui.platform.windows as windows_pkg

        windows_dir = Path(windows_pkg.__file__).parent
        for path in windows_dir.glob("*.py"):
            source = path.read_text(encoding="utf-8")
            for name in self._FORBIDDEN:
                assert name not in source, f"{path.name} 仍引用 UI 私有协议: {name}"


class TestAttachPlatform:
    def test_attach_platform_binds_and_registers(self):
        win = Window(title="Attach", width=200, height=150)
        original_renderer = win.renderer
        fake = _FakePlatformWindow()
        new_renderer = object()

        previous = win.attach_platform(fake, new_renderer)

        assert win._platform_window is fake
        assert win.hwnd == fake.handle
        assert win.renderer is new_renderer
        assert fake.root_component is win
        assert win._is_mounted is True
        assert previous == (None, None, original_renderer)

    def test_detach_platform_restores_previous_binding(self):
        win = Window(title="Attach", width=200, height=150)
        original_renderer = win.renderer
        fake = _FakePlatformWindow()
        win.attach_platform(fake, object())

        win.detach_platform()

        assert win._platform_window is None
        assert win.hwnd is None
        assert win.renderer is original_renderer
        assert win._is_mounted is False

    def test_attach_detach_round_trip_when_already_bound(self):
        """headless 二次接入：detach 恢复第一次 attach 的绑定"""
        win = Window(title="Attach", width=200, height=150)
        first = _FakePlatformWindow()
        win.attach_platform(first)

        second = _FakePlatformWindow()
        win.attach_platform(second)
        assert win._platform_window is second

        win.detach_platform()
        assert win._platform_window is first
        assert win.hwnd == first.handle

        win.detach_platform()
        assert win._platform_window is None

    def test_attach_with_injected_renderer_keeps_caller_ownership(self):
        """注入 renderer 归调用方：attach 后窗口不得 shutdown 它，detach 恢复原所有权"""
        win = Window(title="Attach", width=200, height=150)
        original_renderer = win.renderer
        fake = _FakePlatformWindow()
        injected = object()

        win.attach_platform(fake, injected)
        assert win._owns_renderer is False
        # object 没有 shutdown：若窗口误判所有权会在此抛 AttributeError
        win._shutdown_owned_renderer()

        win.detach_platform()
        assert win.renderer is original_renderer
        assert win._owns_renderer is True


class TestHeadlessUsesPublicApi:
    def test_runner_setup_and_teardown_via_public_api(self):
        from lyncui.platform.headless import HeadlessRunner

        win = Window(title="Headless", width=200, height=150)
        original_renderer = win.renderer
        runner = HeadlessRunner(win)

        runner.setup()
        assert win._platform_binding is not None
        assert win._platform_window is runner.headless_window

        runner.teardown()
        assert win._platform_window is None
        assert win.renderer is original_renderer

    def test_pump_frame_uses_public_paint_entry(self, headless_runner):
        from lyncui.ui import Text

        win = Window(title="Headless", width=200, height=150, child=Text(text="hello"))
        runner = headless_runner(win)
        ctx = runner.pump_frame()

        assert "hello" in ctx.texts()
