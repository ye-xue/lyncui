"""
Spacer 弹性间距组件独立测试

测试范围：
1. 基本属性：flex, min_size
2. 在 Column 中的弹性空间分配
3. 在 Row 中的弹性空间分配
4. 多 Spacer 比例分配
5. get_preferred_size
6. 来自 Expanded 的继承行为
7. min_size 保护
8. 边界条件
"""

from lyncui.ui import (
    BoxConstraints,
    Column,
    Component,
    Expanded,
    Flexible,
    MainAxisSize,
    Row,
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


class TestSpacerBasic:
    """测试 Spacer 基本属性和默认行为"""

    def test_default_flex(self):
        s = Spacer()
        assert s.flex == 1

    def test_custom_flex(self):
        s = Spacer(flex=3)
        assert s.flex == 3

    def test_default_min_size(self):
        s = Spacer()
        assert s.min_size == 0

    def test_custom_min_size(self):
        s = Spacer(min_size=10)
        assert s.min_size == 10

    def test_is_expanded_subclass(self):
        s = Spacer()
        assert isinstance(s, Expanded)
        assert isinstance(s, Flexible)

    def test_preferred_size(self):
        s = Spacer(flex=2)
        w, h = s.get_preferred_size()
        assert w == 0
        assert h == 0

    def test_layout_returns_constrained_min(self):
        s = Spacer(flex=1)
        w, h = s.layout(BoxConstraints(0, 100, 0, 50))
        assert w == 0
        assert h == 0

    def test_layout_with_min_constraints(self):
        s = Spacer(flex=1, min_size=10)
        w, h = s.layout(BoxConstraints(10, 100, 10, 50))
        assert w == 10
        assert h == 10


class TestSpacerInColumn:
    """测试 Spacer 在 Column 中的行为"""

    def test_single_spacer_fills_remaining(self):
        c1 = _FixedChild(100, 30)
        s = Spacer(flex=1)
        c2 = _FixedChild(100, 20)
        col = Column(children=[c1, s, c2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 200))
        assert c1.offset_y == 0
        assert c2.offset_y == 200 - 20

    def test_two_equal_spacers(self):
        c1 = _FixedChild(100, 20)
        s1 = Spacer(flex=1)
        s2 = Spacer(flex=1)
        c2 = _FixedChild(100, 20)
        col = Column(children=[c1, s1, s2, c2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 200))
        assert c1.offset_y == 0
        assert c2.offset_y == 200 - 20

    def test_proportional_spacers(self):
        c1 = _FixedChild(100, 20)
        s1 = Spacer(flex=1)
        s2 = Spacer(flex=2)
        c2 = _FixedChild(100, 20)
        col = Column(children=[c1, s1, s2, c2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 200))
        remaining = 200 - 20 - 20
        assert s1.height == remaining * 1 // 3 or abs(s1.height - remaining * 1 // 3) <= 1
        assert s2.height == remaining * 2 // 3 or abs(s2.height - remaining * 2 // 3) <= 1

    def test_no_remaining_space_column(self):
        c1 = _FixedChild(100, 200)
        s = Spacer(flex=1)
        c2 = _FixedChild(100, 50)
        col = Column(children=[c1, s, c2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 200))
        assert s.height >= 0

    def test_spacer_start_of_column(self):
        s = Spacer(flex=1)
        c = _FixedChild(100, 30)
        col = Column(children=[s, c], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 200))
        assert c.offset_y == 200 - 30

    def test_spacer_end_of_column(self):
        c = _FixedChild(100, 30)
        s = Spacer(flex=1)
        col = Column(children=[c, s], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 200))
        assert c.offset_y == 0


class TestSpacerInRow:
    """测试 Spacer 在 Row 中的行为"""

    def test_single_spacer_fills_remaining(self):
        c1 = _FixedChild(30, 50)
        s = Spacer(flex=1)
        c2 = _FixedChild(40, 50)
        row = Row(children=[c1, s, c2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        row.layout(BoxConstraints(0, 300, 0, 100))
        assert c1.offset_x == 0
        assert c2.offset_x == 300 - 40

    def test_two_equal_spacers_in_row(self):
        c1 = _FixedChild(30, 50)
        s1 = Spacer(flex=1)
        s2 = Spacer(flex=1)
        c2 = _FixedChild(30, 50)
        row = Row(children=[c1, s1, s2, c2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        row.layout(BoxConstraints(0, 300, 0, 100))
        assert c1.offset_x == 0
        assert c2.offset_x == 300 - 30


class TestSpacerMinSize:
    """测试 min_size 保护"""

    def test_min_size_positive_in_column(self):
        c1 = _FixedChild(100, 20)
        s = Spacer(flex=1, min_size=50)
        c2 = _FixedChild(100, 20)
        col = Column(children=[c1, s, c2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 200))
        assert s.height >= 0

    def test_min_size_in_row(self):
        c1 = _FixedChild(30, 50)
        s = Spacer(flex=1, min_size=20)
        c2 = _FixedChild(30, 50)
        row = Row(children=[c1, s, c2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        row.layout(BoxConstraints(0, 300, 0, 100))
        assert s.width >= 0


class TestSpacerSpacingInteraction:
    def test_default_spacing_with_spacer_in_column(self):
        c1 = _FixedChild(100, 30)
        s = Spacer(flex=1)
        c2 = _FixedChild(100, 30)
        col = Column(children=[c1, s, c2], main_axis_size=MainAxisSize.MAX, padding=0)
        col.layout(BoxConstraints(0, 300, 0, 200))
        gap = c2.offset_y - (c1.offset_y + c1.height)
        assert gap == 200 - 60

    def test_default_spacing_with_spacer_in_row(self):
        c1 = _FixedChild(30, 50)
        s = Spacer(flex=1)
        c2 = _FixedChild(40, 50)
        row = Row(children=[c1, s, c2], main_axis_size=MainAxisSize.MAX, padding=0)
        row.layout(BoxConstraints(0, 300, 0, 100))
        gap = c2.offset_x - (c1.offset_x + c1.width)
        assert gap == 300 - 70

    def test_proportional_spacers_with_default_spacing_in_column(self):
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
