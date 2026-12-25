"""
GridView 网格布局组件独立测试

测试范围：
1. 基本属性：columns, spacing, run_spacing, alignment 枚举
2. 固定列数模式 vs max_cross_axis_extent 自适应模式
3. 空子组件行为
4. 单个/多个子组件网格排列
5. 列数自动计算（自适应模式）
6. 行高计算（取行内最大高度）
7. 交叉轴对齐：START, CENTER, END, STRETCH
8. 主轴对齐：START, CENTER, END
9. 主轴对齐不支持的值报错
10. get_preferred_size
11. 边界条件：0列、单行、单列、大量子组件
12. 嵌套 Container + Column 在 inf max_height 下高度正常（回归测试）
"""

import pytest

from lyncui.ui import (
    BoxConstraints,
    Column,
    Component,
    Container,
    CrossAxisAlignment,
    GridView,
    MainAxisAlignment,
    SizedBox,
    Text,
)


class _FixedChild(Component):
    def __init__(self, width=50, height=30, name=""):
        super().__init__()
        self._pref_w = width
        self._pref_h = height
        self.name = name

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints):
        w = max(constraints.min_width, min(self._pref_w, constraints.max_width))
        h = max(constraints.min_height, min(self._pref_h, constraints.max_height))
        self.width = w
        self.height = h
        return (w, h)


class TestGridViewBasic:
    """测试 GridView 基本属性和默认行为"""

    def test_default_columns(self):
        gv = GridView()
        assert gv.columns == 3

    def test_default_spacing(self):
        gv = GridView()
        # 4px 网格：默认间距 12（compact 主题下由 grid_view metrics 收缩到 8）
        assert gv.spacing == 12
        assert gv.run_spacing == 12

    def test_default_alignment(self):
        gv = GridView()
        assert gv.main_axis_align == MainAxisAlignment.START
        assert gv.cross_axis_align == CrossAxisAlignment.START

    def test_custom_columns(self):
        gv = GridView(columns=4)
        assert gv.columns == 4

    def test_columns_minimum_one(self):
        gv = GridView(columns=0)
        assert gv.columns == 1
        gv.columns = -5
        assert gv.columns == 1

    def test_max_cross_axis_extent(self):
        gv = GridView(max_cross_axis_extent=100)
        assert gv.max_cross_axis_extent == 100

    def test_max_cross_axis_extent_setter(self):
        gv = GridView()
        gv.max_cross_axis_extent = 80
        assert gv.max_cross_axis_extent == 80
        gv.max_cross_axis_extent = None
        assert gv.max_cross_axis_extent is None

    def test_enum_setters(self):
        gv = GridView()
        gv.main_axis_align = "center"
        assert gv.main_axis_align == MainAxisAlignment.CENTER
        gv.main_axis_align = MainAxisAlignment.END
        assert gv.main_axis_align == MainAxisAlignment.END
        gv.cross_axis_align = "center"
        assert gv.cross_axis_align == CrossAxisAlignment.CENTER
        gv.cross_axis_align = CrossAxisAlignment.END
        assert gv.cross_axis_align == CrossAxisAlignment.END

    def test_child_keyword(self):
        child = _FixedChild(100, 50)
        gv = GridView(child=child)
        assert len(gv.children) == 1
        assert gv.children[0] is child


