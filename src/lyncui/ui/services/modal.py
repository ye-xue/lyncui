"""ModalMask 服务（裸遮罩命令式入口）

``window.modal_mask`` 是 per-window 的裸模态 facade：

- ``show(child=...)``：每次新建 ``ModalMask``（modal 层）并返回 ``OverlayHandle``；
- 内容完全由 ``child`` 决定，无对话框外壳（标题栏/按钮）；
- 关闭后延迟自动销毁（``COMMAND_DESTROY_DELAY_MS``），覆盖退出动画；
- ``owner`` 默认 Window；页面级浮层传 ``owner=page``，页面卸载即销毁。
"""

from typing import TYPE_CHECKING, Callable, List, Optional

from ...core.logger import logger
from .._color import ColorLike
from .base import OverlayService

if TYPE_CHECKING:  # pragma: no cover
    from ..core import Component
    from ..feedback.modal import ModalMask
    from ..overlay import OverlayHandle


class ModalMaskService(OverlayService):
    """window 级裸遮罩服务。"""

    default_layer = "modal"

    def __init__(self, window):
        super().__init__(window)
        self._masks: List["ModalMask"] = []

    def show(
        self,
        child: Optional["Component"] = None,
        *,
        mask_closable: bool = False,
        mask_color: Optional[ColorLike] = None,
        mask_opacity: Optional[float] = None,
        after_open_change: Optional[Callable] = None,
        owner=None,
        **kwargs,
    ) -> "OverlayHandle":
        """显示裸模态遮罩（无对话框外壳，内容由 ``child`` 决定）。

        Args:
            child: 模态内容组件（居中显示）
            mask_closable: 点击遮罩是否关闭
            mask_color: 遮罩颜色（None 时使用主题 bg_mask）
            mask_opacity: 遮罩透明度覆盖（None 使用主题 bg_mask 自带 alpha）
            after_open_change: 开合动画完成回调
            owner: 生命周期所有者（默认 Window）
            **kwargs: 其余 Modal 构造参数（``on_mask_click`` 等）

        Returns:
            ``OverlayHandle``（组件用 ``handle.component``；关闭后自动销毁，勿复用）。
        """
        if self._disposed:
            raise RuntimeError("ModalMaskService is disposed; window is closing or closed")
        from ..feedback.modal import ModalMask
        from ..overlay.component import schedule_overlay_destroy

        service = self

        def _wrapped_after_open_change(is_open: bool) -> None:
            if is_open:
                return
            # 先清账本 / 排期销毁，再回调用户（回调异常不留僵尸条目）
            service._forget(mask)
            schedule_overlay_destroy(self.window, mask)
            if after_open_change is not None:
                try:
                    after_open_change(False)
                except Exception:
                    logger.exception("ModalMaskService.after_open_change 回调异常")

        mask = ModalMask(
            child=child,
            mask_closable=mask_closable,
            mask_color=mask_color,
            mask_opacity=mask_opacity,
            after_open_change=_wrapped_after_open_change,
            **kwargs,
        )
        self._masks.append(mask)
        return self.adopt(mask, layer=self.default_layer, owner=owner)

    def _forget(self, modal: "ModalMask") -> None:
        try:
            self._masks.remove(modal)
        except ValueError:
            pass

    def on_dispose(self) -> None:
        for mask in list(self._masks):
            self.dispose(mask)
        self._masks.clear()


__all__ = ["ModalMaskService"]
