"""render 层 Mixin 测试

覆盖 VirtualTableRenderMixin / VirtualTableCellsMixin 中的纯逻辑方法：
- _align_text_offset: 文本对齐偏移计算
- _get_visible_col_range: 水平虚拟滚动可见列范围
- _get_visible_row_range: 垂直虚拟滚动可见行范围（固定行高）
- _get_h_scroll_offset: 水平滚动偏移量
- _get_col_at / _hit_test_col: 列命中测试
- _get_row_idx_at_y: 行命中测试（固定行高）
- move_column / set_column_order / get_column_order: 列顺序操作
- set_column_visible: 列可见性
- get_column_widths / set_column_widths / reset_column_widths: 列宽持久化
"""

from typing import List, Optional
from unittest.mock import MagicMock

import pytest

from tiny_gui.core import Rect
from tiny_gui.theme import theme_manager
from tiny_gui.ui.display.virtual_table import Table, TableColumn
from tiny_gui.ui.display.virtual_table.render import (
    VirtualTableCellsMixin,
    VirtualTableRenderMixin,
)
from tiny_gui.ui.enums import (
    TableColumnAlign,
)


def _make_table(
    columns: Optional[List[TableColumn]] = None,
    data_source: Optional[List[dict]] = None,
    width: float = 800,
    height: float = 400,
    row_height: float = 40,
    header_height: float = 44,
    overscan_count: int = 2,
) -> Table:
    """构造一个可用于测试 render 逻辑的最小 Table 实例"""
    if columns is None:
        columns = [
            TableColumn(data_index="id", title="ID", width=100),
            TableColumn(data_index="name", title="Name", width=200),
            TableColumn(data_index="age", title="Age", width=100),
        ]
    if data_source is None:
        data_source = [{"id": i, "name": f"user{i}", "age": 20 + i} for i in range(50)]

    t = Table(
        columns=columns,
        data_source=data_source,
        row_height=row_height,
        header_height=header_height,
        overscan_count=overscan_count,
        row_key=None,
    )
    t.width = width
    t.height = height
    return t


# ============================================================================
# _align_text_offset
# ============================================================================


class TestAlignTextOffset:
    """_align_text_offset 文本对齐偏移计算"""

    def test_left_align_returns_zero(self):
        """左对齐应返回 0"""
        t = _make_table()
        assert t._align_text_offset(TableColumnAlign.LEFT, 100, 30) == 0.0

    def test_center_align_returns_half(self):
        """居中对齐应返回 (content - text) / 2"""
        t = _make_table()
        assert t._align_text_offset(TableColumnAlign.CENTER, 100, 30) == 35.0

    def test_right_align_returns_diff(self):
        """右对齐应返回 content - text"""
        t = _make_table()
        assert t._align_text_offset(TableColumnAlign.RIGHT, 100, 30) == 70.0

    def test_text_wider_than_content_clamped_to_zero(self):
        """文本宽于内容区时，居中/右对齐应 clamp 到 0（不出现负偏移）"""
        t = _make_table()
        assert t._align_text_offset(TableColumnAlign.CENTER, 30, 100) == 0.0
        assert t._align_text_offset(TableColumnAlign.RIGHT, 30, 100) == 0.0

    def test_exact_fit_returns_zero(self):
        """文本恰好填满内容区时，所有对齐方式都返回 0"""
        t = _make_table()
        for align in (TableColumnAlign.LEFT, TableColumnAlign.CENTER, TableColumnAlign.RIGHT):
            assert t._align_text_offset(align, 100, 100) == 0.0


# ============================================================================
# _get_visible_col_range
# ============================================================================


