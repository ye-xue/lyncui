"""组件 token parity 基线（AntD 视觉阶段）。

锁定组件当前行为：颜色矩阵、尺寸/间距、选中面与 metrics 三档输出。
期望值按 AntD map roles 表达（T10 起不再保留 EP 期望）；T11 调整组件状态
规格后同步更新。
"""

from typing import Dict, Optional, Tuple

import pytest

from tiny_gui.core import Color
from tiny_gui.theme import SeedTokens, Theme, generate_palette, theme_manager
from tiny_gui.ui import Alert, BoxConstraints, Button, Select, Tag
from tiny_gui.ui._metrics import (
    alert_metrics,
    avatar_metrics,
    checkbox_metrics,
    control_metrics,
    pagination_metrics,
    picker_metrics,
    progress_metrics,
    radio_metrics,
    rate_metrics,
    select_metrics,
    slider_metrics,
    switch_metrics,
    tabs_metrics,
    tag_metrics,
    text_metrics,
)
from tiny_gui.ui.display.icons import CheckCircle, CloseCircle, ExclamationCircle, InfoCircle
from tiny_gui.ui.enums import AlertType, ButtonType, ComponentSize, ComponentType

SMALL = ComponentSize.SMALL
DEFAULT = ComponentSize.MEDIUM
LARGE = ComponentSize.LARGE

CUSTOM = Color.from_hex("#123456")

_BUTTON_COLORS = ("default", "primary", "danger", "success", "warning", "info")
_BUTTON_VARIANTS = ("outlined", "solid", "filled", "text")
# AntD v5 Tabs：horizontalItemGutter 32 / cardGutter 2 / cardPadding 16
_TABS_SPACING = {"gap": 32, "card_gap": 2, "card_padding_x": 16}


@pytest.fixture(params=("light", "dark"))
def theme_name(request):
    original = theme_manager.current_theme.name
    theme_manager.set_theme(request.param)
    try:
        yield request.param
    finally:
        theme_manager.set_theme(original)


def _antd_variants(theme: Theme, base: Color) -> Dict[str, Color]:
    """AntD 色板角色（与 make_variants 独立手写，避免测到实现自身）。"""
    palette = generate_palette(base.to_hex(), is_dark=theme.is_dark)
    return {
        "bg": palette[1],
        "bg_hover": palette[2],
        "border": palette[3],
        "border_hover": palette[4],
        "hover": palette[5],
        "active": palette[7],
        "text_hover": palette[8],
        "text": palette[9],
        "text_active": palette[10],
    }


def _button_variants(theme: Theme, color: str, custom: Optional[Color]):
    if custom is not None:
        variants = _antd_variants(theme, custom)
        return custom, variants
    if color == "default":
        return theme.text, {
            "base": theme.text,
            "bg": theme.fill_tertiary,
            "bg_hover": theme.fill_secondary,
            "border": theme.border,
            "border_hover": theme.primary_hover,
            "hover": theme.fill_secondary,
            "active": theme.fill_tertiary,
            "text_hover": theme.primary_hover,
            "text": theme.text,
            "text_active": theme.primary_active,
        }
    prefix = "error" if color == "danger" else color
    variants = {
        "base": getattr(theme, prefix),
        "bg": getattr(theme, f"{prefix}_bg"),
        "bg_hover": getattr(theme, f"{prefix}_bg_hover"),
        "border": getattr(theme, f"{prefix}_border"),
        "border_hover": getattr(theme, f"{prefix}_border_hover"),
        "hover": getattr(theme, f"{prefix}_hover"),
        "active": getattr(theme, f"{prefix}_active"),
        "text_hover": getattr(theme, f"{prefix}_text_hover"),
        "text": getattr(theme, f"{prefix}_text"),
        "text_active": getattr(theme, f"{prefix}_text_active"),
    }
    return variants["base"], variants


