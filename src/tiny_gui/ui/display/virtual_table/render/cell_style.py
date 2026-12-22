"""``TableColumn.cell_style`` 回调返回值的解析与容错。

支持的样式键（均为可选，``None`` 视为未设置）：

- ``color`` / ``bg_color`` / ``border_color``：颜色，接受 ``Color``、颜色字面量或
  主题 Color token 名（如 ``"primary"`` / ``"warning_bg"``），绘制期经
  :func:`resolve_style_color` 解析，跟随主题切换；
- ``font_size``：正数字号（取整）；
- ``font_weight``：正数字重（取整，如 400 / 700）；
- ``italic`` / ``underline`` / ``strikeout``：布尔字形开关；
- ``align``：单元格级对齐覆盖（``TableColumnAlign`` 或等价字符串）；
- ``border_width`` / ``border_radius``：非负边框宽度 / 圆角半径（逻辑像素）。

未知键忽略；非法值只告警并忽略该键，不中断整帧绘制（与既有 ``color`` 容错一致）。
"""

import math
from dataclasses import dataclass
from typing import Any, Dict, Optional

from .....core import Color
from .....core.logger import logger
from ...._color import resolve_style_color
from ....core import Component
from ....enums import TableColumnAlign


@dataclass(frozen=True)
class CellStyle:
    """解析后的单元格 raw style；``None`` 字段表示未覆盖，沿用列 / 表格默认。"""

    color: Optional[Color] = None
    bg_color: Optional[Color] = None
    font_size: Optional[int] = None
    font_weight: Optional[int] = None
    italic: Optional[bool] = None
    underline: Optional[bool] = None
    strikeout: Optional[bool] = None
    align: Optional[TableColumnAlign] = None
    border_color: Optional[Color] = None
    border_width: Optional[float] = None
    border_radius: Optional[float] = None


#: 无样式覆盖时的共享哨兵（frozen dataclass，可安全复用）
EMPTY_CELL_STYLE = CellStyle()


def _warn_invalid(row_idx: int, col_key: Any, key: str, value: Any, expected: str) -> None:
    logger.warning(
        "cell_style 样式值无效（row=%s, col=%s, key=%s）：需要 %s，收到 %r",
        row_idx,
        col_key,
        key,
        expected,
        value,
    )


def _parse_color(raw: Dict[str, Any], key: str, row_idx: int, col_key: Any) -> Optional[Color]:
    value = raw.get(key)
    if value is None:
        return None
    try:
        return resolve_style_color(value)
    except ValueError as exc:
        logger.warning("cell_style 颜色无效（row=%s, col=%s, key=%s）：%s", row_idx, col_key, key, exc)
        return None


def _parse_positive_int(raw: Dict[str, Any], key: str, row_idx: int, col_key: Any) -> Optional[int]:
    value = raw.get(key)
    if value is None:
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        or float(value) <= 0
    ):
        _warn_invalid(row_idx, col_key, key, value, "正数")
        return None
    return int(round(float(value)))


def _parse_non_negative(raw: Dict[str, Any], key: str, row_idx: int, col_key: Any) -> Optional[float]:
    value = raw.get(key)
    if value is None:
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        or float(value) < 0
    ):
        _warn_invalid(row_idx, col_key, key, value, "非负数")
        return None
    return float(value)


def _parse_bool(raw: Dict[str, Any], key: str, row_idx: int, col_key: Any) -> Optional[bool]:
    value = raw.get(key)
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    _warn_invalid(row_idx, col_key, key, value, "bool")
    return None


def _parse_align(raw: Dict[str, Any], row_idx: int, col_key: Any) -> Optional[TableColumnAlign]:
    value = raw.get("align")
    if value is None:
        return None
    try:
        return Component.convert_enum(value, TableColumnAlign)
    except (ValueError, TypeError):
        _warn_invalid(row_idx, col_key, "align", value, "TableColumnAlign / left|center|right")
        return None


def parse_cell_style(raw: Any, *, row_idx: int, col_key: Any) -> CellStyle:
    """把 ``cell_style`` 回调返回值解析为 :class:`CellStyle`（容错见模块 docstring）。"""
    if not isinstance(raw, dict) or not raw:
        return EMPTY_CELL_STYLE
    return CellStyle(
        color=_parse_color(raw, "color", row_idx, col_key),
        bg_color=_parse_color(raw, "bg_color", row_idx, col_key),
        font_size=_parse_positive_int(raw, "font_size", row_idx, col_key),
        font_weight=_parse_positive_int(raw, "font_weight", row_idx, col_key),
        italic=_parse_bool(raw, "italic", row_idx, col_key),
        underline=_parse_bool(raw, "underline", row_idx, col_key),
        strikeout=_parse_bool(raw, "strikeout", row_idx, col_key),
        align=_parse_align(raw, row_idx, col_key),
        border_color=_parse_color(raw, "border_color", row_idx, col_key),
        border_width=_parse_non_negative(raw, "border_width", row_idx, col_key),
        border_radius=_parse_non_negative(raw, "border_radius", row_idx, col_key),
    )


__all__ = ["CellStyle", "EMPTY_CELL_STYLE", "parse_cell_style"]
