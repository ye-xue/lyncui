"""Window.open() 创建期 WindowSpec 与首帧后显示路径测试。"""

from tiny_gui import App, Text
from tiny_gui.platform.headless import HeadlessMessageLoop
from tiny_gui.platform.window import WindowSpec


class _CountingRenderer:
    def __init__(self):
        self.cleanup_calls = []
        self.shutdown_calls = 0

    def cleanup(self, hwnd):
        self.cleanup_calls.append(hwnd)

    def shutdown(self):
        self.shutdown_calls += 1


class _RecordingPlatformWindow:
    instances = []
    handle_base = 86000

    def __init__(self, *args, spec=None, **kwargs):
        self.handle = self.handle_base + len(type(self).instances)
        self.spec = spec
        self.root_component = None
        self.show_calls = 0
        self.first_frame_show_calls = 0
        self.destroy_calls = 0
        self.chrome_calls = []
        self.icon_calls = []
        type(self).instances.append(self)

    def register_root_component(self, component):
        self.root_component = component

    def set_icon(self, *args, **kwargs):
        self.icon_calls.append((args, kwargs))
        return True

    def set_title_bar_visible(self, visible):
        self.chrome_calls.append("title_bar")

    def set_frame_visible(self, visible):
        self.chrome_calls.append("frame")

    def set_corner_radius(self, radius):
        self.chrome_calls.append("corner")

    def set_position(self, x, y):
        self.chrome_calls.append("position")

    def enable_file_drop(self, enabled=True):
        self.chrome_calls.append("file_drop")

    def show(self):
        self.show_calls += 1

    def show_after_first_paint(self):
        self.first_frame_show_calls += 1

    def destroy(self):
        self.destroy_calls += 1


class _RecordingPlatformWindowWithoutDeferredShow(_RecordingPlatformWindow):
    instances = []
    handle_base = 87000
    show_after_first_paint = None  # type: ignore[assignment]


def _open_window_with_fake(monkeypatch, platform_cls, **window_kwargs):
    import tiny_gui.ui.window.window as window_mod

    platform_cls.instances = []
    renderer = _CountingRenderer()
    monkeypatch.setattr(window_mod, "PlatformWindow", lambda *a, **k: platform_cls(*a, **k))
    monkeypatch.setattr(window_mod, "PlatformRenderer", lambda *a, **k: renderer)
    app = App(quit_on_last_window_closed=False, message_loop=HeadlessMessageLoop())
    win = app.create_window(open=False, **window_kwargs)
    win.open()
    return app, win, platform_cls.instances[0]


def test_open_passes_window_spec_and_skips_post_create_chrome(monkeypatch):
    app, win, platform = _open_window_with_fake(
        monkeypatch,
        _RecordingPlatformWindow,
        title="SpecWindow",
        width=320,
        height=240,
        x=42,
        y=58,
        title_bar=False,
        frame=False,
        corner_radius=12,
        child=Text("hi"),
    )
    try:
        spec = platform.spec
        assert isinstance(spec, WindowSpec)
        assert spec.title == "SpecWindow"
        assert (spec.width, spec.height) == (320, 240)
        assert (spec.x, spec.y) == (42, 58)
        assert spec.title_bar is False
        assert spec.frame is False
        assert spec.corner_radius == 12.0

        assert platform.chrome_calls == []
        assert len(platform.icon_calls) == 1
        assert platform.first_frame_show_calls == 1
        assert platform.show_calls == 0
        assert win.is_open
    finally:
        win.close()
        app.shutdown()


def test_open_falls_back_to_show_when_platform_lacks_first_frame_show(monkeypatch):
    app, win, platform = _open_window_with_fake(
        monkeypatch,
        _RecordingPlatformWindowWithoutDeferredShow,
        title="Legacy",
        width=200,
        height=150,
        x=10,
        y=20,
    )
    try:
        assert platform.spec is not None
        assert platform.show_calls == 1
    finally:
        win.close()
        app.shutdown()


def test_open_passes_custom_scale_factor_in_spec(monkeypatch):
    """open() 创建平台窗口时把自定义 scale_factor 传给 WindowSpec。"""
    import tiny_gui.ui.window.window as window_mod

    _RecordingPlatformWindow.instances = []
    renderer = _CountingRenderer()
    monkeypatch.setattr(window_mod, "PlatformWindow", lambda *a, **k: _RecordingPlatformWindow(*a, **k))
    monkeypatch.setattr(window_mod, "PlatformRenderer", lambda *a, **k: renderer)
    app = App(quit_on_last_window_closed=False, message_loop=HeadlessMessageLoop())
    win = app.create_window(open=False, title="Scaled", width=200, height=150)
    win.scale_factor = 1.5
    win.open()
    try:
        assert _RecordingPlatformWindow.instances[0].spec.scale_factor == 1.5
    finally:
        win.close()
        app.shutdown()
