"""
ListView 普通模式独立测试

测试范围：
1. 基本属性：spacing, padding, scroll_direction 等
2. 空列表
3. 单个/多个子组件垂直排列
4. 滚动行为：scroll_offset, max_scroll
5. scrollbar 模式
6. 枚举 setter
7. 边界条件
8. 滚动后深层子组件绝对位置同步（回归 demo_icons.py 重叠 bug）
"""

from lyncui.core.events import EventType, MouseEvent, MouseInputEvent
from lyncui.ui import (
    BoxConstraints,
    Column,
    Component,
    ListView,
    ScrollbarMode,
    ScrollDirection,
    ScrollPhysics,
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


class TestListViewBasic:
    """测试 ListView 基本属性和默认行为"""

    def test_default_scroll_direction(self):
        lv = ListView(scrollbar_mode="never")
        assert lv.scroll_direction == ScrollDirection.VERTICAL

    def test_default_physics(self):
        lv = ListView(scrollbar_mode="never")
        assert lv.physics == ScrollPhysics.CLAMPING

    def test_default_scrollbar_mode(self):
        lv = ListView()
        assert lv.scrollbar_mode == ScrollbarMode.THUMB_ONLY

    def test_enum_setters(self):
        lv = ListView(scrollbar_mode="never")
        lv.scroll_direction = "horizontal"
        assert lv.scroll_direction == ScrollDirection.HORIZONTAL
        lv.scroll_direction = ScrollDirection.VERTICAL
        assert lv.scroll_direction == ScrollDirection.VERTICAL
        lv.scrollbar_mode = "always"
        assert lv.scrollbar_mode == ScrollbarMode.ALWAYS

    def test_child_keyword(self):
        child = _FixedChild(100, 50)
        lv = ListView(child=child, scrollbar_mode="never")
        assert len(lv.children) >= 1


class TestListViewLayout:
    """测试 ListView 普通模式布局"""

    def test_empty(self):
        lv = ListView(scrollbar_mode="never")
        w, h = lv.layout(BoxConstraints(0, 500, 0, 500))
        assert w >= 0
        assert h >= 0

    def test_single_child(self):
        child = _FixedChild(100, 50)
        lv = ListView(children=[child], scrollbar_mode="never", padding=0, spacing=0)
        lv.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 0
        assert child.offset_y == 0

    def test_multiple_children_vertical(self):
        c1 = _FixedChild(100, 30, "c1")
        c2 = _FixedChild(80, 40, "c2")
        lv = ListView(children=[c1, c2], spacing=10, padding=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 500, 0, 500))
        assert c1.offset_y == 0
        assert c2.offset_y == 30 + 10

    def test_with_spacing(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 40)
        lv = ListView(children=[c1, c2], spacing=20, padding=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 500, 0, 500))
        assert c2.offset_y == 30 + 20

    def test_with_padding(self):
        child = _FixedChild(100, 50)
        lv = ListView(children=[child], padding=30, spacing=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 30
        assert child.offset_y == 30

    def test_width_matches_max_child_width(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(150, 40)
        lv = ListView(children=[c1, c2], spacing=0, padding=0, scrollbar_mode="never")
        w, h = lv.layout(BoxConstraints(0, 500, 0, 500))
        assert w >= 100


class TestListViewScroll:
    """测试 ListView 滚动功能"""

    def test_calculates_max_scroll(self):
        c1 = _FixedChild(100, 200, "c1")
        c2 = _FixedChild(100, 200, "c2")
        lv = ListView(children=[c1, c2], spacing=0, padding=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 500, 0, 100))
        assert lv.max_scroll > 0

    def test_scroll_offset_affects_children(self):
        c1 = _FixedChild(100, 200, "c1")
        c2 = _FixedChild(100, 200, "c2")
        lv = ListView(children=[c1, c2], spacing=0, padding=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 500, 0, 100))
        lv.scroll_offset = 50
        lv.layout(BoxConstraints(0, 500, 0, 100))
        assert c1.offset_y == -50

    def test_max_scroll_no_scrollbar(self):
        c1 = _FixedChild(100, 200)
        lv = ListView(children=[c1], spacing=0, padding=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 500, 0, 500))
        assert lv.max_scroll == 0

    def test_max_scroll_with_content_overflow(self):
        items = [_FixedChild(100, 100) for _ in range(10)]
        lv = ListView(children=items, spacing=0, padding=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 500, 0, 200))
        expected_total = 10 * 100
        assert lv.max_scroll == expected_total - 200

    def test_scrollbar_mode_never_no_scrollbar(self):
        lv = ListView(scrollbar_mode="never")
        assert lv.scrollbar is None

    def test_scrollbar_mode_not_never_adds_scrollbar(self):
        lv = ListView(scrollbar_mode="always")
        assert lv.scrollbar is not None

    def test_scrollbar_mode_thumb_only_adds_scrollbar(self):
        lv = ListView(scrollbar_mode="thumb_only")
        assert lv.scrollbar is not None


