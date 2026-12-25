"""Phase 6.1: 窗口反复创建/关闭后 Direct2D 工厂引用计数回到基线。

Window 默认创建自有 renderer；``close()`` 必须归还该实例持有的进程级
D2D/DirectWrite 工厂引用。本用例用真实渲染器 + 假平台窗口（不建 HWND），
验证 50 次开关后 ``_d2d_factory_refcount`` 与基线一致。
"""

import sys

import pytest

from lyncui import App, Text
from lyncui.platform.headless import HeadlessMessageLoop

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Direct2D only",
)


class _FakePlatformWindow:
    _next_handle = 72000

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


def test_repeated_window_close_returns_factory_references(monkeypatch):
    import lyncui.ui.window.window as window_mod
    from lyncui.platform.windows import d2d_renderer as d2d

    if not d2d.DIRECT2D_AVAILABLE:
        pytest.skip("Direct2D / DirectWrite 不可用")

    # 强制真实 D2D 渲染器：CI 以 LYNCUI_BACKEND=headless 运行，默认
    # PlatformRenderer 会解析为 headless 渲染器，不持有 D2D 工厂引用。
    monkeypatch.setattr(window_mod, "PlatformWindow", lambda *a, **k: _FakePlatformWindow())
    monkeypatch.setattr(window_mod, "PlatformRenderer", d2d.D2DRenderer)

    before = d2d._d2d_factory_refcount
    app = App(quit_on_last_window_closed=False, message_loop=HeadlessMessageLoop())

    try:
        for index in range(50):
            win = app.create_window(
                title=f"refcount-{index}",
                width=120,
                height=80,
                child=Text("x"),
            )
            renderer = win._renderer
            assert d2d._d2d_factory_refcount == before + 1

            win.close()

            assert renderer._shutdown_done is True
            assert d2d._d2d_factory_refcount == before
            assert app.windows == ()
    finally:
        app.shutdown()

    assert d2d._d2d_factory_refcount == before
