"""
选择器浮层组合与底部操作区

``PickerPanel``：body（日历 / 时间列）+ 可选 footer，按 body 宽度对齐 footer。
``PickerFooter``：antd 风格 footer（顶部 1px 分隔线 + 今天/此刻 链接 + 确定按钮）。
"""

from typing import Callable, Dict, List, Optional, Tuple

from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._component_tokens import surface_colors
from .._metrics import picker_metrics
from ..core import BoxConstraints, Component
from ..display import Button, Text
from ..enums import ComponentSize
from ..layouts import Container, Row


def _footer_metrics() -> Dict[str, int]:
    """footer 几何：footer 无独立 size 档位，按 Picker 组件覆盖读取（面板尺寸由 date_panel 决定）。"""
    return picker_metrics(ComponentSize.MEDIUM, component="Picker")


class _FooterLink(Container):
    """footer 文本链接：主色文字，hover 变主色 hover，手型光标。"""

    def __init__(self, text: str, on_click: Callable, height: float):
        t = theme_manager.current_theme
        self._label = Text(text=text, font_size=t.font_size_base, color=t.primary, selectable=False)
        link_pad_x = _footer_metrics()["footer_link_pad_x"]
        super().__init__(
            child=self._label,
            height=int(height),
            padding=(link_pad_x, 0, link_pad_x, 0),
            alignment="center",
            on_click=on_click,
        )
        self.on(EventType.MOUSE_ENTER, self._handle_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_leave)

    def _handle_enter(self, event):
        t = theme_manager.current_theme
        self._label.color = surface_colors(t, "primary").border_hover
        self.set_cursor(CursorType.HAND)

    def _handle_leave(self, event):
        self._label.color = theme_manager.current_theme.primary
        self.set_cursor(CursorType.ARROW)


class PickerFooter(Component):
    """选择器面板底部操作区（antd ``ant-picker-footer``）。"""

    def __init__(
        self,
        *,
        height: int,
        today_text: Optional[str] = None,
        on_today: Optional[Callable] = None,
        now_text: Optional[str] = None,
        on_now: Optional[Callable] = None,
        ok_text: Optional[str] = None,
        on_ok: Optional[Callable] = None,
        key=None,
    ):
        super().__init__(key=key)
        self._height = height
        t = theme_manager.current_theme
        self._line = Container(height=1, color=t.border_secondary)
        self.add_child(self._line)

        link_text, link_handler = (now_text, on_now) if now_text is not None else (today_text, on_today)
        link = _FooterLink(link_text, link_handler, height - 1) if link_text is not None and link_handler else None
        ok_button = None
        if ok_text is not None and on_ok is not None:
            ok_button = Button(text=ok_text, type="primary", size="small", on_click=on_ok)

        content_height = height - 1
        if link is not None and ok_button is not None:
            row_children: List[Component] = [link, ok_button]
            row = Row(
                children=row_children,
                spacing=0,
                padding=0,
                main_axis_align="space_between",
                cross_axis_align="center",
            )
        elif link is not None:
            row = Row(
                children=[link],
                spacing=0,
                padding=0,
                main_axis_align="center",
                cross_axis_align="center",
            )
        elif ok_button is not None:
            row = Row(
                children=[ok_button],
                spacing=0,
                padding=0,
                main_axis_align="end",
                cross_axis_align="center",
            )
        else:
            row = Row(children=[], spacing=0, padding=0)

        self._content = Container(
            child=row,
            height=content_height,
            # antd footer：左侧链接 padding = footer 内边距（8）+ link 自身 4，右侧按钮 12
            padding=(
                _footer_metrics()["footer_padding_h"],
                0,
                (
                    _footer_metrics()["footer_padding_h"] + _footer_metrics()["footer_link_pad_x"]
                    if ok_button is not None
                    else _footer_metrics()["footer_padding_h"]
                ),
                0,
            ),
        )
        self.add_child(self._content)

    def get_preferred_size(self) -> Tuple[float, float]:
        return (0.0, float(self._height))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        width = constraints.max_width if constraints.max_width != float("inf") else 0.0
        width = max(constraints.min_width, width)
        self.width = width
        self.height = float(self._height)
        self._line.layout(BoxConstraints.tight(width, 1.0))
        self._line.set_bounds_internal(0, 0, width, 1.0)
        self._content.layout(BoxConstraints.tight(width, float(self._height - 1)))
        self._content.set_bounds_internal(0, 1, width, float(self._height - 1))
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        for child in self._children:
            if child.visible:
                child.paint(context)


class PickerPanel(Component):
    """选择器面板内容：body 决定宽度，footer 横向铺满。"""

    def __init__(self, body: Component, footer: Optional[PickerFooter] = None, key=None):
        super().__init__(key=key)
        self._body = body
        self._footer = footer
        self.add_child(body)
        if footer is not None:
            self.add_child(footer)

    @property
    def body(self) -> Component:
        return self._body

    @property
    def footer(self) -> Optional[PickerFooter]:
        return self._footer

    def get_preferred_size(self) -> Tuple[float, float]:
        body_w, body_h = self._body.get_preferred_size()
        footer_h = self._footer.get_preferred_size()[1] if self._footer is not None else 0.0
        return (body_w, body_h + footer_h)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        footer_h = self._footer.get_preferred_size()[1] if self._footer is not None else 0.0
        body_w, body_h = self._body.layout(
            BoxConstraints.loose(constraints.max_width, max(0.0, constraints.max_height - footer_h))
        )
        self._body.set_bounds_internal(0, 0, body_w, body_h)
        total_h = body_h
        if self._footer is not None and self._footer.visible:
            self._footer.layout(BoxConstraints.tight(body_w, footer_h))
            self._footer.set_bounds_internal(0, body_h, body_w, footer_h)
            total_h += footer_h
        self.width, self.height = constraints.constrain(body_w, total_h)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        for child in self._children:
            if child.visible:
                child.paint(context)


__all__ = ["PickerFooter", "PickerPanel"]