class TestListViewShiftWheel:
    def test_horizontal_list_shift_wheel_scrolls(self):
        child = _FixedChild(800, 50)
        lv = ListView(children=[child], scroll_direction="horizontal", scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 300, 0, 200))
        assert lv.max_scroll == 500

        event = MouseInputEvent(
            EventType.MOUSE_WHEEL, MouseEvent(10, 10, wheel_delta=-120, shift=True)
        )
        lv._handle_mouse_wheel(event)
        assert lv.scroll_offset == 40


class TestListViewShrinkWrap:
    """测试 shrink_wrap 自适应内容高度"""

    def test_default_shrink_wrap_is_false(self):
        lv = ListView(scrollbar_mode="never")
        assert lv.shrink_wrap is False

    def test_shrink_wrap_property_setter(self):
        lv = ListView(scrollbar_mode="never")
        lv.shrink_wrap = True
        assert lv.shrink_wrap is True

    def test_shrink_wrap_false_overflow_max_scroll(self):
        items = [_FixedChild(100, 60) for _ in range(5)]
        lv = ListView(children=items, spacing=0, padding=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 500, 0, 100))
        assert lv.max_scroll > 0
        assert lv.max_scroll == 5 * 60 - 100

    def test_shrink_wrap_true_overflow_max_scroll_zero(self):
        items = [_FixedChild(100, 60) for _ in range(5)]
        lv = ListView(children=items, spacing=0, padding=0, scrollbar_mode="never", shrink_wrap=True)
        lv.layout(BoxConstraints(0, 500, 0, 100))
        assert lv.max_scroll == 0

    def test_shrink_wrap_false_no_overflow_max_scroll_zero(self):
        items = [_FixedChild(100, 30) for _ in range(2)]
        lv = ListView(children=items, spacing=0, padding=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 500, 0, 100))
        assert lv.max_scroll == 0

    def test_shrink_wrap_true_unbounded_returns_content_height(self):
        items = [_FixedChild(100, 40) for _ in range(3)]
        lv = ListView(children=items, spacing=10, padding=0, scrollbar_mode="never", shrink_wrap=True)
        w, h = lv.layout(BoxConstraints.expand())
        assert h == 3 * 40 + 2 * 10

    def test_shrink_wrap_false_unbounded_returns_content_height(self):
        items = [_FixedChild(100, 40) for _ in range(3)]
        lv = ListView(children=items, spacing=10, padding=0, scrollbar_mode="never")
        w, h = lv.layout(BoxConstraints.expand())
        assert h == 3 * 40 + 2 * 10


