"""
测试尺寸计算优先级（Flutter 约束驱动模型）

核心原则：
- set_bounds_internal 直接使用父组件给定的值，子组件不做任何修改
- 子组件的尺寸需求通过 get_preferred_size() 返回给父组件
- 父组件通过约束系统（layout）决定子组件的实际尺寸
- 父组件将 layout 返回的尺寸传给 set_bounds_internal

验证：
1. set_bounds_internal 直接使用父组件给定的值
2. 用户设定的 width/height 通过 get_preferred_size → layout 生效
3. 约束系统正确限制子组件尺寸
4. SizedBox 可以强制约束子组件尺寸
5. 完整布局流程：get_preferred_size → layout → set_bounds_internal
"""

from lyncui.theme import theme_manager
from lyncui.ui import (
    BoxConstraints,
    Button,
    Center,
    Column,
    Component,
    Container,
    Divider,
    DividerOrientation,
    MainAxisSize,
    Row,
    SizedBox,
    Tag,
    Text,
)
from lyncui.ui.enums import ContainerAlignment


class _FixedChild(Component):
    """固定首选尺寸组件，layout 中在约束范围内使用首选尺寸"""

    def __init__(self, pref_width=100, pref_height=50):
        super().__init__()
        self._pref_w = pref_width
        self._pref_h = pref_height

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints):
        w = max(constraints.min_width, min(self._pref_w, constraints.max_width))
        h = max(constraints.min_height, min(self._pref_h, constraints.max_height))
        self.width = w
        self.height = h
        return (w, h)


class _FlexibleChild(Component):
    """弹性首选尺寸组件，layout 中在约束范围内使用首选尺寸"""

    def __init__(self, pref_width=100, pref_height=50):
        super().__init__()
        self._pref_w = pref_width
        self._pref_h = pref_height

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints):
        w = max(constraints.min_width, min(self._pref_w, constraints.max_width))
        h = max(constraints.min_height, min(self._pref_h, constraints.max_height))
        self.width = w
        self.height = h
        return (w, h)


class TestSetBoundsInternalNoOverride:
    """测试 set_bounds_internal 直接使用父组件给定的值，不做任何修改"""

    def test_set_bounds_uses_given_width(self):
        c = _FixedChild(pref_width=100, pref_height=50)
        c.set_bounds_internal(0, 0, 60, 30)
        assert c.width == 60
        assert c.height == 30

    def test_set_bounds_uses_given_offset(self):
        c = _FixedChild(pref_width=100, pref_height=50)
        c.set_bounds_internal(30, 40, 100, 50)
        assert c.offset_x == 30
        assert c.offset_y == 40

    def test_set_bounds_does_not_modify_size(self):
        c = _FixedChild(pref_width=100, pref_height=50)
        c.set_bounds_internal(0, 0, 200, 150)
        assert c.width == 200
        assert c.height == 150

    def test_set_bounds_with_zero_size(self):
        c = _FixedChild(pref_width=100, pref_height=50)
        c.set_bounds_internal(0, 0, 0, 0)
        assert c.width == 0
        assert c.height == 0


class TestLayoutDeterminesSize:
    """测试子组件尺寸在 layout 阶段确定，set_bounds_internal 只接受结果"""

    def test_layout_uses_pref_within_constraints(self):
        c = _FixedChild(pref_width=100, pref_height=50)
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 100
        assert h == 50

    def test_layout_clamps_to_max_constraint(self):
        c = _FixedChild(pref_width=100, pref_height=50)
        w, h = c.layout(BoxConstraints(0, 60, 0, 30))
        assert w == 60
        assert h == 30

    def test_layout_clamps_to_min_constraint(self):
        c = _FixedChild(pref_width=100, pref_height=50)
        w, h = c.layout(BoxConstraints(200, 500, 100, 500))
        assert w == 200
        assert h == 100

    def test_layout_with_tight_constraints(self):
        c = _FixedChild(pref_width=100, pref_height=50)
        w, h = c.layout(BoxConstraints.tight(80, 40))
        assert w == 80
        assert h == 40


