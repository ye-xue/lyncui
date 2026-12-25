"""Container 表面角色回归（F-PRIM-09 / GUIDE_design §7）。

已确认语义（2026-12-02）：
- ``border_radius`` 默认 ``None``：渲染期取当前主题 ``border_radius``；显式 ``0``
  仍为直角（具体值优先，AGENTS §17）；主题切换后半径动态跟随；
- ``shadow`` 可选 ``light`` / ``medium`` / ``secondary``：背景绘制 **之前** 按档
  成组绘制主题阴影（圆角 = ``effective_border_radius``），默认 None 不绘制，
  非法档位抛 ``ValueError``；
- 存在阴影时 ``paint_bounds()`` 并入阴影外扩边界（AGENTS §18）；
- 档位令牌在绘制期读取，主题切换后阴影颜色 / 尺寸跟随。

渲染断言统一用 ``SpyContext``（headless 下阴影走逐层直接绘制回退，可断言之）。
"""

import pytest

from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import BoxConstraints, Container
from lyncui.ui.feedback._shadow import _LAYERS, shadow_group_bounds

from ..display._spy_context import SpyContext


class _restore_theme:
    def __enter__(self):
        self._original = theme_manager.current_theme.name
        return self

    def __exit__(self, *exc_info):
        theme_manager.set_theme(self._original)
        return False


def _use_theme(name: str, **seed_kwargs):
    theme_manager.register(Theme(SeedTokens(name=name, **seed_kwargs)))
    theme_manager.set_theme(name)
    return theme_manager.current_theme


def _render(container: Container) -> SpyContext:
    ctx = SpyContext()
    container.render(ctx)
    return ctx


def _bg_color():
    return theme_manager.current_theme.primary


def _shadow_layer_calls(ctx: SpyContext, group: str):
    """某档阴影的逐层绘制调用（fill = 档位颜色 / _LAYERS alpha 的圆角矩形）。"""
    theme = theme_manager.current_theme
    color = getattr(theme, f"shadow_{group}_color")
    layer_alpha = max(1, int(round(color.a / _LAYERS)))
    return [
        call
        for call in ctx.calls
        if call["method"] == "draw_rectangle"
        and call.get("fill") is not None
        and call["fill"].a == layer_alpha
        and (call["fill"].r, call["fill"].g, call["fill"].b) == (color.r, color.g, color.b)
    ]


def _filled_call(ctx: SpyContext, color):
    return next(call for call in ctx.calls if call["method"] == "draw_rectangle" and call.get("fill") == color)


class TestContainerSurfaceRadius:
    """表面圆角：默认跟随主题，显式值（含 0）优先，主题切换动态生效。"""

    def test_default_border_radius_is_none_and_effective_is_theme_token(self):
        container = Container()
        theme = theme_manager.current_theme
        assert container.border_radius is None
        assert container.effective_border_radius == float(theme.border_radius)

    def test_explicit_zero_keeps_square_corners(self):
        container = Container(border_radius=0)
        assert container.effective_border_radius == 0.0

    def test_explicit_value_wins_over_theme(self):
        container = Container(border_radius=10)
        assert container.effective_border_radius == 10.0

    def test_setter_none_restores_theme_default(self):
        container = Container(border_radius=4)
        assert container.effective_border_radius == 4.0
        container.border_radius = None
        assert container.effective_border_radius == float(theme_manager.current_theme.border_radius)

    def test_background_and_border_use_effective_radius(self):
        theme = theme_manager.current_theme
        container = Container(
            width=120,
            height=80,
            color=theme.primary,
            border_color=theme.border,
            border_width=2,
        )
        container.layout(BoxConstraints.tight(120, 80))
        ctx = _render(container)
        bg = _filled_call(ctx, theme.primary)
        border = next(
            call for call in ctx.calls if call["method"] == "draw_rectangle" and call.get("border") == theme.border
        )
        assert bg["radius"] == float(theme.border_radius)
        assert border["radius"] == float(theme.border_radius)

    def test_explicit_zero_reaches_draw_calls(self):
        theme = theme_manager.current_theme
        container = Container(width=120, height=80, color=theme.primary, border_radius=0)
        container.layout(BoxConstraints.tight(120, 80))
        ctx = _render(container)
        assert _filled_call(ctx, theme.primary)["radius"] == 0.0

    def test_radius_follows_theme_seed_switch(self):
        with _restore_theme():
            container = Container(border_radius=None, color=_bg_color())
            theme = _use_theme("_p2_container_radius", border_radius=14)
            assert theme.border_radius == 14
            assert container.effective_border_radius == 14.0
            container.layout(BoxConstraints.tight(120, 80))
            ctx = _render(container)
            bg = _filled_call(ctx, _bg_color())
            assert bg["radius"] == 14.0


