"""
Align 对齐布局组件独立测试

测试范围：
1. 基本属性：alignment（Alignment 对象和 ContainerAlignment 枚举/字符串设置）
2. 空子组件行为
3. 9种对齐方式：TOP_LEFT, TOP_CENTER, TOP_RIGHT,
   CENTER_LEFT, CENTER, CENTER_RIGHT,
   BOTTOM_LEFT, BOTTOM_CENTER, BOTTOM_RIGHT
4. 浮点坐标对齐 Alignment(x, y)
5. widthFactor / heightFactor
6. 子组件定位
7. get_preferred_size
8. 约束边界条件
"""

from lyncui.ui import Align, Alignment, BoxConstraints, Component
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


class TestAlignBasic:
    """测试 Align 基本属性和默认行为"""

    def test_default_alignment(self):
        a = Align()
        assert a.alignment == Alignment.CENTER

    def test_alignment_container_enum(self):
        a = Align(alignment=ContainerAlignment.TOP_LEFT)
        assert a.alignment == Alignment.TOP_LEFT

    def test_alignment_alignment_object(self):
        a = Align(alignment=Alignment(-0.5, 0.3))
        assert a.alignment.x == -0.5
        assert a.alignment.y == 0.3

    def test_alignment_string(self):
        a = Align(alignment="bottom_right")
        assert a.alignment == Alignment.BOTTOM_RIGHT

    def test_alignment_setter_enum(self):
        a = Align()
        a.alignment = ContainerAlignment.TOP_RIGHT
        assert a.alignment == Alignment.TOP_RIGHT

    def test_alignment_setter_alignment(self):
        a = Align()
        a.alignment = Alignment(0.5, -0.5)
        assert a.alignment.x == 0.5
        assert a.alignment.y == -0.5

    def test_alignment_setter_string(self):
        a = Align()
        a.alignment = "center_left"
        assert a.alignment == Alignment.CENTER_LEFT

    def test_preferred_size_no_child(self):
        a = Align()
        w, h = a.get_preferred_size()
        assert w == 0
        assert h == 0

    def test_preferred_size_with_child(self):
        child = _FixedChild(100, 50)
        a = Align(child=child)
        w, h = a.get_preferred_size()
        assert w == 100
        assert h == 50

    def test_layout_no_child(self):
        a = Align()
        w, h = a.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 0


class TestAlignTopLeft:
    def test_position(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, alignment=ContainerAlignment.TOP_LEFT)
        w, h = a.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == 0
        assert child.offset_y == 0
        assert w == 500
        assert h == 400


class TestAlignTopCenter:
    def test_position(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, alignment=ContainerAlignment.TOP_CENTER)
        w, h = a.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == (500 - 100) // 2
        assert child.offset_y == 0


class TestAlignTopRight:
    def test_position(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, alignment=ContainerAlignment.TOP_RIGHT)
        w, h = a.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == 500 - 100
        assert child.offset_y == 0


class TestAlignCenterLeft:
    def test_position(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, alignment=ContainerAlignment.CENTER_LEFT)
        w, h = a.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == 0
        assert child.offset_y == (400 - 50) // 2


class TestAlignCenter:
    def test_position(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, alignment=ContainerAlignment.CENTER)
        w, h = a.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == (500 - 100) // 2
        assert child.offset_y == (400 - 50) // 2

    def test_odd_dimensions(self):
        child = _FixedChild(51, 37)
        a = Align(child=child, alignment=ContainerAlignment.CENTER)
        a.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == (500 - 51) // 2
        assert child.offset_y == (400 - 37) // 2


class TestAlignCenterRight:
    def test_position(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, alignment=ContainerAlignment.CENTER_RIGHT)
        w, h = a.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == 500 - 100
        assert child.offset_y == (400 - 50) // 2


class TestAlignBottomLeft:
    def test_position(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, alignment=ContainerAlignment.BOTTOM_LEFT)
        w, h = a.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == 0
        assert child.offset_y == 400 - 50


class TestAlignBottomCenter:
    def test_position(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, alignment=ContainerAlignment.BOTTOM_CENTER)
        w, h = a.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == (500 - 100) // 2
        assert child.offset_y == 400 - 50


class TestAlignBottomRight:
    def test_position(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, alignment=ContainerAlignment.BOTTOM_RIGHT)
        w, h = a.layout(BoxConstraints(0, 500, 0, 400))
        assert child.offset_x == 500 - 100
        assert child.offset_y == 400 - 50


class TestAlignFloatCoordinates:
    """测试浮点坐标对齐"""

    def test_alignment_custom_x_y(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, alignment=Alignment(-0.5, 0))
        a.layout(BoxConstraints(0, 400, 0, 300))
        # Alignment(-0.5, 0): x = (400-100)/2 + (-0.5)*(400-100)/2 = 150 - 75 = 75
        assert child.offset_x == 75
        assert child.offset_y == (300 - 50) // 2

    def test_alignment_negative(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, alignment=Alignment(-1, -1))
        a.layout(BoxConstraints(0, 400, 0, 300))
        # Same as TOP_LEFT
        assert child.offset_x == 0
        assert child.offset_y == 0


class TestAlignWidthHeightFactor:
    """测试 widthFactor / heightFactor"""

    def test_width_factor(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, width_factor=2.0)
        w, h = a.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 200  # 100 * 2.0
        assert h == 500  # fills parent

    def test_height_factor(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, height_factor=3.0)
        w, h = a.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 500  # fills parent
        assert h == 150  # 50 * 3.0

    def test_both_factors(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, width_factor=1.5, height_factor=2.0)
        w, h = a.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 150  # 100 * 1.5
        assert h == 100  # 50 * 2.0

    def test_preferred_size_with_factors(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, width_factor=2.0, height_factor=3.0)
        pw, ph = a.get_preferred_size()
        assert pw == 200
        assert ph == 150


class TestAlignEdgeCases:
    def test_child_larger_than_container(self):
        child = _FixedChild(600, 500)
        a = Align(child=child, alignment=ContainerAlignment.CENTER)
        w, h = a.layout(BoxConstraints(0, 300, 0, 200))
        assert child.offset_x == 0
        assert child.offset_y == 0

    def test_tight_constraints(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, alignment=ContainerAlignment.TOP_RIGHT)
        w, h = a.layout(BoxConstraints.tight(200, 150))
        assert child.offset_x == 200 - 100
        assert child.offset_y == 0
        assert w == 200
        assert h == 150

    def test_min_constraints(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, alignment=ContainerAlignment.CENTER)
        w, h = a.layout(BoxConstraints(200, 500, 150, 400))
        assert w >= 200
        assert h >= 150

    def test_infinite_constraints(self):
        child = _FixedChild(100, 50)
        a = Align(child=child, alignment=ContainerAlignment.CENTER)
        w, h = a.layout(BoxConstraints.expand())
        assert w == 100
        assert h == 50
        assert child.offset_x == 0
        assert child.offset_y == 0


class TestAlignHiddenChild:
    """Align 子组件隐藏时收缩为 0"""

    def test_hidden_child_collapses_to_zero(self):
        hidden = _FixedChild(100, 50)
        hidden.visible = False
        a = Align(child=hidden, alignment=ContainerAlignment.CENTER)
        w, h = a.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 0
        assert h == 0
        assert a.get_preferred_size() == (0, 0)
