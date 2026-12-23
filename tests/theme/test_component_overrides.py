"""组件级覆盖 API（SeedTokens(components=...)）测试（T9）。

覆盖：颜色 / 尺寸、共存、优先级（实例 > 组件覆盖 > 默认）、校验错误、
主题切换后重新解析，以及无覆盖时与 EP parity 一致。
"""

import itertools

import pytest

from tiny_gui.core import Color
from tiny_gui.theme import SeedTokens, Theme, generate_palette, theme_manager
from tiny_gui.ui import Alert, Button, Tag
from tiny_gui.ui._component_tokens import alert_colors, button_colors, tag_colors
from tiny_gui.ui._metrics import alert_metrics, control_metrics, tag_metrics
from tiny_gui.ui.enums import ButtonType, ComponentSize, ComponentType

CUSTOM = Color.from_hex("#010203")
_seq = itertools.count()


@pytest.fixture
def make_theme():
    original = theme_manager.current_theme.name
    created = []

    def _make(components, **seed_kwargs):
        name = f"_component_override_test_{next(_seq)}"
        theme = Theme(SeedTokens(name=name, components=components, **seed_kwargs))
        theme_manager.register(theme)
        created.append(name)
        theme_manager.set_theme(name)
        return theme

    yield _make
    theme_manager.set_theme(original)


def test_theme_stores_readonly_components():
    seeds = SeedTokens(components={"Button": {"height": 40, "bg": "#123456"}})
    theme = Theme(seeds)
    assert theme.components["Button"]["height"] == 40
    with pytest.raises(TypeError):
        theme.components["Button"] = {}  # type: ignore[index]
    with pytest.raises(AttributeError):
        theme.components = {}  # type: ignore[misc]


def test_register_rejects_unknown_component():
    name = f"_invalid_component_{next(_seq)}"
    theme = Theme(SeedTokens(name=name, components={"Nope": {"bg": "#123456"}}))
    with pytest.raises(ValueError, match="Unknown component"):
        theme_manager.register(theme)
    with pytest.raises(ValueError, match="not registered"):
        theme_manager.set_theme(name)


@pytest.mark.parametrize(
    "components, pattern",
    (
        ({"Button": {"nope": 1}}, "Unknown token"),
        ({"Button": {"bg": 123}}, "must be Color"),
        ({"Button": {"bg": "#GGGGGG"}}, "must be Color"),
        ({"Button": {"height": "40"}}, "must be int/float"),
        ({"Button": {"height": True}}, "must be int/float"),
        ({"Button": {"height": -1}}, ">= 0"),
        ({"Tag": {"close_size": float("nan")}}, ">= 0"),
    ),
)
def test_register_rejects_invalid_values(components, pattern):
    name = f"_invalid_value_{next(_seq)}"
    theme = Theme(SeedTokens(name=name, components=components))
    with pytest.raises(ValueError, match=pattern):
        theme_manager.register(theme)


def test_direct_theme_resolver_validation_fallback():
    theme = Theme(
        SeedTokens(name=f"_direct_invalid_{next(_seq)}", components={"Button": {"nope": 1}})
    )
    with pytest.raises(ValueError, match="Unknown token"):
        button_colors(theme, "primary", "solid")


def test_button_color_override(make_theme):
    theme = make_theme(
        {"Button": {"bg": "#123456", "bg_hover": "#654321", "text": "#ABCDEF"}}
    )
    # solid 文字由角色 token 独立解析；普通 text 覆盖不再穿透实底按钮。
    outlined = button_colors(theme, "default", "outlined", state="normal")
    assert outlined.bg == Color.from_hex("#123456")
    assert outlined.text == Color.from_hex("#ABCDEF")
    normal = button_colors(theme, "primary", "solid", state="normal")
    assert normal.bg == Color.from_hex("#123456")
    assert normal.text == theme.text_light_solid
    normal_default = button_colors(theme, "default", "solid", state="normal")
    assert normal_default.text == theme.text_light_solid

    hover = button_colors(theme, "primary", "solid", state="hover")
    assert hover.bg == Color.from_hex("#654321")
    assert hover.text == theme.text_light_solid

    active = button_colors(theme, "primary", "solid", state="active")
    assert active.bg == theme.primary_active

    btn = Button(text="x", type=ButtonType.PRIMARY)
    assert btn._get_state_colors() == (
        Color.from_hex("#123456"),
        theme.primary,
        theme.text_light_solid,
    )


def test_button_instance_color_beats_component_override(make_theme):
    theme = make_theme({"Button": {"bg": "#123456"}})
    resolved = button_colors(
        theme,
        "primary",
        "solid",
        custom_color=CUSTOM,
        state="normal",
    )
    assert resolved.bg == CUSTOM
    assert resolved.bg != Color.from_hex("#123456")

    btn = Button(text="x", color=CUSTOM, variant="solid")
    assert btn._get_state_colors()[0] == CUSTOM


