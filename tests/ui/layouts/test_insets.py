"""C3：Padding / Container 共享 insets helper 的契约测试。"""

import pytest

from lyncui.ui import BoxConstraints, Component, Container, Padding
from lyncui.ui.layouts._insets import deflate_constraints, inflate_size, normalize_insets


class _FixedChild(Component):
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


class TestInsetsHelpers:
    @pytest.mark.parametrize("value", [0, 8, 20])
    def test_normalize_int(self, value):
        assert normalize_insets(value) == (value, value, value, value)

    def test_normalize_tuple(self):
        assert normalize_insets((1, 2, 3, 4)) == (1, 2, 3, 4)

    def test_deflate_constraints(self):
        constraints = BoxConstraints(10, 500, 20, 400)
        child = deflate_constraints(constraints, (5, 10, 15, 20))
        assert (child.min_width, child.max_width) == (0, 480)
        assert (child.min_height, child.max_height) == (0, 370)

    def test_deflate_never_negative(self):
        constraints = BoxConstraints(0, 10, 0, 10)
        child = deflate_constraints(constraints, (20, 20, 20, 20))
        assert (child.min_width, child.max_width) == (0, 0)
        assert (child.min_height, child.max_height) == (0, 0)

    def test_deflate_infinite(self):
        child = deflate_constraints(BoxConstraints.expand(), (10, 20, 30, 40))
        assert child.max_width == float("inf")
        assert child.max_height == float("inf")

    def test_inflate_size(self):
        assert inflate_size(100, 50, (5, 10, 15, 20)) == (120, 80)


class TestPaddingContainerEquivalence:
    @pytest.mark.parametrize("padding", [0, 10, 20])
    def test_padding_int_and_tuple_are_equivalent(self, padding):
        int_padding = Padding(padding=padding, child=_FixedChild(100, 50))
        tuple_padding = Padding(padding=(padding,) * 4, child=_FixedChild(100, 50))

        w1, h1 = int_padding.layout(BoxConstraints(0, 500, 0, 500))
        w2, h2 = tuple_padding.layout(BoxConstraints(0, 500, 0, 500))
        assert (w1, h1) == (w2, h2) == (100 + 2 * padding, 50 + 2 * padding)
        assert int_padding.padding == tuple_padding.padding

    def test_container_int_and_tuple_are_equivalent(self):
        int_container = Container(padding=10, child=_FixedChild(100, 50))
        tuple_container = Container(padding=(10, 10, 10, 10), child=_FixedChild(100, 50))

        w1, h1 = int_container.layout(BoxConstraints(0, 500, 0, 500))
        w2, h2 = tuple_container.layout(BoxConstraints(0, 500, 0, 500))
        assert (w1, h1) == (w2, h2)
        assert int_container.padding == tuple_container.padding

    def test_container_margin_uses_same_normalization(self):
        c = Container(padding=10, margin=5, child=_FixedChild(100, 50))
        c.layout(BoxConstraints(0, 500, 0, 500))
        assert c.margin == (5, 5, 5, 5)
        assert c.get_preferred_size() == (100 + 20 + 10, 50 + 20 + 10)

    def test_padding_shrink_wraps_container_fills(self):
        """语义差异（C3 不合并类）：Padding 收缩包裹，Container 无 preferred 时填满可用宽度。"""
        padding = Padding(padding=10, child=_FixedChild(100, 50))
        container = Container(padding=10, child=_FixedChild(100, 50))
        constraints = BoxConstraints(0, 500, 0, 400)

        padding_w, padding_h = padding.layout(constraints)
        container_w, container_h = container.layout(constraints)

        assert (padding_w, padding_h) == (120, 70)
        # Container 只填充无固定尺寸的宽度轴；高度仍由内容 + padding 决定
        assert (container_w, container_h) == (500, 70)
