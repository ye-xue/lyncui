"""
Wrap 自动换行布局组件独立测试

测试范围：
1. 基本属性：spacing, run_spacing, alignment, cross_axis_align
2. 空 Wrap
3. 单行/多行换行行为
4. 主轴对齐：START, CENTER, END, SPACE_BETWEEN, SPACE_AROUND, SPACE_EVENLY
5. 交叉轴对齐：START, CENTER, END
6. Flexible 子组件在 Wrap 中
7. 枚举 setter
8. get_preferred_size
9. 边界条件
"""

from lyncui.ui import (
    BoxConstraints,
    Column,
    Component,
    FlexFit,
    RunAlignment,
    Wrap,
    WrapAlignment,
    WrapCrossAlignment,
    WrapDirection,
)
from lyncui.ui.layouts.flexible import Flexible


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


class _InfiniteLeaf(Component):
    """layout 返回 inf 的叶子（锁定 INF 回退语义）"""

    def __init__(self, inf_w=True, inf_h=True):
        super().__init__()
        self._inf_w = inf_w
        self._inf_h = inf_h

    def layout(self, constraints):
        w = float("inf") if self._inf_w else max(constraints.min_width, min(40, constraints.max_width))
        h = float("inf") if self._inf_h else max(constraints.min_height, min(30, constraints.max_height))
        self.width, self.height = w, h
        return (w, h)


class _InfiniteFlex(Flexible):
    """layout 返回 inf 的弹性包装（锁定 flex 分配的 INF 回退语义）"""

    def __init__(self, inf_w=False, inf_h=False):
        super().__init__(flex=1, fit=FlexFit.TIGHT)
        self._inf_w = inf_w
        self._inf_h = inf_h

    def layout(self, constraints):
        w = float("inf") if self._inf_w else max(constraints.min_width, min(40, constraints.max_width))
        h = float("inf") if self._inf_h else max(constraints.min_height, min(30, constraints.max_height))
        self.width, self.height = w, h
        return (w, h)


class TestWrapBasic:
    """测试 Wrap 基本属性和默认行为"""

    def test_default_values(self):
        w = Wrap()
        assert w.spacing == 0
        assert w.run_spacing == 0
        assert w.alignment == WrapAlignment.START
        assert w.cross_axis_align == WrapCrossAlignment.START

    def test_custom_spacing(self):
        w = Wrap(spacing=20, run_spacing=30)
        assert w.spacing == 20
        assert w.run_spacing == 30

    def test_enum_setters(self):
        w = Wrap()
        w.alignment = "center"
        assert w.alignment == WrapAlignment.CENTER
        w.alignment = WrapAlignment.END
        assert w.alignment == WrapAlignment.END
        w.cross_axis_align = "center"
        assert w.cross_axis_align == WrapCrossAlignment.CENTER
        w.cross_axis_align = WrapCrossAlignment.END
        assert w.cross_axis_align == WrapCrossAlignment.END

    def test_preferred_size_empty(self):
        w = Wrap()
        pw, ph = w.get_preferred_size()
        assert pw == 0
        assert ph == 0

    def test_preferred_size_with_children(self):
        c1 = _FixedChild(100, 50)
        c2 = _FixedChild(80, 40)
        w = Wrap(children=[c1, c2], spacing=10)
        pw, ph = w.get_preferred_size()
        assert pw == 100 + 10 + 80
        assert ph == 50

    def test_child_keyword(self):
        child = _FixedChild(100, 50)
        w = Wrap(child=child)
        assert len(w.children) == 1
        assert w.children[0] is child


