"""
Stack 堆叠布局 + Positioned 定位组件独立测试

测试范围：
Stack:
1. 基本属性：alignment, fit, clip_behavior
2. 空 Stack / 单个子组件 / 多个子组件
3. 尺寸策略：LOOSE vs EXPAND
4. 非定位子组件的9种对齐方式
5. 枚举 setter
6. get_preferred_size

Positioned:
1. 基本属性：top, left, right, bottom, width, height
2. 精确定位功能
3. 固定尺寸
4. left+right / top+bottom 拉伸模式
5. 无子组件行为
6. get_preferred_size
7. 枚举 setter（top/left/right/bottom/width/height）
"""

from lyncui.ui import (
    BoxConstraints,
    Column,
    Component,
    Positioned,
    Stack,
    StackAlignment,
    StackFit,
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


class TestStackBasic:
    """测试 Stack 基本属性和默认行为"""

    def test_default_values(self):
        s = Stack()
        assert s.alignment == StackAlignment.TOP_LEFT
        assert s.fit == StackFit.LOOSE
        assert s.clip_behavior is False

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

    def test_preferred_size_empty(self):
        s = Stack()
        w, h = s.get_preferred_size()
        assert w == 0
        assert h == 0

    def test_preferred_size_single_child(self):
        child = _FixedChild(120, 90)
        s = Stack(children=[child])
        w, h = s.get_preferred_size()
        assert w == 120
        assert h == 90

    def test_preferred_size_multiple_children(self):
        c1 = _FixedChild(100, 80)
        c2 = _FixedChild(150, 60)
        s = Stack(children=[c1, c2])
        w, h = s.get_preferred_size()
        assert w == 150
        assert h == 80

    def test_child_keyword(self):
        child = _FixedChild(100, 50)
        s = Stack(child=child)
        assert len(s.children) == 1
        assert s.children[0] is child


class TestStackLayout:
    """测试 Stack 布局功能"""

    def test_empty(self):
        s = Stack()
        w, h = s.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 0

    def test_single_child_loose_hugs_content(self):
        child = _FixedChild(100, 80)
        s = Stack(children=[child], fit=StackFit.LOOSE)
        w, h = s.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 100
        assert h == 80

    def test_multiple_children_loose_hugs_largest(self):
        c1 = _FixedChild(100, 80)
        c2 = _FixedChild(60, 40)
        s = Stack(children=[c1, c2], fit=StackFit.LOOSE)
        w, h = s.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 100
        assert h == 80

    def test_expand_to_constraints(self):
        child = _FixedChild(100, 80)
        s = Stack(children=[child], fit=StackFit.EXPAND)
        w, h = s.layout(BoxConstraints(0, 300, 0, 200))
        assert w == 300
        assert h == 200
        assert child.width == 300
        assert child.height == 200

    def test_tight_constraints(self):
        child = _FixedChild(100, 80)
        s = Stack(children=[child])
        w, h = s.layout(BoxConstraints.tight(150, 120))
        assert w == 150
        assert h == 120


class TestStackAlignment:
    """测试 Stack 非定位子组件的对齐方式"""

    def test_alignment_top_left(self):
        child = _FixedChild(50, 30)
        s = Stack(children=[child], alignment=StackAlignment.TOP_LEFT)
        s.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == 0
        assert child.offset_y == 0

    def test_alignment_top_center(self):
        child = _FixedChild(50, 30)
        s = Stack(children=[child], alignment=StackAlignment.TOP_CENTER)
        w, h = s.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == (w - 50) // 2
        assert child.offset_y == 0

    def test_alignment_top_right(self):
        child = _FixedChild(50, 30)
        s = Stack(children=[child], alignment=StackAlignment.TOP_RIGHT)
        w, h = s.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == w - 50
        assert child.offset_y == 0

    def test_alignment_center_left(self):
        child = _FixedChild(50, 30)
        s = Stack(children=[child], alignment=StackAlignment.CENTER_LEFT)
        w, h = s.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == 0
        assert child.offset_y == (h - 30) // 2

    def test_alignment_center(self):
        child = _FixedChild(50, 30)
        s = Stack(children=[child], alignment=StackAlignment.CENTER)
        w, h = s.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == (w - 50) // 2
        assert child.offset_y == (h - 30) // 2

    def test_alignment_center_right(self):
        child = _FixedChild(50, 30)
        s = Stack(children=[child], alignment=StackAlignment.CENTER_RIGHT)
        w, h = s.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == w - 50
        assert child.offset_y == (h - 30) // 2

    def test_alignment_bottom_left(self):
        child = _FixedChild(50, 30)
        s = Stack(children=[child], alignment=StackAlignment.BOTTOM_LEFT)
        w, h = s.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == 0
        assert child.offset_y == h - 30

    def test_alignment_bottom_center(self):
        child = _FixedChild(50, 30)
        s = Stack(children=[child], alignment=StackAlignment.BOTTOM_CENTER)
        w, h = s.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == (w - 50) // 2
        assert child.offset_y == h - 30

    def test_alignment_bottom_right(self):
        child = _FixedChild(50, 30)
        s = Stack(children=[child], alignment=StackAlignment.BOTTOM_RIGHT)
        w, h = s.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == w - 50
        assert child.offset_y == h - 30


class TestPositionedBasic:
    """测试 Positioned 基本属性和默认行为"""

    def test_default_values(self):
        p = Positioned()
        assert p.top is None
        assert p.left is None
        assert p.right is None
        assert p.bottom is None
        assert p.preferred_width is None
        assert p.preferred_height is None

    def test_top_left(self):
        p = Positioned(top=10, left=20)
        assert p.top == 10
        assert p.left == 20

    def test_right_bottom(self):
        p = Positioned(right=30, bottom=40)
        assert p.right == 30
        assert p.bottom == 40

    def test_fixed_size(self):
        p = Positioned(width=100, height=50)
        assert p.preferred_width == 100
        assert p.preferred_height == 50

    def test_preferred_size_no_child(self):
        p = Positioned()
        w, h = p.get_preferred_size()
        assert w == 0
        assert h == 0

    def test_preferred_size_with_child(self):
        child = _FixedChild(80, 40)
        p = Positioned(child=child)
        w, h = p.get_preferred_size()
        assert w == 80
        assert h == 40

    def test_layout_no_child(self):
        p = Positioned()
        w, h = p.layout(BoxConstraints(0, 100, 0, 100))
        assert w == 0
        assert h == 0


class TestPositionedLayout:
    """测试 Positioned 在 Stack 中的布局功能"""

    def test_top_left_position(self):
        child = _FixedChild(50, 30)
        p = Positioned(child=child, top=10, left=15)
        s = Stack(children=[p])
        s.layout(BoxConstraints(0, 500, 0, 500))
        assert p.offset_x == 15
        assert p.offset_y == 10

    def test_right_bottom_position(self):
        child = _FixedChild(50, 30)
        p = Positioned(child=child, right=20, bottom=10)
        s = Stack(children=[p])
        w, h = s.layout(BoxConstraints(0, 300, 0, 200))
        assert p.offset_x == 300 - 50 - 20
        assert p.offset_y == 200 - 30 - 10

    def test_fixed_width_height(self):
        child = _FixedChild(100, 50)
        p = Positioned(child=child, width=80, height=40)
        s = Stack(children=[p])
        s.layout(BoxConstraints(0, 500, 0, 500))
        assert child.width == 80
        assert child.height == 40

    def test_left_right_stretch(self):
        child = _FixedChild(50, 30)
        p = Positioned(child=child, left=10, right=30)
        s = Stack(children=[p])
        s.layout(BoxConstraints(0, 200, 0, 200))
        assert child.width == 200 - 10 - 30

    def test_top_bottom_stretch(self):
        child = _FixedChild(50, 30)
        p = Positioned(child=child, top=10, bottom=50)
        s = Stack(children=[p])
        s.layout(BoxConstraints(0, 200, 0, 200))
        assert child.height == 200 - 10 - 50

    def test_multiple_positioned_in_stack(self):
        c1 = _FixedChild(50, 30)
        p1 = Positioned(child=c1, top=10, left=10)
        c2 = _FixedChild(40, 25)
        p2 = Positioned(child=c2, top=50, right=20)
        s = Stack(children=[p1, p2])
        s.layout(BoxConstraints(0, 300, 0, 200))
        assert p1.offset_x == 10
        assert p1.offset_y == 10
        assert p2.offset_x == 300 - 40 - 20
        assert p2.offset_y == 50

    def test_mixed_positioned_and_non_positioned(self):
        c1 = _FixedChild(50, 30)
        p1 = Positioned(child=c1, top=20, left=20)
        c2 = _FixedChild(100, 50)
        s = Stack(children=[c2, p1], alignment=StackAlignment.CENTER)
        w, h = s.layout(BoxConstraints(0, 300, 0, 200))
        assert p1.offset_x == 20
        assert p1.offset_y == 20
        assert c2.offset_x == (w - 100) // 2
        assert c2.offset_y == (h - 50) // 2


# ==================== Stack Positioned 重定位后深层子组件位置同步 ====================


class TestStackPositionSync:
    """Stack 中 Positioned 重定位后深层子组件绝对位置同步的回归测试

    回归场景：当容器（Stack）重新定位其子组件（Positioned，改变其 offset）时，
    Positioned 的孙组件（Column 内的 box1/box2）会得到 stale 的绝对位置。
    根因：布局期间 Positioned.layout() 先运行 child.layout()（即 Column.layout，
    在此期间 box1/box2 被 set_bounds_internal 基于 Column 的旧位置定位），
    之后才运行 child.set_bounds_internal()（更新 Column 自身位置）。
    首帧后根节点 _position_dirty=False，update_absolute_position()（不带 force）
    在根节点提前返回，永远到达不了位置 stale 的深层子组件。
    force=True 强制遍历整棵子树以修正该问题。
    """

    def _make_tree(self, left=10, top=10):
        """构建 root → Stack → Positioned(left, top) → Column([box1, box2]) 结构"""
        box1 = _FixedChild(100, 60, "box1")
        box2 = _FixedChild(100, 60, "box2")
        col = Column(
            children=[box1, box2],
            cross_axis_align="start",
            main_axis_align="start",
            spacing=0,
        )
        pos_child = Positioned(left=left, top=top, child=col)
        s = Stack(children=[pos_child])
        # root 作为根组件，模拟 Window 角色
        root = Component()
        root.add_child(s)
        return root, s, pos_child, col, box1, box2

    def _layout_root(self, root, constraints):
        """模拟 Window.layout + Window._on_paint 的布局流程"""
        for child in root._children:
            if child.visible:
                cw, ch = child.layout(constraints)
                child.set_bounds_internal(0, 0, cw, ch)

    def test_first_frame_positions_correct(self):
        """首帧布局后，深层子组件绝对位置正确"""
        root, s, pos_child, col, box1, box2 = self._make_tree(left=10, top=10)
        constraints = BoxConstraints.tight(200, 200)
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)

        # root(0,0) → Stack(0,0) → Positioned(10,10) → Column(10,10) → box1(10,10)
        assert box1.x == 10
        assert box1.y == 10

    def test_reposition_stale_without_force(self):
        """Positioned 重定位后不带 force 时深层子组件位置 stale（BUG 复现）"""
        root, s, pos_child, col, box1, box2 = self._make_tree(left=10, top=10)
        constraints = BoxConstraints.tight(200, 200)

        # 首帧
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)
        assert box1.x == 10

        # 重定位 Positioned
        pos_child.left = 30
        pos_child.top = 30
        self._layout_root(root, constraints)

        # layout 后未触发更新：pos_child.x 仍为旧缓存 10（stale）
        assert pos_child.x == 10
        # box1.x 同样 stale（基于 Column 旧 x=10）
        assert box1.x == 10

        # 不带 force：根节点 clean → 提前返回 → 深层子组件不更新
        root.update_absolute_position()
        assert box1.x == 10  # 仍 stale

    def test_reposition_fixed_with_force(self):
        """Positioned 重定位后带 force=True 时深层子组件位置正确同步（修复验证）"""
        root, s, pos_child, col, box1, box2 = self._make_tree(left=10, top=10)
        constraints = BoxConstraints.tight(200, 200)

        # 首帧
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)

        # 重定位 Positioned
        pos_child.left = 30
        pos_child.top = 30
        self._layout_root(root, constraints)
        assert box1.x == 10  # layout 后 stale

        # 带 force=True：强制遍历整棵树 → 深层子组件正确同步
        root.update_absolute_position(force=True)
        assert box1.x == 30  # 正确：Positioned.x(30) + box1.offset(0) = 30
        assert box1.y == 30  # 正确：Positioned.y(30) + box1.offset(0) = 30
        assert box2.x == 30  # 正确：Positioned.x(30) + box2.offset(0) = 30
        assert box2.y == 90  # 正确：Positioned.y(30) + box2.offset(0, 60) = 90


