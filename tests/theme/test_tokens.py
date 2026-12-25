"""测试新主题系统"""

import pytest

from lyncui.core import Color
from lyncui.theme import SeedTokens, Theme, theme_manager


class TestSeedTokens:
    def test_default_values(self):
        seeds = SeedTokens()
        assert seeds.name == "light"
        assert seeds.is_dark is False
        assert seeds.color_primary == "#1677ff"
        assert seeds.color_success == "#52c41a"
        assert seeds.color_warning == "#faad14"
        assert seeds.color_error == "#ff4d4f"
        assert seeds.color_info == "#1677ff"
        assert seeds.color_bg_base == "#FFFFFF"
        assert seeds.color_text_base == "#000000"
        assert seeds.border_radius == 6
        assert seeds.font_size_base == 14
        assert seeds.spacing_unit == 4
        assert seeds.height_small == 24
        assert seeds.height_default == 32
        assert seeds.height_large == 40

    def test_custom_values(self):
        seeds = SeedTokens(
            name="custom",
            color_primary="#123456",
            border_radius=8,
            font_size_base=16,
        )
        assert seeds.name == "custom"
        assert seeds.color_primary == "#123456"
        assert seeds.border_radius == 8
        assert seeds.font_size_base == 16


class TestTheme:
    def test_theme_from_seeds(self):
        seeds = SeedTokens()
        theme = Theme(seeds)
        assert theme.name == "light"
        assert theme.is_dark is False

    def test_theme_color_properties_are_color_objects(self):
        theme = Theme(SeedTokens())
        assert isinstance(theme.primary, Color)
        assert isinstance(theme.success, Color)
        assert isinstance(theme.warning, Color)
        assert isinstance(theme.error, Color)
        assert isinstance(theme.info, Color)
        assert isinstance(theme.text, Color)
        assert isinstance(theme.text_secondary, Color)
        assert isinstance(theme.bg_container, Color)
        assert isinstance(theme.bg_layout, Color)
        assert isinstance(theme.border, Color)
        assert isinstance(theme.white, Color)
        assert isinstance(theme.black, Color)

    def test_theme_font_sizes(self):
        theme = Theme(SeedTokens())
        assert theme.font_size_base == 14
        assert theme.font_size_sm == 12
        assert theme.font_size_xs == 10
        assert theme.font_size_lg == 16
        assert theme.font_size_xl == 18

    def test_theme_line_heights(self):
        """行高令牌与字号配对（比例对齐 antd lineHeight/SM/LG）。"""
        theme = Theme(SeedTokens())
        assert theme.line_height_sm == 20
        assert theme.line_height_base == 22
        assert theme.line_height_lg == 24
        assert theme.line_height_xl == 26

    def test_theme_line_heights_follow_font_size_seed(self):
        theme = Theme(SeedTokens(font_size_base=16))
        assert theme.line_height_base == round(16 * 1.57)
        assert theme.line_height_sm == round(14 * 1.67)

    def test_theme_bg_code_is_dark_surface(self):
        """bg_code：两个主题下均为深色表面（Console / 代码块）。"""
        light = Theme(SeedTokens(name="light", is_dark=False))
        dark = Theme(SeedTokens(name="dark", is_dark=True, color_bg_base="#000000", color_text_base="#FFFFFF"))
        # 亮色主题：接近 #1F1F1F（背景基色混入 88% 文字色）
        assert light.bg_code.r < 64 and light.bg_code.g < 64 and light.bg_code.b < 64
        # 暗色主题：比页面底色更深，仍是深色表面
        assert dark.bg_code.r < 32 and dark.bg_code.g < 32 and dark.bg_code.b < 32
        assert dark.bg_code.r <= dark.bg_layout.r

    def test_theme_heights(self):
        theme = Theme(SeedTokens())
        assert theme.height_small == 24
        assert theme.height_default == 32
        assert theme.height_large == 40

    def test_theme_border_radius(self):
        theme = Theme(SeedTokens())
        assert theme.border_radius == 6
        assert theme.border_radius_sm == 4
        assert theme.border_radius_xs == 2
        assert theme.border_radius_lg == 8   # antd 5.x: lg = 8
        assert theme.border_radius_xl == 16  # antd 5.x: xl = 16
        assert theme.border_radius_full == 9999


