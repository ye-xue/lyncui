"""
Container 通用容器布局组件独立测试

测试范围：
1. 基本属性：width, height, padding, margin, color, border_* 等
2. 空子组件行为
3. 固定尺寸
4. padding 和 margin 计算
5. 5种对齐方式：CENTER, TOP_LEFT, TOP_RIGHT, BOTTOM_LEFT, BOTTOM_RIGHT
6. get_preferred_size
7. 约束边界条件
8. 枚举 setter
9. tuple 形式的 padding 和 margin
"""

from lyncui.ui import BoxConstraints, Column, Component, Container
from lyncui.ui.enums import ContainerAlignment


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


class TestContainerBasic:
    """测试 Container 基本属性和默认行为"""

    def test_default_attributes(self):
        c = Container()
        assert c.preferred_width is None
        assert c.preferred_height is None
        assert c.padding_left == 0
        assert c.padding_top == 0
        assert c.padding_right == 0
        assert c.padding_bottom == 0
        assert c.margin_left == 0
        assert c.margin_top == 0
        assert c.margin_right == 0
        assert c.margin_bottom == 0
        assert c.alignment is None

    def test_fixed_width_height(self):
        c = Container(width=200, height=150)
        assert c.preferred_width == 200
        assert c.preferred_height == 150

    def test_alignment_enum(self):
        c = Container(alignment=ContainerAlignment.TOP_LEFT)
        assert c.alignment == ContainerAlignment.TOP_LEFT

    def test_alignment_string(self):
        c = Container(alignment="bottom_right")
        assert c.alignment == ContainerAlignment.BOTTOM_RIGHT

    def test_alignment_setter(self):
        c = Container()
        c.alignment = "top_left"
        assert c.alignment == ContainerAlignment.TOP_LEFT
        c.alignment = ContainerAlignment.CENTER
        assert c.alignment == ContainerAlignment.CENTER
        c.alignment = None
        assert c.alignment is None

    def test_preferred_size_no_child_no_fixed(self):
        c = Container()
        w, h = c.get_preferred_size()
        assert w == 0
        assert h == 0

    def test_preferred_size_no_child_fixed(self):
        c = Container(width=200, height=100)
        w, h = c.get_preferred_size()
        assert w == 200
        assert h == 100

    def test_preferred_size_with_child(self):
        child = _FixedChild(100, 50)
        c = Container(child=child, padding=0, margin=0)
        w, h = c.get_preferred_size()
        assert w == 100
        assert h == 50

    def test_preferred_size_with_padding(self):
        child = _FixedChild(100, 50)
        c = Container(child=child, padding=20, margin=0)
        w, h = c.get_preferred_size()
        assert w == 100 + 20 + 20
        assert h == 50 + 20 + 20


class TestContainerLayout:
    """测试 Container 布局功能"""

    def test_layout_no_child(self):
        c = Container()
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 500
        assert h == 500
        assert c.width == w
        assert c.height == h

    def test_layout_no_child_only_height(self):
        c = Container(height=40)
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 500
        assert h == 40
        assert c.width == w
        assert c.height == h

    def test_layout_no_child_only_width(self):
        c = Container(width=200)
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 200
        assert h == 500
        assert c.width == w
        assert c.height == h

    def test_layout_no_child_fixed(self):
        c = Container(width=200, height=100)
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 200
        assert h == 100
        assert c.width == w
        assert c.height == h

    def test_layout_with_child(self):
        child = _FixedChild(100, 50)
        c = Container(child=child, padding=0, margin=0, alignment=ContainerAlignment.CENTER)
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 100
        assert h == 50
        assert c.width == w
        assert c.height == h
        assert child.offset_x == 0
        assert child.offset_y == 0

    def test_layout_with_fixed_size(self):
        child = _FixedChild(100, 50)
        c = Container(child=child, width=300, height=200, padding=0, margin=0)
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 300
        assert h == 200

    def test_layout_constrained_by_parent(self):
        child = _FixedChild(500, 300)
        c = Container(child=child, padding=0, margin=0)
        w, h = c.layout(BoxConstraints(0, 300, 0, 200))
        assert w <= 300
        assert h <= 200


