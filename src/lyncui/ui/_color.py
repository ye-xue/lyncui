"""颜色参数统一解析（ColorLike）。

P0 契约（AGENTS §6 / README 主题系统）：

- 组件颜色参数一律接受 ``Color`` 或颜色字面量
  （``"#RGB"`` / ``"#RRGGBB"`` / ``"#RRGGBBAA"`` / ``"rgb(...)"`` /
  ``"rgba(...)"`` / RGB(A) 元组 / 列表）；
- 赋值时统一转成 ``Color``，非法输入立即抛 ``ValueError``（错误信息带可用格式），
  不再把原始字符串留到绘制期才在 ``color.r`` 处崩溃；
- ``effective_xxx`` 因此可以声明并始终返回 ``Color``。

本模块只做“输入归一化”，不涉及语义色解析（语义色见 ``_semantic_colors``）。
但 raw style 字典（``TableColumn.cell_style`` / ``row_classes`` /
``RowSeriesNumber.style`` / Descriptions 的 ``label_style``）允许**语义色名**：
这类入口在绘制期解析，通过 :func:`resolve_style_color` 把颜色字面量或主题
token 名（``"primary"`` / ``"text_secondary"`` / ``"border"`` …）统一成
``Color``，跟随主题切换。
"""

from typing import Any, List, Optional, Sequence, Tuple, Union, cast

from ..core import Color
from ..theme import theme_manager

#: 组件颜色参数可接受的输入（``None`` 由调用方按“未设置”处理）
ColorLike = Union[Color, str, Tuple[Any, ...], List[Any]]

_ERROR_HINT = "Color / '#RGB' / '#RRGGBB' / '#RRGGBBAA' / 'rgb(...)' / 'rgba(...)' / RGB(A) 元组"

#: raw style 语义色名的示例（错误信息提示；实际接受任意 Color 类型的主题 token 名）。
_STYLE_TOKEN_EXAMPLES = (
    "primary / success / warning / error / info / text / text_secondary / "
    "text_tertiary / border / border_secondary / bg_container / fill_tertiary"
)


def is_color_literal(value: str) -> bool:
    """判断字符串是否是颜色字面量（``#...`` / ``rgb(...)`` / ``rgba(...)``）。

    用于同时接受语义色名（``"primary"``）与颜色字面量的组件：先区分字面量，
    再走 ``Color.from_hex``，其余字符串继续按语义枚举解析。
    """
    text = value.strip().lower()
    return text.startswith("#") or text.startswith("rgb(") or text.startswith("rgba(")


def coerce_color(value: Optional[ColorLike]) -> Optional[Color]:
    """把颜色字面量归一化为 ``Color``；``None`` 原样返回。

    Args:
        value: ``Color``、十六进制 / CSS rgb 字符串、RGB(A) 元组或列表。

    Raises:
        ValueError: 输入不是受支持的颜色格式。
    """
    if value is None:
        return None
    if isinstance(value, Color):
        return value
    try:
        return Color.from_hex(cast(Any, value))
    except (TypeError, ValueError, IndexError, AttributeError) as exc:
        raise ValueError(
            f"颜色必须是 {_ERROR_HINT}，收到 {type(value).__name__}: {value!r}"
        ) from exc


def coerce_color_list(values: Optional[Sequence[ColorLike]]) -> Optional[List[Color]]:
    """把颜色列表逐项归一化为 ``List[Color]``；``None`` 原样返回。"""
    if values is None:
        return None
    if isinstance(values, (str, bytes)):
        raise ValueError(f"颜色列表必须是可迭代的颜色集合，收到 {type(values).__name__}: {values!r}")
    return [cast(Color, coerce_color(item)) for item in values]


def resolve_style_color(value: Optional[ColorLike], *, default: Optional[Color] = None) -> Optional[Color]:
    """raw style 颜色：字面量 / 语义 token 名 → ``Color``（绘制期解析，跟随主题）。

    raw style 字典（``cell_style`` / ``row_classes`` / ``RowSeriesNumber.style`` /
    Descriptions style）与组件 ``color=`` 参数不同：它们在**绘制期**求值，
    因此允许写主题 token 名（``"primary"`` / ``"text_secondary"`` / ``"border"`` …），
    主题切换后自动跟随。

    Args:
        value: ``None``（返回 ``default``）、``Color``、颜色字面量字符串、
            主题上任意 ``Color`` 类型的 Alias token 名，或 RGB(A) 元组 / 列表。
        default: ``None`` 时的兜底颜色。

    Raises:
        ValueError: 未知 token 名 / 非法颜色格式（错误信息列出可用写法）。
    """
    if value is None:
        return default
    if isinstance(value, Color):
        return value
    if isinstance(value, str) and not is_color_literal(value):
        token = value.strip()
        candidate = getattr(theme_manager.current_theme, token, None)
        if isinstance(candidate, Color):
            return candidate
        raise ValueError(
            f"未知颜色 token {value!r}；raw style 颜色接受颜色字面量 / Color / "
            f"主题 token 名（示例：{_STYLE_TOKEN_EXAMPLES}）"
        )
    return coerce_color(value)


__all__ = [
    "ColorLike",
    "coerce_color",
    "coerce_color_list",
    "is_color_literal",
    "resolve_style_color",
]
