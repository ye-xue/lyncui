"""Message / Notification 条目的统一数据模型（C1a）。

条目只承载状态（类型、时长、定时器 id、动画控制器等），不感知窗口、
服务或渲染策略；策略（队列、上限、自动关闭）由服务层持有。
"""

from enum import Enum
from typing import TYPE_CHECKING, Callable, Dict, Optional, Type, Union

from ..core import Component
from ..enums import MessageType, NotificationType

if TYPE_CHECKING:  # pragma: no cover - 仅类型检查
    from ..display.icon import Icon
    from ._notice_motion import NoticeMotion


class TransientItem:
    """瞬时反馈条目公共状态（Message / Notification 共享）。"""

    #: 条目状态枚举：子类按领域覆盖（MessageType / NotificationType）
    _type_enum: Type[Enum] = MessageType

    def __init__(
        self,
        *,
        type: Union[Enum, str] = MessageType.INFO,
        duration: float = 0,
        closable: bool = False,
        on_close: Optional[Callable[[], None]] = None,
        id: Optional[int] = None,
        key: Optional[str] = None,
    ):
        self.id = id
        self.key = key
        self._type: Enum = Component.convert_enum(type, self._type_enum)
        self.duration = duration
        self.closable = closable
        self.on_close = on_close
        # 自动关闭定时器 id（由服务层调度/清理）
        self.timer_id: Optional[int] = None
        self.remaining_ms: Optional[int] = None
        self.visible = True
        self.closing = False
        self.motion: Optional["NoticeMotion"] = None

    @property
    def type(self) -> Enum:
        return self._type

    @type.setter
    def type(self, value: Union[Enum, str]) -> None:
        self._type = Component.convert_enum(value, self._type_enum)

    def notify_close(self) -> None:
        """触发一次 ``on_close``（幂等；服务/视图删除条目时调用）。"""
        callback = self.on_close
        if callback is None:
            return
        self.on_close = None
        callback()


class MessageItem(TransientItem):
    """一条消息：内容 + 渲染状态（动画控制器、部件、几何）；``duration`` 单位为秒。"""

    def __init__(
        self,
        content: str,
        *,
        type: Union[MessageType, str] = MessageType.INFO,
        duration: float = 3.0,
        closable: bool = False,
        on_close: Optional[Callable[[], None]] = None,
        id: Optional[int] = None,
        key: Optional[str] = None,
    ):
        super().__init__(type=type, duration=duration, closable=closable, on_close=on_close, id=id, key=key)
        self.content = content
        self.parts: Dict[str, Component] = {}
        self.msg_width = 0.0
        self.msg_height = 0.0
        self.msg_offset_x = 0.0
        self.msg_offset_y = 0.0


class NotificationItem(TransientItem):
    """一条通知：标题 + 内容（duration 单位为秒）；类型对齐 antd（无 loading）。"""

    _type_enum = NotificationType

    def __init__(
        self,
        title: str,
        description: str = "",
        type: Union[NotificationType, str] = NotificationType.INFO,
        duration: float = 0,
        on_close: Optional[Callable[[], None]] = None,
    ):
        super().__init__(type=type, duration=duration, on_close=on_close)
        self.title = title
        self.description = description
        # 类型图标在 append 时惰性缓存，render 每帧只更新颜色（不重建组件）
        self.icon: Optional["Icon"] = None
        self.icon_type: Optional[NotificationType] = None


__all__ = ["TransientItem", "MessageItem", "NotificationItem"]