class TestUserSpecifiedDimensions:
    """测试通过 SizedBox 设定 width/height 生效"""

    def test_button_default_height(self):
        btn = Button(text="OK")
        pref_w, pref_h = btn.get_preferred_size()
        assert pref_h == theme_manager.current_theme.height_default

    def test_button_custom_height_via_sizedbox(self):
        btn = SizedBox(height=60, child=Button(text="OK"))
        pref_w, pref_h = btn.get_preferred_size()
        assert pref_h == 60

    def test_button_custom_height_in_layout(self):
        btn = SizedBox(height=60, child=Button(text="OK"))
        btn.layout(BoxConstraints(0, 500, 0, 500))
        assert btn.height == 60

    def test_button_custom_height_respects_max_constraint(self):
        btn = SizedBox(height=60, child=Button(text="OK"))
        btn.layout(BoxConstraints(0, 500, 0, 40))
        assert btn.height == 40

    def test_button_custom_height_respects_min_constraint(self):
        btn = SizedBox(height=60, child=Button(text="OK"))
        btn.layout(BoxConstraints(0, 500, 80, 500))
        assert btn.height == 80

    def test_tag_default_height(self):
        tag = Tag(text="label")
        pref_w, pref_h = tag.get_preferred_size()
        assert pref_h == 22

    def test_tag_custom_height_via_sizedbox(self):
        tag = SizedBox(height=40, child=Tag(text="label"))
        pref_w, pref_h = tag.get_preferred_size()
        assert pref_h == 40

    def test_tag_custom_height_in_layout(self):
        tag = SizedBox(height=40, child=Tag(text="label"))
        tag.layout(BoxConstraints(0, 500, 0, 500))
        assert tag.height == 40


class TestDividerLayout:
    """测试 Divider 通过 layout 确定尺寸"""

    def test_horizontal_divider_layout(self):
        div = Divider()
        w, h = div.layout(BoxConstraints(0, 500, 0, 500))
        pref_w, pref_h = div.get_preferred_size()
        assert h == pref_h

    def test_vertical_divider_layout(self):
        div = Divider(orientation=DividerOrientation.VERTICAL)
        w, h = div.layout(BoxConstraints(0, 500, 0, 500))
        pref_w, pref_h = div.get_preferred_size()
        assert w == pref_w

    def test_horizontal_divider_in_row(self):
        div = Divider()
        row = Row(children=[div], padding=0)
        row.layout(BoxConstraints(0, 500, 0, 500))
        row.set_bounds_internal(0, 0, row.width, row.height)
        row.update_absolute_position()
        pref_w, pref_h = div.get_preferred_size()
        assert div.height == pref_h

    def test_vertical_divider_in_row(self):
        div = Divider(orientation=DividerOrientation.VERTICAL)
        row = Row(children=[Text(text="左"), div, Text(text="右")], spacing=4, padding=0)
        result_w, result_h = row.layout(BoxConstraints(0, 500, 0, 500))
        row.set_bounds_internal(0, 0, result_w, result_h)
        row.update_absolute_position()
        assert div.height == result_h


class TestSizedBoxConstrainsChild:
    """测试 SizedBox 通过约束系统限制子组件尺寸"""

    def test_sized_box_constrains_child(self):
        c = _FixedChild(pref_width=200, pref_height=100)
        sb = SizedBox(width=150, height=60, child=c)
        sb.layout(BoxConstraints(0, 500, 0, 500))
        sb.set_bounds_internal(0, 0, 150, 60)
        sb.update_absolute_position()

        assert c.width == 150
        assert c.height == 60

    def test_sized_box_larger_than_pref(self):
        c = _FixedChild(pref_width=100, pref_height=50)
        sb = SizedBox(width=200, height=150, child=c)
        sb.layout(BoxConstraints(0, 500, 0, 500))
        sb.set_bounds_internal(0, 0, sb.width, sb.height)

        assert c.width == 200
        assert c.height == 150

    def test_sized_box_smaller_than_pref(self):
        c = _FixedChild(pref_width=100, pref_height=50)
        sb = SizedBox(width=50, height=20, child=c)
        sb.layout(BoxConstraints(0, 500, 0, 500))
        sb.set_bounds_internal(0, 0, 50, 20)

        assert c.width == 50
        assert c.height == 20

    def test_sized_box_with_flexible_child(self):
        c = _FlexibleChild(pref_width=100, pref_height=50)
        sb = SizedBox(width=200, height=100, child=c)
        sb.layout(BoxConstraints(0, 500, 0, 500))
        sb.set_bounds_internal(0, 0, sb.width, sb.height)

        assert c.width == 200
        assert c.height == 100


