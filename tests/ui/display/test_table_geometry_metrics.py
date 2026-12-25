"""Table 几何 / 字号 metrics 回归（task-33 / F-TB-15 残余 + F-TB-17 副项）。

覆盖：
- 进度条单元格百分比文字 ``font_size_xs``(10) → ``font_size_sm``(12)，
  条高改为独立 metrics ``progress_bar_height`` 并保持既有 16px 视觉不变；
- 展开三角手绘几何（首列左侧视觉带宽度 / 三角 x 区间 / 上下半高）与
  排序指示器手绘几何（指示器宽高 / 列右间距 / 三角半宽 / 序号间距）迁移到
  ``table_metrics()``：默认值与迁移前字面量一致（快照式断言），组件覆盖生效；
- ``_SCHEMA_KEYS["table"]`` 三档（small / medium / large）完整登记新键。

渲染断言用 ``HeadlessGraphicsContext``（路径操作可断言）与 ``SpyContext``
（矩形 / 多边形调用可断言）。
"""

import itertools
from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional

import pytest

from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import BoxConstraints, ComponentSize, Table, TableColumn, Text
from lyncui.ui._metrics import _SCHEMA_KEYS, table_metrics
from lyncui.ui.enums import TableCellType

from ._spy_context import SpyContext

_THEME_SEQ = itertools.count()

#: F-TB-15 / F-TB-17 迁移新增的 Table 几何 metrics（三档同值，默认视觉零变化）
_TABLE_GEOMETRY_DEFAULTS = {
    "progress_bar_height": 16,
    "expand_caret_width": 14,
    "expand_caret_half_height": 3,
    "expand_caret_top_offset": 2,
    "sort_indicator_size": 16,
    "sort_indicator_gap": 4,
    "sort_indicator_arrow_size": 3,
    "sort_indicator_up_ratio": 30,
    "sort_indicator_down_ratio": 70,
    "sort_indicator_number_gap": 2,
}

_TABLE_SIZES = (ComponentSize.SMALL, ComponentSize.MEDIUM, ComponentSize.LARGE)


@pytest.fixture
def default_theme():
    """切回默认 light 主题，测试结束恢复原主题。"""
    original = theme_manager.current_theme.name
    theme_manager.set_theme("light")
    try:
        yield theme_manager.current_theme
    finally:
        theme_manager.set_theme(original)


@contextmanager
def _seeded_theme(components: Optional[Dict[str, Dict[str, Any]]] = None) -> Iterator[Theme]:
    """注册唯一 name 的组件覆盖主题并切换；退出时恢复原主题名。"""
    original = theme_manager.current_theme.name
    name = f"_p2_table_geometry_{next(_THEME_SEQ)}"
    theme_manager.register(Theme(SeedTokens(name=name, components=components)))
    theme_manager.set_theme(name)
    try:
        yield theme_manager.current_theme
    finally:
        theme_manager.set_theme(original)


# ==================== 辅助 ====================


def _make_table(**kwargs: Any) -> Table:
    columns = kwargs.pop("columns", [TableColumn(data_index="name", title="名称", width=160)])
    data = kwargs.pop("data_source", [{"key": "0", "name": "张三"}, {"key": "1", "name": "李四"}])
    return Table(columns=columns, data_source=data, **kwargs)


def _make_progress_table() -> Table:
    return _make_table(
        columns=[TableColumn(data_index="p", title="进度", width=120, cell_type=TableCellType.PROGRESS)],
        data_source=[{"key": "0", "p": 0.5}],
    )


def _make_expandable_table() -> Table:
    return _make_table(
        columns=[TableColumn(data_index="name", title="名称", width=140)],
        data_source=[{"key": str(i), "name": f"row-{i}"} for i in range(5)],
        expandable=True,
        expand_render=lambda record, idx: Text(text="detail"),
    )


def _path_ops(ctx: "_PathCaptureContext", index: int) -> List[Dict[str, Any]]:
    """第 ``index`` 次 ``draw_path`` 的路径操作快照。"""
    return ctx.path_ops[index]


class _PathCaptureContext(HeadlessGraphicsContext):
    """记录 ``draw_path`` 时刻的路径操作快照。

    ``HeadlessPath.dispose()`` 会清空 ``ops``，而组件在 ``draw_path`` 后立即
    dispose 路径；这里在绘制时深拷贝 ops，便于做几何快照断言。
    """

    def __init__(self) -> None:
        super().__init__()
        self.path_ops: List[List[Dict[str, Any]]] = []

    def draw_path(self, path, *args: Any, **kwargs: Any) -> None:  # type: ignore[override]
        self.path_ops.append([dict(op) for op in path.ops])
        super().draw_path(path, *args, **kwargs)


# ==================== schema / 三档登记 ====================