def _expected_button_colors(
    theme: Theme,
    color: str,
    variant: str,
    state: str,
    *,
    custom: Optional[Color],
) -> Tuple[Optional[Color], Optional[Color], Optional[Color]]:
    base, variants = _button_variants(theme, color, custom)

    if variant == "text":
        if state == "disabled":
            return (None, None, theme.text_disabled)
        text = theme.text if color == "default" else base
        if state == "active":
            return (theme.fill_tertiary, None, text)
        if state == "hover":
            return (theme.fill_secondary, None, text)
        return (None, None, text)

    if variant == "filled":
        table = {
            "normal": (variants["bg"], variants["bg"], base),
            "hover": (variants["bg_hover"], variants["bg_hover"], base),
            "active": (variants["bg_hover"], variants["bg_hover"], base),
            "disabled": (theme.fill_tertiary, theme.fill_tertiary, theme.text_disabled),
        }
        return table[state]

    if variant == "outlined":
        if color == "default":
            table = {
                "normal": (theme.bg_container, theme.border, theme.text),
                "hover": (theme.bg_container, theme.primary_hover, theme.primary_hover),
                "active": (theme.bg_container, theme.primary_active, theme.primary_active),
                "disabled": (theme.fill_tertiary, theme.border_disabled, theme.text_disabled),
            }
            return table[state]
        table = {
            "normal": (theme.bg_container, variants["border"], base),
            "hover": (theme.bg_container, variants["border_hover"], variants["text_hover"]),
            "active": (theme.bg_container, variants["text_active"], variants["text_active"]),
            "disabled": (theme.fill_tertiary, theme.border_disabled, theme.text_disabled),
        }
        return table[state]

    # solid
    if color == "default":
        table = {
            "normal": (theme.bg_container, theme.border, theme.text),
            "hover": (theme.bg_container, theme.primary_hover, theme.primary_hover),
            "active": (theme.bg_container, theme.primary_active, theme.primary_active),
            "disabled": (theme.fill_tertiary, theme.border_disabled, theme.text_disabled),
        }
        return table[state]
    table = {
        "normal": (base, base, theme.text_light_solid),
        "hover": (variants["hover"], variants["hover"], theme.text_light_solid),
        "active": (variants["active"], variants["active"], theme.text_light_solid),
        "disabled": (variants["border"], variants["border"], theme.text_light_solid),
    }
    return table[state]


def _apply_button_state(btn: Button, state: str) -> None:
    if state == "disabled":
        btn.disabled = True
    elif state == "active":
        btn._pressed = True
    elif state == "hover":
        btn._hovered = True


_TAG_PREFIX = {ComponentType.DEFAULT: "primary", **{t: t.value for t in ComponentType if t is not ComponentType.DEFAULT and t is not ComponentType.CONFIRM}}
_ALERT_PREFIX = {
    AlertType.INFO: "info",
    AlertType.SUCCESS: "success",
    AlertType.WARNING: "warning",
    AlertType.ERROR: "error",
}
_ALERT_ICONS = {
    AlertType.SUCCESS: CheckCircle,
    AlertType.WARNING: ExclamationCircle,
    AlertType.ERROR: CloseCircle,
    AlertType.INFO: InfoCircle,
}

_ALL_TYPES = (
    ComponentType.DEFAULT,
    ComponentType.PRIMARY,
    ComponentType.SUCCESS,
    ComponentType.WARNING,
    ComponentType.ERROR,
    ComponentType.INFO,
    ComponentType.CONFIRM,
)


def _expected_tag_colors(
    theme: Theme,
    color: Optional[str],
    variant: str,
    *,
    custom: Optional[Color],
) -> Dict[str, Color]:
    transparent = Color(0, 0, 0, 0)
    if custom is None and color in (None, "default"):
        if variant == "solid":
            return {"bg": theme.fill, "border": theme.fill, "text": theme.text_light_solid}
        if variant == "outlined":
            # antd 中性 outlined：defaultBg(fill_tertiary) + colorBorder
            return {"bg": theme.fill_tertiary, "border": theme.border, "text": theme.text}
        # antd filled：边框透明（tagBorderlessBg = defaultBg）
        return {"bg": theme.fill_tertiary, "border": transparent, "text": theme.text}

    if custom is not None:
        base = custom
        variants = _antd_variants(theme, custom)
        variants["bg"] = variants["bg"]
        variants["border"] = variants["border"]
    else:
        prefix = "error" if color == "danger" else color
        base = getattr(theme, prefix)
        variants = {
            "bg": getattr(theme, f"{prefix}_bg"),
            "border": getattr(theme, f"{prefix}_border"),
            "border_hover": getattr(theme, f"{prefix}_border_hover"),
            "hover": getattr(theme, f"{prefix}_hover"),
        }

    if variant == "solid":
        return {"bg": base, "border": base, "text": theme.text_light_solid}
    if variant == "outlined":
        # 语义色 outlined：色板 1 档底 + X3 边框
        return {"bg": variants["bg"], "border": variants["border"], "text": base}
    # 语义色 filled：色板 1 档底 + 透明边框
    return {"bg": variants["bg"], "border": transparent, "text": base}


