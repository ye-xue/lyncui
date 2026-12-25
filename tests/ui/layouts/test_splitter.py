"""测试 Splitter / SplitterPanel 分割面板组件"""

import pytest

from lyncui.core import create_signal
from lyncui.core.events import EventType, MouseEvent, MouseInputEvent
from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.platform.window import CursorType
from lyncui.ui import BoxConstraints, Splitter, SplitterPanel, Text
from lyncui.ui._metrics import splitter_metrics
from lyncui.ui.enums import SplitterOrientation
from lyncui.ui.layouts.splitter import _chevron_points


def _layout(splitter: Splitter, width: float = 500, height: float = 300):
    splitter.layout(BoxConstraints(0, width, 0, height))
    return splitter


def _mouse(event_type: EventType, x: float, y: float, target) -> MouseInputEvent:
    event = MouseInputEvent(event_type, MouseEvent(int(x), int(y)))
    event.current_target = target
    return event


def _click_bar(bar, local_x: float, local_y: float):
    abs_x, abs_y = bar.get_absolute_position()
    x, y = abs_x + local_x, abs_y + local_y
    bar._on_mouse_down(_mouse(EventType.MOUSE_DOWN, x, y, bar))
    bar._on_mouse_up(_mouse(EventType.MOUSE_UP, x, y, bar))
    bar._on_mouse_click(_mouse(EventType.MOUSE_CLICK, x, y, bar))


def _drag(bar, start: float, end: float):
    horizontal = bar.splitter.orientation == SplitterOrientation.HORIZONTAL
    abs_x, abs_y = bar.get_absolute_position()
    if horizontal:
        start_x, start_y = start, abs_y + 3
        end_x, end_y = end, abs_y + 3
    else:
        start_x, start_y = abs_x + 3, start
        end_x, end_y = abs_x + 3, end
    bar._on_mouse_down(_mouse(EventType.MOUSE_DOWN, start_x, start_y, bar))
    bar._on_mouse_move(_mouse(EventType.MOUSE_MOVE, end_x, end_y, bar))
    bar._on_mouse_up(_mouse(EventType.MOUSE_UP, end_x, end_y, bar))


class TestSplitterPanel:
    def test_defaults(self):
        panel = SplitterPanel()
        assert panel.child is None
        assert panel.size == 0.0
        assert panel.collapsed is False
        assert panel.collapsible is False
        assert panel.show_collapsible_icon == "auto"
        assert panel.resizable is True
        assert panel.min is None
        assert panel.max is None

    def test_child_setter_replaces(self):
        first = Text(text="first")
        second = Text(text="second")
        panel = SplitterPanel(child=first)
        assert panel.child is first
        panel.child = second
        assert panel.child is second
        assert first.parent is None

    def test_size_spec_normalization(self):
        assert SplitterPanel(size=200).size == 0.0  # 尚未布局
        assert SplitterPanel(size="200px")._size_spec == 200.0
        assert SplitterPanel(size="40%")._size_spec == "40%"

    def test_size_reactive_binding(self):
        width, set_width = create_signal(200)
        panel = SplitterPanel(size=width)
        assert panel._size_spec == 200.0
        set_width(260)
        assert panel._size_spec == 260.0

    @pytest.mark.parametrize("value", [-1, float("inf"), float("nan"), True, "", "-20%", "abc", object()])
    def test_invalid_size_spec(self, value):
        with pytest.raises(ValueError):
            SplitterPanel(size=value)

    @pytest.mark.parametrize("value", ["hover", "always", 1, None])
    def test_invalid_show_collapsible_icon(self, value):
        with pytest.raises(ValueError):
            SplitterPanel(show_collapsible_icon=value)

    def test_min_max_validation(self):
        with pytest.raises(ValueError):
            SplitterPanel(min=300, max=200)
        with pytest.raises(ValueError):
            SplitterPanel(min="60%", max="40%")

    def test_standalone_collapse_expand(self):
        panel = SplitterPanel(collapsible=True)
        panel._size_px = 120.0
        panel.collapse()
        assert panel.collapsed is True
        assert panel.size == 0.0
        panel.expand()
        assert panel.collapsed is False
        assert panel.size == 120.0

    def test_non_collapsible_ignores_collapse(self):
        panel = SplitterPanel()
        panel.collapse()
        assert panel.collapsed is False

    def test_disabling_collapsible_expands(self):
        panel = SplitterPanel(collapsible=True)
        panel._size_px = 100.0
        panel.collapse()
        panel.collapsible = False
        assert panel.collapsed is False


