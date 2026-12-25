"""菜单项数据模型与共享绘制辅助（Menu / ContextMenu）。"""

import unicodedata
from typing import TYPE_CHECKING, List, Optional

from ...core import Color, Font, Rect
from ...platform.rendering import IGraphicsContext
from .._glyph_cache import paint_glyph
from ..core import Component

if TYPE_CHECKING:  # pragma: no cover - 仅类型检查
    from ..command import Command

# 级联面板间距 / 菜单栏到弹出面板的间距（antd rc-menu popupOffset = 4）
POPUP_GAP = 4.0
WINDOW_MARGIN = 4.0

#: 非全角字符的估算宽度比例（与 ``core.text_utils.estimate_text_width`` 一致）
_OTHER_CHAR_RATIO = 0.6


def menu_text_width(text: str, font_size: float) -> float:
    """菜单文本宽度估算：东亚全角字符（含全角标点 / emoji）按整字号，其余 0.6em。

    与 ``core.text_utils.estimate_text_width`` 的差异：后者只把 CJK 统一表意文字
    （U+4E00–U+9FFF）当全角，``，。！？：（）`` 等全角标点会被低估 40%，导致弹层
    宽度不足、标签末尾被裁切。菜单宽度直接决定省略号位置，因此按 Unicode
    East Asian Width 判定（W/F 视为全角）。
    """
    if not text:
        return 0.0
    total = 0.0
    for char in text:
        if unicodedata.east_asian_width(char) in ("W", "F"):
            total += font_size
        else:
            total += font_size * _OTHER_CHAR_RATIO
    return total


class MenuItem:
    """菜单项（Menu / ContextMenu 共用数据模型）"""

    def __init__(
        self,
        key: str,
        label: str,
        icon: str = "",
        children: Optional[List["MenuItem"]] = None,
        disabled: bool = False,
        divided: bool = False,
        shortcut: str = "",
        checked: Optional[bool] = None,
        danger: bool = False,
        **extra,
    ):
        self.key = key
        self.label = label
        self.icon = icon
        self.children = children
        self.disabled = disabled
        self.divided = divided
        self.shortcut = shortcut
        self.checked = checked
        self.danger = bool(danger)
        self.extra = extra

    @classmethod
    def from_command(cls, command: "Command") -> "MenuItem":
        """在菜单打开时快照命令的启用态 / 勾选态 / 快捷键。"""
        return cls(
            key=command.key,
            label=command.label,
            icon=command.icon or "",
            disabled=not command.is_enabled(),
            shortcut=command.shortcut,
            checked=command.is_checked(),
            danger=bool(getattr(command, "danger", False)),
        )

    @classmethod
    def from_dict(
        cls,
        data: dict,
        key_field: str = "key",
        label_field: str = "label",
        icon_field: str = "icon",
        children_field: str = "children",
        disabled_field: str = "disabled",
        divided_field: str = "divided",
    ) -> "MenuItem":
        known_fields = {
            key_field,
            label_field,
            icon_field,
            children_field,
            disabled_field,
            divided_field,
            "shortcut",
            "checked",
            "danger",
        }
        extra = {k: v for k, v in data.items() if k not in known_fields}

        children = None
        raw_children = data.get(children_field)
        if raw_children:
            children = [
                cls.from_dict(child, key_field, label_field, icon_field, children_field, disabled_field, divided_field)
                for child in raw_children
            ]

        raw_icon = data.get(icon_field, "")
        if hasattr(raw_icon, "_text") and hasattr(raw_icon, "size"):
            icon = raw_icon
        elif raw_icon:
            icon = str(raw_icon)
        else:
            icon = ""

        return cls(
            key=str(data.get(key_field, "")),
            label=str(data.get(label_field, "")),
            icon=icon,
            children=children,
            disabled=bool(data.get(disabled_field, False)),
            divided=bool(data.get(divided_field, False)),
            shortcut=str(data.get("shortcut", "")),
            checked=data.get("checked"),
            danger=bool(data.get("danger", False)),
            **extra,
        )

    @classmethod
    def from_list(
        cls,
        data_list: list,
        key_field: str = "key",
        label_field: str = "label",
        icon_field: str = "icon",
        children_field: str = "children",
        disabled_field: str = "disabled",
        divided_field: str = "divided",
    ) -> List["MenuItem"]:
        return [
            cls.from_dict(item, key_field, label_field, icon_field, children_field, disabled_field, divided_field)
            for item in data_list
        ]


def is_divider_item(item: MenuItem) -> bool:
    """空标签 + divided 的项表示独立分割线（整行渲染为一根线）。"""
    return item.divided and not item.label and not item.icon and not item.children


def is_danger_item(item: MenuItem) -> bool:
    """危险项判定：显式 ``danger`` 字段优先，兼容旧数据 ``extra["danger"]``。"""
    return bool(item.danger or item.extra.get("danger"))


def ellipsize_text(text: str, font_size: float, max_width: float) -> str:
    """按可用宽度截断文本并追加省略号（antd 菜单项 text-overflow: ellipsis）。

    宽度估算与 ``Menu._label_width`` 同源（``menu_text_width``：东亚全角 /
    其他 0.6em），避免组件内出现第二套测量口径。
    """
    if not text or max_width <= 0:
        return ""
    if menu_text_width(text, font_size) <= max_width:
        return text
    ellipsis = "…"
    ellipsis_w = menu_text_width(ellipsis, font_size)
    if ellipsis_w > max_width:
        return ""
    budget = max_width - ellipsis_w
    # 逐字符收缩：估算宽度单调递增，二分可减少长标签的循环次数
    low, high = 0, len(text)
    while low < high:
        mid = (low + high + 1) // 2
        if menu_text_width(text[:mid], font_size) <= budget:
            low = mid
        else:
            high = mid - 1
    if low <= 0:
        return ellipsis
    return text[:low] + ellipsis


def render_menu_icon(
    context: IGraphicsContext,
    icon,
    x: float,
    y: float,
    w: float,
    h: float,
    font: Font,
    color: Color,
    host: Component,
) -> None:
    """把菜单项图标绘制到 ``(x, y, w, h)`` 槽位（字符串 / 组件图标共用）。"""
    if not icon:
        return
    if isinstance(icon, str):
        context.draw_text(icon, Rect(x, y, w, h), font, color)
    elif hasattr(icon, "_text") and icon._text:
        context.draw_text(icon._text, Rect(x, y, w, h), font, color)
    elif hasattr(icon, "paint") and hasattr(icon, "layout"):
        # 组件形态图标（Icon / Svg 组件实例，如 ui.display.icons 库）：
        # 取槽位内最大正方形居中布局后绘制；颜色跟随菜单项状态。
        icon_size = min(w, h)
        paint_glyph(
            context,
            host,
            icon,
            x + (w - icon_size) / 2,
            y + (h - icon_size) / 2,
            icon_size,
            color=color,
        )


__all__ = [
    "MenuItem",
    "POPUP_GAP",
    "WINDOW_MARGIN",
    "ellipsize_text",
    "is_danger_item",
    "is_divider_item",
    "menu_text_width",
    "render_menu_icon",
]
