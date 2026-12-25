"""
Column 垂直布局组件独立测试

测试范围：
1. 基本属性：spacing, padding, main_axis_align, cross_axis_align, main_axis_size
2. 空子组件行为
3. 单个/多个子组件垂直排列
4. 间距和边距计算
5. 主轴对齐：START, CENTER, END, SPACE_BETWEEN, SPACE_AROUND, SPACE_EVENLY
6. 交叉轴对齐：START, CENTER, END, STRETCH
7. 主轴尺寸策略：MIN vs MAX
8. Flexible/Expanded 子组件空间分配
9. 枚举 setter
10. get_preferred_size
11. child 关键字参数传入
"""

from lyncui.ui import (
    BoxConstraints,
    Column,
    Component,
    CrossAxisAlignment,
    Expanded,
    FlexFit,
    Flexible,
    MainAxisAlignment,
    MainAxisSize,
    SizedBox,
    Spacer,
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


class _FlexFill(Flexible):
    def __init__(self, child_w=50, child_h=50, flex=1):
        super().__init__(child=_FixedChild(child_w, child_h), flex=flex, fit=FlexFit.TIGHT)


class TestColumnBasic:
    """测试 Column 基本属性和默认行为"""

    def test_default_values(self):
        col = Column()
        assert col.main_axis_align == MainAxisAlignment.START
        assert col.cross_axis_align == CrossAxisAlignment.CENTER
        assert col.main_axis_size == MainAxisSize.MAX
        assert col.spacing == 0
        assert col.padding == 0

    def test_custom_spacing(self):
        col = Column(spacing=20)
        assert col.spacing == 20

    def test_custom_padding(self):
        col = Column(padding=30)
        assert col.padding == 30

    def test_enum_setters(self):
        col = Column()
        col.main_axis_align = "center"
        assert col.main_axis_align == MainAxisAlignment.CENTER
        col.main_axis_align = MainAxisAlignment.END
        assert col.main_axis_align == MainAxisAlignment.END
        col.cross_axis_align = "center"
        assert col.cross_axis_align == CrossAxisAlignment.CENTER
        col.cross_axis_align = CrossAxisAlignment.END
        assert col.cross_axis_align == CrossAxisAlignment.END
        col.main_axis_size = "max"
        assert col.main_axis_size == MainAxisSize.MAX
        col.main_axis_size = MainAxisSize.MIN
        assert col.main_axis_size == MainAxisSize.MIN

    def test_child_keyword(self):
        child = _FixedChild(100, 50)
        col = Column(child=child, padding=0, spacing=0)
        assert len(col.children) == 1
        assert col.children[0] is child


class TestColumnEmpty:
    """测试空 Column"""

    def test_layout_empty(self):
        col = Column(padding=0, spacing=0)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 0

    def test_layout_empty_with_min_constraints(self):
        col = Column(padding=0)
        w, h = col.layout(BoxConstraints(100, 500, 50, 500))
        assert w >= 0
        assert h >= 0

    def test_preferred_size_empty(self):
        col = Column()
        w, h = col.get_preferred_size()
        assert w == 0
        assert h == 0


class TestColumnSingleChild:
    """测试单个子组件"""

    def test_single_child_position(self):
        child = _FixedChild(100, 50)
        col = Column(
            children=[child],
            padding=0,
            spacing=0,
            main_axis_size=MainAxisSize.MIN,
            cross_axis_align=CrossAxisAlignment.START,
        )
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 0
        assert child.offset_y == 0
        assert w == 100
        assert h == 50

    def test_single_child_with_padding(self):
        child = _FixedChild(100, 50)
        col = Column(
            children=[child],
            padding=20,
            spacing=0,
            main_axis_size=MainAxisSize.MIN,
            cross_axis_align=CrossAxisAlignment.START,
        )
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 20
        assert child.offset_y == 20
        assert w == 100 + 40
        assert h == 50 + 40

    def test_single_child_preferred_size(self):
        child = _FixedChild(100, 50)
        col = Column(children=[child], padding=10, spacing=0)
        w, h = col.get_preferred_size()
        assert w == 100 + 20
        assert h == 50 + 20


class TestColumnMultipleChildren:
    """测试多个子组件垂直排列"""

    def test_two_children_ordering(self):
        c1 = _FixedChild(100, 30, "c1")
        c2 = _FixedChild(80, 40, "c2")
        col = Column(
            children=[c1, c2],
            spacing=10,
            padding=0,
            main_axis_size=MainAxisSize.MIN,
            cross_axis_align=CrossAxisAlignment.START,
        )
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.offset_y == 0
        assert c2.offset_y == 30 + 10
        assert w == 100
        assert h == 30 + 10 + 40

    def test_three_children_ordering(self):
        c1 = _FixedChild(100, 20, "c1")
        c2 = _FixedChild(100, 25, "c2")
        c3 = _FixedChild(100, 30, "c3")
        col = Column(children=[c1, c2, c3], spacing=5, padding=0, main_axis_size=MainAxisSize.MIN)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.offset_y == 0
        assert c2.offset_y == 20 + 5
        assert c3.offset_y == 20 + 5 + 25 + 5
        assert h == 20 + 5 + 25 + 5 + 30

    def test_spacing_between_children(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 40)
        col = Column(children=[c1, c2], spacing=15, padding=0)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert c2.offset_y == 30 + 15

    def test_width_is_max_child_width(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(150, 40)
        col = Column(
            children=[c1, c2],
            spacing=0,
            padding=0,
            main_axis_size=MainAxisSize.MIN,
            cross_axis_align=CrossAxisAlignment.START,
        )
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 150
        assert c1.offset_x == 0
        assert c2.offset_x == 0

    def test_preferred_size_multiple(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(120, 40)
        col = Column(children=[c1, c2], spacing=10, padding=5)
        pw, ph = col.get_preferred_size()
        assert pw == 120 + 10
        assert ph == 30 + 10 + 40 + 10


class TestColumnMainAxisAlignment:
    """测试主轴对齐方式"""

    def test_align_start(self):
        child = _FixedChild(100, 30)
        col = Column(
            children=[child], main_axis_align=MainAxisAlignment.START, main_axis_size=MainAxisSize.MAX, padding=0
        )
        col.layout(BoxConstraints(0, 500, 0, 200))
        assert child.offset_y == 0

    def test_align_center(self):
        child = _FixedChild(100, 30)
        col = Column(
            children=[child], main_axis_align=MainAxisAlignment.CENTER, main_axis_size=MainAxisSize.MAX, padding=0
        )
        col.layout(BoxConstraints(0, 500, 0, 200))
        assert child.offset_y == (200 - 30) // 2

    def test_align_end(self):
        child = _FixedChild(100, 30)
        col = Column(
            children=[child], main_axis_align=MainAxisAlignment.END, main_axis_size=MainAxisSize.MAX, padding=0
        )
        col.layout(BoxConstraints(0, 500, 0, 200))
        assert child.offset_y == 200 - 30

    def test_align_space_between(self):
        c1 = _FixedChild(100, 20)
        c2 = _FixedChild(100, 20)
        c3 = _FixedChild(100, 20)
        col = Column(
            children=[c1, c2, c3],
            main_axis_align=MainAxisAlignment.SPACE_BETWEEN,
            main_axis_size=MainAxisSize.MAX,
            spacing=0,
            padding=0,
        )
        col.layout(BoxConstraints(0, 500, 0, 200))
        assert c1.offset_y == 0
        assert c3.offset_y == 200 - 20
        assert c2.offset_y == (200 - 20) // 2

    def test_align_space_around_two_children(self):
        c1 = _FixedChild(100, 20)
        c2 = _FixedChild(100, 20)
        col = Column(
            children=[c1, c2],
            main_axis_align=MainAxisAlignment.SPACE_AROUND,
            main_axis_size=MainAxisSize.MAX,
            spacing=0,
            padding=0,
        )
        col.layout(BoxConstraints(0, 500, 0, 200))
        gap = (200 - 40) // 2
        assert c1.offset_y == gap // 2
        assert c2.offset_y == gap // 2 + 20 + gap

    def test_align_space_evenly_three_children(self):
        c1 = _FixedChild(100, 20)
        c2 = _FixedChild(100, 20)
        c3 = _FixedChild(100, 20)
        col = Column(
            children=[c1, c2, c3],
            main_axis_align=MainAxisAlignment.SPACE_EVENLY,
            main_axis_size=MainAxisSize.MAX,
            spacing=0,
            padding=0,
        )
        col.layout(BoxConstraints(0, 500, 0, 200))
        total_gap = 200 - 60
        each_gap = total_gap // 4
        assert c1.offset_y == each_gap
        assert c2.offset_y == each_gap * 2 + 20
        assert c3.offset_y == each_gap * 3 + 40

    def test_align_start_with_spacing(self):
        children = [_FixedChild(100, 30), _FixedChild(100, 40), _FixedChild(100, 50)]
        col = Column(
            children=children,
            main_axis_align=MainAxisAlignment.START,
            main_axis_size=MainAxisSize.MAX,
            spacing=10,
            padding=0,
        )
        col.layout(BoxConstraints(0, 500, 0, 400))
        assert children[0].offset_y == 0
        assert children[1].offset_y == 30 + 10
        assert children[2].offset_y == 30 + 10 + 40 + 10

    def test_align_center_with_spacing(self):
        children = [_FixedChild(100, 30), _FixedChild(100, 40)]
        col = Column(
            children=children,
            main_axis_align=MainAxisAlignment.CENTER,
            main_axis_size=MainAxisSize.MAX,
            spacing=20,
            padding=0,
        )
        col.layout(BoxConstraints(0, 500, 0, 300))
        total_main = 30 + 40 + 20  # 子组件 + spacing×(n-1)
        available_over = 300 - total_main
        assert children[0].offset_y == available_over // 2
        assert children[1].offset_y == available_over // 2 + 30 + 20

    def test_align_end_with_spacing(self):
        children = [_FixedChild(100, 30), _FixedChild(100, 40)]
        col = Column(
            children=children,
            main_axis_align=MainAxisAlignment.END,
            main_axis_size=MainAxisSize.MAX,
            spacing=10,
            padding=0,
        )
        col.layout(BoxConstraints(0, 500, 0, 300))
        total_main = 30 + 40 + 10  # 子组件 + spacing×(n-1)
        assert children[0].offset_y == 300 - total_main
        assert children[1].offset_y == 300 - total_main + 30 + 10
        assert children[1].offset_y + children[1].height == 300

    def test_align_space_between_with_spacing(self):
        children = [_FixedChild(100, 20), _FixedChild(100, 20), _FixedChild(100, 20)]
        col = Column(
            children=children,
            main_axis_align=MainAxisAlignment.SPACE_BETWEEN,
            main_axis_size=MainAxisSize.MAX,
            spacing=10,
            padding=0,
        )
        col.layout(BoxConstraints(0, 500, 0, 200))
        remaining = 200 - 60
        gap = remaining // (len(children) - 1)
        assert children[0].offset_y == 0
        assert children[1].offset_y == 20 + gap
        assert children[2].offset_y == 20 + gap + 20 + gap


class TestColumnCrossAxisAlignment:
    """测试交叉轴对齐方式"""

    def test_cross_align_start(self):
        child = _FixedChild(50, 30)
        col = Column(children=[child], cross_axis_align=CrossAxisAlignment.START, padding=0)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 0

    def test_cross_align_center(self):
        child = _FixedChild(50, 30)
        col = Column(children=[child], cross_axis_align=CrossAxisAlignment.CENTER, padding=0)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == (w - 50) // 2

    def test_cross_align_end(self):
        child = _FixedChild(50, 30)
        col = Column(children=[child], cross_axis_align=CrossAxisAlignment.END, padding=0)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == w - 50

    def test_cross_align_stretch_single_child(self):
        child = _FixedChild(50, 30)
        col = Column(children=[child], cross_axis_align=CrossAxisAlignment.STRETCH, padding=0)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 0
        assert child.width == 500

    def test_cross_align_stretch_multiple_children(self):
        c1 = _FixedChild(30, 20)
        c2 = _FixedChild(50, 30)
        col = Column(children=[c1, c2], cross_axis_align=CrossAxisAlignment.STRETCH, padding=0)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.offset_x == 0
        assert c1.width == 500
        assert c2.offset_x == 0
        assert c2.width == 500

    def test_cross_align_stretch_with_padding(self):
        child = _FixedChild(50, 30)
        col = Column(children=[child], cross_axis_align=CrossAxisAlignment.STRETCH, padding=20)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 20
        assert child.width == 500 - 40

    def test_cross_align_mixed_widths_start(self):
        c1 = _FixedChild(50, 30)
        c2 = _FixedChild(100, 30)
        col = Column(children=[c1, c2], cross_axis_align=CrossAxisAlignment.START, padding=0)
        col.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.offset_x == 0
        assert c2.offset_x == 0

    def test_cross_align_mixed_widths_center(self):
        c1 = _FixedChild(50, 30)
        c2 = _FixedChild(100, 30)
        col = Column(children=[c1, c2], cross_axis_align=CrossAxisAlignment.CENTER, padding=0)
        col.layout(BoxConstraints(0, 500, 0, 500))
        max_w = max(c.width for c in col.children)
        assert c1.offset_x == (max_w - 50) // 2
        assert c2.offset_x == 0

    def test_cross_align_mixed_widths_end(self):
        c1 = _FixedChild(50, 30)
        c2 = _FixedChild(100, 30)
        col = Column(children=[c1, c2], cross_axis_align=CrossAxisAlignment.END, padding=0)
        col.layout(BoxConstraints(0, 500, 0, 500))
        max_w = max(c.width for c in col.children)
        assert c1.offset_x == max_w - 50
        assert c2.offset_x == 0


class TestColumnMainAxisSize:
    """测试主轴尺寸策略"""

    def test_main_axis_min(self):
        child = _FixedChild(100, 50)
        col = Column(children=[child], main_axis_size=MainAxisSize.MIN, padding=0, spacing=0)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert h == 50

    def test_main_axis_max(self):
        child = _FixedChild(100, 50)
        col = Column(children=[child], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        w, h = col.layout(BoxConstraints(0, 500, 0, 300))
        assert h == 300


class TestColumnFlexible:
    """测试 Flexible/Expanded 子组件"""

    def test_flexible_single_fills_remaining(self):
        c1 = _FixedChild(100, 30)
        f1 = _FlexFill(50, 20, flex=1)
        col = Column(children=[c1, f1], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 300))
        f1_child = f1.children[0]
        assert f1_child.height == 300 - 30

    def test_flexible_proportional_distribution(self):
        c1 = _FixedChild(100, 30)
        f1 = _FlexFill(50, 20, flex=1)
        f2 = _FlexFill(50, 20, flex=2)
        col = Column(children=[c1, f1, f2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 300))
        remaining = 300 - 30
        f1_expected = remaining * 1 // 3
        f2_expected = remaining * 2 // 3
        f1_child = f1.children[0]
        f2_child = f2.children[0]
        assert f1_child.height == f1_expected or abs(f1_child.height - f1_expected) <= 1
        assert f2_child.height == f2_expected or abs(f2_child.height - f2_expected) <= 1

    def test_flexible_no_remaining_space(self):
        c1 = _FixedChild(100, 200)
        f1 = _FlexFill(50, 20, flex=1)
        col = Column(children=[c1, f1], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 100))
        assert f1.children[0].height >= 0


class TestColumnEdgeCases:
    """测试边界条件"""

    def test_zero_spacing(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 40)
        col = Column(children=[c1, c2], spacing=0, padding=0)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert c2.offset_y == 30

    def test_narrow_constraints(self):
        child = _FixedChild(200, 50)
        col = Column(children=[child], padding=0, spacing=0)
        col.layout(BoxConstraints(0, 100, 0, 500))
        assert child.width <= 100

    def test_short_constraints(self):
        child = _FixedChild(100, 200)
        col = Column(children=[child], padding=0, spacing=0)
        w, h = col.layout(BoxConstraints(0, 500, 0, 100))
        assert h <= 100

    def test_infinite_constraints(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 40)
        col = Column(children=[c1, c2], spacing=10, padding=0)
        w, h = col.layout(BoxConstraints.expand())
        assert h == 30 + 10 + 40

    def test_layout_sets_self_width_height(self):
        c1 = _FixedChild(50, 30)
        c2 = _FixedChild(80, 40)
        col = Column(children=[c1, c2], spacing=10, padding=5)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert col.width == w
        assert col.height == h

    def test_layout_sets_self_width_height_max_axis(self):
        c1 = _FixedChild(50, 30)
        col = Column(children=[c1], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        w, h = col.layout(BoxConstraints(0, 300, 0, 200))
        assert col.width == w
        assert col.height == h

    def test_spacer_no_extra_spacing_in_column(self):
        c1 = _FixedChild(100, 30)
        s = Spacer(flex=1)
        c2 = _FixedChild(100, 30)
        col = Column(children=[c1, s, c2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=8)
        col.layout(BoxConstraints(0, 300, 0, 200))
        gap = c2.offset_y - (c1.offset_y + c1.height)
        assert gap == 200 - 60

    def test_spacer_proportional_no_extra_spacing(self):
        c1 = _FixedChild(100, 30)
        s1 = Spacer(flex=1)
        c2 = _FixedChild(100, 30)
        s2 = Spacer(flex=2)
        c3 = _FixedChild(100, 30)
        col = Column(children=[c1, s1, c2, s2, c3], main_axis_size=MainAxisSize.MAX, padding=0, spacing=8)
        col.layout(BoxConstraints(0, 300, 0, 200))
        gap1 = c2.offset_y - (c1.offset_y + c1.height)
        gap2 = c3.offset_y - (c2.offset_y + c2.height)
        assert s1.height > 0
        assert s2.height > 0
        assert abs(s2.height - s1.height * 2) <= 2
        assert gap1 == s1.height + 8 + 8
        assert gap2 == s2.height + 8 + 8

    def test_column_with_expanded_in_bounded_parent(self):
        """有界父容器内 Column(MAIN_AXIS_SIZE=MIN) + Expanded 时，Column 应占满父容器"""
        c1 = _FixedChild(80, 30)
        # Column 内有非 flex 子组件 + Expanded，父容器高 600
        col = Column(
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
        col.layout(BoxConstraints(0, 600, 0, 600))
        # Column 应占满 600（因为有 Expanded 填满剩余空间）
        assert col.height == 600, f"Expected 600, got {col.height}"
        # Expanded 子组件应占据剩余空间
        expanded_child = col.children[1].children[0]
        expected_expanded_h = 600 - 2 * 10 - 30 - 10  # 600 - padding*2 - c1 - spacing
        assert expanded_child.height == expected_expanded_h, (
            f"Expanded child height {expanded_child.height} != {expected_expanded_h}"
        )

    def test_column_no_expanded_in_bounded_parent(self):
        """有界父容器内 Column(MAIN_AXIS_SIZE=MIN) 无 Expanded 时，Column 应适应内容"""
        c1 = _FixedChild(80, 30)
        c2 = _FixedChild(80, 40)
        col = Column(
            children=[c1, c2],
            main_axis_size=MainAxisSize.MIN,
            padding=10,
            spacing=10,
        )
        col.layout(BoxConstraints(0, 600, 0, 600))
        # 无 Expanded，高度 = 适应内容
        expected = 30 + 10 + 40 + 2 * 10  # c1 + spacing + c2 + padding*2
        assert col.height == expected, f"Expected {expected}, got {col.height}"

    def test_expanded_when_non_flex_overflow_parent(self):
        """非 flex 子组件已超出父容器时，Expanded 应获得 0 空间"""
        c1 = _FixedChild(80, 200)
        c2 = _FixedChild(80, 200)
        col = Column(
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
        col.layout(BoxConstraints(0, 300, 0, 150))
        # 父容器只有 150，两个非 flex 子组件已占 400，Expanded 应得 0
        expanded_child = col.children[2].children[0]
        assert expanded_child.height == 0, f"Expanded child should be 0 when overflow, got {expanded_child.height}"

    def test_expanded_all_flex_tiny_parent(self):
        """仅 Expanded 子组件，父容器极小，应全分到 0 空间"""
        col = Column(
            children=[
                Expanded(child=_FixedChild(50, 50), flex=1),
                Expanded(child=_FixedChild(50, 50), flex=1),
            ],
            main_axis_size=MainAxisSize.MAX,
            padding=0,
            spacing=0,
        )
        col.layout(BoxConstraints(0, 300, 0, 100))
        e1 = col.children[0].children[0]
        e2 = col.children[1].children[0]
        # 两个 Expanded 平分 100，各 50
        assert e1.height == 50, f"Expected 50, got {e1.height}"
        assert e2.height == 50, f"Expected 50, got {e2.height}"

    def test_expanded_with_padding_limited_parent(self):
        """padding 挤占空间后 Expanded 仍应正确处理"""
        c1 = _FixedChild(80, 30)
        col = Column(
            children=[
                c1,
                Expanded(child=_FixedChild(50, 50)),
            ],
            main_axis_size=MainAxisSize.MAX,
            padding=30,
            spacing=10,
        )
        col.layout(BoxConstraints(0, 300, 0, 120))
        # 父容器 120 - padding*2(60) = 60 可用
        # c1 占 30 + spacing 10 = 40，Expanded 应得 60 - 40 = 20
        expanded_child = col.children[1].children[0]
        assert expanded_child.height == 20, f"Expected 20, got {expanded_child.height}"
        assert col.height == 120

    def test_negative_spacing(self):
        widgets = [_FixedChild(100, 30), _FixedChild(100, 40)]
        col = Column(children=widgets, spacing=-1)
        col.layout(BoxConstraints(0, 500, 0, 300))
        assert widgets[1].offset_y == 30 + (-1)

    def test_overconstrained_tight_both_axes(self):
        children = [_FixedChild(100, 30), _FixedChild(100, 40)]
        col = Column(children=children, padding=0, spacing=0)
        col.layout(BoxConstraints.tight(200, 200))
        assert col.width == 200
        assert col.height == 200
        assert children[0].offset_y == 0
        assert children[0].height == 30
        assert children[1].offset_y == 30

    def test_min_axis_size_with_flex_and_infinite_main(self):
        f1 = Flexible(child=_FixedChild(100, 30), flex=1, fit=FlexFit.LOOSE)
        col = Column(
            children=[f1],
            main_axis_size=MainAxisSize.MIN,
            padding=0,
            spacing=0,
        )
        col.layout(BoxConstraints(0, 500, 0, float("inf")))
        assert col.height == 30
        assert col.width == 100


class TestColumnSpacingPositionSync:
    """Column spacing 变化后孙组件绝对位置同步测试

    回归布局位置同步 bug：当 Column 因 spacing 变化重新排列子组件时，
    子组件（inner_column）自身的 offset 会通过 _set_child_bounds 更新，
    但其孙组件（box1/box2）在 inner_column.layout() 期间基于 inner_column
    的旧位置定位 → stale。首帧后根节点 _position_dirty=False，
    update_absolute_position() 不带 force 在根节点提前返回，
    无法到达深层 stale 的孙组件。

    树结构: root_column → [SizedBox(100x50), inner_column([box1, box2])]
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
        root_column = Column(
            children=[SizedBox(width=100, height=50), inner_column],
            spacing=0,
            cross_axis_align="start",
            main_axis_align="start",
        )
        return root_column, inner_column, box1, box2

    def test_first_frame_positions_correct(self):
        """首帧布局后，孙组件绝对位置正确"""
        root_column, inner_col, box1, box2 = self._make_tree()
        constraints = BoxConstraints.tight(200, 300)
        root_column.layout(constraints)
        root_column.update_absolute_position(force=True)

        # spacing=0: SizedBox(高50) → inner_column 在 y=50
        # box1 在 inner_column.y + 0 = 50, box2 在 inner_column.y + 60 = 110
        assert box1.y == 50
        assert box2.y == 110

    def test_spacing_change_stale_without_force(self):
        """spacing 变化后不带 force 时孙组件位置 stale（BUG 复现）"""
        root_column, inner_col, box1, box2 = self._make_tree()
        constraints = BoxConstraints.tight(200, 300)

        # 首帧
        root_column.layout(constraints)
        root_column.update_absolute_position(force=True)
        assert box1.y == 50

        # 改 spacing 并重新布局
        root_column.spacing = 10
        root_column.layout(constraints)
        # x/y 为惰性缓存：layout 后未触发更新 → inner_col.y 仍为旧缓存 50
        assert inner_col.y == 50
        # 但 box1 在 inner_column.layout() 期间基于 inner_column 旧 y=50 定位 → stale
        assert box1.y == 50

        # 不带 force：根节点 clean → 提前返回 → box1.y 不更新
        root_column.update_absolute_position()
        assert box1.y == 50  # 仍 stale

    def test_spacing_change_fixed_with_force(self):
        """spacing 变化后带 force=True 时孙组件位置正确同步（修复验证）"""
        root_column, inner_col, box1, box2 = self._make_tree()
        constraints = BoxConstraints.tight(200, 300)

        # 首帧
        root_column.layout(constraints)
        root_column.update_absolute_position(force=True)

        # 改 spacing 并重新布局
        root_column.spacing = 10
        root_column.layout(constraints)
        assert box1.y == 50  # layout 后仍 stale

        # 带 force=True：强制遍历整棵树 → box1.y 正确同步
        root_column.update_absolute_position(force=True)
        assert box1.y == 60  # 正确：inner_column.y(60) + box1 偏移 0
        assert box2.y == 120  # 正确：inner_column.y(60) + box2 偏移 60


class TestColumnHiddenChildren:
    """Column 忽略隐藏子组件：spacing 只按可见元素计算"""

    def test_hidden_middle_child_does_not_occupy_space(self):
        c1 = _FixedChild(50, 30, "c1")
        hidden = _FixedChild(50, 50, "hidden")
        c2 = _FixedChild(50, 30, "c2")
        hidden.visible = False
        col = Column(children=[c1, hidden, c2], spacing=10, padding=0, main_axis_size=MainAxisSize.MIN)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert h == 30 + 10 + 30
        assert c2.offset_y == 30 + 10

    def test_all_hidden_collapses_to_zero(self):
        hidden1 = _FixedChild(50, 30)
        hidden2 = _FixedChild(50, 30)
        hidden1.visible = False
        hidden2.visible = False
        col = Column(children=[hidden1, hidden2], spacing=10)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 0

    def test_preferred_size_ignores_hidden(self):
        c1 = _FixedChild(100, 30)
        hidden = _FixedChild(200, 50)
        c2 = _FixedChild(50, 40)
        hidden.visible = False
        col = Column(children=[c1, hidden, c2], spacing=10, padding=5)
        pw, ph = col.get_preferred_size()
        assert pw == 100 + 10
        assert ph == 30 + 10 + 40 + 10
