"""VirtualTable P2 表面收口回归（AUDIT_design_2026-11-30 §4.8）：

- F-TB-11：表尾汇总行 / 进度轨道 / 图片占位不再用页面级 ``bg_layout``——
  分别改为 ``fill_secondary`` / ``fill_secondary`` / ``bg_container``（中性填充 / 容器表面）；
- F-TB-12：新增容器表面 ``background_color`` / ``border_radius``：默认零绘制，
  显式背景时在行内容之前绘制圆角表面（默认 ``theme.border_radius_lg``，显式 0 直角）；
- F-TB-13：条件格式默认色改 primary 色板（data_bar → primary；color_scale →
  primary_bg→primary），语义色只在显式配置时使用；
- F-TB-14：长文本 / 表头 Tooltip 锚点按「单元格 + 冻结列绘制偏移」计算，左右冻结列不再错位；
- F-TB-16：空态「说明 + 下一步 + extra 操作」绘制，几何裁剪到表格可视矩形内，
  并保持既有 ``empty_tip`` / ``show_empty`` API（字符串 / 字典）兼容。
"""

from typing import Dict, List

import pytest

from lyncui.core import Color
from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Button, SizedBox, Table, TableColumn, Window
from lyncui.ui._empty_state import EMPTY_DESCRIPTION
from lyncui.ui._metrics import empty_metrics, table_metrics, table_tokens
from lyncui.ui.display.virtual_table.render.render_mixin import DEFAULT_EMPTY_NEXT_STEP
from lyncui.ui.enums import TableCellType

from ._spy_context import SpyContext

# ==================== 辅助 ====================


def _empty_graphic_count(ctx) -> int:
    """空态共享矢量插画的盒体矩形数（``fill_quaternary`` + ``border_secondary``）。"""
    theme = theme_manager.current_theme
    return sum(
        1
        for call in ctx.find_calls("draw_rectangle")
        if call["fill"] == theme.fill_quaternary and call["border"] == theme.border_secondary
    )


def _columns() -> List[TableColumn]:
    return [
        TableColumn("name", "Name", width=120),
        TableColumn("age", "Age", width=100),
        TableColumn("status", "Status", width=100),
    ]


def _rows(count: int = 6) -> List[Dict]:
    return [{"key": str(i), "name": f"row-{i}", "age": i, "status": "ok"} for i in range(count)]


def _mount(headless_runner, table: Table, width: int = 600, height: int = 400):
    box = SizedBox(width=width, height=height, child=table)
    window = Window(title="table-p2-surface", width=width, height=height, child=box)
    runner = headless_runner(window)
    ctx = runner.pump_frame()
    return runner, ctx, window


def _filled_rects(ctx) -> List[Dict]:
    return [call for call in ctx.find_calls("draw_rectangle") if call["fill"] is not None]


# ==================== F-TB-11 · 表面 token 角色 ====================


def test_summary_row_uses_footer_token_not_page_background(headless_runner):
    """表尾是「表内填充」：底色取 antd ``footerBg = colorFillAlterSolid``（2%），
    不再是页面级 bg_layout，也不是更深的 fill_secondary。"""
    theme = theme_manager.current_theme
    table = Table(
        columns=_columns(),
        data_source=_rows(),
        summary={"height": 40, "auto_sum": True},
    )
    _runner, ctx, _window = _mount(headless_runner, table)

    summary_y = table.height - table._summary_height
    summary_fills = [
        call["fill"]
        for call in _filled_rects(ctx)
        if abs(call["rect"].y - summary_y) < 0.5 and abs(call["rect"].height - table._summary_height) < 0.5
    ]
    assert theme.fill_quaternary in summary_fills
    assert theme.bg_layout not in summary_fills
    assert theme.fill_secondary not in summary_fills


def test_progress_track_uses_fill_secondary_not_page_background(headless_runner):
    """进度轨道是表内中性填充：fill_secondary（填充条仍为 primary）。"""
    theme = theme_manager.current_theme
    table = Table(
        columns=[TableColumn("p", "P", width=160, cell_type=TableCellType.PROGRESS)],
        data_source=[{"key": "0", "p": 0.5}],
    )
    _runner, ctx, _window = _mount(headless_runner, table)

    bars = [call for call in _filled_rects(ctx) if abs(call["rect"].height - 16.0) < 0.5]
    assert len(bars) == 2, "进度条应有轨道 + 填充两个矩形"
    assert bars[0]["fill"] == theme.fill_secondary
    assert bars[1]["fill"] == theme.primary
    assert theme.bg_layout not in {bar["fill"] for bar in bars}


