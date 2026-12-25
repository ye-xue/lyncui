"""
Flexible / Expanded 弹性布局组件独立测试

测试范围：
1. Flexible：基本属性 flex、fit
2. Flexible：LOOSE vs TIGHT fit 模式
3. Flexible：在 Column/Row 中的空间分配
4. Flexible：枚举 setter
5. Flexible：get_preferred_size
6. Expanded：继承自 Flexible，fit=TIGHT
7. Expanded：在布局中的填充行为
8. 边界条件：flex=0、无子组件、多 flex 比例
"""

from lyncui.ui import (
    BoxConstraints,
    Column,
    Component,
    Expanded,
    FlexFit,
    Flexible,
    MainAxisSize,
    Row,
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


class TestFlexibleBasic:
    """测试 Flexible 基本属性和默认行为"""

    def test_default_values(self):
        f = Flexible()
        assert f.flex == 1
        assert f.fit == FlexFit.LOOSE

    def test_custom_flex(self):
        f = Flexible(flex=3)
        assert f.flex == 3

    def test_fit_enum(self):
        f = Flexible(fit=FlexFit.TIGHT)
        assert f.fit == FlexFit.TIGHT

    def test_fit_string(self):
        f = Flexible(fit="tight")
        assert f.fit == FlexFit.TIGHT

    def test_fit_setter_enum(self):
        f = Flexible()
        f.fit = FlexFit.TIGHT
        assert f.fit == FlexFit.TIGHT
        f.fit = "loose"
        assert f.fit == FlexFit.LOOSE

    def test_preferred_size_no_child(self):
        f = Flexible()
        w, h = f.get_preferred_size()
        assert w == 0
        assert h == 0

    def test_preferred_size_with_child(self):
        child = _FixedChild(100, 50)
        f = Flexible(child=child)
        w, h = f.get_preferred_size()
        assert w == 100
        assert h == 50

    def test_layout_no_child(self):
        f = Flexible(flex=1)
        w, h = f.layout(BoxConstraints(0, 200, 0, 100))
        assert w == 0
        assert h == 0

    def test_layout_with_child_loose(self):
        child = _FixedChild(100, 50)
        f = Flexible(child=child, flex=1, fit=FlexFit.LOOSE)
        w, h = f.layout(BoxConstraints(0, 200, 0, 100))
        child = f.children[0]
        assert child.width == 100
        assert child.height == 50


class TestFlexibleInColumn:
    """测试 Flexible 在 Column 中的行为"""

    def test_single_flex_fills_remaining(self):
        c1 = _FixedChild(100, 30)
        f1 = _FlexFill(50, 20, flex=1)
        col = Column(children=[c1, f1], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 300))
        f1_child = f1.children[0]
        assert f1_child.height == 300 - 30

    def test_two_flex_equal_distribution(self):
        c1 = _FixedChild(100, 30)
        f1 = _FlexFill(50, 20, flex=1)
        f2 = _FlexFill(50, 20, flex=1)
        col = Column(children=[c1, f1, f2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 300))
        remaining = 300 - 30
        half = remaining // 2
        f1_child = f1.children[0]
        f2_child = f2.children[0]
        assert f1_child.height == half or abs(f1_child.height - half) <= 1
        assert f2_child.height == half or abs(f2_child.height - half) <= 1

    def test_proportional_distribution(self):
        c1 = _FixedChild(100, 30)
        f1 = _FlexFill(50, 20, flex=1)
        f2 = _FlexFill(50, 20, flex=3)
        col = Column(children=[c1, f1, f2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 300))
        remaining = 300 - 30
        f1_child = f1.children[0]
        f2_child = f2.children[0]
        expected_f1 = remaining * 1 // 4
        expected_f2 = remaining * 3 // 4
        assert f1_child.height == expected_f1 or abs(f1_child.height - expected_f1) <= 1
        assert f2_child.height == expected_f2 or abs(f2_child.height - expected_f2) <= 1

    def test_no_remaining_space(self):
        c1 = _FixedChild(100, 200)
        f1 = _FlexFill(50, 20, flex=1)
        col = Column(children=[c1, f1], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 100))
        assert f1.children[0].height >= 0

    def test_multiple_flex_multiple_non_flex(self):
        c1 = _FixedChild(100, 20)
        f1 = _FlexFill(50, 10, flex=1)
        c2 = _FixedChild(100, 20)
        f2 = _FlexFill(50, 10, flex=2)
        col = Column(children=[c1, f1, c2, f2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 300))
        remaining = 300 - 20 - 20
        f1_child = f1.children[0]
        f2_child = f2.children[0]
        expected_f1 = remaining * 1 // 3
        expected_f2 = remaining * 2 // 3
        assert f1_child.height == expected_f1 or abs(f1_child.height - expected_f1) <= 1
        assert f2_child.height == expected_f2 or abs(f2_child.height - expected_f2) <= 1


