"""
Center 居中布局组件独立测试

测试范围：
1. 基本属性：child 传入
2. 空子组件行为
3. 子组件水平/垂直居中定位
4. get_preferred_size
5. 约束边界条件：tight constraints、min constraints、expand、超大子组件
"""

import pytest

from lyncui.ui import Align, Alignment, BoxConstraints, Center, Component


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


class TestCenterBasic:
    """测试 Center 基本属性和默认行为"""

    def test_no_child_default_size(self):
        c = Center()
        pw, ph = c.get_preferred_size()
        assert pw == 0
        assert ph == 0

    def test_with_child_preferred_size(self):
        child = _FixedChild(120, 80)
        c = Center(child=child)
        pw, ph = c.get_preferred_size()
        assert pw == 120
        assert ph == 80

    def test_layout_no_child(self):
        c = Center()
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 0


class TestCenterCentering:
    """测试居中定位功能"""

    def test_centers_child_horizontally(self):
        child = _FixedChild(100, 50)
        c = Center(child=child)
        c.layout(BoxConstraints(0, 400, 0, 300))
        assert child.offset_x == (400 - 100) // 2

    def test_centers_child_vertically(self):
        child = _FixedChild(100, 50)
        c = Center(child=child)
        c.layout(BoxConstraints(0, 400, 0, 300))
        assert child.offset_y == (300 - 50) // 2

    def test_centers_with_padding_effect(self):
        child = _FixedChild(80, 40)
        c = Center(child=child)
        w, h = c.layout(BoxConstraints(0, 300, 0, 200))
        assert child.offset_x == (300 - 80) // 2
        assert child.offset_y == (200 - 40) // 2

    def test_odd_dimensions_rounding(self):
        child = _FixedChild(51, 37)
        c = Center(child=child)
        c.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == (500 - 51) // 2
        assert child.offset_y == (400 - 37) // 2

    def test_fills_parent_width(self):
        child = _FixedChild(100, 50)
        c = Center(child=child)
        w, h = c.layout(BoxConstraints(0, 500, 0, 300))
        assert w == 500
        assert h == 300

    def test_centers_nested_child(self):
        inner = _FixedChild(50, 30)
        _FixedChild(200, 100)
        c = Center(child=inner)
        c.layout(BoxConstraints.tight(200, 100))
        assert inner.offset_x == (200 - 50) // 2
        assert inner.offset_y == (100 - 30) // 2


class TestCenterEdgeCases:
    """测试边界条件"""

    def test_child_larger_than_container(self):
        child = _FixedChild(600, 500)
        c = Center(child=child)
        w, h = c.layout(BoxConstraints(0, 300, 0, 200))
        assert child.offset_x == 0
        assert child.offset_y == 0

    def test_tight_constraints(self):
        child = _FixedChild(100, 50)
        c = Center(child=child)
        w, h = c.layout(BoxConstraints.tight(200, 150))
        assert w == 200
        assert h == 150
        assert child.offset_x == (200 - 100) // 2
        assert child.offset_y == (150 - 50) // 2

    def test_min_constraints(self):
        child = _FixedChild(100, 50)
        c = Center(child=child)
        w, h = c.layout(BoxConstraints(200, 500, 150, 400))
        assert w >= 200
        assert h >= 150

    def test_infinite_max_constraints(self):
        child = _FixedChild(100, 50)
        c = Center(child=child)
        w, h = c.layout(BoxConstraints(0, float("inf"), 0, float("inf")))
        assert w == 100
        assert h == 50
        assert child.offset_x == 0
        assert child.offset_y == 0

    def test_zero_size_child(self):
        child = _FixedChild(0, 0)
        c = Center(child=child)
        w, h = c.layout(BoxConstraints(0, 300, 0, 200))
        assert child.offset_x == 150
        assert child.offset_y == 100

    def test_expand_constraints(self):
        child = _FixedChild(100, 50)
        c = Center(child=child)
        w, h = c.layout(BoxConstraints.expand())
        assert w == 100
        assert h == 50
        assert child.offset_x == 0
        assert child.offset_y == 0


class TestCenterHiddenChild:
    """Center 子组件隐藏时收缩为 0"""

    def test_hidden_child_collapses_to_zero(self):
        hidden = _FixedChild(100, 50)
        hidden.visible = False
        c = Center(child=hidden)
        w, h = c.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 0
        assert c.get_preferred_size() == (0, 0)


class TestCenterAlignEquivalence:
    """Center 与 Align(CENTER) 行为一致（A2 合并后仍然成立）"""

    CASES = [
        BoxConstraints(0, 500, 0, 400),
        BoxConstraints.tight(200, 150),
        BoxConstraints(200, 500, 150, 400),
        BoxConstraints(0, float("inf"), 0, float("inf")),
        BoxConstraints.expand(),
    ]

    @pytest.mark.parametrize("constraints", CASES)
    def test_layout_matches_align_center(self, constraints):
        center_child = _FixedChild(51, 37)
        align_child = _FixedChild(51, 37)
        center = Center(child=center_child)
        align = Align(child=align_child, alignment=Alignment.CENTER)

        assert center.layout(constraints) == align.layout(constraints)
        assert center.get_preferred_size() == align.get_preferred_size()
        assert (center_child.offset_x, center_child.offset_y) == (
            align_child.offset_x,
            align_child.offset_y,
        )
        assert (center_child.width, center_child.height) == (
            align_child.width,
            align_child.height,
        )

    def test_center_is_align_subclass(self):
        assert isinstance(Center(), Align)
