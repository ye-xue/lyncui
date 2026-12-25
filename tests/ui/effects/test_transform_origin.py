"""Transform 任意原点（origin_x / origin_y）：渲染、命中与 paint_bounds 一致性。"""

import pytest

from lyncui.ui.core import BoxConstraints, Component
from lyncui.ui.effects import Transform


class _MockGraphicsContext:
    def __init__(self):
        self.operations = []

    def save(self):
        self.operations.append("save")

    def restore(self):
        self.operations.append("restore")

    def translate(self, dx, dy):
        self.operations.append(("translate", dx, dy))

    def rotate(self, angle, cx, cy):
        self.operations.append(("rotate", angle, cx, cy))

    def scale(self, sx, sy):
        self.operations.append(("scale", sx, sy))


class _MockChild(Component):
    def __init__(self, w: float = 10, h: float = 10):
        super().__init__()
        self._pref_w = w
        self._pref_h = h
        self.render_calls = 0

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints):
        w, h = constraints.constrain(self._pref_w, self._pref_h)
        self.width, self.height = w, h
        return (w, h)

    def render(self, ctx):
        self.render_calls += 1

    def find_component_at(self, x, y):
        if 0 <= x <= self.width and 0 <= y <= self.height:
            return self
        return None


def _make(origin_x=0.5, origin_y=0.5, w=10, h=10, **kwargs) -> Transform:
    tr = Transform(child=_MockChild(w, h), origin_x=origin_x, origin_y=origin_y, **kwargs)
    tr.layout(BoxConstraints(0, 300, 0, 300))
    return tr


class TestOriginDefaults:
    def test_defaults_to_center(self):
        tr = Transform()
        assert tr.origin_x == 0.5
        assert tr.origin_y == 0.5
        assert tr._origin() == (0.0, 0.0)  # 未布局时尺寸为 0

    def test_center_origin_matches_legacy_pivot(self):
        tr = _make(rotation=45, w=100, h=60)
        ctx = _MockGraphicsContext()
        tr.paint(ctx)
        rotate_ops = [op for op in ctx.operations if op[0] == "rotate"]
        assert rotate_ops == [("rotate", 45, 50, 30)]


class TestOriginRender:
    def test_top_left_origin_rotate(self):
        tr = _make(origin_x=0.0, origin_y=0.0, rotation=30, w=100, h=60)
        ctx = _MockGraphicsContext()
        tr.paint(ctx)
        rotate_ops = [op for op in ctx.operations if op[0] == "rotate"]
        assert rotate_ops == [("rotate", 30, 0.0, 0.0)]

    def test_bottom_center_origin_scale(self):
        """Tooltip 气泡以箭头尖端（底边中点）为缩放原点。"""
        tr = _make(origin_x=0.5, origin_y=1.0, scale_x=0.8, scale_y=0.8, w=100, h=40)
        ctx = _MockGraphicsContext()
        tr.paint(ctx)
        assert ("translate", 50.0, 40.0) in ctx.operations
        assert ("scale", 0.8, 0.8) in ctx.operations
        assert ("translate", -50.0, -40.0) in ctx.operations

    def test_origin_clamped(self):
        tr = _make(origin_x=2.0, origin_y=-1.0, w=100, h=40)
        assert tr._origin() == (100.0, 0.0)


class TestOriginPaintBounds:
    def test_translate_only_exact(self):
        tr = _make(dx=7, dy=-3, w=20, h=10)
        assert tr.paint_bounds() == (7, -3, 20, 10)

    def test_scale_about_top_left(self):
        tr = _make(origin_x=0.0, origin_y=0.0, scale_x=2.0, scale_y=2.0, w=10, h=10)
        assert tr.paint_bounds() == pytest.approx((0.0, 0.0, 20.0, 20.0))

    def test_scale_about_center(self):
        tr = _make(scale_x=2.0, scale_y=2.0, w=10, h=10)
        assert tr.paint_bounds() == pytest.approx((-5.0, -5.0, 20.0, 20.0))

    def test_rotate_about_center_swaps_extent(self):
        tr = _make(rotation=90, w=10, h=20)
        left, top, width, height = tr.paint_bounds()
        assert (width, height) == pytest.approx((20.0, 10.0))
        assert (left, top) == pytest.approx((-5.0, 5.0))

    def test_combined_translate(self):
        tr = _make(dx=3, dy=4, rotation=90, scale_x=2.0, scale_y=2.0, w=10, h=10)
        left, top, width, height = tr.paint_bounds()
        assert (width, height) == pytest.approx((20.0, 20.0))
        assert (left, top) == pytest.approx((-13.0, 1.0))


class TestOriginHitTest:
    def test_scale_about_top_left_hit(self):
        tr = _make(origin_x=0.0, origin_y=0.0, scale_x=2.0, scale_y=2.0, w=10, h=10)
        # 视觉点 (8, 8) 逆变换为 (4, 4)（子组件内）
        assert tr.find_component_at(8, 8) is tr._child
        # 命中边界仍受 Transform 自身尺寸限制（与历史约定一致）
        assert tr.find_component_at(60, 60) is None

    def test_scale_about_center_hit(self):
        tr = _make(scale_x=2.0, scale_y=2.0, w=10, h=10)
        # 视觉点 (2, 2) 逆变换为 (3.5, 3.5)
        assert tr.find_component_at(2, 2) is tr._child
        # 视觉点 (9, 9) 逆变换为 (7, 7)
        assert tr.find_component_at(9, 9) is tr._child

    def test_rotation_about_origin_hit(self):
        tr = _make(origin_x=0.0, origin_y=0.0, rotation=90, w=10, h=20)
        # 以左上角为枢轴旋转 90°：视觉点 (0,5) 逆变换回 (5,0)（子组件内）
        assert tr.find_component_at(0, 5) is tr._child
        # 未旋转时的中心 (5,5) 逆变换为 (5,-5)（子组件外）→ 仅命中自身
        assert tr.find_component_at(5, 5) is tr
