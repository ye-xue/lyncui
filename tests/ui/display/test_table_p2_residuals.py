"""VirtualTable P2 残余项回归（AUDIT_design_2026-11-30 §4.4 / §4.8）：

- F-TB-17：展开三角视觉 14px 热区 → 命中经 ``expand_hit_rect`` 外扩到 ≥24
  （视觉 / 布局不变；disabled 不响应；首列水平滚出时仍与视觉裁剪带同源）；
- F-TB-15：常规信息（多列排序序号）字号 ``font_size_xs``(10) → ``font_size_sm``(12)。
"""

from lyncui.platform.headless import HeadlessRunner
from lyncui.theme import theme_manager
from lyncui.ui import Table, TableColumn, Text, Window

from ._spy_context import SpyContext

# ==================== 辅助 ====================


def _columns():
    return [
        TableColumn("name", "Name", width=140, sorter=True),
        TableColumn("age", "Age", width=120, sorter=True),
        TableColumn("status", "Status", width=120),
    ]


def _rows(count: int = 12):
    return [{"key": str(i), "name": f"row-{i}", "age": i, "status": "ok"} for i in range(count)]


def _expandable_table(**kwargs):
    return Table(
        columns=_columns(),
        data_source=_rows(),
        expandable=True,
        expand_render=lambda record, idx: Text(text="detail"),
        **kwargs,
    )


def _mount(table, width: int = 700, height: int = 480):
    window = Window(title="table-p2", width=width, height=height, children=[table])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    return window, runner


def _row_center_y(table, row_idx: int = 0) -> int:
    return int(table.header_height + table._get_row_y_position(row_idx) + table.row_height / 2)


# ==================== F-TB-17 · 展开三角热区 ====================


def test_expand_caret_hit_range_at_least_24():
    table = _expandable_table()
    window, runner = _mount(table)
    try:
        hit = table._expand_caret_hit_range()
        assert hit is not None
        left, right = hit
        assert right - left >= 24.0 - 1e-6
        # 视觉几何不变：三角热区仍是首列左 14px（渲染 / 既有滚动语义共用）
        assert table._expand_caret_geometry() == (0.0, 0.0, 14.0)
    finally:
        runner.teardown()


def test_expand_caret_expanded_hit_toggles_beyond_old_visual_band():
    table = _expandable_table()
    window, runner = _mount(table)
    try:
        hit = table._expand_caret_hit_range()
        assert hit is not None
        # x=20 落在旧 14px 视觉带之外、新 ≥24 命中带之内
        click_x = int(hit[0]) + 20
        assert click_x >= 14
        click_y = _row_center_y(table, 0)

        runner.click(click_x, click_y)
        runner.pump_frame()
        assert table.expanded_row_keys == {"0"}

        runner.click(click_x, click_y)
        runner.pump_frame()
        assert table.expanded_row_keys == set()
    finally:
        runner.teardown()


def test_expand_caret_visual_and_layout_unchanged():
    table = _expandable_table()
    window, runner = _mount(table)
    try:
        ctx = SpyContext()
        table._render_expand_carets(ctx)
        points = next(c["points"] for c in ctx.calls if c["method"] == "draw_polygon")
        assert min(p[0] for p in points) == 4.0
        assert max(p[0] for p in points) == 12.0
        clip = next(c for c in ctx.calls if c["method"] == "clip_rect")
        assert clip["w"] == 14

        # 布局不变：行高 / 行偏移仍按 size 档位，命中带不参与布局
        assert table.row_height == 40.0
        assert table._get_row_y_position(1) == 40.0
        assert table._expand_caret_hit_range() is not None
    finally:
        runner.teardown()


def test_expand_caret_disabled_does_not_respond():
    table = _expandable_table()
    table.disabled = True
    window, runner = _mount(table)
    try:
        hit = table._expand_caret_hit_range()
        assert hit is not None
        click_y = _row_center_y(table, 0)

        runner.click(6, click_y)  # 旧视觉带内
        runner.click(int(hit[0]) + 20, click_y)  # 新外扩带内
        runner.pump_frame()
        assert table.expanded_row_keys == set()
    finally:
        runner.teardown()


def test_expand_caret_hit_matches_row():
    table = _expandable_table()
    window, runner = _mount(table)
    try:
        hit = table._expand_caret_hit_range()
        assert hit is not None
        click_x = int(hit[0]) + 20
        runner.click(click_x, _row_center_y(table, 2))
        runner.pump_frame()
        assert table.expanded_row_keys == {"2"}
    finally:
        runner.teardown()


def test_expand_caret_hit_keeps_visual_band_when_first_column_scrolled():
    table = Table(
        columns=[
            TableColumn("name", "Name", width=200, sorter=True),
            TableColumn("age", "Age", width=200, sorter=True),
        ],
        data_source=_rows(),
        expandable=True,
        expand_render=lambda record, idx: Text(text="detail"),
    )
    window, runner = _mount(table, width=300)
    try:
        table._on_h_scrollbar_scroll(6)
        runner.pump_frame()
        # 首列已水平滚出：三角被视口裁剪，命中与视觉裁剪带同源（不外扩）
        assert table._expand_caret_geometry() is not None
        assert table._expand_caret_hit_range() is None
    finally:
        runner.teardown()


def test_expand_caret_hit_defers_to_row_selection_column():
    """首列是内部选择列时，三角外扩带不得抢走该列的行选择点击。"""
    table = Table(
        columns=_columns(),
        data_source=_rows(),
        expandable=True,
        row_selection={"type": "checkbox"},
        expand_render=lambda record, idx: Text(text="detail"),
    )
    window, runner = _mount(table)
    try:
        runner.click(6, _row_center_y(table, 0))
        runner.pump_frame()
        assert table.expanded_row_keys == set()
        assert table.get_selected_rows() == [0]
    finally:
        runner.teardown()


# ==================== F-TB-15 · 常规字号不低于 12 ====================


def test_multiple_sort_sequence_uses_regular_font_size():
    table = Table(columns=_columns(), data_source=_rows(), multiple_sort=True)
    window, runner = _mount(table)
    try:
        table._sort_states = [("name", "ascend"), ("age", "descend")]
        table.request_repaint()
        ctx = runner.pump_frame()

        theme = theme_manager.current_theme
        assert theme.font_size_sm >= 12

        header_number_fonts = [
            float(call["font"].size)
            for call in ctx.calls
            if call["method"] == "draw_text"
            and call["text"] in {"1", "2"}
            and call["rect"].y < table.header_height
        ]
        assert header_number_fonts == [theme.font_size_sm, theme.font_size_sm]
    finally:
        runner.teardown()


def test_table_regular_text_uses_font_size_sm_or_larger():
    """表格常规信息（表头 / 正文）字号不低于 12；10 号仅密集 HUD / 角标保留。"""
    table = Table(columns=_columns(), data_source=_rows())
    window, runner = _mount(table)
    try:
        ctx = runner.pump_frame()
        theme = theme_manager.current_theme
        sizes = {float(call["font"].size) for call in ctx.calls if call["method"] == "draw_text"}
        assert sizes
        assert min(sizes) >= theme.font_size_sm
        assert min(sizes) >= 12
    finally:
        runner.teardown()