class TestListViewEdgeCases:
    """测试边界条件"""

    def test_zero_spacing(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 40)
        lv = ListView(children=[c1, c2], spacing=0, padding=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 500, 0, 500))
        assert c2.offset_y == 30

    def test_narrow_constraints(self):
        child = _FixedChild(500, 50)
        lv = ListView(children=[child], scrollbar_mode="never", padding=0, spacing=0)
        lv.layout(BoxConstraints(0, 200, 0, 500))
        assert child.width <= 200

    def test_infinite_constraints(self):
        c1 = _FixedChild(100, 30)
        c2 = _FixedChild(100, 40)
        lv = ListView(children=[c1, c2], spacing=0, padding=0, scrollbar_mode="never")
        w, h = lv.layout(BoxConstraints.expand())
        assert h == 30 + 40

    def test_scroll_bakes_offset_into_child_offset_y(self):
        # scroll_offset 不再通过 get_child_offset() 暴露；ListView.layout 会把它
        # 烤进子组件的 offset_y（current_y - scroll_offset），从而 update_absolute_position
        # 走 parent.x + offset_x 路径即可得到正确的绝对坐标。
        c1 = _FixedChild(100, 200)
        lv = ListView(children=[c1], spacing=0, padding=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 500, 0, 100))
        lv.scroll_offset = 50
        lv.layout(BoxConstraints(0, 500, 0, 100))
        assert c1.offset_y < 0


# ==================== 滚动后深层子组件绝对位置同步 ====================


class TestScrollDeepPositionSync:
    """滚动后深层子组件绝对位置同步测试

    回归 demo_icons.py 中滚动鼠标滚轮时内容重叠的问题。
    根因：ListView 滚动后 Column.set_bounds_internal 更新 Column.offset_y，
    但 Column 的子组件在 Column.layout 期间已基于 Column 旧 y 定位（layout 顺序：
    child.layout → child.set_bounds_internal → parent.set_bounds_internal）。
    首帧后根节点 _position_dirty=False，update_absolute_position() 提前返回，
    无法到达位置 stale 的深层子组件。force=True 强制遍历修复之。
    """

    def _make_tree(self):
        """构建 root → ListView → Column → [box1, box2] 结构"""
        box1 = _FixedChild(100, 60, "box1")
        box2 = _FixedChild(100, 60, "box2")
        col = Column(children=[box1, box2], cross_axis_align="start", main_axis_align="start", spacing=0)
        lv = ListView(children=[col], spacing=0, padding=0, scrollbar_mode="never")
        # root 作为根组件，模拟 Window 角色
        root = Component()
        root.add_child(lv)
        return root, lv, col, box1, box2

    def _layout_root(self, root, constraints):
        """模拟 Window.layout + Window._on_paint 的布局流程"""
        for child in root._children:
            if child.visible:
                cw, ch = child.layout(constraints)
                child.set_bounds_internal(0, 0, cw, ch)

    def test_first_frame_positions_correct(self):
        """首帧布局后，深层子组件绝对位置正确"""
        root, lv, col, box1, box2 = self._make_tree()
        constraints = BoxConstraints(0, 400, 0, 200)
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)

        # root(0,0) → lv(0,0) → col(0,0) → box1(0,0), box2(0,60)
        assert box1.x == 0 and box1.y == 0
        assert box2.x == 0 and box2.y == 60

    def test_scroll_stale_without_force(self):
        """滚动后不带 force 时深层子组件位置 stale（BUG 复现）"""
        root, lv, col, box1, box2 = self._make_tree()
        constraints = BoxConstraints(0, 400, 0, 200)

        # 首帧
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)
        assert box1.y == 0
        assert box2.y == 60

        # 滚动
        lv.scroll_offset = 50
        self._layout_root(root, constraints)
        # x/y 为惰性缓存：layout 后未触发更新 → col.y 仍为旧缓存 0
        # （col.offset_y 已更新为 -50，但绝对坐标需 update_absolute_position 重算）
        assert col.y == 0
        assert box1.y == 0  # stale: 基于 col 旧 y(0)
        assert box2.y == 60  # stale: 基于 col 旧 y(0)

        # 不带 force：根节点 clean → 提前返回 → 深层子组件不更新
        root.update_absolute_position()
        assert box1.y == 0  # 仍 stale
        assert box2.y == 60  # 仍 stale

    def test_scroll_fixed_with_force(self):
        """滚动后带 force=True 时深层子组件位置正确同步（修复验证）"""
        root, lv, col, box1, box2 = self._make_tree()
        # 视口 100 < 内容 120：滚动偏移 50 会被钳制到 20（钳制后再定位）
        constraints = BoxConstraints(0, 400, 0, 100)

        # 首帧
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)

        # 滚动
        lv.scroll_offset = 50
        self._layout_root(root, constraints)
        assert box1.y == 0  # layout 后 stale

        # 带 force=True：强制遍历整棵树 → 深层子组件正确同步
        root.update_absolute_position(force=True)
        assert box1.y == -20  # 正确：col.y(-20) + box1.offset(0)
        assert box2.y == 40  # 正确：col.y(-20) + box2.offset(60) = 40


