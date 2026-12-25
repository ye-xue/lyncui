"""语义色解析与 AntD 变体派生的唯一入口。

组件不再各自维护 ``ComponentType → 主题 token`` 映射：

- ``type_token``：类型 → token 前缀；``DEFAULT`` 的语义由组件通过
  ``default_token`` 指定（Button → ``bg_container``、Tag → ``primary``、
  Alert → ``info``、Text → ``text``）。
- ``resolve_type_color``：类型 → 当前主题的基色。
- ``resolve_color``：实例具体值（``color``）优先于类型派生值。
- ``make_variants``：基于 AntD ``generate_palette`` 从任意基色派生 map roles
  （自定义 ``color=`` 路径）。

所有函数都在调用时读取 ``theme_manager.current_theme``，主题切换即时生效。
"""

from enum import Enum
from typing import NamedTuple, Optional, Union, cast

from ..core import Color
from ..theme import Theme, generate_palette, theme_manager

# 按状态字面值索引：ButtonType / TextType / AlertType / ModalType 等领域枚举
# 共享同一语义色映射，避免跨枚举类型转换。
_TYPE_TOKEN = {
    "primary": "primary",
    "success": "success",
    "warning": "warning",
    "error": "error",
    "danger": "error",
    "info": "info",
    # TextType.TERTIARY：三级辅助信息用 text_tertiary（GUIDE §2.2）
    "tertiary": "text_tertiary",
    # TextType.DISABLED：禁用/只读文案用 text_disabled（仅语义档，不禁交互）
    "disabled": "text_disabled",
    # 确认类交互（如 Modal CONFIRM）使用 warning 语义色
    "confirm": "warning",
}


class SemanticVariants(NamedTuple):
    """语义基色及其 AntD map roles。"""

    base: Color
    bg: Color
    bg_hover: Color
    border: Color
    border_hover: Color
    hover: Color
    active: Color
    text_hover: Color
    text: Color
    text_active: Color


def _type_value(component_type: Union[Enum, str, None]) -> Optional[str]:
    if isinstance(component_type, Enum):
        return str(component_type.value)
    if component_type is None:
        return None
    return str(component_type)


def type_token(component_type: Union[Enum, str, None], *, default_token: str = "primary") -> str:
    """将领域状态枚举（按字面值）解析为当前主题的 token 名。

    Args:
        component_type: 组件类型；``None`` 或 ``default`` 使用 ``default_token``。
        default_token: 组件对默认态/缺省类型的语义选择（如 Button 用 ``bg_container``）。
    """
    value = _type_value(component_type)
    if value is None or value == "default":
        return default_token
    return _TYPE_TOKEN.get(value, default_token)


def resolve_type_color(component_type: Union[Enum, str, None], *, default_token: str = "primary") -> Color:
    """按类型取当前主题的基色（不处理实例 ``color`` 覆盖）。"""
    token = type_token(component_type, default_token=default_token)
    return cast(Color, getattr(theme_manager.current_theme, token))


def resolve_color(
    color: Optional[Color],
    component_type: Optional[Union[Enum, str]] = None,
    *,
    default_token: str = "primary",
) -> Color:
    """解析最终生效的颜色：实例具体值 > 类型语义色 > 默认 token。

    这是组件 ``effective_color`` 的统一实现方式；调用方只需提供
    ``color``、可选的 ``type`` 和该组件对默认色的 token 选择。
    """
    if color is not None:
        return color
    if component_type is not None:
        return resolve_type_color(component_type, default_token=default_token)
    return cast(Color, getattr(theme_manager.current_theme, default_token))


def make_variants(base: Color, *, theme: Optional[Theme] = None) -> SemanticVariants:
    """按 AntD 色板算法从任意基色派生 map roles。

    - 亮色主题：``generate_palette(base, is_dark=False)``；
    - 暗色主题：AntD dark 色板（与 ``#141414`` 混合并按 dark 索引映射）。

    ``base`` 保持调用方传入的原始颜色（实例 ``color=`` 精确覆盖）；
    其余角色取 AntD 色板。

    Args:
        base: 基色。
        theme: 显式主题；None 时读取 ``theme_manager.current_theme``。
            resolver / metrics 应显式传入，避免隐含全局读取。
    """
    theme = theme or theme_manager.current_theme
    palette = generate_palette(base.to_hex(), is_dark=theme.is_dark)

    return SemanticVariants(
        base=base,
        bg=palette[1],
        bg_hover=palette[2],
        border=palette[3],
        border_hover=palette[4],
        hover=palette[5],
        active=palette[7],
        text_hover=palette[8],
        text=palette[9],
        text_active=palette[10],
    )


__all__ = [
    "SemanticVariants",
    "type_token",
    "resolve_type_color",
    "resolve_color",
    "make_variants",
]