def test_image_placeholder_uses_bg_container_not_page_background(headless_runner):
    """图片占位是表内容器表面：bg_container（不再用页面级 bg_layout）。"""
    theme = theme_manager.current_theme
    table = Table(
        columns=[TableColumn("img", "IMG", width=100, cell_type=TableCellType.IMAGE)],
        data_source=[{"key": "0", "img": "AB"}],
    )
    _runner, ctx, _window = _mount(headless_runner, table)

    placeholders = [
        call
        for call in _filled_rects(ctx)
        if call["rect"].width == call["rect"].height and 0 < call["rect"].width <= 32
    ]
    assert placeholders, "未找到图片占位方块"
    assert placeholders[0]["fill"] == theme.bg_container
    assert placeholders[0]["fill"] != theme.bg_layout


# ==================== F-TB-12 · Table 容器表面 ====================

_SURFACE_COLOR = Color.from_hex("#123456")


def _surface_calls(ctx, table: Table) -> List[Dict]:
    return [
        call
        for call in _filled_rects(ctx)
        if call["fill"] == _SURFACE_COLOR
        and call["rect"].x == 0
        and call["rect"].y == 0
        and call["rect"].width == table.width
        and call["rect"].height == table.height
    ]


def test_container_surface_drawn_by_default(headless_runner):
    """默认 background_color=None：绘制 Table token ``bg`` 的圆角容器表面。"""
    theme = theme_manager.current_theme
    table = Table(columns=_columns(), data_source=_rows())
    _runner, ctx, _window = _mount(headless_runner, table)

    full_size_filled = [
        call
        for call in _filled_rects(ctx)
        if call["rect"].width == table.width and call["rect"].height == table.height
    ]
    assert len(full_size_filled) == 1
    assert full_size_filled[0]["fill"] == table_tokens(table.size)["bg"]
    assert full_size_filled[0]["radius"] == float(theme.border_radius_lg)
    assert _surface_calls(ctx, table) == []


def test_container_surface_drawn_before_rows_with_lg_radius(headless_runner):
    """显式底色：行内容之前绘制整表圆角表面，圆角默认 theme.border_radius_lg。"""
    theme = theme_manager.current_theme
    table = Table(columns=_columns(), data_source=_rows(), background_color=_SURFACE_COLOR)
    _runner, ctx, _window = _mount(headless_runner, table)

    surfaces = _surface_calls(ctx, table)
    assert len(surfaces) == 1
    assert surfaces[0]["radius"] == float(theme.border_radius_lg)
    assert table.effective_border_radius == float(theme.border_radius_lg)

    surface_index = next(i for i, call in enumerate(ctx.calls) if call is surfaces[0])
    first_row_text = next(
        i
        for i, call in enumerate(ctx.calls)
        if call["method"] == "draw_text" and call["text"] == "row-0"
    )
    assert surface_index < first_row_text, "容器表面必须在行内容之前绘制"


def test_container_surface_explicit_zero_radius_is_square(headless_runner):
    """border_radius=0 是显式直角（不回退主题 lg）。"""
    table = Table(
        columns=_columns(),
        data_source=_rows(),
        background_color=_SURFACE_COLOR,
        border_radius=0,
    )
    _runner, ctx, _window = _mount(headless_runner, table)

    surfaces = _surface_calls(ctx, table)
    assert len(surfaces) == 1
    assert surfaces[0]["radius"] == 0.0
    assert table.effective_border_radius == 0.0


def test_container_surface_does_not_change_layout(headless_runner):
    """容器表面不参与布局 / 命中：运行期设置底色后尺寸与 body 裁剪不变。"""
    table = Table(columns=_columns(), data_source=_rows())
    runner, _ctx, _window = _mount(headless_runner, table, width=600, height=400)
    size_before = (table.width, table.height)
    body_before = table._body_clip()

    table.background_color = _SURFACE_COLOR
    ctx = runner.pump_frame()

    assert (table.width, table.height) == size_before
    assert table._body_clip() == body_before
    assert len(_surface_calls(ctx, table)) == 1


# ==================== F-TB-13 · 条件格式默认色 ====================


def _conditional_table(column: TableColumn) -> Table:
    table = Table(columns=[column], data_source=[{"key": "0", "v": 50}])
    table.layout(BoxConstraints.tight(320, 200))
    return table


def test_data_bar_default_color_is_primary():
    """data_bar 默认条色取主题 primary（不再默认 success 语义色）。"""
    theme = theme_manager.current_theme
    table = _conditional_table(TableColumn("v", "V", width=160))
    ctx = HeadlessGraphicsContext()
    table._render_data_bar(ctx, 50.0, 0.0, 0.0, 160.0, 40.0, {"min": 0, "max": 100})

    fills = [call["fill"] for call in ctx.find_calls("draw_rectangle")]
    assert fills == [theme.border_secondary, theme.primary]
    assert theme.success not in fills