class TestGridViewLayout:
    """测试 GridView 布局功能"""

    def test_empty(self):
        gv = GridView()
        w, h = gv.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 0

    def test_single_child(self):
        child = _FixedChild(100, 50)
        gv = GridView(children=[child], columns=2, spacing=0, run_spacing=0)
        gv.layout(BoxConstraints(0, 400, 0, 500))
        assert child.offset_x == 0
        assert child.offset_y == 0

    def test_two_children_single_row(self):
        c1 = _FixedChild(100, 50, "c1")
        c2 = _FixedChild(100, 50, "c2")
        gv = GridView(children=[c1, c2], columns=2, spacing=0, run_spacing=0)
        gv.layout(BoxConstraints(0, 400, 0, 500))
        assert c1.offset_x == 0
        assert c2.offset_x > c1.offset_x
        assert c1.offset_y == 0
        assert c2.offset_y == 0

    def test_three_children_two_rows(self):
        c1 = _FixedChild(100, 50, "c1")
        c2 = _FixedChild(100, 50, "c2")
        c3 = _FixedChild(100, 50, "c3")
        gv = GridView(children=[c1, c2, c3], columns=2, spacing=0, run_spacing=0)
        gv.layout(BoxConstraints(0, 400, 0, 500))
        assert c1.offset_y == 0
        assert c2.offset_y == 0
        assert c3.offset_y > 0

    def test_spacing_between_cells(self):
        c1 = _FixedChild(100, 50, "c1")
        c2 = _FixedChild(100, 50, "c2")
        gv = GridView(children=[c1, c2], columns=2, spacing=20, run_spacing=0)
        gv.layout(BoxConstraints(0, 400, 0, 500))
        assert c2.offset_x - c1.offset_x >= cell_width(c1, gv, 400)

    def test_run_spacing_between_rows(self):
        c1 = _FixedChild(100, 50, "c1")
        c2 = _FixedChild(100, 50, "c2")
        c3 = _FixedChild(100, 50, "c3")
        gv = GridView(children=[c1, c2, c3], columns=2, spacing=10, run_spacing=30)
        gv.layout(BoxConstraints(0, 400, 0, 500))
        assert c3.offset_y >= 50 + 30

    def test_row_height_is_max_in_row(self):
        c1 = _FixedChild(100, 30, "c1")
        c2 = _FixedChild(100, 80, "c2")
        c3 = _FixedChild(100, 50, "c3")
        gv = GridView(children=[c1, c2, c3], columns=2, spacing=10, run_spacing=10)
        gv.layout(BoxConstraints(0, 400, 0, 500))
        assert c3.offset_y >= 80 + 10


class TestGridViewAutoColumns:
    """测试 max_cross_axis_extent 自适应列数"""

    def test_auto_columns_calculation(self):
        gv = GridView(max_cross_axis_extent=100, spacing=10)
        cols = gv._calc_columns(500)
        assert cols == int((500 + 10) / (100 + 10))

    def test_auto_columns_uses_extent_not_fixed(self):
        gv = GridView(columns=5, max_cross_axis_extent=150, spacing=10)
        cols = gv._calc_columns(500)
        assert cols == int((500 + 10) / (150 + 10))

    def test_auto_columns_minimum_one(self):
        gv = GridView(max_cross_axis_extent=1000, spacing=10)
        cols = gv._calc_columns(300)
        assert cols >= 1

    def test_auto_columns_with_null_extent(self):
        gv = GridView(columns=4)
        assert gv.max_cross_axis_extent is None
        cols = gv._calc_columns(500)
        assert cols == 4


class TestGridViewCrossAxisAlignment:
    """测试交叉轴对齐"""

    def test_cross_align_start(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 80)
        gv = GridView(children=[c1, c2], columns=2, cross_axis_align=CrossAxisAlignment.START)
        gv.layout(BoxConstraints(0, 400, 0, 500))
        assert c1.offset_y == 0

    def test_cross_align_center(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 80)
        gv = GridView(
            children=[c1, c2], columns=2, cross_axis_align=CrossAxisAlignment.CENTER, spacing=0, run_spacing=0
        )
        gv.layout(BoxConstraints(0, 400, 0, 500))
        assert c1.offset_y == (80 - 30) // 2

    def test_cross_align_end(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 80)
        gv = GridView(children=[c1, c2], columns=2, cross_axis_align=CrossAxisAlignment.END, spacing=0, run_spacing=0)
        gv.layout(BoxConstraints(0, 400, 0, 500))
        assert c1.offset_y == 80 - 30


class TestGridViewPreferredSize:
    """测试 get_preferred_size"""

    def test_empty(self):
        gv = GridView()
        w, h = gv.get_preferred_size()
        assert w == 0
        assert h == 0

    def test_with_children(self):
        c1 = _FixedChild(100, 50)
        c2 = _FixedChild(100, 50)
        gv = GridView(children=[c1, c2], columns=2, spacing=10, run_spacing=10)
        w, h = gv.get_preferred_size()
        assert w == 100 * 2 + 10
        assert h == 50


