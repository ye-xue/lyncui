"""AUDIT_design_2026-12-06 P2 回归：状态 / 表面 / 命中 / compact。

覆盖：
- Select 空态下一步说明 + loading 态；Empty 默认下一步文案；
- Steps error 状态（全局 status / 逐项 StepItem.status）；
- Pagination 激活项边框转 primary；
- Wrap 默认 run_spacing ≥ spacing；
- ScrollView disabled 滚轮闸门、Scrollbar 命中 ≥24；
- Table 默认表面 / 8 圆角外框、数值千分位 / 精度 formatter；
- Chart 显式 surface_color；
- Notification padding 4px 网格与 compact 档；
- Table / ListView / Upload / Timeline / Picker compact 补档。
"""

import time

import pytest

from lyncui.core import Color
from lyncui.core.events import EventType, MouseEvent, MouseInputEvent
from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import (
    BoxConstraints,
    Card,
    Chart,
    ComponentSize,
    Empty,
    ListView,
    Pagination,
    ScrollView,
    Select,
    StepItem,
    Steps,
    Table,
    TableColumn,
    Tag,
    Window,
    Wrap,
)
from lyncui.ui._empty_state import EMPTY_DETAILS
from lyncui.ui._metrics import (
    notification_metrics,
    picker_metrics,
    table_metrics,
    table_tokens,
    timeline_metrics,
    upload_metrics,
)
from lyncui.ui.layouts import Scrollbar


def _compact_theme():
    original = theme_manager.current_theme
    theme = Theme(SeedTokens(name=f"_p2_compact_{time.perf_counter_ns()}", compact=True))
    theme_manager.register(theme)
    theme_manager.set_theme(theme.name)
    return original


def _compact_theme():
    original = theme_manager.current_theme
    theme = Theme(SeedTokens(name="_p2_compact", compact=True))
    theme_manager.register(theme)
    theme_manager.set_theme(theme.name)
    return original


def _restore_theme(original):
    theme_manager.set_theme(original.name)


# ==================== 空态 / 加载 / 状态 ====================


def test_empty_default_has_next_step_details():
    empty = Empty()
    assert empty.details == EMPTY_DETAILS
    assert EMPTY_DETAILS


def test_select_empty_state_has_details(headless_runner):
    select = Select()
    window = Window(title="select-empty", width=400, height=300, children=[select])
    runner = headless_runner(window)
    runner.pump_frame()
    select._open_dropdown()
    runner.pump_frame()
    for _ in range(10):
        window.animation_manager._last_frame_time = time.perf_counter() - 1.0 / 15.0
        runner.pump_frame()
    texts = runner.context.texts()
    assert "暂无数据" in texts
    assert EMPTY_DETAILS in texts


def test_select_loading_state_preempts_options(headless_runner):
    select = Select(options=[{"label": "A", "value": "A"}], loading=True)
    window = Window(title="select-loading", width=400, height=300, children=[select])
    runner = headless_runner(window)
    runner.pump_frame()
    select._open_dropdown()
    runner.pump_frame()
    for _ in range(10):
        window.animation_manager._last_frame_time = time.perf_counter() - 1.0 / 15.0
        runner.pump_frame()

    overlay = select._overlay
    assert overlay is not None
    assert overlay._options_list is not None
    loading_view = overlay._options_list.empty
    assert loading_view is not None and loading_view.visible
    assert select._get_dropdown_height() > 0
    # 加载中不绘制陈旧选项行
    assert select._overlay._option_rows == []
    assert "A" not in runner.context.texts()

    # 运行期结束加载：面板重建出选项
    select.loading = False
    runner.pump_frame()
    assert select._overlay is not None
    assert select._overlay._option_rows


def test_steps_error_status_uses_error_color():
    from lyncui.platform.headless import HeadlessGraphicsContext

    theme = theme_manager.current_theme
    steps = Steps(items=[StepItem("一"), StepItem("二"), StepItem("三")], current=1, status="error")
    steps.layout(BoxConstraints(0, 480, 0, 120))
    ctx = HeadlessGraphicsContext()
    steps.render(ctx)

    # antd 6.7.2 filled 变体：error 状态是「colorErrorBg 浅底 + colorError 内容」
    ellipses = ctx.find_calls("draw_ellipse")
    assert any(call["fill"] == theme.error_bg for call in ellipses)
    title = next(call for call in ctx.find_calls("draw_text") if call["text"] == "二")
    assert title["color"] == theme.error