class TestWrapLayout:
    """测试 Wrap 布局功能"""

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

    def test_two_children_same_row(self):
        c1 = _FixedChild(100, 50)
        c2 = _FixedChild(80, 40)
        w = Wrap(children=[c1, c2], spacing=10)
        w.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.offset_x == 0
        assert c2.offset_x == 100 + 10

    def test_wrap_to_next_row(self):
        c1 = _FixedChild(150, 50, "c1")
        c2 = _FixedChild(150, 40, "c2")
        c3 = _FixedChild(150, 60, "c3")
        w = Wrap(children=[c1, c2, c3], spacing=10, run_spacing=10)
        constraints = BoxConstraints(0, 310, 0, 500)
        w.layout(constraints)
        assert c1.offset_y == 0
        assert c3.offset_y > c1.offset_y

    def test_row_height_is_max_in_row(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 80)
        w = Wrap(children=[c1, c2], spacing=10, run_spacing=10)
        w.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.offset_y == 0
        assert c2.offset_y == 0

    def test_three_rows(self):
        c1 = _FixedChild(200, 30, "c1")
        c2 = _FixedChild(200, 30, "c2")
        c3 = _FixedChild(200, 30, "c3")
        w = Wrap(children=[c1, c2, c3], spacing=0, run_spacing=10)
        constraints = BoxConstraints(0, 250, 0, 500)
        w.layout(constraints)
        assert c2.offset_y > c1.offset_y
        assert c3.offset_y > c2.offset_y


class TestWrapAlignment:
    """测试 Wrap 主轴对齐方式"""

    def test_start(self):
        child = _FixedChild(100, 50)
        w = Wrap(children=[child], alignment=WrapAlignment.START)
        w.layout(BoxConstraints(300, 300, 0, 500))
        assert child.offset_x == 0

    def test_center(self):
        child = _FixedChild(100, 50)
        w = Wrap(children=[child], alignment=WrapAlignment.CENTER)
        w.layout(BoxConstraints(300, 300, 0, 500))
        assert child.offset_x == (300 - 100) // 2

    def test_end(self):
        child = _FixedChild(100, 50)
        w = Wrap(children=[child], alignment=WrapAlignment.END)
        w.layout(BoxConstraints(300, 300, 0, 500))
        assert child.offset_x == 300 - 100

    def test_space_between_two_children(self):
        # Use tight constraint to force Wrap to fill available width
        c1 = _FixedChild(50, 30)
        c2 = _FixedChild(50, 30)
        w = Wrap(children=[c1, c2], alignment=WrapAlignment.SPACE_BETWEEN, spacing=0)
        w.layout(BoxConstraints.tight(300, 500))
        # available = 300 - 100 = 200, gap = 200 / (2-1) = 200
        assert c1.offset_x == 0
        assert c2.offset_x == 50 + 200

    def test_space_around_two_children(self):
        # Use tight constraint to force Wrap to fill available width
        c1 = _FixedChild(50, 30)
        c2 = _FixedChild(50, 30)
        w = Wrap(children=[c1, c2], alignment=WrapAlignment.SPACE_AROUND, spacing=0)
        w.layout(BoxConstraints.tight(300, 500))
        # available = 200, gap = 200/2 = 100, offset = 100/2 = 50
        assert c1.offset_x == 50
        assert c2.offset_x == 200

    def test_space_evenly_three_children(self):
        # Use tight constraint to force Wrap to fill available width
        c1 = _FixedChild(30, 30)
        c2 = _FixedChild(30, 30)
        c3 = _FixedChild(30, 30)
        w = Wrap(children=[c1, c2, c3], spacing=0, alignment=WrapAlignment.SPACE_EVENLY)
        w.layout(BoxConstraints.tight(300, 500))
        # available = 210, gap = 210/4 = 52.5

        assert c1.offset_x == int(52.5)
        assert c2.offset_x == int(52.5 * 2 + 30)
        assert c3.offset_x == int(52.5 * 3 + 60)