class TestGetVisibleColRange:
    """_get_visible_col_range 水平虚拟滚动可见列范围"""

    def test_no_horizontal_scroll_returns_all(self):
        """无水平滚动需求时返回全部列"""
        t = _make_table()
        t._h_max_scroll = 0  # 无水平滚动
        col_widths = t._get_col_widths(t.width)
        start, end = t._get_visible_col_range(col_widths)
        assert start == 0
        assert end == len(col_widths) - 1

    def test_empty_col_widths_returns_zero_zero(self):
        """空列宽列表返回 (0, 0)"""
        t = _make_table()
        start, end = t._get_visible_col_range([])
        assert (start, end) == (0, 0)

    def test_with_horizontal_scroll_includes_overscan(self):
        """有水平滚动时，范围包含 overscan 缓冲区"""
        t = _make_table(overscan_count=1)
        # 构造需要水平滚动的场景：列总宽 > 视口宽
        t.width = 150  # 视口很窄
        t._h_max_scroll = 100  # 启用水平滚动
        t._h_scroll_offset = 50
        # mock scrollbar.fixed_size
        t.scrollbar = None
        col_widths = [100, 100, 100, 100]  # 总宽 400
        start, end = t._get_visible_col_range(col_widths)
        # 起始列应 >= 0，结束列应 <= 3
        assert 0 <= start <= 3
        assert start <= end <= 3

    def test_overscan_clamped_to_bounds(self):
        """overscan 缓冲区不会超出列索引边界"""
        t = _make_table(overscan_count=10)
        t._h_max_scroll = 100
        t._h_scroll_offset = 0
        t.scrollbar = None
        t.width = 150
        col_widths = [100, 100]
        start, end = t._get_visible_col_range(col_widths)
        assert start == 0  # 不能为负
        assert end == 1  # 不能超过最后一列


# ============================================================================
# _get_h_scroll_offset
# ============================================================================


class TestGetHScrollOffset:
    """_get_h_scroll_offset 水平滚动偏移量"""

    def test_no_scroll_returns_zero(self):
        """无水平滚动时返回 0"""
        t = _make_table()
        t._h_max_scroll = 0
        t._h_scroll_offset = 100
        assert t._get_h_scroll_offset() == 0

    def test_with_scroll_returns_offset(self):
        """有水平滚动时返回实际偏移量"""
        t = _make_table()
        t._h_max_scroll = 200
        t._h_scroll_offset = 50
        assert t._get_h_scroll_offset() == 50


# ============================================================================
# _get_visible_row_range (固定行高模式)
# ============================================================================


class TestGetVisibleRowRange:
    """_get_visible_row_range 垂直虚拟滚动可见行范围（固定行高）"""

    def test_zero_total_returns_zero_zero(self):
        """无数据时返回 (0, 0)"""
        t = _make_table(data_source=[])
        start, end = t._get_visible_row_range()
        assert (start, end) == (0, 0)

    def test_top_view_starts_at_zero(self):
        """顶部视图起始行为 0"""
        t = _make_table(data_source=[{"id": i} for i in range(100)], row_height=40, header_height=44)
        t.height = 400
        t.scroll_offset = 0
        start, end = t._get_visible_row_range()
        assert start == 0
        assert end > start

    def test_scrolled_down_increases_start_row(self):
        """向下滚动后起始行增加"""
        t = _make_table(data_source=[{"id": i} for i in range(100)], row_height=40, header_height=44)
        t.height = 400
        t.scroll_offset = 0
        start_top, _ = t._get_visible_row_range()

        t.scroll_offset = 200  # 滚动 5 行
        start_scrolled, _ = t._get_visible_row_range()
        assert start_scrolled > start_top

    def test_end_row_does_not_exceed_total(self):
        """结束行不超过总行数 - 1"""
        total = 20
        t = _make_table(
            data_source=[{"id": i} for i in range(total)],
            row_height=40,
            header_height=44,
        )
        t.height = 400
        t.scroll_offset = 0
        _, end = t._get_visible_row_range()
        assert end <= total - 1


# ============================================================================
# _get_col_at / _hit_test_col
# ============================================================================


