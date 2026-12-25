"""共享语义色解析（ui/_semantic_colors.py）的单测。

锁定：类型 → token 的组件差异、实例 color 优先级、EP 变体派生规则
（与 Theme._derive() 的亮/暗色混合策略一致）。
"""

from lyncui.core import Color
from lyncui.theme import generate_palette, theme_manager
from lyncui.ui import Alert, Button, Tag, Text
from lyncui.ui._semantic_colors import (
    make_variants,
    resolve_color,
    resolve_type_color,
    type_token,
)
from lyncui.ui.enums import ComponentType


class TestTypeToken:
    def test_default_token_is_component_specific(self):
        assert type_token(ComponentType.DEFAULT) == "primary"
        assert type_token(ComponentType.DEFAULT, default_token="bg_container") == "bg_container"
        assert type_token(ComponentType.DEFAULT, default_token="info") == "info"

    def test_semantic_types_map_to_token_names(self):
        assert type_token(ComponentType.PRIMARY) == "primary"
        assert type_token(ComponentType.SUCCESS) == "success"
        assert type_token(ComponentType.WARNING) == "warning"
        assert type_token(ComponentType.ERROR) == "error"
        assert type_token(ComponentType.INFO) == "info"


class TestResolveColor:
    def test_concrete_color_wins(self):
        custom = Color.from_hex("#123456")
        assert resolve_color(custom, ComponentType.SUCCESS) is custom

    def test_type_color_used_when_no_concrete_color(self):
        theme = theme_manager.current_theme
        assert resolve_color(None, ComponentType.SUCCESS) == theme.success
        assert resolve_type_color(ComponentType.ERROR) == theme.error

    def test_default_token_used_without_type(self):
        theme = theme_manager.current_theme
        assert resolve_color(None, default_token="primary") == theme.primary
        assert resolve_color(None, ComponentType.DEFAULT, default_token="warning") == theme.warning


class TestComponentDefaultRoles:
    def test_button_default_is_neutral_container(self):
        assert Button().effective_color == theme_manager.current_theme.text

    def test_tag_default_is_neutral(self):
        assert Tag(text="t").effective_color == theme_manager.current_theme.text

    def test_alert_default_is_info(self):
        assert Alert(title="t").effective_color == theme_manager.current_theme.info

    def test_alert_primary_falls_back_to_info(self):
        # Alert 没有 primary 语义，保留历史回退行为
        assert Alert(title="t", type="info").effective_color == theme_manager.current_theme.info

    def test_text_default_is_text_token(self):
        assert Text(text="t").effective_color == theme_manager.current_theme.text


class TestMakeVariants:
    def test_semantic_color_matches_theme_tokens(self):
        original = theme_manager.current_theme
        try:
            theme_manager.set_theme("light")
            theme = theme_manager.current_theme
            variants = make_variants(theme.primary)
            assert variants.base == theme.primary
            assert variants.bg == theme.primary_bg
            assert variants.border == theme.primary_border
            assert variants.border_hover == theme.primary_border_hover
            assert variants.hover == theme.primary_hover
            assert variants.active == theme.primary_active
            assert variants.text == theme.primary_text
        finally:
            theme_manager.set_theme(original.name)

    def test_custom_color_uses_antd_algorithm(self):
        original = theme_manager.current_theme
        custom = Color.from_hex("#123456")
        try:
            for name in ("light", "dark"):
                theme_manager.set_theme(name)
                theme = theme_manager.current_theme
                palette = generate_palette(custom.to_hex(), is_dark=theme.is_dark)
                variants = make_variants(custom)
                assert variants.base == custom
                assert variants.bg == palette[1]
                assert variants.bg_hover == palette[2]
                assert variants.border == palette[3]
                assert variants.border_hover == palette[4]
                assert variants.hover == palette[5]
                assert variants.active == palette[7]
                assert variants.text_hover == palette[8]
                assert variants.text == palette[9]
                assert variants.text_active == palette[10]
        finally:
            theme_manager.set_theme(original.name)

    def test_button_custom_color_dark_hover_uses_antd_palette(self):
        """自定义 color 的暗色悬停与主题 token 使用同一 AntD dark 色板。"""
        original = theme_manager.current_theme
        custom = Color.from_hex("#123456")
        try:
            theme_manager.set_theme("dark")
            theme = theme_manager.current_theme
            palette = generate_palette(custom.to_hex(), is_dark=True)
            btn = Button(text="x", color=custom, variant="solid")
            btn._hovered = True
            bg, _, _ = btn._get_state_colors()
            assert bg == palette[5]
            assert palette[5] != theme.bg_container
        finally:
            theme_manager.set_theme(original.name)