def test_color_scale_default_uses_primary_palette_ends():
    """color_scale 默认色阶两端取 primary 色板（primary_bg → primary）。"""
    theme = theme_manager.current_theme
    table = _conditional_table(TableColumn("v", "V", width=160))

    low_ctx = HeadlessGraphicsContext()
    table._render_color_scale(low_ctx, 0.0, 0.0, 0.0, 160.0, 40.0, {"min": 0, "max": 100})
    low_fill = low_ctx.find_calls("draw_rectangle")[-1]["fill"]
    assert low_fill == theme.primary_bg.with_alpha(80)
    assert low_fill != theme.error.with_alpha(80)

    high_ctx = HeadlessGraphicsContext()
    table._render_color_scale(high_ctx, 100.0, 0.0, 0.0, 160.0, 40.0, {"min": 0, "max": 100})
    high_fill = high_ctx.find_calls("draw_rectangle")[-1]["fill"]
    assert high_fill == theme.primary.with_alpha(80)
    assert high_fill != theme.success.with_alpha(80)


def test_conditional_format_explicit_colors_still_apply():
    """显式语义色配置仍生效（默认改 primary 不影响用户覆盖）。"""
    table = _conditional_table(TableColumn("v", "V", width=160))
    explicit_bar = Color.from_hex("#52C41A")
    explicit_low = Color.from_hex("#F5222D")
    explicit_high = Color.from_hex("#FAAD14")

    bar_ctx = HeadlessGraphicsContext()
    table._render_data_bar(
        bar_ctx, 50.0, 0.0, 0.0, 160.0, 40.0, {"min": 0, "max": 100, "color": "#52C41A"}
    )
    bar_fills = [call["fill"] for call in bar_ctx.find_calls("draw_rectangle")]
    assert bar_fills[-1] == explicit_bar

    scale_ctx = HeadlessGraphicsContext()
    table._render_color_scale(
        scale_ctx,
        100.0,
        0.0,
        0.0,
        160.0,
        40.0,
        {"min": 0, "max": 100, "min_color": "#F5222D", "max_color": "#FAAD14"},
    )
    scale_fill = scale_ctx.find_calls("draw_rectangle")[-1]["fill"]
    assert scale_fill == explicit_high.with_alpha(80)
    assert explicit_low.with_alpha(80) != explicit_high.with_alpha(80)


# ==================== F-TB-14 · 冻结列 Tooltip 锚点 ====================

_LONG_TEXT = "很长的单元格内容" * 6


def _frozen_tooltip_table(*, left_frozen: int = 0, right_frozen: int = 0) -> Table:
    columns = [
        TableColumn("c0", "C0", width=120),
        TableColumn("c1", "C1", width=120),
        TableColumn("c2", "C2", width=120),
    ]
    rows = [{"key": str(i), "c0": _LONG_TEXT, "c1": _LONG_TEXT, "c2": _LONG_TEXT} for i in range(3)]
    return Table(
        columns=columns,
        data_source=rows,
        frozen_col_count=left_frozen,
        right_frozen_col_count=right_frozen,
    )


def _row_tooltip_anchor_y(table: Table) -> float:
    return table._header_height + table._get_row_y_position(0) - table.scroll_offset + table.row_height / 2


def test_left_frozen_tooltip_anchor_matches_visual_rect(headless_runner):
    """左冻结列不随水平滚动，锚点按冻结偏移计算（旧 -h_offset 算法会偏移）。"""
    table = _frozen_tooltip_table(left_frozen=1)
    runner, _ctx, _window = _mount(headless_runner, table, width=300, height=300)
    table._on_h_scrollbar_scroll(30)
    runner.pump_frame()
    assert table._h_scroll_offset > 0

    widths = table._get_col_widths(table.width - table._v_scrollbar_width)
    starts = table._col_x_starts(widths)
    table._do_check_tooltip(0, starts[0] + 2.0, _row_tooltip_anchor_y(table))

    tooltip = table._cell_tooltip
    assert tooltip is not None
    abs_x, _abs_y = table.get_absolute_position()
    assert tooltip._arrow_target_x == pytest.approx(abs_x + starts[0] + widths[0] / 2.0)