class TestContainerPadding:
    """测试 Container 内边距"""

    def test_int_padding(self):
        child = _FixedChild(100, 50)
        c = Container(child=child, padding=20, margin=0, alignment=ContainerAlignment.CENTER)
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 100 + 40
        assert h == 50 + 40
        assert child.offset_x == 20
        assert child.offset_y == 20

    def test_tuple_padding(self):
        child = _FixedChild(100, 50)
        c = Container(child=child, padding=(5, 10, 15, 20), margin=0, alignment=ContainerAlignment.CENTER)
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert c.padding_left == 5
        assert c.padding_top == 10
        assert c.padding_right == 15
        assert c.padding_bottom == 20
        assert w == 100 + 5 + 15
        assert h == 50 + 10 + 20
        assert child.offset_x == 5
        assert child.offset_y == 10

    def test_padding_constrains_child(self):
        child = _FixedChild(500, 50)
        c = Container(child=child, padding=30, margin=0)
        c.layout(BoxConstraints(0, 200, 0, 500))
        assert child.width <= 200 - 30 - 30


class TestContainerMargin:
    """测试 Container 外边距"""

    def test_int_margin(self):
        child = _FixedChild(100, 50)
        c = Container(child=child, padding=0, margin=15, alignment=ContainerAlignment.CENTER)
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 100 + 30
        assert h == 50 + 30

    def test_tuple_margin(self):
        child = _FixedChild(100, 50)
        c = Container(child=child, padding=0, margin=(10, 20, 30, 40), alignment=ContainerAlignment.CENTER)
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert c.margin_left == 10
        assert c.margin_top == 20
        assert c.margin_right == 30
        assert c.margin_bottom == 40
        assert w == 100 + 10 + 30
        assert h == 50 + 20 + 40

    def test_padding_and_margin_combined(self):
        child = _FixedChild(100, 50)
        c = Container(child=child, padding=10, margin=20, alignment=ContainerAlignment.CENTER)
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 100 + 20 + 40
        assert h == 50 + 20 + 40
        # 内容同时偏移 margin + padding（margin 只缩背景、不移动内容属历史 bug）
        assert child.offset_x == 30
        assert child.offset_y == 30


class TestContainerAlignment:
    """测试 Container 对齐方式"""

    def test_align_center(self):
        child = _FixedChild(50, 30)
        c = Container(child=child, width=200, height=150, padding=0, margin=0, alignment=ContainerAlignment.CENTER)
        c.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == (200 - 50) // 2
        assert child.offset_y == (150 - 30) // 2

    def test_align_top_left(self):
        child = _FixedChild(50, 30)
        c = Container(child=child, width=200, height=150, padding=0, margin=0, alignment=ContainerAlignment.TOP_LEFT)
        c.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 0
        assert child.offset_y == 0

    def test_align_top_right(self):
        child = _FixedChild(50, 30)
        c = Container(child=child, width=200, height=150, padding=0, margin=0, alignment=ContainerAlignment.TOP_RIGHT)
        c.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 200 - 50
        assert child.offset_y == 0

    def test_align_bottom_left(self):
        child = _FixedChild(50, 30)
        c = Container(child=child, width=200, height=150, padding=0, margin=0, alignment=ContainerAlignment.BOTTOM_LEFT)
        c.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 0
        assert child.offset_y == 150 - 30

    def test_align_bottom_right(self):
        child = _FixedChild(50, 30)
        c = Container(
            child=child, width=200, height=150, padding=0, margin=0, alignment=ContainerAlignment.BOTTOM_RIGHT
        )
        c.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 200 - 50
        assert child.offset_y == 150 - 30

    def test_align_top_center(self):
        child = _FixedChild(50, 30)
        c = Container(child=child, width=200, height=150, padding=0, margin=0, alignment=ContainerAlignment.TOP_CENTER)
        c.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == (200 - 50) // 2
        assert child.offset_y == 0

    def test_align_center_left(self):
        child = _FixedChild(50, 30)
        c = Container(child=child, width=200, height=150, padding=0, margin=0, alignment=ContainerAlignment.CENTER_LEFT)
        c.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 0
        assert child.offset_y == (150 - 30) // 2

    def test_align_center_right(self):
        child = _FixedChild(50, 30)
        c = Container(
            child=child, width=200, height=150, padding=0, margin=0, alignment=ContainerAlignment.CENTER_RIGHT
        )
        c.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 200 - 50
        assert child.offset_y == (150 - 30) // 2

    def test_align_bottom_center(self):
        child = _FixedChild(50, 30)
        c = Container(
            child=child, width=200, height=150, padding=0, margin=0, alignment=ContainerAlignment.BOTTOM_CENTER
        )
        c.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == (200 - 50) // 2
        assert child.offset_y == 150 - 30

    def test_align_with_padding(self):
        child = _FixedChild(50, 30)
        c = Container(
            child=child, width=200, height=150, padding=(10, 20, 30, 40), alignment=ContainerAlignment.TOP_LEFT
        )
        c.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 10
        assert child.offset_y == 20


