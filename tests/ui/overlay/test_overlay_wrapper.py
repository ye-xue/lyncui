"""声明式 ``Overlay`` 包装器（O2.1）

- ``Overlay(layer=...)`` 把 child 采用到最近宿主的命名层；
- ``Overlay(layer=None)`` 时 child 内联（包装器透明、参与布局/命中）；
- context 保留在调用方作用域；
- child / layer 变化时重入；unmount 销毁 child；
- ``Overlay.of`` 在嵌套宿主中返回最近宿主。
"""

from lyncui.core import create_context, use_context
from lyncui.ui import (
    BoxConstraints,
    Column,
    Component,
    Overlay,
    SizedBox,
    Text,
    Window,
)
from lyncui.ui.overlay import OverlayHost

CTX = create_context("default")


class _Box(Component):
    def __init__(self, preferred=(60, 30), name="box", **kwargs):
        super().__init__(**kwargs)
        self._preferred = preferred
        self.name = name
        self.unmount_count = 0

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(*self._preferred)
        return (self.width, self.height)

    def render(self, context):
        return

    def on_unmount(self):
        self.unmount_count += 1
        super().on_unmount()

    def __repr__(self):
        return f"_Box({self.name})"


class _ContextProbe(_Box):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.ctx_value = None

    def on_mount(self):
        super().on_mount()
        self.ctx_value = use_context(CTX)


def _make_window(headless_runner, content=None):
    win = Window(title="overlay-wrapper", width=400, height=300, child=content)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestDeclarativeOverlay:
    def test_child_is_adopted_into_layer(self, headless_runner):
        child = _Box()
        page = Column(children=[Text("page"), Overlay(layer="tooltip", child=child)])
        win, runner = _make_window(headless_runner, page)
        runner.pump_frame()

        layer = win.overlay_host.layer_for(child)
        assert layer is not None and layer.name == "tooltip"
        assert child.visible is True
        assert child in win.overlay_host.active_overlay_components()
        assert win.overlay_host._get_entry(child).owner is not None

    def test_overlay_itself_is_zero_size(self, headless_runner):
        child = _Box()
        overlay = Overlay(layer="tooltip", child=child)
        win, runner = _make_window(headless_runner, Column(children=[Text("page"), overlay]))
        runner.pump_frame()

        assert (overlay.width, overlay.height) == (0, 0)
        assert win.find_component_at(5, 5) is child

    def test_inline_mode_is_transparent(self, headless_runner):
        child = _Box(preferred=(80, 40))
        overlay = Overlay(child=child)  # layer=None → inline
        win, runner = _make_window(headless_runner, Column(children=[Text("page"), overlay]))
        runner.pump_frame()

        assert overlay.effective_layer is None
        assert win.overlay_host.layer_for(child) is None
        assert child.parent is overlay
        assert (overlay.width, overlay.height) == (80, 40)
        # 内联内容参与命中（页面 Column 中位于 Text 之下）
        assert win.find_component_at(10, 30) is child

    def test_context_is_preserved(self, headless_runner):
        from lyncui.ui import Provider

        probe = _ContextProbe()
        page = Column(children=[Text("page"), Overlay(layer="tooltip", child=probe)])
        provider = Provider(context=CTX, value="provided", child=lambda: page)
        _win, runner = _make_window(headless_runner, provider)
        runner.pump_frame()

        assert probe.ctx_value == "provided"


class TestOverlayReconfiguration:
    def test_child_change_disposes_old_and_adopts_new(self, headless_runner):
        first = _Box(name="first")
        overlay = Overlay(layer="tooltip", child=first)
        page = Column(children=[Text("page"), overlay])
        win, runner = _make_window(headless_runner, page)
        runner.pump_frame()
        assert first.unmount_count == 0

        second = _Box(name="second")
        overlay.child = second
        runner.pump_frame()

        assert first.unmount_count == 1
        assert win.overlay_host.layer_for(first) is None
        layer = win.overlay_host.layer_for(second)
        assert layer is not None and layer.name == "tooltip"
        assert win.overlay_host._entry_count == 1

    def test_layer_change_readopts_child(self, headless_runner):
        child = _Box()
        overlay = Overlay(layer="tooltip", child=child)
        page = Column(children=[Text("page"), overlay])
        win, runner = _make_window(headless_runner, page)
        runner.pump_frame()

        overlay.layer = "modal"
        runner.pump_frame()

        layer = win.overlay_host.layer_for(child)
        assert layer is not None and layer.name == "modal"
        assert win.overlay_host._entry_count == 1

    def test_switch_to_inline_and_back(self, headless_runner):
        child = _Box()
        overlay = Overlay(layer="tooltip", child=child)
        page = Column(children=[Text("page"), overlay])
        win, runner = _make_window(headless_runner, page)
        runner.pump_frame()

        overlay.layer = None  # 显式内联
        runner.pump_frame()
        assert win.overlay_host.layer_for(child) is None
        assert child.parent is overlay

        overlay.layer = "popover"
        runner.pump_frame()
        layer = win.overlay_host.layer_for(child)
        assert layer is not None and layer.name == "popover"

    def test_unmount_disposes_adopted_child(self, headless_runner):
        child = _Box()
        overlay = Overlay(layer="tooltip", child=child)
        page = Column(children=[Text("page"), overlay])
        win, runner = _make_window(headless_runner, page)
        runner.pump_frame()

        win.remove_child(page)
        runner.pump_frame()

        assert child.unmount_count == 1
        assert win.overlay_host.layer_for(child) is None


class TestOverlayHostResolution:
    def test_overlay_of_returns_nearest_host(self, headless_runner):
        inner_host = OverlayHost(layers=["tooltip"])
        host_content = Column(children=[])
        inner_host.add_child(host_content)
        outer_page = Column(children=[SizedBox(width=160, height=120, child=inner_host)])
        _win, runner = _make_window(headless_runner, outer_page)

        child = _Box()
        overlay = Overlay(layer="tooltip", child=child)
        host_content.add_child(overlay)
        runner.pump_frame()

        assert Overlay.of(child) is inner_host
        assert inner_host.layer_for(child) is not None

    def test_missing_host_raises_for_mounted_overlay(self):
        child = _Box()
        overlay = Overlay(layer="tooltip", child=child)
        page = Column(children=[overlay])  # 不挂到 Window：没有任何 OverlayHost

        try:
            page.mount()
        except RuntimeError as exc:
            assert "OverlayHost" in str(exc)
        else:  # pragma: no cover
            raise AssertionError("缺少 OverlayHost 时应抛 RuntimeError")
