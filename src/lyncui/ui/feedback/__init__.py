"""
反馈组件模块
提供用户交互反馈机制

包含：
- Message: 消息提示（自动消失）
- Spinner: 旋转加载指示器（可复用）
- Loading: 加载包装组件（Spinner便捷别名，支持child+loading）
- SimpleLoading: 简单闪烁加载指示器（高性能）
- DotLoading: 点阵加载指示器（高性能）
- Modal: 模态遮罩（Dialog基础）
- Dialog: 对话框
- Tooltip: 文字提示
- Popover: 气泡卡片
- Drawer: 抽屉面板
- Notification: 通知提醒框
- Alert: 警告横幅
- Fullscreen: 全屏显示组件
"""

from ..overlay.component import OverlayComponent
from ._items import MessageItem
from .alert import Alert
from .console import Console, ConsoleLine
from .dialog import Modal
from .drawer import Drawer
from .floating_window import FloatingWindow
from .fullscreen import Fullscreen
from .loading import Spin
from .message import Message
from .modal import ModalMask
from .notification import Notification, NotificationItem
from .perf_overlay import PerformanceOverlay
from .popconfirm import Popconfirm
from .popover import Popover
from .result import Result
from .simple_loading import DotLoading, SimpleLoading
from .skeleton import Skeleton
from .skeleton_parts import (
    SkeletonAvatar,
    SkeletonAvatarConfig,
    SkeletonButton,
    SkeletonImage,
    SkeletonInput,
    SkeletonNode,
    SkeletonParagraphConfig,
    SkeletonTitleConfig,
)
from .tooltip import Tooltip

__all__ = [
    "OverlayComponent",
    "Popconfirm",
    "Message",
    "MessageItem",
    "Spin",
        "SimpleLoading",
    "DotLoading",
    "Modal",
    "ModalMask",
        "Tooltip",
    "Popover",
    "Drawer",
    "FloatingWindow",
    "Notification",
    "NotificationItem",
    "PerformanceOverlay",
    "Alert",
    "Console",
    "ConsoleLine",
    "Fullscreen",
    "Result",
    "Skeleton",
    "SkeletonAvatar",
    "SkeletonAvatarConfig",
    "SkeletonButton",
    "SkeletonImage",
    "SkeletonInput",
    "SkeletonNode",
    "SkeletonParagraphConfig",
    "SkeletonTitleConfig",
]
