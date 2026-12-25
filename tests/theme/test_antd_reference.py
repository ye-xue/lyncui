"""AntD 6.6.8 参考值测试（T10）。

读取 ``tests/theme/antd_reference_data.py``（由 antd 6.6.8 的
``theme.getDesignToken`` 生成），逐 token 校验 light / dark / 自定义种子。
参考值不可为了让实现通过而修改（ADR 0006）。
"""

import re
from typing import Dict

from lyncui.core import Color
from lyncui.theme import SeedTokens, Theme, theme_manager
from tests.theme.antd_reference_data import (
    ANTD_CUSTOM_SEED,
    ANTD_DARK,
    ANTD_LIGHT,
    CUSTOM_SEEDS,
    DEFAULT_SEEDS,
)

_SEMANTIC = ("Primary", "Success", "Warning", "Error", "Info")
_SEMANTIC_ATTRS = {
    "": "",
    "Bg": "_bg",
    "BgHover": "_bg_hover",
    "Border": "_border",
    "BorderHover": "_border_hover",
    "Hover": "_hover",
    "Active": "_active",
    "TextHover": "_text_hover",
    "Text": "_text",
    "TextActive": "_text_active",
}
_NEUTRAL_ATTRS = {
    "colorText": "text",
    "colorTextSecondary": "text_secondary",
    "colorTextTertiary": "text_tertiary",
    "colorTextQuaternary": "text_quaternary",
    "colorTextPlaceholder": "text_placeholder",
    "colorTextDisabled": "text_disabled",
    "colorFill": "fill",
    "colorFillSecondary": "fill_secondary",
    "colorFillTertiary": "fill_tertiary",
    "colorFillQuaternary": "fill_quaternary",
    "colorBgLayout": "bg_layout",
    "colorBgContainer": "bg_container",
    "colorBgElevated": "bg_elevated",
    "colorBgSpotlight": "bg_spotlight",
    "colorBgMask": "bg_mask",
    "colorBorder": "border",
    "colorBorderSecondary": "border_secondary",
    "colorBorderDisabled": "border_disabled",
    "colorWhite": "white",
}

_RGBA = re.compile(r"^rgba\((\d+),(\d+),(\d+),([\d.]+)\)$")


def parse_color(value: str) -> Color:
    match = _RGBA.match(value)
    if match:
        return Color(
            int(match.group(1)),
            int(match.group(2)),
            int(match.group(3)),
            int(round(float(match.group(4)) * 255)),
        )
    return Color.from_hex(value)


def _theme_light() -> Theme:
    return Theme(SeedTokens())


def _theme_dark() -> Theme:
    return Theme(
        SeedTokens(
            name="dark-ref",
            is_dark=True,
            color_bg_base="#000000",
            color_text_base="#FFFFFF",
        )
    )


def _theme_custom() -> Theme:
    return Theme(
        SeedTokens(
            name="custom-ref",
            color_primary=CUSTOM_SEEDS["colorPrimary"],
            color_success=CUSTOM_SEEDS["colorSuccess"],
            color_warning=CUSTOM_SEEDS["colorWarning"],
            color_error=CUSTOM_SEEDS["colorError"],
            color_info=CUSTOM_SEEDS["colorInfo"],
        )
    )


def _semantic_expected(data: Dict[str, str]) -> Dict[str, Color]:
    expected = {}
    for color in _SEMANTIC:
        for suffix, attr_suffix in _SEMANTIC_ATTRS.items():
            token = f"color{color}{suffix}"
            if token in data:
                expected[color.lower() + attr_suffix] = parse_color(data[token])
    return expected


def _assert_tokens(theme: Theme, expected: Dict[str, Color]) -> None:
    mismatches = []
    for attr, value in expected.items():
        actual = getattr(theme, attr)
        if actual != value:
            mismatches.append(f"{attr}: got {actual.to_hex()}/a{actual.a}, expected {value.to_hex()}/a{value.a}")
    assert not mismatches, "\n".join(mismatches)


def test_default_seeds_match_antd_v6():
    seeds = SeedTokens()
    assert seeds.color_primary == DEFAULT_SEEDS["colorPrimary"]
    assert seeds.color_success == DEFAULT_SEEDS["colorSuccess"]
    assert seeds.color_warning == DEFAULT_SEEDS["colorWarning"]
    assert seeds.color_error == DEFAULT_SEEDS["colorError"]
    assert seeds.color_info == DEFAULT_SEEDS["colorInfo"]


def test_light_semantic_map_tokens_match_reference():
    _assert_tokens(_theme_light(), _semantic_expected(ANTD_LIGHT))


def test_dark_semantic_map_tokens_match_reference():
    _assert_tokens(_theme_dark(), _semantic_expected(ANTD_DARK))


def test_light_neutral_tokens_match_reference():
    _assert_tokens(
        _theme_light(),
        {attr: parse_color(ANTD_LIGHT[token]) for token, attr in _NEUTRAL_ATTRS.items()},
    )
    theme = _theme_light()
    assert theme.primary_bg == parse_color(ANTD_LIGHT["controlItemBgActive"])
    assert theme.fill_tertiary == parse_color(ANTD_LIGHT["controlItemBgHover"])


def test_dark_neutral_tokens_match_reference():
    _assert_tokens(
        _theme_dark(),
        {attr: parse_color(ANTD_DARK[token]) for token, attr in _NEUTRAL_ATTRS.items()},
    )
    theme = _theme_dark()
    assert theme.primary_bg == parse_color(ANTD_DARK["controlItemBgActive"])
    assert theme.fill_tertiary == parse_color(ANTD_DARK["controlItemBgHover"])


def test_dark_primary_bg_uses_border_override():
    """AntD darkAlgorithm: colorPrimaryBg = colorPrimaryBorder。"""
    theme = _theme_dark()
    assert theme.primary_bg == theme.primary_border
    assert theme.primary_bg_hover == theme.primary_border_hover
    assert theme.primary_bg != theme.info_bg


def test_custom_seed_semantic_tokens_match_reference():
    _assert_tokens(_theme_custom(), _semantic_expected(ANTD_CUSTOM_SEED))


def test_custom_seed_neutral_tokens_match_reference():
    _assert_tokens(
        _theme_custom(),
        {attr: parse_color(ANTD_CUSTOM_SEED[token]) for token, attr in _NEUTRAL_ATTRS.items()},
    )


def test_registered_dark_theme_matches_reference():
    original = theme_manager.current_theme.name
    try:
        theme_manager.set_theme("dark")
        _assert_tokens(
            theme_manager.current_theme,
            {
                **_semantic_expected(ANTD_DARK),
                **{attr: parse_color(ANTD_DARK[token]) for token, attr in _NEUTRAL_ATTRS.items()},
            },
        )
    finally:
        theme_manager.set_theme(original)


def test_light_and_dark_switch_re_resolves_tokens():
    original = theme_manager.current_theme.name
    try:
        theme_manager.set_theme("light")
        light_primary = theme_manager.current_theme.primary
        theme_manager.set_theme("dark")
        dark_primary = theme_manager.current_theme.primary
        assert light_primary == parse_color(ANTD_LIGHT["colorPrimary"])
        assert dark_primary == parse_color(ANTD_DARK["colorPrimary"])
    finally:
        theme_manager.set_theme(original)


def test_reference_data_source_is_traceable():
    from tests.theme import antd_reference_data as data

    assert data.ANTD_VERSION == "6.6.8"
    assert data.ANTD_COLORS_VERSION == "8.0.1"
    assert data.NODE_VERSION == "v22.14.0"
    assert data.GENERATED_AT == "2026-11-02"