class TestLayoutSizeDecisionFlow:
    """测试完整的尺寸决策流程：get_preferred_size → layout → set_bounds_internal"""

    def test_full_flow_with_sizedbox(self):
        btn = SizedBox(height=80, child=Button(text="OK"))
        pref_w, pref_h = btn.get_preferred_size()
        assert pref_h == 80

        w, h = btn.layout(BoxConstraints(0, 300, 0, 300))
        assert h == 80

        btn.set_bounds_internal(10, 20, w, h)
        assert btn.height == 80
        assert btn.offset_x == 10
        assert btn.offset_y == 20

    def test_full_flow_with_constraint_clamp(self):
        btn = SizedBox(height=80, child=Button(text="OK"))
        w, h = btn.layout(BoxConstraints(0, 300, 0, 50))
        assert h == 50

        btn.set_bounds_internal(0, 0, w, h)
        assert btn.height == 50

    def test_full_flow_in_column(self):
        btn = SizedBox(height=80, child=Button(text="OK"))
        col = Column(children=[btn], padding=0, spacing=0)
        col.layout(BoxConstraints(0, 300, 0, 300))
        col.set_bounds_internal(0, 0, col.width, col.height)
        col.update_absolute_position()

        assert btn.height == 80

    def test_full_flow_in_row(self):
        btn = SizedBox(height=80, child=Button(text="OK"))
        row = Row(children=[btn], padding=0)
        row.layout(BoxConstraints(0, 300, 0, 300))
        row.set_bounds_internal(0, 0, row.width, row.height)
        row.update_absolute_position()

        assert btn.height == 80

    def test_full_flow_fixed_child_in_column(self):
        c = _FixedChild(pref_width=100, pref_height=50)
        col = Column(children=[c], padding=0, spacing=0)
        col.layout(BoxConstraints(0, 300, 0, 300))
        col.set_bounds_internal(0, 0, col.width, col.height)
        col.update_absolute_position()

        assert c.width == 100
        assert c.height == 50

    def test_full_flow_flexible_child_in_column(self):
        c = _FlexibleChild(pref_width=100, pref_height=50)
        col = Column(children=[c], padding=0, spacing=0)
        result_w, result_h = col.layout(BoxConstraints(0, 300, 0, 300))
        col.set_bounds_internal(0, 0, result_w, result_h)
        col.update_absolute_position()

        assert c.height == 50


class TestFixedSizeVsFlexibleSize:
    """测试固定尺寸组件和弹性尺寸组件在相同父容器中的行为差异"""

    def test_fixed_size_does_not_expand(self):
        c = _FixedChild(pref_width=100, pref_height=50)
        container = Container(padding=0, child=c, alignment=ContainerAlignment.CENTER)
        container.layout(BoxConstraints(0, 500, 0, 500))
        container.set_bounds_internal(0, 0, 500, 500)
        container.update_absolute_position()

        assert c.width == 100
        assert c.height == 50

    def test_flexible_size_expands_to_parent(self):
        c = _FlexibleChild(pref_width=100, pref_height=50)
        container = Container(padding=0, child=c)
        container.layout(BoxConstraints(0, 500, 0, 500))
        container.set_bounds_internal(0, 0, container.width, container.height)
        container.update_absolute_position()

        assert c.width >= 100
        assert c.height >= 50

    def test_fixed_size_in_row_with_extra_space(self):
        c1 = _FixedChild(pref_width=100, pref_height=50)
        c2 = _FixedChild(pref_width=80, pref_height=40)
        row = Row(children=[c1, c2], padding=0, spacing=0)
        row.layout(BoxConstraints(0, 500, 0, 500))
        row.set_bounds_internal(0, 0, row.width, row.height)
        row.update_absolute_position()

        assert c1.width == 100
        assert c2.width == 80


class TestConstraintDrivenLayoutPrinciple:
    """测试 Flutter 约束驱动布局核心原则：Constraints go down, Sizes go up, Parent sets position"""

    def test_constraints_go_down(self):
        c = _FixedChild(pref_width=100, pref_height=50)
        sb = SizedBox(width=80, height=40, child=c)
        sb.layout(BoxConstraints(0, 500, 0, 500))

        assert c.width <= 80
        assert c.height <= 40

    def test_sizes_go_up(self):
        c = _FixedChild(pref_width=100, pref_height=50)
        col = Column(children=[c], padding=0, spacing=0, main_axis_size=MainAxisSize.MIN)
        result_w, result_h = col.layout(BoxConstraints(0, 500, 0, 500))

        assert result_h == 50

    def test_parent_sets_position(self):
        c = _FixedChild(pref_width=100, pref_height=50)
        center = Center(child=c)
        center.layout(BoxConstraints(0, 300, 0, 200))
        center.set_bounds_internal(0, 0, 300, 200)
        center.update_absolute_position()

        assert c.offset_x == (300 - 100) // 2
        assert c.offset_y == (200 - 50) // 2

    def test_child_cannot_exceed_parent_constraints(self):
        c = _FixedChild(pref_width=200, pref_height=100)
        sb = SizedBox(width=80, height=40, child=c)
        sb.layout(BoxConstraints(0, 500, 0, 500))

        assert c.width <= 80
        assert c.height <= 40

    def test_set_bounds_internal_accepts_parent_decision(self):
        c = _FixedChild(pref_width=100, pref_height=50)
        c.layout(BoxConstraints(0, 200, 0, 200))
        c.set_bounds_internal(10, 20, 60, 30)

        assert c.offset_x == 10
        assert c.offset_y == 20
        assert c.width == 60
        assert c.height == 30
