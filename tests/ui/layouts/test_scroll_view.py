"""ScrollView 单子滚动视口测试

覆盖：
1. 默认属性与滚动条模式
2. 垂直/水平布局、padding、无界父约束
3. 滚动偏移烤入子组件位置、clamping
4. 滚动条 overlay 与命中
5. 滚轮滚动 / SCROLL 事件 / ScrollController
6. 隐藏子组件与无界尺寸守卫
"""

import pytest

from lyncui.core.events import EventType, MouseEvent, MouseInputEvent
from lyncui.ui import (
    BoxConstraints,
    Column,
    Component,
    ListView,
    Scrollbar,
    ScrollbarMode,
    ScrollController,
    ScrollDirection,
    ScrollPhysics,
    ScrollView,
    Window,
)


class _FixedChild(Component):
    def __init__(self, width=50, height=30):
        super().__init__()
        self._pref_w = width
        self._pref_h = height

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints):
        w = max(constraints.min_width, min(self._pref_w, constraints.max_width))
        h = max(constraints.min_height, min(self._pref_h, constraints.max_height))
        self.width = w
        self.height = h
        return (w, h)


class _InfiniteChild(Component):
    """主轴/交叉轴都返回 inf 的病态子组件（验证守卫不产生 inf 内容尺寸）"""

    def layout(self, constraints):
        self.width = float("inf")
        self.height = float("inf")
        return (float("inf"), float("inf"))


class TestScrollViewBasics:
    def test_defaults(self):
        sv = ScrollView()
        assert sv.scroll_direction == ScrollDirection.VERTICAL
        assert sv.physics == ScrollPhysics.CLAMPING
        assert sv.scrollbar_mode == ScrollbarMode.THUMB_ONLY
        assert sv.scrollbar is not None
        assert sv.scroll_offset == 0
        assert sv.max_scroll == 0
        assert sv.child is None

    def test_scrollbar_mode_never_has_no_scrollbar(self):
        sv = ScrollView(scrollbar_mode="never")
        assert sv.scrollbar is None

    def test_scrollbar_mode_switch_creates_scrollbar_lazily(self):
        sv = ScrollView(scrollbar_mode="never")
        sv.scrollbar_mode = "always"
        assert sv.scrollbar is not None
        assert sv.scrollbar.mode == ScrollbarMode.ALWAYS
        sv.scrollbar_mode = "never"
        assert sv.scrollbar is None

    def test_enum_setters(self):
        sv = ScrollView(scrollbar_mode="always")
        sv.scroll_direction = "horizontal"
        assert sv.scroll_direction == ScrollDirection.HORIZONTAL
        assert sv.scrollbar.orientation == ScrollDirection.HORIZONTAL
        sv.scroll_direction = ScrollDirection.VERTICAL
        assert sv.scrollbar.orientation == ScrollDirection.VERTICAL
        sv.physics = "clamping"
        assert sv.physics == ScrollPhysics.CLAMPING

    def test_child_property_replaces_content(self):
        first = _FixedChild(100, 100)
        second = _FixedChild(50, 50)
        sv = ScrollView(child=first, scrollbar_mode="never")
        assert sv.child is first
        sv.child = second
        assert sv.child is second
        assert second in sv._children
        assert first not in sv._children

    def test_direction_change_resets_offset(self):
        sv = ScrollView(child=_FixedChild(800, 800), scrollbar_mode="always")
        sv.layout(BoxConstraints(0, 500, 0, 300))
        sv.scroll_offset = 100
        sv.scroll_direction = "horizontal"
        assert sv.scroll_offset == 0


