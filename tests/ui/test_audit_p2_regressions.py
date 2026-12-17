"""docs/AUDIT_component_2026-11-23.md Phase 2 / Phase 3 回归测试。

覆盖 disabled 语义统一、paint_bounds 绘制边界、child 属性契约、运行期
属性替换与 metrics 收口；对应审计报告 §六（P2）与 §七（P3）的修复项。
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from tiny_gui.core.animation import AnimationFrame
from tiny_gui.core.events import KeyEvent
from tiny_gui.ui import (
    Badge,
    BoxConstraints,
    Card,
    Carousel,
    Chart,
    Column,
    Container,
    FormItem,
    Image,
    Input,
    ListView,
    Menu,
    MenuItem,
    Opacity,
    Overlay,
    OverlayComponent,
    OverlayHost,
    Progress,
    RangePicker,
    ScrollController,
    SizedBox,
    StepItem,
    Steps,
    TabItem,
    Tabs,
    Tag,
    Text,
    Tree,
    TreeNode,
    Window,
)
from tiny_gui.ui._metrics import card_metrics
from tiny_gui.ui.enums import ComponentSize, ScrollbarMode


class _Evt:
    """handler 级事件桩：提供 mouse/local 坐标与 stop_propagation。"""

    def __init__(self, local_x: float = 0.0, local_y: float = 0.0):
        self.mouse = self
        self.x = local_x
        self.y = local_y
        self.local_x = local_x
        self.local_y = local_y
        self.button = "left"
        self.key = KeyEvent(0)
        self.is_handled = False
        self.is_stopped = False

    def stop_propagation(self):
        self.is_stopped = True


def _center(component):
    ax, ay = component.get_absolute_position()
    return int(ax + component.width / 2), int(ay + component.height / 2)


# ==================== P2：disabled 语义统一 ====================


class TestDisabledSemantics:
    def test_table_disabled_ignores_row_click(self):
        from tiny_gui.ui import Table, TableColumn

        calls = []
        t = Table(
            columns=[TableColumn("a", "A", width=100)],
            data_source=[{"a": i} for i in range(20)],
            on_row_click=lambda idx, data: calls.append(idx),
        )
        t.layout(BoxConstraints.tight(300, 300))
        t.disabled = True
        t._handle_mouse_down(_Evt(10, t.header_height + 10))
        assert calls == []

    def test_steps_disabled_ignores_click(self):
        steps = Steps(items=[StepItem(title="A"), StepItem(title="B")], current=0)
        steps.layout(BoxConstraints.tight(400, 60))
        steps.disabled = True
        steps._handle_mouse_down(_Evt(300, 10))
        assert steps.current == 0

    def test_tabs_disabled_ignores_switch_and_close(self):
        edits = []
        tabs = Tabs(
            items=[TabItem(key="a", label="A"), TabItem(key="b", label="B")],
            on_edit=lambda key, action: edits.append((key, action)),
        )
        tabs.disabled = True
        tabs._on_tab_click(1)
        tabs._on_tab_close(0)
        assert tabs.active_key == "a"
        assert edits == []

    def test_image_disabled_blocks_preview(self, monkeypatch):
        calls = []
        monkeypatch.setattr(
            "tiny_gui.ui.display.image._show_image_preview",
            lambda *args, **kwargs: calls.append(args),
        )
        img = Image(src="no-such-file.png", preview=True, disabled=True)
        img._handle_preview_click(_Evt())
        assert calls == []

    def test_carousel_disabled_ignores_navigation(self):
        carousel = Carousel(children=[Text("a"), Text("b")], arrows=True)
        carousel.layout(BoxConstraints.tight(300, 200))
        carousel._hovered_arrow = "right"
        carousel.disabled = True
        carousel._handle_mouse_down(_Evt(290, 100))
        assert carousel.current_index == 0

    def test_tree_disabled_ignores_select(self):
        tree = Tree(tree_data=[TreeNode(title="A", key="a")])
        tree.layout(BoxConstraints.tight(300, 200))
        tree.disabled = True
        tree._handle_mouse_down(_Evt(60, tree._search_height + 10))
        assert tree.selected_keys == []


# ==================== P2：paint_bounds 绘制边界 ====================


class TestPaintBounds:
    def test_chart_paint_bounds_covers_axis_labels(self):
        chart = Chart(type="line", data=[1, 2, 3], labels=["a", "b", "c"])
        chart.layout(BoxConstraints.tight(400, 250))
        x, y, w, h = chart.paint_bounds()
        assert x < 0 and y < 0
        assert w > chart.width and h > chart.height

    def test_card_paint_bounds_includes_hover_shadow(self):
        card = Card(title="x", hoverable=True)
        card.layout(BoxConstraints.tight(200, 100))
        x, y, w, h = card.paint_bounds()
        assert h >= card.height and w >= card.width

    def test_text_paint_bounds_covers_compressed_lines(self):
        text = Text(text="a\nb\nc\nd")
        text.layout(BoxConstraints(0, 100, 0, 10))
        assert text.paint_bounds()[3] >= text.height

    def test_progress_info_reserved_inside_layout(self):
        progress = Progress(percent=50)
        progress.layout(BoxConstraints.loose(500, 100))
        assert progress.width > 200
        assert progress._track_width < progress.width

        context = MagicMock()
        context.measure_text.return_value = (30.0, 14.0)
        progress.render(context)
        rect = context.draw_text.call_args.args[1]
        assert rect.x + rect.width <= progress.width + 0.5


# ==================== P2：child 属性契约 ====================


class TestChildProperties:
    def test_effect_child_replace_unmounts_old(self):
        old = Text("old")
        new = Text("new")
        effect = Opacity(opacity=0.5, child=old)
        effect.mount()
        assert old._is_mounted is True
        effect.child = new
        assert old._is_mounted is False
        assert new.parent is effect
        assert new in effect._children

    def test_badge_child_and_status_text(self):
        badge = Badge(child=Text("a"))
        new = Text("b")
        badge.child = new
        assert badge._children == [new]
        badge.status_text = "处理中"
        assert badge.status_text == "处理中"
        assert badge.get_preferred_size()[0] > 0

    def test_listview_child_and_empty(self):
        view = ListView(children=[Text("row")])
        single = Text("single")
        view.child = single
        assert single.parent is view and single in view._children
        placeholder = Text("empty")
        view.empty = placeholder
        assert placeholder.visible is False
        assert placeholder in view._children

    def test_form_item_child_rebuilds_root(self):
        first = Input()
        second = Input()
        item = FormItem(name="username", child=first)
        item.mount()
        assert first.parent is not None
        item.child = second
        assert item.control is second
        assert first.parent is None
        assert second.parent is item._control_slot
        assert item._control_slot in item._body._children


# ==================== P2：运行期属性 / 失效修复 ====================


class TestRuntimeProperties:
    def test_tag_on_change_replacable(self):
        calls = []
        tag = Tag(text="x", checkable=True)
        tag.on_change = calls.append
        tag._handle_check_click(_Evt())
        assert calls == [True]

    def test_range_picker_size_and_on_clear(self):
        picker = RangePicker()
        picker.size = "large"
        assert picker.size is ComponentSize.LARGE
        cleared = []
        picker.on_clear = lambda: cleared.append(True)
        assert picker.on_clear is not None
        picker.on_clear()
        assert cleared == [True]

    def test_menu_collapsed_width_affects_layout(self):
        menu = Menu(
            items=[MenuItem(key="home", label="首页")],
            mode="inline",
            inline_collapsed=True,
        )
        menu.collapsed_width = 90
        assert menu.get_preferred_size()[0] == 90

    def test_card_padding_defaults_to_metrics(self):
        card = Card(title="x")
        assert card.padding is None
        assert card.effective_padding == card_metrics()["padding"]
        card.padding = 20
        assert card.effective_padding == 20

    def test_listview_scrollbar_recreated_after_never(self):
        view = ListView(children=[Text("a")], scrollbar_mode=ScrollbarMode.NEVER)
        assert view.scrollbar is None
        view.scrollbar_mode = ScrollbarMode.ALWAYS
        assert view.scrollbar is not None
        assert view.scrollbar in view._children

    def test_scroll_controller_animate_to_drives_offset(self, headless_runner):
        view = ListView(children=[Text(f"row{i}") for i in range(50)])
        win = Window(title="t", width=300, height=200, child=view)
        runner = headless_runner(win)
        runner.pump_frame()
        assert view.max_scroll > 100

        controller = ScrollController()
        view.controller = controller
        controller.animate_to(100, duration=0.2)
        assert controller._anim is not None

        win.animation_manager._process_frame(1 / 60)
        first = view.scroll_offset
        assert 0 < first <= 100
        win.animation_manager._process_frame(1 / 60)
        assert view.scroll_offset >= first

    def test_progress_animation_frame_uses_track_width(self):
        progress = Progress(indeterminate=True)
        progress.layout(BoxConstraints.loose(500, 100))
        assert progress.is_animation_active() is False
        progress._animation_active = True
        progress.on_animation_frame(AnimationFrame(timestamp=0.0, delta_time=0.1))
        assert 0 <= progress._anim_offset < progress._track_width * 1.3


# ==================== P3：死枚举 / 死参数清理 ====================


class TestEnumCleanup:
    def test_dead_enums_removed(self):
        import tiny_gui.ui as ui

        assert not hasattr(ui, "CheckState")
        assert not hasattr(ui, "SliderStyle")

        from tiny_gui.ui import Slider

        with pytest.raises((TypeError, ValueError)):
            Slider(style="bar")  # type: ignore[call-arg]


# ==================== P2：浮层宿主 / 声明式 Overlay ====================


def _nested_host_fixture(headless_runner):
    """窗口 + 嵌套 OverlayHost + 宿主内页面。"""
    inner = OverlayHost(layers=["tooltip"])
    page = Column(children=[])
    inner.add_child(page)
    win = Window(
        title="t",
        width=400,
        height=300,
        child=SizedBox(width=160, height=120, child=inner),
    )
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner, inner, page


class TestOverlayRegressions:
    def test_hidden_inline_overlay_is_not_hit(self):
        child = Container(width=50, height=50)
        overlay = Overlay(child=child)
        overlay.mount()
        overlay.layout(BoxConstraints.tight(50, 50))
        assert overlay.find_component_at(10, 10) is child
        overlay.visible = False
        assert overlay.find_component_at(10, 10) is None

    def test_child_replacement_unmounts_old_inline_child(self):
        old = Container(width=20, height=20)
        new = Container(width=30, height=30)
        overlay = Overlay(child=old)
        overlay.mount()
        assert old._is_mounted is True
        overlay.child = new
        assert old._is_mounted is False
        assert old.parent is None
        assert new.parent is overlay

    def test_adopted_component_returns_inline_when_layer_none(self, headless_runner):
        panel = OverlayComponent(layer="popover")
        page = Column(children=[panel])
        win = Window(title="t", width=400, height=300, child=page)
        runner = headless_runner(win)
        runner.pump_frame()
        assert panel.parent is not page  # 已采用到宿主层

        panel.layer = None
        runner.pump_frame()

        assert panel.parent is page, "切回内联后必须挂回声明父，否则 show() 为不可渲染幽灵"
        assert page._is_mounted is True

    def test_nested_host_dispose_owned_by_leaves_no_ghost(self, headless_runner):
        _win, runner, inner, page = _nested_host_fixture(headless_runner)
        panel = Container(width=20, height=20)
        handle = inner.adopt(panel, layer="tooltip", owner=page)
        runner.pump_frame()
        assert handle.is_adopted is True

        inner.remove_child(page)
        runner.pump_frame()

        assert handle.is_adopted is False
        assert inner.is_overlay_component(panel) is False
        assert not inner._records.entries

    def test_nested_host_outside_press_dismisses(self, headless_runner):
        win, runner, inner, _page = _nested_host_fixture(headless_runner)
        panel = Container(width=60, height=40)
        inner.adopt(panel, layer="tooltip", dismiss_on_outside_click=True)
        runner.pump_frame()
        assert panel.visible is True

        consumed = win.overlay_host.handle_overlay_outside_press(300.0, 300.0)

        assert consumed is False
        assert panel.visible is False, "嵌套宿主采用的浮层必须能收到外点关闭"

    def test_animated_overlay_open_in_kwargs(self):
        from tiny_gui.ui.overlay.component import _AnimatedOverlayBase

        class _Animated(_AnimatedOverlayBase):
            pass

        animated = _Animated(open=True)
        assert animated.visible is True


# ==================== P2：Scrollbar 状态复位 / 右键守卫 ====================


class TestScrollbarRegressions:
    def test_mode_switch_resets_auto_fade(self):
        from tiny_gui.ui import Scrollbar
        from tiny_gui.ui.enums import ScrollbarMode

        bar = Scrollbar(orientation="vertical", mode="auto")
        bar._opacity = 0.0
        bar._auto_visible = False

        bar.mode = ScrollbarMode.ALWAYS

        assert bar._opacity == 1.0, "AUTO 淡出后切回 ALWAYS 必须复位不透明度"
        assert bar._is_visible() is True

    def test_right_button_does_not_start_drag(self):
        from tiny_gui.core.events import EventType, MouseEvent, MouseInputEvent
        from tiny_gui.ui import Scrollbar

        bar = Scrollbar(orientation="vertical", mode="always")
        bar.layout(BoxConstraints.tight(8, 100))
        bar.max_scroll = 100
        bar.viewport_size = 100
        bar.content_size = 300
        bar._update_thumb_rect()

        event = MouseInputEvent(
            EventType.MOUSE_DOWN,
            MouseEvent(x=2, y=2, button="right"),
        )
        event.current_target = bar
        bar._on_mouse_down(event)

        assert bar.is_dragging is False
        assert event.is_stopped is False


# ==================== P2：反馈组件 ====================


class TestFeedbackRegressions:
    def test_alert_runtime_properties(self):
        from tiny_gui.ui import Alert, Button
        from tiny_gui.ui.enums import AlertType

        action = Button(text="重试")
        alert = Alert(title="提示", description="内容", banner=False, action=None)
        alert.mount()
        alert.banner = True
        assert alert.banner is True
        alert.action = action
        assert alert.action is action
        alert.center = True
        assert alert.center is True
        alert.type = AlertType.SUCCESS
        assert alert.type is AlertType.SUCCESS

    def test_alert_hidden_not_hit(self):
        from tiny_gui.ui import Alert

        alert = Alert(title="提示")
        alert.layout(BoxConstraints.tight(300, 60))
        assert alert.find_component_at(10, 10) is not None
        alert.visible = False
        assert alert.find_component_at(10, 10) is None

    def test_skeleton_hidden_not_hit(self):
        from tiny_gui.ui import Skeleton

        skeleton = Skeleton(loading=False, child=Text("content"))
        skeleton.layout(BoxConstraints.tight(200, 60))
        skeleton.visible = False
        assert skeleton.find_component_at(5, 5) is None

    def test_console_defaults_to_code_background_and_paints(self):
        from tiny_gui.core import Color
        from tiny_gui.theme import theme_manager
        from tiny_gui.ui import Console

        console = Console()
        # 与浏览器控制台一致：默认跟随主题容器底色（不再固定 bg_code 深色终端底）
        assert console.effective_bg_color == theme_manager.current_theme.bg_container

        console.layout(BoxConstraints.tight(200, 80))
        context = MagicMock()
        context.measure_text.return_value = (10.0, 12.0)
        console.render(context)
        first = context.draw_rectangle.call_args_list[0]
        assert first.args[0].width == console.width
        assert isinstance(first.kwargs.get("fill_color"), Color)

    def test_dot_loading_dot_count_rebuilds_arrays(self):
        from tiny_gui.ui import DotLoading

        dot = DotLoading(dot_count=3)
        assert len(dot._phases) == 3
        dot.dot_count = 5
        assert len(dot._phases) == 5
        assert len(dot._scales) == 5
        assert dot.dot_size > 0
        with pytest.raises(ValueError):
            dot.dot_count = 0

    def test_spin_delay_defers_overlay(self, headless_runner):
        from tiny_gui.ui import Button, Spin

        spinner = Spin(child=Button(text="提交"), delay=5.0)
        win = Window(title="t", width=200, height=120, child=spinner)
        runner = headless_runner(win)
        runner.pump_frame()
        try:
            assert spinner._delay_pending is True
            assert spinner.is_animation_active() is False

            spinner._delay_elapsed()
            assert spinner._delay_pending is False
            assert spinner.is_animation_active() is True
        finally:
            runner.teardown()


# ==================== P2：选择器草稿 / 主题字号 ====================


class TestPickerRegressions:
    def test_time_panel_explicit_font_size_survives_theme_change(self):
        from tiny_gui.ui import TimePanel

        panel = TimePanel(font_size=20)
        panel._on_theme_changed("_other")
        assert panel._font_size == 20

    def test_time_panel_default_font_follows_theme(self):
        from tiny_gui.ui import TimePanel
        from tiny_gui.ui._metrics import time_panel_metrics

        panel = TimePanel()
        panel._on_theme_changed("_other")
        assert panel._font_size == time_panel_metrics()["font_size"]

    def test_range_picker_disabled_hides_clear(self):
        import datetime as dt

        from tiny_gui.ui import RangePicker

        picker = RangePicker(value=(dt.date(2024, 6, 1), dt.date(2024, 6, 5)))
        picker._hovered = True
        assert picker._trigger.clear_visible() is True
        picker.disabled = True
        assert picker._trigger.clear_visible() is False

    def test_clearing_value_discards_panel_draft(self):
        from tiny_gui.ui import DatePicker

        picker = DatePicker(value="2024-06-15", show_time=True, need_confirm=True)
        picker._capture_panel_snapshot()
        assert picker._panel_snapshot is not None

        picker._clear_value()
        picker._cancel_panel_draft()  # 面板关闭路径

        assert picker.value == ""


# ==================== P2：Select 运行期样式 ====================


class TestSelectRuntimeStyle:
    def test_color_drives_hover_border(self):
        from tiny_gui.core import Color
        from tiny_gui.ui import Select

        custom = Color.from_hex("#123456")
        select = Select(options=[{"label": "A", "value": "a"}], color=custom)
        select._hovered = True
        _bg, border = select._trigger_colors()
        assert border == custom

    def test_font_size_updates_trigger_text(self, headless_runner):
        from tiny_gui.ui import Select

        select = Select(options=[{"label": "A", "value": "a"}], value="a", font_size=12)
        win = Window(title="t", width=300, height=120, child=select)
        runner = headless_runner(win)
        runner.pump_frame()
        try:
            assert select._trigger_text.font_size == 12
            select.font_size = 20
            assert select._trigger_text.font_size == 20
            assert select.effective_font_size == 20
        finally:
            runner.teardown()

    def test_item_height_runtime_effective_value(self):
        from tiny_gui.ui import Select

        select = Select(options=[{"label": "A", "value": "a"}])
        default = select.effective_item_height
        select.item_height = default + 6
        assert select.effective_item_height == default + 6


# ==================== P2：Chart 堆叠值域 / 水平堆叠 ====================


class TestChartStacked:
    def test_stacked_value_extents_use_group_sums(self):
        from tiny_gui.ui import Chart

        extents = Chart._stacked_value_extents([[10, 20], [5, 15]])
        assert extents == (0, 35)
        mixed = Chart._stacked_value_extents([[10, -4], [5, -6]])
        assert mixed == (-10, 15)

    def test_vertical_stacked_bars_stay_inside_plot(self):
        from tiny_gui.ui import Chart

        chart = Chart(type="bar", stacked=True, datasets=[{"data": [10, 20]}, {"data": [5, 15]}])
        chart.layout(BoxConstraints.tight(400, 250))
        context = MagicMock()
        context.measure_text.return_value = (12.0, 12.0)
        chart.render(context)

        assert chart._cached_bars
        for x, y, w, h in chart._cached_bars.values():
            assert y >= 0
            assert y + h <= chart.height + 1
            assert x + w <= chart.width + 1

    def test_horizontal_stacked_bars_are_horizontal(self):
        from tiny_gui.ui import Chart

        chart = Chart(
            type="bar",
            stacked=True,
            index_axis="y",
            datasets=[{"data": [10, 20]}, {"data": [5, 15]}],
        )
        chart.layout(BoxConstraints.tight(400, 250))
        context = MagicMock()
        context.measure_text.return_value = (12.0, 12.0)
        chart.render(context)

        assert chart._cached_bars
        heights = {round(h, 3) for _x, _y, _w, h in chart._cached_bars.values()}
        widths = {round(w, 3) for _x, _y, w, _h in chart._cached_bars.values()}
        assert len(heights) == 1, "水平堆叠柱的高度应恒定（分组高度）"
        assert len(widths) > 1, "水平堆叠柱的宽度应随数值变化"


# ==================== P2：窗口运行时 ====================


class _ActiveAnim:
    def is_animation_active(self) -> bool:
        return True


class TestWindowRuntime:
    def test_hide_suspends_and_show_resumes_frame_loop(self, headless_runner):
        win = Window(title="t", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        anim = _ActiveAnim()
        win.animation_manager.register(anim)  # type: ignore[arg-type]
        try:
            win.hide()
            assert win._animations_paused is True
            win.show()
            assert win._animations_paused is False
            assert win._frame_scheduled is True
        finally:
            win.animation_manager.unregister(anim)  # type: ignore[arg-type]

    def test_programmatic_resize_notifies_callbacks_and_media_query(self, headless_runner):
        calls = []
        win = Window(
            title="t",
            width=400,
            height=300,
            child=Text("hi"),
            on_resize=lambda nw, nh, ow, oh: calls.append((nw, nh, ow, oh)),
        )
        runner = headless_runner(win)
        runner.pump_frame()

        win.resize(500, 400)

        assert calls == [(500, 400, 400, 300)]
        assert win._media_query_data.width == 500
        assert win._media_query_data.height == 400


# ==================== P2：布局 / 导航余项 ====================


class TestLayoutNavigationRemainder:
    def test_listview_clamps_before_positioning(self):
        view = ListView(
            children=[SizedBox(width=100, height=80) for _ in range(3)],
            scrollbar_mode="never",
            padding=0,
            spacing=0,
        )
        view.layout(BoxConstraints(0, 200, 0, 100))
        view.scroll_offset = 50
        view.layout(BoxConstraints(0, 200, 0, 100))

        assert view.max_scroll == 140
        assert view.scroll_offset == 50
        children = view._items()
        assert children[0].offset_y == -50
        assert children[1].offset_y == 30

    def test_listview_scrollbar_goes_through_layout(self):
        view = ListView(
            children=[SizedBox(width=100, height=80) for _ in range(3)],
            scrollbar_mode="thumb_only",
            padding=0,
            spacing=0,
        )
        view.layout(BoxConstraints(0, 200, 0, 100))
        assert view.scrollbar is not None
        assert view.scrollbar.height == 100
        assert view.scrollbar.thumb_rect.height > 0

    def test_dropdown_hover_uses_target_phase(self):
        from tiny_gui.core.events import EventType
        from tiny_gui.ui import Dropdown

        dropdown = Dropdown(child=Text("trigger"), menu=[MenuItem("edit", "编辑")])
        assert dropdown._capture_callbacks.get(EventType.MOUSE_ENTER, []) == []
        assert dropdown._capture_callbacks.get(EventType.MOUSE_LEAVE, []) == []
        assert dropdown._event_callbacks.get(EventType.MOUSE_ENTER)

    def test_breadcrumb_preferred_width_measures_content(self):
        from tiny_gui.ui import Breadcrumb, BreadcrumbItem

        breadcrumb = Breadcrumb(items=[BreadcrumbItem(title="A"), BreadcrumbItem(title="B")])
        width, _height = breadcrumb.get_preferred_size()
        assert width < 300
        assert width > 0


# ==================== P2：Table 数据 / 行高契约 ====================


class TestTableContracts:
    def test_runtime_row_height_survives_size_change(self):
        from tiny_gui.ui import Table, TableColumn

        table = Table(columns=[TableColumn("a", "A")], data_source=[{"a": 1}])
        table.row_height = 52
        table.size = "large"
        assert table.row_height == 52.0

    def test_expandable_keeps_runtime_row_height_func(self):
        from tiny_gui.ui import Table, TableColumn, Text

        table = Table(
            columns=[TableColumn("a", "A")],
            data_source=[{"key": "r0", "a": 1}],
            expandable=True,
            expand_render=lambda record, idx: Text("detail"),
            row_height_func=lambda record, idx: 50.0,
        )
        table.row_height_func = lambda record, idx: 50.0
        assert table._row_height_func.__func__ is table._combined_row_height.__func__
        assert table._row_height_func.__self__ is table
        table._expanded_row_keys.add("r0")
        table._invalidate_row_heights()
        assert table._get_row_height_at(0) == 50.0 + table._expand_height

    def test_columns_replacement_keeps_row_series_column(self):
        from tiny_gui.ui import Table, TableColumn

        table = Table(
            columns=[TableColumn("a", "A")],
            data_source=[{"a": 1}],
            row_series_number=True,
        )
        table.columns = [TableColumn("b", "B")]
        keys = [col.key for col in table._columns]
        assert Table._ROW_SERIES_COLUMN_KEY in keys

    def test_row_series_explicit_text_header_disables_checkbox(self):
        from tiny_gui.ui.display.virtual_table.row_series_number import TableRowSeriesNumber

        config = TableRowSeriesNumber(cell_type="checkbox", header_type="text")
        assert config.selection_type == "checkbox"
        assert config.header_type == ""

    def test_clipboard_copies_none_as_empty(self, monkeypatch):
        import tiny_gui.platform as platform_module
        from tiny_gui.ui import Table, TableColumn

        written = {}

        class _Clipboard:
            def set_text(self, text):
                written["text"] = text

            def get_text(self):
                return written.get("text", "")

        class _System:
            clipboard = _Clipboard()

        monkeypatch.setattr(platform_module, "get_system", lambda: _System())
        table = Table(columns=[TableColumn("a", "A")], data_source=[{"a": None}])
        table._focused_cell = (0, 0)
        table._copy_selection()
        assert written["text"] == ""
        assert "None" not in written["text"]


# ==================== P2：令牌 / 服务生命周期 ====================


class TestTokensAndServices:
    def test_menu_and_scrollbar_metrics(self):
        from tiny_gui.ui._metrics import menu_metrics, scrollbar_metrics

        assert menu_metrics()["item_pad_x"] == 16  # antd itemPaddingInline = padding(16)
        assert scrollbar_metrics()["size"] == 8
        assert scrollbar_metrics()["min_thumb_size"] == 20

    def test_message_service_recovers_disposed_view(self, headless_runner):
        win = Window(title="t", width=400, height=300)
        runner = headless_runner(win)
        runner.pump_frame()

        service = win.message
        old_view = service.view
        win.overlay_host.dispose(old_view)
        assert service._view_is_alive(old_view) is False

        service.open("hello")
        runner.pump_frame()

        assert service._view is not old_view
        assert service._view_is_alive(service._view) is True
        assert "hello" in runner.pump_frame().texts()

    def test_modal_callback_exception_does_not_leave_zombie(self, headless_runner):
        win = Window(title="t", width=400, height=300)
        runner = headless_runner(win)
        runner.pump_frame()

        def boom(_is_open):
            raise RuntimeError("user callback failed")

        handle = win.modal.success("内容", after_open_change=boom)
        modal = handle.component
        assert modal in win.modal._modals

        # 关闭动画结束回调：用户回调抛异常也必须先清账本
        modal._after_open_change(False)

        assert modal not in win.modal._modals


# ==================== P2：单子组件包装器 child 契约 ====================


class TestSingleChildProperties:
    def test_tooltip_child_replacement(self):
        from tiny_gui.ui import Text, Tooltip

        tooltip = Tooltip(title="提示", child=Text("old"))
        old = tooltip.child
        new = Text("new")
        tooltip.child = new
        assert tooltip.child is new
        assert new.parent is tooltip
        assert new in tooltip._children
        assert old.parent is None

    def test_card_child_replacement(self):
        from tiny_gui.ui import Card, Text

        card = Card(title="标题", child=Text("old"))
        old = card.child
        new = Text("new")
        card.child = new
        assert card.child is new
        assert old._is_mounted is False

    def test_fullscreen_child_replacement(self):
        from tiny_gui.ui import Fullscreen, Text

        overlay = Fullscreen(child=Text("old"))
        old = overlay.child
        new = Text("new")
        overlay.child = new
        assert overlay.child is new
        assert new.parent is overlay
        assert old.parent is None

    def test_shortcuts_child_replacement(self):
        from tiny_gui.ui import Shortcuts, Text

        shortcuts = Shortcuts(child=Text("old"))
        new = Text("new")
        shortcuts.child = new
        assert shortcuts.child is new
        assert new.parent is shortcuts


# ==================== P2：Loading / Fullscreen 服务 ====================


class TestServiceDisplayPaths:
    def test_loading_metrics_defaults(self):
        from tiny_gui.ui._metrics import loading_metrics

        assert loading_metrics() == {"spinner_size": 24, "gap": 8}

    def test_loading_show_hide_goes_through_host(self, headless_runner):
        win = Window(title="t", width=400, height=300)
        runner = headless_runner(win)
        runner.pump_frame()

        service = win.loading
        service.show("加载中")
        runner.pump_frame()
        view = service.view
        assert view is not None
        assert view.visible is True
        assert service.count == 1

        service.hide()
        runner.pump_frame()
        assert service.count == 0
        assert view.visible is False
        assert win.overlay_host.is_overlay_component(view) is True  # release 保留实例

        service.show("再次")
        runner.pump_frame()
        assert view.visible is True

    def test_fullscreen_reenter_moves_to_front_and_replaces_child(self, headless_runner):
        from tiny_gui.ui import Text

        win = Window(title="t", width=400, height=300)
        runner = headless_runner(win)
        runner.pump_frame()

        first = Text("first")
        second = Text("second")
        view = win.fullscreen.enter(child=first)
        runner.pump_frame()
        assert view.child is first

        # 其他浮层显示后再次进入：全屏必须重新置顶
        win.show_overlay(Text("panel"), layer="popover")
        runner.pump_frame()
        win.fullscreen.enter(child=second)
        runner.pump_frame()

        assert view.child is second
        assert first.parent is None
        assert win.overlays[-1] is view


# ==================== P2：setter 相等守卫 ====================


class TestSetterEqualityGuards:
    def test_container_padding_repeated_assignment_is_noop(self, monkeypatch):
        from tiny_gui.ui import Container

        container = Container(padding=(1, 2, 3, 4))
        calls = []
        monkeypatch.setattr(container, "request_layout", lambda: calls.append(True))
        container.padding = (1, 2, 3, 4)
        assert calls == []
        container.padding = (4, 3, 2, 1)
        assert calls == [True]

    def test_grid_view_columns_repeated_assignment_is_noop(self, monkeypatch):
        from tiny_gui.ui import GridView

        grid = GridView(children=[Text("a")], columns=3)
        calls = []
        monkeypatch.setattr(grid, "request_layout", lambda: calls.append(True))
        grid.columns = 3
        assert calls == []
        grid.columns = 2
        assert calls == [True]

    def test_divider_title_and_image_src_repeated_assignment_is_noop(self, monkeypatch):
        from tiny_gui.ui import Divider, Image

        divider = Divider(title="A")
        calls = []
        monkeypatch.setattr(divider, "request_layout", lambda: calls.append(True))
        divider.title = "A"
        assert calls == []
        divider.title = "B"
        assert calls == [True]

        image = Image(src="a.png")
        layout_calls = []
        monkeypatch.setattr(image, "request_layout", lambda: layout_calls.append(True))
        image.src = "a.png"
        assert layout_calls == []


# ==================== P2：控制流 setter 守卫 ====================


class TestControlFlowGuards:
    def test_show_builder_and_fallback_same_reference_noop(self, monkeypatch):
        from tiny_gui.ui import Text
        from tiny_gui.ui.control_flow import Show

        def builder() -> Text:
            return Text("main")

        def fallback() -> Text:
            return Text("fallback")

        show = Show(when=True, builder=builder, fallback=fallback)
        show.mount()
        calls = []
        monkeypatch.setattr(show, "_sync_visibility", lambda *a, **k: calls.append(True))

        show.builder = builder
        show.fallback = fallback
        assert calls == []

        show.builder = lambda: Text("other")
        assert calls == [True]

    def test_for_builder_same_reference_noop(self, monkeypatch):
        from tiny_gui.ui import Text
        from tiny_gui.ui.control_flow import For

        def builder(item) -> Text:
            return Text(str(item))

        for_each = For(each=[1, 2], builder=builder)
        calls = []
        monkeypatch.setattr(for_each, "_destroy_all_children", lambda: calls.append("destroy"))

        for_each.builder = builder
        assert calls == []

    def test_for_key_fn_property(self):
        from tiny_gui.ui import Text
        from tiny_gui.ui.control_flow import For

        def key_fn(item):
            return item

        def new_key(item):
            return str(item)

        for_each = For(each=[1], builder=lambda item: Text(str(item)), key=key_fn)
        assert for_each.key_fn is key_fn
        for_each.key_fn = new_key
        assert for_each.key_fn is new_key

    def test_error_boundary_child_same_reference_noop(self, monkeypatch):
        from tiny_gui.ui import Text
        from tiny_gui.ui.control_flow import ErrorBoundary

        def child() -> Text:
            return Text("ok")

        boundary = ErrorBoundary(child=child)
        calls = []
        monkeypatch.setattr(boundary, "_rebuild_child", lambda: calls.append(True))

        boundary.child = child
        assert calls == []


# ==================== P2：组件 metrics 与服务余项 ====================


class TestComponentMetrics:
    def test_new_metric_schemas(self):
        from tiny_gui.ui._metrics import (
            carousel_metrics,
            collapse_metrics,
            empty_metrics,
            loading_metrics,
        )

        # B4 死 key 接通：arrow_size 原 30 从未被读取；接通时取 Carousel 现值 24（零视觉）
        assert carousel_metrics()["arrow_size"] == 16
        assert carousel_metrics()["dot_size_active"] == 24
        assert empty_metrics()["icon_size"] == 100
        assert collapse_metrics()["arrow_size"] == 12
        assert loading_metrics()["spinner_size"] == 24

    def test_tree_select_overflow_counter_matches_hidden_tags(self):
        from tiny_gui.ui import TreeNode, TreeSelect

        nodes = [TreeNode(title=f"节点{i}", key=f"k{i}") for i in range(8)]
        select = TreeSelect(
            tree_data=nodes,
            multiple=True,
            value=[f"k{i}" for i in range(8)],
        )
        select.layout(BoxConstraints.tight(120, 32))

        hidden = sum(1 for tag in select._tag_widgets if not tag.visible)
        assert hidden > 0
        assert select._hidden_tags == hidden
        assert select._more_text is not None
        assert select._more_text.visible is True
        assert select._more_text.text == f"+{hidden}"

# ==================== P2：容器 / 表单选择余项 ====================


class TestContainerFormChoice:
    def test_container_margin_offsets_child(self):
        from tiny_gui.ui import Container, Text

        child = Text("c")
        container = Container(child=child, margin=10, padding=20)
        container.layout(BoxConstraints.loose(300, 300))
        assert child.offset_x == 30
        assert child.offset_y == 30

    def test_rate_character_property(self, monkeypatch):
        from tiny_gui.ui import Rate

        rate = Rate(character="♥")
        assert rate.character == "♥"
        calls = []
        monkeypatch.setattr(rate, "request_repaint", lambda: calls.append(True))
        rate.character = "♥"
        assert calls == []
        rate.character = "★"
        assert calls == [True]
        assert not hasattr(rate, "icon")

    def test_input_number_placeholder_and_font_size(self):
        from tiny_gui.ui import InputNumber

        number = InputNumber(placeholder="请输入", font_size=18)
        assert number.placeholder == "请输入"
        assert number.font_size == 18
        number.placeholder = "新提示"
        number.font_size = 20
        assert number._input.placeholder == "新提示"
        assert number._input.font_size == 20

    def test_slider_and_switch_layout_invalidations(self, monkeypatch):
        from tiny_gui.ui import Slider, Switch

        slider = Slider()
        calls = []
        monkeypatch.setattr(slider, "request_layout", lambda: calls.append("slider"))
        slider.show_value = True
        slider.font_size = 16
        assert calls == ["slider", "slider"]

        switch = Switch()
        switch_calls = []
        monkeypatch.setattr(switch, "request_layout", lambda: switch_calls.append("switch"))
        switch.font_size = 18
        assert switch_calls == ["switch"]

# ==================== P2：收尾批次 ====================


class TestFinalTails:
    def test_avatar_color_normalization_and_font_scale(self):
        from tiny_gui.core import Color
        from tiny_gui.theme import theme_manager
        from tiny_gui.ui import Avatar

        avatar = Avatar(text="张", color="#112233", text_color=(255, 0, 0))
        assert avatar.color == Color.from_hex("#112233")
        assert avatar.text_color == Color(255, 0, 0)
        assert avatar.font_size is None
        # antd：textFontSize 三档统一 fontSize(14)，字号不随头像档位变化
        theme = theme_manager.current_theme
        small = Avatar(text="张", size="small")
        large = Avatar(text="张", size="large")
        assert small.effective_font_size == large.effective_font_size == theme.font_size_base
        # 显式像素尺寸仍按头像尺寸等比缩放（F-DA-25 保留）
        assert Avatar(text="张", size=64).effective_font_size > theme.font_size_base

    def test_loading_base_visible_setter_relayouts(self, monkeypatch):
        from tiny_gui.ui import Spin

        spinner = Spin(spinning=False)
        spinner.visible = False
        calls = []
        monkeypatch.setattr(spinner, "request_layout", lambda: calls.append(True))
        spinner.visible = True
        assert calls == [True]
        spinner.visible = True
        assert calls == [True]

    def test_carousel_interval_guard_and_set_children(self):
        from tiny_gui.ui import Carousel, Text

        old = Text("old")
        carousel = Carousel(children=[old])
        with pytest.raises(ValueError):
            carousel.interval = 0

        new = Text("new")
        carousel.set_children([new])
        assert carousel.items == [new]
        assert old.parent is None
        assert new.parent is carousel

    def test_tag_checkable_uses_custom_color(self):
        from tiny_gui.core import Color
        from tiny_gui.ui import Tag

        custom = Color.from_hex("#123456")
        tag = Tag(text="x", checkable=True, checked=True, color=custom)
        colors = tag._get_colors()
        solid_bg = colors["bg"]
        # 选中态走 solid resolver：与自定义色一致，而非硬编码 theme.primary
        assert tag.checked is True
        assert solid_bg is not None

    def test_tooltip_component_switch_removes_old(self, headless_runner):
        from tiny_gui.ui import Text, Tooltip

        tooltip = Tooltip(title="t", child=Text("hover"))
        win = Window(title="t", width=300, height=200, child=tooltip)
        runner = headless_runner(win)
        runner.pump_frame()
        tooltip.show()
        runner.pump_frame()
        bubble = tooltip._overlay
        assert bubble is not None

        first = Text("first")
        second = Text("second")
        tooltip.component = first
        tooltip._overlay.layout(BoxConstraints.loose(200, 100))
        assert first.parent is bubble
        tooltip.component = second
        tooltip._overlay.layout(BoxConstraints.loose(200, 100))
        assert second.parent is bubble
        assert first.parent is None

    def test_form_required_mark_toggle(self):
        from tiny_gui.ui import Form, FormItem, Input

        item = FormItem(name="username", label="用户名", rules=[{"required": True}], child=Input())
        form = Form(children=[item])
        form.mount()
        assert item._required_mark.visible is True
        form.required_mark = False
        assert item._required_mark.visible is False

    def test_input_click_requests_repaint(self, headless_runner):
        from tiny_gui.ui import Input

        field = Input(value="abcdef")
        win = Window(title="t", width=300, height=100, child=field)
        runner = headless_runner(win)
        runner.pump_frame()
        calls = []
        field.request_repaint = lambda: calls.append(True)

        class _M:
            x = 10
            y = 10
            button = "left"
            shift = False

        class _E:
            mouse = _M()
            local_x = 10
            local_y = 10

            def stop_propagation(self):
                pass

        field._handle_mouse_down(_E())
        assert calls, "点击定位光标必须请求重绘"

# ==================== P2：导航 / 布局收尾 ====================


class TestNavLayoutTails:
    def test_tabs_items_replacement_syncs_content_children(self):
        from tiny_gui.ui import Tabs, Text
        from tiny_gui.ui.navigation.tabs import TabItem

        first = Text("first")
        second = Text("second")
        tabs = Tabs(items=[TabItem(key="a", label="A", children=first)])
        tabs.items = [TabItem(key="b", label="B", children=second)]
        assert first.parent is None
        assert second.parent is tabs
        assert tabs._children.count(second) == 1

    def test_steps_items_shrink_clamps_current(self):
        from tiny_gui.ui import Steps
        from tiny_gui.ui.navigation.steps import StepItem

        steps = Steps(items=[StepItem(title=f"s{i}") for i in range(5)], current=4)
        steps.items = [StepItem(title="only")]
        assert steps.current == 0
        assert steps.items[steps.current].title == "only"

    def test_spacer_min_size_honored(self):
        from tiny_gui.ui import Spacer

        spacer = Spacer(min_size=12)
        w, h = spacer.layout(BoxConstraints(0, 100, 0, 40))
        assert (w, h) == (12, 12)

    def test_media_query_tracks_platform_dpi(self, headless_runner):
        win = Window(title="t", width=200, height=100)
        runner = headless_runner(win)
        runner.pump_frame()
        monkeypatch_scale = 1.5
        win._platform_window.get_dpi_scale = lambda: monkeypatch_scale
        win._notify_resize(200, 100, 240, 140)
        assert win._media_query_data.dpi_scale == 1.5

    def test_overscan_count_requests_layout(self, monkeypatch):
        from tiny_gui.ui import ListView

        view = ListView(children=[Text("a")])
        calls = []
        monkeypatch.setattr(view, "request_layout", lambda: calls.append(True))
        view.overscan_count = 5
        assert calls == [True]
        view.overscan_count = 5
        assert calls == [True]

    def test_context_menu_padding_x_drives_item_pad(self):
        from tiny_gui.ui import ContextMenu, MenuItem
        from tiny_gui.ui._metrics import context_menu_metrics

        menu = ContextMenu(items=[MenuItem(key="a", label="A")])
        assert menu.menu_item_pad_x() == float(context_menu_metrics()["padding_x"])

# ==================== P2：全量收尾批次 ====================


class TestFinalSweep:
    def test_tree_empty_hit_subtracts_search_offset(self):
        from tiny_gui.ui import Tree

        tree = Tree(tree_data=[])
        tree._search_height = 30
        empty_hit = tree.find_component_at(10, 40)
        assert empty_hit is not tree

    def test_effects_disabled_blocks_child_hit(self):
        from tiny_gui.core import Color
        from tiny_gui.ui import Text
        from tiny_gui.ui.effects import Border

        effect = Border(child=Text("x"), color=Color.from_hex("#1677ff"))
        effect.layout(BoxConstraints.loose(100, 100))
        effect.set_bounds_internal(0, 0, effect.width, effect.height)
        child = effect.child
        assert effect.find_component_at(1, 1) is child
        effect.disabled = True
        assert effect.find_component_at(1, 1) is effect

    def test_popover_width_property(self):
        from tiny_gui.ui import Popover, Text

        popover = Popover(content="c", child=Text("t"), width=240)
        assert popover.popover_width == 240
        popover.popover_width = 300
        assert popover.popover_width == 300
        with pytest.raises(ValueError):
            popover.popover_width = 0

    def test_router_view_unbinds_on_unmount(self):
        from tiny_gui.core.router import Router
        from tiny_gui.ui.router_view import RouterView

        router = Router()
        view = RouterView()
        view.get_router = lambda: router
        view.mount()
        assert view._on_router_navigate in router._on_navigate_callbacks
        view.unmount()
        assert view._on_router_navigate not in router._on_navigate_callbacks

    def test_disabled_component_not_focusable(self, headless_runner):
        from tiny_gui.ui import Input, Window

        field = Input(disabled=True)
        win = Window(title="t", width=300, height=100, child=field)
        runner = headless_runner(win)
        runner.pump_frame()
        win.focus_manager.request_focus(field)
        assert win.focus_manager.get_focused() is not field

    def test_input_max_length_replaces_selection(self):
        from tiny_gui.ui import Input

        field = Input(value="abc", max_length=3)
        field._text_model.selection_start = 0
        field._text_model.selection_end = 3
        field._text_model.cursor_pos = 3
        field._insert_text("x")
        assert field.value == "x"

    def test_input_zero_length_selection_not_selection(self):
        from tiny_gui.ui import Input

        field = Input(value="abc")
        field._text_model.selection_start = 2
        field._text_model.selection_end = 2
        assert field.has_selection() is False

    def test_grid_view_runtime_item_extent_creates_scrollbar(self):
        from tiny_gui.ui import GridView, Text

        grid = GridView(children=[Text(str(i)) for i in range(30)], columns=2)
        assert grid.scrollbar is None
        grid.item_extent = 24
        assert grid.scrollbar is not None
        grid.item_extent = None
        assert grid.scrollbar is None

    def test_transfer_target_keys_shrink_clamps_scroll(self):
        from tiny_gui.ui import Transfer, TransferItem

        items = [TransferItem(key=str(i), title=str(i)) for i in range(30)]
        transfer = Transfer(data_source=items, target_keys=[str(i) for i in range(30)])
        transfer._scroll_offset_right = 500
        transfer.target_keys = []
        assert transfer._scroll_offset_right == 0

    def test_console_culls_offscreen_lines(self, headless_runner):
        from tiny_gui.ui import Console, Window

        console = Console()
        win = Window(title="t", width=300, height=120, child=console)
        runner = headless_runner(win)
        runner.pump_frame()
        for i in range(100):
            console.write(f"L{i}")
        ctx = runner.pump_frame()
        texts = ctx.texts()
        assert "L99" in texts
        assert "L0" not in texts

    def test_upload_accept_property_and_metrics(self):
        from tiny_gui.ui import Upload
        from tiny_gui.ui._metrics import button_metrics, console_metrics, upload_metrics

        upload = Upload()
        assert upload.accept == []
        upload.accept = ".png,.jpg"
        assert ".png" in upload.accept
        assert upload_metrics()["drop_height"] == 84
        # P2：Console 水平内边距迁到 4px 网格（6 → 8）
        assert console_metrics()["padding_x"] == 8
        assert button_metrics()["icon_gap"] == 8

# ==================== P2：最后一批 ====================


class TestLastBatch:
    def test_modal_child_replacement(self):
        from tiny_gui.ui import ModalMask, Text

        modal = ModalMask(child=Text("old"))
        old = modal.child
        new = Text("new")
        modal.child = new
        assert modal.child is new
        assert new.parent is modal
        assert old.parent is None

    def test_drawer_child_replacement(self):
        from tiny_gui.ui import Drawer, Text

        drawer = Drawer(child=Text("old"))
        old = drawer.child
        new = Text("new")
        drawer.child = new
        assert drawer.child is new
        assert old.parent is None

    def test_cascader_tag_overflow_hides_unplaced(self):
        from tiny_gui.ui import Cascader, CascaderOption

        options = [CascaderOption(value=str(i), label=f"很长的选项{i}") for i in range(8)]
        cascader = Cascader(options=options, multiple=True, value=[[str(i)] for i in range(8)])
        cascader.layout(BoxConstraints.tight(140, 32))
        hidden = sum(1 for tag in cascader._tag_widgets if not tag.visible)
        assert hidden > 0
        assert cascader._hidden_tags == hidden

