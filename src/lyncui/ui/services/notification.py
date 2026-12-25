"""Notification 服务（O3.2 / C1c）

``window.notification`` 是 per-window facade：

- 服务持有 ``max_count`` 策略与自动关闭定时器；
- ``Notification`` 视图只负责条目渲染、hover/关闭按钮命中与布局绘制，
  ``add_item`` / ``remove_item`` 是低层视图操作。
"""

from typing import TYPE_CHECKING, List, Optional, Union

from ..enums import NotificationType
from .base import OverlayService

if TYPE_CHECKING:  # pragma: no cover
    from ..feedback.notification import Notification, NotificationItem


class NotificationService(OverlayService["Notification"]):
    """全局通知服务（window 级，跨页面）。"""

    default_layer = "notification"

    def __init__(self, window):
        super().__init__(window)
        self._view: Optional["Notification"] = None

        # 服务级配置：None 或 0 表示不限制（超出时移除最早的通知）
        self.max_count: Optional[int] = None
        self._pause_on_hover = True
        self._hovered = False

    @property
    def pause_on_hover(self) -> bool:
        """悬停整组时暂停自动关闭，离开后继续剩余时长（默认 True）。"""
        return self._pause_on_hover

    @pause_on_hover.setter
    def pause_on_hover(self, value: bool) -> None:
        if self._pause_on_hover == value:
            return
        self._pause_on_hover = value
        self._sync_hover_timers()

    # ==================== 视图 ====================

    @property
    def view(self) -> "Notification":
        """通知视图组件（懒创建并采用到 ``"notification"`` 层）。"""
        return self._ensure_view()

    def _create_view(self) -> "Notification":
        from ..feedback.notification import Notification

        view = Notification()
        view.on_item_removed = self._on_item_removed
        view.on_item_closing = self._on_item_removed
        view.on_hover_changed = self._on_hover_changed
        return view

    # ==================== 通知 API ====================

    def open(
        self,
        title: str = "",
        description: str = "",
        *,
        type: Union[NotificationType, str] = NotificationType.INFO,
        duration: float = 4.5,
        on_close=None,
    ) -> "NotificationItem":
        """打开一条通知（默认 4.5 秒后自动关闭；duration=0 常驻）。

        ``type`` 对齐 antd：仅 ``success`` / ``info`` / ``warning`` / ``error``。
        """
        from ..feedback.notification import NotificationItem

        item = NotificationItem(
            title=title,
            description=description,
            type=type,
            duration=duration,
            on_close=on_close,
        )
        self.add_item(item)
        return item

    def success(
        self,
        title: str,
        description: str = "",
        *,
        duration: float = 4.5,
        on_close=None,
    ) -> "NotificationItem":
        """成功通知（与 ``open`` 共用队列 / 上限 / 自动关闭策略）。"""
        return self.open(
            title=title,
            description=description,
            type=NotificationType.SUCCESS,
            duration=duration,
            on_close=on_close,
        )

    def info(
        self,
        title: str,
        description: str = "",
        *,
        duration: float = 4.5,
        on_close=None,
    ) -> "NotificationItem":
        """信息通知（与 ``open`` 共用队列 / 上限 / 自动关闭策略）。"""
        return self.open(
            title=title,
            description=description,
            type=NotificationType.INFO,
            duration=duration,
            on_close=on_close,
        )

    def warning(
        self,
        title: str,
        description: str = "",
        *,
        duration: float = 4.5,
        on_close=None,
    ) -> "NotificationItem":
        """警告通知（与 ``open`` 共用队列 / 上限 / 自动关闭策略）。"""
        return self.open(
            title=title,
            description=description,
            type=NotificationType.WARNING,
            duration=duration,
            on_close=on_close,
        )

    def error(
        self,
        title: str,
        description: str = "",
        *,
        duration: float = 4.5,
        on_close=None,
    ) -> "NotificationItem":
        """错误通知（与 ``open`` 共用队列 / 上限 / 自动关闭策略）。"""
        return self.open(
            title=title,
            description=description,
            type=NotificationType.ERROR,
            duration=duration,
            on_close=on_close,
        )

    def add_item(self, item: "NotificationItem") -> None:
        view = self.view
        view.add_item(item)
        if item.duration > 0:
            if self.pause_on_hover and self._hovered:
                item.remaining_ms = int(item.duration * 1000)
            else:
                self._start_timer(item, int(item.duration * 1000))
        self._trim_to_limit()

    def destroy(self, item: Optional["NotificationItem"] = None) -> bool:
        """关闭指定条目；无参数清空全部。返回是否命中。"""
        active = self.items
        if item is None:
            for current in active:
                self._close_item(current)
            return bool(active)
        if item in active:
            self._close_item(item)
            return True
        return False

    @property
    def items(self) -> List["NotificationItem"]:
        """活动通知；退出动画中的条目仅保留在 view.items。"""
        return [item for item in self._view.items if not item.closing] if self._view is not None else []

    # ==================== 内部策略 ====================

    def _trim_to_limit(self) -> None:
        limit = self.max_count
        if limit is not None and limit > 0:
            for item in self.items[:-limit]:
                self._close_item(item)

    def _close_item(self, item: "NotificationItem") -> None:
        view = self._view
        if view is not None and not item.closing and item in view.items:
            view.close_item(item)

    def _on_item_removed(self, item: "NotificationItem") -> None:
        """开始关闭/立即移除时停止自动关闭；最终移除时幂等兜底。"""
        self._stop_timer(item)
        item.remaining_ms = None

    def _on_hover_changed(self, hovered: bool) -> None:
        if self._hovered == hovered:
            return
        self._hovered = hovered
        self._sync_hover_timers()

    def _sync_hover_timers(self) -> None:
        for item in self.items:
            if self.pause_on_hover and self._hovered:
                self._pause_timer(item)
            else:
                self._resume_timer(item)

    # ==================== 生命周期 ====================

    def on_dispose(self) -> None:
        view = self._view
        if view is None:
            return
        # 先停掉自动关闭定时器（不触发 on_close 用户回调）
        for item in view.items:
            self._stop_timer(item)
            item.remaining_ms = None
        view.on_item_removed = None
        view.on_item_closing = None
        view.on_hover_changed = None
        self._hovered = False
        self.dispose(view)
        self._view = None


__all__ = ["NotificationService"]