_TAG_COLORS = (None, "default", "primary", "danger", "success", "warning", "info")
_TAG_VARIANTS = ("filled", "outlined", "solid")


@pytest.mark.parametrize("color", _TAG_COLORS)
@pytest.mark.parametrize("variant", _TAG_VARIANTS)
@pytest.mark.parametrize("use_custom", (False, True))
def test_tag_color_parity(theme_name, color, variant, use_custom):
    theme = theme_manager.current_theme
    custom = CUSTOM if use_custom else None
    tag = Tag(text="x", color=color if custom is None else custom, variant=variant)
    expected_color = "primary" if custom is not None else color
    assert tag._get_colors() == _expected_tag_colors(theme, expected_color, variant, custom=custom)


@pytest.mark.parametrize("color", _TAG_COLORS)
@pytest.mark.parametrize("variant", _TAG_VARIANTS)
@pytest.mark.parametrize("use_custom", (False, True))
def test_tag_close_hover_parity(theme_name, color, variant, use_custom):
    theme = theme_manager.current_theme
    custom = CUSTOM if use_custom else None
    tag = Tag(text="x", closable=True, color=color if custom is None else custom, variant=variant)

    if custom is not None:
        expected = custom if variant != "solid" else _antd_variants(theme, custom)["active"]
    elif color in (None, "default"):
        expected = theme.text_tertiary if variant == "solid" else (
            theme.fill_tertiary if variant == "outlined" else theme.fill_secondary
        )
    else:
        prefix = "error" if color == "danger" else color
        expected = getattr(theme, f"{prefix}_active") if variant == "solid" else getattr(theme, prefix)
    assert tag._get_close_hover_bg() == expected


@pytest.mark.parametrize("ctype", tuple(AlertType))
@pytest.mark.parametrize("use_custom", (False, True))
def test_alert_color_parity(theme_name, ctype, use_custom):
    theme = theme_manager.current_theme
    custom = CUSTOM if use_custom else None
    alert = Alert(title="x", type=ctype, color=custom)
    colors = alert._get_colors()
    prefix = _ALERT_PREFIX[ctype]
    assert colors["bg"] == getattr(theme, f"{prefix}_bg")
    assert colors["border"] == getattr(theme, f"{prefix}_border")
    assert colors["title"] == (custom if use_custom else getattr(theme, prefix))
    assert colors["icon"] is _ALERT_ICONS.get(ctype, InfoCircle)


_CONTROL_COMMON_KEYS = ("height", "font_size", "padding_x", "padding_y")
_CONTROL_EXTRA = {"icon_gap": 4, "resize_handle_size": 12}
_SELECT_EXTRA = {
    "option_padding_x": 12,
    "group_indent": 12,
    "chip_padding_x": 6,
    "chip_gap": 4,
    "chip_close_gap": 2,
    "clear_slot": 18,
    "clear_icon_size": 12,
    "icon_gap": 6,
    "empty_padding": 10,
    # Phase 1 ComponentToken：触发器控件圆角 6 / 面板浮层圆角 8
    "border_radius": 6,
    "panel_border_radius": 8,
    "arrow_size": 12,
    "chip_radius": 4,
    "option_group_font_size": 12,
    # antd `.ant-select-dropdown { padding: paddingXXS }` + item borderRadiusSM
    "panel_padding": 4,
    "option_border_radius": 4,
    # antd optionPadding 垂直分档；默认 0 保持行高由 item_height 决定
    "option_padding_y": 0,
}
_PICKER_EXTRA = {
    "preset_gap": 2,
    "preset_width": 96,
    "icon_size": 14,
    "sep_width": 14,
    "clear_slot": 18,
    "footer_link_pad_x": 4,
    "footer_padding_h": 8,
    "panel_padding": 8,
    "panel_gap": 8,
}
_PAGINATION_EXTRA = {
    # antd itemSpacing：默认 = marginXS(8)
    "gap": 8,
    "simple_label_pad": 8,
    "total_gap": 16,
    "jump_gap": 6,
    "extra_gap": 4,
    "arrow_size": 12,
    "size_select_width": 92,
    # antd quickJumperInputWidth = controlHeightLG × 1.25 = 50
    "jump_input_width": 50,
    # Phase 2 ComponentToken（固定值部分；theme 派生值在 _expected_metrics 内合并）
    "font_weight": 400,
    "active_font_weight": 600,
    "border_width": 1,
}
_TABS_EXTRA = {
    "icon_gap": 6,
    "extra_gap": 8,
    "add_button_width": 40,
    "min_tab_width": 40,
    # Phase 2 ComponentToken（固定值部分）
    "font_weight": 400,
    # antd：选中 tab 只改颜色，不改字重
    "selected_font_weight": 400,
    "card_border_width": 1,
    "add_icon_size": 10,
}


