"""窗口级服务基础设施（O3.1）

- ``WindowServices`` 懒创建、per-window 隔离、可注入、dispose 幂等；
- ``OverlayService`` 封装 adopt/release/dispose（owner 默认 Window）；
- 无模块级单例。
"""

from lyncui.ui import Container, Window
from lyncui.ui.services import OverlayService


class _FakeService(OverlayService):
    def __init__(self, window):
        super().__init__(window)
        self.dispose_calls = 0
        self.adopted = []
        self.timer_alive = False

    def on_dispose(self):
        self.dispose_calls += 1
        self.timer_alive = False


def _make_window(headless_runner, content=None):
    win = Window(title="services", width=320, height=240, child=content)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestWindowServicesContainer:
    def test_lazy_creation_and_identity(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        calls = []
        win._services.register_factory("fake", lambda window: calls.append(window) or _FakeService(window))

        service = win._services.get("fake")
        assert isinstance(service, _FakeService)
        assert calls == [win]
        assert win._services.get("fake") is service  # 只创建一次
        assert win._services.get("missing") is None

    def test_two_windows_are_isolated(self, headless_runner):
        win_a, _ = _make_window(headless_runner)
        win_b = Window(title="services-b", width=320, height=240)
        try:
            win_a._services.register_factory("fake", _FakeService)
            win_b._services.register_factory("fake", _FakeService)
            service_a = win_a._services.get("fake")
            service_b = win_b._services.get("fake")
            assert service_a is not service_b
            assert service_a.window is win_a
            assert service_b.window is win_b
        finally:
            win_b.close()

    def test_inject_fake_replaces_factory_instance(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        win._services.register_factory("fake", _FakeService)
        fake = _FakeService(win)
        win._services.set("fake", fake)

        assert win._services.get("fake") is fake
        win._services.set("fake", None)
        assert win._services.get("fake") is not fake

    def test_dispose_is_idempotent_and_clears(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        service = _FakeService(win)
        win._services.set("fake", service)

        win._services.dispose()
        win._services.dispose()

        assert service.dispose_calls == 1
        assert win._services.is_closed is True
        assert win._services.get("fake") is None

    def test_no_module_level_singleton(self):
        import types

        import lyncui.ui.services as services_pkg

        # 子模块允许存在（services.message 等），但不得有模块级服务实例
        assert not hasattr(services_pkg, "default_service")
        assert not hasattr(services_pkg, "instance")
        if hasattr(services_pkg, "message"):
            assert isinstance(services_pkg.message, types.ModuleType)


class TestServiceHostWrappers:
    def test_adopt_release_dispose(self, headless_runner):
        win, runner = _make_window(headless_runner)
        service = _FakeService(win)
        panel = Container(width=30, height=20)

        handle = service.adopt(panel, layer="tooltip")
        runner.pump_frame()
        assert handle.is_open is True
        assert win.overlay_host.layer_for(panel) is not None
        assert panel.logical_parent is win  # owner 默认 Window

        service.release(panel)
        assert panel.visible is False
        assert win.overlay_host.layer_for(panel) is not None

        service.adopt(panel, layer="tooltip")
        service.dispose(panel)
        assert win.overlay_host.layer_for(panel) is None


class TestWindowTeardown:
    def test_window_close_disposes_services(self, headless_runner):
        win, runner = _make_window(headless_runner)
        service = _FakeService(win)
        service.timer_alive = True
        win._services.set("fake", service)
        panel = service.adopt(Container(width=20, height=20), layer="tooltip")
        runner.pump_frame()
        assert panel.is_open if hasattr(panel, "is_open") else True

        win.close()

        assert service.dispose_calls == 1
        assert service.timer_alive is False
        assert win._services.is_closed is True


class TestOwnerDefault:
    def test_service_adopt_owner_defaults_to_window(self, headless_runner):
        win, runner = _make_window(headless_runner)
        service = _FakeService(win)
        panel = Container(width=10, height=10)
        service.adopt(panel, layer="popover")
        runner.pump_frame()
        assert panel.logical_parent is win

    def test_explicit_owner_used(self, headless_runner):
        from lyncui.ui import Column, Text

        page = Column(children=[Text("page")])
        win, runner = _make_window(headless_runner, page)
        service = _FakeService(win)
        panel = Container(width=10, height=10)
        service.adopt(panel, layer="popover", owner=page)
        runner.pump_frame()
        assert panel.logical_parent is page