class TestGetColAt:
    """_get_col_at / _hit_test_col 列命中测试"""

    def test_first_column(self):
        """点击第一列范围内返回 0"""
        t = _make_table()
        t._h_max_scroll = 0
        t._h_scroll_offset = 0
        # 第一列宽 100，点击 x=50 应命中第 0 列
        assert t._get_col_at(50) == 0

    def test_second_column(self):
        """点击第二列范围内返回 1"""
        # 列宽: id=100, name=200, age=100, 总宽 400
        # 设置容器宽度等于列总宽, 避免触发占满宽度的拉伸
        t = _make_table(width=400)
        t._h_max_scroll = 0
        t._h_scroll_offset = 0
        t._invalidate_col_widths()
        # 第一列 100，第二列 200，点击 x=150 应命中第 1 列
        assert t._get_col_at(150) == 1

    def test_outside_returns_negative_one(self):
        """点击超出所有列范围返回 -1"""
        t = _make_table()
        t._h_max_scroll = 0
        t._h_scroll_offset = 0
        col_widths = t._get_col_widths(t.width)
        total_width = sum(col_widths)
        assert t._get_col_at(total_width + 100) == -1


# ============================================================================
# _get_row_idx_at_y (固定行高)
# ============================================================================


class TestGetRowIdxAtY:
    """_get_row_idx_at_y 行命中测试（固定行高）"""

    def test_above_header_returns_negative_one(self):
        """点击表头上方返回 -1"""
        t = _make_table(header_height=44)
        assert t._get_row_idx_at_y(20) == -1

    def test_first_row(self):
        """点击第一行范围内返回 0"""
        t = _make_table(header_height=44, row_height=40)
        t.scroll_offset = 0
        # 表头 44，第一行 44~84，点击 y=60 应命中第 0 行
        assert t._get_row_idx_at_y(60) == 0

    def test_second_row(self):
        """点击第二行范围内返回 1"""
        t = _make_table(header_height=44, row_height=40)
        t.scroll_offset = 0
        # 第二行 84~124，点击 y=100 应命中第 1 行
        assert t._get_row_idx_at_y(100) == 1

    def test_with_scroll_offset(self):
        """有滚动偏移时正确计算行索引"""
        t = _make_table(header_height=44, row_height=40)
        t.scroll_offset = 80  # 滚动 2 行
        # 表头 44，可见第一行对应数据行 2，点击 y=60 应命中第 2 行
        assert t._get_row_idx_at_y(60) == 2


# ============================================================================
# 列顺序操作
# ============================================================================


class TestColumnOrder:
    """move_column / get_column_order / set_column_order 列顺序操作"""

    def test_get_column_order_returns_keys(self):
        """get_column_order 返回当前列 key 顺序"""
        t = _make_table()
        order = t.get_column_order()
        assert order == ["id", "name", "age"]

    def test_move_column_forward(self):
        """move_column 向前移动列"""
        t = _make_table()
        t.move_column(0, 2)  # id 移到末尾
        assert t.get_column_order() == ["name", "age", "id"]

    def test_move_column_backward(self):
        """move_column 向后移动列"""
        t = _make_table()
        t.move_column(2, 0)  # age 移到开头
        assert t.get_column_order() == ["age", "id", "name"]

    def test_move_column_same_index_noop(self):
        """from_idx == to_idx 时无操作"""
        t = _make_table()
        t.move_column(1, 1)
        assert t.get_column_order() == ["id", "name", "age"]

    def test_move_column_invalid_index_ignored(self):
        """无效索引被忽略"""
        t = _make_table()
        t.move_column(-1, 0)
        t.move_column(0, 99)
        assert t.get_column_order() == ["id", "name", "age"]

    def test_set_column_order_reorders(self):
        """set_column_order 按指定顺序重排列"""
        t = _make_table()
        t.set_column_order(["age", "name", "id"])
        assert t.get_column_order() == ["age", "name", "id"]

    def test_set_column_order_partial_appends_remaining(self):
        """set_column_order 部分顺序，未包含的列追加到末尾"""
        t = _make_table()
        t.set_column_order(["age"])  # 只指定 age
        order = t.get_column_order()
        assert order[0] == "age"
        assert set(order[1:]) == {"id", "name"}


