"""Fullscreen 服务（全屏命令式入口）

``window.fullscreen`` 是 per-window 的全屏 facade：

- ``enter(child=...)``：首次创建 ``Fullscreen`` 并采用到 ``fullscreen`` 层
  （同时驱动窗口进入全屏）；后续调用复用同一实例，可替换 ``child``；
- ``exit()``：退出全屏但保留实例与层，可再次 ``enter()``；
- ``toggle()`` / ``is_active``：翻转 / 查询当前状态。
"""

from typing import TYPE_CHECKING, Callable, Optional

from .._color import ColorLike
from .base import OverlayService

if TYPE_CHECKING:  # pragma: no cover
    from ..core import Component
    from ..feedback.fullscreen import Fullscreen


class FullscreenService(OverlayService):
    """window 级全屏服务（单实例复用，child 可替换）。"""

    default_layer = "fullscreen"

    @property
    def is_active(self) -> bool:
        """当前是否处于全屏状态。"""
        return self._view is not None and self._view.active

    def enter(
        self,
        child: Optional["Component"] = None,
        *,
        on_exit: Optional[Callable] = None,
        close_on_esc: bool = True,
        background_color: Optional[ColorLike] = None,
        owner=None,
    ) -> "Fullscreen":
        """进入全屏（首次创建实例，之后复用并可按需替换 ``child``）。

        构造参数（``on_exit`` / ``close_on_esc`` / ``background_color``）只在
        首次创建时生效；后续调用仅替换 ``child`` 并重新激活。

        Args:
            child: 全屏内容组件（首次创建 / 替换子树）
            on_exit: 退出全屏回调
            close_on_esc: 是否支持 ESC 退出
            background_color: 全屏背景色（None 使用主题 bg_layout）
            owner: 生命周期所有者（默认 Window）

        Returns:
            ``Fullscreen`` 组件实例（单实例复用）。
        """
        if self._disposed:
            raise RuntimeError("FullscreenService is disposed; window is closing or closed")
        from ..feedback.fullscreen import Fullscreen

        view: Optional["Fullscreen"] = self._view
        if view is not None and (
            getattr(view, "_overlay_disposed", False) or not self._view_is_alive(view)
        ):
            # owner 卸载级联销毁 / 宿主终态清理后，服务需重新创建实例
            self._view = None
            view = None
        if view is None:
            view = Fullscreen(
                child=child,
                on_exit=on_exit,
                close_on_esc=close_on_esc,
                background_color=background_color,
            )
            self._view = view
            self.adopt(view, layer=self.default_layer, owner=owner)
            self._host().move_to_front(view)
            return view

        if child is not None and child is not view.child:
            # 走 child property：旧子树卸载、新子树挂载
            view.child = child
        view.enter()
        # 复用再次激活也必须置顶：否则会被之后显示的浮层盖住
        self._host().move_to_front(view)
        return view

    def exit(self) -> None:
        """退出全屏（保留实例与层，可再次 ``enter()``）。"""
        if self._view is not None:
            self._view.exit()

    def toggle(self) -> None:
        """翻转全屏状态（尚未 enter 过时无效果）。"""
        if self._view is not None:
            self._view.toggle()

    def on_dispose(self) -> None:
        view: Optional["Fullscreen"] = self._view
        self._view = None
        if view is not None:
            self.dispose(view)


__all__ = ["FullscreenService"]