class TestGridViewEdgeCases:
    """测试边界条件"""

    def test_single_column(self):
        c1 = _FixedChild(100, 50)
        c2 = _FixedChild(100, 60)
        gv = GridView(children=[c1, c2], columns=1, spacing=0, run_spacing=0)
        gv.layout(BoxConstraints(0, 400, 0, 500))
        assert c2.offset_y == 50

    def test_exact_fit(self):
        c1 = _FixedChild(100, 50)
        c2 = _FixedChild(100, 50)
        gv = GridView(children=[c1, c2], columns=2, spacing=0, run_spacing=0)
        gv.layout(BoxConstraints(0, 200, 0, 500))
        assert c1.width <= 100
        assert c2.width <= 100

    def test_infinite_constraints(self):
        c1 = _FixedChild(100, 50)
        gv = GridView(children=[c1], columns=2, spacing=0, run_spacing=0)
        gv.layout(BoxConstraints(0, float("inf"), 0, float("inf")))
        assert c1.offset_x >= 0
        assert c1.offset_y >= 0

    def test_many_children(self):
        children = [_FixedChild(80, 40, f"c{i}") for i in range(12)]
        gv = GridView(children=children, columns=3, spacing=5, run_spacing=5)
        w, h = gv.layout(BoxConstraints(0, 300, 0, 500))
        assert h >= 40 * 4 + 5 * 3

    def test_height_respects_constraints(self):
        children = [_FixedChild(100, 200, f"c{i}") for i in range(9)]
        gv = GridView(children=children, columns=3, spacing=0, run_spacing=0)
        w, h = gv.layout(BoxConstraints(0, 500, 0, 300))
        assert h <= 300

    def test_layout_sets_self_width_height(self):
        children = [_FixedChild(100, 50) for _ in range(4)]
        gv = GridView(children=children, columns=2, spacing=10, run_spacing=10)
        w, h = gv.layout(BoxConstraints(0, 500, 0, 500))
        assert gv.width == w
        assert gv.height == h

    def test_layout_sets_self_width_height_empty(self):
        gv = GridView()
        w, h = gv.layout(BoxConstraints(0, 500, 0, 500))
        assert gv.width == w
        assert gv.height == h


class TestGridViewMainAxisAlignment:
    """测试主轴对齐（单元格内水平对齐）"""

    def _make_grid(self, align, width=400):
        c1 = _FixedChild(60, 40, "c1")
        c2 = _FixedChild(60, 40, "c2")
        gv = GridView(
            children=[c1, c2],
            columns=2,
            spacing=0,
            run_spacing=0,
            main_axis_align=align,
            cross_axis_align=CrossAxisAlignment.START,
        )
        gv.layout(BoxConstraints(0, width, 0, 500))
        return gv, c1, c2

    def test_align_start(self):
        gv, c1, c2 = self._make_grid(MainAxisAlignment.START)
        cell_w = (400 - 0) // 2
        assert c1.offset_x == 0
        assert c2.offset_x == cell_w
        assert c1.offset_x == 0  # start aligned

    def test_align_center(self):
        gv, c1, c2 = self._make_grid(MainAxisAlignment.CENTER)
        cell_w = (400 - 0) // 2
        assert c1.offset_x == (cell_w - 60) // 2
        assert c2.offset_x == cell_w + (cell_w - 60) // 2

    def test_align_end(self):
        gv, c1, c2 = self._make_grid(MainAxisAlignment.END)
        cell_w = (400 - 0) // 2
        assert c1.offset_x == cell_w - 60
        assert c2.offset_x == cell_w * 2 - 60

    def test_align_start_via_string(self):
        gv, c1, c2 = self._make_grid("start")
        assert c1.offset_x == 0

    def test_align_center_via_string(self):
        gv, c1, c2 = self._make_grid("center")
        cell_w = (400 - 0) // 2
        assert c1.offset_x == (cell_w - 60) // 2

    def test_align_end_via_string(self):
        gv, c1, c2 = self._make_grid("end")
        cell_w = (400 - 0) // 2
        assert c1.offset_x == cell_w - 60


