"""锚定浮层放置协议测试（T2.2）

覆盖：
- 纯几何解析：四方向 / 翻转 / 夹取 / offset / 锚点缺失；
- OverlayLayer 锚定布局：面板尺寸由内容决定、resize 跟随、match_anchor_width；
- 命中裁剪：锚定条目只命中面板矩形，非 barrier 外点落到内容区；
- 点击外部关闭：dismiss 条目消费 MOUSE_DOWN，barrier / 非 dismiss 条目不受影响；
- 条目元数据 / Window.show_overlay 的 placement 透传。
"""

import pytest

from lyncui.core.events import EventType
from lyncui.ui import BoxConstraints, Component, Container, Padding, Window
from lyncui.ui.overlay import (
    OverlayPlacement,
    OverlaySide,
    resolve_overlay_position,
)


class _Probe(Component):
    """固定首选尺寸的最小叶子组件。"""

    def __init__(self, preferred=(10, 10), **kwargs):
        super().__init__(**kwargs)
        self._preferred = preferred
        self.outside_presses = []

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(*self._preferred)
        return (self.width, self.height)

    def render(self, context):
        return

    def _on_overlay_outside_press(self, x, y):
        self.outside_presses.append((x, y))
        self.visible = False
        self.request_layout()


def _make_window(headless_runner, width=320, height=240):
    win = Window(title="placement", width=width, height=height)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


def _anchor_at(win, x, y, size=(80, 24)):
    """把锚点放到窗口 (x, y)：Padding 定位，BaseLayer 把 Padding 放在 (0, 0)。"""
    anchor = _Probe(preferred=size)
    holder = Padding(padding=(x, y, 0, 0), child=anchor)
    win.add_child(holder)
    return anchor, holder


@pytest.mark.characterization
class TestResolvePosition:
    def test_bottom_places_below_anchor(self):
        x, y, side = resolve_overlay_position(
            anchor_rect=(10, 10, 100, 20),
            panel_size=(120, 80),
            container_size=(400, 300),
        )
        assert (x, y, side) == (10, 30, OverlaySide.BOTTOM)

    def test_top_places_above_anchor(self):
        x, y, side = resolve_overlay_position(
            anchor_rect=(100, 200, 100, 20),
            panel_size=(120, 80),
            container_size=(400, 300),
            preferred_side=OverlaySide.TOP,
        )
        assert (x, y, side) == (100, 120, OverlaySide.TOP)

    def test_right_and_left_place_beside_anchor(self):
        right = resolve_overlay_position(
            anchor_rect=(100, 50, 80, 24),
            panel_size=(120, 80),
            container_size=(400, 300),
            preferred_side="right",
        )
        left = resolve_overlay_position(
            anchor_rect=(250, 50, 80, 24),
            panel_size=(120, 80),
            container_size=(400, 300),
            preferred_side="left",
        )
        assert right == (180, 50, OverlaySide.RIGHT)
        assert left == (130, 50, OverlaySide.LEFT)

    def test_flip_bottom_to_top_when_bottom_space_is_insufficient(self):
        x, y, side = resolve_overlay_position(
            anchor_rect=(10, 220, 100, 20),
            panel_size=(120, 80),
            container_size=(400, 300),
        )
        assert (x, y, side) == (10, 140, OverlaySide.TOP)

    def test_flip_disabled_keeps_preferred_side(self):
        _x, y, side = resolve_overlay_position(
            anchor_rect=(10, 220, 100, 20),
            panel_size=(120, 80),
            container_size=(400, 300),
            flip=False,
            clamp=False,
        )
        assert (y, side) == (240, OverlaySide.BOTTOM)

    def test_clamp_keeps_panel_inside_window(self):
        x, y, side = resolve_overlay_position(
            anchor_rect=(350, 250, 40, 20),
            panel_size=(100, 80),
            container_size=(400, 300),
            flip=False,
        )
        assert (x, y, side) == (296, 216, OverlaySide.BOTTOM)

    def test_offset_moves_away_from_anchor(self):
        bottom = resolve_overlay_position(
            anchor_rect=(10, 10, 100, 20),
            panel_size=(120, 80),
            container_size=(400, 300),
            offset=(5, 6),
        )
        top = resolve_overlay_position(
            anchor_rect=(10, 200, 100, 20),
            panel_size=(120, 80),
            container_size=(400, 300),
            preferred_side=OverlaySide.TOP,
            offset=(5, 6),
        )
        assert bottom == (15, 36, OverlaySide.BOTTOM)
        assert top == (15, 114, OverlaySide.TOP)

    def test_missing_anchor_falls_back_to_margin(self):
        assert resolve_overlay_position(
            anchor_rect=None,
            panel_size=(120, 80),
            container_size=(400, 300),
            margin=4,
        ) == (4, 4, OverlaySide.BOTTOM)

    def test_invalid_configuration_raises(self):
        with pytest.raises(ValueError):
            OverlaySide.coerce("diagonal")
        with pytest.raises(ValueError):
            OverlayPlacement(anchor=None, offset=(1, 2, 3))
        with pytest.raises(ValueError):
            OverlayPlacement(anchor=None, margin=-1)