class TestWrapCrossAxisAlignment:
    """测试交叉轴对齐"""

    def test_cross_align_start(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 80)
        w = Wrap(children=[c1, c2], spacing=10, run_spacing=10, cross_axis_align=WrapCrossAlignment.START)
        w.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.offset_y == 0
        assert c2.offset_y == 0

    def test_cross_align_center(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 80)
        w = Wrap(children=[c1, c2], spacing=10, run_spacing=10, cross_axis_align=WrapCrossAlignment.CENTER)
        w.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.offset_y == (80 - 30) // 2

    def test_cross_align_end(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 80)
        w = Wrap(children=[c1, c2], spacing=10, run_spacing=10, cross_axis_align=WrapCrossAlignment.END)
        w.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.offset_y == 80 - 30


class TestWrapFlexible:
    """测试 Flexible 子组件在 Wrap 中"""

    def test_flexible_fills_row(self):
        c1 = _FixedChild(50, 30)
        f1 = _FlexFill(10, 30, flex=1)
        w = Wrap(children=[c1, f1], spacing=0, run_spacing=0)
        w.layout(BoxConstraints(0, 300, 0, 500))
        f1_child = f1.children[0]
        assert f1_child.width == 300 - 50

    def test_flexible_proportional(self):
        c1 = _FixedChild(30, 30)
        f1 = _FlexFill(10, 30, flex=1)
        f2 = _FlexFill(10, 30, flex=2)
        w = Wrap(children=[c1, f1, f2], spacing=0, run_spacing=0)
        w.layout(BoxConstraints(0, 300, 0, 500))
        remaining = 300 - 30
        f1_child = f1.children[0]
        f2_child = f2.children[0]
        expected_f1 = remaining * 1 // 3
        expected_f2 = remaining * 2 // 3
        assert f1_child.width == expected_f1 or abs(f1_child.width - expected_f1) <= 1
        assert f2_child.width == expected_f2 or abs(f2_child.width - expected_f2) <= 1

    def test_flexible_wraps_to_next_row(self):
        c1 = _FixedChild(200, 30)
        f1 = _FlexFill(10, 30, flex=1)
        w = Wrap(children=[c1, f1], spacing=0, run_spacing=10)
        w.layout(BoxConstraints(0, 250, 0, 500))
        f1_child = f1.children[0]
        assert f1_child.offset_y >= 0


class TestWrapRunAlignment:
    """测试 Wrap 行对齐方式 (RunAlignment)"""

    def test_run_alignment_start(self):
        # Use tight constraint to force Wrap to fill available height
        c1 = _FixedChild(200, 30, "c1")
        c2 = _FixedChild(200, 30, "c2")
        w = Wrap(children=[c1, c2], spacing=0, run_spacing=10, run_alignment=RunAlignment.START)
        w.layout(BoxConstraints.tight(250, 500))
        assert c1.offset_y == 0
        assert c2.offset_y == 30 + 10

    def test_run_alignment_center(self):
        # Use tight constraint to force Wrap to fill available height
        c1 = _FixedChild(200, 30, "c1")
        c2 = _FixedChild(200, 30, "c2")
        w = Wrap(children=[c1, c2], spacing=0, run_spacing=10, run_alignment=RunAlignment.CENTER)
        w.layout(BoxConstraints.tight(250, 500))
        content_h = 30 + 10 + 30
        offset = (500 - content_h) // 2
        assert c1.offset_y == offset
        assert c2.offset_y == offset + 30 + 10

    def test_run_alignment_end(self):
        # Use tight constraint to force Wrap to fill available height
        c1 = _FixedChild(200, 30, "c1")
        c2 = _FixedChild(200, 30, "c2")
        w = Wrap(children=[c1, c2], spacing=0, run_spacing=10, run_alignment=RunAlignment.END)
        w.layout(BoxConstraints.tight(250, 500))
        content_h = 30 + 10 + 30
        offset = 500 - content_h
        assert c1.offset_y == offset
        assert c2.offset_y == offset + 30 + 10