class TestGridViewMainAxisAlignmentInvalid:
    """测试不支持的对齐值抛出 ValueError"""

    @pytest.mark.parametrize(
        "val",
        [
            "space_between",
            "space_around",
            "space_evenly",
            MainAxisAlignment.SPACE_BETWEEN,
            MainAxisAlignment.SPACE_AROUND,
            MainAxisAlignment.SPACE_EVENLY,
        ],
    )
    def test_rejects_space_values(self, val):
        gv = GridView()
        with pytest.raises(ValueError, match="GridView.main_axis_align does not support"):
            gv.main_axis_align = val

    def test_rejects_space_values_in_constructor(self):
        with pytest.raises(ValueError, match="GridView.main_axis_align does not support"):
            GridView(main_axis_align="space_between")


class TestGridViewCrossAxisAlignmentStretch:
    """测试交叉轴 STRETCH 对齐"""

    def test_stretch_fills_row_height(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 50)
        gv = GridView(
            children=[c1, c2],
            columns=2,
            spacing=0,
            run_spacing=0,
            cross_axis_align=CrossAxisAlignment.STRETCH,
        )
        gv.layout(BoxConstraints(0, 400, 0, 500))
        row_h = max(30, 50)
        assert c1.height == row_h
        assert c2.height == row_h


class TestGridViewCardHeightWithInf:
    """测试嵌套 Container (padding + Column) 在 inf max_height 下不会
    被 GridView 钳位 ~10000px 导致卡片过高（回归测试）"""

    def _make_card(self, title="card"):
        return Container(
            padding=10,
            child=Column(
                children=[
                    SizedBox(height=5),
                    Text(text=title, font_size=14),
                    SizedBox(height=5),
                    Text(text="desc", font_size=12),
                ],
                spacing=0,
            ),
        )

    def test_card_height_reasonable_with_inf_constraints(self):
        cards = [self._make_card(f"c{i}") for i in range(4)]
        gv = GridView(children=cards, columns=2, spacing=8, run_spacing=8)
        gv.layout(BoxConstraints(0, 500, 0, float("inf")))
        for card in cards:
            assert card.height < 500, f"Card height should be determined by its content, got {card.height}"
        # Also verify all cards are visible (not absurdly large)
        assert all(card.visible for card in cards)
        assert all(card.width > 0 for card in cards)
        assert all(card.height > 0 for card in cards)

    def test_card_height_reasonable_with_large_constraints(self):
        cards = [self._make_card(f"c{i}") for i in range(4)]
        gv = GridView(children=cards, columns=2, spacing=8, run_spacing=8)
        gv.layout(BoxConstraints(0, 500, 0, 5000))
        for card in cards:
            assert card.height < 500, f"Card height should not be forced to fill 5000px, got {card.height}"


def cell_width(child, gv, available):
    total_spacing = gv.spacing * (gv.columns - 1) if gv.columns > 1 else 0
    return max(0, (available - total_spacing) / gv.columns)


