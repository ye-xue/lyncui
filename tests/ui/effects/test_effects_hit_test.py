"""效果组件渲染变换与命中测试的一致性测试

验证 Transform（dx/dy/rotate/scale）的渲染变换参与命中测试：
- 视觉位置与可点击区域一致（逆变换递归）
- Opacity(opacity<=0) 不可见也不可命中
- ClipRect 裁剪区外不命中

命中边界约定（与 Flutter Transform 一致）：命中范围受 Transform 自身
尺寸（contains_point）限制，子组件变换后溢出 Transform 边界的部分不可命中。
"""

from lyncui.ui.core import BoxConstraints, Component
from lyncui.ui.effects import ClipRect, Opacity, Transform


class _HitTarget(Component):
    """可命中的叶子组件：矩形区域内返回自身"""

    def __init__(self, w: float = 50, h: float = 50):
        super().__init__()
        self._pref_w = w
        self._pref_h = h

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints: BoxConstraints):
        w, h = constraints.constrain(self._pref_w, self._pref_h)
        self.width, self.height = w, h
        return (w, h)

    def find_component_at(self, x: float, y: float):
        if 0 <= x <= self.width and 0 <= y <= self.height:
            return self
        return None


class TestTransformHitTest:
    def _make(self, child_w=50, child_h=50, **kwargs) -> Transform:
        tr = Transform(child=_HitTarget(child_w, child_h), **kwargs)
        tr.layout(BoxConstraints(0, 300, 0, 300))
        return tr

    def test_translate_hit_moves_hit_area(self):
        """dx/dy 平移后，命中区域随视觉位置移动"""
        tr = self._make(dx=20, dy=20)
        # 逆变换后 (5,5) 命中子组件
        assert tr.find_component_at(25, 25) is tr._child
        # 未平移的原位置（逆变换后 (-15,-15)）不再命中子组件，只命中 Transform 自身
        assert tr.find_component_at(5, 5) is tr

    def test_rotate_hit(self):
        """rotation=90°（40x20 矩形）：旋转把子组件推到 x∈[10,30] 区域"""
        tr = self._make(40, 20, rotation=90)
        # 中心 (20,10) 旋转后不变，始终命中子组件
        assert tr.find_component_at(20, 10) is tr._child
        # 旋转前 x=5 在子组件内；旋转 90° 后该处对应原 (15,25)（子组件外）→ 只命中自身
        assert tr.find_component_at(5, 10) is tr
        assert tr.find_component_at(35, 10) is tr

    def test_scale_hit(self):
        """scale 2x：子组件放大，命中范围随之变化"""
        tr = self._make(scale_x=2.0, scale_y=2.0)
        # (10,10) 逆缩放为 (17.5,17.5) 命中子组件
        assert tr.find_component_at(10, 10) is tr._child
        # 超出 Transform 自身边界（命中边界 = 自身尺寸）不可命中
        assert tr.find_component_at(90, 90) is None

    def test_combined_transform_hit(self):
        """translate + rotate + scale 组合的逆变换一致"""
        tr = self._make(dx=10, dy=10, rotation=90, scale_x=2.0, scale_y=2.0)
        # 子组件 (10,20) → 顺变换 (15,15)；逆变换应还原并命中
        assert tr.find_component_at(15, 15) is tr._child
        # 超出 Transform 边界不可命中
        assert tr.find_component_at(60, 60) is None

    def test_zero_scale_only_self_hit(self):
        """缩放到零时子组件不可命中，仅 Transform 自身"""
        tr = self._make(scale_x=0.0, scale_y=0.0)
        assert tr.find_component_at(10, 10) is tr

    def test_outside_bounds_not_hit(self):
        tr = self._make(dx=20, dy=20)
        assert tr.find_component_at(150, 150) is None


class TestOpacityHitTest:
    def _make(self, opacity: float) -> Opacity:
        op = Opacity(opacity=opacity, child=_HitTarget(50, 50))
        op.layout(BoxConstraints(0, 300, 0, 300))
        return op

    def test_zero_opacity_not_hit(self):
        op = self._make(0.0)
        assert op.find_component_at(10, 10) is None

    def test_partial_opacity_hit(self):
        op = self._make(0.4)
        assert op.find_component_at(10, 10) is op._child

    def test_full_opacity_hit(self):
        op = self._make(1.0)
        assert op.find_component_at(10, 10) is op._child


class TestClipRectHitTest:
    def _make(self) -> ClipRect:
        cr = ClipRect(child=_HitTarget(50, 50))
        cr.layout(BoxConstraints(0, 300, 0, 300))
        return cr

    def test_inside_clip_hit(self):
        cr = self._make()
        assert cr.find_component_at(10, 10) is cr._child

    def test_outside_clip_not_hit(self):
        cr = self._make()
        # 超出裁剪矩形（即 ClipRect 自身范围）不可命中
        assert cr.find_component_at(60, 10) is None
        assert cr.find_component_at(10, 60) is None
