"""Effects 圆角回归测试（F-PRIM-05 / F-PRIM-06）。

覆盖：

- **Background / Border**：``radius`` 默认 ``None`` → ``effective_radius`` 取当前
  主题 ``border_radius``；显式 0 仍为直角；显式值优先；主题切换后动态生效；
  render 只读 ``effective_radius``；docstring 默认值同步为 None。
- **Shadow**：``radius=None`` 保持旧直角 ``draw_shadow`` 绘制（向后兼容）；
  显式 0 同为直角；``radius>0`` 走同心圆角矩形分层近似（无 ``draw_shadow``、
  层数 / 圆角 / 外扩几何正确、alpha 均分）；``paint_bounds`` 不因圆角变化。
"""

from __future__ import annotations

import itertools
from contextlib import contextmanager
from typing import Any, Iterator, List

import pytest

from lyncui.core import Color, create_signal
from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui.core import BoxConstraints, Component
from lyncui.ui.effects import Background, Border, Shadow
from lyncui.ui.effects.shadow import _ROUNDED_SHADOW_LAYERS

_THEME_SEQ = itertools.count()


@contextmanager
def _seeded_theme(**seed_kwargs: Any) -> Iterator[Theme]:
    """注册唯一 name 的种子主题并切换；退出时恢复原主题（与既有主题测试一致）。"""
    original = theme_manager.current_theme.name
    name = f"_effects_radius_theme_{next(_THEME_SEQ)}"
    theme_manager.register(Theme(SeedTokens(name=name, **seed_kwargs)))
    try:
        theme_manager.set_theme(name)
        yield theme_manager.current_theme
    finally:
        theme_manager.set_theme(original)


class _MockChild(Component):
    """可布局的叶子组件（不绘制任何内容）"""

    def __init__(self, w: float = 50.0, h: float = 50.0):
        super().__init__()
        self._pref = (w, h)
        self.paint_calls = 0

    def get_preferred_size(self):
        return self._pref

    def layout(self, constraints: BoxConstraints):
        w, h = constraints.constrain(*self._pref)
        self.width, self.height = w, h
        return (w, h)

    def paint(self, context):
        self.paint_calls += 1


class _MockCtx:
    """记录 draw_rectangle / draw_shadow 调用的最小图形上下文"""

    def __init__(self):
        self.rects: List[dict] = []
        self.shadows: List[tuple] = []

    def draw_rectangle(self, rect, fill_color=None, border_color=None, border_width=1.0, radius=0.0, **kwargs):
        self.rects.append(
            {
                "rect": rect,
                "fill": fill_color,
                "border": border_color,
                "border_width": border_width,
                "radius": radius,
            }
        )

    def draw_shadow(self, rect, color, offset_x, offset_y, blur_radius):
        self.shadows.append((rect, color, offset_x, offset_y, blur_radius))


def _layout(comp: Component) -> Component:
    comp.layout(BoxConstraints(0, 500, 0, 500))
    return comp


_BORDER_AND_BACKGROUND = [Background, Border]


# ==================== Background / Border：默认圆角取主题 ====================


class TestDefaultRadiusFollowsTheme:
    @pytest.mark.parametrize("effect_cls", _BORDER_AND_BACKGROUND)
    def test_default_radius_is_none_and_effective_reads_theme(self, effect_cls):
        """F-PRIM-05：radius 默认 None，取统一出口 effective_radius = theme.border_radius。"""
        theme = theme_manager.current_theme
        effect = effect_cls(child=_MockChild())
        assert effect.radius is None
        assert effect.effective_radius == float(theme.border_radius)

    @pytest.mark.parametrize("effect_cls", _BORDER_AND_BACKGROUND)
    def test_explicit_zero_stays_square(self, effect_cls):
        """显式 0 仍为直角：具体值优先于主题默认（AGENTS §17）。"""
        effect = effect_cls(child=_MockChild(), radius=0)
        assert effect.radius == 0
        assert effect.effective_radius == 0.0

    @pytest.mark.parametrize("effect_cls", _BORDER_AND_BACKGROUND)
    def test_explicit_value_wins_over_theme(self, effect_cls):
        effect = effect_cls(child=_MockChild(), radius=9)
        assert effect.effective_radius == 9.0

    @pytest.mark.parametrize("effect_cls", _BORDER_AND_BACKGROUND)
    def test_negative_radius_clamped_to_square(self, effect_cls):
        effect = effect_cls(child=_MockChild(), radius=-4)
        assert effect.effective_radius == 0.0

    def test_theme_switch_updates_default_radius(self):
        """未显式传 radius 时，主题切换后 effective_radius 渲染期动态跟随。"""
        effect = Background(child=_MockChild())
        default_radius = float(theme_manager.current_theme.border_radius)
        assert effect.effective_radius == default_radius
        with _seeded_theme(border_radius=14) as theme:
            assert theme.border_radius == 14
            assert effect.effective_radius == 14.0
        assert effect.effective_radius == float(theme_manager.current_theme.border_radius)

    @pytest.mark.parametrize("effect_cls", _BORDER_AND_BACKGROUND)
    def test_radius_supports_reactive_binding(self, effect_cls):
        """radius 为 reactive_attr：Signal 绑定后 effective_radius 跟随最新值。"""
        radius, set_radius = create_signal(None)
        effect = effect_cls(child=_MockChild(), radius=radius)
        assert effect.effective_radius == float(theme_manager.current_theme.border_radius)
        set_radius(7.0)
        assert effect.radius == 7.0
        assert effect.effective_radius == 7.0
        set_radius(0.0)
        assert effect.effective_radius == 0.0