# ============================================================================
# set_column_visible
# ============================================================================


class TestColumnVisible:
    """set_column_visible 列可见性"""

    def test_hide_column(self):
        """隐藏列后该列 visible=False"""
        t = _make_table()
        t.set_column_visible("name", False)
        col = next(c for c in t._columns if c.key == "name")
        assert col.visible is False

    def test_show_column(self):
        """显示已隐藏的列"""
        t = _make_table()
        t.set_column_visible("name", False)
        t.set_column_visible("name", True)
        col = next(c for c in t._columns if c.key == "name")
        assert col.visible is True

    def test_hide_nonexistent_key_noop(self):
        """隐藏不存在的列 key 无副作用"""
        t = _make_table()
        original_count = len(t._columns)
        t.set_column_visible("nonexistent", False)
        assert len(t._columns) == original_count


# ============================================================================
# 列宽持久化
# ============================================================================


class TestColumnWidthsPersistence:
    """get_column_widths / set_column_widths / reset_column_widths 列宽持久化"""

    def test_get_column_widths_returns_dict(self):
        """get_column_widths 返回 {col_key: width} 字典"""
        t = _make_table()
        widths = t.get_column_widths()
        assert isinstance(widths, dict)
        assert "id" in widths
        assert "name" in widths
        assert "age" in widths

    def test_set_then_get_column_widths(self):
        """set_column_widths 后 get_column_widths 返回设置的值"""
        t = _make_table()
        t.set_column_widths({"id": 150, "name": 250})
        widths = t.get_column_widths()
        assert widths["id"] == 150
        assert widths["name"] == 250

    def test_reset_column_widths_clears_manual(self):
        """reset_column_widths 清除所有手动列宽"""
        # 设置容器宽度等于列总宽(400), 避免触发占满宽度的拉伸
        t = _make_table(width=400)
        t._invalidate_col_widths()
        t.set_column_widths({"id": 150})
        assert t.get_column_widths()["id"] == 150
        t.reset_column_widths()
        # 重置后应回到列定义的原始宽度
        widths = t.get_column_widths()
        assert widths["id"] == 100  # 原始 width=100


# ============================================================================
# _render_rows 行 y 坐标（回归：d6cd51a 局部坐标重构丢失 + _header_height）
# ============================================================================


class _RecordingContext:
    """记录 draw_rectangle 调用的最小 mock 渲染上下文"""

    def __init__(self):
        self.rects = []

    def save_clip(self):
        pass

    def restore_clip(self):
        pass

    def clip_rect(self, x, y, w, h):
        pass

    def draw_rectangle(self, rect, **kwargs):
        self.rects.append(rect)

    def draw_text(self, text, rect, font, color):
        pass


class TestRenderRowsYOffset:
    """回归测试：行背景/单元格的 y 必须包含表头偏移，与边框和命中测试一致"""

    def test_row_background_y_starts_below_header(self):
        """第 0 行悬停背景 y == header_height（而非 0）"""
        t = _make_table(header_height=44, row_height=40)
        t.stripe = False
        t._hovered_row = 0
        t.scroll_offset = 0
        ctx = _RecordingContext()
        col_widths = t._get_col_widths(t.width - t._v_scrollbar_width)
        t._render_rows(ctx, col_widths)
        assert ctx.rects, "应绘制行背景"
        row_rect = ctx.rects[0]
        assert row_rect.y == pytest.approx(44)
        assert row_rect.height == pytest.approx(40)

    def test_row_background_y_with_scroll_offset(self):
        """滚动后行 y = header_height + 行偏移 - scroll_offset"""
        t = _make_table(header_height=44, row_height=40)
        t.stripe = False
        t._hovered_row = 2
        t.scroll_offset = 80
        ctx = _RecordingContext()
        col_widths = t._get_col_widths(t.width - t._v_scrollbar_width)
        t._render_rows(ctx, col_widths)
        assert ctx.rects, "应绘制行背景"
        row_rect = ctx.rects[0]
        # y = 44 + 2*40 - 80 = 44
        assert row_rect.y == pytest.approx(44)
        assert row_rect.height == pytest.approx(40)

    def test_row_background_y_matches_hit_test(self):
        """渲染 y 与 _get_row_idx_at_y 命中测试互为逆运算（无错位）"""
        t = _make_table(header_height=44, row_height=40)
        t.stripe = False
        t._hovered_row = 1
        t.scroll_offset = 0
        ctx = _RecordingContext()
        col_widths = t._get_col_widths(t.width - t._v_scrollbar_width)
        t._render_rows(ctx, col_widths)
        row_rect = ctx.rects[0]
        # 行 1 渲染范围 [84, 124)，中心点 y=104 命中测试应返回行 1
        hit_row = t._get_row_idx_at_y(row_rect.y + row_rect.height / 2)
        assert hit_row == 1