class TestContainerConstraints:
    """测试 Container 在各种约束下的行为"""

    def test_tight_constraints(self):
        child = _FixedChild(100, 50)
        c = Container(child=child, padding=0, margin=0)
        w, h = c.layout(BoxConstraints.tight(200, 150))
        assert w == 200
        assert h == 150

    def test_min_constraints(self):
        child = _FixedChild(50, 30)
        c = Container(child=child, padding=0, margin=0)
        w, h = c.layout(BoxConstraints(200, 500, 100, 500))
        assert w >= 200
        assert h >= 100

    def test_fixed_size_less_than_child(self):
        child = _FixedChild(300, 200)
        c = Container(child=child, width=150, height=100, padding=0, margin=0)
        c.layout(BoxConstraints(0, 500, 0, 500))
        assert child.width <= 150
        assert child.height <= 100

    def test_padding_with_tight_constraints(self):
        child = _FixedChild(100, 50)
        c = Container(child=child, padding=30, margin=0)
        c.layout(BoxConstraints.tight(100, 100))
        assert child.width <= 100 - 60
        assert child.height <= 100 - 60


class TestContainerAlignmentPositionSync:
    """Container 对齐方式变化后深层子组件绝对位置同步测试

    回归 Container.alignment 变化时的位置同步 bug：
    布局期间 child.layout() 先于 child.set_bounds_internal() 运行，导致孙组件基于
    child 旧位置定位 → stale。首帧后 root._position_dirty=False，
    update_absolute_position()（不带 force）在根节点提前返回，无法到达 stale 孙组件。
    布局树：root → Container(width=200, height=200, alignment=X) → Column → [box1, box2]
    """

    def _make_tree(self, alignment=ContainerAlignment.CENTER):
        """构建 root → Container(200x200, alignment) → Column([box1, box2]) 结构"""
        box1 = _FixedChild(100, 60, "box1")
        box2 = _FixedChild(100, 60, "box2")
        col = Column(
            children=[box1, box2],
            cross_axis_align="start",
            main_axis_align="start",
            spacing=0,
            main_axis_size="min",
        )
        container = Container(
            child=col, width=200, height=200, padding=0, margin=0, alignment=alignment
        )
        # root 作为根组件，模拟 Window 角色
        root = Component()
        root.add_child(container)
        return root, container, col, box1, box2

    def _layout_root(self, root, constraints):
        """模拟 Window 布局流程：遍历 root._children，先 layout 再 set_bounds_internal"""
        for child in root._children:
            if child.visible:
                cw, ch = child.layout(constraints)
                child.set_bounds_internal(0, 0, cw, ch)

    def test_first_frame_positions_correct(self):
        """首帧布局后，深层子组件绝对位置正确"""
        root, container, col, box1, box2 = self._make_tree(ContainerAlignment.CENTER)
        constraints = BoxConstraints.tight(200, 200)
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)

        # Container(0,0) → Column(50,40) → box1(50,40), box2(50,100)
        assert box1.x == 50
        assert box1.y == 40
        assert box2.x == 50
        assert box2.y == 100

    def test_alignment_change_stale_without_force(self):
        """对齐方式变化后不带 force 时深层子组件位置 stale（BUG 复现）"""
        root, container, col, box1, box2 = self._make_tree(ContainerAlignment.CENTER)
        constraints = BoxConstraints.tight(200, 200)

        # 首帧
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)

        # 切换对齐方式（触发 request_layout）
        container.alignment = ContainerAlignment.BOTTOM_RIGHT
        self._layout_root(root, constraints)

        # layout 后未触发更新：col.x 仍为旧缓存 50（stale）
        assert col.x == 50
        # 但 box1.x 仍为 50（stale：基于 Column 旧 x=50）
        assert box1.x == 50

        # 不带 force：根节点 clean → 提前返回 → 深层子组件不更新
        root.update_absolute_position()
        assert box1.x == 50  # 仍 stale

    def test_alignment_change_fixed_with_force(self):
        """对齐方式变化后带 force=True 时深层子组件位置正确同步（修复验证）"""
        root, container, col, box1, box2 = self._make_tree(ContainerAlignment.CENTER)
        constraints = BoxConstraints.tight(200, 200)

        # 首帧
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)

        # 切换对齐方式
        container.alignment = ContainerAlignment.BOTTOM_RIGHT
        self._layout_root(root, constraints)

        # 带 force=True：强制遍历整棵树 → 深层子组件正确同步
        root.update_absolute_position(force=True)
        # Column(100,80) + box1(0,0) = (100,80)
        assert box1.x == 100
        assert box1.y == 80
        # Column(100,80) + box2(0,60) = (100,140)
        assert box2.x == 100
        assert box2.y == 140