class TestSplitterLayout:
    def test_equal_split_with_overlay_bars(self):
        splitter = Splitter(children=[Text(text="A"), Text(text="B"), Text(text="C")])
        _layout(splitter, 500, 300)
        assert [p.size for p in splitter.panels] == pytest.approx([500 / 3] * 3)
        assert [p.offset_x for p in splitter.panels] == pytest.approx(
            [0, 500 / 3, 1000 / 3]
        )
        assert len(splitter._bar_widgets) == 2
        # 分割条为零布局尺寸的浮层，不占面板空间
        assert all(bar.width == 0 for bar in splitter._bar_widgets)

    def test_bar_overlay_does_not_consume_space(self):
        splitter = Splitter(children=[SplitterPanel(collapsible=True) for _ in range(3)])
        _layout(splitter, 500, 300)
        splitter.panels[1].collapse()
        _layout(splitter, 500, 300)

        assert [p.size for p in splitter.panels] == pytest.approx([500 / 3, 0, 500 / 3 * 2])
        left, right = splitter.panels[0], splitter.panels[2]
        assert left.offset_x + left.width == pytest.approx(right.offset_x)
        # 折叠面板两侧的分割条重合在同一坐标 → 视觉上只有一条线，没有缝
        assert splitter._bar_widgets[0].offset_x == pytest.approx(splitter._bar_widgets[1].offset_x)

    def test_default_size_percent_and_pixels(self):
        splitter = Splitter(
            children=[
                SplitterPanel(default_size="40%"),
                SplitterPanel(default_size=100),
                SplitterPanel(),
            ]
        )
        _layout(splitter, 500, 300)
        sizes = [p.size for p in splitter.panels]
        assert sizes[0] == pytest.approx(200)
        assert sizes[1] == pytest.approx(100)
        assert sizes[2] == pytest.approx(200)

    def test_explicit_size_locks_and_percent_tracks_resize(self):
        splitter = Splitter(children=[SplitterPanel(size=200), SplitterPanel()])
        _layout(splitter, 500, 300)
        assert [p.size for p in splitter.panels] == pytest.approx([200, 300])
        _layout(splitter, 400, 300)
        assert [p.size for p in splitter.panels] == pytest.approx([200, 200])

        splitter.panels[0].size = "40%"
        _layout(splitter, 500, 300)
        assert splitter.panels[0].size == pytest.approx(200)
        _layout(splitter, 250, 300)
        assert splitter.panels[0].size == pytest.approx(100)

    def test_min_max_constraints(self):
        splitter = Splitter(children=[SplitterPanel(min=200, max=250), SplitterPanel()])
        _layout(splitter, 500, 300)
        assert [p.size for p in splitter.panels] == pytest.approx([250, 250])
        _layout(splitter, 300, 300)
        assert [p.size for p in splitter.panels] == pytest.approx([200, 100])

    def test_vertical_orientation(self):
        splitter = Splitter(
            children=[Text(text="A"), Text(text="B")],
            orientation=SplitterOrientation.VERTICAL,
        )
        _layout(splitter, 400, 300)
        assert splitter.width == 400
        assert splitter.height == 300
        assert [p.size for p in splitter.panels] == pytest.approx([150, 150])
        assert [p.offset_y for p in splitter.panels] == pytest.approx([0, 150])
        assert splitter._bar_widgets[0].height == 0

    def test_orientation_string_conversion(self):
        splitter = Splitter(orientation="vertical")
        assert splitter.orientation == SplitterOrientation.VERTICAL
        splitter.orientation = "horizontal"
        assert splitter.orientation == SplitterOrientation.HORIZONTAL

    def test_hidden_panel_reflows_bars(self):
        splitter = Splitter(children=[Text(text="A"), Text(text="B"), Text(text="C")])
        _layout(splitter)
        assert len(splitter._bar_widgets) == 2
        assert all(p.size == pytest.approx(500 / 3) for p in splitter.panels)

        splitter.panels[1].visible = False
        _layout(splitter)
        assert len(splitter._bar_widgets) == 1
        assert [p.size for p in splitter.panels[:1]] == pytest.approx([250])

        splitter.panels[1].visible = True
        _layout(splitter)
        assert len(splitter._bar_widgets) == 2
        assert all(p.size == pytest.approx(500 / 3) for p in splitter.panels)

    def test_raw_component_auto_wrapped(self):
        splitter = Splitter(children=[Text(text="A"), Text(text="B")])
        assert all(isinstance(p, SplitterPanel) for p in splitter.panels)
        assert splitter.children == list(splitter.panels)

    def test_dynamic_add_insert_remove(self):
        splitter = Splitter(children=[Text(text="A")])
        _layout(splitter)
        assert len(splitter.panels) == 1

        splitter.insert_child(0, Text(text="B"))
        _layout(splitter)
        assert len(splitter.panels) == 2
        assert len(splitter._bar_widgets) == 1
        assert [p.size for p in splitter.panels] == pytest.approx([250, 250])

        splitter.remove_child(splitter.panels[0])
        _layout(splitter)
        assert len(splitter.panels) == 1
        assert len(splitter._bar_widgets) == 0
        assert splitter.panels[0].size == pytest.approx(500)

    def test_bar_size_controls_trigger_band(self):
        splitter = Splitter(children=[Text(text="A"), Text(text="B")], bar_size=10)
        assert splitter.bar_size == 10
        _layout(splitter, 500, 300)
        assert [p.size for p in splitter.panels] == pytest.approx([250, 250])
        bar = splitter._bar_widgets[0]
        assert bar.width == 0
        assert bar.contains_point(4, 5) is True
        assert bar.contains_point(6, 5) is False

    def test_bar_size_default_from_metrics(self):
        assert Splitter().bar_size == splitter_metrics()["bar_size"]

    def test_invalid_bar_size(self):
        with pytest.raises(ValueError):
            Splitter(bar_size=-1)


