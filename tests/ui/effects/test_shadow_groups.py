"""Effects.Shadow 阴影档位成组测试（审计 F-GT-05 / F-PRIM-04）。

覆盖：
- ``shadow="light"|"medium"|"secondary"`` 语义档位映射到同档 color / offset_y / blur；
- 默认档位为 light，不再出现「medium 颜色 + light 偏移/模糊」的跨档拼装；
- 显式 color / offset_y / blur_radius 为高级覆盖，只覆盖对应项；
- 非法档位抛 ``ValueError``；
- 渲染 ``draw_shadow`` 的颜色与几何来自同一档；
- ``paint_bounds`` 按当前档位外扩。
"""

from typing import List, Tuple

import pytest

from lyncui.core import Color
from lyncui.theme import theme_manager
from lyncui.ui.core import BoxConstraints, Component
from lyncui.ui.effects import Shadow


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
    """记录 draw_shadow 调用的最小图形上下文"""

    def __init__(self):
        self.shadows: List[Tuple] = []

    def draw_shadow(self, rect, color, offset_x, offset_y, blur_radius):
        self.shadows.append((rect, color, offset_x, offset_y, blur_radius))

    def draw_rectangle(self, *args, **kwargs):
        pass


def _make(shadow: Shadow) -> Shadow:
    shadow.layout(BoxConstraints(0, 500, 0, 500))
    return shadow


class TestShadowTierMapping:
    def test_default_tier_is_light_and_grouped(self):
        """默认 light 档：color / offset_y / blur 三者均来自 light 令牌。"""
        theme = theme_manager.current_theme
        sh = Shadow(child=_MockChild())
        assert sh.shadow == "light"
        assert sh.effective_shadow_color == theme.shadow_light_color
        assert sh.effective_offset_y == float(theme.shadow_light_offset_y)
        assert sh.effective_blur_radius == float(theme.shadow_light_blur)

    def test_default_tier_does_not_mix_medium_color(self):
        """回归 F-GT-05：默认不再使用 medium 颜色 + light 偏移/模糊。"""
        theme = theme_manager.current_theme
        sh = Shadow(child=_MockChild())
        assert sh.effective_shadow_color != theme.shadow_medium_color
        assert sh.effective_blur_radius != float(theme.shadow_medium_blur)
        assert sh.effective_offset_y != float(theme.shadow_medium_offset_y)

    @pytest.mark.parametrize("tier", ["light", "medium", "secondary"])
    def test_each_tier_reads_same_group(self, tier):
        """每个档位的 color / offset_y / blur 必须同档成组。"""
        theme = theme_manager.current_theme
        sh = Shadow(shadow=tier, child=_MockChild())
        assert sh.shadow == tier
        assert sh.effective_shadow_color == getattr(theme, f"shadow_{tier}_color")
        assert sh.effective_offset_y == float(getattr(theme, f"shadow_{tier}_offset_y"))
        assert sh.effective_blur_radius == float(getattr(theme, f"shadow_{tier}_blur"))

    def test_tier_case_insensitive(self):
        sh = Shadow(shadow="MEDIUM", child=_MockChild())
        assert sh.shadow == "medium"

    def test_invalid_tier_raises(self):
        with pytest.raises(ValueError):
            Shadow(shadow="huge", child=_MockChild())

    def test_offset_x_default_zero(self):
        """主题无横向 offset token：未覆盖时水平偏移为 0。"""
        assert Shadow(child=_MockChild()).effective_offset_x == 0.0


class TestShadowAdvancedOverrides:
    def test_custom_color_only_overrides_color(self):
        """显式 color 只覆盖颜色；offset_y / blur 仍取档位令牌。"""
        theme = theme_manager.current_theme
        custom = Color(10, 20, 30, 40)
        sh = Shadow(shadow="medium", color=custom, child=_MockChild())
        assert sh.effective_shadow_color == custom
        assert sh.effective_offset_y == float(theme.shadow_medium_offset_y)
        assert sh.effective_blur_radius == float(theme.shadow_medium_blur)

    def test_custom_geometry_only_overrides_geometry(self):
        """显式 offset_y / blur_radius 只覆盖几何；颜色仍取档位令牌。"""
        theme = theme_manager.current_theme
        sh = Shadow(shadow="secondary", offset_x=1.5, offset_y=2.5, blur_radius=7.0, child=_MockChild())
        assert sh.effective_shadow_color == theme.shadow_secondary_color
        assert sh.effective_offset_x == 1.5
        assert sh.effective_offset_y == 2.5
        assert sh.effective_blur_radius == 7.0

    def test_tier_switch_updates_unoverridden_fields(self):
        theme = theme_manager.current_theme
        sh = Shadow(child=_MockChild())
        sh.shadow = "secondary"
        assert sh.effective_shadow_color == theme.shadow_secondary_color
        assert sh.effective_blur_radius == float(theme.shadow_secondary_blur)
        assert sh.effective_offset_y == float(theme.shadow_secondary_offset_y)


class TestShadowRenderAndBounds:
    def test_render_uses_same_tier_values(self):
        """draw_shadow 的颜色 / offset / blur 必须来自同一档（light 默认）。"""
        theme = theme_manager.current_theme
        sh = _make(Shadow(child=_MockChild()))
        ctx = _MockCtx()
        sh.render(ctx)

        assert len(ctx.shadows) == 1
        _rect, color, ox, oy, blur = ctx.shadows[0]
        assert color == theme.shadow_light_color
        assert ox == 0.0
        assert oy == float(theme.shadow_light_offset_y)
        assert blur == float(theme.shadow_light_blur)

    def test_render_secondary_tier(self):
        theme = theme_manager.current_theme
        sh = _make(Shadow(shadow="secondary", child=_MockChild()))
        ctx = _MockCtx()
        sh.render(ctx)
        _rect, color, _ox, oy, blur = ctx.shadows[0]
        assert color == theme.shadow_secondary_color
        assert oy == float(theme.shadow_secondary_offset_y)
        assert blur == float(theme.shadow_secondary_blur)

    def test_paint_bounds_follow_tier_geometry(self):
        """paint_bounds 按当前档位的 offset_y / blur 外扩。"""
        theme = theme_manager.current_theme
        sh = Shadow(shadow="secondary", child=_MockChild())
        sh.width, sh.height = 50.0, 30.0
        blur = float(theme.shadow_secondary_blur)
        oy = float(theme.shadow_secondary_offset_y)

        x0, y0, w, h = sh.paint_bounds()
        assert x0 == -blur
        assert y0 == min(0.0, oy - blur)
        assert w == 50.0 + blur * 2
        assert h == (oy + 30.0 + blur) - y0