def _control_common(control: Dict[ComponentSize, Dict[str, int]], size: ComponentSize) -> Dict[str, int]:
    return {key: control[size][key] for key in _CONTROL_COMMON_KEYS}


def _expected_metrics(theme: Theme) -> Dict[str, Dict[ComponentSize, Dict[str, int]]]:
    control = {
        SMALL: {
            "height": theme.height_small,
            "font_size": theme.font_size_sm,
            "padding_x": theme.control_padding_horizontal_sm,
            "padding_y": theme.spacing_xxs,
            "addon_pad_x": 7,
            **_CONTROL_EXTRA,
        },
        DEFAULT: {
            "height": theme.height_default,
            "font_size": theme.font_size_base,
            "padding_x": theme.control_padding_horizontal,
            "padding_y": theme.spacing_xxs,
            "addon_pad_x": 11,
            **_CONTROL_EXTRA,
        },
        LARGE: {
            "height": theme.height_large,
            "font_size": theme.font_size_lg,
            "padding_x": theme.control_padding_horizontal_lg,
            "padding_y": theme.spacing_xxs,
            "addon_pad_x": 11,
            **_CONTROL_EXTRA,
        },
    }
    # antd Tag：fontSize = fontSizeSM，paddingInline = tagPaddingHorizontal(8) - lineWidth
    tag_extra = {"font_size": theme.font_size_sm, "padding_x": 7}
    return {
        "control": control,
        "text": {
            SMALL: {"font_size": theme.font_size_sm},
            DEFAULT: {"font_size": theme.font_size_base},
            LARGE: {"font_size": theme.font_size_lg},
        },
        "tag": {
            SMALL: {**_control_common(control, SMALL), **tag_extra, "height": 20, "close_size": 10},
            DEFAULT: {**_control_common(control, DEFAULT), **tag_extra, "height": 22, "close_size": 10},
            LARGE: {**_control_common(control, LARGE), **tag_extra, "height": 28, "close_size": 10},
        },
        "select": {
            # antd Select 触发器水平内边距（paddingInline - lineWidth）：大档不覆盖 → 11
            SMALL: {
                **_control_common(control, SMALL),
                "padding_x": 7,
                "item_height": 24,
                "chip_height": 16,
                **_SELECT_EXTRA,
            },
            DEFAULT: {
                **_control_common(control, DEFAULT),
                "padding_x": 11,
                "item_height": 32,
                "chip_height": 24,
                **_SELECT_EXTRA,
            },
            LARGE: {
                **_control_common(control, LARGE),
                "padding_x": 11,
                "item_height": 40,
                "chip_height": 32,
                **_SELECT_EXTRA,
            },
        },
        "picker": {
            SMALL: {
                **_control_common(control, SMALL),
                "font_size": theme.font_size_base,
                "padding_x": 7,
                "border_radius": theme.border_radius_sm,
                **_PICKER_EXTRA,
            },
            DEFAULT: {
                **_control_common(control, DEFAULT),
                "font_size": theme.font_size_base,
                "padding_x": 11,
                "border_radius": theme.border_radius,
                **_PICKER_EXTRA,
            },
            LARGE: {
                **_control_common(control, LARGE),
                "font_size": theme.font_size_lg,
                "padding_x": 15,
                "border_radius": theme.border_radius_lg,
                **_PICKER_EXTRA,
            },
        },
        "checkbox": {
            SMALL: {
                "box_size": 14,
                "font_size": theme.font_size_sm,
                "label_gap": 8,
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
            },
            DEFAULT: {
                "box_size": 16,
                "font_size": theme.font_size_base,
                "label_gap": 8,
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
            },
            LARGE: {
                "box_size": 20,
                "font_size": theme.font_size_lg,
                "label_gap": 8,
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
            },
        },
        "radio": {
            SMALL: {
                "dot_size": 14,
                "font_size": theme.font_size_sm,
                "label_gap": 8,
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
                "button_padding_x": theme.spacing_sm,
            },
            DEFAULT: {
                "dot_size": 16,
                "font_size": theme.font_size_base,
                "label_gap": 8,
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
                "button_padding_x": theme.spacing_sm,
            },
            LARGE: {
                "dot_size": 20,
                "font_size": theme.font_size_lg,
                "label_gap": 8,
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
                "button_padding_x": theme.spacing_sm,
            },
        },
        "switch": {
            SMALL: {
                # antd：trackMinWidthSM = handleSizeSM×2 + trackPadding×2 = 12×2+4 = 28
                "width": 28,
                "height": 16,
                "thumb_size": 12,
                "font_size": theme.font_size_sm,
                "label_gap": 8,
                "border_width": theme.line_width,
                "border_radius": theme.border_radius_sm,
                "track_padding": 2,
            },
            DEFAULT: {
                "width": 44,
                "height": 22,
                "thumb_size": 18,
                "font_size": theme.font_size_base,
                "label_gap": 8,
                "border_width": theme.line_width,
                "border_radius": theme.border_radius_sm,
                "track_padding": 2,
            },
            LARGE: {
                "width": 56,
                "height": 28,
                "thumb_size": 24,
                "font_size": theme.font_size_lg,
                "label_gap": 8,
                "border_width": theme.line_width,
                "border_radius": theme.border_radius_sm,
                "track_padding": 2,
            },
        },
        "slider": {
            SMALL: {
                # antd：rail 固定 4、handle 固定 10（hover 12）、dot 8、mark 字号 14
                "thumb_size": 10,
                "thumb_size_hover": 12,
                "track_height": 4,
                "dot_size": 8,
                "value_gap": 8,
                "value_text_width": 80,
                "mark_font_size": theme.font_size_base,
                "thumb_border_width": theme.line_width_bold,
                "thumb_border_width_hover": theme.line_width_bold + 1,
                "font_size": theme.font_size_base,
            },
            DEFAULT: {
                "thumb_size": 10,
                "thumb_size_hover": 12,
                "track_height": 4,
                "dot_size": 8,
                "value_gap": 8,
                "value_text_width": 80,
                "mark_font_size": theme.font_size_base,
                "thumb_border_width": theme.line_width_bold,
                "thumb_border_width_hover": theme.line_width_bold + 1,
                "font_size": theme.font_size_base,
            },
            LARGE: {
                "thumb_size": 10,
                "thumb_size_hover": 12,
                "track_height": 4,
                "dot_size": 8,
                "value_gap": 8,
                "value_text_width": 80,
                "mark_font_size": theme.font_size_base,
                "thumb_border_width": theme.line_width_bold,
                "thumb_border_width_hover": theme.line_width_bold + 1,
                "font_size": theme.font_size_base,
            },
        },
        "rate": {
            SMALL: {
                "star_size": 15,
                "gap": 8,
                "hover_scale_percent": 110,
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
            },
            DEFAULT: {
                "star_size": 20,
                "gap": 8,
                "hover_scale_percent": 110,
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
            },
            LARGE: {
                "star_size": 25,
                "gap": 8,
                "hover_scale_percent": 110,
                "border_radius": theme.border_radius_sm,
                "border_width": theme.line_width,
            },
        },
        "progress": {
            SMALL: {
                "bar_height": 6,
                "circle_size": 60,
                "info_gap": 8,
                "info_pad": 4,
                "circle_text_font_size": 0,
            },
            DEFAULT: {
                "bar_height": 8,
                "circle_size": 120,
                "info_gap": 8,
                "info_pad": 4,
                "circle_text_font_size": 0,
            },
            LARGE: {
                "bar_height": 12,
                "circle_size": 160,
                "info_gap": 8,
                "info_pad": 4,
                "circle_text_font_size": 0,
            },
        },
        "avatar": {
            # antd：方形圆角 sm=borderRadiusSM / md=borderRadius / lg=borderRadiusLG；
            # textFontSize 三档统一 fontSize(14)
            SMALL: {
                "size": 24,
                "border_radius": theme.border_radius_sm,
                "text_weight": theme.font_weight_strong,
                "font_size": theme.font_size_base,
                "icon_font_size": 0,
            },
            DEFAULT: {
                "size": 32,
                "border_radius": theme.border_radius,
                "text_weight": theme.font_weight_strong,
                "font_size": theme.font_size_base,
                "icon_font_size": 0,
            },
            LARGE: {
                "size": 40,
                "border_radius": theme.border_radius_lg,
                "text_weight": theme.font_weight_strong,
                "font_size": theme.font_size_base,
                "icon_font_size": 0,
            },
        },
        "pagination": {
            # antd：small 档 12（最小正文）/ 默认与 large 用 font_size_base(14)
            SMALL: {
                "btn_size": 24,
                "font_size": theme.font_size_sm,
                "item_border_radius": theme.border_radius,
                **_PAGINATION_EXTRA,
                "gap": theme.spacing_xxs,
                "jump_input_width": 48,
            },
            DEFAULT: {
                "btn_size": 32,
                "font_size": theme.font_size_base,
                "item_border_radius": theme.border_radius,
                **_PAGINATION_EXTRA,
            },
            LARGE: {
                "btn_size": 40,
                "font_size": theme.font_size_base,
                "item_border_radius": theme.border_radius,
                **_PAGINATION_EXTRA,
                "gap": theme.spacing_sm,
            },
        },
        "tabs": {
            SMALL: {
                "tab_height": 32,
                "indicator_height": 2,
                "font_size": theme.font_size_base,
                **_TABS_SPACING,
                **_TABS_EXTRA,
                "card_border_radius": theme.border_radius_lg,
                "close_icon_size": theme.font_size_sm,
                "close_gap": theme.spacing_xs,
                **_tabs_geometry(theme),
            },
            DEFAULT: {
                "tab_height": 40,
                "indicator_height": 2,
                "font_size": theme.font_size_base,
                **_TABS_SPACING,
                **_TABS_EXTRA,
                "card_border_radius": theme.border_radius_lg,
                "close_icon_size": theme.font_size_sm,
                "close_gap": theme.spacing_xs,
                **_tabs_geometry(theme),
            },
            LARGE: {
                "tab_height": 48,
                "indicator_height": 2,
                "font_size": theme.font_size_lg,
                **_TABS_SPACING,
                **_TABS_EXTRA,
                "card_border_radius": theme.border_radius_lg,
                "close_icon_size": theme.font_size_sm,
                "close_gap": theme.spacing_xs,
                **_tabs_geometry(theme),
            },
        },
    }