class TestSplitterDrag:
    def test_drag_resizes_and_reports_callbacks(self):
        events = []
        splitter = Splitter(
            children=[SplitterPanel(default_size=200, min=50), SplitterPanel(max=300)],
            on_resize_start=lambda sizes: events.append(("start", list(sizes))),
            on_resize=lambda sizes: events.append(("move", list(sizes))),
            on_resize_end=lambda sizes: events.append(("end", list(sizes))),
        )
        _layout(splitter)
        bar = splitter._bar_widgets[0]
        bar_center = bar.offset_x + 3
        _drag(bar, bar_center, bar_center + 50)
        _layout(splitter)

        assert [p.size for p in splitter.panels] == pytest.approx([250, 250])
        assert [kind for kind, _ in events] == ["start", "move", "end"]
        assert events[1][1] == pytest.approx([250, 250])
        assert events[2][1] == pytest.approx([250, 250])

    def test_drag_clamps_to_min_max(self):
        splitter = Splitter(children=[SplitterPanel(min=100), SplitterPanel(max=300)])
        _layout(splitter)
        bar = splitter._bar_widgets[0]
        _drag(bar, bar.offset_x + 3, -500)
        assert [p.size for p in splitter.panels] == pytest.approx([200, 300])

    def test_non_resizable_panel_disables_drag(self):
        splitter = Splitter(children=[SplitterPanel(resizable=False), SplitterPanel()])
        _layout(splitter)
        bar = splitter._bar_widgets[0]
        assert bar._can_drag() is False
        _drag(bar, bar.offset_x + 3, bar.offset_x + 60)
        assert [p.size for p in splitter.panels] == pytest.approx([250, 250])

    def test_drag_to_zero_collapses_collapsible_panel(self):
        collapses = []
        splitter = Splitter(
            children=[SplitterPanel(collapsible=True), SplitterPanel()],
            on_collapse=lambda collapsed, sizes: collapses.append((list(collapsed), list(sizes))),
        )
        _layout(splitter)
        bar = splitter._bar_widgets[0]
        _drag(bar, bar.offset_x + 3, -500)
        _layout(splitter)

        assert splitter.panels[0].collapsed is True
        assert [p.size for p in splitter.panels] == pytest.approx([0, 500])
        assert collapses == [([True, False], pytest.approx([0, 500]))]

    def test_center_handle_still_drags_on_collapsible_bar(self):
        splitter = Splitter(children=[SplitterPanel(collapsible=True), SplitterPanel()])
        _layout(splitter)
        bar = splitter._bar_widgets[0]
        abs_x, abs_y = bar.get_absolute_position()
        start_x = abs_x + 3
        start_y = abs_y + bar.height / 2
        bar._on_mouse_down(_mouse(EventType.MOUSE_DOWN, start_x, start_y, bar))
        bar._on_mouse_move(_mouse(EventType.MOUSE_MOVE, start_x + 50, start_y, bar))
        bar._on_mouse_up(_mouse(EventType.MOUSE_UP, start_x + 50, start_y, bar))

        assert [p.collapsed for p in splitter.panels] == [False, False]
        assert [p.size for p in splitter.panels] == pytest.approx([300, 200])

    def test_drag_out_of_collapsed_panel_restores(self):
        splitter = Splitter(children=[SplitterPanel(collapsible=True), SplitterPanel()])
        _layout(splitter)
        splitter.panels[0].collapse()
        _layout(splitter)
        bar = splitter._bar_widgets[0]
        _drag(bar, bar.offset_x + 3, bar.offset_x + 103)
        _layout(splitter)

        assert splitter.panels[0].collapsed is False
        assert splitter.panels[0].size == pytest.approx(100)
        assert [p.size for p in splitter.panels] == pytest.approx([100, 400])

    def test_drag_left_at_stacked_boundary_retargets(self):
        splitter = Splitter(children=[SplitterPanel(collapsible=True) for _ in range(3)])
        _layout(splitter, 500, 300)
        splitter.panels[1].collapse()
        _layout(splitter, 500, 300)
        # 折叠后两条分割条重合，命中的是最上层（中间|右侧）那条
        bar = splitter._bar_widgets[1]
        _drag(bar, bar.offset_x + 3, bar.offset_x - 47)
        _layout(splitter, 500, 300)

        # 向左拖拽回退到左侧边界：左侧收缩、折叠面板从左侧展开
        assert splitter.panels[1].collapsed is False
        assert splitter.panels[0].size == pytest.approx(500 / 3 - 50)
        assert [p.size for p in splitter.panels] == pytest.approx(
            [500 / 3 - 50, 50, 500 / 3 * 2]
        )


