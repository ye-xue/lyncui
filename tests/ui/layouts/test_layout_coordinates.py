"""
测试布局坐标计算：offset_x/offset_y（相对坐标）和 x/y（绝对坐标）

验证：
1. set_bounds_internal 正确设置 offset_x/offset_y 和 x/y
2. update_absolute_position 正确递归计算绝对坐标
3. 嵌套组件的绝对坐标正确累加
4. 滚动容器将 scroll_offset 烤进子组件的 offset_y，update_absolute_position
   通过 parent.x + offset_x 直接得到正确的绝对坐标
5. 各布局组件（Column, Row, Stack, Center, Padding, Align, SizedBox, Container, Wrap, GridView）
   正确设置子组件的 offset_x/offset_y
"""

from lyncui.ui import (
    Align,
    BoxConstraints,
    Center,
    Column,
    Component,
    Container,
    ContainerAlignment,
    CrossAxisAlignment,
    ListView,
    Padding,
    Positioned,
    Row,
    ScrollDirection,
    SizedBox,
    Stack,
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


class TestSetBoundsInternal:
    def test_root_component(self):
        c = _FixedChild(100, 50)
        c.layout(BoxConstraints(0, 500, 0, 500))
        c.set_bounds_internal(10, 20, 100, 50)
        # x/y 为惰性缓存：由 update_absolute_position 从 offset 链计算
        c.update_absolute_position()
        assert c.offset_x == 10
        assert c.offset_y == 20
        assert c.x == 10
        assert c.y == 20

    def test_child_component(self):
        parent = _FixedChild(200, 100)
        parent.layout(BoxConstraints(0, 500, 0, 500))
        parent.set_bounds_internal(50, 30, 200, 100)

        child = _FixedChild(80, 40)
        parent.add_child(child)
        child.layout(BoxConstraints(0, 200, 0, 100))
        child.set_bounds_internal(10, 20, 80, 40)

        parent.update_absolute_position()

        assert child.offset_x == 10
        assert child.offset_y == 20
        assert child.x == 50 + 10
        assert child.y == 30 + 20


class TestUpdateAbsolutePosition:
    def test_single_level(self):
        parent = _FixedChild(200, 100)
        parent.set_bounds_internal(100, 50, 200, 100)

        child = _FixedChild(80, 40)
        parent.add_child(child)
        child.set_bounds_internal(10, 20, 80, 40)

        parent.update_absolute_position()

        assert parent.x == 100
        assert parent.y == 50
        assert child.x == 100 + 10
        assert child.y == 50 + 20

    def test_nested_three_levels(self):
        root = _FixedChild(400, 300)
        root.set_bounds_internal(10, 20, 400, 300)

        mid = _FixedChild(200, 150)
        root.add_child(mid)
        mid.set_bounds_internal(30, 40, 200, 150)

        leaf = _FixedChild(80, 40)
        mid.add_child(leaf)
        leaf.set_bounds_internal(5, 10, 80, 40)

        root.update_absolute_position()

        assert root.x == 10
        assert root.y == 20
        assert mid.x == 10 + 30
        assert mid.y == 20 + 40
        assert leaf.x == 10 + 30 + 5
        assert leaf.y == 20 + 40 + 10

    def test_offset_xy_unchanged_after_update(self):
        root = _FixedChild(400, 300)
        root.set_bounds_internal(10, 20, 400, 300)

        child = _FixedChild(80, 40)
        root.add_child(child)
        child.set_bounds_internal(30, 40, 80, 40)

        root.update_absolute_position()

        assert child.offset_x == 30
        assert child.offset_y == 40
        assert child.x == 10 + 30
        assert child.y == 20 + 40


class TestColumnCoordinates:
    def test_single_child_offset(self):
        c = _FixedChild(100, 50)
        col = Column(children=[c], padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 500))
        col.set_bounds_internal(0, 0, col.width, col.height)
        col.update_absolute_position()

        assert c.offset_x == 0
        assert c.offset_y == 0

    def test_multiple_children_offsets(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(80, 40)
        col = Column(children=[c1, c2], spacing=10, padding=0)
        col.layout(BoxConstraints(0, 500, 0, 500))
        col.set_bounds_internal(0, 0, col.width, col.height)
        col.update_absolute_position()

        assert c1.offset_y == 0
        assert c2.offset_y == 30 + 10

    def test_absolute_coordinates_with_offset(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(80, 40)
        col = Column(children=[c1, c2], spacing=10, padding=0, cross_axis_align=CrossAxisAlignment.START)
        col.layout(BoxConstraints(0, 500, 0, 500))
        col.set_bounds_internal(100, 50, col.width, col.height)
        col.update_absolute_position()

        assert c1.x == 100 + 0
        assert c1.y == 50 + 0
        assert c2.x == 100 + 0
        assert c2.y == 50 + 30 + 10

    def test_padding_affects_offset(self):
        c = _FixedChild(50, 30)
        col = Column(children=[c], padding=20, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 500))
        col.set_bounds_internal(0, 0, col.width, col.height)
        col.update_absolute_position()

        assert c.offset_x == 20
        assert c.offset_y == 20


class TestRowCoordinates:
    def test_multiple_children_offsets(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(80, 40)
        row = Row(children=[c1, c2], spacing=10, padding=0)
        row.layout(BoxConstraints(0, 500, 0, 500))
        row.set_bounds_internal(0, 0, row.width, row.height)
        row.update_absolute_position()

        assert c1.offset_x == 0
        assert c2.offset_x == 100 + 10

    def test_absolute_coordinates_with_offset(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(80, 40)
        row = Row(children=[c1, c2], spacing=10, padding=0)
        row.layout(BoxConstraints(0, 500, 0, 500))
        row.set_bounds_internal(200, 100, row.width, row.height)
        row.update_absolute_position()

        assert c1.x == 200 + 0
        assert c2.x == 200 + 100 + 10


class TestStackCoordinates:
    def test_positioned_child_offset(self):
        c1 = _FixedChild(50, 30)
        inner = _FixedChild(40, 25)
        c2 = Positioned(left=10, top=20, child=inner)
        stack = Stack(children=[c1, c2])
        stack.layout(BoxConstraints(0, 300, 0, 300))
        stack.set_bounds_internal(0, 0, stack.width, stack.height)
        stack.update_absolute_position()

        assert c2.offset_x == 10
        assert c2.offset_y == 20
        assert inner.offset_x == 0
        assert inner.offset_y == 0

    def test_positioned_absolute_coordinates(self):
        c1 = _FixedChild(50, 30)
        inner = _FixedChild(40, 25)
        c2 = Positioned(left=10, top=20, child=inner)
        stack = Stack(children=[c1, c2])
        stack.layout(BoxConstraints(0, 300, 0, 300))
        stack.set_bounds_internal(100, 200, stack.width, stack.height)
        stack.update_absolute_position()

        assert c2.x == 100 + 10
        assert c2.y == 200 + 20
        assert inner.x == 100 + 10 + 0
        assert inner.y == 200 + 20 + 0


class TestCenterCoordinates:
    def test_center_child_offset(self):
        c = _FixedChild(100, 50)
        center = Center(child=c)
        center.layout(BoxConstraints(0, 300, 0, 200))
        center.set_bounds_internal(0, 0, 300, 200)
        center.update_absolute_position()

        assert c.offset_x == (300 - 100) // 2
        assert c.offset_y == (200 - 50) // 2

    def test_center_absolute_coordinates(self):
        c = _FixedChild(100, 50)
        center = Center(child=c)
        center.layout(BoxConstraints(0, 300, 0, 200))
        center.set_bounds_internal(50, 30, 300, 200)
        center.update_absolute_position()

        assert c.x == 50 + (300 - 100) // 2
        assert c.y == 30 + (200 - 50) // 2


class TestPaddingCoordinates:
    def test_padding_child_offset(self):
        c = _FixedChild(100, 50)
        p = Padding(padding=20, child=c)
        p.layout(BoxConstraints(0, 500, 0, 500))
        p.set_bounds_internal(0, 0, p.width, p.height)
        p.update_absolute_position()

        assert c.offset_x == 20
        assert c.offset_y == 20

    def test_padding_absolute_coordinates(self):
        c = _FixedChild(100, 50)
        p = Padding(padding=20, child=c)
        p.layout(BoxConstraints(0, 500, 0, 500))
        p.set_bounds_internal(100, 50, p.width, p.height)
        p.update_absolute_position()

        assert c.x == 100 + 20
        assert c.y == 50 + 20


class TestAlignCoordinates:
    def test_align_top_left(self):
        c = _FixedChild(100, 50)
        align = Align(alignment=ContainerAlignment.TOP_LEFT, child=c)
        align.layout(BoxConstraints(0, 300, 0, 200))
        align.set_bounds_internal(0, 0, 300, 200)
        align.update_absolute_position()

        assert c.offset_x == 0
        assert c.offset_y == 0

    def test_align_center(self):
        c = _FixedChild(100, 50)
        align = Align(alignment=ContainerAlignment.CENTER, child=c)
        align.layout(BoxConstraints(0, 300, 0, 200))
        align.set_bounds_internal(0, 0, 300, 200)
        align.update_absolute_position()

        assert c.offset_x == (300 - 100) // 2
        assert c.offset_y == (200 - 50) // 2

    def test_align_bottom_right_absolute(self):
        c = _FixedChild(100, 50)
        align = Align(alignment=ContainerAlignment.BOTTOM_RIGHT, child=c)
        align.layout(BoxConstraints(0, 300, 0, 200))
        align.set_bounds_internal(10, 20, 300, 200)
        align.update_absolute_position()

        assert c.x == 10 + 300 - 100
        assert c.y == 20 + 200 - 50


class TestSizedBoxCoordinates:
    def test_sized_box_child_offset(self):
        c = _FixedChild(100, 50)
        sb = SizedBox(width=200, height=100, child=c)
        sb.layout(BoxConstraints(0, 500, 0, 500))
        sb.set_bounds_internal(0, 0, 200, 100)
        sb.update_absolute_position()

        assert c.offset_x == 0
        assert c.offset_y == 0
        assert c.x == 0
        assert c.y == 0


class TestContainerCoordinates:
    def test_container_with_margin_padding(self):
        c = _FixedChild(100, 50)
        container = Container(
            margin=10,
            padding=20,
            child=c,
        )
        container.layout(BoxConstraints(0, 500, 0, 500))
        container.set_bounds_internal(0, 0, container.width, container.height)
        container.update_absolute_position()

        assert c.offset_x == 30
        assert c.offset_y == 30

    def test_container_absolute_with_position(self):
        c = _FixedChild(100, 50)
        container = Container(
            margin=10,
            padding=20,
            child=c,
        )
        container.layout(BoxConstraints(0, 500, 0, 500))
        container.set_bounds_internal(50, 30, container.width, container.height)
        container.update_absolute_position()

        assert c.x == 50 + 30
        assert c.y == 30 + 30


class TestNestedCoordinates:
    def test_column_in_row(self):
        c1 = _FixedChild(50, 30)
        c2 = _FixedChild(30, 20)
        col = Column(children=[c1, c2], spacing=5, padding=0)
        row = Row(children=[col], padding=0)
        row.layout(BoxConstraints(0, 500, 0, 500))
        row.set_bounds_internal(100, 50, row.width, row.height)
        row.update_absolute_position()

        assert col.offset_x == 0
        assert c1.offset_x == 0
        assert c1.x == 100
        assert c2.offset_y == 30 + 5
        assert c2.y == 50 + 30 + 5

    def test_padding_in_center(self):
        c = _FixedChild(100, 50)
        p = Padding(padding=10, child=c)
        center = Center(child=p)
        center.layout(BoxConstraints(0, 300, 0, 200))
        center.set_bounds_internal(0, 0, 300, 200)
        center.update_absolute_position()

        assert c.offset_x == 10
        assert c.offset_y == 10
        inner_w = 100 + 20
        inner_h = 50 + 20
        assert p.offset_x == (300 - inner_w) // 2
        assert p.offset_y == (200 - inner_h) // 2
        assert c.x == p.offset_x + 10
        assert c.y == p.offset_y + 10

    def test_deep_nesting(self):
        leaf = _FixedChild(20, 10)
        p1 = Padding(padding=5, child=leaf)
        c1 = Center(child=p1)
        p2 = Padding(padding=10, child=c1)
        col = Column(children=[p2], padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 500))
        col.set_bounds_internal(0, 0, col.width, col.height)
        col.update_absolute_position()

        assert p2.offset_x == 0
        assert c1.offset_x == 10
        assert leaf.offset_x == 5
        assert leaf.x > 0
        assert leaf.y > 0


class TestListViewScrollCoordinates:
    def test_scroll_offset_affects_absolute_y(self):
        c1 = _FixedChild(100, 80)
        c2 = _FixedChild(100, 80)
        c3 = _FixedChild(100, 80)
        lv = ListView(
            children=[c1, c2, c3],
            scroll_direction=ScrollDirection.VERTICAL,
        )
        lv.layout(BoxConstraints(0, 200, 0, 100))
        lv.set_bounds_internal(50, 30, 200, 100)
        lv.scroll_offset = 0
        lv.update_absolute_position()

        assert c1.offset_y == 0
        assert c2.offset_y == 80
        assert c1.x == 50
        assert c1.y == 30
        assert c2.y == 30 + 80

    def test_scroll_offset_embedded_in_offset_y(self):
        c1 = _FixedChild(100, 80)
        c2 = _FixedChild(100, 80)
        lv = ListView(
            children=[c1, c2],
            scroll_direction=ScrollDirection.VERTICAL,
        )
        lv.layout(BoxConstraints(0, 200, 0, 100))
        lv.set_bounds_internal(50, 30, 200, 100)
        lv.scroll_offset = 20
        lv.layout(BoxConstraints(0, 200, 0, 100))
        lv.set_bounds_internal(50, 30, 200, 100)
        lv.update_absolute_position()

        assert c1.offset_y == -20
        assert c2.offset_y == 80 - 20


class TestHitTest:
    def test_hit_test_with_absolute_coordinates(self):
        c = _FixedChild(100, 50)
        c.set_bounds_internal(200, 100, 100, 50)
        c.update_absolute_position()

        assert c.hit_test(200, 100)
        assert c.hit_test(299, 149)
        assert not c.hit_test(199, 100)
        assert not c.hit_test(300, 100)

    def test_hit_test_nested(self):
        parent = _FixedChild(200, 100)
        parent.set_bounds_internal(50, 30, 200, 100)

        child = _FixedChild(80, 40)
        child.parent = parent
        child.set_bounds_internal(10, 20, 80, 40)

        parent.update_absolute_position()

        assert child.hit_test(50 + 10, 30 + 20)
        assert child.hit_test(50 + 10 + 79, 30 + 20 + 39)
        assert not child.hit_test(50 + 10 - 1, 30 + 20)