class TestStackHiddenChildren:
    """Stack 忽略隐藏子组件：不参与尺寸计算"""

    def test_hidden_child_does_not_affect_size(self):
        c1 = _FixedChild(100, 50)
        hidden = _FixedChild(200, 100)
        c2 = _FixedChild(50, 40)
        hidden.visible = False
        s = Stack(children=[c1, hidden, c2])
        w, h = s.layout(BoxConstraints(0, float("inf"), 0, float("inf")))
        assert w == 100
        assert h == 50

    def test_hidden_positioned_child_skipped(self):
        c1 = _FixedChild(100, 50)
        hidden = Positioned(top=0, left=0, child=_FixedChild(200, 100))
        hidden.visible = False
        s = Stack(children=[c1, hidden])
        w, h = s.layout(BoxConstraints(0, float("inf"), 0, float("inf")))
        assert w == 100
        assert h == 50

    def test_all_hidden_collapses_to_zero(self):
        hidden1 = _FixedChild(100, 50)
        hidden2 = _FixedChild(100, 50)
        hidden1.visible = False
        hidden2.visible = False
        s = Stack(children=[hidden1, hidden2])
        w, h = s.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 0

    def test_preferred_size_ignores_hidden(self):
        c1 = _FixedChild(100, 50)
        hidden = _FixedChild(300, 200)
        hidden.visible = False
        s = Stack(children=[c1, hidden])
        pw, ph = s.get_preferred_size()
        assert pw == 100
        assert ph == 50