class TestSplitterCollapse:
    def test_bar_click_collapses_left_and_right(self):
        collapses = []
        splitter = Splitter(
            children=[
                SplitterPanel(collapsible=True),
                SplitterPanel(collapsible=True),
            ],
            on_collapse=lambda collapsed, sizes: collapses.append((list(collapsed), list(sizes))),
        )
        _layout(splitter)
        bar = splitter._bar_widgets[0]

        # 两侧都展开：start 折叠左侧，end 折叠右侧
        assert [side for side, _, _ in bar._collapse_controls()] == ["start", "end"]
        _click_bar(bar, -8, bar.height / 2)
        _layout(splitter)
        assert [p.collapsed for p in splitter.panels] == [True, False]
        assert [p.size for p in splitter.panels] == pytest.approx([0, 500])
        assert [side for side, _, _ in bar._collapse_controls()] == ["end"]

        # 左侧已折叠：start 控件消失，end 控件语义转为展开左侧（AntD 语义）
        _click_bar(bar, 14, bar.height / 2)
        _layout(splitter)
        assert [p.collapsed for p in splitter.panels] == [False, False]
        assert [p.size for p in splitter.panels] == pytest.approx([250, 250])

        # 再次点击 end：折叠右侧
        _click_bar(bar, 14, bar.height / 2)
        _layout(splitter)
        assert [p.collapsed for p in splitter.panels] == [False, True]
        assert [p.size for p in splitter.panels] == pytest.approx([500, 0])

        assert len(collapses) == 3
        assert collapses[-1][0] == [False, True]
        assert collapses[-1][1] == pytest.approx([500, 0])

    def test_collapse_ignores_min_size(self):
        splitter = Splitter(children=[SplitterPanel(collapsible=True, min=100), SplitterPanel()])
        _layout(splitter)
        splitter.panels[0].collapse()
        _layout(splitter)
        assert splitter.panels[0].size == pytest.approx(0)

    def test_expand_restores_previous_size(self):
        splitter = Splitter(children=[SplitterPanel(collapsible=True), SplitterPanel()])
        _layout(splitter)
        before = splitter.panels[0].size
        splitter.panels[0].collapse()
        _layout(splitter)
        splitter.panels[0].expand()
        _layout(splitter)
        assert splitter.panels[0].size == pytest.approx(before)
        assert splitter.panels[0].collapsed is False

    def test_click_outside_collapse_zone_does_not_toggle(self):
        splitter = Splitter(children=[SplitterPanel(collapsible=True), SplitterPanel(collapsible=True)])
        _layout(splitter)
        bar = splitter._bar_widgets[0]
        _click_bar(bar, 3, 10)
        _layout(splitter)
        assert [p.collapsed for p in splitter.panels] == [False, False]

    def test_disabled_splitter_ignores_collapse(self):
        splitter = Splitter(children=[SplitterPanel(collapsible=True), SplitterPanel()])
        _layout(splitter)
        splitter.disabled = True
        bar = splitter._bar_widgets[0]
        _click_bar(bar, -8, bar.height / 2)
        assert splitter.panels[0].collapsed is False

    def test_on_collapse_reports_all_panels(self):
        collapses = []
        splitter = Splitter(
            children=[SplitterPanel(collapsible=True), SplitterPanel(collapsible=True)],
            on_collapse=lambda collapsed, sizes: collapses.append((collapsed, sizes)),
        )
        _layout(splitter)
        splitter.panels[1].collapse()
        assert len(collapses) == 1
        assert collapses[0][0] == [False, True]
        assert len(collapses[0][1]) == 2

    def test_adjacent_collapsed_panels_remain_expandable(self):
        splitter = Splitter(children=[SplitterPanel(collapsible=True) for _ in range(3)])
        _layout(splitter, 500, 300)
        bar1, bar2 = splitter._bar_widgets
        available = 500

        # 折叠左侧 / 右侧面板：空间分别转移给相邻面板，不会出现“全部折叠”
        _click_bar(bar1, -8, bar1.height / 2)
        _layout(splitter, 500, 300)
        _click_bar(bar2, 14, bar2.height / 2)
        _layout(splitter, 500, 300)
        assert [p.collapsed for p in splitter.panels] == [True, False, True]
        assert sum(p.size for p in splitter.panels) == pytest.approx(available)
        assert splitter.panels[1].size == pytest.approx(available)

        # 已折叠面板通过相邻分割条重新展开
        _click_bar(bar1, 14, bar1.height / 2)
        _layout(splitter, 500, 300)
        assert [p.collapsed for p in splitter.panels] == [False, False, True]
        _click_bar(bar2, -8, bar2.height / 2)
        _layout(splitter, 500, 300)
        assert [p.collapsed for p in splitter.panels] == [False, False, False]
        assert [p.size for p in splitter.panels] == pytest.approx([available / 3] * 3)

        # 中间面板也折叠后：两侧都是 0 的分割条不提供控件
        _click_bar(bar1, -8, bar1.height / 2)
        _layout(splitter, 500, 300)
        _click_bar(bar2, -8, bar2.height / 2)
        _layout(splitter, 500, 300)
        assert [p.collapsed for p in splitter.panels] == [True, True, False]
        assert bar1._collapse_controls() == []
        assert [side for side, _, _ in bar2._collapse_controls()] == ["end"]

        # 先展开中间面板，再展开左侧（按钮语义随折叠状态翻转）
        _click_bar(bar2, 14, bar2.height / 2)
        _layout(splitter, 500, 300)
        assert [p.collapsed for p in splitter.panels] == [True, False, False]
        _click_bar(bar1, 14, bar1.height / 2)
        _layout(splitter, 500, 300)
        assert [p.collapsed for p in splitter.panels] == [False, False, False]
        assert [p.size for p in splitter.panels] == pytest.approx([available / 3] * 3)

    def test_collapse_transfers_space_to_adjacent_panel_only(self):
        splitter = Splitter(children=[SplitterPanel(collapsible=True) for _ in range(3)])
        _layout(splitter, 500, 300)
        bar = splitter._bar_widgets[1]
        before = [p.size for p in splitter.panels]

        _click_bar(bar, -8, bar.height / 2)  # 折叠中间面板 → 右侧面板接收空间
        _layout(splitter, 500, 300)
        assert [p.collapsed for p in splitter.panels] == [False, True, False]
        assert splitter.panels[0].size == pytest.approx(before[0])
        assert splitter.panels[2].size == pytest.approx(before[1] + before[2])

    def test_vertical_bar_controls_collapse_top_panel(self):
        splitter = Splitter(
            children=[SplitterPanel(collapsible=True), SplitterPanel(collapsible=True)],
            orientation="vertical",
        )
        _layout(splitter, 300, 400)
        bar = splitter._bar_widgets[0]
        controls = bar._collapse_controls()
        assert [side for side, _, _ in controls] == ["start", "end"]
        start = controls[0][1]
        assert start.y + start.height < bar.height / 2

        _click_bar(bar, start.x + start.width / 2, start.y + start.height / 2)
        _layout(splitter, 300, 400)
        assert [p.collapsed for p in splitter.panels] == [True, False]
        assert splitter.panels[1].size == pytest.approx(400)


