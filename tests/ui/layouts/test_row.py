"""
Row 水平布局组件独立测试

测试范围：
1. 基本属性：spacing, padding, main_axis_align, cross_axis_align, main_axis_size
2. 空子组件行为
3. 单个/多个子组件水平排列
4. 间距和边距计算
5. 主轴对齐：START, CENTER, END, SPACE_BETWEEN, SPACE_AROUND, SPACE_EVENLY
6. 交叉轴对齐：START, CENTER, END
7. 主轴尺寸策略：MIN vs MAX
8. Flexible/Expanded 子组件空间分配
9. 枚举 setter
10. get_preferred_size
11. 边界条件
"""

from lyncui.theme import theme_manager
from lyncui.ui import (
    BoxConstraints,
    Column,
    Component,
    CrossAxisAlignment,
    Divider,
    Expanded,
    FlexFit,
    Flexible,
    MainAxisAlignment,
    MainAxisSize,
    Row,
    SizedBox,
    Spacer,
    Text,
)
from lyncui.ui.enums import DividerOrientation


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


class _FlexFill(Flexible):
    def __init__(self, child_w=50, child_h=50, flex=1):
        super().__init__(child=_FixedChild(child_w, child_h), flex=flex, fit=FlexFit.TIGHT)


class _CountingChild(Component):
    """记录 layout 调用次数的固定尺寸子组件"""

    def __init__(self, width=50, height=30):
        super().__init__()
        self._pref_w = width
        self._pref_h = height
        self.layout_calls = 0

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints):
        self.layout_calls += 1
        w = max(constraints.min_width, min(self._pref_w, constraints.max_width))
        h = max(constraints.min_height, min(self._pref_h, constraints.max_height))
        self.width = w
        self.height = h
        return (w, h)


class TestRowBasic:
    """测试 Row 基本属性和默认行为"""

    def test_default_values(self):
        row = Row()
        assert row.main_axis_align == MainAxisAlignment.START
        assert row.cross_axis_align == CrossAxisAlignment.CENTER
        assert row.main_axis_size == MainAxisSize.MAX
        assert row.spacing == 0
        assert row.padding == 0

    def test_custom_spacing(self):
        row = Row(spacing=20)
        assert row.spacing == 20

    def test_custom_padding(self):
        row = Row(padding=30)
        assert row.padding == 30

    def test_enum_setters(self):
        row = Row()
        row.main_axis_align = "center"
        assert row.main_axis_align == MainAxisAlignment.CENTER
        row.main_axis_align = MainAxisAlignment.END
        assert row.main_axis_align == MainAxisAlignment.END
        row.cross_axis_align = "start"
        assert row.cross_axis_align == CrossAxisAlignment.START
        row.cross_axis_align = CrossAxisAlignment.END
        assert row.cross_axis_align == CrossAxisAlignment.END
        row.main_axis_size = "min"
        assert row.main_axis_size == MainAxisSize.MIN
        row.main_axis_size = MainAxisSize.MAX
        assert row.main_axis_size == MainAxisSize.MAX

    def test_child_keyword(self):
        child = _FixedChild(100, 50)
        row = Row(child=child, padding=0, spacing=0)
        assert len(row.children) == 1
        assert row.children[0] is child


class TestRowEmpty:
    """测试空 Row"""

    def test_layout_empty(self):
        row = Row(padding=0, spacing=0)
        w, h = row.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 0

    def test_preferred_size_empty(self):
        row = Row()
        w, h = row.get_preferred_size()
        assert w == 0
        assert h == 0


class TestRowSingleChild:
    """测试单个子组件"""

    def test_single_child_position(self):
        child = _FixedChild(100, 50)
        row = Row(children=[child], padding=0, spacing=0, main_axis_size=MainAxisSize.MIN)
        w, h = row.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 0
        assert w == 100
        assert h == 50

    def test_single_child_with_padding(self):
        child = _FixedChild(100, 50)
        row = Row(children=[child], padding=20, spacing=0)
        w, h = row.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 20
        assert child.offset_y == 20
        assert w == max(100 + 40, 500)
        assert h == 50 + 40

    def test_single_child_preferred_size(self):
        child = _FixedChild(100, 50)
        row = Row(children=[child], padding=10, spacing=0)
        w, h = row.get_preferred_size()
        assert w == 100 + 20
        assert h == 50 + 20