class TestScrollViewLayout:
    def test_empty_fills_viewport(self):
        sv = ScrollView(scrollbar_mode="never")
        w, h = sv.layout(BoxConstraints(0, 500, 0, 300))
        assert (w, h) == (500, 300)
        assert sv.max_scroll == 0

    def test_vertical_child_scrolls(self):
        child = _FixedChild(100, 800)
        sv = ScrollView(child=child, scrollbar_mode="never")
        w, h = sv.layout(BoxConstraints(0, 500, 0, 300))
        assert (w, h) == (500, 300)
        assert sv._content_size == 800
        assert sv.max_scroll == 500
        assert child.offset_y == 0

    def test_vertical_offset_baked_into_child(self):
        child = _FixedChild(100, 800)
        sv = ScrollView(child=child, scrollbar_mode="never")
        sv.layout(BoxConstraints(0, 500, 0, 300))
        sv.scroll_offset = 50
        sv.layout(BoxConstraints(0, 500, 0, 300))
        assert child.offset_y == -50

    def test_vertical_offset_clamped_on_layout(self):
        child = _FixedChild(100, 800)
        sv = ScrollView(child=child, scrollbar_mode="never")
        sv.layout(BoxConstraints(0, 500, 0, 300))
        sv.scroll_offset = 10_000
        sv.layout(BoxConstraints(0, 500, 0, 300))
        assert sv.scroll_offset == 500

    def test_vertical_padding(self):
        child = _FixedChild(100, 300)
        sv = ScrollView(child=child, padding=10, scrollbar_mode="never")
        sv.layout(BoxConstraints(0, 300, 0, 100))
        assert child.offset_x == 10
        assert child.offset_y == 10
        assert sv._content_size == 320
        assert sv.max_scroll == 220

    def test_vertical_narrow_cross_axis(self):
        child = _FixedChild(800, 100)
        sv = ScrollView(child=child, scrollbar_mode="never")
        sv.layout(BoxConstraints(0, 300, 0, 500))
        assert child.width == 300
        assert sv.max_scroll == 0

    def test_no_overflow_no_scroll(self):
        child = _FixedChild(100, 100)
        sv = ScrollView(child=child)
        sv.layout(BoxConstraints(0, 500, 0, 300))
        assert sv.max_scroll == 0

    def test_unbounded_parent_wraps_content(self):
        child = _FixedChild(100, 400)
        sv = ScrollView(child=child, padding=10, scrollbar_mode="never")
        w, h = sv.layout(BoxConstraints.expand())
        assert (w, h) == (120, 420)
        assert sv.max_scroll == 0

    def test_hidden_child_collapses_to_padding(self):
        child = _FixedChild(100, 800)
        child.visible = False
        sv = ScrollView(child=child, padding=10, scrollbar_mode="never")
        sv.layout(BoxConstraints(0, 500, 0, 300))
        assert sv._content_size == 20
        assert sv.max_scroll == 0

    def test_infinite_child_size_guard(self):
        sv = ScrollView(child=_InfiniteChild(), scrollbar_mode="never")
        w, h = sv.layout(BoxConstraints(0, 400, 0, 300))
        assert (w, h) == (400, 300)
        assert sv._content_size == 300
        assert sv.max_scroll == 0

    def test_column_content_gets_unbounded_main_axis(self):
        col = Column(children=[_FixedChild(100, 120), _FixedChild(100, 120)])
        sv = ScrollView(child=col, scrollbar_mode="never")
        sv.layout(BoxConstraints(0, 500, 0, 200))
        assert col.height == 240
        assert sv.max_scroll == 40

    def test_horizontal_child_scrolls(self):
        child = _FixedChild(800, 100)
        sv = ScrollView(child=child, scroll_direction="horizontal", scrollbar_mode="never")
        w, h = sv.layout(BoxConstraints(0, 300, 0, 200))
        assert (w, h) == (300, 200)
        assert sv._content_size == 800
        assert sv.max_scroll == 500
        sv.scroll_offset = 50
        sv.layout(BoxConstraints(0, 300, 0, 200))
        assert child.offset_x == -50

    def test_horizontal_offset_baked_into_child(self):
        child = _FixedChild(800, 100)
        sv = ScrollView(child=child, padding=5, scroll_direction="horizontal", scrollbar_mode="never")
        sv.layout(BoxConstraints(0, 300, 0, 200))
        sv.scroll_offset = 45
        sv.layout(BoxConstraints(0, 300, 0, 200))
        assert child.offset_x == -40
        assert child.offset_y == 5


