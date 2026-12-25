"""组件颜色 token 层。

组件不再自己拼接主题 token 名：颜色一律通过本模块的 resolver 解析。
resolver 显式接收 ``theme``（不读 ``theme_manager`` 单例），保证可测试、
无缓存、主题切换即时生效。

结构阶段（T3–T9）内部继续复用 EP ramp 与 ``make_variants``，公式不变；
T10 切换为 AntD map token 后，组件无需改动。角色命名按 AntD map token 语义：
``ButtonColors.bg/bg_hover/bg_active/bg_disabled`` 对应
``X_bg / X_bg_hover / X_hover / X_active`` 等，Tag / Alert 同理。

覆盖 schema（``COLOR_SCHEMAS``）由 T9 的 ``SeedTokens(components=...)``
校验器消费：key 为 dataclass 字段名，value 为 ``Color`` 类型。
"""

from dataclasses import dataclass, fields, replace
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Type, TypeVar, Union

from ..core import Color
from ..theme import Theme, generate_neutral_palette
from ._component_overrides import ensure_component_overrides_valid
from ._semantic_colors import make_variants, type_token
from .enums import ComponentType

_BUTTON_STATES = ("normal", "hover", "active", "disabled")

_ALERT_PREFIX = {
    "default": "info",
    "primary": "info",
    "success": "success",
    "warning": "warning",
    "error": "error",
    "danger": "error",
    "info": "info",
    "confirm": "warning",
}


@dataclass(frozen=True)
class StateColors:
    """单个状态的三色（bg / border 可为 None，如文字按钮）。"""

    bg: Optional[Color]
    border: Optional[Color]
    text: Optional[Color]


@dataclass(frozen=True)
class ButtonColors:
    """Button 全状态颜色矩阵（扁平字段，供覆盖校验与 mypy）。"""

    bg: Optional[Color]
    border: Optional[Color]
    text: Optional[Color]
    bg_hover: Optional[Color]
    border_hover: Optional[Color]
    text_hover: Optional[Color]
    bg_active: Optional[Color]
    border_active: Optional[Color]
    text_active: Optional[Color]
    bg_disabled: Optional[Color]
    border_disabled: Optional[Color]
    text_disabled: Optional[Color]
    # antd 扩展 token：solid 文字按角色独立；link 悬停底独立。
    # None 是派生默认，默认主题的 white 相等不能替代角色默认来源。
    solid_text_color: Optional[Color] = None
    primary_solid_text_color: Optional[Color] = None
    danger_solid_text_color: Optional[Color] = None
    success_solid_text_color: Optional[Color] = None
    warning_solid_text_color: Optional[Color] = None
    info_solid_text_color: Optional[Color] = None
    link_hover_bg: Optional[Color] = None

    def state_colors(self, state: str) -> StateColors:
        if state == "normal":
            return StateColors(self.bg, self.border, self.text)
        if state == "hover":
            return StateColors(self.bg_hover, self.border_hover, self.text_hover)
        if state == "active":
            return StateColors(self.bg_active, self.border_active, self.text_active)
        if state == "disabled":
            return StateColors(self.bg_disabled, self.border_disabled, self.text_disabled)
        raise ValueError(f"Unknown button state '{state}'. Available: {list(_BUTTON_STATES)}")


@dataclass(frozen=True)
class TagColors:
    """Tag 三效果颜色（bg / border / text）、关闭钮悬停底与实底文字角色。"""

    bg: Color
    border: Color
    text: Color
    close_hover_bg: Color
    solid_text_color: Optional[Color] = None


@dataclass(frozen=True)
class AlertColors:
    """Alert 类型配色（背景 / 边框 / 标题与图标）。"""

    bg: Color
    border: Color
    title: Color


@dataclass(frozen=True)
class SurfaceColors:
    """跨组件状态面（选中背景 / 悬停边框 / 激活色）的 Map token 解析结果。"""

    bg: Color
    border_hover: Color
    active: Color


@dataclass(frozen=True)
class ResultColors:
    """Result 状态配色：状态图标色与标题色。"""

    icon_color: Color
    title_color: Color


@dataclass(frozen=True)
class InputColors:
    """Input 静态配色（状态色由组件按 hover / focus / disabled 进度组合）。"""

    bg: Color
    hover_bg: Color
    active_bg: Color
    ring_error: Color
    ring_warning: Color
    text: Color
    border: Color
    border_hover: Color
    border_focus: Color
    disabled_bg: Color
    disabled_border: Color
    disabled_text: Color
    placeholder: Color
    icon: Color
    icon_active: Color
    icon_hover_bg: Color
    clear_icon: Color
    count: Color
    selection_bg: Color
    cursor: Color
    resize_handle: Color
    addon_bg: Color
    addon_text: Color
    addon_disabled_text: Color


@dataclass(frozen=True)
class CardColors:
    """Card 表面配色（outlined / hoverable / disabled）。"""

    bg: Color
    border: Color
    border_hover: Color
    disabled_bg: Color
    disabled_border: Color
    header_bg: Color
    actions_bg: Color


@dataclass(frozen=True)
class TableColors:
    """Table 表面配色（表头 / 行状态 / 斑马纹 / 表尾）。"""

    bg: Color
    text: Color
    header_bg: Color
    header_color: Color
    row_hover_bg: Color
    row_selected_bg: Color
    stripe_bg: Color
    border: Color
    summary_bg: Color
    summary_color: Color
    progress_track: Color
    muted: Color
    empty: Color
    # antd 6.6.8 Table 扩展：排序表头 / 选中悬停 / 展开行 / 表头分隔线 / 展开图标底
    header_sort_active_bg: Color
    header_sort_hover_bg: Color
    body_sort_bg: Color
    row_selected_hover_bg: Color
    row_expanded_bg: Color
    header_split: Color
    expand_icon_bg: Color


@dataclass(frozen=True)
class SelectColors:
    """Select 触发器 / 下拉面板 / 选项 / 多选标签配色。"""

    selector_bg: Color
    selector_border: Color
    selector_border_hover: Color
    selector_border_active: Color
    disabled_bg: Color
    disabled_border: Color
    disabled_text: Color
    placeholder: Color
    arrow: Color
    clear_icon: Color
    icon_hover_bg: Color
    dropdown_bg: Color
    option_selected_bg: Color
    option_hover_bg: Color
    option_disabled_text: Color
    option_group_text: Color
    option_selected_color: Color
    empty_text: Color
    chip_bg: Color
    chip_text: Color
    chip_icon: Color
    chip_icon_active: Color
    chip_close_bg: Color
    chip_plus_text: Color
    chip_border: Color
    chip_disabled_bg: Color
    chip_disabled_text: Color
    chip_disabled_border: Color


_SURFACE_ROLES = ("primary", "success", "warning", "error", "info")


def _schema(cls: type) -> Dict[str, Type[Color]]:
    return {field.name: Color for field in fields(cls)}