def _tabs_geometry(theme: Theme) -> Dict[str, int]:
    """antd `horizontalMargin` / `verticalItemPadding` / `verticalItemMargin`。"""
    return {
        "horizontal_margin": theme.spacing_md,
        "vertical_pad_y": theme.spacing_xs,
        "vertical_pad_x": theme.spacing_lg,
        "vertical_gap": theme.spacing_md,
    }


_METRIC_FUNCS = {
    "control": control_metrics,
    "text": text_metrics,
    "tag": tag_metrics,
    "select": select_metrics,
    "picker": picker_metrics,
    "checkbox": checkbox_metrics,
    "radio": radio_metrics,
    "switch": switch_metrics,
    "slider": slider_metrics,
    "rate": rate_metrics,
    "progress": progress_metrics,
    "avatar": avatar_metrics,
    "pagination": pagination_metrics,
    "tabs": tabs_metrics,
}


@pytest.mark.parametrize("size", (SMALL, DEFAULT, LARGE))
def test_metrics_parity(theme_name, size):
    theme = theme_manager.current_theme
    expected = _expected_metrics(theme)
    for name, fn in _METRIC_FUNCS.items():
        assert fn(size) == expected[name][size], name


def test_selection_surface_parity(theme_name):
    """Select / Menu / TimePanel / Tree 当前都消费 primary_bg（AntD colorPrimaryBg）。"""
    theme = theme_manager.current_theme
    palette = theme.primary_palette
    expected = palette[3] if theme.is_dark else palette[1]
    assert theme.primary_bg == expected