class TestSplitterCollapseIconMode:
    @staticmethod
    def _button_backgrounds(bar):
        context = HeadlessGraphicsContext()
        bar.render(context)
        size = splitter_metrics()["button_size"]
        return [rect for rect in context.rects() if rect.width == pytest.approx(size)]

    def test_auto_mode_shows_buttons_on_hover(self):
        splitter = Splitter(children=[SplitterPanel(collapsible=True), SplitterPanel(collapsible=True)])
        _layout(splitter, 400, 300)
        bar = splitter._bar_widgets[0]
        assert self._button_backgrounds(bar) == []

        bar.hovered = True
        assert len(self._button_backgrounds(bar)) == 2

    def test_always_mode_shows_buttons_without_hover(self):
        splitter = Splitter(
            children=[
                SplitterPanel(collapsible=True, show_collapsible_icon=True),
                SplitterPanel(collapsible=True, show_collapsible_icon=True),
            ]
        )
        _layout(splitter, 400, 300)
        bar = splitter._bar_widgets[0]
        assert len(self._button_backgrounds(bar)) == 2

    def test_never_mode_hides_and_disables_buttons(self):
        splitter = Splitter(
            children=[
                SplitterPanel(collapsible=True, show_collapsible_icon=False),
                SplitterPanel(collapsible=True, show_collapsible_icon=False),
            ]
        )
        _layout(splitter, 400, 300)
        bar = splitter._bar_widgets[0]
        bar.hovered = True

        assert bar._collapse_controls() == []
        assert self._button_backgrounds(bar) == []
        assert bar.contains_point(-8, bar.height / 2) is False

        _click_bar(bar, -8, bar.height / 2)
        _layout(splitter, 400, 300)
        assert [p.collapsed for p in splitter.panels] == [False, False]

    def test_mode_merge_across_panels(self):
        splitter = Splitter(
            children=[
                SplitterPanel(collapsible=True, show_collapsible_icon=True),
                SplitterPanel(collapsible=True, show_collapsible_icon="auto"),
            ]
        )
        _layout(splitter, 400, 300)
        bar = splitter._bar_widgets[0]
        modes = {side: mode for side, _, mode in bar._collapse_controls()}
        assert modes == {"start": True, "end": "auto"}

        # 左侧折叠后 end 控件兼作“展开左侧”，True 优先（AntD 合并规则）
        splitter.panels[0].collapse()
        _layout(splitter, 400, 300)
        modes = {side: mode for side, _, mode in bar._collapse_controls()}
        assert modes == {"end": True}


