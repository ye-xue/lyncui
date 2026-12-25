"""
测试布局组件：Column, Row, Stack, Positioned, Container, Center,
Flexible, Expanded, Wrap, SizedBox, Spacer, ListView
"""

from lyncui.ui import (
    BoxConstraints,
    Center,
    Column,
    Component,
    Container,
    ContainerAlignment,
    CrossAxisAlignment,
    Expanded,
    FlexFit,
    Flexible,
    ListView,
    MainAxisAlignment,
    MainAxisSize,
    Positioned,
    Row,
    ScrollDirection,
    SizedBox,
    Spacer,
    Stack,
    StackAlignment,
    StackFit,
    Wrap,
    WrapAlignment,
    WrapCrossAlignment,
)


class _FixedChild(Component):
    """固定尺寸的测试子组件"""

    def __init__(self, width=50, height=30, name=""):
        super().__init__()
        self._pref_w = width
        self._pref_h = height
        self.name = name
        self.layout_called = False

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints):
        self.layout_called = True
        w = max(constraints.min_width, min(self._pref_w, constraints.max_width))
        h = max(constraints.min_height, min(self._pref_h, constraints.max_height))
        self.width = w
        self.height = h
        return (w, h)


class _SizedFlex(Flexible):
    """Flexible + TIGHT fit + 固定子组件，用于测试弹性分配"""

    def __init__(self, child_w=50, child_h=50, flex=1):
        super().__init__(child=_FixedChild(child_w, child_h), flex=flex, fit=FlexFit.TIGHT)