def test_select_option_bg_parity(theme_name):
    from tiny_gui.ui.form.select import _SelectOverlay

    theme = theme_manager.current_theme
    select = Select(options=[{"label": 'a', "value": 'a'}, {"label": 'b', "value": 'b'}], value="a")
    panel = _SelectOverlay(select)
    assert panel._option_bg(0, select._options[0]) == theme.primary_bg
    select._hovered_index = 1
    assert panel._option_bg(1, select._options[1]) == theme.fill_tertiary


def test_button_spacing_parity(theme_name):
    theme = theme_manager.current_theme
    btn = Button(text="")
    assert btn.get_preferred_size() == (int(theme.height_default * 1.5), theme.height_default)

    text_btn = Button(text="", variant="text")
    assert text_btn.get_preferred_size() == (0, theme.font_size_base + 4)


def test_tag_spacing_parity(theme_name):
    metrics = tag_metrics(DEFAULT)
    plain_tag = Tag(text="tage")
    close_tag = Tag(text="tage", closable=True)
    plain_w, plain_h = plain_tag.get_preferred_size()
    close_w, close_h = close_tag.get_preferred_size()
    assert close_h == plain_h == metrics["height"] == 22
    assert metrics["close_size"] == 10
    assert close_w - plain_w == pytest.approx(metrics["close_size"] + 4)

    close_tag.layout(BoxConstraints.loose(500, 500))
    cx, cy, cw, ch = close_tag._close_rect
    assert (cw, ch) == (metrics["close_size"], metrics["close_size"])
    assert cx == pytest.approx(close_tag.width - metrics["padding_x"] - metrics["close_size"])
    assert close_tag._close_button is not None
    assert close_tag._close_button.size == metrics["close_size"]


