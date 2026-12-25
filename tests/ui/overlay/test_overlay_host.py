"""OverlayHost 组件与命名层（O1.2）

验收面（TODO O1.2）：

- host / 层约束与 0.7 行为一致：host tight 窗口、层 tight 窗口、
  未锚定子组件 loose + ``(0, 0)``、锚定条目按 placement 落位；
- z 序 = 条目插入序（层名只提供预设，层顺序不决定 z 序）；
- 嵌套 host 的内层浮层只在自身作用域命中/绘制；
- Window 只持有 ``OverlayHost``（旧只读别名已删除）；
- 每条目一个视觉组 token，按插入序绘制/命中。
"""

import pytest

from lyncui.platform.rendering import BASE_LAYER
from lyncui.ui import BoxConstraints, Component, Container, SizedBox, Text, Window
from lyncui.ui.overlay import (
    DEFAULT_LAYERS,
    OverlayHost,
    OverlayLayer,
    OverlayPlacement,
    OverlaySide,
)


class _Probe(Component):
    """记录约束、可固定首选尺寸的最小叶子。"""

    def __init__(self, preferred=(40, 30), **kwargs):
        super().__init__(**kwargs)
        self._preferred = preferred
        self.paint_count = 0
        self.constraints = []

    def layout(self, constraints: BoxConstraints):
        self.constraints.append(
            (
                constraints.min_width,
                constraints.max_width,
                constraints.min_height,
                constraints.max_height,
            )
        )
        self.width, self.height = constraints.constrain(*self._preferred)
        return (self.width, self.height)

    def render(self, context):
        self.paint_count += 1