def test_table_schema_registers_geometry_keys(default_theme):
    """新几何键登记进 ``_SCHEMA_KEYS``，且三档值一致。"""
    assert set(_TABLE_GEOMETRY_DEFAULTS) <= set(_SCHEMA_KEYS["table"])
    for size in _TABLE_SIZES:
        metrics = table_metrics(size)
        assert set(metrics) == set(_SCHEMA_KEYS["table"]), size.value
        for key, expected in _TABLE_GEOMETRY_DEFAULTS.items():
            assert metrics[key] == expected, f"{key}@{size.value}"


# ==================== 进度条单元格：字号 / 条高 ====================


def test_progress_percentage_font_uses_font_size_sm(default_theme):
    """百分比文字改 ``font_size_sm`` 且 ≥12（不再是 font_size_xs = 10）。"""
    table = _make_progress_table()
    table.layout(BoxConstraints.tight(400, 300))
    ctx = HeadlessGraphicsContext()
    table._render_progress_cell(ctx, table._columns[0], 0.5, 0, 0, 120, 40)

    text_calls = [call for call in ctx.calls if call["method"] == "draw_text" and call["text"] == "50%"]
    assert len(text_calls) == 1
    font = text_calls[0]["font"]
    assert int(font.size) == default_theme.font_size_sm
    assert int(font.size) >= 12
    assert int(font.size) != int(default_theme.font_size_xs)


def test_progress_bar_height_kept_and_independent_of_font(default_theme):
    """条高走独立 metrics（16），与迁移前 ``font_size_xs + 6`` 视觉一致。"""
    table = _make_progress_table()
    table.layout(BoxConstraints.tight(400, 300))
    ctx = HeadlessGraphicsContext()
    table._render_progress_cell(ctx, table._columns[0], 0.5, 0, 0, 120, 40)

    metrics = table_metrics()
    assert metrics["progress_bar_height"] == default_theme.font_size_xs + 6 == 16
    bars = ctx.rects()
    assert len(bars) == 2, "进度条应有背景 + 填充两个矩形"
    for bar in bars:
        assert bar.height == pytest.approx(16.0)
    # 胶囊半径 min(bar_radius, bar_height/2) = min(100, 8) = 8
    for call in [call for call in ctx.calls if call["method"] == "draw_rectangle"]:
        assert call["radius"] == pytest.approx(metrics["progress_bar_height"] / 2)


def test_progress_bar_height_reads_metrics_override(default_theme):
    """组件覆盖 ``progress_bar_height`` 生效（字号仍为 font_size_sm）。"""
    table = _make_progress_table()
    table.layout(BoxConstraints.tight(400, 300))
    with _seeded_theme({"Table": {"progress_bar_height": 20}}):
        ctx = HeadlessGraphicsContext()
        table._render_progress_cell(ctx, table._columns[0], 0.5, 0, 0, 120, 40)
        assert [bar.height for bar in ctx.rects()] == pytest.approx([20.0, 20.0])
        text_calls = [call for call in ctx.calls if call["method"] == "draw_text" and call["text"] == "50%"]
        assert int(text_calls[0]["font"].size) == theme_manager.current_theme.font_size_sm


# ==================== 展开三角：视觉带 / 手绘三角几何 ====================


def test_expand_caret_band_reads_metrics(default_theme):
    """``_expand_caret_geometry`` 的 14px 视觉带读 metrics（渲染 / 命中同源）。"""
    table = _make_expandable_table()
    table.layout(BoxConstraints.tight(700, 300))
    assert table._expand_caret_geometry() == (
        0.0,
        0.0,
        float(table_metrics()["expand_caret_width"]),
    )
    # 旧字面量快照：默认视觉带 14
    assert table._expand_caret_geometry() == (0.0, 0.0, 14.0)

    with _seeded_theme({"Table": {"expand_caret_width": 20}}):
        assert table._expand_caret_geometry() == (0.0, 0.0, 20.0)


def test_expand_caret_polygon_matches_previous_literals(default_theme):
    """折叠 / 展开态三角顶点与迁移前字面量一致（4 / 12 / 中间 8）。"""
    table = _make_expandable_table()
    table.layout(BoxConstraints.tight(700, 300))
    base_h = table._get_row_base_height(0)
    cy = table.header_height + table._get_row_y_position(0) - table.scroll_offset + base_h / 2

    def _polygons():
        ctx = SpyContext()
        table._render_expand_carets(ctx)
        return [call["points"] for call in ctx.calls if call["method"] == "draw_polygon"]

    collapsed = _polygons()[0]
    assert [p[0] for p in collapsed] == pytest.approx([4.0, 4.0, 12.0])
    assert [p[1] for p in collapsed] == pytest.approx([cy - 3, cy + 3, cy])

    table.toggle_row_expand_at(0)
    table.layout(BoxConstraints.tight(700, 300))
    expanded = _polygons()[0]
    assert [p[0] for p in expanded] == pytest.approx([4.0, 12.0, 8.0])
    assert [p[1] for p in expanded] == pytest.approx([cy - 2, cy - 2, cy + 3])


# ==================== 排序指示器：手绘几何 ====================