class TestRenderUsesEffectiveRadius:
    def test_background_default_draws_theme_radius(self):
        theme = theme_manager.current_theme
        bg = Background(child=_MockChild(), color=Color(240, 240, 240, 255))
        _layout(bg)
        ctx = _MockCtx()
        bg.render(ctx)
        assert len(ctx.rects) == 1
        assert ctx.rects[0]["radius"] == float(theme.border_radius)

    def test_background_explicit_zero_draws_square(self):
        bg = Background(child=_MockChild(), color=Color(240, 240, 240, 255), radius=0)
        _layout(bg)
        ctx = _MockCtx()
        bg.render(ctx)
        assert ctx.rects[0]["radius"] == 0.0

    def test_border_default_draws_theme_radius(self):
        theme = theme_manager.current_theme
        bd = Border(child=_MockChild(), color=Color(0, 0, 0, 255), border_width=2)
        _layout(bd)
        ctx = _MockCtx()
        bd.render(ctx)
        assert len(ctx.rects) == 1
        assert ctx.rects[0]["radius"] == float(theme.border_radius)

    def test_border_explicit_radius_draws_value(self):
        bd = Border(child=_MockChild(), color=Color(0, 0, 0, 255), border_width=2, radius=9)
        _layout(bd)
        ctx = _MockCtx()
        bd.render(ctx)
        assert ctx.rects[0]["radius"] == 9.0


class TestDocstringsUpdated:
    @pytest.mark.parametrize("effect_cls", _BORDER_AND_BACKGROUND)
    def test_docstring_documents_none_default_via_border_radius(self, effect_cls):
        doc = effect_cls.__doc__ or ""
        assert "None" in doc
        assert "border_radius" in doc


# ==================== Shadow：默认直角（向后兼容） ====================


class TestShadowSquareLegacy:
    def test_radius_none_keeps_legacy_draw_shadow(self):
        """radius=None 默认直角：绘制路径与旧实现完全一致（单次 draw_shadow）。"""
        sh = Shadow(child=_MockChild())
        assert sh.radius is None
        assert sh.effective_radius == 0.0
        _layout(sh)
        ctx = _MockCtx()
        sh.render(ctx)

        assert ctx.rects == []
        assert len(ctx.shadows) == 1
        rect, color, ox, oy, blur = ctx.shadows[0]
        assert (rect.x, rect.y, rect.width, rect.height) == (0.0, 0.0, 50.0, 50.0)
        assert color == sh.effective_shadow_color
        assert (ox, oy, blur) == (
            sh.effective_offset_x,
            sh.effective_offset_y,
            sh.effective_blur_radius,
        )

    def test_explicit_zero_also_uses_legacy_draw_shadow(self):
        sh = Shadow(child=_MockChild(), radius=0)
        _layout(sh)
        ctx = _MockCtx()
        sh.render(ctx)
        assert ctx.rects == []
        assert len(ctx.shadows) == 1

    def test_paint_bounds_follow_render_path_extent(self):
        """paint_bounds 按实际绘制分支取外扩量（AGENTS §18 保守但不过估）。

        圆角路径在组件侧分层绘制，外扩 = ``blur / 2``（CSS blur 语义）；
        直角路径交给平台 ``draw_shadow``，外扩 = 全量 ``blur``。
        两者必须各自覆盖自己的绘制，且圆角路径更窄。
        """
        square = Shadow(shadow="secondary", child=_MockChild())
        rounded = Shadow(shadow="secondary", radius=8, child=_MockChild())
        square.width, square.height = 50.0, 30.0
        rounded.width, rounded.height = 50.0, 30.0

        blur = rounded.effective_blur_radius
        sx, sy, sw, sh = square.paint_bounds()
        assert (sx, sw) == (-blur, 50.0 + blur * 2)

        rx, ry, rw, rh = rounded.paint_bounds()
        assert rx == pytest.approx(-blur * 0.5)
        assert rw == pytest.approx(50.0 + blur)
        assert rx > sx and rw < sw, "圆角路径外扩应为 CSS 语义的一半"


