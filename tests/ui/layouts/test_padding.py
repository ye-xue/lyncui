"""测试 Padding 内边距组件"""

from lyncui.ui import BoxConstraints, Component, Padding


class _FixedChild(Component):
    """固定尺寸的测试子组件"""

    def __init__(self, width=50, height=30):
        super().__init__()
        self._pref_w = width
        self._pref_h = height

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints):
        w = max(constraints.min_width, min(self._pref_w, constraints.max_width))
        h = max(constraints.min_height, min(self._pref_h, constraints.max_height))
        self.width = w
        self.height = h
        return (w, h)


class TestPadding:
    def test_default(self):
        p = Padding()
        assert p.padding == (0, 0, 0, 0)
        assert p.padding_left == 0
        assert p.padding_top == 0
        assert p.padding_right == 0
        assert p.padding_bottom == 0
        assert p.padding_horizontal == 0
        assert p.padding_vertical == 0
        assert len(p.children) == 0

    def test_int_padding(self):
        p = Padding(padding=20)
        assert p.padding == (20, 20, 20, 20)
        assert p.padding_horizontal == 40
        assert p.padding_vertical == 40

    def test_tuple_padding(self):
        p = Padding(padding=(10, 20, 30, 40))
        assert p.padding == (10, 20, 30, 40)
        assert p.padding_left == 10
        assert p.padding_top == 20
        assert p.padding_right == 30
        assert p.padding_bottom == 40
        assert p.padding_horizontal == 40
        assert p.padding_vertical == 60

    def test_with_child(self):
        child = _FixedChild(100, 50)
        p = Padding(padding=10, child=child)
        assert len(p.children) == 1
        assert p.children[0] is child

    def test_get_preferred_size_without_child(self):
        p = Padding(padding=20)
        w, h = p.get_preferred_size()
        assert w == 40
        assert h == 40

    def test_get_preferred_size_with_child(self):
        child = _FixedChild(100, 50)
        p = Padding(padding=20, child=child)
        w, h = p.get_preferred_size()
        assert w == 140
        assert h == 90

    def test_layout_without_child(self):
        p = Padding(padding=20)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = p.layout(constraints)
        assert w >= 0
        assert h >= 0

    def test_layout_applies_padding_to_child(self):
        child = _FixedChild(100, 50)
        p = Padding(padding=20, child=child)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = p.layout(constraints)
        assert w == 100 + 40
        assert h == 50 + 40
        assert child.offset_x == 20
        assert child.offset_y == 20

    def test_layout_asymmetric_padding(self):
        child = _FixedChild(100, 50)
        p = Padding(padding=(5, 10, 15, 20), child=child)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = p.layout(constraints)
        assert w == 100 + 5 + 15
        assert h == 50 + 10 + 20
        assert child.offset_x == 5
        assert child.offset_y == 10

    def test_padding_setter_int(self):
        p = Padding(padding=10)
        p.padding = 30
        assert p.padding == (30, 30, 30, 30)

    def test_padding_setter_tuple(self):
        p = Padding(padding=10)
        p.padding = (1, 2, 3, 4)
        assert p.padding == (1, 2, 3, 4)

    def test_layout_constrains_child_width(self):
        child = _FixedChild(500, 30)
        p = Padding(padding=20, child=child)
        constraints = BoxConstraints(0, 200, 0, 500)
        w, h = p.layout(constraints)
        assert w <= 200
        assert child.width <= 200 - 40

    def test_layout_constrains_child_height(self):
        child = _FixedChild(50, 500)
        p = Padding(padding=20, child=child)
        constraints = BoxConstraints(0, 500, 0, 200)
        w, h = p.layout(constraints)
        assert h <= 200
        assert child.height <= 200 - 40


class TestPaddingHiddenChild:
    """Padding 子组件隐藏时仅保留自身内边距"""

    def test_hidden_child_keeps_padding(self):
        hidden = _FixedChild(100, 50)
        hidden.visible = False
        p = Padding(padding=20, child=hidden)
        w, h = p.layout(BoxConstraints(0, 500, 0, 500))
        assert w == 40
        assert h == 40
        assert p.get_preferred_size() == (40, 40)