@pytest.mark.characterization
class TestPlacementLayout:
    def test_panel_size_comes_from_content_and_anchor_position(self, headless_runner):
        win, runner = _make_window(headless_runner)
        anchor, _holder = _anchor_at(win, 20, 30)
        panel = _Probe(preferred=(120, 80))
        placement = OverlayPlacement(anchor=anchor, preferred_side=OverlaySide.BOTTOM)

        win.show_overlay(panel, layer="dropdown", placement=placement)
        runner.pump_frame()

        assert (panel.offset_x, panel.offset_y) == (20, 54)
        assert (panel.width, panel.height) == (120, 80)
        layer = win.overlay_host.layer_for(panel)
        assert (layer.width, layer.height) == (win.width, win.height)
        assert (layer.offset_x, layer.offset_y) == (0, 0)
        assert layer.placement is placement

    def test_resize_recomputes_anchor_position_and_clamps(self, headless_runner):
        win, runner = _make_window(headless_runner)
        anchor, _holder = _anchor_at(win, 20, 30)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=anchor, preferred_side=OverlaySide.BOTTOM),
        )
        runner.pump_frame()
        assert (panel.offset_x, panel.offset_y) == (20, 54)

        runner.resize(160, 100)
        runner.pump_frame()

        # 窗口高度不足：bottom 位置被夹取到 margin 内（100 - 80 - 4 = 16）
        assert (panel.offset_x, panel.offset_y) == (20, 16)
        assert (panel.width, panel.height) == (120, 80)

    def test_flip_when_anchor_near_bottom(self, headless_runner):
        win, runner = _make_window(headless_runner)
        anchor, _holder = _anchor_at(win, 20, 180)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=anchor, preferred_side=OverlaySide.BOTTOM),
        )
        runner.pump_frame()

        assert (panel.offset_x, panel.offset_y) == (20, 100)

    def test_match_anchor_width_uses_tight_panel_width(self, headless_runner):
        win, runner = _make_window(headless_runner)
        anchor, _holder = _anchor_at(win, 20, 30)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=anchor, match_anchor_width=True),
        )
        runner.pump_frame()

        assert (panel.width, panel.height) == (80, 80)
        assert (panel.offset_x, panel.offset_y) == (20, 54)

    def test_anchor_movement_repositions_panel(self, headless_runner):
        win, runner = _make_window(headless_runner)
        anchor, holder = _anchor_at(win, 20, 30)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=anchor, preferred_side=OverlaySide.BOTTOM),
        )
        runner.pump_frame()
        assert panel.offset_y == 54

        holder.padding = (20, 60, 0, 0)
        runner.pump_frame()

        assert panel.offset_y == 84

    def test_placement_without_anchor_uses_margin(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=None, margin=8),
        )
        runner.pump_frame()

        assert (panel.offset_x, panel.offset_y) == (8, 8)


class _UnclippedProbe(_Probe):
    """命中不自我裁剪的组件：验证锚定层强制裁剪到面板矩形。"""

    def find_component_at(self, x, y):
        return self if self.visible else None


@pytest.mark.characterization
class TestAnchoredHitClipping:
    def test_hit_only_covers_panel_rectangle(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=320, height=240)
        win.add_child(content)
        anchor = _Probe(preferred=(80, 24))
        win.add_child(anchor)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=anchor, preferred_side=OverlaySide.BOTTOM),
        )
        runner.pump_frame()

        assert win.find_component_at(10, 30) is panel
        # 面板矩形外、非 barrier → 落到内容区
        assert win.find_component_at(200, 200) is content

    def test_panel_component_cannot_extend_hit_area(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=320, height=240)
        win.add_child(content)
        anchor = _Probe(preferred=(80, 24))
        win.add_child(anchor)
        panel = _UnclippedProbe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=anchor),
        )
        runner.pump_frame()

        assert win.find_component_at(10, 30) is panel
        assert win.find_component_at(200, 200) is content

    def test_barrier_still_blocks_outside_panel(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=320, height=240)
        win.add_child(content)
        anchor = _Probe(preferred=(80, 24))
        win.add_child(anchor)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="modal",
            placement=OverlayPlacement(anchor=anchor),
        )
        runner.pump_frame()

        assert win.find_component_at(200, 200) is None