# 组件名 → 允许的覆盖 key + 类型（T9 校验器读取）
COLOR_SCHEMAS: Dict[str, Dict[str, Type[Color]]] = {
    "Button": _schema(ButtonColors),
    "Tag": _schema(TagColors),
    "Alert": _schema(AlertColors),
    "Result": _schema(ResultColors),
    "Input": _schema(InputColors),
    "Card": _schema(CardColors),
    "Table": _schema(TableColors),
    "Select": _schema(SelectColors),
}

_ColorsT = TypeVar("_ColorsT", ButtonColors, TagColors, AlertColors, ResultColors)


def _coerce_color(value: Any) -> Color:
    return value if isinstance(value, Color) else Color.from_hex(value)


def _apply_color_overrides(theme: Theme, component: str, record: _ColorsT) -> _ColorsT:
    """在组件颜色默认值之上应用 ``components`` 覆盖（实例参数优先由调用方处理）。

    颜色覆盖显式给 ``None`` 表示恢复该字段的派生默认（而非写入 None），
    与可选扩展字段的注册/运行期契约保持一致。
    """
    ensure_component_overrides_valid(theme)
    overrides = theme.components.get(component)
    if not overrides:
        return record
    names = {field.name for field in fields(record)}
    effective = {
        key: _coerce_color(value)
        for key, value in overrides.items()
        if key in names and value is not None
    }
    if not effective:
        return record
    return replace(record, **effective)


def _semantic_prefix(component_type: ComponentType, *, default_token: str = "primary") -> str:
    """纯函数：类型 → token 前缀（不读取全局主题）。"""
    return type_token(component_type, default_token=default_token)


def _color_key(color: Any) -> str:
    """把语义颜色参数归一为字面值（``Color`` 走自定义派生路径）。"""
    if isinstance(color, Enum):
        return str(color.value)
    return str(color).lower()