def test_right_frozen_tooltip_anchor_matches_visual_rect(headless_runner):
    """右冻结列固定贴视口右缘，锚点按右冻结绘制偏移计算。"""
    table = _frozen_tooltip_table(right_frozen=1)
    runner, _ctx, _window = _mount(headless_runner, table, width=300, height=300)
    table._on_h_scrollbar_scroll(30)
    runner.pump_frame()
    assert table._h_scroll_offset > 0

    widths = table._get_col_widths(table.width - table._v_scrollbar_width)
    starts = table._col_x_starts(widths)
    table._do_check_tooltip(0, starts[-1] + 2.0, _row_tooltip_anchor_y(table))

    tooltip = table._cell_tooltip
    assert tooltip is not None
    abs_x, _abs_y = table.get_absolute_position()
    assert tooltip._arrow_target_x == pytest.approx(abs_x + starts[-1] + widths[-1] / 2.0)
    assert starts[-1] > 0  # 右冻结列贴着右缘，而非滚动列位置


def test_header_tooltip_anchor_matches_visual_rect(headless_runner):
    """表头 Tooltip 同样复用冻结列视觉矩形锚点。"""
    columns = [
        TableColumn("c0", "很长的表头标题文字" * 3, width=120),
        TableColumn("c1", "C1", width=200),
    ]
    table = Table(columns=columns, data_source=[{"key": "0", "c0": "x", "c1": "y"}], frozen_col_count=1)
    _runner, _ctx, _window = _mount(headless_runner, table, width=300, height=300)

    widths = table._get_col_widths(table.width - table._v_scrollbar_width)
    starts = table._col_x_starts(widths)
    table._check_header_tooltip_needed(starts[0] + 2.0)

    tooltip = table._cell_tooltip
    assert tooltip is not None
    abs_x, _abs_y = table.get_absolute_position()
    assert tooltip._arrow_target_x == pytest.approx(abs_x + starts[0] + widths[0] / 2.0)


# ==================== F-TB-16 · 空态品质 ====================


def test_empty_state_default_has_description_and_next_step(headless_runner):
    """默认空态：说明「暂无数据」+ 下一步引导 + 默认图形（不再只有一句文案）。"""
    table = Table(columns=_columns(), data_source=[])
    _runner, ctx, _window = _mount(headless_runner, table)

    texts = ctx.texts()
    assert EMPTY_DESCRIPTION in texts
    assert DEFAULT_EMPTY_NEXT_STEP in texts
    # 默认图形 = 共享矢量插画（与 Empty / draw_empty_state 同一实现）
    assert _empty_graphic_count(ctx) == 1
    # 空态仍是绘制型：不占状态子视图（既有契约不变）
    assert table._state_view is None


def test_empty_state_dict_renders_icon_details_with_empty_tokens(headless_runner):
    """dict 空态三通道：icon / description / details 走主题令牌（与 Empty 同字阶）。"""
    theme = theme_manager.current_theme
    table = Table(
        columns=_columns(),
        data_source=[],
        empty_tip={"text": "没有匹配结果", "icon": "X", "details": "调整筛选条件"},
    )
    _runner, ctx, _window = _mount(headless_runner, table)

    icon_call = next(call for call in ctx.find_calls("draw_text") if call["text"] == "X")
    assert icon_call["font"].size == empty_metrics()["icon_size"]
    assert icon_call["color"] == theme.text_quaternary

    description_call = next(
        call for call in ctx.find_calls("draw_text") if call["text"] == "没有匹配结果"
    )
    assert description_call["font"].size == theme.font_size_lg
    assert description_call["color"] == theme.text_secondary

    details_call = next(call for call in ctx.find_calls("draw_text") if call["text"] == "调整筛选条件")
    assert details_call["font"].size == theme.font_size_sm
    assert details_call["color"] == theme.text_tertiary


def test_empty_state_extra_action_is_drawn_and_clickable(headless_runner):
    """extra 槽位：操作按钮作为真实子组件绘制，并可点击（命中与绘制同源）。"""
    clicks: List[int] = []
    extra = Button(text="新建", on_click=lambda event=None: clicks.append(1))
    table = Table(
        columns=_columns(),
        data_source=[],
        empty_tip={"text": "暂无数据", "details": "添加第一条记录", "extra": extra},
    )
    runner, ctx, _window = _mount(headless_runner, table)

    assert "新建" in ctx.texts()
    assert table._empty_extra is extra

    x, y = extra.get_absolute_position()
    runner.click(int(x + extra.width / 2), int(y + extra.height / 2))
    assert clicks == [1]