@pytest.mark.characterization
class TestOutsidePress:
    def test_dismissible_panel_passes_outside_press_through(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=320, height=240)
        content_events = []
        content.on(EventType.MOUSE_DOWN, lambda event: content_events.append("down"))
        win.add_child(content)
        anchor = _Probe(preferred=(80, 24))
        win.add_child(anchor)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=anchor),
            dismiss_on_outside_click=True,
        )
        runner.pump_frame()

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 200, 200)

        assert panel.outside_presses == [(200, 200)]
        assert panel.visible is False
        assert content_events == ["down"]

    def test_consume_outside_press_option_swallows_event(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=320, height=240)
        content_events = []
        content.on(EventType.MOUSE_DOWN, lambda event: content_events.append("down"))
        win.add_child(content)
        anchor = _Probe(preferred=(80, 24))
        win.add_child(anchor)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=anchor),
            dismiss_on_outside_click=True,
            consume_outside_press=True,
        )
        runner.pump_frame()

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 200, 200)

        assert panel.outside_presses == [(200, 200)]
        assert panel.visible is False
        assert content_events == []

    def test_inside_panel_click_is_routed_normally(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=320, height=240)
        content_events = []
        content.on(EventType.MOUSE_DOWN, lambda event: content_events.append("down"))
        win.add_child(content)
        anchor = _Probe(preferred=(80, 24))
        win.add_child(anchor)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=anchor),
            dismiss_on_outside_click=True,
        )
        runner.pump_frame()

        # 锚点直接作为内容组件 → 位于 (0, 0)；面板夹取到 margin 后覆盖 (10, 30)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 10, 30)

        assert panel.outside_presses == []
        assert content_events == []

    def test_anchor_press_is_not_outside(self, headless_runner):
        """点击锚点（触发器）不消费事件：继续正常路由，浮层保持打开。"""
        win, runner = _make_window(headless_runner)
        content = Container(width=320, height=240)
        win.add_child(content)
        anchor, _holder = _anchor_at(win, 20, 30)
        anchor_events = []
        anchor.on(EventType.MOUSE_DOWN, lambda event: anchor_events.append("down"))
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=anchor),
            dismiss_on_outside_click=True,
        )
        runner.pump_frame()

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 60, 42)  # 锚点矩形内

        assert panel.outside_presses == []
        assert panel.visible is True
        assert anchor_events == ["down"]

    def test_barrier_panel_does_not_dismiss_on_outside_press(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=320, height=240)
        content_events = []
        content.on(EventType.MOUSE_DOWN, lambda event: content_events.append("down"))
        win.add_child(content)
        anchor = _Probe(preferred=(80, 24))
        win.add_child(anchor)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="modal",
            placement=OverlayPlacement(anchor=anchor),
            dismiss_on_outside_click=True,
        )
        runner.pump_frame()

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 200, 200)

        assert panel.outside_presses == []
        assert panel.visible is True
        assert content_events == []

    def test_non_dismissible_panel_falls_through(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=320, height=240)
        content_events = []
        content.on(EventType.MOUSE_DOWN, lambda event: content_events.append("down"))
        win.add_child(content)
        anchor = _Probe(preferred=(80, 24))
        win.add_child(anchor)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=anchor),
        )
        runner.pump_frame()

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 200, 200)

        assert panel.outside_presses == []
        assert content_events == ["down"]


class TestPlacementPassthrough:
    def test_entry_and_layer_receive_placement(self, headless_runner):
        win, runner = _make_window(headless_runner)
        anchor, _holder = _anchor_at(win, 20, 30)
        panel = _Probe(preferred=(120, 80))
        placement = OverlayPlacement(anchor=anchor, preferred_side="top")

        win.show_overlay(
            panel,
            layer="dropdown",
            placement=placement,
            dismiss_on_outside_click=True,
        )
        runner.pump_frame()

        entry = win.overlay_host._get_entry(panel)
        assert entry.placement is placement
        assert entry.dismiss_on_outside_click is True
        assert win.overlay_host.layer_for(panel).placement is placement

    def test_push_accepts_placement_directly(self, headless_runner):
        win, runner = _make_window(headless_runner)
        anchor, _holder = _anchor_at(win, 20, 30)
        panel = _Probe(preferred=(120, 80))
        placement = OverlayPlacement(anchor=anchor)

        win.show_overlay(
            panel,
            layer="dropdown",
            owner=win,
            placement=placement,
            dismiss_on_outside_click=True,
        )
        runner.pump_frame()

        assert win.overlay_host._get_entry(panel).placement is placement
        assert win.overlay_host.layer_for(panel).placement is placement
        assert (panel.offset_x, panel.offset_y) == (20, 54)