class TestContainerShadow:
    """可选表面阴影：默认不画、各档成组绘制、先于背景、圆角与表面一致。"""

    def test_default_has_no_shadow(self):
        container = Container(width=200, height=120, color=_bg_color())
        container.layout(BoxConstraints.tight(200, 120))
        ctx = _render(container)
        for group in ("light", "medium", "secondary"):
            assert _shadow_layer_calls(ctx, group) == []
        assert ctx.method_count("draw_rectangle") == 1

    @pytest.mark.parametrize("group", ["light", "medium", "secondary"])
    def test_each_tier_draws_layers_before_background(self, group):
        theme = theme_manager.current_theme
        container = Container(width=200, height=120, color=_bg_color(), shadow=group)
        container.layout(BoxConstraints.tight(200, 120))
        ctx = _render(container)

        layers = _shadow_layer_calls(ctx, group)
        assert len(layers) == _LAYERS, f"{group} 档应绘制 {_LAYERS} 层阴影"
        blur = float(getattr(theme, f"shadow_{group}_blur"))
        spread = blur / 2  # CSS blur 语义：外侧光晕 = blur / 2
        offset_y = float(getattr(theme, f"shadow_{group}_offset_y"))
        radii = sorted(call["radius"] for call in layers)
        assert radii[0] == pytest.approx(container.effective_border_radius + spread / _LAYERS)
        assert radii[-1] == pytest.approx(container.effective_border_radius + spread)

        # 最大层几何：外扩 spread、整体下移 offset_y
        biggest = layers[0]
        assert biggest["rect"].x == pytest.approx(-spread)
        assert biggest["rect"].y == pytest.approx(-spread + offset_y)

        # 阴影必须先于背景绘制，否则会被表面覆盖
        bg_index = next(
            i for i, call in enumerate(ctx.calls) if call["method"] == "draw_rectangle" and call.get("fill") == _bg_color()
        )
        assert all(ctx.calls.index(call) < bg_index for call in layers)

    def test_shadow_uses_surface_rect_inside_margin(self):
        theme = theme_manager.current_theme
        container = Container(width=220, height=140, margin=10, color=_bg_color(), shadow="medium")
        container.layout(BoxConstraints.tight(220, 140))
        assert (container.width, container.height) == (220, 140)
        ctx = _render(container)
        layers = _shadow_layer_calls(ctx, "medium")
        assert layers
        spread = float(theme.shadow_medium_blur) / 2  # CSS blur 语义：外侧光晕 = blur / 2
        offset_y = float(theme.shadow_medium_offset_y)
        # 表面矩形 = margin 内缩后的 (10, 10, 200, 120)
        assert layers[0]["rect"].x == pytest.approx(10 - spread)
        assert layers[0]["rect"].y == pytest.approx(10 - spread + offset_y)

    def test_shadow_none_after_set_removes_layers(self):
        container = Container(width=200, height=120, color=_bg_color(), shadow="light")
        container.layout(BoxConstraints.tight(200, 120))
        assert _shadow_layer_calls(_render(container), "light")
        container.shadow = None
        assert _shadow_layer_calls(_render(container), "light") == []

    def test_invalid_tier_raises_value_error(self):
        with pytest.raises(ValueError):
            Container(shadow="huge")

        container = Container(shadow="light")
        with pytest.raises(ValueError):
            container.shadow = "secondary-lg"
        assert container.shadow == "light"

        with pytest.raises(ValueError):
            container.shadow = 1