def test_steps_item_status_overrides_global():
    steps = Steps(items=[StepItem("一", status="error"), StepItem("二")], current=1)
    assert steps._get_step_status(0) == "error"
    assert steps._get_step_status(1) == "active"

    # 全局 status 只覆盖当前步骤
    steps.status = "finish"
    assert steps._get_step_status(1) == "finished"
    assert steps._get_step_status(0) == "error"


def test_pagination_active_item_border_is_primary():
    from lyncui.platform.headless import HeadlessGraphicsContext

    theme = theme_manager.current_theme
    pagination = Pagination(total=50, current=2)
    pagination.layout(BoxConstraints(0, 500, 0, 60))
    ctx = HeadlessGraphicsContext()
    pagination.render(ctx)

    primary_borders = [
        call
        for call in ctx.find_calls("draw_rectangle")
        if call["border"] == theme.primary and call["border_width"] == 1
    ]
    assert primary_borders


# ==================== 布局 / 命中 ====================


def test_wrap_run_spacing_defaults_to_spacing():
    wrap = Wrap(spacing=12)
    assert wrap.run_spacing == 12
    assert Wrap(spacing=12, run_spacing=0).run_spacing == 0
    assert Wrap().run_spacing == 0


def test_scrollbar_hit_area_expands_to_24():
    bar = Scrollbar()
    bar.layout(BoxConstraints(0, 8, 0, 200))
    assert bar.width == 8
    assert bar.find_component_at(4, 100) is bar
    # 轨道左侧 8px 仍属 24 宽热区
    assert bar.find_component_at(-4, 100) is bar
    assert bar.find_component_at(-20, 100) is None
    bar.disabled = True
    assert bar.find_component_at(4, 100) is None


def test_scroll_view_disabled_blocks_wheel():
    from lyncui.ui import Component

    class Fixed(Component):
        def get_preferred_size(self):
            return (100, 800)

        def layout(self, constraints):
            self.width = min(100, constraints.max_width)
            self.height = min(800, constraints.max_height)
            return (self.width, self.height)

    view = ScrollView(child=Fixed(), scrollbar_mode="never")
    view.layout(BoxConstraints(0, 500, 0, 300))
    wheel = MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(10, 10, wheel_delta=-120))
    view._handle_mouse_wheel_event(wheel)
    assert view.scroll_offset == 40

    view.disabled = True
    view.scroll_offset = 0
    view._handle_mouse_wheel_event(
        MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(10, 10, wheel_delta=-120))
    )
    assert view.scroll_offset == 0


def test_checkable_tag_hit_area_expanded_vertically():
    tag = Tag(text="标签", checkable=True)
    tag.layout(BoxConstraints(0, 200, 0, 100))
    assert tag.height < 24
    # 视觉外 1px 仍在 ≥24 命中区内
    assert tag.find_component_at(2, tag.height + 0.5) is tag

    plain = Tag(text="标签")
    plain.layout(BoxConstraints(0, 200, 0, 100))
    assert plain.find_component_at(2, plain.height + 0.5) is None


# ==================== Surface / numbers ====================


def test_table_default_surface_uses_bg_token_with_radius(headless_runner):
    table = Table(
        columns=[TableColumn("name", "Name", width=120)],
        data_source=[{"key": "0", "name": "row"}],
    )
    window = Window(title="table-surface", width=400, height=300, child=table)
    runner = headless_runner(window)
    ctx = runner.pump_frame()
    surfaces = [
        call
        for call in ctx.find_calls("draw_rectangle")
        if call["fill"] == table_tokens(table.size)["bg"]
        and call["rect"].width == table.width
        and call["rect"].height == table.height
    ]
    assert surfaces
    assert surfaces[0]["radius"] == 8