class TestHorizontalScrollDeepPositionSync:
    """水平滚动后深层子组件绝对位置同步测试

    回归水平 ListView 滚动时内容重叠的问题，与垂直滚动共享同一根因。
    布局顺序：child.layout → child.set_bounds_internal → parent.set_bounds_internal，
    导致 child 的子组件（孙组件）基于 child 旧 x 定位 → stale。
    """

    def _make_tree(self):
        """构建 root → ListView(水平) → Column → [box1, box2] 结构"""
        box1 = _FixedChild(100, 60, "box1")
        box2 = _FixedChild(100, 60, "box2")
        col = Column(children=[box1, box2], cross_axis_align="start", main_axis_align="start", spacing=0)
        lv = ListView(
            children=[col], spacing=0, padding=0, scrollbar_mode="never",
            scroll_direction="horizontal",
        )
        root = Component()
        root.add_child(lv)
        return root, lv, col, box1, box2

    def _layout_root(self, root, constraints):
        for child in root._children:
            if child.visible:
                cw, ch = child.layout(constraints)
                child.set_bounds_internal(0, 0, cw, ch)

    def test_horizontal_scroll_stale_without_force(self):
        """水平滚动后不带 force 时深层子组件 x 位置 stale（BUG 复现）"""
        root, lv, col, box1, box2 = self._make_tree()
        constraints = BoxConstraints(0, 200, 0, 100)

        # 首帧
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)
        assert box1.x == 0
        assert box2.x == 0  # Column 交叉轴 START，box2.x = col.x + 0

        # 水平滚动
        lv.scroll_offset = 50
        self._layout_root(root, constraints)
        # x/y 为惰性缓存：layout 后未触发更新 → col.x 仍为旧缓存 0
        assert col.x == 0
        assert box1.x == 0  # stale: 基于 col 旧 x(0)

        # 不带 force：根节点 clean → 提前返回
        root.update_absolute_position()
        assert box1.x == 0  # 仍 stale

    def test_horizontal_scroll_fixed_with_force(self):
        """水平滚动后带 force=True 时深层子组件 x 位置正确同步（修复验证）"""
        root, lv, col, box1, box2 = self._make_tree()
        # 视口 50 < 内容 100：滚动偏移 50 有效
        constraints = BoxConstraints(0, 50, 0, 200)

        # 首帧
        self._layout_root(root, constraints)
        root.update_absolute_position(force=True)

        # 水平滚动
        lv.scroll_offset = 50
        self._layout_root(root, constraints)
        assert box1.x == 0  # layout 后 stale

        # 带 force=True
        root.update_absolute_position(force=True)
        assert box1.x == -50  # 正确：col.x(-50) + box1.offset(0)
        assert box2.x == -50  # 正确：col.x(-50) + box2.offset(0)