def _make_window(headless_runner, width=320, height=240):
    win = Window(title="host", width=width, height=240)
    win.width, win.height = width, height
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestWindowUsesHost:
    def test_window_has_single_overlay_host_child(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        assert win._children == [win.overlay_host]
        assert isinstance(win.overlay_host, OverlayHost)
        # O5.1：旧只读别名已删除
        assert not hasattr(win, "overlay_manager")
        assert not hasattr(win, "content_stack")

    def test_default_layers_follow_documentation_order(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        assert win.overlay_host.layer_names[: len(DEFAULT_LAYERS)] == list(DEFAULT_LAYERS)

    def test_content_goes_to_base_layer(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        content = Text("content")
        win.add_child(content)
        assert content.parent is win.overlay_host.base_layer
        assert win.overlay_host.layer_for(content) is None
        assert win.children == [content]

    def test_legacy_layer_aliases_resolve_to_popover(self, headless_runner):
        win, runner = _make_window(headless_runner)
        legacy = Container(width=10, height=10)
        canonical = Container(width=10, height=10)

        win.show_overlay(legacy, layer="dropdown")
        win.show_overlay(canonical, layer="popover")
        runner.pump_frame()

        layer = win.overlay_host.layer_for(legacy)
        # B6：dropdown 不是独立层，与 popover 共享同一层与 z 序
        assert layer is win.overlay_host.layer_for(canonical)
        assert layer.name == "popover"
        assert win.overlay_host.layer_names == list(DEFAULT_LAYERS)
        assert layer.children == [legacy, canonical]

    @pytest.mark.parametrize("alias", ["dropdown", "fixed", "sticky"])
    def test_all_legacy_aliases_share_popover_layer(self, headless_runner, alias):
        win, runner = _make_window(headless_runner)
        panel = Container(width=10, height=10)
        win.show_overlay(panel, layer=alias)
        runner.pump_frame()
        assert win.overlay_host.layer_for(panel).name == "popover"

    def test_legacy_alias_layer_is_canonicalized(self):
        from lyncui.ui.overlay import OverlayHost

        host = OverlayHost(layers=["modal", "popover"])
        layer = host.get_layer("dropdown")
        assert layer.name == "popover"
        assert layer is host.get_layer("popover")


class TestConstraints:
    def test_host_and_layers_are_tight_to_window(self, headless_runner):
        win, runner = _make_window(headless_runner)
        host = win.overlay_host
        panel = _Probe()
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        assert (host.width, host.height) == (win.width, win.height)
        active = [layer for layer in host.layers if layer.children]
        assert active  # 至少 tooltip 层
        for layer in active:
            assert (layer.width, layer.height) == (win.width, win.height)
            assert (layer.offset_x, layer.offset_y) == (0, 0)

    def test_unanchored_child_gets_loose_window_constraints_at_origin(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = _Probe(preferred=(50, 40))
        win.add_child(content)
        panel = _Probe(preferred=(60, 30))
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        for probe in (content, panel):
            min_w, max_w, min_h, max_h = probe.constraints[-1]
            assert (min_w, min_h) == (0, 0)
            assert (max_w, max_h) == (win.width, win.height)
            assert (probe.offset_x, probe.offset_y) == (0, 0)

    def test_anchored_child_is_positioned_by_placement(self, headless_runner):
        win, runner = _make_window(headless_runner)
        anchor = _Probe(preferred=(80, 24))
        win.add_child(anchor)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(
                anchor=anchor, preferred_side=OverlaySide.BOTTOM, clamp=False
            ),
        )
        runner.pump_frame()

        assert (panel.offset_x, panel.offset_y) == (0, 24)
        assert (panel.width, panel.height) == (120, 80)

    def test_resize_relayouts_host_layers_and_children(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = _Probe()
        win.add_child(content)
        panel = _Probe()
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        runner.resize(500, 400)
        runner.pump_frame()

        assert (win.overlay_host.width, win.overlay_host.height) == (500, 400)
        active = [layer for layer in win.overlay_host.layers if layer.children]
        for layer in active:
            assert (layer.width, layer.height) == (500, 400)
        for probe in (content, panel):
            _min_w, max_w, _min_h, max_h = probe.constraints[-1]
            assert (max_w, max_h) == (500, 400)


class TestEntryOrderIsZOrder:
    def test_insertion_order_decides_hit_order(self, headless_runner):
        win, runner = _make_window(headless_runner)
        modal_panel = Container(width=100, height=100)
        tooltip_panel = Container(width=100, height=100)

        # 先入 tooltip，再入 modal：后显示者在上（与层名无关）
        win.show_overlay(tooltip_panel, layer="tooltip")
        win.show_overlay(modal_panel, layer="modal")
        runner.pump_frame()

        assert win.overlays == (tooltip_panel, modal_panel)
        assert win.find_component_at(10, 10) is modal_panel

    def test_to_front_changes_z_order_without_changing_layers(self, headless_runner):
        win, runner = _make_window(headless_runner)
        modal_panel = Container(width=100, height=100)
        tooltip_panel = Container(width=100, height=100)
        win.show_overlay(tooltip_panel, layer="tooltip")
        win.show_overlay(modal_panel, layer="modal")
        runner.pump_frame()
        assert win.find_component_at(10, 10) is modal_panel

        host = win.overlay_host
        layer_names_before = list(host.layer_names)
        host.move_to_front(tooltip_panel)
        runner.pump_frame()

        # 层集合与顺序不变；z 序由条目插入序决定
        assert host.layer_names == layer_names_before
        assert host.layer_for(tooltip_panel).name == "tooltip"
        assert win.find_component_at(10, 10) is tooltip_panel

    def test_within_layer_order_follows_insertion(self, headless_runner):
        win, runner = _make_window(headless_runner)
        first = Container(width=100, height=100)
        second = Container(width=100, height=100)
        win.show_overlay(first, layer="popover")
        win.show_overlay(second, layer="popover")
        runner.pump_frame()

        layer = win.overlay_host.layer_for(first)
        assert layer.children == [first, second]
        assert win.find_component_at(10, 10) is second

        win.overlay_host.move_to_front(first)  # 插入序变化 = z 序变化
        assert win.find_component_at(10, 10) is first


class TestVisualGroups:
    def test_empty_host_declares_only_base(self, headless_runner):
        win, runner = _make_window(headless_runner)
        runner.pump_frame()
        assert win.overlay_host._visual_layers() == [(BASE_LAYER, win.overlay_host.base_layer)]

    def test_one_token_per_entry(self, headless_runner):
        win, runner = _make_window(headless_runner)
        first = Container(width=100, height=100)
        second = Container(width=100, height=100)
        modal = Container(width=100, height=100)
        win.show_overlay(first, layer="tooltip")
        win.show_overlay(second, layer="tooltip")
        win.show_overlay(modal, layer="modal")
        runner.pump_frame()

        tokens = [token for token, _component in win.overlay_host._visual_layers()]
        assert tokens == [BASE_LAYER, first, second, modal]

    def test_hidden_retained_entry_does_not_declare_token(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = Container(width=10, height=10)
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()
        layer = win.overlay_host.layer_for(panel)
        assert panel in [token for token, _component in win.overlay_host._visual_layers()]

        win.overlay_host.release(panel)
        runner.pump_frame()

        assert panel.parent is layer  # 层内保留，实例可复用
        assert panel not in [token for token, _component in win.overlay_host._visual_layers()]


class TestNestedHost:
    def _nested(self, headless_runner):
        win, runner = _make_window(headless_runner)
        inner = OverlayHost(layers=["modal", "tooltip"])
        win.add_child(SizedBox(width=160, height=120, child=inner))
        runner.pump_frame()
        return win, runner, inner

    def test_nested_host_is_ordered_layer_owner(self, headless_runner):
        win, runner, inner = self._nested(headless_runner)
        panel = Container(width=60, height=40)

        inner.adopt(panel, layer="tooltip")
        runner.pump_frame()

        assert inner.layer_for(panel) is not None
        assert inner.layer_for(panel).name == "tooltip"
        # 作用域宿主：沿 logical_parent 找最近 host
        assert OverlayHost.of(panel) is inner
        # 内层浮层只在本层作用域命中
        assert win.find_component_at(10, 10) is panel
        assert win.find_component_at(200, 200) is win

    def test_nested_host_scope_is_constrained_by_parent(self, headless_runner):
        win, runner, inner = self._nested(headless_runner)
        panel = Container(width=60, height=40)
        inner.adopt(panel, layer="tooltip")
        runner.pump_frame()

        assert (inner.width, inner.height) == (160, 120)
        assert (inner.layer_for(panel).width, inner.layer_for(panel).height) == (160, 120)
        # 兄弟内容与外层浮层不受内层影响
        outer_panel = Container(width=300, height=300)
        win.show_overlay(outer_panel, layer="tooltip")
        runner.pump_frame()
        assert win.find_component_at(200, 200) is outer_panel

    def test_nested_host_logical_parent_is_host(self, headless_runner):
        _win, runner, inner = self._nested(headless_runner)
        panel = Container(width=60, height=40)
        inner.adopt(panel, layer="tooltip")
        runner.pump_frame()

        assert panel.logical_parent is inner
        assert panel in inner.logical_children


class TestOverlayLayerComponent:
    def test_layer_children_and_placement_api(self, headless_runner):
        layer = OverlayLayer("tooltip")
        first = _Probe()
        second = _Probe()
        placement = OverlayPlacement(anchor=None, margin=4)

        layer.attach(first)
        layer.attach(second, placement)

        assert layer.children == [first, second]
        assert layer.placement_for(first) is None
        assert layer.placement_for(second) is placement
        assert layer.child is first

        layer.detach(first)
        assert layer.children == [second]
        assert first.parent is None