class TestContainerShadowPaintBounds:
    """paint_bounds：存在阴影时并入阴影外扩边界（AGENTS §18）。"""

    def test_no_shadow_paint_bounds_is_layout_rect(self):
        container = Container(width=200, height=120, color=_bg_color())
        container.layout(BoxConstraints.tight(200, 120))
        assert container.paint_bounds() == (0.0, 0.0, 200.0, 120.0)

    def test_paint_bounds_contains_shadow_overflow(self):
        container = Container(width=200, height=120, color=_bg_color(), shadow="medium")
        container.layout(BoxConstraints.tight(200, 120))
        sx, sy, sw, sh = shadow_group_bounds(200.0, 120.0, group="medium")
        left, top, width, height = container.paint_bounds()
        assert left == pytest.approx(min(0.0, sx))
        assert top == pytest.approx(min(0.0, sy))
        assert left + width == pytest.approx(max(200.0, sx + sw))
        assert top + height == pytest.approx(max(120.0, sy + sh))
        # 保守边界必须罩住布局矩形本身
        assert left <= 0.0 and top <= 0.0
        assert left + width >= 200.0 and top + height >= 120.0

    def test_paint_bounds_accounts_for_margin(self):
        container = Container(width=220, height=140, margin=10, color=_bg_color(), shadow="secondary")
        container.layout(BoxConstraints.tight(220, 140))
        sx, sy, sw, sh = shadow_group_bounds(200.0, 120.0, group="secondary")
        sx += 10
        sy += 10
        left, top, width, height = container.paint_bounds()
        assert left == pytest.approx(min(0.0, sx))
        assert top == pytest.approx(min(0.0, sy))
        assert left + width == pytest.approx(max(220.0, sx + sw))
        assert top + height == pytest.approx(max(140.0, sy + sh))


class TestContainerShadowThemeSwitch:
    """主题切换后阴影档位令牌动态跟随（颜色 / 尺寸在绘制期读取）。"""

    def test_shadow_color_follows_dark_theme(self):
        with _restore_theme():
            container = Container(width=200, height=120, color=_bg_color(), shadow="medium")
            container.layout(BoxConstraints.tight(200, 120))
            before = _shadow_layer_calls(_render(container), "medium")
            assert before, "浅色主题应绘制 medium 档阴影"

            theme = _use_theme("_p2_container_surface_dark", is_dark=True)
            after = _shadow_layer_calls(_render(container), "medium")
            assert after, "暗色主题应继续绘制 medium 档阴影"
            assert after[0]["fill"].r == theme.shadow_medium_color.r
            assert after[0]["fill"].g == theme.shadow_medium_color.g
            assert after[0]["fill"].b == theme.shadow_medium_color.b

    def test_radius_and_shadow_bounds_follow_theme_switch(self):
        with _restore_theme():
            container = Container(width=200, height=120, color=_bg_color(), shadow="light")
            container.layout(BoxConstraints.tight(200, 120))
            theme = _use_theme("_p2_container_surface_radius14", border_radius=14)
            assert theme.border_radius == 14
            assert container.effective_border_radius == 14.0

            layers = _shadow_layer_calls(_render(container), "light")
            expected_spread = float(theme.shadow_light_blur) / 2  # CSS blur 语义
            assert sorted(call["radius"] for call in layers)[-1] == pytest.approx(14.0 + expected_spread)
            # paint_bounds 随新主题的 blur / offset 重算
            sx, sy, sw, sh = shadow_group_bounds(200.0, 120.0, group="light")
            left, top, width, height = container.paint_bounds()
            assert (left, top) == (pytest.approx(sx), pytest.approx(sy))
            assert (left + width, top + height) == (pytest.approx(max(200.0, sx + sw)), pytest.approx(max(120.0, sy + sh)))