class TestListViewHiddenChildren:
    """ListView 忽略隐藏子组件：不占滚动内容高度、不计入间距"""

    def test_hidden_child_does_not_occupy_space(self):
        c1 = _FixedChild(100, 50)
        hidden = _FixedChild(100, 50)
        c2 = _FixedChild(100, 50)
        hidden.visible = False
        lv = ListView(children=[c1, hidden, c2], spacing=10, padding=0, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 300, 0, 500))
        assert c2.offset_y == 50 + 10
        assert lv._content_size == 50 + 10 + 50

    def test_all_hidden_collapses_to_padding(self):
        hidden1 = _FixedChild(100, 50)
        hidden2 = _FixedChild(100, 50)
        hidden1.visible = False
        hidden2.visible = False
        lv = ListView(children=[hidden1, hidden2], spacing=10, padding=10, scrollbar_mode="never")
        lv.layout(BoxConstraints(0, 300, 0, 500))
        assert lv._content_size == 20

    def test_preferred_size_ignores_hidden(self):
        c1 = _FixedChild(100, 50)
        hidden = _FixedChild(100, 200)
        c2 = _FixedChild(100, 50)
        hidden.visible = False
        lv = ListView(children=[c1, hidden, c2], spacing=10, padding=0, scrollbar_mode="never")
        pw, ph = lv.get_preferred_size()
        assert pw == 100
        assert ph == 50 + 10 + 50


# ==================== 滚动条 overlay：不占布局空间 ====================


class TestScrollbarOverlay:
    """滚动条 overlay 模式：覆盖在内容上，不挤占子组件空间

    行为变更：此前垂直模式子组件可用宽度减去 fixed_size(8)、
    水平模式子组件可用高度减去 fixed_size 且 total_height += 8。
    现统一为 overlay——滚动条贴视口右缘/底部覆盖绘制，不参与空间分配。
    """

    def test_vertical_scrollbar_does_not_reserve_width(self):
        child = _FixedChild(493, 50)
        lv = ListView(children=[child], spacing=0, padding=0, scrollbar_mode="always")
        lv.layout(BoxConstraints(0, 500, 0, 400))
        assert child.width == 493

    def test_vertical_scrollbar_overlays_right_edge(self):
        child = _FixedChild(100, 800)
        lv = ListView(children=[child], spacing=0, padding=0, scrollbar_mode="always")
        lv.layout(BoxConstraints(0, 500, 0, 400))
        assert lv.scrollbar.offset_x == 500 - 8
        assert lv.scrollbar.offset_y == 0
        assert lv.scrollbar.height == 400

    def test_horizontal_scrollbar_does_not_reserve_height(self):
        child = _FixedChild(100, 93)
        lv = ListView(
            children=[child], spacing=0, padding=0, scrollbar_mode="always", scroll_direction="horizontal"
        )
        lv.layout(BoxConstraints(0, 500, 0, 100))
        assert child.height == 93
        assert lv.scrollbar.offset_y == 100 - 8

    def test_horizontal_total_height_not_increased(self):
        child = _FixedChild(300, 50)
        lv = ListView(
            children=[child], spacing=0, padding=0, scrollbar_mode="always", scroll_direction="horizontal"
        )
        w, h = lv.layout(BoxConstraints(0, 500, 0, 100))
        assert h == 50

    def test_no_scroll_no_dead_strip(self):
        """内容不溢出时滚动条不参与命中，避免右侧 8px 死区遮挡内容"""
        child = _FixedChild(100, 50)
        lv = ListView(children=[child], spacing=0, padding=0, scrollbar_mode="always")
        lv.layout(BoxConstraints(0, 500, 0, 400))
        assert lv.max_scroll == 0
        result = lv.find_component_at(496, 10)
        assert result is not lv.scrollbar
        assert result is lv

    def test_scrollable_strip_hits_scrollbar(self):
        child = _FixedChild(100, 800)
        lv = ListView(children=[child], spacing=0, padding=0, scrollbar_mode="always")
        lv.layout(BoxConstraints(0, 500, 0, 400))
        result = lv.find_component_at(496, 10)
        assert result is lv.scrollbar