# ============================================================
# Column
# ============================================================
class TestColumn:
    def test_empty(self):
        col = Column()
        w, h = col.layout(BoxConstraints.expand())
        assert w == 0
        assert h == 0
        assert len(col.children) == 0

    def test_single_child(self):
        col = Column(children=[_FixedChild(100, 50)])
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        child = col.children[0]
        assert child.offset_x == col.padding
        assert child.offset_y == col.padding
        assert child.width == 100
        assert child.height == 50

    def test_multiple_children_vertical_ordering(self):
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
        assert w == 100
        assert h == 30 + 10 + 40
        assert c1.offset_y == 0
        assert c2.offset_y == 30 + 10

    def test_padding(self):
        c = _FixedChild(50, 30)
        col = Column(children=[c], padding=20, spacing=0)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert c.offset_x == 20
        assert c.offset_y == 20
        assert w == 50 + 40

    def test_main_axis_align_start(self):
        c = _FixedChild(100, 30)
        col = Column(children=[c], main_axis_align=MainAxisAlignment.START, main_axis_size=MainAxisSize.MAX, padding=0)
        col.layout(BoxConstraints(0, 500, 0, 200))
        assert c.offset_y == 0

    def test_main_axis_align_center(self):
        c = _FixedChild(100, 30)
        col = Column(children=[c], main_axis_align=MainAxisAlignment.CENTER, main_axis_size=MainAxisSize.MAX, padding=0)
        col.layout(BoxConstraints(0, 500, 0, 200))
        assert c.offset_y == (200 - 30) // 2

    def test_main_axis_align_end(self):
        c = _FixedChild(100, 30)
        col = Column(children=[c], main_axis_align=MainAxisAlignment.END, main_axis_size=MainAxisSize.MAX, padding=0)
        col.layout(BoxConstraints(0, 500, 0, 200))
        assert c.offset_y == 200 - 30

    def test_cross_axis_align_start(self):
        c = _FixedChild(50, 30)
        col = Column(children=[c], cross_axis_align=CrossAxisAlignment.START, padding=0)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert c.offset_x == 0

    def test_cross_axis_align_center(self):
        c = _FixedChild(50, 30)
        col = Column(children=[c], cross_axis_align=CrossAxisAlignment.CENTER, padding=0)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert c.offset_x == (w - 50) // 2

    def test_cross_axis_align_end(self):
        c = _FixedChild(50, 30)
        col = Column(children=[c], cross_axis_align=CrossAxisAlignment.END, padding=0)
        w, h = col.layout(BoxConstraints(0, 500, 0, 500))
        assert c.offset_x == w - 50

    def test_flexible_child_distributes_space(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 30)
        f1 = _SizedFlex(50, 20, flex=1)
        f2 = _SizedFlex(50, 20, flex=2)
        col = Column(children=[c1, f1, c2, f2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        constraints = BoxConstraints(0, 500, 0, 300)
        col.layout(constraints)

        used = 30 + 30
        remaining = 300 - used

        f1_expected = remaining * 1 // 3
        f2_expected = remaining * 2 // 3

        f1_child = f1.children[0]
        f2_child = f2.children[0]
        assert f1_child.height == f1_expected or abs(f1_child.height - f1_expected) <= 1
        assert f2_child.height == f2_expected or abs(f2_child.height - f2_expected) <= 1


# ============================================================
# Row
# ============================================================
class TestRow:
    def test_empty(self):
        row = Row()
        w, h = row.layout(BoxConstraints.expand())
        assert w == 0
        assert h == 0

    def test_single_child(self):
        row = Row(children=[_FixedChild(100, 50)])
        row.layout(BoxConstraints(0, 500, 0, 500))
        child = row.children[0]
        assert child.offset_x == row.padding
        assert child.offset_y == row.padding

    def test_multiple_children_horizontal_ordering(self):
        c1 = _FixedChild(30, 50, "c1")
        c2 = _FixedChild(40, 60, "c2")
        row = Row(children=[c1, c2], spacing=10, padding=0)
        w, h = row.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.offset_x == 0
        assert c2.offset_x == 30 + 10

    def test_padding(self):
        c = _FixedChild(50, 30)
        row = Row(children=[c], padding=20, spacing=0)
        row.layout(BoxConstraints(0, 500, 0, 500))
        assert c.offset_x == 20
        assert c.offset_y == 20

    def test_main_axis_align_center(self):
        c = _FixedChild(50, 30)
        row = Row(children=[c], main_axis_align=MainAxisAlignment.CENTER, main_axis_size=MainAxisSize.MAX, padding=0)
        row.layout(BoxConstraints(0, 500, 0, 100))
        assert c.offset_x == (500 - 50) // 2

    def test_main_axis_align_end(self):
        c = _FixedChild(50, 30)
        row = Row(children=[c], main_axis_align=MainAxisAlignment.END, main_axis_size=MainAxisSize.MAX, padding=0)
        row.layout(BoxConstraints(0, 500, 0, 100))
        assert c.offset_x == 500 - 50

    def test_cross_axis_align_center(self):
        c = _FixedChild(50, 20)
        row = Row(children=[c], cross_axis_align=CrossAxisAlignment.CENTER, padding=0)
        row.layout(BoxConstraints(0, 500, 0, 100))
        max_h = max(c.height for c in row.children)
        assert c.offset_y == (max_h - 20) // 2

    def test_flexible_child(self):
        c1 = _FixedChild(30, 50)
        f1 = _SizedFlex(10, 50, flex=1)
        f2 = _SizedFlex(10, 50, flex=2)
        row = Row(children=[c1, f1, f2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        constraints = BoxConstraints(0, 300, 0, 100)
        row.layout(constraints)
        remaining = 300 - 30
        f1_expected = remaining * 1 // 3
        f2_expected = remaining * 2 // 3
        f1_child = f1.children[0]
        f2_child = f2.children[0]
        assert f1_child.width == f1_expected or abs(f1_child.width - f1_expected) <= 1
        assert f2_child.width == f2_expected or abs(f2_child.width - f2_expected) <= 1

    def test_enum_setters(self):
        row = Row()
        row.main_axis_align = "center"
        assert row.main_axis_align == MainAxisAlignment.CENTER
        row.main_axis_align = MainAxisAlignment.END
        assert row.main_axis_align == MainAxisAlignment.END
        row.cross_axis_align = "center"
        assert row.cross_axis_align == CrossAxisAlignment.CENTER
        row.main_axis_size = "min"
        assert row.main_axis_size == MainAxisSize.MIN


# ============================================================
# SizedBox
# ============================================================
class TestSizedBox:
    def test_fixed_size_no_child(self):
        box = SizedBox(width=100, height=50)
        w, h = box.layout(BoxConstraints.expand())
        assert w == 100
        assert h == 50

    def test_fixed_size_with_child(self):
        box = SizedBox(width=200, height=100, child=_FixedChild(50, 30))
        w, h = box.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 200
        assert h == 100
        child = box.children[0]
        assert child.width <= 200
        assert child.height <= 100

    def test_width_only(self):
        box = SizedBox(width=150, child=_FixedChild(80, 40))
        w, h = box.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 150
        assert h == 40

    def test_height_only(self):
        box = SizedBox(height=100, child=_FixedChild(80, 40))
        w, h = box.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 80
        assert h == 100

    def test_as_spacer_vertical(self):
        box = SizedBox(height=20)
        w, h = box.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 20

    def test_as_spacer_horizontal(self):
        box = SizedBox(width=10)
        w, h = box.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 10
        assert h == 0


# ============================================================
# Spacer
# ============================================================
class TestSpacer:
    def test_default_flex(self):
        s = Spacer()
        assert s.flex == 1
        w, h = s.layout(BoxConstraints(0, 100, 0, 50))
        assert w == 0
        assert h == 0

    def test_custom_flex(self):
        s = Spacer(flex=3)
        assert s.flex == 3

    def test_min_size(self):
        s = Spacer(min_size=10)
        w, h = s.layout(BoxConstraints(0, 100, 0, 50))
        # min_size 生效：松约束下至少占 10×10
        assert w == 10
        assert h == 10
        # 父约束更小时仍不得突破上限
        w2, h2 = s.layout(BoxConstraints(0, 5, 0, 5))
        assert (w2, h2) == (5, 5)


# ============================================================
# Container
# ============================================================
class TestContainer:
    def test_no_child(self):
        c = Container()
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 500
        assert h == 500

    def test_with_child(self):
        child = _FixedChild(100, 50)
        c = Container(child=child, padding=0, margin=0, alignment=ContainerAlignment.CENTER)
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 100
        assert h == 50
        assert child.offset_x == 0
        assert child.offset_y == 0

    def test_fixed_size(self):
        child = _FixedChild(100, 50)
        c = Container(child=child, width=200, height=150, padding=0, margin=0)
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 200
        assert h == 150

    def test_padding(self):
        child = _FixedChild(100, 50)
        c = Container(child=child, padding=20, margin=0, alignment=ContainerAlignment.CENTER)
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 100 + 20 + 20
        assert h == 50 + 20 + 20
        assert child.offset_x == 20
        assert child.offset_y == 20

    def test_margin(self):
        child = _FixedChild(100, 50)
        c = Container(child=child, padding=0, margin=15, alignment=ContainerAlignment.CENTER)
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 100 + 15 + 15
        assert h == 50 + 15 + 15

    def test_alignment_center(self):
        child = _FixedChild(50, 30)
        c = Container(child=child, width=200, height=150, padding=0, margin=0, alignment=ContainerAlignment.CENTER)
        c.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == (200 - 50) // 2
        assert child.offset_y == (150 - 30) // 2

    def test_alignment_top_left(self):
        child = _FixedChild(50, 30)
        c = Container(child=child, width=200, height=150, padding=0, margin=0, alignment=ContainerAlignment.TOP_LEFT)
        c.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 0
        assert child.offset_y == 0

    def test_alignment_bottom_right(self):
        child = _FixedChild(50, 30)
        c = Container(
            child=child, width=200, height=150, padding=0, margin=0, alignment=ContainerAlignment.BOTTOM_RIGHT
        )
        c.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 200 - 50
        assert child.offset_y == 150 - 30


# ============================================================
# Center
# ============================================================
class TestCenter:
    def test_no_child(self):
        c = Center()
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 0

    def test_with_child_centers(self):
        child = _FixedChild(100, 50)
        c = Center(child=child)
        w, h = c.layout(BoxConstraints(0, 500, 0, 300))
        assert child.offset_x == (500 - 100) // 2
        assert child.offset_y == (300 - 50) // 2
        assert w == 500
        assert h == 300

    def test_fills_parent_with_child(self):
        child = _FixedChild(100, 50)
        c = Center(child=child)
        w, h = c.layout(BoxConstraints(0, 400, 0, 300))
        assert w == 400
        assert h == 300
        assert child.offset_x == (400 - 100) // 2
        assert child.offset_y == (300 - 50) // 2


# ============================================================
# Flexible & Expanded
# ============================================================
class TestFlexible:
    def test_default_flex(self):
        f = Flexible()
        assert f.flex == 1
        assert f.fit == FlexFit.LOOSE

    def test_custom_flex(self):
        f = Flexible(flex=3)
        assert f.flex == 3

    def test_fit_setter(self):
        f = Flexible()
        f.fit = FlexFit.TIGHT
        assert f.fit == FlexFit.TIGHT
        f.fit = "loose"
        assert f.fit == FlexFit.LOOSE

    def test_layout_child(self):
        child = _FixedChild(100, 50)
        f = Flexible(child=child, flex=1)
        w, h = f.layout(BoxConstraints(0, 200, 0, 100))
        child = f.children[0]
        assert child.width == 100
        assert child.height == 50

    def test_in_column_distributes_space(self):
        c1 = _FixedChild(100, 30)
        f1 = _SizedFlex(50, 20, flex=1)
        f2 = _SizedFlex(50, 20, flex=2)
        col = Column(children=[c1, f1, f2], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        col.layout(BoxConstraints(0, 500, 0, 300))
        remaining = 300 - 30
        f1_expected = remaining * 1 // 3
        f2_expected = remaining * 2 // 3
        f1_child = f1.children[0]
        f2_child = f2.children[0]
        assert f1_child.height == f1_expected or abs(f1_child.height - f1_expected) <= 1
        assert f2_child.height == f2_expected or abs(f2_child.height - f2_expected) <= 1


class TestExpanded:
    def test_is_flexible_subclass(self):
        e = Expanded()
        assert isinstance(e, Flexible)
        assert e.fit == FlexFit.TIGHT

    def test_flex_param(self):
        e = Expanded(flex=2)
        assert e.flex == 2

    def test_in_row_fills_remaining_space(self):
        c1 = _FixedChild(30, 50)
        e = Expanded(child=_FixedChild(10, 50), flex=1)
        row = Row(children=[c1, e], main_axis_size=MainAxisSize.MAX, padding=0, spacing=0)
        row.layout(BoxConstraints(0, 300, 0, 100))
        e_child = e.children[0]
        assert e_child.width == 300 - 30


# ============================================================
# Stack & Positioned
# ============================================================
class TestStack:
    def test_empty(self):
        s = Stack()
        w, h = s.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 0

    def test_single_child_hugs_content(self):
        child = _FixedChild(100, 80)
        s = Stack(children=[child])
        w, h = s.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 100
        assert h == 80

    def test_multiple_children_hugs_largest(self):
        c1 = _FixedChild(100, 80)
        c2 = _FixedChild(60, 40)
        s = Stack(children=[c1, c2])
        w, h = s.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 100
        assert h == 80

    def test_expands_to_constraints_with_expand_fit(self):
        child = _FixedChild(100, 80)
        s = Stack(children=[child], fit=StackFit.EXPAND)
        w, h = s.layout(BoxConstraints(0, 300, 0, 200))
        assert w == 300
        assert h == 200

    def test_enum_setters(self):
        s = Stack()
        s.alignment = "center"
        assert s.alignment == StackAlignment.CENTER
        s.alignment = StackAlignment.BOTTOM_RIGHT
        assert s.alignment == StackAlignment.BOTTOM_RIGHT
        s.fit = "expand"
        assert s.fit == StackFit.EXPAND
        s.fit = StackFit.LOOSE
        assert s.fit == StackFit.LOOSE

    def test_preferred_size(self):
        c1 = _FixedChild(120, 90)
        c2 = _FixedChild(80, 60)
        s = Stack(children=[c1, c2])
        pw, ph = s.get_preferred_size()
        assert pw == 120
        assert ph == 90


class TestPositioned:
    def test_with_top_left(self):
        child = _FixedChild(50, 30)
        p = Positioned(child=child, top=10, left=15)
        s = Stack(children=[p])
        s.layout(BoxConstraints(0, 500, 0, 500))
        assert p.offset_x == 15
        assert p.offset_y == 10

    def test_with_right_bottom(self):
        child = _FixedChild(50, 30)
        p = Positioned(child=child, right=20, bottom=10)
        s = Stack(children=[p])
        w, h = s.layout(BoxConstraints(0, 300, 0, 200))
        assert p.offset_x == 300 - 50 - 20
        assert p.offset_y == 200 - 30 - 10

    def test_with_fixed_size(self):
        child = _FixedChild(100, 50)
        p = Positioned(child=child, top=5, left=5, width=100, height=50)
        s = Stack(children=[p])
        s.layout(BoxConstraints(0, 500, 0, 500))
        assert p.offset_x == 5
        assert p.offset_y == 5

    def test_no_child(self):
        p = Positioned()
        w, h = p.layout(BoxConstraints(0, 100, 0, 100))
        assert w == 0
        assert h == 0

    def test_preferred_size(self):
        child = _FixedChild(80, 40)
        p = Positioned(child=child)
        pw, ph = p.get_preferred_size()
        assert pw == 80
        assert ph == 40


# ============================================================
# Wrap
# ============================================================
class TestWrap:
    def test_empty(self):
        w = Wrap()
        result = w.layout(BoxConstraints(0, 500, 0, 500))
        assert result == (0, 0)

    def test_single_child(self):
        child = _FixedChild(100, 50)
        w = Wrap(children=[child])
        w.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 0
        assert child.offset_y == 0

    def test_multiple_children_same_row(self):
        c1 = _FixedChild(100, 50)
        c2 = _FixedChild(80, 40)
        w = Wrap(children=[c1, c2], spacing=10)
        w.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.offset_x == 0
        assert c2.offset_x == 100 + 10

    def test_wrap_to_next_row(self):
        c1 = _FixedChild(150, 50)
        c2 = _FixedChild(150, 40)
        c3 = _FixedChild(150, 60)
        w = Wrap(children=[c1, c2, c3], spacing=10, run_spacing=10)
        constraints = BoxConstraints(0, 310, 0, 500)
        w.layout(constraints)
        assert c1.offset_y == 0
        assert c3.offset_y > c1.offset_y

    def test_alignment_center(self):
        child = _FixedChild(100, 50)
        w = Wrap(children=[child], alignment=WrapAlignment.CENTER)
        # 通过 min_width 强制 Wrap 撑开，alignment 才能生效
        w.layout(BoxConstraints(300, 300, 0, 500))
        assert child.offset_x == (300 - 100) // 2

    def test_alignment_end(self):
        child = _FixedChild(100, 50)
        w = Wrap(children=[child], alignment=WrapAlignment.END)
        w.layout(BoxConstraints(300, 300, 0, 500))
        assert child.offset_x == 300 - 100

    def test_enum_setters(self):
        w = Wrap()
        w.alignment = "center"
        assert w.alignment == WrapAlignment.CENTER
        w.alignment = WrapAlignment.END
        assert w.alignment == WrapAlignment.END
        w.cross_axis_align = WrapCrossAlignment.CENTER
        assert w.cross_axis_align == WrapCrossAlignment.CENTER

    def test_preferred_size(self):
        c1 = _FixedChild(100, 50)
        c2 = _FixedChild(80, 40)
        w = Wrap(children=[c1, c2], spacing=10)
        pw, ph = w.get_preferred_size()
        assert pw == 100 + 10 + 80
        assert ph == 50


# ============================================================
# ListView
# ============================================================
class TestListView:
    def test_empty(self):
        lv = ListView(scrollbar_mode="never")
        w, h = lv.layout(BoxConstraints(0, 500, 0, 500))
        assert len(lv.children) == 0

    def test_single_child(self):
        child = _FixedChild(100, 50)
        lv = ListView(children=[child], scrollbar_mode="never", padding=0)
        lv.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 0
        assert child.offset_y == 0

    def test_vertical_ordering(self):
        c1 = _FixedChild(100, 30, "c1")
        c2 = _FixedChild(80, 40, "c2")
        lv = ListView(children=[c1, c2], spacing=10, padding=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.offset_y == 0
        assert c2.offset_y == 30 + 10

    def test_scroll_offset(self):
        c1 = _FixedChild(100, 200, "c1")
        c2 = _FixedChild(100, 200, "c2")
        lv = ListView(children=[c1, c2], spacing=0, padding=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 500, 0, 100))
        assert lv.max_scroll > 0
        lv.scroll_offset = 50
        lv.layout(BoxConstraints(0, 500, 0, 100))
        assert c1.offset_y == -50

    def test_enum_setters(self):
        lv = ListView(scrollbar_mode="never")
        lv.scroll_direction = "horizontal"
        assert lv.scroll_direction == ScrollDirection.HORIZONTAL
        lv.scroll_direction = ScrollDirection.VERTICAL
        assert lv.scroll_direction == ScrollDirection.VERTICAL