def test_alert_spacing_parity(theme_name):
    theme = theme_manager.current_theme
    padding = alert_metrics()
    alert = Alert(title="t", description="m", closable=True, show_icon=True)
    root = alert._root
    # antd `-with-description` padding = paddingMD(20) / paddingContentHorizontalLG(24)
    assert root.padding == (
        padding["padding_h_with_desc"],
        padding["padding_v_with_desc"],
        padding["padding_h_with_desc"],
        padding["padding_v_with_desc"],
    )
    # antd Alert 用 borderRadiusLG（表面档 8）
    assert root.border_radius == theme.border_radius_lg

    row = root._children[0]
    assert row.spacing == 0
    assert row.padding == 0
    # antd：有描述时图标间距 = marginSM(12)
    assert row._children[1].preferred_width == 12
    assert row._children[3].preferred_width == 8
    # antd：有描述时图标 = fontSizeHeading3(24)，标题 = fontSizeLG(16)
    assert row._children[0].size == 24
    title_text = row._children[2]._children[0]._children[0]
    assert title_text.font_size == 16
    assert row._children[3].preferred_width == 8
    # antd：关闭件 fontSize = fontSizeIcon(12)
    assert row._children[4].size == 12

    column = row._children[2]._children[0]
    assert column.spacing == 4
    assert column.padding == 0


def test_no_component_overrides_baseline(theme_name):
    """结构阶段：没有 components 覆盖时保持当前 EP 默认种子与渲染。"""
    seeds = SeedTokens()
    assert getattr(seeds, "components", None) is None
    theme = Theme(seeds)
    assert theme.primary == Color.from_hex("#1677ff")

    current = theme_manager.current_theme
    assert Button(text="x", type=ButtonType.PRIMARY)._get_state_colors() == (
        current.primary,
        current.primary,
        current.white,
    )