def test_tag_color_override(make_theme):
    theme = make_theme(
        {
            "Tag": {
                "bg": "#123456",
                "border": "#234567",
                "text": "#345678",
                "close_hover_bg": "#456789",
            }
        }
    )
    colors = tag_colors(theme, "primary", "filled")
    assert colors.bg == Color.from_hex("#123456")
    assert colors.border == Color.from_hex("#234567")
    assert colors.text == Color.from_hex("#345678")
    assert colors.close_hover_bg == Color.from_hex("#456789")

    tag = Tag(text="x", color="primary")
    assert tag._get_colors() == {
        "bg": Color.from_hex("#123456"),
        "border": Color.from_hex("#234567"),
        "text": Color.from_hex("#345678"),
    }
    assert tag._get_close_hover_bg() == Color.from_hex("#456789")


def test_tag_instance_color_beats_component_override(make_theme):
    theme = make_theme({"Tag": {"bg": "#123456"}})
    colors = tag_colors(theme, "primary", "filled", custom_color=CUSTOM)
    assert colors.bg == generate_palette(CUSTOM.to_hex(), is_dark=theme.is_dark)[1]
    assert colors.bg != Color.from_hex("#123456")


def test_alert_color_override(make_theme):
    theme = make_theme(
        {"Alert": {"bg": "#123456", "border": "#234567", "title": "#345678"}}
    )
    colors = alert_colors(theme, ComponentType.INFO)
    assert colors.bg == Color.from_hex("#123456")
    assert colors.border == Color.from_hex("#234567")
    assert colors.title == Color.from_hex("#345678")

    # 实例 color 只覆盖 title/icon，bg/border 仍使用组件覆盖
    with_custom = alert_colors(theme, ComponentType.INFO, custom_color=CUSTOM)
    assert with_custom.title == CUSTOM
    assert with_custom.bg == Color.from_hex("#123456")


def test_button_size_override(make_theme):
    make_theme({"Button": {"height": 44, "padding_x": 20, "font_size": 15}})
    metrics = control_metrics(ComponentSize.MEDIUM, component="Button")
    assert metrics["height"] == 44
    assert metrics["padding_x"] == 20
    assert metrics["font_size"] == 15

    btn = Button(text="x")
    assert btn.effective_height == 44
    assert btn.effective_padding_x == 20
    assert btn.effective_font_size == 15

    # 其他组件不受 Button 覆盖影响
    assert control_metrics(ComponentSize.MEDIUM, component="Input")["height"] == 32


def test_tag_size_override(make_theme):
    make_theme({"Tag": {"height": 30, "close_size": 12}})
    metrics = tag_metrics(ComponentSize.MEDIUM)
    assert metrics["height"] == 30
    assert metrics["close_size"] == 12

    tag = Tag(text="x", closable=True)
    assert tag.effective_height == 30
    assert tag.effective_close_size == 12


def test_input_size_override(make_theme):
    """Input 组件级覆盖生效（此前 control_metrics 未传组件名，覆盖静默失效）"""
    from tiny_gui.ui import Input

    make_theme({"Input": {"height": 40, "font_size": 15}})
    inp = Input()
    assert inp.effective_height == 40
    assert inp.effective_font_size == 15


def test_picker_size_override(make_theme):
    """DatePicker/TimePicker 组件级覆盖生效（映射到 picker schema）"""
    from tiny_gui.ui import DatePicker, TimePicker

    make_theme({"DatePicker": {"height": 48, "font_size": 16}, "TimePicker": {"height": 44}})
    date_picker = DatePicker()
    assert date_picker.effective_height == 48
    assert date_picker.effective_font_size == 16
    time_picker = TimePicker()
    assert time_picker.effective_height == 44


def test_alert_padding_override(make_theme):
    make_theme({"Alert": {"padding_v": 4, "padding_h": 6}})
    metrics = alert_metrics()
    assert (metrics["padding_v"], metrics["padding_h"]) == (4, 6)

    alert = Alert(title="t")
    assert alert._root.padding == (6, 4, 6, 4)


def test_color_and_size_overrides_coexist(make_theme):
    theme = make_theme({"Button": {"bg": "#123456", "height": 44}})
    normal = button_colors(theme, "primary", "solid", state="normal")
    assert normal.bg == Color.from_hex("#123456")
    assert Button(text="x").effective_height == 44


def test_theme_switch_reapplies_overrides(make_theme):
    make_theme({"Button": {"bg": "#111111"}})
    first = button_colors(theme_manager.current_theme, "primary", "solid", state="normal")
    assert first.bg == Color.from_hex("#111111")

    make_theme({"Button": {"bg": "#222222"}})
    second = button_colors(theme_manager.current_theme, "primary", "solid", state="normal")
    assert second.bg == Color.from_hex("#222222")


def test_no_overrides_matches_default(make_theme):
    theme = make_theme(None)
    colors = button_colors(theme, "primary", "solid", state="normal")
    assert colors.bg == theme.primary
    assert tag_colors(theme, "primary").bg == theme.primary_bg
    assert alert_colors(theme, ComponentType.INFO).bg == theme.info_bg