def _variant_colors(theme: Theme, color_key: str, custom_color: Optional[Color]) -> Dict[str, Color]:
    """颜色键或自定义基色的 AntD map roles。"""
    if custom_color is not None:
        variants = make_variants(custom_color, theme=theme)
        return {
            "base": custom_color,
            "bg": variants.bg,
            "bg_hover": variants.bg_hover,
            "border": variants.border,
            "border_hover": variants.border_hover,
            "hover": variants.hover,
            "active": variants.active,
            "text_hover": variants.text_hover,
            "text": variants.text,
            "text_active": variants.text_active,
        }

    if color_key == "default":
        return {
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

    # danger 是 AntD 颜色名，内部 token 前缀为 error
    prefix = "error" if color_key == "danger" else color_key
    if prefix not in ("primary", "success", "warning", "info", "error"):
        raise ValueError(
            f"未知 Button 颜色 {color_key!r}，可用值: default / primary / danger / success / warning / info"
        )
    return {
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


def _default_button_matrix(theme: Theme) -> ButtonColors:
    """AntD default outlined 按钮默认值。"""
    return ButtonColors(
        bg=theme.bg_container,
        border=theme.border,
        text=theme.text,
        bg_hover=theme.bg_container,
        border_hover=theme.primary_hover,
        text_hover=theme.primary_hover,
        bg_active=theme.bg_container,
        border_active=theme.primary_active,
        text_active=theme.primary_active,
        bg_disabled=theme.fill_tertiary,
        border_disabled=theme.border_disabled,
        text_disabled=theme.text_disabled,
    )


def _button_matrix(
    theme: Theme,
    color: Any,
    variant: str,
    *,
    custom_color: Optional[Color],
) -> ButtonColors:
    """按 (color, variant) 生成 AntD 状态矩阵；variant ∈ outlined/solid/filled/text/dashed/link。"""
    color_key = "default" if color is None else _color_key(color)
    if color_key not in ("default", "primary", "danger", "success", "warning", "info"):
        raise ValueError(
            f"未知 Button 颜色 {color_key!r}，可用值: default / primary / danger / success / warning / info"
        )
    if variant not in ("outlined", "solid", "filled", "text", "dashed", "link"):
        raise ValueError(
            f"未知 Button variant {variant!r}，可用值: outlined / solid / filled / text / dashed / link"
        )

    variants = _variant_colors(theme, color_key, custom_color)

    if variant == "link":
        text = variants["base"]
        return ButtonColors(
            bg=None,
            border=None,
            text=text,
            bg_hover=None,
            border_hover=None,
            text_hover=variants["hover"],
            bg_active=None,
            border_active=None,
            text_active=variants["active"],
            bg_disabled=None,
            border_disabled=None,
            text_disabled=theme.text_disabled,
        )

    if variant == "text":
        text = theme.text if color_key == "default" else variants["base"]
        # antd ``variant.js`` text 变体：``bg-color-hover = color-light``
        # （default color → colorFillTertiary 4%）、``bg-color-active = color-light-active``
        # （default → colorFill 15%）。早期写反成 hover 6% / active 4%。
        return ButtonColors(
            bg=None,
            border=None,
            text=text,
            bg_hover=variants["bg_hover"] if color_key != "default" else theme.fill_tertiary,
            border_hover=None,
            text_hover=text,
            bg_active=variants["border"] if color_key != "default" else theme.fill,
            border_active=None,
            text_active=text,
            bg_disabled=None,
            border_disabled=None,
            text_disabled=theme.text_disabled,
        )

    if variant == "filled":
        return ButtonColors(
            bg=variants["bg"],
            border=variants["bg"],
            text=variants["base"],
            bg_hover=variants["bg_hover"],
            border_hover=variants["bg_hover"],
            text_hover=variants["base"],
            bg_active=variants["bg_hover"],
            border_active=variants["bg_hover"],
            text_active=variants["base"],
            bg_disabled=theme.fill_tertiary,
            border_disabled=theme.fill_tertiary,
            text_disabled=theme.text_disabled,
        )

    if variant in ("outlined", "dashed"):
        if color_key == "default":
            return _default_button_matrix(theme)
        return ButtonColors(
            bg=theme.bg_container,
            border=variants["border"],
            text=variants["base"],
            bg_hover=theme.bg_container,
            border_hover=variants["border_hover"],
            text_hover=variants["text_hover"],
            bg_active=theme.bg_container,
            border_active=variants["text_active"],
            text_active=variants["text_active"],
            bg_disabled=theme.fill_tertiary,
            border_disabled=theme.border_disabled,
            text_disabled=theme.text_disabled,
        )

    # solid
    if color_key == "default":
        # antd `.ant-btn-color-default.ant-btn-variant-solid` 是实底 neutral：
        # 不复用 outlined 的背景 / 边框 / hover 文本矩阵。
        return ButtonColors(
            bg=theme.text,
            border=theme.text,
            text=theme.text_light_solid,
            solid_text_color=theme.text_light_solid,
            bg_hover=theme.text.with_alpha(191 if not theme.is_dark else 255),
            border_hover=theme.text.with_alpha(191 if not theme.is_dark else 255),
            text_hover=theme.text_light_solid,
            bg_active=theme.text.with_alpha(242 if not theme.is_dark else 230),
            border_active=theme.text.with_alpha(242 if not theme.is_dark else 230),
            text_active=theme.text_light_solid,
            bg_disabled=theme.fill_tertiary,
            border_disabled=theme.fill_tertiary,
            text_disabled=theme.text_disabled,
        )
    matrix = ButtonColors(
        bg=variants["base"],
        border=variants["base"],
        text=theme.text_light_solid,
        solid_text_color=theme.text_light_solid,
        bg_hover=variants["hover"],
        border_hover=variants["hover"],
        text_hover=theme.text_light_solid,
        bg_active=variants["active"],
        border_active=variants["active"],
        text_active=theme.text_light_solid,
        bg_disabled=variants["border"],
        border_disabled=variants["border"],
        text_disabled=theme.text_disabled,
    )
    role_defaults = {
        "primary": "primary_solid_text_color",
        "danger": "danger_solid_text_color",
        "success": "success_solid_text_color",
        "warning": "warning_solid_text_color",
        "info": "info_solid_text_color",
    }
    return replace(matrix, **{role_defaults[color_key]: theme.text_light_solid})


def button_palette(
    theme: Theme,
    color: Any,
    variant: str = "outlined",
    *,
    custom_color: Optional[Color] = None,
) -> ButtonColors:
    """解析 Button 完整颜色矩阵（含 solid/link 扩展 token，已应用组件覆盖）。

    六种 solid 颜色各有独立文字角色字段；默认来自 light-solid 别名，
    实底 default 与之同义，其余角色各自读取，不回写 plain/outlined/text 变体。
    未覆盖或显式覆盖 ``None`` 时都取该角色的派生默认。
    """
    matrix = _button_matrix(theme, color, variant, custom_color=custom_color)
    if custom_color is None:
        matrix = _apply_color_overrides(theme, "Button", matrix)
    color_key = "default" if color is None else _color_key(color)
    solid_text: Optional[Color] = None
    if variant == "solid":
        role_fields = {
            "default": "solid_text_color",
            "primary": "primary_solid_text_color",
            "danger": "danger_solid_text_color",
            "success": "success_solid_text_color",
            "warning": "warning_solid_text_color",
            "info": "info_solid_text_color",
        }
        solid_text = getattr(matrix, role_fields[color_key])
    if solid_text is not None:
        matrix = replace(
            matrix,
            text=solid_text,
            text_hover=solid_text,
            text_active=solid_text,
        )
    if variant == "link" and matrix.link_hover_bg is not None:
        matrix = replace(matrix, bg_hover=matrix.link_hover_bg)
    return matrix


def button_colors(
    theme: Theme,
    color: Any,
    variant: str = "outlined",
    *,
    custom_color: Optional[Color] = None,
    state: str = "normal",
) -> StateColors:
    """解析 Button 当前状态的三色。

    ``color`` 接受 ``ButtonColor`` / 字符串 / ``None``（default）；自定义
    ``Color`` 通过 ``custom_color`` 传入并按 AntD 色板派生。
    """
    return button_palette(theme, color, variant, custom_color=custom_color).state_colors(state)


def tag_colors(
    theme: Theme,
    color: Any,
    variant: str = "filled",
    *,
    custom_color: Optional[Color] = None,
) -> TagColors:
    """解析 Tag 配色：color（语义/None=中性）× variant（filled/outlined/solid）。

    对齐 antd 6.7.2 ``es/tag/style/{index,statusCmp,presetCmp}.js``：

    - 中性基色 ``defaultBg = colorFillTertiary``（fill_tertiary）、
      ``defaultColor = colorText``、边框 ``colorBorder``；
    - ``-filled`` 变体**边框透明**（``borderColor: transparent``），底色取
      ``tagBorderlessBg``（= defaultBg）；
    - ``-outlined`` / ``-filled`` 的语义色标签底色都是色板 1 档（``lightColor``），
      只有边框与 ``color`` 档不同（``lightBorderColor = X3`` / 文字 ``X7``）；
    - ``-solid`` 底色与边框都是色板 6 档（``darkColor``），文字 ``colorTextLightSolid``。
    """
    if variant not in ("filled", "outlined", "solid"):
        raise ValueError(f"未知 Tag variant {variant!r}，可用值: filled / outlined / solid")

    color_key = "default" if color is None else _color_key(color)
    if color_key not in ("default", "primary", "danger", "success", "warning", "info"):
        raise ValueError(
            f"未知 Tag 颜色 {color_key!r}，可用值: default / primary / danger / success / warning / info"
        )

    transparent = _transparent(theme)

    if custom_color is not None or color_key != "default":
        variants = _variant_colors(theme, color_key, custom_color)
        base = variants["base"]
        if variant == "solid":
            colors = TagColors(
                bg=base,
                border=base,
                text=theme.white,
                close_hover_bg=variants["active"],
            )
        elif variant == "outlined":
            colors = TagColors(
                bg=variants["bg"],
                border=variants["border"],
                text=base,
                close_hover_bg=base,
            )
        else:
            # filled：antd 只设底色与文字色，边框保持 transparent
            colors = TagColors(
                bg=variants["bg"],
                border=transparent,
                text=base,
                close_hover_bg=base,
            )
    else:
        # 中性标签：无 color 时不再默认主色蓝
        if variant == "solid":
            colors = TagColors(
                bg=theme.fill,
                border=theme.fill,
                text=theme.white,
                close_hover_bg=theme.text_tertiary,
            )
        elif variant == "outlined":
            # antd 中性 outlined = 基类规则：defaultBg(fill_tertiary) + colorBorder
            colors = TagColors(
                bg=theme.fill_tertiary,
                border=theme.border,
                text=theme.text,
                close_hover_bg=theme.fill_tertiary,
            )
        else:
            colors = TagColors(
                bg=theme.fill_tertiary,
                border=transparent,
                text=theme.text,
                close_hover_bg=theme.fill_secondary,
            )

    if colors.solid_text_color is None:
        colors = replace(colors, solid_text_color=theme.text_light_solid)
    if custom_color is None:
        colors = _apply_color_overrides(theme, "Tag", colors)
    # solid 文字由独立角色 token 控制，未覆盖 / None 恢复 light-solid；非 solid 变体不受影响。
    if variant == "solid" and colors.solid_text_color is not None:
        colors = replace(colors, text=colors.solid_text_color)
    return colors


def tag_close_hover_bg(
    theme: Theme,
    color: Any,
    variant: str = "filled",
    *,
    custom_color: Optional[Color] = None,
) -> Color:
    """关闭钮悬停圆底（随 color × variant 解析）。"""
    return tag_colors(theme, color, variant, custom_color=custom_color).close_hover_bg


def alert_colors(
    theme: Theme,
    component_type: Any,
    *,
    custom_color: Optional[Color] = None,
) -> AlertColors:
    """解析 Alert 类型配色；PRIMARY / DEFAULT 回退 info，CONFIRM 使用 warning。"""
    key = _color_key(component_type)
    prefix = _ALERT_PREFIX.get(key)
    if prefix is None:
        prefix = _semantic_prefix(component_type, default_token="info")
    colors = AlertColors(
        bg=getattr(theme, f"{prefix}_bg"),
        border=getattr(theme, f"{prefix}_border"),
        title=getattr(theme, prefix),
    )
    colors = _apply_color_overrides(theme, "Alert", colors)
    if custom_color is not None:
        colors = replace(colors, title=custom_color)
    return colors


_RESULT_PREFIX = {
    "success": "success",
    "error": "error",
    "info": "info",
    "warning": "warning",
}


def result_colors(theme: Theme, status: Any) -> ResultColors:
    """解析 Result 状态配色（HTTP 状态码使用中性 quaternary 色）。"""
    key = _color_key(status)
    if key in ("403", "404", "500"):
        colors = ResultColors(icon_color=theme.text_quaternary, title_color=theme.text)
    else:
        prefix = _RESULT_PREFIX.get(key, "info")
        colors = ResultColors(icon_color=getattr(theme, prefix), title_color=theme.text)
    return _apply_color_overrides(theme, "Result", colors)


def surface_colors(theme: Theme, role: str = "primary") -> SurfaceColors:
    """跨组件选中 / 悬停状态面的 Map token 统一出口。

    ``role`` 取 AntD 语义角色；组件不得自行拼接 ``X_bg`` / ``X_hover`` token 名。
    """
    if role not in _SURFACE_ROLES:
        raise ValueError(
            f"Unknown surface role {role!r}; expected one of {list(_SURFACE_ROLES)}"
        )
    return SurfaceColors(
        bg=getattr(theme, f"{role}_bg"),
        border_hover=getattr(theme, f"{role}_hover"),
        active=getattr(theme, f"{role}_active"),
    )


# Chart 分类色板：10 个色相等距档位（360° / 10），与语义色板完全分离。
_CHART_CATEGORICAL_COUNT = 10
_CHART_HUE_STEP = 360.0 / _CHART_CATEGORICAL_COUNT


def chart_colors(theme: Theme) -> List[Color]:
    """从主题 ``primary`` 派生 Chart 分类色板（不占用语义色）。

    Chart 的多系列 / 多扇区着色需要「分类色」而非「状态色」：直接复用
    ``error`` / ``success`` / ``warning`` 会让普通系列暗示出错 / 成功含义
    （GUIDE_design §7 P1）。本 resolver 在 ``theme.primary`` 的 HSV 色相上按
    36° 等距旋转 10 档，保持 primary 的饱和度 / 明度；暗色主题的 primary 已由
    AntD darkAlgorithm 调校过明度，因此同一公式在亮 / 暗主题下各自继承其
    primary 的 S/V，无需二次调整。

    色相旋转结果若恰好等于 ``error`` / ``success`` / ``warning`` 语义 token
    （例如用户把 ``color_primary`` 种子设成语义色本身），沿色相 +1° 微调，
    保证分类色永远不会伪装成状态色。

    Args:
        theme: 当前主题（resolver 显式接收 theme，不读全局单例）。

    Returns:
        长度为 10 的 ``Color`` 列表，首项即 primary 色相。
    """
    hue, saturation, value = theme.primary.to_hsv()
    semantic = (theme.error, theme.success, theme.warning)
    colors: List[Color] = []
    for index in range(_CHART_CATEGORICAL_COUNT):
        candidate_hue = hue + index * _CHART_HUE_STEP
        color = Color.from_hsv(candidate_hue % 360.0, saturation, value)
        for _ in range(12):
            if color not in semantic:
                break
            candidate_hue += 1.0
            color = Color.from_hsv(candidate_hue % 360.0, saturation, value)
        colors.append(color)
    return colors


@dataclass(frozen=True)
class ConsoleColors:
    """Console（终端表面）颜色：默认文字 + 滚动条常态 / 悬停。"""

    text: Color
    scrollbar: Color
    scrollbar_hover: Color


# AntD darkAlgorithm 的中性色板（fill 家族与主题无关，只依赖文字基色）。
# Console 的 bg_code 在两个主题下都是深色实心表面，暗色算法的 fill 才是
# 「深底上的通用填充」，页面级的 fill_secondary（亮色主题下是黑色 6%）在其上不可见。
_DARK_SURFACE_NEUTRAL = generate_neutral_palette("#000000", "#FFFFFF", is_dark=True)


def console_colors(theme: Theme, *, dark_surface: bool = True) -> ConsoleColors:
    """解析 Console 配色（AntD token 语义）。

    ``bg_code`` 在两个主题下都是深色实心表面，按 AntD「暗色实心底」取值：
    - 文字：``colorTextLightSolid``（``theme.text_light_solid``）；
    - 滚动条：darkAlgorithm 的 ``colorFillSecondary``(12%) / ``colorFill``(18%)，
      即暗色主题下滑块的常态 / 悬停色。

    底色被实例覆盖成浅色时（``dark_surface=False``）回落到页面级
    ``colorText`` / ``colorFillSecondary`` / ``colorFill``。
    """
    if dark_surface:
        return ConsoleColors(
            text=theme.text_light_solid,
            scrollbar=_DARK_SURFACE_NEUTRAL["fill_secondary"],
            scrollbar_hover=_DARK_SURFACE_NEUTRAL["fill"],
        )
    return ConsoleColors(text=theme.text, scrollbar=theme.fill_secondary, scrollbar_hover=theme.fill)


def _default_input_colors(theme: Theme) -> InputColors:
    """Input 静态配色默认值（零视觉迁移：与迁移前组件直读 Alias 的值一致）。"""
    return InputColors(
        bg=theme.bg_container,
        hover_bg=theme.bg_container,
        active_bg=theme.bg_container,
        ring_error=theme.error,
        ring_warning=theme.warning,
        text=theme.text,
        border=theme.border,
        border_hover=surface_colors(theme).border_hover,
        border_focus=theme.primary,
        disabled_bg=theme.fill_tertiary,
        disabled_border=theme.border_disabled,
        disabled_text=theme.text_disabled,
        placeholder=theme.text_placeholder,
        icon=theme.text_tertiary,
        icon_active=theme.primary,
        icon_hover_bg=theme.fill_tertiary,
        # antd allowClear：colorTextQuaternary；hover 才到 colorIcon(tertiary)
        clear_icon=theme.text_quaternary,
        count=theme.text_tertiary,
        selection_bg=theme.text_selection_bg,
        cursor=theme.primary,
        resize_handle=theme.fill,
        # antd Addon：addonBg = colorFillAlter(= colorFillQuaternary 2%)
        addon_bg=theme.fill_quaternary,
        addon_text=theme.text,
        addon_disabled_text=theme.text_disabled,
    )


def _default_card_colors(theme: Theme) -> CardColors:
    """Card 表面配色默认值（零视觉迁移）。"""
    return CardColors(
        bg=theme.bg_container,
        border=theme.border_secondary,
        border_hover=surface_colors(theme).border_hover,
        disabled_bg=theme.fill_quaternary,
        disabled_border=theme.border_disabled,
        # antd Card：headerBg 默认 transparent；actionsBg = colorBgContainer
        header_bg=Color(0, 0, 0, 0),
        actions_bg=theme.bg_container,
    )


def _default_table_colors(theme: Theme) -> TableColors:
    """Table 表面配色默认值（对齐 antd 6.7.2 ``es/table/style/index.js``）。

    antd：``headerBg`` / ``footerBg`` 是 ``colorFillAlterSolid``
    （= ``colorFillQuaternary`` 2%），``rowSelectedBg = controlItemBgActive``，
    ``borderColor / headerSplitColor`` 是 ``colorBorderSecondary``。
    表尾此前误用 12% 的 ``fill_secondary``，比表头深得多。

    **有意偏差**：``antd`` 的 ``rowHoverBg`` 同样是 2%，但斑马纹（本仓扩展，
    antd 无对应）已占用最弱的 ``fill_quaternary``；两者同色会让带条纹的行
    hover 完全不可见。故悬停保留 ``fill_tertiary``（4%），保证悬停反馈可辨。
    """
    return TableColors(
        bg=theme.bg_container,
        text=theme.text,
        header_bg=theme.fill_quaternary,
        header_color=theme.text,
        # antd：rowHoverBg = colorFillAlterSolid（= 2%，与表头同色档）
        row_hover_bg=theme.fill_quaternary,
        row_selected_bg=surface_colors(theme).bg,
        stripe_bg=theme.fill_quaternary,
        border=theme.border_secondary,
        summary_bg=theme.fill_quaternary,
        summary_color=theme.text,
        progress_track=theme.fill_secondary,
        muted=theme.text_secondary,
        empty=theme.text_tertiary,
        header_sort_active_bg=theme.fill_secondary,
        header_sort_hover_bg=theme.fill_tertiary,
        body_sort_bg=theme.fill_quaternary,
        row_selected_hover_bg=theme.primary_bg_hover,
        row_expanded_bg=theme.fill_quaternary,
        header_split=theme.border_secondary,
        expand_icon_bg=Color(0, 0, 0, 0),
    )


def _default_select_colors(theme: Theme) -> SelectColors:
    """Select 配色默认值（零视觉迁移）。"""
    return SelectColors(
        selector_bg=theme.bg_container,
        selector_border=theme.border,
        # antd Select：hoverBorderColor = colorPrimaryHover，
        # activeBorderColor = colorPrimary（focus / open）
        selector_border_hover=theme.primary_hover,
        selector_border_active=theme.primary,
        # antd colorBgContainerDisabled = colorFillTertiary（与 Input/Checkbox/Radio 同档）
        disabled_bg=theme.fill_tertiary,
        disabled_border=theme.border_disabled,
        disabled_text=theme.text_disabled,
        placeholder=theme.text_placeholder,
        arrow=theme.text_quaternary,
        clear_icon=theme.text_quaternary,
        icon_hover_bg=theme.fill_tertiary,
        dropdown_bg=theme.bg_elevated,
        option_selected_bg=surface_colors(theme).bg,
        option_hover_bg=theme.fill_tertiary,
        option_disabled_text=theme.text_disabled,
        option_group_text=theme.text_tertiary,
        option_selected_color=theme.text,
        empty_text=theme.text_secondary,
        chip_bg=theme.fill_secondary,
        chip_text=theme.text,
        chip_icon=theme.text_tertiary,
        chip_icon_active=theme.text_secondary,
        chip_close_bg=theme.fill,
        chip_plus_text=theme.text_secondary,
        chip_border=Color(0, 0, 0, 0),
        chip_disabled_bg=theme.fill_tertiary,
        chip_disabled_text=theme.text_disabled,
        chip_disabled_border=theme.border_disabled,
    )


#: 组件 → 颜色默认派生器（先派生、后覆盖；不在此应用 theme.components）。
_COLOR_PREPARERS: Dict[str, Callable[[Theme], Any]] = {
    "Input": _default_input_colors,
    "Card": _default_card_colors,
    "Table": _default_table_colors,
    "Select": _default_select_colors,
}


# ==================== Phase 2：高价值组件静态颜色 token ====================
#
# 声明式默认值：
# - ``str``：直接读取的 Theme Alias token 名；
# - ``callable``：需要派生（``surface_colors`` / 透明色）的默认值。
#
# 统一经 ``prepare_component_colors()`` → ``build_component_tokens()`` 派生，
# ``theme.components`` / 实例覆盖在 ``apply_component_overrides()`` 中做最终 merge
# （先派生、后覆盖）。

ColorDefault = Union[str, Callable[[Theme], Color]]


def _surface_bg(role: str = "primary") -> Callable[[Theme], Color]:
    """跨组件选中面（``surface_colors(theme).bg``）的默认值工厂。"""
    return lambda theme: surface_colors(theme, role=role).bg


def _surface_hover(role: str = "primary") -> Callable[[Theme], Color]:
    """跨组件悬停边框（``surface_colors(theme).border_hover``）的默认值工厂。"""
    return lambda theme: surface_colors(theme, role=role).border_hover


def _surface_active(role: str = "primary") -> Callable[[Theme], Color]:
    """跨组件激活色（``surface_colors(theme).active``）的默认值工厂。"""
    return lambda theme: surface_colors(theme, role=role).active


def _transparent(_theme: Theme) -> Color:
    return Color(0, 0, 0, 0)


def _preview_operation_bg(theme: Theme) -> Color:
    """antd Image preview 操作件底：``colorBgMask`` 10%（operationBg）。"""
    return theme.bg_mask.with_alpha(0.1)


def _preview_operation_bg_hover(theme: Theme) -> Color:
    """antd Image preview 操作件悬停底：``colorBgMask`` 20%（operationBgHover）。"""
    return theme.bg_mask.with_alpha(0.2)


def _preview_operation_color_disabled(theme: Theme) -> Color:
    """antd Image preview 操作件禁用色：``colorTextLightSolid`` 25%。"""
    return theme.text_light_solid.with_alpha(0.25)


_STATIC_COLOR_DEFAULTS: Dict[str, Dict[str, ColorDefault]] = {
    "Menu": {
        "bg": "bg_container",
        "panel_bg": "bg_elevated",
        "panel_border": "border_secondary",
        "item_color": "text",
        # antd `itemHoverBg: colorBgTextHover` = colorFillSecondary（6%），
        # `itemHoverColor: colorText`（垂直 / 内联菜单）；水平菜单才用主色。
        "item_hover_bg": "fill_secondary",
        "item_hover_color": "text",
        "horizontal_item_hover_color": "primary",
        "horizontal_item_selected_color": "primary",
        "sub_menu_item_selected_color": "primary",
        "horizontal_item_hover_bg": "fill_secondary",
        "horizontal_item_selected_bg": _transparent,
        "item_selected_bg": _surface_bg(),
        "item_active_bg": _surface_bg(),
        "item_selected_color": "primary",
        "item_disabled_color": "text_disabled",
        "item_danger_color": "error",
        "danger_item_hover_color": "error_hover",
        "danger_item_selected_color": "error",
        "danger_item_active_bg": _surface_bg("error"),
        "danger_item_selected_bg": _surface_bg("error"),
        "item_danger_hover_bg": _surface_bg("error"),
        "divider": "border_secondary",
        "arrow": "text_tertiary",
        "shortcut": "text_tertiary",
        "shortcut_disabled": "text_disabled",
    },
    "Tabs": {
        # antd Tabs cardBg = colorFillAlter（= colorFillQuaternary 2%）
        "card_bg": "fill_quaternary",
        "card_bg_active": "bg_container",
        "card_border": "border_secondary",
        "item_color": "text",
        "item_selected_color": "primary",
        "item_hover_color": "primary_hover",
        "item_active_color": "primary_active",
        "item_disabled_color": "text_disabled",
        "close_color": "text_tertiary",
        "close_hover_color": "text",
        "add_bg": "fill_secondary",
        "add_bg_hover": "fill_tertiary",
        "add_color": "text_secondary",
        "add_color_hover": "primary",
        "ink": "primary",
    },
    "Modal": {
        "bg": "bg_elevated",
        "title": "text",
        "content": "text",
        # antd close：colorIcon → hover colorTextHeading；hover 底 colorBgTextHover
        "close": "text_tertiary",
        "close_hover": "text",
        "close_pressed": "text",
        "close_bg": "fill_secondary",
        "close_bg_active": "fill",
        "mask": "bg_mask",
        # antd Modal：headerBg / footerBg 默认 transparent
        "header_bg": _transparent,
        "footer_bg": _transparent,
    },
    "Drawer": {
        "bg": "bg_elevated",
        "title": "text",
        # antd：close colorIcon → hover colorTextHeading；hover 底 colorBgTextHover
        "close": "text_tertiary",
        "close_hover": "text",
        "close_bg": "fill_secondary",
        "close_bg_active": "fill",
        "border": "border_secondary",
        "mask": "bg_mask",
    },
    "FloatingWindow": {
        "bg": "bg_elevated",
        "title": "text",
        "border": "border_secondary",
        "close": "text_tertiary",
        "close_hover": "text",
        "close_bg": "fill_secondary",
        "close_bg_active": "fill",
        "control": "text_tertiary",
        "control_hover": "text",
        "control_bg": "fill_secondary",
        "control_bg_active": "fill",
    },
    "Message": {"bg": "bg_elevated", "text": "text", "close": "text_tertiary"},
    "Notification": {
        "bg": "bg_elevated",
        "title": "text",
        "text": "text_secondary",
        # antd close：colorIcon → hover colorTextHeading；hover 底 colorBgTextHover
        "close": "text_tertiary",
        "close_hover": "text",
        "close_bg": "fill_secondary",
        "close_bg_active": "fill",
    },
    # antd 6.7.2 Steps 默认 `variant="filled"`（es/steps/style/status.js:190-239）：
    # - wait：bg = colorFillTertiary(4%)、border transparent、text = colorTextLabel；
    # - process / finish：bg = colorPrimaryBg、border transparent、text = colorPrimary；
    # - error：bg = colorErrorBg、border transparent、text = colorError。
    # 早期用「primary 实心 + 白勾」，属于 antd v4 的 outlined 语义。
    "Steps": {
        "finish_bg": "primary_bg",
        "finish_text": "primary",
        "active_bg": "primary_bg",
        "active_border": "primary",
        "wait_bg": "fill_tertiary",
        "wait_text": "text_secondary",
        "title": "text",
        "title_hover": "primary",
        # antd：等待步骤标题 = colorTextDescription（45%）
        "wait_title": "text_tertiary",
        # antd：item-content color = colorTextDescription
        "description": "text_tertiary",
        "line": "border_secondary",
        "error_bg": "error_bg",
        "error_border": "error",
    },
    "Timeline": {
        "tail": "border_secondary",
        "dot": "primary",
        "title": "text",
        "content": "text_secondary",
        "time": "text_tertiary",
    },
    "Pagination": {
        "item_bg": _transparent,
        # antd：未激活项 border 透明，只有 -active 才是 colorPrimary
        "item_border": _transparent,
        "item_color": "text",
        "item_active_color": "primary",
        "item_active_bg": "bg_container",
        "item_active_color_hover": "primary_hover",
        "item_link_bg": "bg_container",
        "item_active_bg_disabled": "fill_tertiary",
        # AGENTS §6 / §12：disabled 只禁交互，不覆盖活跃页 primary 语义色
        "item_active_color_disabled": "primary",
        "item_hover_color": "primary",
        "item_disabled_color": "text_disabled",
        "total_color": "text_secondary",
        "widget_color": "text_secondary",
    },
    "Tree": {
        "bg": "bg_container",
        "text": "text",
        # antd：nodeSelectedColor = colorText（选中靠底色区分，文字不变主色）
        "selected_color": "text",
        "disabled_text": "text_disabled",
        "arrow": "text_tertiary",
        "hover_bg": "fill_tertiary",
        "hover_color": "text",
        "selected_bg": _surface_bg(),
        "check_border": "border",
        "check_border_disabled": "border_disabled",
        "check_bg": "primary",
        "check_mark": "white",
        "check_bg_disabled": "fill_tertiary",
        "check_mark_disabled": "text_disabled",
    },
    "Upload": {
        # antd Dragger：background = colorFillAlter（fill_quaternary）、
        # border = 1px dashed colorBorder、hover border = colorPrimaryHover
        "drop_bg": "fill_quaternary",
        "drop_bg_hover": "fill_quaternary",
        "drop_border": "border",
        "drop_border_hover": "primary_hover",
        "text": "text_secondary",
        "row_bg": "fill_quaternary",
        "progress_track": "fill_secondary",
        "remove_bg": "fill_tertiary",
        "remove_bg_active": "fill_secondary",
        "remove_color": "text_secondary",
        "remove_color_active": "text",
        "error": "error",
        "success": "success",
        "primary": "primary",
    },
    "Transfer": {
        "panel_bg": "bg_container",
        # antd：面板 border = colorBorder；header 背景 = colorBgContainer（与面板同色）
        "panel_border": "border",
        "header_bg": "bg_container",
        "title": "text",
        "item_color": "text",
        "item_disabled": "text_disabled",
        "item_selected_bg": _surface_bg(),
        # antd：选中行只改底色，文字色仍为 colorText
        "item_selected_color": "text",
        "item_hover_bg": "fill_tertiary",
        "check_border": "border",
        "check_border_disabled": "border_disabled",
        "check_bg": "primary",
        "check_mark": "white",
        "check_bg_disabled": "fill_tertiary",
        "check_mark_disabled": "text_disabled",
        "track": "fill_tertiary",
        "thumb": "fill",
        "button_bg": "primary",
        "button_bg_disabled": "fill_quaternary",
        "button_icon": "white",
        "button_icon_disabled": "text_disabled",
    },
    "Chart": {
        "background": "bg_layout",
        "grid": "border_secondary",
        "axis_text": "text_secondary",
        "title": "text",
        "subtitle": "text_secondary",
        "legend_text": "text_secondary",
        "label_text": "text",
        "label_text_inverse": "white",
        "reference": "error",
    },
    "Image": {"placeholder_bg": "bg_layout", "border": "border_secondary"},
    "PreviewGroup": {
        # antd preview footer（计数）继承 previewOperationColor；preview_text 保留兼容入口。
        "preview_text": "text_light_solid",
        # antd Image preview 操作件（上一张 / 下一张 / 关闭）：
        # 圆底 = colorBgMask 10%（hover 20%），图标 = colorTextLightSolid，
        # 禁用 = 透明底 + colorTextLightSolid 25%。
        "preview_operation_bg": _preview_operation_bg,
        "preview_operation_bg_hover": _preview_operation_bg_hover,
        "preview_operation_color": "text_light_solid",
        # antd previewOperationHoverColor = colorTextLightSolid @ 85%
        "preview_operation_hover_color": lambda theme: theme.text_light_solid.with_alpha(217),
        "preview_operation_color_disabled": _preview_operation_color_disabled,
    },
    "Fullscreen": {"bg": "bg_layout"},
    # antd InputNumber handler：handleBg=colorBgContainer、handleActiveBg=colorFillAlter、
    # filledHandleBg≈colorFillSecondary、hover 箭头=colorPrimary、分隔线=colorBorder
    "InputNumber": {
        "handle_bg": "bg_container",
        "handle_active_bg": "fill_tertiary",
        "handle_hover_color": "primary",
        "handle_border_color": "border",
    },
    # antd FormItem：labelColor=colorTextHeading、labelRequiredMarkColor=colorError
    "FormItem": {
        "label_color": "text",
        "required_mark_color": "error",
    },
    # antd Descriptions：labelColor=colorTextTertiary、title/content=colorText
    "Descriptions": {
        "label_color": "text_tertiary",
        "content_color": "text",
        "title_color": "text",
        "label_bg": "fill_quaternary",
    },
    # antd DatePicker 单元格状态色（Calendar 面板消费）
    "Calendar": {
        "cell_hover_bg": "fill_tertiary",
        "cell_active_with_range_bg": _surface_bg(),
        "cell_hover_with_range_bg": _surface_bg(),
        "cell_bg_disabled": _transparent,
    },
    # ==================== Phase 3：剩余组件（原先只有实例参数入口） ====================
    "Svg": {"color": "text"},
    "Spin": {"color": "primary", "mask": "bg_mask"},
    "SimpleLoading": {"color": "primary", "mask": "bg_mask"},
    "DotLoading": {"color": "primary", "mask": "bg_mask"},
    "ModalMask": {"mask": "bg_mask"},
    # antd Select/TreeSelect/Cascader 触发器、下拉面板与多选 chip 统一走组件 token
    "TreeSelect": {
        "selector_bg": "bg_container",
        "selector_border": "border",
        "selector_border_hover": _surface_hover(),
        "selector_border_active": "primary",
        "disabled_bg": "fill_tertiary",
        "disabled_border": "border_disabled",
        "disabled_text": "text_disabled",
        "text": "text",
        "placeholder": "text_placeholder",
        "arrow": "text_quaternary",
        "clear_icon": "text_quaternary",
        "more_text": "text_secondary",
        "panel_bg": "bg_elevated",
    },
    "Cascader": {
        "selector_bg": "bg_container",
        "selector_border": "border",
        "selector_border_hover": _surface_hover(),
        "selector_border_active": "primary",
        "disabled_bg": "fill_tertiary",
        "disabled_border": "border_disabled",
        "disabled_text": "text_disabled",
        "text": "text",
        "placeholder": "text_placeholder",
        "arrow": "text_quaternary",
        "clear_icon": "text_quaternary",
        "more_text": "text_secondary",
        "panel_bg": "bg_elevated",
        "panel_divider": "border_secondary",
        "option_text": "text",
        "option_selected_color": "text",
        "option_disabled_text": "text_disabled",
        "option_selected_bg": _surface_bg(),
        "option_hover_bg": "fill_tertiary",
        "option_arrow": "text_tertiary",
        "empty_text": "text_secondary",
    },
    # ==================== Phase 3.1：form 域状态控件 ====================
    "Checkbox": {
        "bg": "bg_container",
        "border": "border",
        "border_hover": "primary",
        "checked_bg": "primary",
        "checked_bg_hover": _surface_hover(),
        "check_mark": "white",
        "disabled_bg": "fill_tertiary",
        # antd：disabled 边框用 colorBorder（与常态同色，不灰化到 text_disabled）
        "disabled_border": "border",
        "disabled_mark": "text_disabled",
        "label": "text",
        "label_disabled": "text_disabled",
    },
    "Radio": {
        "bg": "bg_container",
        "border": "border",
        "border_hover": "primary",
        "checked_bg": "primary",
        "checked_bg_hover": _surface_hover(),
        # antd：选中态是「主色实心圆 + 白色小圆点」（radioColor = colorWhite）
        "dot": "white",
        "dot_hover": "white",
        "disabled_bg": "fill_tertiary",
        # antd：disabled 边框用 colorBorder（不灰化到 text_disabled）
        "disabled_border": "border",
        "disabled_dot": "text_disabled",
        "label": "text",
        "label_disabled": "text_disabled",
        "button_bg": "bg_container",
        "button_bg_hover": "fill_tertiary",
        "button_bg_active": "fill_tertiary",
        "button_border": "border",
        "button_text": "text",
        "button_checked_bg": "primary",
        "button_checked_bg_active": _surface_active(),
        "button_solid_hover_bg": _surface_hover(),
        "button_checked_text": "white",
        "button_disabled_bg": "fill_tertiary",
        "button_disabled_checked_bg": "fill_secondary",
        "button_disabled_border": "border_disabled",
        "button_disabled_text": "text_disabled",
    },
    "Switch": {
        "track": "text_quaternary",
        "track_hover": "text_tertiary",
        "track_checked": "primary",
        "track_checked_hover": _surface_hover(),
        "thumb": "white",
        # antd handleShadow 仅投影色可覆盖；blur / offset 仍由主题阴影令牌提供，
        # parity 为 partial（不得用「默认值碰巧相同」判作完整覆盖）。
        "handle_shadow": "shadow_light_color",
        "inner_text": "white",
        "loading_icon": "text_tertiary",
        "label": "text",
        "label_disabled": "text_disabled",
    },
    "Slider": {
        "rail": "fill_tertiary",
        # antd：trackBg = colorPrimaryBorder（不是主色本身）
        "track": "primary_border",
        # antd：railHoverBg = colorFillSecondary、trackHoverBg = colorPrimaryBorderHover
        "rail_hover": "fill_secondary",
        "track_hover": "primary_border_hover",
        # 组件强调色（handle 激活 / 光圈）；antd handleActiveColor = colorPrimary
        "accent": "primary",
        # antd handleActiveOutlineColor = colorPrimary @ 20%
        "thumb_outline": lambda theme: theme.primary.with_alpha(51),
        # antd：handle 为 colorBgElevated 底 + `0 0 0 2px handleColor(colorPrimaryBorder)`；
        # hover/active 时 `0 0 0 3px colorPrimary` + `outline 6px colorPrimary@0.2`
        "thumb_bg": "bg_elevated",
        "thumb_border": "primary_border",
        "thumb_border_hover": "primary",
        "mark_label": "text_tertiary",
        "mark_dot": "bg_elevated",
        "mark_dot_border": "border_secondary",
        # antd dotActiveBorderColor = colorPrimaryBorder
        "dot_active_border": "primary_border",
        "value_text": "text",
        "disabled_rail": "fill_tertiary",
        "disabled_track": "fill_tertiary",
        "disabled_thumb": "bg_container",
    },
    # antd Rate：starColor = yellow6(defaultPresetColors.yellow)，
    # starBg = colorFillContent(= colorFillSecondary 6%)
    "Rate": {"star": "yellow", "star_void": "fill_secondary"},
    "Progress": {"bg": "primary", "text": "text", "remaining": "fill_secondary"},
    # antd 6.7.2 Segmented：trackBg=colorBgLayout / itemHoverBg=colorFillSecondary /
    # itemSelectedBg=colorBgElevated / itemColor=colorTextLabel(=colorTextSecondary) /
    # itemHoverColor=colorText / itemSelectedColor=colorText。
    "Segmented": {
        "track_bg": "bg_layout",
        "track_bg_disabled": "fill_quaternary",
        "item_hover_bg": "fill_secondary",
        "thumb_bg": "bg_elevated",
        "thumb_shadow": "shadow_light_color",
        "item_text": "text_secondary",
        "item_hover_text": "text",
        "item_selected_text": "text",
    },
    # ==================== Phase 3.1：display 域 ====================
    # antd 6.7.2 Avatar：avatarBg = colorTextPlaceholder、avatarColor = colorTextLightSolid
    "Avatar": {"bg": "text_placeholder", "text": "white"},
    "Badge": {"bg": "error", "text": "white", "ring": "bg_container"},
    "Collapse": {
        # antd：headerBg = colorFillAlter（= fill_quaternary 2%）
        "header_bg": "fill_quaternary",
        "header_bg_hover": "fill_quaternary",
        "header_bg_disabled": "fill_quaternary",
        "header_text": "text",
        "header_text_disabled": "text_disabled",
        "arrow": "text_tertiary",
        # antd：border = colorBorder（不是 colorBorderSecondary）
        "border": "border",
        # antd：contentBg = colorBgContainer
        "content_bg": "bg_container",
    },
    "Divider": {"line": "border_secondary", "title": "text"},
    "Carousel": {
        "arrow": "white",
        "arrow_active": "white",
        "indicator": "white",
        "indicator_hover": "white",
        "indicator_active": "white",
    },
    "Empty": {
        "bg": "fill_quaternary",
        "border": "border_secondary",
        "graphic": "text_quaternary",
        # antd colorTextDescription = colorTextTertiary
        "description": "text_tertiary",
        "details": "text_tertiary",
    },
    "Icon": {"color": "text", "hover": "primary", "active": "primary_hover"},
    "Scrollbar": {"thumb": "fill_secondary", "thumb_hover": "fill", "track": "fill_tertiary"},
    "Skeleton": {
        # antd gradientFromColor = colorFillContent(= colorFillSecondary 6%)
        "bg": "fill_secondary",
        "row_bg": "fill_secondary",
        "control_bg": "bg_container",
        # 扫光加深到 gradientToColor = colorFill(15%)，而不是向白色提亮
        "highlight": "fill",
    },
    # ==================== Phase 3.1：navigation / feedback 域 ====================
    "Breadcrumb": {
        "link": "text_secondary",
        "link_hover": "text",
        "separator": "text_tertiary",
        "last": "text",
    },
    "Tooltip": {"bg": "bg_spotlight", "text": "white"},
    "Popover": {"bg": "bg_elevated", "text": "text", "divider": "border_secondary"},
    "Splitter": {
        "bar": "border",
        "bar_active": "primary",
        "handle": "text_tertiary",
        "handle_active": "primary",
        "collapse_bg": "fill_tertiary",
        "collapse_bg_hover": "fill_secondary",
        "collapse_icon": "text_secondary",
        "collapse_icon_hover": "text",
    },
}
# InputNumber / DatePicker 的独立状态底色（与内部 Input 默认相同，但覆盖互不影响）。
# TimePicker/RangePicker 复用 DatePicker 的宿主配置用于内部一致性；公开覆盖入口仍为 DatePicker。
_STATE_CONTROL_COMPONENTS = ("InputNumber", "DatePicker")
for _state_component in _STATE_CONTROL_COMPONENTS:
    _STATIC_COLOR_DEFAULTS.setdefault(_state_component, {}).update({
        "bg": "bg_container", "hover_bg": "bg_container", "active_bg": "bg_container",
    })
# Dropdown（旧 Container 仅读过 panel_bg）与 MenuPanel 的统一色板同源；
# 保留公开组件名与覆盖入口，避免把 Dropdown 误当作 Menu 的别名。
_STATIC_COLOR_DEFAULTS["Dropdown"] = dict(_STATIC_COLOR_DEFAULTS["Menu"])
# 兼容旧的单键组件覆写：只写 panel_bg 时仍只改背景；新键与 Menu 同名同默认值。


def _static_color_schema() -> Dict[str, Dict[str, Type[Color]]]:
    return {
        component: {key: Color for key in defaults}
        for component, defaults in _STATIC_COLOR_DEFAULTS.items()
    }


# Phase 2 静态颜色 schema 并入统一校验表（Button / Tag / Alert / Result 的
# 状态矩阵 schema 仍在上面登记）。
COLOR_SCHEMAS.update(_static_color_schema())


def prepare_component_colors(component: str, theme: Theme) -> Dict[str, Color]:
    """组件静态颜色 token 的默认派生（不含 ``theme.components`` 覆盖）。

    状态矩阵组件（Button / Tag / Alert / Result）的颜色依赖 variant / state，
    由各自的 resolver（``button_colors`` 等）解析，不在此返回。
    """
    preparer = _COLOR_PREPARERS.get(component)
    if preparer is not None:
        record = preparer(theme)
        return {field.name: getattr(record, field.name) for field in fields(record)}
    defaults = _STATIC_COLOR_DEFAULTS.get(component)
    if defaults is None:
        return {}
    return {
        key: (getattr(theme, value) if isinstance(value, str) else value(theme))
        for key, value in defaults.items()
    }


__all__ = [
    "StateColors",
    "ButtonColors",
    "TagColors",
    "AlertColors",
    "ResultColors",
    "SurfaceColors",
    "ConsoleColors",
    "InputColors",
    "CardColors",
    "TableColors",
    "SelectColors",
    "COLOR_SCHEMAS",
    "button_palette",
    "button_colors",
    "tag_colors",
    "tag_close_hover_bg",
    "alert_colors",
    "result_colors",
    "console_colors",
    "surface_colors",
    "chart_colors",
    "prepare_component_colors",
]
