"""文本组件共享右键菜单构造器（Text / Input / Console）。

三个组件的选择/剪贴板能力不同，但菜单结构一致：

- 复制 / 全选为公共项；
- 可编辑组件追加剪切 / 粘贴 / 撤销 / 重做；
- 菜单不接管焦点（``take_focus=False``），避免 FOCUS_OUT 清空文本选区。
"""

from dataclasses import dataclass
from typing import Callable, Optional

from .command import Command, CommandSet
from .core import Component


@dataclass(frozen=True)
class TextContextMenuActions:
    """文本组件暴露给右键菜单的命令集合。"""

    copy: Callable[[], None]
    has_selection: Callable[[], bool]
    select_all: Callable[[], None]
    cut: Optional[Callable[[], None]] = None
    paste: Optional[Callable[[], None]] = None
    undo: Optional[Callable[[], None]] = None
    redo: Optional[Callable[[], None]] = None
    can_cut: Optional[Callable[[], bool]] = None
    can_paste: Optional[Callable[[], bool]] = None

    def to_command_set(self) -> CommandSet:
        """构建文本菜单命令集（启用态在菜单打开时求值）。"""

        def _noop() -> None:
            return None

        commands = []
        if self.cut is not None:
            commands.append(
                Command(
                    "cut",
                    "剪切",
                    self.cut,
                    shortcut="Ctrl+X",
                    enabled=lambda: bool(self.has_selection())
                    and (self.can_cut is None or bool(self.can_cut())),
                )
            )
        commands.append(
            Command(
                "copy",
                "复制",
                self.copy,
                shortcut="Ctrl+C",
                enabled=lambda: bool(self.has_selection()),
            )
        )
        if self.paste is not None:
            commands.append(
                Command(
                    "paste",
                    "粘贴",
                    self.paste,
                    shortcut="Ctrl+V",
                    enabled=lambda: self.can_paste is None or bool(self.can_paste()),
                )
            )
        commands.append(Command("select_all", "全选", self.select_all, shortcut="Ctrl+A"))
        if self.undo is not None or self.redo is not None:
            commands.append(
                Command(
                    "undo",
                    "撤销",
                    self.undo or _noop,
                    shortcut="Ctrl+Z",
                    enabled=self.undo is not None,
                )
            )
            commands.append(
                Command(
                    "redo",
                    "重做",
                    self.redo or _noop,
                    shortcut="Ctrl+Y",
                    enabled=self.redo is not None,
                )
            )
        return CommandSet(commands)


def show_text_context_menu(
    owner: Component,
    x: float,
    y: float,
    actions: TextContextMenuActions,
) -> None:
    """在窗口坐标 ``(x, y)`` 打开文本编辑右键菜单。"""
    window = owner.get_root_window()
    if window is None:
        return

    from .navigation.menu import MenuItem

    commands = actions.to_command_set()
    items = []
    for key in ("cut", "copy", "paste"):
        command = commands.get(key)
        if command is not None:
            items.append(MenuItem.from_command(command))
    items.append(MenuItem("", "", divided=True))
    command = commands.get("select_all")
    if command is not None:
        items.append(MenuItem.from_command(command))
    if "undo" in commands or "redo" in commands:
        items.append(MenuItem("", "", divided=True))
        for key in ("undo", "redo"):
            command = commands.get(key)
            if command is not None:
                items.append(MenuItem.from_command(command))

    def _on_select(info) -> None:
        commands.execute(info["key"])

    window.context_menu.show(
        items,
        x=float(x),
        y=float(y),
        on_select=_on_select,
        owner=owner,
        take_focus=False,
    )


__all__ = ["TextContextMenuActions", "show_text_context_menu"]