class TestThemeManager:
    def test_current_theme_is_not_none(self):
        assert theme_manager.current_theme is not None

    def test_default_theme_is_light(self):
        assert theme_manager.current_theme.name == "light"
        assert theme_manager.current_theme.is_dark is False

    def test_set_theme_dark(self):
        theme_manager.set_theme("dark")
        try:
            assert theme_manager.current_theme.name == "dark"
            assert theme_manager.current_theme.is_dark is True
        finally:
            theme_manager.set_theme("light")

    def test_set_theme_invalid_raises(self):
        with pytest.raises(ValueError, match="not registered"):
            theme_manager.set_theme("nonexistent")

    def test_listener_notified(self):
        calls = []
        theme_manager.add_listener(lambda name: calls.append(name))
        try:
            theme_manager.set_theme("dark")
            assert calls == ["dark"]
        finally:
            theme_manager.set_theme("light")
            calls.clear()
            theme_manager.remove_listener(lambda name: None)

    def test_dark_theme_colors_differ(self):
        theme_manager.set_theme("dark")
        try:
            dark_theme = theme_manager.current_theme
            theme_manager.set_theme("light")
            light_theme = theme_manager.current_theme
            # Dark theme should have different bg colors
            assert dark_theme.bg_container != light_theme.bg_container
        finally:
            theme_manager.set_theme("light")


class TestComponentTokenCleanup:
    """T12b：Button 默认色 / Tag 尺寸 / Alert 间距已移出 Theme。"""

    def test_legacy_button_default_tokens_removed(self):
        theme = Theme(SeedTokens())
        for name in (
            "default_color",
            "default_bg",
            "default_border",
            "default_hover_color",
            "default_hover_bg",
            "default_hover_border",
            "default_active_color",
            "default_active_bg",
            "default_active_border",
            "default_disabled_color",
            "default_disabled_bg",
            "default_disabled_border",
        ):
            assert not hasattr(theme, name), name

    def test_legacy_tag_alert_tokens_removed(self):
        theme = Theme(SeedTokens())
        for name in (
            "tag_height",
            "tag_height_small",
            "tag_height_large",
            "tag_close_size",
            "alert_padding_v",
            "alert_padding_h",
        ):
            assert not hasattr(theme, name), name

    def test_overrides_still_work(self):
        theme = Theme(SeedTokens(overrides={"primary_bg": "#00FF00"}))
        assert theme.primary_bg == Color.from_hex("#00FF00")


# ==================== 选中面 / 文本选区令牌 ====================


def _theme_pair():
    light = Theme(SeedTokens(name="light", is_dark=False))
    dark = Theme(
        SeedTokens(name="dark", is_dark=True, color_bg_base="#000000", color_text_base="#FFFFFF")
    )
    return light, dark


class TestSelectionSurfaceTokens:
    """选中面统一走 AntD colorPrimaryBg；文本选区使用独立半透明令牌。"""

    def test_primary_bg_is_antd_primary_bg(self):
        for theme in _theme_pair():
            palette = theme.primary_palette
            expected = palette[3] if theme.is_dark else palette[1]
            assert theme.primary_bg == expected

    def test_text_selection_bg_is_translucent_primary(self):
        for theme in _theme_pair():
            assert theme.text_selection_bg == theme.primary.with_alpha(60)

    def test_primary_bg_hover_tracks_map_token(self):
        for theme in _theme_pair():
            palette = theme.primary_palette
            expected = palette[4] if theme.is_dark else palette[2]
            assert theme.primary_bg_hover == expected