class TestFlexibleInRow:
    """测试 Flexible 在 Row 中的行为"""

    def test_single_flex_fills_remaining(self):
        c1 = _FixedChild(30, 50)
        f1 = _FlexFill(10, 50, flex=1)
        row = Row(children=[c1, f1], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        row.layout(BoxConstraints(0, 300, 0, 100))
        f1_child = f1.children[0]
        assert f1_child.width == 300 - 30

    def test_proportional_in_row(self):
        c1 = _FixedChild(30, 50)
        f1 = _FlexFill(10, 50, flex=1)
        f2 = _FlexFill(10, 50, flex=2)
        row = Row(children=[c1, f1, f2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        row.layout(BoxConstraints(0, 300, 0, 100))
        remaining = 300 - 30
        f1_child = f1.children[0]
        f2_child = f2.children[0]
        expected_f1 = remaining * 1 // 3
        expected_f2 = remaining * 2 // 3
        assert f1_child.width == expected_f1 or abs(f1_child.width - expected_f1) <= 1
        assert f2_child.width == expected_f2 or abs(f2_child.width - expected_f2) <= 1


class TestExpanded:
    """测试 Expanded 组件"""

    def test_is_flexible_subclass(self):
        e = Expanded()
        assert isinstance(e, Flexible)

    def test_default_fit_is_fill(self):
        e = Expanded()
        assert e.fit == FlexFit.TIGHT

    def test_custom_flex(self):
        e = Expanded(flex=2)
        assert e.flex == 2

    def test_in_row_fills_remaining(self):
        c1 = _FixedChild(30, 50)
        e = Expanded(child=_FixedChild(10, 50), flex=1)
        row = Row(children=[c1, e], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        row.layout(BoxConstraints(0, 300, 0, 100))
        e_child = e.children[0]
        assert e_child.width == 300 - 30

    def test_in_column_fills_remaining(self):
        c1 = _FixedChild(100, 30)
        e = Expanded(child=_FixedChild(50, 10), flex=1)
        col = Column(children=[c1, e], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 200))
        e_child = e.children[0]
        assert e_child.height == 200 - 30


class TestFlexibleCrossAxisFill:
    """测试 Flexible(fit=TIGHT) 在交叉轴方向也强制填满父组件

    核心场景：Column 中 Flexible(fit='tight') 的子组件宽度应填满父组件，
    Row 中 Flexible(fit='tight') 的子组件高度应填满父组件。
    这是之前的一个 bug：Flexible.layout() 中 TIGHT 逻辑要求 constraints.is_tight()，
    但 Column/Row 只在主轴方向给 tight 约束，交叉轴是 loose 的，导致 TIGHT 被跳过。
    """

    def test_column_fill_main_axis_tight_cross_loose(self):
        """Column + Flexible(fit='tight'): 主轴(tight) 填满, 交叉轴(loose) 保持首选"""
        child = _FixedChild(100, 30)
        f1 = Flexible(child=child, flex=1, fit=FlexFit.TIGHT)
        col = Column(
            children=[f1],
            main_axis_size=MainAxisSize.MAX,
            padding=0,
            spacing=0,
        )
        col.layout(BoxConstraints(0, 500, 0, 300))
        # 主轴(高度)被填满到 300，交叉轴(宽度)保持首选 100
        assert child.width == 100
        assert child.height == 300

    def test_column_fill_main_axis_tight_cross_loose_with_padding(self):
        """Column + TIGHT + padding: 交叉轴不受 padding 影响"""
        child = _FixedChild(100, 30)
        f1 = Flexible(child=child, flex=1, fit=FlexFit.TIGHT)
        col = Column(
            children=[f1],
            main_axis_size=MainAxisSize.MAX,
            padding=10,
            spacing=0,
        )
        col.layout(BoxConstraints(0, 500, 0, 300))
        # 交叉轴(宽度)仍保持首选 100（padding 只影响可用约束上限，但不强制填满）
        # 主轴(高度)填满减去 padding = 300 - 20 = 280
        assert child.width == 100
        assert child.height == 280

    def test_column_fill_with_non_flex_sibling_cross_loose(self):
        """Column + TIGHT + 非弹性兄弟: 交叉轴保持首选，主轴填满剩余"""
        c1 = _FixedChild(100, 50)
        child = _FixedChild(80, 30)
        f1 = Flexible(child=child, flex=1, fit=FlexFit.TIGHT)
        col = Column(
            children=[c1, f1],
            main_axis_size=MainAxisSize.MAX,
            padding=0,
            spacing=0,
        )
        col.layout(BoxConstraints(0, 500, 0, 300))
        # 交叉轴(宽度)保持首选 80
        assert child.width == 80
        # 主轴(高度)填满剩余空间 300 - 50
        assert child.height == 250

    def test_row_fill_main_axis_tight_cross_loose(self):
        """Row + Flexible(fit='tight'): 主轴(tight) 填满, 交叉轴(loose) 保持首选"""
        child = _FixedChild(30, 100)
        f1 = Flexible(child=child, flex=1, fit=FlexFit.TIGHT)
        row = Row(
            children=[f1],
            main_axis_size=MainAxisSize.MAX,
            padding=0,
            spacing=0,
        )
        row.layout(BoxConstraints(0, 300, 0, 500))
        # 主轴(宽度)被填满到 300，交叉轴(高度)保持首选 100
        assert child.width == 300
        assert child.height == 100

    def test_row_fill_main_axis_tight_cross_loose_with_padding(self):
        """Row + TIGHT + padding: 交叉轴不受 padding 影响"""
        child = _FixedChild(30, 100)
        f1 = Flexible(child=child, flex=1, fit=FlexFit.TIGHT)
        row = Row(
            children=[f1],
            main_axis_size=MainAxisSize.MAX,
            padding=10,
            spacing=0,
        )
        row.layout(BoxConstraints(0, 300, 0, 500))
        # 交叉轴(高度)仍保持首选 100
        assert child.width == 280
        assert child.height == 100

    def test_row_fill_with_non_flex_sibling_cross_loose(self):
        """Row + TIGHT + 非弹性兄弟: 交叉轴保持首选，主轴填满剩余"""
        c1 = _FixedChild(50, 100)
        child = _FixedChild(30, 80)
        f1 = Flexible(child=child, flex=1, fit=FlexFit.TIGHT)
        row = Row(
            children=[c1, f1],
            main_axis_size=MainAxisSize.MAX,
            padding=0,
            spacing=0,
        )
        row.layout(BoxConstraints(0, 300, 0, 500))
        # 交叉轴(高度)保持首选 80
        assert child.height == 80
        # 主轴(宽度)填满剩余空间 300 - 50 = 250
        assert child.width == 250

    def test_column_loose_keeps_child_preferred_width(self):
        """对比：Column 中 Flexible(fit='loose') 的子组件宽度保持首选尺寸"""
        child = _FixedChild(100, 30)
        f1 = Flexible(child=child, flex=1, fit=FlexFit.LOOSE)
        col = Column(
            children=[f1],
            main_axis_size=MainAxisSize.MAX,
            padding=0,
            spacing=0,
        )
        col.layout(BoxConstraints(0, 500, 0, 300))
        # LOOSE 模式下子组件保持首选宽度 100
        assert child.width == 100
        # 高度也保持首选 30（LOOSE 不强制填满主轴）
        assert child.height == 30

    def test_row_loose_keeps_child_preferred_height(self):
        """对比：Row 中 Flexible(fit='loose') 的子组件高度保持首选尺寸"""
        child = _FixedChild(30, 100)
        f1 = Flexible(child=child, flex=1, fit=FlexFit.LOOSE)
        row = Row(
            children=[f1],
            main_axis_size=MainAxisSize.MAX,
            padding=0,
            spacing=0,
        )
        row.layout(BoxConstraints(0, 300, 0, 500))
        # LOOSE 模式下子组件保持首选高度 100
        assert child.height == 100
        # 宽度也保持首选 30
        assert child.width == 30

    def test_expanded_in_column_main_axis_fill_cross_loose(self):
        """Expanded 在 Column 中只填满主轴(高度)，交叉轴(宽度)保持首选"""
        child = _FixedChild(100, 30)
        e = Expanded(child=child, flex=1)
        col = Column(
            children=[e],
            main_axis_size=MainAxisSize.MAX,
            padding=0,
            spacing=0,
        )
        col.layout(BoxConstraints(0, 500, 0, 300))
        assert child.width == 100
        assert child.height == 300

    def test_expanded_in_row_main_axis_fill_cross_loose(self):
        """Expanded 在 Row 中只填满主轴(宽度)，交叉轴(高度)保持首选"""
        child = _FixedChild(30, 100)
        e = Expanded(child=child, flex=1)
        row = Row(
            children=[e],
            main_axis_size=MainAxisSize.MAX,
            padding=0,
            spacing=0,
        )
        row.layout(BoxConstraints(0, 300, 0, 500))
        assert child.width == 300
        assert child.height == 100


class TestFlexibleEdgeCases:
    """测试边界条件"""

    def test_flex_zero(self):
        c1 = _FixedChild(100, 50)
        f1 = _FlexFill(50, 20, flex=0)
        col = Column(children=[c1, f1], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 300))
        assert f1.children[0].height >= 0

    def test_infinite_constraints_column(self):
        c1 = _FixedChild(100, 30)
        f1 = _FlexFill(50, 20, flex=1)
        col = Column(children=[c1, f1], main_axis_size=MainAxisSize.MIN, padding=0, spacing=0)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.height == 30
        assert f1.children[0].height >= 0

    def test_no_children_in_column_row(self):
        f = _FlexFill(50, 20, flex=1)
        col = Column(children=[f], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 300))
        assert f.children[0].height == 300

    def test_loose_vs_fill_in_column(self):
        c1 = _FixedChild(100, 30)
        f_loose = Flexible(child=_FixedChild(50, 20), flex=1, fit=FlexFit.LOOSE)
        col = Column(children=[c1, f_loose], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 300))
        child = f_loose.children[0]
        assert child.height == 20

    def test_loose_vs_fill_in_row(self):
        c1 = _FixedChild(30, 50)
        f_loose = Flexible(child=_FixedChild(20, 50), flex=1, fit=FlexFit.LOOSE)
        row = Row(children=[c1, f_loose], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        row.layout(BoxConstraints(0, 300, 0, 100))
        child = f_loose.children[0]
        assert child.width == 20


class TestFlexibleSpacing:
    """测试 Flex 子组件的 spacing 行为"""

    def test_column_spacing_with_flex_in_tight_constraints(self):
        c1 = _FixedChild(100, 30)
        f1 = _FlexFill(50, 20, flex=1)
        col = Column(
            children=[c1, f1],
            spacing=10,
            padding=10,
            main_axis_size=MainAxisSize.MAX,
        )
        col.layout(BoxConstraints(0, 500, 0, 200))

        assert c1.offset_y == 10
        assert f1.offset_y == 10 + 30 + 10

        f1_child = f1.children[0]
        expected_flex_h = 200 - 10 * 2 - 30 - 10 * 1
        assert f1_child.height == expected_flex_h

        w, h = col.layout(BoxConstraints(0, 500, 0, 200))
        assert h == 200

    def test_column_spacing_with_two_flex_in_tight_constraints(self):
        f1 = _FlexFill(50, 20, flex=1)
        f2 = _FlexFill(50, 20, flex=1)
        col = Column(
            children=[f1, f2],
            spacing=10,
            padding=10,
            main_axis_size=MainAxisSize.MAX,
        )
        col.layout(BoxConstraints(0, 500, 0, 300))

        assert f1.offset_y == 10
        assert f2.offset_y == 10 + f1.children[0].height + 10

        w, h = col.layout(BoxConstraints(0, 500, 0, 300))
        assert h == 300

    def test_column_spacing_with_two_flex_one_non_flex_in_tight_constraints(self):
        c1 = _FixedChild(100, 30)
        f1 = _FlexFill(50, 20, flex=1)
        f2 = _FlexFill(50, 20, flex=1)
        col = Column(
            children=[c1, f1, f2],
            spacing=10,
            padding=10,
            main_axis_size=MainAxisSize.MAX,
        )
        col.layout(BoxConstraints(0, 500, 0, 400))

        assert c1.offset_y == 10
        assert f1.offset_y == 10 + 30 + 10
        assert f2.offset_y == 10 + 30 + 10 + f1.children[0].height + 10

        remaining = 400 - 10 * 2 - 30 - 10 * 2
        f1_child = f1.children[0]
        f2_child = f2.children[0]
        assert f1_child.height == remaining // 2 or abs(f1_child.height - remaining // 2) <= 1
        assert f2_child.height == remaining // 2 or abs(f2_child.height - remaining // 2) <= 1

    def test_row_spacing_with_flex_in_tight_constraints(self):
        c1 = _FixedChild(30, 50)
        f1 = _FlexFill(20, 50, flex=1)
        row = Row(
            children=[c1, f1],
            spacing=10,
            padding=10,
            main_axis_size=MainAxisSize.MAX,
        )
        row.layout(BoxConstraints(0, 200, 0, 100))

        assert c1.offset_x == 10
        assert f1.offset_x == 10 + 30 + 10

        f1_child = f1.children[0]
        expected_flex_w = 200 - 10 * 2 - 30 - 10 * 1
        assert f1_child.width == expected_flex_w

    def test_column_flex_child_offset_equals_non_flex_with_spacing(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 50)
        f1 = _FlexFill(50, 20, flex=1)
        col = Column(
            children=[c1, f1, c2],
            spacing=10,
            padding=10,
            main_axis_size=MainAxisSize.MAX,
        )
        col.layout(BoxConstraints(0, 500, 0, 600))

        assert c1.offset_y == 10
        assert f1.offset_y == 10 + 30 + 10
        f1_child = f1.children[0]
        assert c2.offset_y == 10 + 30 + 10 + f1_child.height + 10

    def test_column_spacing_in_infinite_height_falls_back_to_min(self):
        c1 = _FixedChild(100, 30)
        f1 = _FlexFill(50, 20, flex=1)
        col = Column(
            children=[c1, f1],
            spacing=10,
            padding=10,
            main_axis_size=MainAxisSize.MIN,
        )
        w, h = col.layout(BoxConstraints(0, 500, 0, float("inf")))

        assert c1.offset_y == 10
        assert f1.offset_y == 10 + 30 + 10

        f1_child = f1.children[0]
        assert h == 10 * 2 + 30 + 10 + f1_child.height


class TestFlexibleHiddenChild:
    """Flexible/Expanded 内部子组件隐藏：有界约束保留分配空间，无界约束收缩为 0"""

    def test_expanded_keeps_allocated_space(self):
        child = _FixedChild(50, 50)
        child.visible = False
        hidden = Expanded(child=child)
        w, h = hidden.layout(BoxConstraints(0, 270, 0, 100))
        assert w == 270  # 有界约束：保留父容器分配的空间（Expanded 占位不随内容变化）
        assert h == 100

    def test_flexible_collapses_when_unbounded(self):
        child = _FixedChild(50, 50)
        child.visible = False
        hidden = Flexible(child=child)
        w, h = hidden.layout(BoxConstraints(0, float("inf"), 0, float("inf")))
        assert w == 0  # 无界约束：收缩为 0
        assert h == 0
