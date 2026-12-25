"""Drawer 服务（抽屉命令式入口）

``window.drawer`` 是 per-window 的抽屉 facade：

- ``open(child=...)``：每次新建 ``Drawer`` 并采用到 ``modal`` 层，返回
  ``OverlayHandle``；关闭后延迟自动销毁；
- 使用 ``modal`` 层（barrier + focus trap 预设）：遮罩点击默认关闭，
  ``mask_closable=False`` 时点击外部被消费而非穿透；
- 声明式 ``Drawer(...).show()` 用法不受影响（``Drawer.default_layer`` 仍为 None）。
"""

from typing import TYPE_CHECKING, Callable, List, Optional, Union

from ...core.logger import logger
from ..enums import DrawerPlacement
from .base import OverlayService

if TYPE_CHECKING:  # pragma: no cover
    from ..core import Component
    from ..feedback.drawer import Drawer
    from ..overlay import OverlayHandle


class DrawerService(OverlayService):
    """window 级抽屉服务（命令式打开 + 关闭后自动销毁）。"""

    default_layer = "modal"

    def __init__(self, window):
        super().__init__(window)
        self._drawers: List["Drawer"] = []

    def open(
        self,
        child: Optional["Component"] = None,
        *,
        title: str = "",
        placement: Union[DrawerPlacement, str] = DrawerPlacement.RIGHT,
        mask: bool = True,
        mask_closable: bool = True,
        size: Union[int, float, str] = "default",
        closable: bool = True,
        extra: Optional["Component"] = None,
        footer: Optional["Component"] = None,
        after_open_change: Optional[Callable] = None,
        owner=None,
        **kwargs,
    ) -> "OverlayHandle":
        """打开抽屉（每次调用新建实例，关闭后延迟自动销毁）。

        Args:
            child: 抽屉内容组件
            title: 标题文字
            placement: 滑出方向（left/right/top/bottom）
            mask: 是否显示遮罩
            mask_closable: 点击遮罩是否关闭
            size: 面板尺寸（default / large / 像素值）
            closable: 是否显示关闭按钮
            extra: 头部右上角附加内容
            footer: 底部页脚内容
            after_open_change: 开合动画完成回调
            owner: 生命周期所有者（默认 Window）
            **kwargs: 其余 Drawer 构造参数（``keyboard`` 等）

        Returns:
            ``OverlayHandle``（组件用 ``handle.component``；关闭后自动销毁，勿复用）。
        """
        if self._disposed:
            raise RuntimeError("DrawerService is disposed; window is closing or closed")
        from ..feedback.drawer import Drawer
        from ..overlay.component import schedule_overlay_destroy

        service = self

        def _wrapped_after_open_change(is_open: bool) -> None:
            if is_open:
                return
            # 先清账本 / 排期销毁，再回调用户（回调异常不留僵尸条目）
            service._forget(drawer)
            schedule_overlay_destroy(self.window, drawer)
            if after_open_change is not None:
                try:
                    after_open_change(False)
                except Exception:
                    logger.exception("DrawerService.after_open_change 回调异常")

        drawer = Drawer(
            title=title,
            child=child,
            placement=placement,
            mask=mask,
            mask_closable=mask_closable,
            size=size,
            closable=closable,
            extra=extra,
            footer=footer,
            after_open_change=_wrapped_after_open_change,
            **kwargs,
        )
        self._drawers.append(drawer)
        return self.adopt(drawer, layer=self.default_layer, owner=owner)

    def _forget(self, drawer: "Drawer") -> None:
        try:
            self._drawers.remove(drawer)
        except ValueError:
            pass

    def on_dispose(self) -> None:
        for drawer in list(self._drawers):
            self.dispose(drawer)
        self._drawers.clear()


__all__ = ["DrawerService"]