class TestContainerHiddenChild:
    """Container 子组件隐藏时收缩为无子组件状态"""

    def test_hidden_child_same_as_no_child(self):
        hidden = _FixedChild(100, 50)
        hidden.visible = False
        c_empty = Container(width=60, height=40)
        c_hidden = Container(width=60, height=40, child=hidden)
        w1, h1 = c_empty.layout(BoxConstraints(0, 500, 0, 500))
        w2, h2 = c_hidden.layout(BoxConstraints(0, 500, 0, 500))
        assert (w2, h2) == (w1, h1) == (60, 40)

    def test_hidden_child_keeps_preferred_size(self):
        hidden = _FixedChild(100, 50)
        hidden.visible = False
        c = Container(width=60, height=40, child=hidden)
        pw, ph = c.get_preferred_size()
        assert pw == 60
        assert ph == 40


class TestContainerBorder:
    """边框绘制：必须在子组件之后画，否则会被子组件背景覆盖（圆角处断线）。"""

    def test_child_bounds_unaffected_by_border(self):
        child = _FixedChild(100, 50)
        c = Container(width=120, height=80, border_width=2, child=child)
        c.layout(BoxConstraints(0, 500, 0, 500))

        assert (c.width, c.height) == (120, 80)
        # border 不占据布局（装饰层语义）：子组件仍从 (0,0) 填满内容盒
        assert (child.offset_x, child.offset_y) == (0, 0)
        assert (child.width, child.height) == (120, 80)

    def test_border_drawn_after_child(self):
        from lyncui.core import Color, Rect
        from lyncui.platform.headless import HeadlessGraphicsContext

        class _PaintingChild(Component):
            def layout(self, constraints):
                self.width = 50
                self.height = 30
                return (50, 30)

            def render(self, context):
                context.draw_rectangle(Rect(0, 0, 10, 10), fill_color=Color.from_hex("#00FF00"))

        border_color = Color.from_hex("#FF0000")
        child = _PaintingChild()
        c = Container(width=100, height=60, border_width=1, border_color=border_color, child=child)
        c.layout(BoxConstraints(0, 500, 0, 500))
        ctx = HeadlessGraphicsContext()
        c.paint(ctx)

        child_index = next(
            i
            for i, call in enumerate(ctx.calls)
            if call["method"] == "draw_rectangle" and call["fill"] == Color.from_hex("#00FF00")
        )
        border_index = next(
            i
            for i, call in enumerate(ctx.calls)
            if call["method"] == "draw_rectangle" and call["border"] == border_color
        )
        assert child_index < border_index, "边框必须在子组件之后绘制，否则会被子背景覆盖"