class TestRowMultipleChildren:
    """测试多个子组件水平排列"""

    def test_two_children_ordering(self):
        c1 = _FixedChild(30, 50, "c1")
        c2 = _FixedChild(40, 60, "c2")
        row = Row(children=[c1, c2], spacing=10, padding=0)
        w, h = row.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.offset_x == 0
        assert c2.offset_x == 30 + 10

    def test_three_children_ordering(self):
        c1 = _FixedChild(20, 50, "c1")
        c2 = _FixedChild(30, 50, "c2")
        c3 = _FixedChild(40, 50, "c3")
        row = Row(children=[c1, c2, c3], spacing=5, padding=0)
        w, h = row.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.offset_x == 0
        assert c2.offset_x == 20 + 5
        assert c3.offset_x == 20 + 5 + 30 + 5

    def test_spacing_between_children(self):
        c1 = _FixedChild(30, 50)
        c2 = _FixedChild(40, 50)
        row = Row(children=[c1, c2], spacing=15, padding=0)
        w, h = row.layout(BoxConstraints(0, 500, 0, 500))
        assert c2.offset_x == 30 + 15

    def test_height_is_max_child_height(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 50)
        row = Row(children=[c1, c2], spacing=0, padding=0)
        w, h = row.layout(BoxConstraints(0, 500, 0, 500))
        assert h == 50

    def test_preferred_size_multiple(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(50, 40)
        row = Row(children=[c1, c2], spacing=10, padding=5)
        pw, ph = row.get_preferred_size()
        assert pw == 100 + 10 + 50 + 10
        assert ph == 40 + 10


class TestRowMainAxisAlignment:
    """测试主轴对齐方式"""

    def test_align_start(self):
        child = _FixedChild(50, 30)
        row = Row(children=[child], main_axis_align=MainAxisAlignment.START, main_axis_size=MainAxisSize.MAX, padding=0)
        row.layout(BoxConstraints(0, 400, 0, 100))
        assert child.offset_x == 0

    def test_align_center(self):
        child = _FixedChild(50, 30)
        row = Row(
            children=[child], main_axis_align=MainAxisAlignment.CENTER, main_axis_size=MainAxisSize.MAX, padding=0
        )
        row.layout(BoxConstraints(0, 400, 0, 100))
        assert child.offset_x == (400 - 50) // 2

    def test_align_end(self):
        child = _FixedChild(50, 30)
        row = Row(children=[child], main_axis_align=MainAxisAlignment.END, main_axis_size=MainAxisSize.MAX, padding=0)
        row.layout(BoxConstraints(0, 400, 0, 100))
        assert child.offset_x == 400 - 50

    def test_align_space_between(self):
        c1 = _FixedChild(30, 30)
        c2 = _FixedChild(30, 30)
        c3 = _FixedChild(30, 30)
        row = Row(
            children=[c1, c2, c3],
            main_axis_align=MainAxisAlignment.SPACE_BETWEEN,
            main_axis_size=MainAxisSize.MAX,
            spacing=0,
            padding=0,
        )
        row.layout(BoxConstraints(0, 300, 0, 100))
        assert c1.offset_x == 0
        assert c3.offset_x == 300 - 30
        assert c2.offset_x == (300 - 30) // 2

    def test_align_space_around_two_children(self):
        c1 = _FixedChild(30, 30)
        c2 = _FixedChild(30, 30)
        row = Row(
            children=[c1, c2],
            main_axis_align=MainAxisAlignment.SPACE_AROUND,
            main_axis_size=MainAxisSize.MAX,
            spacing=0,
            padding=0,
        )
        row.layout(BoxConstraints(0, 300, 0, 100))
        gap = (300 - 60) // 2
        assert c1.offset_x == gap // 2
        assert c2.offset_x == gap // 2 + 30 + gap

    def test_align_space_evenly_three_children(self):
        c1 = _FixedChild(20, 30)
        c2 = _FixedChild(20, 30)
        c3 = _FixedChild(20, 30)
        row = Row(
            children=[c1, c2, c3],
            main_axis_align=MainAxisAlignment.SPACE_EVENLY,
            main_axis_size=MainAxisSize.MAX,
            spacing=0,
            padding=0,
        )
        row.layout(BoxConstraints(0, 300, 0, 100))
        total_gap = 300 - 60
        each_gap = total_gap // 4
        assert c1.offset_x == each_gap
        assert c2.offset_x == each_gap * 2 + 20
        assert c3.offset_x == each_gap * 3 + 40

    def test_align_start_with_spacing(self):
        children = [_FixedChild(30, 30), _FixedChild(40, 30), _FixedChild(50, 30)]
        row = Row(
            children=children,
            main_axis_align=MainAxisAlignment.START,
            main_axis_size=MainAxisSize.MAX,
            spacing=10,
            padding=0,
        )
        row.layout(BoxConstraints(0, 400, 0, 100))
        assert children[0].offset_x == 0
        assert children[1].offset_x == 30 + 10
        assert children[2].offset_x == 30 + 10 + 40 + 10

    def test_align_center_with_spacing(self):
        children = [_FixedChild(30, 30), _FixedChild(40, 30)]
        row = Row(
            children=children,
            main_axis_align=MainAxisAlignment.CENTER,
            main_axis_size=MainAxisSize.MAX,
            spacing=20,
            padding=0,
        )
        row.layout(BoxConstraints(0, 300, 0, 100))
        total_main = 30 + 40 + 20  # 子组件 + spacing×(n-1)
        available_over = 300 - total_main
        assert children[0].offset_x == available_over // 2
        assert children[1].offset_x == available_over // 2 + 30 + 20

    def test_align_end_with_spacing(self):
        children = [_FixedChild(30, 30), _FixedChild(40, 30)]
        row = Row(
            children=children,
            main_axis_align=MainAxisAlignment.END,
            main_axis_size=MainAxisSize.MAX,
            spacing=10,
            padding=0,
        )
        row.layout(BoxConstraints(0, 300, 0, 100))
        total_main = 30 + 40 + 10  # 子组件 + spacing×(n-1)
        assert children[0].offset_x == 300 - total_main
        assert children[1].offset_x == 300 - total_main + 30 + 10
        assert children[1].offset_x + children[1].width == 300

    def test_align_space_between_with_spacing(self):
        """SPACE_BETWEEN + spacing：spacing 被 gap 覆盖"""
        children = [_FixedChild(30, 30), _FixedChild(30, 30), _FixedChild(30, 30)]
        row = Row(
            children=children,
            main_axis_align=MainAxisAlignment.SPACE_BETWEEN,
            main_axis_size=MainAxisSize.MAX,
            spacing=10,
            padding=0,
        )
        row.layout(BoxConstraints(0, 300, 0, 100))
        remaining = 300 - 90
        gap = remaining // (len(children) - 1)
        assert children[0].offset_x == 0
        assert children[1].offset_x == 30 + gap
        assert children[2].offset_x == 30 + gap + 30 + gap


class TestRowCrossAxisAlignment:
    """测试交叉轴对齐方式"""

    def test_cross_align_start(self):
        child = _FixedChild(50, 30)
        row = Row(children=[child], cross_axis_align=CrossAxisAlignment.START, padding=0)
        row.layout(BoxConstraints(0, 500, 0, 100))
        assert child.offset_y == 0

    def test_cross_align_center(self):
        child = _FixedChild(50, 20)
        row = Row(children=[child], cross_axis_align=CrossAxisAlignment.CENTER, padding=0)
        row.layout(BoxConstraints(0, 500, 0, 100))
        max_h = max(c.height for c in row.children)
        assert child.offset_y == (max_h - 20) // 2

    def test_cross_align_end(self):
        child = _FixedChild(50, 20)
        row = Row(children=[child], cross_axis_align=CrossAxisAlignment.END, padding=0)
        row.layout(BoxConstraints(0, 500, 0, 100))
        max_h = max(c.height for c in row.children)
        assert child.offset_y == max_h - 20

    def test_cross_align_mixed_heights(self):
        c1 = _FixedChild(50, 20)
        c2 = _FixedChild(50, 50)
        row = Row(children=[c1, c2], cross_axis_align=CrossAxisAlignment.CENTER, padding=0)
        row.layout(BoxConstraints(0, 500, 0, 100))
        assert c1.offset_y == (50 - 20) // 2
        assert c2.offset_y == 0

    def test_cross_align_stretch_single_child(self):
        child = _FixedChild(50, 20)
        row = Row(children=[child], cross_axis_align=CrossAxisAlignment.STRETCH, padding=0)
        w, h = row.layout(BoxConstraints(0, 500, 0, 100))
        assert child.offset_y == 0
        assert child.height == 100

    def test_cross_align_stretch_multiple_children(self):
        c1 = _FixedChild(50, 20)
        c2 = _FixedChild(50, 30)
        row = Row(children=[c1, c2], cross_axis_align=CrossAxisAlignment.STRETCH, padding=0)
        w, h = row.layout(BoxConstraints(0, 500, 0, 100))
        assert c1.offset_y == 0
        assert c1.height == 100
        assert c2.offset_y == 0
        assert c2.height == 100

    def test_cross_align_stretch_with_padding(self):
        child = _FixedChild(50, 20)
        row = Row(children=[child], cross_axis_align=CrossAxisAlignment.STRETCH, padding=10)
        w, h = row.layout(BoxConstraints(0, 500, 0, 100))
        assert child.offset_y == 10
        assert child.height == 100 - 20

    def test_vertical_divider_fills_bounded_row_cross(self):
        """单次布局：垂直 Divider 在有限交叉轴约束下自行撑满 Row 内容区"""
        row = Row(
            children=[
                Text(text="左"),
                Divider(orientation=DividerOrientation.VERTICAL),
                Text(text="右"),
            ],
            spacing=4,
            padding=0,
        )
        w, h = row.layout(BoxConstraints(0, 500, 0, 100))

        divider = row._children[1]
        assert divider.height == 100
        assert h == 100

    def test_vertical_divider_unbounded_uses_own_height(self):
        """无限交叉轴下垂直 Divider 使用首选可见占位高度（不再依赖二次布局兜底）"""
        row = Row(children=[Divider(orientation=DividerOrientation.VERTICAL)], padding=0)
        row.layout(BoxConstraints(0, 500, 0, float("inf")))

        divider = row._children[0]
        # antd：垂直分割线 height = 0.9em
        assert divider.height == round(theme_manager.current_theme.font_size_base * 0.9)
        assert divider.height > divider.line_width


class TestRowMainAxisSize:
    """测试主轴尺寸策略"""

    def test_main_axis_min(self):
        child = _FixedChild(100, 50)
        row = Row(children=[child], main_axis_size=MainAxisSize.MIN, padding=0, spacing=0)
        w, h = row.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 100

    def test_main_axis_max(self):
        child = _FixedChild(100, 50)
        row = Row(children=[child], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        w, h = row.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 500


class TestRowFlexible:
    """测试 Flexible/Expanded 子组件在 Row 中"""

    def test_flexible_single_fills_remaining(self):
        c1 = _FixedChild(30, 50)
        f1 = _FlexFill(10, 50, flex=1)
        row = Row(children=[c1, f1], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        row.layout(BoxConstraints(0, 300, 0, 100))
        f1_child = f1.children[0]
        assert f1_child.width == 300 - 30

    def test_flexible_proportional_distribution(self):
        c1 = _FixedChild(30, 50)
        f1 = _FlexFill(10, 50, flex=1)
        f2 = _FlexFill(10, 50, flex=2)
        row = Row(children=[c1, f1, f2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        row.layout(BoxConstraints(0, 300, 0, 100))
        remaining = 300 - 30
        f1_expected = remaining * 1 // 3
        f2_expected = remaining * 2 // 3
        f1_child = f1.children[0]
        f2_child = f2.children[0]
        assert f1_child.width == f1_expected or abs(f1_child.width - f1_expected) <= 1
        assert f2_child.width == f2_expected or abs(f2_child.width - f2_expected) <= 1

    def test_flexible_no_remaining_space(self):
        c1 = _FixedChild(200, 50)
        f1 = _FlexFill(10, 50, flex=1)
        row = Row(children=[c1, f1], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        row.layout(BoxConstraints(0, 200, 0, 100))
        assert f1.children[0].width >= 0


class TestRowEdgeCases:
    """测试边界条件"""

    def test_zero_spacing(self):
        c1 = _FixedChild(30, 50)
        c2 = _FixedChild(40, 50)
        row = Row(children=[c1, c2], spacing=0, padding=0)
        w, h = row.layout(BoxConstraints(0, 500, 0, 500))
        assert c2.offset_x == 30

    def test_narrow_constraints(self):
        child = _FixedChild(200, 50)
        row = Row(children=[child], padding=0, spacing=0)
        row.layout(BoxConstraints(0, 100, 0, 500))
        assert child.width <= 200

    def test_short_constraints_height(self):
        child = _FixedChild(100, 200)
        row = Row(children=[child], padding=0, spacing=0)
        w, h = row.layout(BoxConstraints(0, 500, 0, 50))
        assert h <= 50

    def test_infinite_constraints(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 40)
        row = Row(children=[c1, c2], spacing=10, padding=0, main_axis_size=MainAxisSize.MIN)
        w, h = row.layout(BoxConstraints.expand())
        assert w == 100 + 10 + 100

    def test_main_axis_max_infinite_width(self):
        c1 = _FixedChild(100, 30)
        row = Row(children=[c1], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        w, h = row.layout(BoxConstraints.expand())
        assert w == 100

    def test_layout_sets_self_width_height(self):
        c1 = _FixedChild(50, 30)
        c2 = _FixedChild(80, 40)
        row = Row(children=[c1, c2], spacing=10, padding=5)
        w, h = row.layout(BoxConstraints(0, 500, 0, 500))
        assert row.width == w
        assert row.height == h

    def test_layout_sets_self_width_height_max_axis(self):
        c1 = _FixedChild(50, 30)
        row = Row(children=[c1], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        w, h = row.layout(BoxConstraints(0, 300, 0, 100))
        assert row.width == w
        assert row.height == h

    def test_spacer_no_extra_spacing_in_row(self):
        c1 = _FixedChild(30, 40)
        s = Spacer(flex=1)
        c2 = _FixedChild(30, 40)
        row = Row(children=[c1, s, c2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=8)
        row.layout(BoxConstraints(0, 300, 0, 100))
        gap = c2.offset_x - (c1.offset_x + c1.width)
        assert gap == 300 - 60

    def test_row_with_expanded_in_bounded_parent(self):
        """有界父容器内 Row(MAIN_AXIS_SIZE=MIN) + Expanded 时，Row 应占满父容器"""
        c1 = _FixedChild(80, 30)
        row = Row(
            children=[
                c1,
                Expanded(
                    child=_FixedChild(50, 50),
                ),
            ],
            main_axis_size=MainAxisSize.MIN,
            padding=10,
            spacing=10,
        )
        row.layout(BoxConstraints(0, 600, 0, 200))
        assert row.width == 600, f"Expected 600, got {row.width}"
        expanded_child = row.children[1].children[0]
        expected_expanded_w = 600 - 2 * 10 - 80 - 10
        assert expanded_child.width == expected_expanded_w, (
            f"Expanded child width {expanded_child.width} != {expected_expanded_w}"
        )

    def test_row_no_expanded_in_bounded_parent(self):
        """有界父容器内 Row(MAIN_AXIS_SIZE=MIN) 无 Expanded 时，Row 应适应内容"""
        c1 = _FixedChild(80, 30)
        c2 = _FixedChild(100, 40)
        row = Row(
            children=[c1, c2],
            main_axis_size=MainAxisSize.MIN,
            padding=10,
            spacing=10,
        )
        row.layout(BoxConstraints(0, 600, 0, 200))
        expected = 80 + 10 + 100 + 2 * 10
        assert row.width == expected, f"Expected {expected}, got {row.width}"

    def test_expanded_when_non_flex_overflow_parent(self):
        """非 flex 子组件已超出父容器时，Expanded 应获得 0 空间"""
        c1 = _FixedChild(200, 30)
        c2 = _FixedChild(200, 30)
        row = Row(
            children=[
                c1,
                c2,
                Expanded(
                    child=_FixedChild(50, 50),
                ),
            ],
            main_axis_size=MainAxisSize.MAX,
            padding=0,
            spacing=0,
        )
        row.layout(BoxConstraints(0, 150, 0, 100))
        expanded_child = row.children[2].children[0]
        assert expanded_child.width == 0, f"Expanded child should be 0 when overflow, got {expanded_child.width}"

    def test_expanded_all_flex_tiny_parent(self):
        """仅 Expanded 子组件，父容器极小，按比例分配"""
        row = Row(
            children=[
                Expanded(child=_FixedChild(50, 50), flex=1),
                Expanded(child=_FixedChild(50, 50), flex=1),
            ],
            main_axis_size=MainAxisSize.MAX,
            padding=0,
            spacing=0,
        )
        row.layout(BoxConstraints(0, 100, 0, 100))
        e1 = row.children[0].children[0]
        e2 = row.children[1].children[0]
        assert e1.width == 50, f"Expected 50, got {e1.width}"
        assert e2.width == 50, f"Expected 50, got {e2.width}"

    def test_expanded_with_padding_limited_parent(self):
        """padding 挤占空间后 Expanded 仍应正确处理"""
        c1 = _FixedChild(30, 30)
        row = Row(
            children=[
                c1,
                Expanded(child=_FixedChild(50, 50)),
            ],
            main_axis_size=MainAxisSize.MAX,
            padding=30,
            spacing=10,
        )
        row.layout(BoxConstraints(0, 120, 0, 100))
        # 父容器 120 - padding*2(60) = 60 可用
        # c1 占 30 + spacing 10 = 40，Expanded 应得 60 - 40 = 20
        expanded_child = row.children[1].children[0]
        assert expanded_child.width == 20, f"Expected 20, got {expanded_child.width}"
        assert row.width == 120

    def test_negative_spacing(self):
        widgets = [_FixedChild(30, 30), _FixedChild(40, 30)]
        row = Row(children=widgets, spacing=-1)
        row.layout(BoxConstraints(0, 300, 0, 100))
        assert widgets[1].offset_x == 30 + (-1)

    def test_overconstrained_tight_both_axes(self):
        """min==max 的约束下各子组件正确分配空间"""
        children = [_FixedChild(30, 30), _FixedChild(40, 30)]
        row = Row(children=children, padding=0, spacing=0)
        row.layout(BoxConstraints.tight(200, 100))
        assert row.width == 200
        assert row.height == 100
        assert children[0].offset_x == 0
        assert children[0].width == 30
        assert children[1].offset_x == 30

    def test_min_axis_size_with_flex_and_infinite_main(self):
        """MainAxisSize.MIN + 无限主轴约束 + Flexible：Flexible 按首选尺寸"""
        f1 = Flexible(child=_FixedChild(30, 30), flex=1, fit=FlexFit.LOOSE)
        row = Row(
            children=[f1],
            main_axis_size=MainAxisSize.MIN,
            padding=0,
            spacing=0,
        )
        row.layout(BoxConstraints(0, float("inf"), 0, 100))
        assert row.width == 30
        assert row.height == 30


class TestRowSpacingPositionSync:
    """Row spacing 变化后孙组件绝对位置同步测试

    回归布局位置同步 bug：当 Row 因 spacing 变化重新排列子组件时，
    子组件（inner_column）自身的 offset 会通过 _set_child_bounds 更新，
    但其孙组件（box1/box2）在 inner_column.layout() 期间基于 inner_column
    的旧位置定位 → stale。首帧后根节点 _position_dirty=False，
    update_absolute_position() 不带 force 在根节点提前返回，
    无法到达深层 stale 的孙组件。

    树结构: root_row → [SizedBox(50x100), inner_column([box1, box2])]
    """

    def _make_tree(self):
        box1 = _FixedChild(100, 60, "box1")
        box2 = _FixedChild(100, 60, "box2")
        inner_column = Column(
            children=[box1, box2],
            spacing=0,
            cross_axis_align="start",
            main_axis_align="start",
        )
        root_row = Row(
            children=[SizedBox(width=50, height=100), inner_column],
            spacing=0,
            cross_axis_align="start",
            main_axis_align="start",
        )
        return root_row, inner_column, box1, box2

    def test_first_frame_positions_correct(self):
        """首帧布局后，孙组件绝对位置正确"""
        root_row, inner_col, box1, box2 = self._make_tree()
        constraints = BoxConstraints.tight(300, 200)
        root_row.layout(constraints)
        root_row.update_absolute_position(force=True)

        # spacing=0: SizedBox(宽50) → inner_column 在 x=50
        # box1/box2 在 inner_column.x + 0 = 50（交叉轴 start）
        assert box1.x == 50
        assert box2.x == 50

    def test_spacing_change_stale_without_force(self):
        """spacing 变化后不带 force 时孙组件位置 stale（BUG 复现）"""
        root_row, inner_col, box1, box2 = self._make_tree()
        constraints = BoxConstraints.tight(300, 200)

        # 首帧
        root_row.layout(constraints)
        root_row.update_absolute_position(force=True)
        assert box1.x == 50

        # 改 spacing 并重新布局
        root_row.spacing = 10
        root_row.layout(constraints)
        # x/y 为惰性缓存：layout 后未触发更新 → inner_col.x 仍为旧缓存 50
        assert inner_col.x == 50
        # box1 在 inner_column.layout() 期间基于 inner_column 旧 x=50 定位 → 同样 stale
        assert box1.x == 50

        # 不带 force：根节点 clean → 提前返回 → box1.x 不更新
        root_row.update_absolute_position()
        assert box1.x == 50  # 仍 stale

    def test_spacing_change_fixed_with_force(self):
        """spacing 变化后带 force=True 时孙组件位置正确同步（修复验证）"""
        root_row, inner_col, box1, box2 = self._make_tree()
        constraints = BoxConstraints.tight(300, 200)

        # 首帧
        root_row.layout(constraints)
        root_row.update_absolute_position(force=True)

        # 改 spacing 并重新布局
        root_row.spacing = 10
        root_row.layout(constraints)
        assert box1.x == 50  # layout 后仍 stale

        # 带 force=True：强制遍历整棵树 → box1.x 正确同步
        root_row.update_absolute_position(force=True)
        assert box1.x == 60  # 正确：inner_column.x(60) + box1 偏移 0
        assert box2.x == 60  # 正确：inner_column.x(60) + box2 偏移 0


class TestRowHiddenChildren:
    """Row 忽略隐藏子组件：spacing 只按可见元素计算"""

    def test_hidden_middle_child_does_not_occupy_space(self):
        c1 = _FixedChild(30, 50, "c1")
        hidden = _FixedChild(50, 50, "hidden")
        c2 = _FixedChild(30, 50, "c2")
        hidden.visible = False
        row = Row(children=[c1, hidden, c2], spacing=10, padding=0, main_axis_size=MainAxisSize.MIN)
        w, h = row.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 30 + 10 + 30
        assert c2.offset_x == 30 + 10

    def test_hidden_first_child(self):
        hidden = _FixedChild(50, 50, "hidden")
        c1 = _FixedChild(30, 50, "c1")
        c2 = _FixedChild(30, 50, "c2")
        hidden.visible = False
        row = Row(children=[hidden, c1, c2], spacing=10, padding=0, main_axis_size=MainAxisSize.MIN)
        w, h = row.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 30 + 10 + 30
        assert c1.offset_x == 0

    def test_space_between_ignores_hidden_children(self):
        c1 = _FixedChild(30, 30)
        hidden = _FixedChild(50, 30)
        c2 = _FixedChild(30, 30)
        hidden.visible = False
        row = Row(
            children=[c1, hidden, c2],
            spacing=0,
            padding=0,
            main_axis_align=MainAxisAlignment.SPACE_BETWEEN,
            main_axis_size=MainAxisSize.MAX,
        )
        row.layout(BoxConstraints(0, 300, 0, 100))
        assert c2.offset_x == 30 + 240  # gap = 240 / 1（仅 2 个可见项）

    def test_all_hidden_collapses_to_zero(self):
        hidden1 = _FixedChild(30, 50)
        hidden2 = _FixedChild(30, 50)
        hidden1.visible = False
        hidden2.visible = False
        row = Row(children=[hidden1, hidden2], spacing=10)
        w, h = row.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 0

    def test_preferred_size_ignores_hidden(self):
        c1 = _FixedChild(100, 30)
        hidden = _FixedChild(200, 50)
        c2 = _FixedChild(50, 40)
        hidden.visible = False
        row = Row(children=[c1, hidden, c2], spacing=10, padding=5)
        pw, ph = row.get_preferred_size()
        assert pw == 100 + 10 + 50 + 10
        assert ph == 40 + 10

    def test_preferred_size_all_hidden(self):
        hidden = _FixedChild(50, 50)
        hidden.visible = False
        row = Row(children=[hidden])
        assert row.get_preferred_size() == (0, 0)

    def test_hidden_flexible_releases_space(self):
        c1 = _FixedChild(30, 50)
        f1 = _FlexFill(child_w=50, child_h=50, flex=1)
        hidden_flex = _FlexFill(child_w=50, child_h=50, flex=1)
        hidden_flex.visible = False
        row = Row(children=[c1, f1, hidden_flex], spacing=0, padding=0, main_axis_size=MainAxisSize.MAX)
        row.layout(BoxConstraints(0, 300, 0, 100))
        assert f1.width == 300 - 30  # 剩余空间只分配给可见的 flex 子组件


class TestRowSinglePassLayout:
    """P0-1: Flutter 单次布局——每个子组件每帧只 layout 一次，无二次 re-layout"""

    def test_non_flex_children_layout_once(self):
        c1 = _CountingChild(30, 20)
        c2 = _CountingChild(40, 50)
        row = Row(children=[c1, c2], spacing=4, padding=4)
        row.layout(BoxConstraints(0, 300, 0, 100))
        assert c1.layout_calls == 1
        assert c2.layout_calls == 1

    def test_flex_children_layout_once(self):
        f1 = Flexible(child=_CountingChild(30, 20), flex=1, fit=FlexFit.TIGHT)
        c1 = _CountingChild(30, 20)
        row = Row(children=[c1, f1], spacing=4, padding=4)
        row.layout(BoxConstraints(0, 300, 0, 100))
        assert c1.layout_calls == 1
        assert f1.children[0].layout_calls == 1

    def test_stretch_layout_once_and_fills_cross(self):
        c1 = _CountingChild(30, 20)
        c2 = _CountingChild(40, 30)
        row = Row(children=[c1, c2], cross_axis_align=CrossAxisAlignment.STRETCH)
        w, h = row.layout(BoxConstraints(0, 500, 0, 100))
        assert c1.layout_calls == 1
        assert c2.layout_calls == 1
        assert c1.height == 100
        assert c2.height == 100
        assert h == 100

    def test_stretch_with_flex_child_fills_cross(self):
        f1 = Flexible(child=_CountingChild(30, 20), flex=1, fit=FlexFit.TIGHT)
        row = Row(children=[f1], cross_axis_align=CrossAxisAlignment.STRETCH)
        w, h = row.layout(BoxConstraints(0, 500, 0, 100))
        assert f1.children[0].layout_calls == 1
        assert f1.children[0].height == 100
        assert h == 100

    def test_deep_nesting_linear_layout_calls(self):
        """深层嵌套成本线性：每层只调用一次子组件 layout"""
        child = _CountingChild(10, 10)
        node = child
        for _ in range(6):
            node = Column(children=[node], padding=1)
        node.layout(BoxConstraints(0, 200, 0, 200))
        assert child.layout_calls == 1
