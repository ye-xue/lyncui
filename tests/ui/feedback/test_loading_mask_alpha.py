"""Spin 遮罩不透明度测试（审计 F-LO-02 / F-GT-11）。

覆盖：
- 默认 ``overlay_opacity=None`` 不覆盖主题 ``bg_mask`` 自带 alpha；
- 显式 ``overlay_opacity`` 仍生效（构造 / 运行期赋值 / 响应式 Signal）；
- ``overlay_opacity=None`` 可恢复「使用 bg_mask 原值」；
- 既有 ``_overlay_opacity`` 私有字段语义保持兼容。
"""

from typing import List

import pytest

from tiny_gui import create_signal
from tiny_gui.core import Color
from tiny_gui.theme import theme_manager
from tiny_gui.ui.core import BoxConstraints, Component
from tiny_gui.ui.feedback.loading import Spin


class _MockChild(Component):
    """可布局的叶子组件（Spin 包裹模式下的被遮罩内容）"""

    def __init__(self, w: float = 100.0, h: float = 40.0):
        super().__init__()
        self._pref = (w, h)

    def get_preferred_size(self):
        return self._pref

    def layout(self, constraints: BoxConstraints):
        w, h = constraints.constrain(*self._pref)
        self.width, self.height = w, h
        return (w, h)

    def paint(self, context):
        pass


class _MockCtx:
    """记录遮罩矩形绘制的最小图形上下文"""

    def __init__(self):
        self.rectangles: List[Color] = []
        self.radii: List[float] = []

    def draw_rectangle(self, rect, fill_color=None, **kwargs):
        self.rectangles.append(fill_color)
        self.radii.append(kwargs.get("radius", 0.0))

    def draw_arc(self, *args, **kwargs):
        pass


def _paint(spin: Spin) -> _MockCtx:
    spin.layout(BoxConstraints(0, 500, 0, 500))
    ctx = _MockCtx()
    spin.render(ctx)
    return ctx


def _mask_alpha(ctx: _MockCtx) -> int:
    assert ctx.rectangles, "spinning + child 应绘制遮罩矩形"
    return ctx.rectangles[0].a


class TestLoadingMaskAlpha:
    def test_default_uses_bg_mask_alpha(self):
        """默认遮罩 alpha == 主题 bg_mask.a（不再被固定 0.5 覆盖）。"""
        theme = theme_manager.current_theme
        spin = Spin(child=_MockChild(), spinning=True)
        assert spin.overlay_opacity == pytest.approx(theme.bg_mask.a / 255.0)
        ctx = _paint(spin)
        assert _mask_alpha(ctx) == int(theme.bg_mask.a)

    def test_default_mask_rgb_uses_bg_mask(self):
        theme = theme_manager.current_theme
        spin = Spin(child=_MockChild(), spinning=True)
        ctx = _paint(spin)
        mask = ctx.rectangles[0]
        assert mask.to_rgb() == theme.bg_mask.to_rgb()

    def test_explicit_opacity_still_applies(self):
        """显式 overlay_opacity 仍按 255 缩放 alpha。"""
        spin = Spin(child=_MockChild(), spinning=True, overlay_opacity=0.7)
        assert spin.overlay_opacity == 0.7
        ctx = _paint(spin)
        assert _mask_alpha(ctx) == int(255 * 0.7)

    def test_runtime_opacity_assignment(self):
        spin = Spin(child=_MockChild(), spinning=True)
        spin.overlay_opacity = 0.3
        assert spin.overlay_opacity == 0.3
        ctx = _paint(spin)
        assert _mask_alpha(ctx) == int(255 * 0.3)

    def test_none_restores_bg_mask(self):
        """overlay_opacity=None 恢复「使用 bg_mask 原值」。"""
        theme = theme_manager.current_theme
        spin = Spin(child=_MockChild(), spinning=True, overlay_opacity=0.8)
        spin.overlay_opacity = None
        ctx = _paint(spin)
        assert _mask_alpha(ctx) == int(theme.bg_mask.a)

    def test_opacity_clamped(self):
        spin = Spin(child=_MockChild(), spinning=True, overlay_opacity=1.7)
        assert spin.overlay_opacity == 1.0
        spin.overlay_opacity = -0.2
        assert spin.overlay_opacity == 0.0

    def test_reactive_signal_binding(self):
        opacity, set_opacity = create_signal(0.3)
        spin = Spin(child=_MockChild(), spinning=True, overlay_opacity=opacity)
        assert spin.overlay_opacity == 0.3
        set_opacity(0.8)
        assert spin.overlay_opacity == 0.8

    def test_legacy_private_field_compat(self):
        """既有测试读取 ``_overlay_opacity``：显式值仍保存为同一数值。"""
        spin = Spin(child=_MockChild(), spinning=True, overlay_opacity=0.7)
        assert spin._overlay_opacity == 0.7