def test_table_numeric_formatter_thousands_and_precision():
    column = TableColumn("amount", "Amount", thousands=True, precision=2)
    assert column.format_value(1234567.891, {}, 0) == "1,234,567.89"
    assert column.format_value(None, {}, 0) == ""
    assert column.format_value(True, {}, 0) == "True"
    assert column.format_value("N/A", {}, 0) == "N/A"
    assert TableColumn("v", "V", thousands=True).format_value(1234.5, {}, 0) == "1,234.5"
    assert TableColumn("v", "V").format_value(1234.5, {}, 0) == "1234.5"


def test_chart_surface_color_explicit_wins_and_falls_back():
    theme = theme_manager.current_theme
    chart = Chart(data=[1, 2])
    assert chart._surface_color() == theme.bg_layout

    background = Color.from_hex("#F5F7FA")
    chart.background_color = background
    assert chart._surface_color() == background

    surface = Color.from_hex("#112233")
    chart.surface_color = surface
    assert chart._surface_color() == surface


def test_fullscreen_content_max_width_centers_child():
    from lyncui.ui import Fullscreen, SizedBox

    child = SizedBox(width=400, height=200)
    fullscreen = Fullscreen(child=child, content_max_width=120)
    fullscreen._active = True  # 绕过全屏窗口副作用，仅验证布局
    fullscreen.layout(BoxConstraints(0, 300, 0, 200))
    assert child.width == 120
    assert child.offset_x == pytest.approx((300 - 120) / 2)


def test_modal_mask_reserves_safe_margin():
    from lyncui.ui import ModalMask, SizedBox

    theme = theme_manager.current_theme
    child = SizedBox(width=400, height=200)
    mask = ModalMask(child=child, open=True)
    mask.layout(BoxConstraints(0, 300, 0, 200))
    assert child.offset_x >= theme.spacing_lg
    assert child.offset_y >= theme.spacing_lg
    assert child.width <= 300 - theme.spacing_lg * 2
    assert child.height <= 200 - theme.spacing_lg * 2


def test_card_clickable_keyboard_activation(headless_runner):
    calls = []
    card = Card(title="卡片", child=None, on_click=lambda event: calls.append(event))
    window = Window(title="card-focus", width=400, height=300, child=card)
    runner = headless_runner(window)
    runner.pump_frame()

    window.focus_manager.request_focus(card)
    runner.press_key(13)  # Enter
    assert calls

    card.on_click = None
    calls.clear()
    window.focus_manager.request_focus(card)
    runner.press_key(13)
    assert calls == []


# ==================== compact 补档 ====================


def test_notification_padding_on_4px_grid_and_compact_shrinks():
    metrics = notification_metrics()
    for key in ("padding_top", "padding_bottom", "padding_left", "group_left", "group_right", "close_inset"):
        assert metrics[key] % 4 == 0, (key, metrics[key])

    original = _compact_theme()
    try:
        compact = notification_metrics()
        assert compact["padding_top"] < metrics["padding_top"]
        assert compact["icon_size"] < metrics["icon_size"]
        assert compact["close_size"] < metrics["close_size"]
    finally:
        _restore_theme(original)


def test_table_list_upload_timeline_picker_compact_tables():
    base_table = table_metrics()
    base_upload = upload_metrics()
    base_timeline = timeline_metrics()
    base_picker = picker_metrics(ComponentSize.MEDIUM)

    original = _compact_theme()
    try:
        assert table_metrics()["row_height"] < base_table["row_height"]
        assert table_metrics()["header_height"] < base_table["header_height"]
        # ListView 复用 Table 行高（同一 token 源）
        assert ListView(size="medium").effective_row_height == table_metrics()["row_height"]
        assert upload_metrics()["row_height"] < base_upload["row_height"]
        assert timeline_metrics()["min_height"] < base_timeline["min_height"]
        assert picker_metrics(ComponentSize.MEDIUM)["panel_padding"] < base_picker["panel_padding"]
        assert picker_metrics(ComponentSize.MEDIUM)["padding_x"] < base_picker["padding_x"]
    finally:
        _restore_theme(original)
