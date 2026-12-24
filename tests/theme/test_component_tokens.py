"""组件颜色 token 层（ui/_component_tokens.py）单测。

T3 的目标是「resolver 输出 = 组件当前行为」：这里直接对比 resolver 与
Button/Tag/Alert 的现有内部方法，逐值锁定；同时验证 resolver 显式接收
``theme``、不读全局单例。
"""

from dataclasses import fields

import pytest

from tiny_gui.core import Color
from tiny_gui.theme import SeedTokens, Theme, generate_palette, theme_manager
from tiny_gui.ui import Alert, Button, Tag
from tiny_gui.ui._component_tokens import (
    COLOR_SCHEMAS,
    AlertColors,
    ButtonColors,
    ResultColors,
    StateColors,
    TagColors,
    alert_colors,
    button_colors,
    tag_close_hover_bg,
    tag_colors,
)
from tiny_gui.ui._semantic_colors import make_variants
from tiny_gui.ui.enums import AlertType, ComponentType

CUSTOM = Color.from_hex("#123456")
TYPES = (
    ComponentType.DEFAULT,
    ComponentType.PRIMARY,
    ComponentType.SUCCESS,
    ComponentType.WARNING,
    ComponentType.ERROR,
    ComponentType.INFO,
    ComponentType.CONFIRM,
)
STATES = ("normal", "hover", "active", "disabled")


@pytest.fixture(params=("light", "dark"))
def theme_name(request):
    original = theme_manager.current_theme.name
    theme_manager.set_theme(request.param)
    try:
        yield request.param
    finally:
        theme_manager.set_theme(original)


def _apply_state(btn: Button, state: str) -> None:
    if state == "disabled":
        btn.disabled = True
    elif state == "active":
        btn._pressed = True
    elif state == "hover":
        btn._hovered = True


_BUTTON_COLORS = ("default", "primary", "danger", "success", "warning", "info")
_BUTTON_VARIANTS = ("outlined", "solid", "filled", "text")


@pytest.mark.parametrize("color", _BUTTON_COLORS)
@pytest.mark.parametrize("variant", _BUTTON_VARIANTS)
@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("use_custom", (False, True))
def test_button_resolver_matches_component(theme_name, color, variant, state, use_custom):
    theme = theme_manager.current_theme
    custom = CUSTOM if use_custom else None
    btn = Button(text="x", color=color if custom is None else custom, variant=variant)
    _apply_state(btn, state)

    resolved = button_colors(
        theme,
        color if custom is None else "primary",
        variant,
        custom_color=custom,
        state=state,
    )
    assert isinstance(resolved, StateColors)
    assert (resolved.bg, resolved.border, resolved.text) == btn._get_state_colors()


@pytest.mark.parametrize("color", ("default", "primary", "danger", "success", "warning", "info"))
@pytest.mark.parametrize("variant", ("filled", "outlined", "solid"))
@pytest.mark.parametrize("use_custom", (False, True))
def test_tag_resolver_matches_component(theme_name, color, variant, use_custom):
    theme = theme_manager.current_theme
    custom = CUSTOM if use_custom else None
    tag = Tag(text="x", color=color if custom is None else custom, variant=variant)

    resolved = tag_colors(
        theme,
        color if custom is None else "primary",
        variant,
        custom_color=custom,
    )
    assert isinstance(resolved, TagColors)
    assert {"bg": resolved.bg, "border": resolved.border, "text": resolved.text} == tag._get_colors()
    assert resolved.close_hover_bg == tag._get_close_hover_bg()
    assert (
        tag_close_hover_bg(
            theme,
            color if custom is None else "primary",
            variant,
            custom_color=custom,
        )
        == tag._get_close_hover_bg()
    )


@pytest.mark.parametrize("ctype", tuple(AlertType))
@pytest.mark.parametrize("use_custom", (False, True))
def test_alert_resolver_matches_component(theme_name, ctype, use_custom):
    theme = theme_manager.current_theme
    custom = CUSTOM if use_custom else None
    alert = Alert(title="x", type=ctype, color=custom)

    resolved = alert_colors(theme, ctype, custom_color=custom)
    assert isinstance(resolved, AlertColors)
    component = alert._get_type_colors()
    assert resolved.bg == component["bg"]
    assert resolved.border == component["border"]
    assert resolved.title == (custom if use_custom else component["title"])
    assert alert.effective_color == resolved.title