# ==================== Shadow：圆角分层绘制 ====================


class TestShadowRounded:
    def _render(self, **kwargs):
        sh = Shadow(child=_MockChild(), **kwargs)
        _layout(sh)
        ctx = _MockCtx()
        sh.render(ctx)
        return sh, ctx

    def test_rounded_draws_layered_round_rects_instead_of_draw_shadow(self):
        """radius=8：不走 draw_shadow，改为多层圆角矩形（圆角随外扩同步增大）。"""
        _sh, ctx = self._render(
            radius=8, blur_radius=4, offset_y=2, color=Color(0, 0, 0, 80)
        )
        assert ctx.shadows == []
        assert len(ctx.rects) == _ROUNDED_SHADOW_LAYERS

        radii = [call["radius"] for call in ctx.rects]
        # 由外向内圆角递减：最外层外扩 spread（blur / 2，CSS 语义）时圆角最大
        assert radii == sorted(radii, reverse=True)
        assert max(radii) == pytest.approx(8.0 + 2.0)
        assert min(radii) >= 8.0
        assert len(set(radii)) > 1, "分层圆角应递增，不能退化成同尺寸直角矩形"

    def test_rounded_shadow_geometry_expands_by_blur_and_offset(self):
        sh, ctx = self._render(
            radius=8,
            blur_radius=4,
            offset_x=2,
            offset_y=6,
            color=Color(0, 0, 0, 80),
        )
        # 首个绘制层 = 最外层：各向外扩 spread = blur / 2（CSS blur 语义），整体按 offset 平移
        outer = ctx.rects[0]["rect"]
        assert (outer.x, outer.y) == (2.0 - 2.0, 6.0 - 2.0)
        assert (outer.width, outer.height) == (50.0 + 4.0, 50.0 + 4.0)

        # 所有图层必须落在 paint_bounds 的保守边界内（§18 视口剔除）
        x0, y0, bw, bh = sh.paint_bounds()
        for call in ctx.rects:
            rect = call["rect"]
            assert rect.x >= x0 - 1e-6
            assert rect.y >= y0 - 1e-6
            assert rect.x + rect.width <= x0 + bw + 1e-6
            assert rect.y + rect.height <= y0 + bh + 1e-6

    def test_rounded_shadow_alpha_is_split_across_layers(self):
        color = Color(0, 0, 0, 80)
        _sh, ctx = self._render(radius=8, blur_radius=4, offset_y=2, color=color)
        expected_alpha = max(1, round(color.a / _ROUNDED_SHADOW_LAYERS))
        assert all(call["fill"].a == expected_alpha for call in ctx.rects)
        assert all(call["fill"].r == color.r for call in ctx.rects)

    def test_rounded_shadow_paints_child_after_shadow(self):
        child = _MockChild()
        sh = Shadow(child=child, radius=8)
        _layout(sh)
        ctx = _MockCtx()
        sh.render(ctx)
        assert ctx.rects, "圆角阴影应先绘制"
        assert child.paint_calls == 1

    def test_radius_reactive_update_switches_render_path(self):
        sh = Shadow(child=_MockChild())
        _layout(sh)
        sh.radius = 8
        assert sh.effective_radius == 8.0
        ctx = _MockCtx()
        sh.render(ctx)
        assert ctx.shadows == []
        assert len(ctx.rects) == _ROUNDED_SHADOW_LAYERS

        sh.radius = None
        assert sh.effective_radius == 0.0
        ctx = _MockCtx()
        sh.render(ctx)
        assert ctx.rects == []
        assert len(ctx.shadows) == 1
