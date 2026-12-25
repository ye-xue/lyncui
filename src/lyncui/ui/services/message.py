"""Message 服务（O3.2 / C1b）

``window.message`` 是 per-window facade：

- 服务持有 id 计数、``max_count`` / ``duration`` / ``default_closable`` 配置
  与自动关闭定时器；``duration`` 单位为**秒**，``0`` 表示不自动关闭；
- ``open(...)`` 打开消息并返回 id；``destroy(id/Item)`` 删除指定条目、
  ``destroy()`` 清空全部；
- ``on_close`` 在条目真正移除后回调一次；
- ``Message`` 视图只负责条目渲染、布局与进出场动画
  （``append_item`` / ``remove_item`` / ``clear``）。
"""

from typing import TYPE_CHECKING, Any, Callable, List, Optional, Union, cast

from ..enums import MessageType
from .base import OverlayService

if TYPE_CHECKING:  # pragma: no cover
    from ..feedback._items import MessageItem
    from ..feedback.message import Message


class MessageService(OverlayService["Message"]):
    """全局消息服务（window 级，跨页面）。"""

    default_layer = "message"

    def __init__(self, window):
        super().__init__(window)
        self._view: Optional["Message"] = None
        self._active: List["MessageItem"] = []
        self._message_id_counter = 0

        # 服务级配置（duration 单位为秒；默认 3 秒，0 = 不自动关闭）
        self.max_count: Optional[int] = None
        self.duration = 3.0
        self.default_closable = False
        self._pause_on_hover = True

    @property
    def pause_on_hover(self) -> bool:
        return self._pause_on_hover

    @pause_on_hover.setter
    def pause_on_hover(self, value: bool) -> None:
        if self._pause_on_hover == value:
            return
        self._pause_on_hover = value
        view = self._view
        if view is not None and view.hovered_item is not None:
            self._on_item_hover_changed(view.hovered_item, True)

    def _on_item_hover_changed(self, item: "MessageItem", hovered: bool) -> None:
        if self._view is None or item not in self._view.items:
            self._stop_timer(item)
            item.remaining_ms = None
        elif hovered and self.pause_on_hover:
            self._pause_timer(item)
        else:
            self._resume_timer(item)

    def _start_timer(self, item, delay_ms: int) -> None:
        if self.pause_on_hover and self._view is not None and self._view.hovered_item is item:
            item.remaining_ms = delay_ms
        else:
            super()._start_timer(item, delay_ms)

    # ==================== 视图 ====================

    @property
    def view(self) -> "Message":
        """消息视图组件（懒创建并采用到 ``"message"`` 层）。"""
        return self._ensure_view()

    def _create_view(self) -> "Message":
        from ..feedback.message import Message

        view = Message()
        view.on_item_removed = self._on_item_removed
        view.on_item_hover_changed = self._on_item_hover_changed
        return view

    # ==================== 消息 API ====================

    def open(
        self,
        content: str,
        type: Union[MessageType, str] = MessageType.INFO,
        duration: Optional[float] = None,
        closable: Optional[bool] = None,
        on_close: Optional[Callable[[], None]] = None,
        key: Optional[str] = None,
    ) -> int:
        """打开一条消息，返回消息 id。

        ``duration`` 单位为秒；``None`` 使用服务配置，``0`` 表示不自动关闭。
        ``on_close`` 在消息真正移除（退出动画结束 / 等待队列条目被移除）时回调一次。
        ``key`` 非空且命中活动条目时原地更新（loading → success / error），
        返回原 id 并重置自动关闭计时。
        """
        from ..feedback._items import MessageItem

        self._ensure_view()
        existing = self._find_by_key(key) if key is not None else None
        if existing is not None:
            self._update_item(existing, content, type, duration, closable)
            return existing.id or 0

        self._message_id_counter += 1
        item = MessageItem(
            content,
            type=type,
            duration=duration if duration is not None else self.duration,
            closable=closable if closable is not None else self.default_closable,
            on_close=on_close,
            id=self._message_id_counter,
            key=key,
        )

        limit = self.max_count
        if limit is not None and limit > 0:
            while len(self._active) >= limit:
                oldest = self._active.pop(0)
                self._stop_timer(oldest)
                self.view.close_item(oldest)
        self._activate(item)
        return self._message_id_counter

    def success(
        self,
        content: str,
        duration: Optional[float] = None,
        closable: Optional[bool] = None,
        on_close: Optional[Callable[[], None]] = None,
        key: Optional[str] = None,
    ) -> int:
        return self.open(
            content, type=MessageType.SUCCESS, duration=duration, closable=closable, on_close=on_close, key=key
        )

    def warning(
        self,
        content: str,
        duration: Optional[float] = None,
        closable: Optional[bool] = None,
        on_close: Optional[Callable[[], None]] = None,
        key: Optional[str] = None,
    ) -> int:
        return self.open(
            content, type=MessageType.WARNING, duration=duration, closable=closable, on_close=on_close, key=key
        )

    def error(
        self,
        content: str,
        duration: Optional[float] = None,
        closable: Optional[bool] = None,
        on_close: Optional[Callable[[], None]] = None,
        key: Optional[str] = None,
    ) -> int:
        return self.open(
            content, type=MessageType.ERROR, duration=duration, closable=closable, on_close=on_close, key=key
        )

    def info(
        self,
        content: str,
        duration: Optional[float] = None,
        closable: Optional[bool] = None,
        on_close: Optional[Callable[[], None]] = None,
        key: Optional[str] = None,
    ) -> int:
        return self.open(
            content, type=MessageType.INFO, duration=duration, closable=closable, on_close=on_close, key=key
        )

    def loading(
        self,
        content: str,
        duration: Optional[float] = 0.0,
        closable: Optional[bool] = None,
        on_close: Optional[Callable[[], None]] = None,
        key: Optional[str] = None,
    ) -> int:
        """加载中消息（默认不自动关闭）；配合 ``key`` 原地更新为 success / error。"""
        return self.open(
            content, type=MessageType.LOADING, duration=duration, closable=closable, on_close=on_close, key=key
        )

    def destroy(self, target: Optional[Union[int, "MessageItem"]] = None) -> bool:
        """删除指定条目（id/Item）；无参数清空全部。返回是否命中。"""
        if target is None:
            had_any = bool(self._active)
            for item in list(self._active):
                self._close_item(item)
            return had_any

        target_item = self._find_message(target)
        if target_item is None:
            return False
        self._close_item(target_item)
        return True

    # ==================== 只读查询（测试/调试） ====================

    @property
    def active_messages(self) -> List["MessageItem"]:
        return list(self._active)

    # ==================== 内部策略 ====================

    def _find_message(self, target: Union[int, "MessageItem"]) -> Optional["MessageItem"]:
        items = list(self._active)
        if isinstance(target, int):
            for item in items:
                if item.id == target:
                    return item
            return None
        for item in items:
            if item is target:
                return item
        return None

    def _find_by_key(self, key: str) -> "Optional[MessageItem]":
        for item in self._active:
            if item.key == key and not item.closing:
                return item
        return None

    def _update_item(
        self,
        item: "MessageItem",
        content: str,
        type: Union[MessageType, str],
        duration: Optional[float],
        closable: Optional[bool],
    ) -> None:
        """key 命中：原地更新内容/类型/时长并重置自动关闭计时。"""
        self._stop_timer(item)
        item.remaining_ms = None
        item.content = content
        item.type = cast(Any, type)
        item.closable = item.closable if closable is None else bool(closable)
        item.duration = duration if duration is not None else self.duration
        view = self._view
        if view is not None:
            view.update_item(item)
        if item.duration > 0:
            self._start_timer(item, int(item.duration * 1000))

    def _activate(self, item: "MessageItem") -> None:
        self._active.append(item)
        self._ensure_view().append_item(item)
        if item.duration > 0:
            self._start_timer(item, int(item.duration * 1000))

    def _on_item_removed(self, item: "MessageItem") -> None:
        """视图在退出动画结束后回调：移除服务侧账本。"""
        if item in self._active:
            self._active.remove(item)

    def _close_item(self, item: "MessageItem") -> None:
        if item not in self._active:
            return
        self._stop_timer(item)
        if self._view is not None:
            self._view.close_item(item)
        else:
            self._active.remove(item)
            item.notify_close()

    # ==================== 生命周期 ====================

    def on_dispose(self) -> None:
        for item in list(self._active):
            self._stop_timer(item)
        self._active.clear()

        view = self._view
        if view is None:
            return
        view.on_item_removed = None
        view.on_item_hover_changed = None
        self.dispose(view)
        self._view = None


__all__ = ["MessageService"]