class TestWrapVertical:
    """测试 Wrap 垂直方向 (WrapDirection.VERTICAL)"""

    def test_empty(self):
        w = Wrap(direction=WrapDirection.VERTICAL)
        result = w.layout(BoxConstraints(0, 500, 0, 500))
        assert result == (0, 0)

    def test_single_child(self):
        child = _FixedChild(50, 100)
        w = Wrap(children=[child], direction=WrapDirection.VERTICAL)
        w.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 0
        assert child.offset_y == 0

    def test_two_children_same_column(self):
        c1 = _FixedChild(50, 100, "c1")
        c2 = _FixedChild(50, 80, "c2")
        w = Wrap(children=[c1, c2], direction=WrapDirection.VERTICAL, spacing=10)
        w.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.offset_x == 0
        assert c1.offset_y == 0
        assert c2.offset_x == 0
        assert c2.offset_y == 100 + 10

    def test_wrap_to_next_column(self):
        c1 = _FixedChild(50, 150, "c1")
        c2 = _FixedChild(50, 150, "c2")
        c3 = _FixedChild(60, 150, "c3")
        w = Wrap(children=[c1, c2, c3], direction=WrapDirection.VERTICAL, spacing=10, run_spacing=15)
        constraints = BoxConstraints(0, 500, 0, 310)
        w.layout(constraints)
        assert c1.offset_x == 0
        assert c1.offset_y == 0
        assert c2.offset_x == 0
        assert c2.offset_y == 150 + 10
        assert c3.offset_x > c1.offset_x

    def test_layout_sets_self_width_height(self):
        c1 = _FixedChild(50, 100)
        c2 = _FixedChild(60, 80)
        w = Wrap(children=[c1, c2], direction=WrapDirection.VERTICAL, spacing=10)
        rw, rh = w.layout(BoxConstraints(0, 500, 0, 500))
        assert w.width == rw
        assert w.height == rh