class TestScrollbarOverlay:
    def test_vertical_scrollbar_overlays_right_edge(self):
        child = _FixedChild(100, 800)
        sv = ScrollView(child=child, scrollbar_mode="always")
        sv.layout(BoxConstraints(0, 500, 0, 300))
        assert sv.scrollbar.offset_x == 500 - 8
        assert sv.scrollbar.offset_y == 0
        assert sv.scrollbar.height == 300
        assert sv.scrollbar.content_size == 800
        assert sv.scrollbar.viewport_size == 300

    def test_horizontal_scrollbar_overlays_bottom(self):
        child = _FixedChild(800, 100)
        sv = ScrollView(child=child, scroll_direction="horizontal", scrollbar_mode="always")
        sv.layout(BoxConstraints(0, 300, 0, 200))
        assert sv.scrollbar.offset_y == 200 - 8
        assert sv.scrollbar.width == 300
        assert sv.scrollbar.content_size == 800
        assert sv.scrollbar.viewport_size == 300

    def test_vertical_scrollbar_does_not_reserve_width(self):
        child = _FixedChild(493, 800)
        sv = ScrollView(child=child, scrollbar_mode="always")
        sv.layout(BoxConstraints(0, 500, 0, 300))
        assert child.width == 493

    def test_no_scroll_no_dead_strip(self):
        child = _FixedChild(100, 50)
        sv = ScrollView(child=child, scrollbar_mode="always")
        sv.layout(BoxConstraints(0, 500, 0, 300))
        assert sv.max_scroll == 0
        assert sv.find_component_at(496, 10) is sv

    def test_scrollable_strip_hits_scrollbar(self):
        child = _FixedChild(100, 800)
        sv = ScrollView(child=child, scrollbar_mode="always")
        sv.layout(BoxConstraints(0, 500, 0, 300))
        assert sv.find_component_at(496, 10) is sv.scrollbar


class TestScrollViewWheel:
    def _make_vertical(self):
        child = _FixedChild(100, 800)
        sv = ScrollView(child=child, scrollbar_mode="never")
        sv.layout(BoxConstraints(0, 500, 0, 300))
        return sv, child

    def test_wheel_scrolls_down(self):
        sv, _ = self._make_vertical()
        sv._handle_mouse_wheel_event(MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(10, 10, wheel_delta=-120)))
        assert sv.scroll_offset == 40

    def test_wheel_scrolls_up_and_clamps(self):
        sv, _ = self._make_vertical()
        sv.scroll_offset = 20
        sv._handle_mouse_wheel_event(MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(10, 10, wheel_delta=120)))
        assert sv.scroll_offset == 0

    def test_wheel_outside_bounds_ignored(self):
        sv, _ = self._make_vertical()
        sv._handle_mouse_wheel_event(MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(10, 900, wheel_delta=-120)))
        assert sv.scroll_offset == 0

    def test_horizontal_wheel_uses_horizontal_delta(self):
        child = _FixedChild(800, 100)
        sv = ScrollView(child=child, scroll_direction="horizontal", scrollbar_mode="never")
        sv.layout(BoxConstraints(0, 300, 0, 200))
        event = MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(10, 10, wheel_delta_horizontal=120))
        sv._handle_mouse_wheel_event(event)
        assert sv.scroll_offset == 40

    def test_horizontal_shift_wheel_maps_vertical_delta(self):
        child = _FixedChild(800, 100)
        sv = ScrollView(child=child, scroll_direction="horizontal", scrollbar_mode="never")
        sv.layout(BoxConstraints(0, 300, 0, 200))
        # Shift+滚轮下（wheel_delta=-120）：取反为水平 +120 → 右移 40
        event = MouseInputEvent(
            EventType.MOUSE_WHEEL, MouseEvent(10, 10, wheel_delta=-120, shift=True)
        )
        sv._handle_mouse_wheel_event(event)
        assert sv.scroll_offset == 40

    def test_vertical_shift_wheel_does_not_scroll_vertical(self):
        sv, _ = self._make_vertical()
        event = MouseInputEvent(
            EventType.MOUSE_WHEEL, MouseEvent(10, 10, wheel_delta=-120, shift=True)
        )
        sv._handle_mouse_wheel_event(event)
        assert sv.scroll_offset == 0

    def test_shift_wheel_scrolls_horizontal_in_window(self, headless_runner):
        child = _FixedChild(1000, 200)
        sv = ScrollView(child=child, scroll_direction="horizontal", scrollbar_mode="never")
        win = Window(title="T", width=400, height=300, child=sv)
        runner = headless_runner(win)
        runner.pump_frame()
        assert sv.max_scroll == 600

        runner.dispatch_mouse(EventType.MOUSE_WHEEL, 50, 50, wheel_delta=-120, shift=True)
        assert sv.scroll_offset == 40

    def test_wheel_emits_scroll_event(self):
        sv, _ = self._make_vertical()
        received = []
        sv.on(EventType.SCROLL, lambda e: received.append(e))
        sv._handle_mouse_wheel_event(MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(10, 10, wheel_delta=-120)))
        assert len(received) == 1
        scroll = received[0].scroll
        assert scroll.scroll_offset == 40
        assert scroll.max_scroll == 500
        assert scroll.viewport_size == 300
        assert scroll.content_size == 800
        assert scroll.direction == "vertical"

    def test_wheel_scrolls_in_window(self, headless_runner):
        child = _FixedChild(200, 1000)
        sv = ScrollView(child=child, scrollbar_mode="never")
        win = Window(title="T", width=400, height=300, child=sv)
        runner = headless_runner(win)
        runner.pump_frame()
        assert sv.max_scroll == 700

        runner.dispatch_mouse(EventType.MOUSE_WHEEL, 50, 50, wheel_delta=-120)
        assert sv.scroll_offset == 40