def _render_sort_indicator(table: Table, col_index: int = 0) -> _PathCaptureContext:
    ctx = _PathCaptureContext()
    table._render_sort_indicator(
        ctx,
        table._columns[col_index],
        cx=100.0,
        col_width=140.0,
        header_y=10.0,
        row_height=44.0,
    )
    return ctx


def _sorted_table(multiple_sort: bool = False) -> Table:
    return Table(
        columns=[
            TableColumn(data_index="name", title="名称", width=140, sorter=True),
            TableColumn(data_index="age", title="年龄", width=120, sorter=True),
        ],
        data_source=[{"key": "0", "name": "a", "age": 1}],
        multiple_sort=multiple_sort,
    )


def test_sort_indicator_geometry_matches_previous_literals(default_theme):
    """指示器 16×16 / 列右间距 4 / 三角半宽 3 / 上下基线 30%·70% 与旧字面量一致。"""
    table = _sorted_table()
    table.layout(BoxConstraints.tight(500, 300))
    table._sort_states = [("name", "ascend")]
    ctx = _render_sort_indicator(table)

    assert len(ctx.path_ops) == 2, "排序指示器应绘制上 / 下两个三角"
    up_ops = _path_ops(ctx, 0)
    down_ops = _path_ops(ctx, 1)

    rect_x = 100.0 + 140.0 - 16.0 - 4.0
    center_x = rect_x + 16.0 / 2
    rect_y = 10.0 + (44.0 - 16.0) / 2
    up_y = rect_y + 16.0 * 0.3
    down_y = rect_y + 16.0 * 0.7

    assert (up_ops[0]["x"], up_ops[0]["y"]) == (pytest.approx(center_x), pytest.approx(up_y - 3.0))
    assert (up_ops[1]["x"], up_ops[1]["y"]) == (pytest.approx(center_x - 3.0), pytest.approx(up_y))
    assert (up_ops[2]["x"], up_ops[2]["y"]) == (pytest.approx(center_x + 3.0), pytest.approx(up_y))

    assert (down_ops[0]["x"], down_ops[0]["y"]) == (
        pytest.approx(center_x - 3.0),
        pytest.approx(down_y),
    )
    assert (down_ops[1]["x"], down_ops[1]["y"]) == (
        pytest.approx(center_x + 3.0),
        pytest.approx(down_y),
    )
    assert (down_ops[2]["x"], down_ops[2]["y"]) == (
        pytest.approx(center_x),
        pytest.approx(down_y + 3.0),
    )


def test_sort_indicator_multiple_order_number_geometry(default_theme):
    """多列排序序号位置 / 宽度走 metrics 间距（迁移前 +2 / 宽度 -2）。"""
    table = _sorted_table(multiple_sort=True)
    table.layout(BoxConstraints.tight(500, 300))
    table._sort_states = [("name", "ascend"), ("age", "descend")]
    ctx = _render_sort_indicator(table, col_index=0)

    number_calls = [call for call in ctx.calls if call["method"] == "draw_text" and call["text"] == "1"]
    assert len(number_calls) == 1
    rect = number_calls[0]["rect"]
    metrics = table_metrics()
    rect_w = float(metrics["sort_indicator_size"])
    rect_x = 100.0 + 140.0 - rect_w - float(metrics["sort_indicator_gap"])
    rect_y = 10.0 + (44.0 - rect_w) / 2
    gap = float(metrics["sort_indicator_number_gap"])
    num_font_size = default_theme.font_size_sm

    assert rect.x == pytest.approx(rect_x + rect_w + gap)
    assert rect.y == pytest.approx(rect_y + (rect_w - num_font_size) / 2)
    assert rect.width == pytest.approx(num_font_size - gap)
    assert rect.height == pytest.approx(num_font_size)


def test_sort_indicator_reads_metrics_override(default_theme):
    """组件覆盖排序指示器几何 → 渲染位置同步变化（渲染与 metrics 同源）。"""
    table = _sorted_table()
    table.layout(BoxConstraints.tight(500, 300))
    table._sort_states = [("name", "ascend")]
    with _seeded_theme(
        {
            "Table": {
                "sort_indicator_size": 20,
                "sort_indicator_gap": 2,
                "sort_indicator_arrow_size": 4,
                "sort_indicator_up_ratio": 40,
                "sort_indicator_down_ratio": 60,
            }
        }
    ):
        ctx = _render_sort_indicator(table)
    assert len(ctx.path_ops) == 2
    up_ops = _path_ops(ctx, 0)
    rect_x = 100.0 + 140.0 - 20.0 - 2.0
    center_x = rect_x + 20.0 / 2
    rect_y = 10.0 + (44.0 - 20.0) / 2
    up_y = rect_y + 20.0 * 40.0 / 100.0
    assert (up_ops[0]["x"], up_ops[0]["y"]) == (pytest.approx(center_x), pytest.approx(up_y - 4.0))
    assert (up_ops[1]["x"], up_ops[1]["y"]) == (pytest.approx(center_x - 4.0), pytest.approx(up_y))
    assert (up_ops[2]["x"], up_ops[2]["y"]) == (pytest.approx(center_x + 4.0), pytest.approx(up_y))
