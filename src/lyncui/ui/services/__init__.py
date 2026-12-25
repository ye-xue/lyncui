"""窗口级服务（O3.1+）

服务是 per-window facade：``window.message`` / ``notification`` / ``loading`` /
``modal`` / ``modal_mask`` / ``fullscreen`` / ``drawer``（O3.2–O3.5）。服务创建的消息/
对话框仍是宿主层里的普通组件，不引入第二棵树、不使用模块级单例。
"""

from .base import OverlayService, WindowServices
from .context_menu import ContextMenuService
from .dialog import ModalService
from .drawer import DrawerService
from .fullscreen import FullscreenService
from .loading import LoadingService
from .message import MessageService
from .modal import ModalMaskService
from .notification import NotificationService
from .perf_overlay import PerfOverlayService

__all__ = [
    "ContextMenuService",
    "ModalMaskService",
    "DrawerService",
    "FullscreenService",
    "LoadingService",
    "MessageService",
    "ModalService",
    "NotificationService",
    "PerfOverlayService",
    "OverlayService",
    "WindowServices",
]
