"""Select / Picker 共享的触发器构建与主题监听。"""

from typing import Iterable

from ...core import Color
from ...theme import theme_manager
from ..core import Component
from ..layouts import Container, Expanded, Row, SizedBox


def build_trigger(
    content: Component,
    end_children: Iterable[Component],
    *,
    height: int,
    padding_x: int,
    bg_color: Color,
    border_color: Color,
    border_radius: int,
) -> Container:
    """构建触发器容器：padding_x 前缀 + 伸缩内容 + 尾部内容 + padding_x 后缀。"""
    children = [
        SizedBox(width=padding_x),
        Expanded(child=content),
        *end_children,
        SizedBox(width=padding_x),
    ]
    return Container(
        child=Row(children=children, spacing=0, padding=0),
        height=height,
        color=bg_color,
        border_color=border_color,
        border_width=theme_manager.current_theme.line_width,
        border_radius=border_radius,
    )


class ThemeListenerMixin(Component):
    """挂载期间监听主题切换（子类实现 ``_on_theme_changed``）。"""

    def on_mount(self):
        super().on_mount()
        theme_manager.add_listener(self._on_theme_changed)

    def on_unmount(self):
        theme_manager.remove_listener(self._on_theme_changed)
        super().on_unmount()

    def _on_theme_changed(self, theme_name: str) -> None:
        raise NotImplementedError
