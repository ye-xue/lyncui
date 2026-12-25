"""
SizedBox 固定尺寸容器独立测试

测试范围：
1. 基本属性：fixed_width, fixed_height
2. 无子组件时的固定尺寸行为
3. 有子组件时的固定尺寸约束
4. 仅固定宽度
5. 仅固定高度
6. 作为水平/垂直间距使用
7. 子组件居中行为
8. get_preferred_size
9. 约束边界条件
"""

from lyncui.ui import BoxConstraints, Component, SizedBox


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


class TestSizedBoxBasic:
    """测试 SizedBox 基本属性和默认行为"""

    def test_fixed_width_height(self):
        box = SizedBox(width=200, height=100)
        assert box.preferred_width == 200
        assert box.preferred_height == 100

    def test_width_only(self):
        box = SizedBox(width=150)
        assert box.preferred_width == 150
        assert box.preferred_height is None

    def test_height_only(self):
        box = SizedBox(height=80)
        assert box.preferred_width is None
        assert box.preferred_height == 80

    def test_no_dimensions(self):
        box = SizedBox()
        assert box.preferred_width is None
        assert box.preferred_height is None

    def test_preferred_size_no_child_no_fixed(self):
        box = SizedBox()
        w, h = box.get_preferred_size()
        assert w == 0
        assert h == 0

    def test_preferred_size_no_child_fixed(self):
        box = SizedBox(width=200, height=100)
        w, h = box.get_preferred_size()
        assert w == 200
        assert h == 100

    def test_preferred_size_with_child_passthrough(self):
        child = _FixedChild(100, 50)
        box = SizedBox(child=child)
        w, h = box.get_preferred_size()
        assert w == 100
        assert h == 50

    def test_preferred_size_with_child_fixed_override(self):
        child = _FixedChild(100, 50)
        box = SizedBox(width=200, height=100, child=child)
        w, h = box.get_preferred_size()
        assert w == 200
        assert h == 100


class TestSizedBoxLayout:
    """测试 SizedBox 布局功能"""

    def test_no_child_no_fixed(self):
        box = SizedBox()
        w, h = box.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 0

    def test_no_child_fixed(self):
        box = SizedBox(width=100, height=50)
        w, h = box.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 100
        assert h == 50

    def test_fixed_size_with_child(self):
        child = _FixedChild(50, 30)
        box = SizedBox(width=200, height=100, child=child)
        w, h = box.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 200
        assert h == 100
        assert child.width <= 200
        assert child.height <= 100

    def test_width_only_with_child(self):
        child = _FixedChild(80, 40)
        box = SizedBox(width=150, child=child)
        w, h = box.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 150
        assert h == 40

    def test_height_only_with_child(self):
        child = _FixedChild(80, 40)
        box = SizedBox(height=100, child=child)
        w, h = box.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 80
        assert h == 100

    def test_child_centered_in_fixed_box(self):
        child = _FixedChild(50, 30)
        box = SizedBox(width=200, height=100, child=child)
        box.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == (200 - child.width) // 2
        assert child.offset_y == (100 - child.height) // 2

    def test_child_not_centered_when_no_fixed_width(self):
        child = _FixedChild(50, 30)
        box = SizedBox(height=100, child=child)
        box.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_x == 0

    def test_child_not_centered_when_no_fixed_height(self):
        child = _FixedChild(50, 30)
        box = SizedBox(width=200, child=child)
        box.layout(BoxConstraints(0, 500, 0, 500))
        assert child.offset_y == 0


class TestSizedBoxAsSpacer:
    """测试作为间距使用"""

    def test_vertical_spacer(self):
        box = SizedBox(height=20)
        w, h = box.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 20

    def test_horizontal_spacer(self):
        box = SizedBox(width=10)
        w, h = box.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 10
        assert h == 0


class TestSizedBoxConstraints:
    """测试约束边界条件"""

    def test_fixed_size_respects_parent_constraints(self):
        child = _FixedChild(50, 30)
        box = SizedBox(width=500, height=300, child=child)
        w, h = box.layout(BoxConstraints(0, 200, 0, 150))
        assert w <= 200
        assert h <= 150

    def test_child_larger_than_fixed(self):
        child = _FixedChild(300, 200)
        box = SizedBox(width=100, height=50, child=child)
        box.layout(BoxConstraints(0, 500, 0, 500))
        assert child.width <= 100
        assert child.height <= 50

    def test_child_smaller_than_fixed(self):
        child = _FixedChild(50, 30)
        box = SizedBox(width=200, height=150, child=child)
        box.layout(BoxConstraints(0, 500, 0, 500))
        assert child.width <= 200
        assert child.height <= 150

    def test_tight_constraints(self):
        child = _FixedChild(50, 30)
        box = SizedBox(width=200, height=100, child=child)
        w, h = box.layout(BoxConstraints.tight(300, 200))
        assert w == 300
        assert h == 200

    def test_min_constraints(self):
        child = _FixedChild(100, 50)
        box = SizedBox(child=child)
        w, h = box.layout(BoxConstraints(200, 500, 100, 500))
        assert w >= 200
        assert h >= 100

    def test_no_child_min_constraints(self):
        box = SizedBox(width=100, height=50)
        w, h = box.layout(BoxConstraints(200, 500, 100, 500))
        assert w >= 200
        assert h >= 100


class TestSizedBoxHiddenChild:
    """SizedBox 子组件隐藏时保留固定尺寸，未设定维度收缩为 0"""

    def test_hidden_child_keeps_fixed_size(self):
        hidden = _FixedChild(50, 30)
        hidden.visible = False
        box = SizedBox(width=200, height=100, child=hidden)
        w, h = box.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 200
        assert h == 100

    def test_hidden_child_unset_dimension_collapses(self):
        hidden = _FixedChild(50, 30)
        hidden.visible = False
        box = SizedBox(width=200, child=hidden)
        w, h = box.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 200
        assert h == 0