def test_empty_state_geometry_clipped_to_table_rect(headless_runner):
    """长文案窄表：空态绘制裁剪到表格可视矩形内（不再固定 200px 文本盒越界）。"""
    long_description = "非常长的空态说明文字" * 6
    table = Table(
        columns=[TableColumn("name", "Name", width=120)],
        data_source=[],
        empty_tip={"text": long_description, "details": long_description},
    )
    _runner, ctx, _window = _mount(headless_runner, table, width=120, height=240)

    body = table._body_clip()
    calls = ctx.calls
    description_index = next(
        i
        for i, call in enumerate(calls)
        if call["method"] == "draw_text" and call["text"] == long_description
    )
    description_rect = calls[description_index]["rect"]
    assert description_rect.x >= body[0] - 0.01
    assert description_rect.x + description_rect.width <= body[0] + body[2] + 0.01
    assert description_rect.y >= body[1] - 0.01
    assert description_rect.y + description_rect.height <= body[1] + body[3] + 0.01

    body_clips = [
        i
        for i, call in enumerate(calls)
        if call["method"] == "clip_rect"
        and abs(call["x"] - body[0]) < 0.01
        and abs(call["y"] - body[1]) < 0.01
        and abs(call["w"] - body[2]) < 0.01
        and abs(call["h"] - body[3]) < 0.01
    ]
    assert body_clips, "空态未使用 body 裁剪"
    assert max(body_clips) < description_index
    assert any(call["method"] == "restore_clip" for call in calls[description_index:])


def test_string_empty_tip_is_still_supported(headless_runner):
    """既有 API 兼容：字符串 empty_tip 仍作为主文案绘制（并带默认图形）。"""
    table = Table(columns=_columns(), data_source=[], empty_tip="筛选后没有数据")
    _runner, ctx, _window = _mount(headless_runner, table)

    assert "筛选后没有数据" in ctx.texts()
    assert _empty_graphic_count(ctx) == 1
    assert EMPTY_DESCRIPTION not in ctx.texts()


def test_empty_extra_removed_when_data_arrives(headless_runner):
    """数据恢复后 extra 操作组件被摘除（不残留可点击的孤儿按钮）。"""
    extra = Button(text="新建")
    table = Table(
        columns=_columns(),
        data_source=[],
        empty_tip={"text": "暂无数据", "extra": extra},
    )
    runner, _ctx, _window = _mount(headless_runner, table)
    assert table._empty_extra is extra

    table.data_source = _rows(2)
    ctx = runner.pump_frame()

    assert table._empty_extra is None
    assert extra not in table._children
    assert extra.parent is None
    assert "新建" not in ctx.texts()


def test_runtime_empty_tip_with_extra_mounts_and_renders(headless_runner):
    """运行期把 extra 写入 empty_tip：绘制期同步挂载，补一帧布局后可见可点。"""
    clicks: List[int] = []
    table = Table(columns=_columns(), data_source=[])
    runner, _ctx, _window = _mount(headless_runner, table)
    assert table._empty_extra is None

    extra = Button(text="新建", on_click=lambda event=None: clicks.append(1))
    table.empty_tip = {"text": "暂无数据", "details": "添加第一条记录", "extra": extra}
    runner.pump_frame()  # 绘制期发现 extra → request_layout
    ctx = runner.pump_frame()  # 布局后绘制 extra

    assert table._empty_extra is extra
    assert "新建" in ctx.texts()
    x, y = extra.get_absolute_position()
    runner.click(int(x + extra.width / 2), int(y + extra.height / 2))
    assert clicks == [1]


def test_show_empty_false_removes_extra_action(headless_runner):
    """show_empty=False 时既零绘制也不再挂载 extra 子组件（opt-out 彻底）。"""
    extra = Button(text="新建")
    table = Table(
        columns=_columns(),
        data_source=[],
        show_empty=False,
        empty_tip={"text": "暂无数据", "extra": extra},
    )
    _runner, ctx, _window = _mount(headless_runner, table)

    assert "新建" not in ctx.texts()
    assert table._empty_extra is None
    assert extra not in table._children


# ==================== 附录 D 残余 · 色阶 alpha 走 metrics ====================


def test_color_scale_alpha_comes_from_metrics():
    """``_render_color_scale`` 的半透明底 alpha 不再写死 80，读 ``table_metrics()``。"""
    table = Table(columns=_columns(), data_source=[])
    table.layout(BoxConstraints(0, 500, 0, 400))
    ctx = SpyContext()
    table._render_color_scale(
        ctx,
        50.0,
        0.0,
        table._header_height,
        100.0,
        float(table_metrics()["row_height"]),
        {"type": "color_scale", "min": 0, "max": 100},
    )
    rects = [call for call in ctx.calls if call["method"] == "draw_rectangle"]
    assert rects, "色阶应绘制单元格底色"
    assert rects[-1]["fill"].a == table_metrics()["color_scale_alpha"]