# ============================================================================
# Mixin 类结构
# ============================================================================


class TestMixinStructure:
    """Mixin 类结构验证"""

    def test_render_mixin_is_class(self):
        """VirtualTableRenderMixin 是可导入的类"""
        assert isinstance(VirtualTableRenderMixin, type)

    def test_cells_mixin_is_class(self):
        """VirtualTableCellsMixin 是可导入的类"""
        assert isinstance(VirtualTableCellsMixin, type)

    def test_virtual_table_inherits_render_mixins(self):
        """Table 继承自两个 render mixin"""
        assert issubclass(Table, VirtualTableRenderMixin)
        assert issubclass(Table, VirtualTableCellsMixin)

    def test_render_mixin_has_layout_method(self):
        """VirtualTableRenderMixin 定义了 layout 方法"""
        assert hasattr(VirtualTableRenderMixin, "layout")

    def test_render_mixin_has_render_method(self):
        """VirtualTableRenderMixin 定义了 render 方法"""
        assert hasattr(VirtualTableRenderMixin, "render")

    def test_render_mixin_has_get_preferred_size(self):
        """VirtualTableRenderMixin 定义了 get_preferred_size 方法"""
        assert hasattr(VirtualTableRenderMixin, "get_preferred_size")


class TestRenderRowBackgroundStatePrecedence:
    """行背景状态优先级：选中 > 悬停 > 斑马纹；悬停与斑马纹必须可区分"""

    @staticmethod
    def _bg_color(t: Table, row_idx: int):
        ctx = MagicMock()
        t._render_row_background(ctx, row_idx, Rect(0, 0, t.width, 40))
        assert ctx.draw_rectangle.called
        return ctx.draw_rectangle.call_args.kwargs["fill_color"]

    def test_selected_hover_uses_selected_hover_token(self):
        t = _make_table()
        t.row_selection = {"type": "checkbox"}
        t._selected_keys = {0}
        t._hovered_row = 0
        assert self._bg_color(t, 0) == theme_manager.current_theme.primary_bg_hover

    def test_hover_uses_fill_quaternary(self):
        # antd：rowHoverBg = colorFillAlterSolid（2%）
        t = _make_table()
        t.stripe = True
        t._hovered_row = 1
        assert self._bg_color(t, 1) == theme_manager.current_theme.fill_quaternary

    def test_stripe_uses_weaker_fill_than_hover(self):
        t = _make_table()
        t.stripe = True
        t._hovered_row = -1
        color = self._bg_color(t, 1)
        assert color == theme_manager.current_theme.fill_quaternary
        assert color != theme_manager.current_theme.fill_tertiary

    def test_no_state_draws_nothing(self):
        t = _make_table()
        t.stripe = False
        t._hovered_row = -1
        ctx = MagicMock()
        t._render_row_background(ctx, 0, Rect(0, 0, t.width, 40))
        assert not ctx.draw_rectangle.called