class TestWrapEdgeCases:
    """测试边界条件"""

    def test_zero_spacing(self):
        c1 = _FixedChild(100, 50)
        c2 = _FixedChild(80, 40)
        w = Wrap(children=[c1, c2], spacing=0, run_spacing=0)
        w.layout(BoxConstraints(0, 500, 0, 500))
        assert c2.offset_x == 100

    def test_zero_run_spacing(self):
        c1 = _FixedChild(200, 30)
        c2 = _FixedChild(200, 30)
        w = Wrap(children=[c1, c2], spacing=0, run_spacing=0)
        w.layout(BoxConstraints(0, 250, 0, 500))
        assert c2.offset_y == 30

    def test_narrow_constraints(self):
        child = _FixedChild(300, 50)
        w = Wrap(children=[child])
        w.layout(BoxConstraints(0, 100, 0, 500))
        assert child.offset_x == 0

    def test_infinite_constraints(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(80, 40)
        w = Wrap(children=[c1, c2], spacing=10)
        w.layout(BoxConstraints(0, float("inf"), 0, float("inf")))
        assert c1.offset_x == 0
        assert c2.offset_x == 100 + 10

    def test_preferred_size_multiple(self):
        c1 = _FixedChild(100, 50)
        c2 = _FixedChild(120, 80)
        c3 = _FixedChild(80, 60)
        w = Wrap(children=[c1, c2, c3], spacing=10)
        pw, ph = w.get_preferred_size()
        assert pw == 100 + 10 + 120 + 10 + 80
        assert ph == 80

    def test_non_flex_infinite_width_falls_back_to_available_width(self):
        """水平方向非 flex 子组件宽度 inf → 可用宽度"""
        child = _InfiniteLeaf(inf_w=True, inf_h=False)
        w = Wrap(children=[child])
        w.layout(BoxConstraints(0, 320, 0, 500))
        assert child.width == 320
        assert w.width == 320

    def test_non_flex_infinite_height_uses_100(self):
        """垂直方向非 flex 子组件高度 inf → 100（主轴回退）"""
        child = _InfiniteLeaf(inf_w=False, inf_h=True)
        w = Wrap(children=[child], direction=WrapDirection.VERTICAL)
        w.layout(BoxConstraints(0, 500, 0, 320))
        assert child.height == 100
        assert w.height == 100

    def test_flex_infinite_main_falls_back_to_alloc_horizontal(self):
        """水平 flex 子组件主轴（宽）inf → 该行分配宽度"""
        f = _InfiniteFlex(inf_w=True, inf_h=False)
        w = Wrap(children=[f])
        w.layout(BoxConstraints(0, 300, 0, 500))
        assert f.width == 300

    def test_flex_infinite_cross_falls_back_to_100_horizontal(self):
        """水平 flex 子组件交叉轴（高）inf → 100"""
        f = _InfiniteFlex(inf_w=False, inf_h=True)
        w = Wrap(children=[f])
        w.layout(BoxConstraints(0, 300, 0, 500))
        assert f.height == 100

    def test_flex_infinite_main_falls_back_to_alloc_vertical(self):
        """垂直 flex 子组件主轴（高）inf → 该列分配高度"""
        f = _InfiniteFlex(inf_w=False, inf_h=True)
        w = Wrap(children=[f], direction=WrapDirection.VERTICAL)
        w.layout(BoxConstraints(0, 500, 0, 300))
        assert f.height == 300
        assert f.width == 40

    def test_flex_infinite_cross_falls_back_to_100_vertical(self):
        """垂直 flex 子组件交叉轴（宽）inf → 100（锁定 _layout_flex_in_cols 回退）"""
        f = _InfiniteFlex(inf_w=True, inf_h=False)
        w = Wrap(children=[f], direction=WrapDirection.VERTICAL)
        w.layout(BoxConstraints(0, 500, 0, 300))
        assert f.width == 100
        assert f.height == 300

    def test_flex_gets_full_width_when_wrapped_alone(self):
        c1 = _FixedChild(300, 30, "c1")
        f1 = _FlexFill(10, 30, flex=1)
        w = Wrap(children=[c1, f1], spacing=0, run_spacing=10)
        w.layout(BoxConstraints(0, 280, 0, 500))
        f1_child = f1.children[0]
        assert f1_child.width == 280

    def test_flex_proportional_after_wrap(self):
        c1 = _FixedChild(120, 30, "c1")
        c2 = _FixedChild(120, 30, "c2")
        f1 = _FlexFill(10, 30, flex=1)
        f2 = _FlexFill(10, 30, flex=2)
        w = Wrap(children=[c1, c2, f1, f2], spacing=0, run_spacing=0)
        w.layout(BoxConstraints(0, 240, 0, 500))
        f1_child = f1.children[0]
        f2_child = f2.children[0]
        assert f1_child.width == 240 // 3
        assert f2_child.width == 240 * 2 // 3

    def test_spacing_not_counted_around_flex(self):
        c1 = _FixedChild(50, 30)
        f1 = _FlexFill(10, 30, flex=1)
        c2 = _FixedChild(50, 30)
        w = Wrap(children=[c1, f1, c2], spacing=8, run_spacing=10)
        w.layout(BoxConstraints(0, 300, 0, 500))
        f1_child = f1.children[0]
        assert f1_child.width == 300 - 100

    def test_layout_sets_self_width_height(self):
        c1 = _FixedChild(100, 50)
        c2 = _FixedChild(80, 40)
        w = Wrap(children=[c1, c2], spacing=10, run_spacing=10)
        rw, rh = w.layout(BoxConstraints(0, 500, 0, 500))
        assert w.width == rw
        assert w.height == rh

    def test_layout_sets_self_width_height_empty(self):
        w = Wrap()
        rw, rh = w.layout(BoxConstraints(0, 500, 0, 500))
        assert w.width == rw
        assert w.height == rh


class TestWrapPositionSync:
    """回归测试：Wrap 重新定位子组件后，孙组件的绝对位置可能过期。

    Bug：当 Wrap 在布局中改变子组件（Column）的 offset 时，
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
    def _build_tree(spacing=0):
        box1 = _FixedChild(100, 60, "box1")
        box2 = _FixedChild(100, 60, "box2")
        col = Column(
            children=[box1, box2],
            spacing=0,
            cross_axis_align="start",
            main_axis_align="start",
        )
        wrap = Wrap(
            children=[_FixedChild(50, 30), col],
            spacing=spacing,
            run_spacing=0,
            cross_axis_align="start",
            alignment="start",
            run_alignment="start",
        )
        root = Component()
        root.add_child(wrap)
        return root, wrap, col, box1, box2

    def test_first_frame_positions_correct(self):
        constraints = BoxConstraints.tight(200, 200)
        root, wrap, col, box1, box2 = self._build_tree(spacing=0)
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)
        # col 在 (50, 0)；box1 在 col 内 offset (0, 0)
        assert box1.x == 50
        assert box1.y == 0

    def test_spacing_change_stale_without_force(self):
        constraints = BoxConstraints.tight(200, 200)
        root, wrap, col, box1, box2 = self._build_tree(spacing=0)
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)

        # spacing 改为 100：col 换行到第二行 (0, 30)
        wrap.spacing = 100
        self._layout_root(root, constraints)

        # layout 后未触发更新：col.x/y 仍为旧缓存 (50, 0)
        assert col.x == 50
        assert col.y == 0
        # box1 基于旧的 col.x=50 计算，仍是过期的
        assert box1.x == 50
        # 不带 force 时 root._position_dirty=False，提前返回，孙组件仍过期
        root.update_absolute_position()
        assert box1.x == 50

    def test_spacing_change_fixed_with_force(self):
        constraints = BoxConstraints.tight(200, 200)
        root, wrap, col, box1, box2 = self._build_tree(spacing=0)
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)

        wrap.spacing = 100
        self._layout_root(root, constraints)

        # force=True 强制遍历整棵树，修正过期的孙组件位置
        root.update_absolute_position(force=True)
        # col 在 (0, 30)；box1 offset (0, 0) → (0, 30)
        assert box1.x == 0
        assert box1.y == 30
        # box2 offset (0, 60) → (0, 90)
        assert box2.x == 0
        assert box2.y == 90


class TestWrapHiddenChildren:
    """Wrap 忽略隐藏子组件：不参与分行与 spacing"""

    def test_hidden_child_not_in_row(self):
        c1 = _FixedChild(100, 50)
        hidden = _FixedChild(100, 50)
        c2 = _FixedChild(100, 50)
        hidden.visible = False
        wrap = Wrap(children=[c1, hidden, c2], spacing=10, run_spacing=10)
        w, h = wrap.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 100 + 10 + 100
        assert h == 50
        assert c2.offset_x == 110

    def test_hidden_child_does_not_trigger_wrap(self):
        c1 = _FixedChild(100, 50)
        hidden = _FixedChild(100, 50)
        c2 = _FixedChild(100, 50)
        hidden.visible = False
        wrap = Wrap(children=[c1, hidden, c2], spacing=10, run_spacing=10)
        w, h = wrap.layout(BoxConstraints(0, 150, 0, 500))
        assert w <= 150
        assert h == 50 + 10 + 50  # 2 行：c1 / c2
        assert c2.offset_y == 60

    def test_all_hidden_collapses_to_zero(self):
        hidden1 = _FixedChild(100, 50)
        hidden2 = _FixedChild(100, 50)
        hidden1.visible = False
        hidden2.visible = False
        wrap = Wrap(children=[hidden1, hidden2], spacing=10)
        w, h = wrap.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 0

    def test_preferred_size_ignores_hidden(self):
        c1 = _FixedChild(100, 50)
        hidden = _FixedChild(200, 100)
        c2 = _FixedChild(100, 50)
        hidden.visible = False
        wrap = Wrap(children=[c1, hidden, c2], spacing=10)
        pw, ph = wrap.get_preferred_size()
        assert pw == 100 + 10 + 100
        assert ph == 50