class TestGridViewPositionSync:
    """回归测试：GridView 重新定位子组件后，孙组件的绝对位置可能过期。

    Bug：当 GridView 在布局中改变子组件（Column）的 offset 时，
    Column 的孙组件（box1/box2）会基于 Column 的旧位置计算绝对坐标，
    因为 child.layout() 先于 child.set_bounds_internal() 执行。
    首帧后 root._position_dirty 为 False，update_absolute_position()
    不带 force=True 时会在 root 处提前返回，无法到达过期的孙组件。
    """

    @staticmethod
    def _layout_root(root, constraints):
        cw, ch = constraints.max_width, constraints.max_height
        for child in root._children:
            child.layout(constraints)
            child.set_bounds_internal(0, 0, cw, ch)

    @staticmethod
    def _build_tree(columns=2):
        box1 = _FixedChild(100, 60, "box1")
        box2 = _FixedChild(100, 60, "box2")
        col = Column(
            children=[box1, box2],
            spacing=0,
            cross_axis_align="start",
            main_axis_align="start",
        )
        grid_view = GridView(
            children=[
                _FixedChild(100, 60),
                col,
                _FixedChild(100, 60),
                _FixedChild(100, 60),
            ],
            columns=columns,
            spacing=0,
            run_spacing=0,
            cross_axis_align="start",
            main_axis_align="start",
        )
        root = Component()
        root.add_child(grid_view)
        return root, grid_view, col, box1, box2

    def test_first_frame_positions_correct(self):
        constraints = BoxConstraints.tight(200, 300)
        root, grid_view, col, box1, box2 = self._build_tree(columns=2)
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)
        # col 在第二列第一行：(100, 0)；box1 在 col 内 offset (0, 0)
        assert box1.x == 100
        assert box1.y == 0

    def test_columns_change_stale_without_force(self):
        constraints = BoxConstraints.tight(200, 300)
        root, grid_view, col, box1, box2 = self._build_tree(columns=2)
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)

        # 改为 1 列：col 移到第二行 (0, 60)
        grid_view.columns = 1
        self._layout_root(root, constraints)

        # layout 后未触发更新：col.x/y 仍为旧缓存 (100, 0)
        assert col.x == 100
        assert col.y == 0
        # box1 基于旧的 col.x=100 计算，仍是过期的
        assert box1.x == 100
        # 不带 force 时 root._position_dirty=False，提前返回，孙组件仍过期
        root.update_absolute_position()
        assert box1.x == 100

    def test_columns_change_fixed_with_force(self):
        constraints = BoxConstraints.tight(200, 300)
        root, grid_view, col, box1, box2 = self._build_tree(columns=2)
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)

        grid_view.columns = 1
        self._layout_root(root, constraints)

        # force=True 强制遍历整棵树，修正过期的孙组件位置
        root.update_absolute_position(force=True)
        # col 在 (0, 60)；box1 offset (0, 0) → (0, 60)
        assert box1.x == 0
        assert box1.y == 60
        # box2 offset (0, 60) → (0, 120)
        assert box2.x == 0
        assert box2.y == 120


class TestGridViewHiddenChildren:
    """GridView 忽略隐藏子组件：隐藏项移出网格流，后续项紧凑重排"""

    def test_hidden_child_removed_from_grid_flow(self):
        c1 = _FixedChild(50, 50)
        hidden = _FixedChild(50, 50)
        c2 = _FixedChild(50, 50)
        c3 = _FixedChild(50, 50)
        c4 = _FixedChild(50, 50)
        hidden.visible = False
        grid = GridView(children=[c1, hidden, c2, c3, c4], columns=2, spacing=10, run_spacing=10)
        w, h = grid.layout(BoxConstraints(0, 150, 0, 500))
        cell_width = (150 - 10) / 2
        assert c2.offset_x == cell_width + 10
        assert c3.offset_y == 50 + 10  # 紧凑重排：c3 上移补位
        assert c4.offset_x == cell_width + 10
        assert h == 50 + 10 + 50  # 2 行而非 3 行

    def test_all_hidden_collapses_to_zero(self):
        hidden1 = _FixedChild(50, 50)
        hidden2 = _FixedChild(50, 50)
        hidden1.visible = False
        hidden2.visible = False
        grid = GridView(children=[hidden1, hidden2], columns=2)
        w, h = grid.layout(BoxConstraints(0, 150, 0, 500))
        assert w == 0
        assert h == 0

    def test_preferred_size_ignores_hidden(self):
        c1 = _FixedChild(50, 50)
        hidden = _FixedChild(50, 50)
        c2 = _FixedChild(50, 50)
        c3 = _FixedChild(50, 50)
        hidden.visible = False
        grid = GridView(children=[c1, hidden, c2, c3], columns=2, spacing=10, run_spacing=10)
        pw, ph = grid.get_preferred_size()
        assert pw == 50 * 2 + 10
        assert ph == 50 * 2 + 10