class TestScrollViewBothAxes:
    """scroll_direction="both"：两条滚动条贴同一个视口，右下角让位不重叠。"""

    def _make(self, width=1000, height=800, view_w=400, view_h=300):
        child = _FixedChild(width, height)
        sv = ScrollView(child=child, scroll_direction="both", scrollbar_mode="always")
        sv.layout(BoxConstraints(0, view_w, 0, view_h))
        return sv, child

    def test_both_layout_and_max_offsets(self):
        sv, child = self._make()
        assert (sv.width, sv.height) == (400, 300)
        assert (child.offset_x, child.offset_y) == (0, 0)
        assert sv.max_scroll == 500
        assert sv.max_horizontal_scroll == 600

    def test_both_bars_share_the_same_viewport_edges(self):
        sv, _ = self._make()
        vertical = sv.scrollbar
        horizontal = sv.horizontal_scrollbar
        assert vertical is not None and horizontal is not None
        assert vertical.orientation == ScrollDirection.VERTICAL
        assert horizontal.orientation == ScrollDirection.HORIZONTAL

        # 垂直条贴右缘，水平条贴底缘；右下角互相让出 bar_size
        assert (vertical.offset_x, vertical.offset_y) == (400 - 8, 0)
        assert vertical.height == 300 - 8
        assert (horizontal.offset_x, horizontal.offset_y) == (0, 300 - 8)
        assert horizontal.width == 400 - 8

        # 两条滚动条的终点在角落对齐
        assert vertical.offset_y + vertical.height == horizontal.offset_y
        assert horizontal.offset_x + horizontal.width == vertical.offset_x

    def test_both_thumbs_stay_inside_shortened_tracks(self):
        """滚到末端时滑块不得越过让位后的轨道（越界会压到右下角/容器圆角外）。"""
        sv, _ = self._make()
        sv.scroll_offset = sv.max_scroll
        sv.horizontal_scroll_offset = sv.max_horizontal_scroll
        sv.layout(BoxConstraints(0, 400, 0, 300))

        vertical = sv.scrollbar
        horizontal = sv.horizontal_scrollbar
        assert vertical.thumb_rect.y + vertical.thumb_rect.height <= vertical.height
        assert horizontal.thumb_rect.x + horizontal.thumb_rect.width <= horizontal.width
        # 滑块终点也不得越过另一条滚动条让出的角落
        assert vertical.thumb_rect.y + vertical.thumb_rect.height <= horizontal.offset_y
        assert horizontal.thumb_rect.x + horizontal.thumb_rect.width <= vertical.offset_x

    def test_both_single_axis_overflow_keeps_full_edge(self):
        child = _FixedChild(1000, 100)
        sv = ScrollView(child=child, scroll_direction="both", scrollbar_mode="always")
        sv.layout(BoxConstraints(0, 400, 0, 300))
        assert sv.max_scroll == 0
        assert sv.max_horizontal_scroll == 600
        # 垂直条不参与滚动 → 水平条不需要让位，占满底边
        assert sv.horizontal_scrollbar.width == 400
        assert sv.horizontal_scrollbar.offset_y == 300 - 8

    def test_both_offsets_bake_into_child(self):
        sv, child = self._make()
        sv.scroll_offset = 120
        sv.horizontal_scroll_offset = 80
        sv.layout(BoxConstraints(0, 400, 0, 300))
        assert child.offset_y == -120
        assert child.offset_x == -80

    def test_both_wheel_scrolls_each_axis(self):
        sv, _ = self._make()
        sv._handle_mouse_wheel_event(
            MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(10, 10, wheel_delta=-120))
        )
        assert sv.scroll_offset == 40
        assert sv.horizontal_scroll_offset == 0

        sv._handle_mouse_wheel_event(
            MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(10, 10, wheel_delta_horizontal=120))
        )
        assert sv.horizontal_scroll_offset == 40
        assert sv.scroll_offset == 40

    def test_both_shift_wheel_scrolls_horizontally_only(self):
        sv, _ = self._make()
        sv._handle_mouse_wheel_event(
            MouseInputEvent(
                EventType.MOUSE_WHEEL, MouseEvent(10, 10, wheel_delta=-120, shift=True)
            )
        )
        assert sv.horizontal_scroll_offset == 40
        assert sv.scroll_offset == 0

    def test_both_clamps_both_axes(self):
        sv, _ = self._make()
        sv.scroll_offset = 10_000
        sv.horizontal_scroll_offset = 10_000
        sv.layout(BoxConstraints(0, 400, 0, 300))
        assert sv.scroll_offset == 500
        assert sv.horizontal_scroll_offset == 600

    def test_both_controllers(self):
        child = _FixedChild(1000, 800)
        vertical_ctl = ScrollController()
        horizontal_ctl = ScrollController()
        sv = ScrollView(
            child=child,
            scroll_direction="both",
            controller=vertical_ctl,
            horizontal_controller=horizontal_ctl,
            scrollbar_mode="never",
        )
        sv.layout(BoxConstraints(0, 400, 0, 300))

        vertical_ctl.jump_to(120)
        horizontal_ctl.jump_to(80)
        assert sv.scroll_offset == 120
        assert sv.horizontal_scroll_offset == 80
        assert vertical_ctl.offset == 120
        assert horizontal_ctl.offset == 80

    def test_both_scroll_events_carry_axis_direction(self):
        sv, _ = self._make()
        received = []
        sv.on(EventType.SCROLL, lambda e: received.append(e.scroll))

        sv._handle_mouse_wheel_event(
            MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(10, 10, wheel_delta=-120))
        )
        sv._handle_mouse_wheel_event(
            MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(10, 10, wheel_delta_horizontal=120))
        )
        assert [e.direction for e in received] == ["vertical", "horizontal"]
        assert received[0].scroll_offset == 40
        assert received[1].scroll_offset == 40

    def test_both_bars_hit_test(self):
        sv, _ = self._make()
        assert sv.find_component_at(396, 100) is sv.scrollbar
        assert sv.find_component_at(100, 296) is sv.horizontal_scrollbar
        # 右下角已互相让位，不归任一滚动条
        assert sv.find_component_at(396, 296) is sv.child

    def test_switch_to_both_rebuilds_bars(self):
        sv = ScrollView(child=_FixedChild(1000, 800), scrollbar_mode="always")
        assert sv.horizontal_scrollbar is None
        sv.scroll_direction = "both"
        assert sv.scrollbar is not None
        assert sv.horizontal_scrollbar is not None
        sv.layout(BoxConstraints(0, 400, 0, 300))
        assert sv.horizontal_scrollbar.width == 400 - 8

    def test_switch_from_both_to_vertical_removes_horizontal_bar(self):
        sv, _ = self._make()
        sv.scroll_direction = "vertical"
        assert sv.scrollbar is not None
        assert sv.horizontal_scrollbar is None