class TestSplitterRender:
    def test_horizontal_split_chevrons_point_left_right(self):
        start = _chevron_points(0, 0, "start", 8, horizontal_split=True)
        end = _chevron_points(0, 0, "end", 8, horizontal_split=True)
        assert start[1][0] < start[0][0] and start[1][0] < start[2][0]
        assert end[1][0] > end[0][0] and end[1][0] > end[2][0]

    def test_vertical_split_chevrons_point_up_down(self):
        start = _chevron_points(0, 0, "start", 8, horizontal_split=False)
        end = _chevron_points(0, 0, "end", 8, horizontal_split=False)
        assert start[1][1] < start[0][1] and start[1][1] < start[2][1]
        assert end[1][1] > end[0][1] and end[1][1] > end[2][1]

    def test_render_with_and_without_collapsible(self):
        for collapsible in (False, True):
            splitter = Splitter(
                children=[SplitterPanel(collapsible=collapsible), SplitterPanel(collapsible=collapsible)]
            )
            _layout(splitter, 400, 300)
            context = HeadlessGraphicsContext()
            splitter.paint(context)
            assert context.method_count("draw_line") >= 1
            assert not context._clip_stack
            assert not context._state_stack

    def test_collapse_buttons_are_side_by_side_with_backgrounds(self):
        splitter = Splitter(
            children=[
                SplitterPanel(collapsible=True, show_collapsible_icon=True),
                SplitterPanel(collapsible=True, show_collapsible_icon=True),
            ]
        )
        _layout(splitter, 400, 300)
        bar = splitter._bar_widgets[0]
        controls = bar._collapse_controls()
        assert [side for side, _, _ in controls] == ["start", "end"]
        start, end = controls[0][1], controls[1][1]
        assert start.x + start.width < end.x

        context = HeadlessGraphicsContext()
        bar.render(context)
        backgrounds = [rect for rect in context.rects() if rect.width == pytest.approx(20)]
        assert len(backgrounds) == 2
        assert sorted(rect.x for rect in backgrounds) == pytest.approx(sorted([start.x, end.x]))

    def test_handle_width_matches_line(self):
        splitter = Splitter(children=[SplitterPanel(), SplitterPanel()])
        _layout(splitter, 400, 300)
        context = HeadlessGraphicsContext()
        splitter._bar_widgets[0].render(context)
        rects = context.rects()
        assert len(rects) == 1
        assert rects[0].width == pytest.approx(1.0)
        assert rects[0].height == pytest.approx(splitter_metrics()["handle_size"])

    def test_bar_paint_bounds_covers_chevrons(self):
        splitter = Splitter(children=[SplitterPanel(collapsible=True), SplitterPanel()])
        _layout(splitter, 400, 300)
        bar = splitter._bar_widgets[0]
        x, y, width, height = bar.paint_bounds()
        assert x < 0 and y < 0
        assert width > bar.width and height > bar.height


