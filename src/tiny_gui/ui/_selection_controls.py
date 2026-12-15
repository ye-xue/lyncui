"""选中控件（Checkbox / Radio）的统一绘制助手。

Table 行选择 / 数据列、Tree、Cascader、Transfer 都复用这里的几何与配色，
默认读取 Checkbox / Radio 组件 token；组件自有 token 时通过 ``colors`` 传入。
"""

from typing import Mapping, Optional

from ..core import Color, Rect
from ..platform.rendering import IGraphicsContext
from ._metrics import resolve_component_tokens
from .enums import ComponentSize


def resolve_checkbox_colors(
    *,
    checked: bool = False,
    indeterminate: bool = False,
    disabled: bool = False,
) -> dict:
    """Checkbox 组件的三态配色：box bg / border / mark。"""
    tokens = resolve_component_tokens("Checkbox", ComponentSize.MEDIUM)
    if disabled:
        return {
            "bg": tokens["disabled_bg"],
            "border": tokens["disabled_border"],
            "mark": tokens["disabled_mark"],
        }
    if indeterminate:
        return {"bg": tokens["bg"], "border": tokens["border"], "mark": tokens["checked_bg"]}
    if checked:
        return {
            "bg": tokens["checked_bg"],
            "border": tokens["checked_bg"],
            "mark": tokens["check_mark"],
        }
    return {"bg": tokens["bg"], "border": tokens["border"], "mark": tokens["check_mark"]}


def paint_checkbox(
    context: IGraphicsContext,
    x: float,
    y: float,
    size: float,
    *,
    checked: bool = False,
    indeterminate: bool = False,
    disabled: bool = False,
    colors: Optional[Mapping[str, Color]] = None,
    radius: Optional[float] = None,
    border_width: Optional[float] = None,
    mark_width: float = 2.0,
) -> None:
    """绘制 Checkbox 方框与标记（选中对勾 / 半选居中主色方块）。

    ``indeterminate`` 对齐 antd Checkbox v6：未选外观（bg_container + border）
    叠加居中主色实心方块；自定义 / 覆盖色通过 ``colors`` 传入。
    """
    tokens = resolve_component_tokens("Checkbox", ComponentSize.MEDIUM)
    palette = (
        colors
        if colors is not None
        else resolve_checkbox_colors(
            checked=checked, indeterminate=indeterminate, disabled=disabled
        )
    )
    box_radius = float(tokens["border_radius"]) if radius is None else float(radius)
    box_border_width = (
        float(tokens["border_width"]) if border_width is None else float(border_width)
    )
    context.draw_rectangle(
        Rect(x, y, size, size),
        fill_color=palette["bg"],
        border_color=palette["border"],
        border_width=box_border_width,
        radius=box_radius,
    )
    cx = x + size / 2.0
    cy = y + size / 2.0
    if indeterminate:
        side = max(2.0, size / 2.0)
        context.draw_rectangle(
            Rect(cx - side / 2.0, cy - side / 2.0, side, side),
            fill_color=palette["mark"],
            border_color=None,
            border_width=0,
            radius=0,
        )
    elif checked:
        s = size * 0.25
        context.draw_line(cx - s, cy, cx - s * 0.3, cy + s * 0.8, palette["mark"], mark_width)
        context.draw_line(cx - s * 0.3, cy + s * 0.8, cx + s, cy - s * 0.7, palette["mark"], mark_width)


def resolve_radio_colors(*, checked: bool = False, disabled: bool = False) -> dict:
    """Radio 组件的配色：外圆 bg / border / 内点 dot。"""
    tokens = resolve_component_tokens("Radio", ComponentSize.MEDIUM)
    if disabled:
        return {
            "bg": tokens["disabled_bg"],
            "border": tokens["disabled_border"],
            "dot": tokens["disabled_dot"],
        }
    if checked:
        return {
            "bg": tokens["checked_bg"],
            "border": tokens["checked_bg"],
            "dot": tokens["dot"],
        }
    return {"bg": tokens["bg"], "border": tokens["border"], "dot": tokens["dot"]}


def paint_radio(
    context: IGraphicsContext,
    x: float,
    y: float,
    size: float,
    *,
    checked: bool = False,
    disabled: bool = False,
    colors: Optional[Mapping[str, Color]] = None,
) -> None:
    """绘制 Radio 外圆与选中内点（对齐 Radio 组件 v6：主色实心 + 白点）。"""
    tokens = resolve_component_tokens("Radio", ComponentSize.MEDIUM)
    palette = (
        colors
        if colors is not None
        else resolve_radio_colors(checked=checked, disabled=disabled)
    )
    border_width = float(tokens["border_width"])
    context.draw_rectangle(
        Rect(x, y, size, size),
        fill_color=palette["bg"],
        border_color=palette["border"],
        border_width=border_width,
        radius=size / 2.0,
    )
    if checked:
        inner = max(2.0, size - (4.0 + border_width) * 2.0)
        cx = x + size / 2.0
        cy = y + size / 2.0
        context.draw_rectangle(
            Rect(cx - inner / 2.0, cy - inner / 2.0, inner, inner),
            fill_color=palette["dot"],
            border_color=None,
            border_width=0,
            radius=inner / 2.0,
        )


__all__ = [
    "paint_checkbox",
    "paint_radio",
    "resolve_checkbox_colors",
    "resolve_radio_colors",
]