class TestScrollDirectionBothValidation:
    """BOTH 仅 ScrollView 支持，其余滚动组件明确拒绝而非静默当水平处理。"""

    def test_list_view_rejects_both(self):
        with pytest.raises(ValueError):
            ListView(scroll_direction="both")

    def test_list_view_runtime_rejects_both(self):
        lv = ListView()
        with pytest.raises(ValueError):
            lv.scroll_direction = "both"

    def test_scrollbar_rejects_both(self):
        with pytest.raises(ValueError):
            Scrollbar(orientation="both")

    def test_scrollbar_runtime_rejects_both(self):
        bar = Scrollbar()
        with pytest.raises(ValueError):
            bar.orientation = "both"


class TestScrollControllerIntegration:
    def test_controller_jump_to_and_end(self):
        child = _FixedChild(100, 800)
        ctl = ScrollController()
        sv = ScrollView(child=child, controller=ctl, scrollbar_mode="never")
        sv.layout(BoxConstraints(0, 500, 0, 300))

        assert ctl.has_clients
        received = []
        ctl.on_scroll(received.append)

        ctl.jump_to(120)
        assert sv.scroll_offset == 120
        assert received == [120]

        ctl.scroll_to_end()
        assert sv.scroll_offset == 500

        ctl.jump_to(10_000)
        assert sv.scroll_offset == 500

    def test_controller_detach(self):
        ctl = ScrollController()
        sv = ScrollView(controller=ctl)
        assert ctl.has_clients
        sv.controller = None
        assert not ctl.has_clients