def test_resolver_uses_explicit_theme_not_global():
    current = theme_manager.current_theme
    other = Theme(
        SeedTokens(
            name="_component_token_theme_test",
            overrides={
                "primary": "#111111",
                "primary_bg": "#222222",
                "primary_border": "#333333",
                "primary_border_hover": "#444444",
                "primary_hover": "#555555",
                "primary_active": "#666666",
                "info_bg": "#777777",
                "info_border": "#888888",
                "info": "#999999",
            },
        )
    )
    assert other.primary != current.primary

    colors = button_colors(other, "primary", "solid", state="normal")
    assert colors.bg == Color.from_hex("#111111")

    tag = tag_colors(other, "primary")
    assert tag.bg == Color.from_hex("#222222")
    # antd filled Tag：边框透明
    assert tag.border.a == 0
    assert tag.text == Color.from_hex("#111111")

    neutral = tag_colors(other, None)
    assert neutral.bg == other.fill_tertiary
    assert neutral.text == other.text

    alert = alert_colors(other, ComponentType.DEFAULT)
    assert alert.bg == Color.from_hex("#777777")
    assert alert.border == Color.from_hex("#888888")
    assert alert.title == Color.from_hex("#999999")


def test_make_variants_accepts_explicit_theme():
    current = theme_manager.current_theme
    other = Theme(SeedTokens(name="_make_variants_theme_test", is_dark=True))
    base = Color.from_hex("#123456")
    variants = make_variants(base, theme=other)
    other_palette = generate_palette(base.to_hex(), is_dark=True)
    assert variants.bg == other_palette[1]
    assert variants.border == other_palette[3]
    assert variants.hover == other_palette[5]
    assert variants.active == other_palette[7]

    # 默认参数仍读取当前主题
    current_palette = generate_palette(base.to_hex(), is_dark=current.is_dark)
    assert make_variants(base).bg == current_palette[1]
    assert make_variants(base).hover == current_palette[5]


def test_invalid_state_raises():
    theme = theme_manager.current_theme
    with pytest.raises(ValueError, match="Unknown button state"):
        button_colors(theme, "primary", "solid", state="unknown")


def test_color_schemas_cover_component_fields():
    phase1 = {
        "Button",
        "Tag",
        "Alert",
        "Result",
        "Input",
        "Card",
        "Table",
        "Select",
    }
    # Phase 2 扩颜色 schema：高价值组件 + Image / PreviewGroup / Fullscreen
    phase2 = {
        "Menu",
        "Tabs",
        "Modal",
        "Drawer",
        "Message",
        "Notification",
        "Steps",
        "Timeline",
        "Pagination",
        "Tree",
        "Upload",
        "Transfer",
        "Chart",
        "Image",
        "PreviewGroup",
        "Fullscreen",
    }
    # Phase 3 扩颜色 schema：剩余组件（表单状态控件 / 展示 / 导航 / 反馈）
    phase3 = {
        "Cascader",
        "TreeSelect",
        "Checkbox",
        "Radio",
        "Switch",
        "Slider",
        "Rate",
        "Progress",
        "Segmented",
        "Avatar",
        "Badge",
        "Collapse",
        "Divider",
        "Carousel",
        "Empty",
        "Icon",
        "Scrollbar",
        "Skeleton",
        "Breadcrumb",
        "Dropdown",
        "Tooltip",
        "Popover",
        "Splitter",
        "Svg",
        "Spin",
        "SimpleLoading",
        "DotLoading",
        "ModalMask",
        # antd 对齐补充：FormItem / Descriptions / InputNumber 颜色 token
        "FormItem",
        "Descriptions",
        "InputNumber",
        "DatePicker",
        "Calendar",
        "FloatingWindow",
    }
    assert set(COLOR_SCHEMAS) == phase1 | phase2 | phase3
    assert set(COLOR_SCHEMAS["Button"]) == {f.name for f in fields(ButtonColors)}
    assert set(COLOR_SCHEMAS["Tag"]) == {f.name for f in fields(TagColors)}
    assert set(COLOR_SCHEMAS["Alert"]) == {f.name for f in fields(AlertColors)}
    assert set(COLOR_SCHEMAS["Result"]) == {f.name for f in fields(ResultColors)}
    from tiny_gui.ui._component_tokens import CardColors, InputColors, SelectColors, TableColors

    assert set(COLOR_SCHEMAS["Input"]) == {f.name for f in fields(InputColors)}
    assert set(COLOR_SCHEMAS["Card"]) == {f.name for f in fields(CardColors)}
    assert set(COLOR_SCHEMAS["Table"]) == {f.name for f in fields(TableColors)}
    assert set(COLOR_SCHEMAS["Select"]) == {f.name for f in fields(SelectColors)}
    assert all(isinstance(schema, dict) and schema for schema in COLOR_SCHEMAS.values())