class _SideProbe(_Probe):
    """记录 OverlayLayer 解析出的实际放置方向。"""

    def __init__(self, preferred=(10, 10), **kwargs):
        super().__init__(preferred=preferred, **kwargs)
        self.resolved_sides = []

    def on_overlay_side_resolved(self, side):
        self.resolved_sides.append(side)


class TestCrossAxisAlignment:
    def test_center_aligns_cross_axis_for_all_sides(self):
        top = resolve_overlay_position(
            anchor_rect=(100, 200, 100, 20),
            panel_size=(60, 40),
            container_size=(400, 300),
            preferred_side=OverlaySide.TOP,
            cross_axis_align="center",
        )
        bottom = resolve_overlay_position(
            anchor_rect=(100, 20, 100, 20),
            panel_size=(60, 40),
            container_size=(400, 300),
            cross_axis_align="center",
        )
        left = resolve_overlay_position(
            anchor_rect=(300, 100, 40, 40),
            panel_size=(60, 30),
            container_size=(400, 300),
            preferred_side=OverlaySide.LEFT,
            cross_axis_align="center",
        )
        right = resolve_overlay_position(
            anchor_rect=(100, 100, 40, 40),
            panel_size=(60, 30),
            container_size=(400, 300),
            preferred_side=OverlaySide.RIGHT,
            cross_axis_align="center",
        )
        assert (top[0], top[1]) == (120, 160)
        assert (bottom[0], bottom[1]) == (120, 40)
        assert (left[0], left[1]) == (240, 105)
        assert (right[0], right[1]) == (140, 105)

    def test_end_alignment_and_aliases(self):
        x, y, _side = resolve_overlay_position(
            anchor_rect=(100, 20, 100, 20),
            panel_size=(60, 40),
            container_size=(400, 300),
            cross_axis_align="right",
        )
        assert (x, y) == (140, 40)
        with pytest.raises(ValueError):
            resolve_overlay_position(
                anchor_rect=(0, 0, 10, 10),
                panel_size=(5, 5),
                container_size=(100, 100),
                cross_axis_align="middle",
            )
        with pytest.raises(ValueError):
            OverlayPlacement(anchor=None, cross_axis_align="middle")

    def test_placement_carries_cross_axis_align(self, headless_runner):
        win, runner = _make_window(headless_runner)
        anchor, _holder = _anchor_at(win, 20, 200)
        panel = _Probe(preferred=(60, 40))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(
                anchor=anchor, preferred_side="top", cross_axis_align="center"
            ),
        )
        runner.pump_frame()

        # 锚点 (20, 200, 80, 24)，面板 60 宽 → 水平居中于 20 + (80 - 60) / 2
        assert panel.offset_x == 30
        assert panel.offset_y == 200 - 40


class TestAnchorRectProvider:
    def test_provider_overrides_component_anchor(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=320, height=240)
        win.add_child(content)
        panel = _Probe(preferred=(120, 80))
        placement = OverlayPlacement(
            anchor=None,
            anchor_rect_provider=lambda: (60.0, 40.0, 0.0, 0.0),
            preferred_side="bottom",
            cross_axis_align="center",
        )
        win.show_overlay(panel, layer="dropdown", placement=placement)
        runner.pump_frame()

        # 点锚点 (60, 40) + 居中 → 面板左侧被夹取到 margin
        assert (panel.offset_x, panel.offset_y) == (4, 40)

    def test_provider_none_falls_back_to_margin(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=None, anchor_rect_provider=lambda: None, margin=8),
        )
        runner.pump_frame()

        assert (panel.offset_x, panel.offset_y) == (8, 8)


class TestResolvedSideNotification:
    def test_layer_notifies_child_and_records_flipped_side(self, headless_runner):
        win, runner = _make_window(headless_runner)
        anchor, _holder = _anchor_at(win, 20, 180)
        panel = _SideProbe(preferred=(120, 80))
        win.show_overlay(
            panel,
            layer="dropdown",
            placement=OverlayPlacement(anchor=anchor, preferred_side=OverlaySide.BOTTOM),
        )
        runner.pump_frame()

        layer = win.overlay_host.layer_for(panel)
        assert layer.resolved_side == OverlaySide.TOP
        assert panel.resolved_sides == [OverlaySide.TOP]


def test_tooltip_and_popover_position_aliases_are_overlay_side():
    """A4：方向枚举只保留 OverlaySide，旧名是类型别名。"""
    from lyncui.ui import PopoverPosition, TooltipPosition

    assert TooltipPosition is OverlaySide
    assert PopoverPosition is OverlaySide
    assert OverlaySide.TOP.opposite is OverlaySide.BOTTOM