class TestSplitterWindowIntegration:
    def test_mount_layout_and_render(self, headless_window):
        win, runner = headless_window
        splitter = Splitter(
            children=[
                SplitterPanel(Text(text="left"), default_size="30%", collapsible=True),
                SplitterPanel(Text(text="right")),
            ]
        )
        win.add_child(splitter)
        context = runner.pump_frame()

        assert splitter.width == pytest.approx(400)
        assert splitter.height == pytest.approx(300)
        assert [p.width for p in splitter.panels] == pytest.approx([120, 280])
        assert "left" in context.texts()
        assert "right" in context.texts()

    def test_drag_through_event_routing(self, headless_window):
        win, runner = headless_window
        splitter = Splitter(children=[SplitterPanel(), SplitterPanel()])
        win.add_child(splitter)
        runner.pump_frame()

        bar = splitter._bar_widgets[0]
        x = int(bar.offset_x + 3)
        y = int(bar.offset_y + bar.height / 2)
        runner.move_mouse(x, y)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, x, y)
        runner.dispatch_mouse(EventType.MOUSE_MOVE, x + 50, y)
        runner.dispatch_mouse(EventType.MOUSE_UP, x + 50, y)
        runner.pump_frame()

        assert [p.size for p in splitter.panels] == pytest.approx([250, 150])

    def test_collapse_click_through_event_routing(self, headless_window):
        win, runner = headless_window
        splitter = Splitter(children=[SplitterPanel(collapsible=True), SplitterPanel(collapsible=True)])
        win.add_child(splitter)
        runner.pump_frame()

        bar = splitter._bar_widgets[0]
        x = int(bar.offset_x - 8)
        y = int(bar.offset_y + bar.height / 2)
        runner.click(x, y)
        runner.pump_frame()

        assert [p.collapsed for p in splitter.panels] == [True, False]

    def test_collapse_button_uses_hand_cursor(self, headless_window):
        win, runner = headless_window
        splitter = Splitter(children=[SplitterPanel(collapsible=True), SplitterPanel()])
        win.add_child(splitter)
        runner.pump_frame()

        bar = splitter._bar_widgets[0]
        x = int(bar.offset_x - 8)
        runner.move_mouse(x, int(bar.offset_y + bar.height / 2))
        assert win._platform_window.cursor == CursorType.HAND

        runner.move_mouse(int(bar.offset_x + 3), 5)
        assert win._platform_window.cursor == CursorType.SIZE_WE
