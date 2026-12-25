"""测试 ThemeManager 主题管理器"""

import pytest

from lyncui.core import Color
from lyncui.theme.manager import ThemeManager
from lyncui.theme.theme import SeedTokens, Theme


class TestSeedTokens:
    def test_default_values(self):
        seeds = SeedTokens()
        assert seeds.name == "light"
        assert seeds.is_dark is False
        assert seeds.color_primary == "#1677ff"
        assert seeds.border_radius == 6
        assert seeds.font_size_base == 14

    def test_custom_values(self):
        seeds = SeedTokens(
            name="custom",
            is_dark=True,
            color_primary="#FF0000",
            font_size_base=16,
        )
        assert seeds.name == "custom"
        assert seeds.is_dark is True
        assert seeds.color_primary == "#FF0000"
        assert seeds.font_size_base == 16


class TestTheme:
    def test_default_light_theme(self):
        theme = Theme(SeedTokens(name="light", is_dark=False))
        assert theme.name == "light"
        assert theme.is_dark is False

    def test_default_dark_theme(self):
        theme = Theme(SeedTokens(name="dark", is_dark=True))
        assert theme.name == "dark"
        assert theme.is_dark is True

    def test_primary_color(self):
        theme = Theme(SeedTokens())
        assert isinstance(theme.primary, Color)

    def test_neutral_colors(self):
        theme = Theme(SeedTokens())
        assert isinstance(theme.text, Color)
        assert isinstance(theme.bg_container, Color)
        assert isinstance(theme.border, Color)

    def test_font_sizes(self):
        theme = Theme(SeedTokens(font_size_base=14))
        assert theme.font_size_base == 14
        assert theme.font_size_sm == 12
        assert theme.font_size_xs == 10
        assert theme.font_size_lg == 16
        assert theme.font_size_xl == 18

    def test_heights(self):
        theme = Theme(SeedTokens())
        assert theme.height_small == 24
        assert theme.height_default == 32
        assert theme.height_large == 40

    def test_border_radius(self):
        theme = Theme(SeedTokens(border_radius=6))
        assert theme.border_radius == 6
        assert theme.border_radius_sm == 4
        assert theme.border_radius_xs == 2
        assert theme.border_radius_lg == 8   # antd 5.x: lg = 8
        assert theme.border_radius_xl == 16  # antd 5.x: xl = 16
        assert theme.border_radius_full == 9999

    def test_border_radius_lg_xl_follow_seed(self):
        """lg/xl 随种子派生：自定义 base 时档位保持单调，不硬编码 8/16"""
        theme = Theme(SeedTokens(border_radius=12))
        assert theme.border_radius_sm == 10
        assert theme.border_radius_xs == 8
        assert theme.border_radius_lg == 14
        assert theme.border_radius_xl == 22
        assert (
            theme.border_radius_xs
            < theme.border_radius_sm
            < theme.border_radius
            < theme.border_radius_lg
            < theme.border_radius_xl
        )

    def test_dark_theme_different(self):
        light = Theme(SeedTokens(name="light", is_dark=False))
        dark = Theme(SeedTokens(
            name="dark", is_dark=True,
            color_bg_base="#000000",
            color_text_base="#FFFFFF",
        ))
        assert light.text != dark.text
        assert light.bg_container != dark.bg_container

    def test_animation_tokens(self):
        theme = Theme(SeedTokens())
        assert theme.duration_fast == 0.1
        assert theme.duration_base == 0.2
        assert theme.duration_slow == 0.3
        assert theme.duration_slower == 0.4

    def test_breakpoint_tokens(self):
        theme = Theme(SeedTokens())
        assert theme.breakpoint_sm == 768
        assert theme.breakpoint_md == 992
        assert theme.breakpoint_lg == 1200

    def test_overrides_int_token(self):
        theme = Theme(SeedTokens(overrides={"font_size_sm": 13}))
        assert theme.font_size_sm == 13
        assert theme.font_size_base == 14  # 未覆盖的 token 不受影响

    def test_overrides_hex_string_converted_to_color(self):
        theme = Theme(SeedTokens(overrides={"primary": "#FF0000"}))
        assert isinstance(theme.primary, Color)
        assert theme.primary == Color.from_hex("#FF0000")

    def test_overrides_color_instance(self):
        theme = Theme(SeedTokens(overrides={"bg_container": Color(10, 20, 30)}))
        assert theme.bg_container == Color(10, 20, 30)

    def test_overrides_applied_after_derive(self):
        # border_radius_lg 在 _derive 中有二次修正（硬编码为 8），overrides 必须晚于它生效
        theme = Theme(SeedTokens(overrides={"border_radius_lg": 12}))
        assert theme.border_radius_lg == 12

    def test_overrides_do_not_recompute_derived_tokens(self):
        """方案 B：overrides 是最终覆盖，不重算派生 token（文档化语义）。"""
        baseline = Theme(SeedTokens())
        overridden = Theme(SeedTokens(overrides={"primary": "#FF0000"}))
        assert overridden.primary == Color.from_hex("#FF0000")
        # 派生链仍基于种子计算，不随最终覆盖重算
        assert overridden.primary_bg == baseline.primary_bg
        assert overridden.primary_hover == baseline.primary_hover

    def test_seed_change_recomputes_derived_tokens(self):
        """通过种子改主色时派生 token 一致重算（推荐做法）。"""
        baseline = Theme(SeedTokens())
        themed = Theme(SeedTokens(color_primary="#FF0000"))
        assert themed.primary == Color.from_hex("#FF0000")
        assert themed.primary_bg != baseline.primary_bg
        assert themed.primary_hover != baseline.primary_hover
        assert themed.primary_active != baseline.primary_active

    def test_overrides_unknown_token_raises(self):
        with pytest.raises(ValueError, match="priamry"):
            Theme(SeedTokens(overrides={"priamry": "#FF0000"}))

    def test_overrides_private_key_raises(self):
        with pytest.raises(ValueError, match="_seeds"):
            Theme(SeedTokens(overrides={"_seeds": None}))


