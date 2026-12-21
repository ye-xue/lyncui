"""上下文菜单服务（per-window 统一右键菜单入口）

``window.context_menu.show(items, x=..., y=..., on_select=..., on_title_click=...)``：

- 每次打开新建一个 ``ContextMenu``（popover 层），窗口内同一时刻只有一个；
- 以窗口客户区坐标点为锚，边缘自动翻转 / 夹取；
- 外点关闭并消费点击；关闭后延迟销毁，避免在事件派发中卸载组件；
- ``owner`` 默认 Window；页面/局部菜单传声明组件，owner 卸载时级联销毁。
"""

from typing import TYPE_CHECKING, Callable, List, Optional, Sequence

from .base import OverlayService

if TYPE_CHECKING:  # pragma: no cover - 仅类型检查
    from ..core import Component
    from ..navigation.context_menu import ContextMenu
    from ..navigation.menu import MenuItem
    from ..overlay import OverlayHandle


class ContextMenuService(OverlayService):
    """window 级上下文菜单 facade。"""

    default_layer = "popover"

    def __init__(self, window):
        super().__init__(window)
        self._menus: List["ContextMenu"] = []

    def show(
        self,
        items: Sequence["MenuItem"],
        *,
        x: float,
        y: float,
        on_select: Optional[Callable] = None,
        on_title_click: Optional[Callable] = None,
        on_close: Optional[Callable[[], None]] = None,
        owner: Optional["Component"] = None,
        take_focus: bool = True,
    ) -> "OverlayHandle":
        """在窗口坐标 ``(x, y)`` 打开上下文菜单。

        Args:
            items: 菜单项（``MenuItem``，支持 ``children`` 级联子菜单）。
            x / y: 请求点（窗口客户区逻辑像素，通常是 ``event.mouse.x/y``）。
            on_select: 选中回调，接收 info（key / selected_keys / key_path / event）。
            on_title_click: 子菜单标题点击回调（含级联层），接收同 ``Menu`` 的
                info（key / item / key_path / event / domEvent）；只展开不关闭菜单。
            on_close: 菜单关闭回调（外点 / Esc / 选中项 / 新菜单替换均触发一次）。
            owner: 生命周期所有者（默认 Window）；页面内菜单传声明组件。
            take_focus: 是否接管焦点（文本编辑菜单传 False，避免清空选区）。

        Returns:
            ``OverlayHandle``（组件用 ``handle.component``；关闭后自动销毁，勿复用）。
        """
        if self._disposed:
            raise RuntimeError("ContextMenuService is disposed; window is closing or closed")
        from ..navigation.context_menu import ContextMenu

        # 同一窗口只保留一个上下文菜单
        self.close()

        menu = ContextMenu(
            items=items,
            on_select=on_select,
            on_title_click=on_title_click,
            on_close=lambda: self._on_menu_closed(menu, on_close),
            take_focus=take_focus,
        )
        menu.place_at(x, y)
        self._menus.append(menu)
        return self.adopt(
            menu,
            layer=self.default_layer,
            placement=menu.overlay_placement,
            dismiss_on_outside_click=True,
            consume_outside_press=True,
            owner=owner,
        )

    def close(self) -> None:
        """关闭当前上下文菜单（幂等）。"""
        for menu in list(self._menus):
            menu.hide()
        for menu in list(self._menus):
            self.dispose(menu)
            try:
                self._menus.remove(menu)
            except ValueError:
                pass

    def _on_menu_closed(
        self,
        menu: "ContextMenu",
        on_close: Optional[Callable[[], None]] = None,
    ) -> None:
        try:
            self._menus.remove(menu)
        except ValueError:
            pass
        if not self._disposed:
            from ..overlay.component import schedule_overlay_destroy

            schedule_overlay_destroy(self.window, menu)
        if on_close is not None:
            on_close()

    def on_dispose(self) -> None:
        for menu in list(self._menus):
            self.dispose(menu)
        self._menus.clear()


__all__ = ["ContextMenuService"]
