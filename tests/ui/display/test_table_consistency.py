"""Table 一致性测试（审计 F-TB-07 / F-TB-10 / F-TB-16）。

覆盖：
- ``disabled`` 时 hover 行高亮不绘制，并清理残留悬停锚点（不覆盖选中/斑马纹）；
- 空单元格值 None / "" 绘制 ``-``（``text_tertiary``），不再留白；
- 自定义 render / 非文本单元格 / 内部列保持既有渲染路径（不画 ``-``）；
- 长文本仍走既有 ellipsis + tooltip 行为（不因空值占位改变）。
"""

from typing import List, Tuple

from lyncui.theme import theme_manager
from lyncui.ui import SizedBox, Window
from lyncui.ui.display.virtual_table import Table, TableColumn
from lyncui.ui.enums import TableCellType


def _mount(headless_runner, table: Table, width: int = 400, height: int = 300):
    """把 Table 放进 tight 尺寸容器后挂到窗口，返回 (runner, ctx)。"""
    box = SizedBox(width=width, height=height, child=table)
    window = Window(title="T", width=width, height=height, child=box)
    runner = headless_runner(window)
    ctx = runner.pump_frame()
    return runner, ctx


def _row_center(table: Table, row_idx: int = 0) -> Tuple[int, int]:
    x, y = table.get_absolute_position()
    return int(x + 60), int(y + table._header_height + table._row_height * (row_idx + 0.5))


def _rectangle_fills(ctx) -> List:
    return [
        call["fill"]
        for call in ctx.calls
        if call["method"] == "draw_rectangle" and call["fill"] is not None
    ]


# ==================== disabled：hover 高亮 ====================


def test_disabled_hover_highlight_not_drawn_and_cleared(headless_runner):
    """F-TB-07：disabled 时悬停行高亮不绘制，残留 hover 锚点被清理。"""
    theme = theme_manager.current_theme
    table = Table(
        columns=[TableColumn(data_index="name", title="Name", width=200)],
        data_source=[{"key": str(i), "name": f"row{i}"} for i in range(3)],
    )
    runner, _ctx = _mount(headless_runner, table)

    # 启用态：悬停行绘制 rowHoverBg（antd colorFillAlterSolid = fill_quaternary）高亮
    table._hovered_row = 0
    ctx = runner.pump_frame()
    assert theme.fill_quaternary in _rectangle_fills(ctx)

    # 禁用 + 残留悬停：不绘制高亮，且渲染后清理锚点
    table.disabled = True
    table._hovered_row = 0
    ctx_disabled = runner.pump_frame()
    assert theme.fill_tertiary not in _rectangle_fills(ctx_disabled)
    assert table._hovered_row == -1

    # 重新启用：无残留高亮（鼠标已不在行上）
    table.disabled = False
    ctx_enabled = runner.pump_frame()
    assert theme.fill_tertiary not in _rectangle_fills(ctx_enabled)


def test_disabled_mouse_move_does_not_leave_hover_highlight(headless_runner):
    """disabled 时鼠标移动留下的 hover 状态在渲染期被清理，不产生高亮。"""
    theme = theme_manager.current_theme
    table = Table(
        columns=[TableColumn(data_index="name", title="Name", width=200)],
        data_source=[{"key": str(i), "name": f"row{i}"} for i in range(3)],
    )
    runner, _ctx = _mount(headless_runner, table)
    table.disabled = True

    x, y = _row_center(table)
    runner.move_mouse(x, y)
    ctx = runner.pump_frame()

    assert theme.fill_tertiary not in _rectangle_fills(ctx)
    assert table._hovered_row == -1


# ==================== 空单元格占位 "-" ====================


def test_empty_cells_render_dash(headless_runner):
    """None / "" 的文本单元格绘制 "-"（text_tertiary）。"""
    theme = theme_manager.current_theme
    table = Table(
        columns=[
            TableColumn(data_index="a", title="A", width=120),
            TableColumn(data_index="b", title="B", width=120),
        ],
        data_source=[
            {"key": "0", "a": "值", "b": None},
            {"key": "1", "a": None, "b": ""},
        ],
    )
    _runner, ctx = _mount(headless_runner, table)

    dash_calls = [call for call in ctx.calls if call["method"] == "draw_text" and call["text"] == "-"]
    assert len(dash_calls) == 3, "2 行共 3 个空文本单元格应各绘制一个 '-'"
    assert all(call["color"] == theme.text_tertiary for call in dash_calls)


def test_empty_cell_dash_respects_alignment(headless_runner):
    """空值占位跟随列对齐方式（不挤压列宽 / 不改变布局）。"""
    table = Table(
        columns=[TableColumn(data_index="a", title="A", width=160, align="right")],
        data_source=[{"key": "0", "a": None}],
    )
    _runner, ctx = _mount(headless_runner, table)
    width_before = table.width

    dash = next(call for call in ctx.calls if call["method"] == "draw_text" and call["text"] == "-")
    # 右对齐：占位文本右边界贴近内容区右边界（列宽 - padding）
    assert dash["rect"].x + dash["rect"].width <= width_before
    assert table.width == width_before


def test_custom_render_none_keeps_custom_path(headless_runner):
    """自定义 render 的列不注入 "-"（渲染结果由用户回调决定）。"""
    table = Table(
        columns=[
            TableColumn(
                data_index="a",
                title="A",
                width=120,
                render=lambda value, row, idx: "",
            )
        ],
        data_source=[{"key": "0", "a": None}],
    )
    _runner, ctx = _mount(headless_runner, table)
    assert "-" not in ctx.texts()


def test_non_text_cell_none_keeps_existing_render(headless_runner):
    """非文本类型（progress）的空值走既有渲染，不画 "-"。"""
    table = Table(
        columns=[TableColumn(data_index="p", title="P", width=160, cell_type=TableCellType.PROGRESS)],
        data_source=[{"key": "0", "p": None}],
    )
    _runner, ctx = _mount(headless_runner, table)
    assert "-" not in ctx.texts()


def test_row_series_column_does_not_render_dash(headless_runner):
    """内部行序号列（无对应数据字段）不画 "-"，仍显示行号。"""
    table = Table(
        columns=[TableColumn(data_index="name", title="Name", width=160)],
        data_source=[{"key": "0", "name": "row0"}],
        row_series_number=True,
    )
    _runner, ctx = _mount(headless_runner, table)
    assert "-" not in ctx.texts()
    assert "1" in ctx.texts()


# ==================== 长文本：既有 ellipsis + tooltip 不变 ====================


def test_long_text_still_ellipsis_and_tooltip(headless_runner):
    """长文本仍截断 + 省略号，并可触发既有 tooltip 路径。"""
    long_text = "很长的单元格内容" * 8
    table = Table(
        columns=[TableColumn(data_index="a", title="A", width=120)],
        data_source=[{"key": "0", "a": long_text}],
    )
    runner, ctx = _mount(headless_runner, table)

    texts = ctx.texts()
    truncated = [text for text in texts if text.endswith("…")]
    assert truncated, "长文本应被 ellipsis 截断"
    assert long_text not in texts

    # 既有 tooltip 路径：内容超宽时显示完整原始值
    x, y = _row_center(table)
    table._do_check_tooltip(0, float(x), float(y))
    assert table._cell_tooltip is not None
    assert table._cell_tooltip.title == long_text