class TestThemeManager:
    def _make_manager(self):
        tm = ThemeManager()
        tm.register(Theme(SeedTokens(name="light", is_dark=False)))
        tm.register(Theme(SeedTokens(name="dark", is_dark=True)))
        tm.set_theme("light")
        return tm

    def test_default_creation(self):
        tm = self._make_manager()
        assert tm.current_theme is not None
        assert tm.current_theme.name == "light"

    def test_register_theme(self):
        tm = self._make_manager()
        custom = Theme(SeedTokens(name="custom"))
        tm.register(custom)
        assert tm.current_theme.name == "light"  # default unchanged

    def test_set_theme(self):
        tm = self._make_manager()
        tm.set_theme("dark")
        assert tm.current_theme.name == "dark"
        assert tm.current_theme.is_dark is True

    def test_set_theme_raises_on_nonexistent(self):
        tm = self._make_manager()
        with pytest.raises(ValueError):
            tm.set_theme("nonexistent")

    def test_theme_change_listener(self):
        tm = self._make_manager()
        changes = []

        def listener(theme_name):
            changes.append(theme_name)

        tm.add_listener(listener)
        tm.set_theme("dark")
        assert "dark" in changes

    def test_remove_listener(self):
        tm = self._make_manager()
        changes = []

        def listener(theme_name):
            changes.append(theme_name)

        tm.add_listener(listener)
        tm.remove_listener(listener)
        tm.set_theme("dark")
        assert len(changes) == 0

    def test_multiple_theme_switches(self):
        tm = self._make_manager()
        tm.set_theme("dark")
        assert tm.current_theme.name == "dark"
        tm.set_theme("light")
        assert tm.current_theme.name == "light"


class TestFontFamilySeed:
    """font_family 种子 → Font 默认族（架构审查：seed 此前无消费者）"""

    def test_css_stack_resolution(self):
        from lyncui.theme.theme import resolve_primary_font_family

        assert (
            resolve_primary_font_family(
                "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"
            )
            == "Microsoft YaHei"
        )
        assert resolve_primary_font_family("'Segoe UI', sans-serif") == "Segoe UI"
        assert resolve_primary_font_family("Inter, -apple-system, sans-serif") == "Inter"
        assert resolve_primary_font_family("Consolas") == "Consolas"
        assert resolve_primary_font_family("") == "Microsoft YaHei"

    def test_single_family_seed_flows_to_font_default(self):
        from lyncui.core import Font
        from lyncui.theme import theme_manager

        tm = ThemeManager()
        tm.register(Theme(SeedTokens(name="mono", font_family="Consolas")))
        try:
            assert tm.current_theme.name == "mono"
            assert Font().family == "Consolas"
            # 显式 family 优先于主题默认
            assert Font(family="Arial").family == "Arial"
        finally:
            theme_manager.set_theme("light")
        assert Font().family == "Microsoft YaHei"
