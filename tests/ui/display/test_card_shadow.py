"""Card hover 阴影（light 成组）与表面圆角（border_radius_lg）回归测试（P1-A）。

覆盖 F-DA-14 / F-DA-19：
- hover 阴影 = light 档成组软阴影（真实 blur + 下移 offset），不再使用实心 medium 偏移矩形；
- 表面圆角统一 ``theme.border_radius_lg``（随 SeedTokens 派生）；
- 阴影溢出布局矩形的 ``paint_bounds()`` 保守覆盖；
- 暗色主题下阴影令牌跟随。
"""

from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import BoxConstraints, Card, Text
from lyncui.ui.feedback._shadow import _LAYERS, shadow_group_bounds

from ._spy_context import SpyContext


def _light_color():
    return theme_manager.current_theme.shadow_light_color


def _render(card) -> SpyContext:
    ctx = SpyContext()
    card.render(ctx)
    return ctx


def _light_shadow_calls(ctx: SpyContext):
    color = _light_color()
    layer_alpha = max(1, round(color.a / _LAYERS))
    return [
        call
        for call in ctx.calls
        if call["method"] == "draw_rectangle"
        and call.get("fill") is not None
        and call["fill"].a == layer_alpha
        and call["fill"].r == color.r
        and call["fill"].g == color.g
        and call["fill"].b == color.b
    ]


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


class TestCardHoverShadow:
    def test_hover_draws_light_group_layers(self):
        with _restore_theme():
            card = Card(child=Text("x"), hoverable=True)
            card.layout(BoxConstraints.tight(200, 120))
            card._hovered = True
            ctx = _render(card)
            theme = theme_manager.current_theme

            layers = _light_shadow_calls(ctx)
            assert len(layers) == _LAYERS, "hover 阴影应为 light 档 8 层软阴影"
            radii = sorted(call["radius"] for call in layers)
            spread = float(theme.shadow_light_blur) / 2  # CSS blur 语义：外侧 = blur / 2
            assert radii[0] == card.effective_border_radius + spread / _LAYERS
            assert radii[-1] == card.effective_border_radius + spread

            # 删除「实心 medium 偏移矩形」hack：不再出现整档 medium 颜色填充
            assert not any(call.get("fill") == theme.shadow_medium_color for call in ctx.calls)

    def test_no_shadow_before_hover(self):
        with _restore_theme():
            card = Card(child=Text("x"), hoverable=True)
            card.layout(BoxConstraints.tight(200, 120))
            ctx = _render(card)
            assert _light_shadow_calls(ctx) == []

    def test_paint_bounds_cover_light_shadow(self):
        with _restore_theme():
            theme = theme_manager.current_theme
            card = Card(child=Text("x"), hoverable=True)
            card.layout(BoxConstraints.tight(200, 100))
            sx, sy, sw, sh = shadow_group_bounds(card.width, card.height, group="light")
            left, top, width, height = card.paint_bounds()
            assert left <= sx + 1e-6
            assert top <= sy + 1e-6
            assert left + width >= sx + sw - 1e-6
            assert top + height >= sy + sh - 1e-6
            assert float(theme.shadow_light_offset_y) > 0


class TestCardSurfaceRadius:
    def test_default_radius_is_lg(self):
        with _restore_theme():
            card = Card(child=Text("x"))
            assert card.effective_border_radius == theme_manager.current_theme.border_radius_lg
            assert card._root is not None
            assert card._root.border_radius == theme_manager.current_theme.border_radius_lg

    def test_radius_follows_seed_tokens(self):
        with _restore_theme():
            theme = _use_theme("_p1a_card_radius", border_radius=14)
            assert theme.border_radius_lg == 16
            card = Card(child=Text("x"))
            assert card.effective_border_radius == 16
            assert card._root is not None
            assert card._root.border_radius == 16

    def test_custom_radius_still_wins(self):
        with _restore_theme():
            card = Card(child=Text("x"), border_radius=4)
            assert card.effective_border_radius == 4


class TestCardShadowThemeSwitch:
    def test_dark_theme_shadow_tokens_follow(self):
        with _restore_theme():
            _use_theme("_p1a_card_dark", is_dark=True)
            theme = theme_manager.current_theme
            card = Card(child=Text("x"), hoverable=True)
            card.layout(BoxConstraints.tight(200, 120))
            card._hovered = True
            ctx = _render(card)
            layers = _light_shadow_calls(ctx)
            assert layers, "暗色主题下仍应绘制 hover 阴影"
            assert layers[0]["fill"].r == theme.shadow_light_color.r
            assert layers[0]["fill"].a <= theme.shadow_light_color.a
