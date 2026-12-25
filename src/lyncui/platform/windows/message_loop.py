"""Windows 消息循环实现（进程内单例，绑定 UI 线程）"""

from ctypes import byref, wintypes
from typing import Optional

from ...core.logger import logger
from ..message_loop import IMessageLoop
from .threading_support import current_thread_id
from .window_manager import create_message_window, kernel32, user32

# 自定义唤醒消息（WM_APP 区间），仅用于打断阻塞的 GetMessageW
_WM_WAKEUP = 0x0400 + 100


class WindowsMessageLoop(IMessageLoop):
    """Win32 线程消息循环

    持有本循环专属的隐藏唤醒窗口：后台线程通过 ``wake()`` 向该窗口
    PostMessage，打断阻塞中的 ``GetMessageW``。唤醒窗口在构造时创建，
    保证 ``EventLoop`` 启动前提交的事件也能被唤醒处理。
    """

    def __init__(self):
        self._thread_id = current_thread_id()
        self._wake_hwnd: Optional[int] = None
        self._wake_class_name: Optional[str] = None
        self._stop_requested = False
        self._closed = False
        self._create_wake_window()

    @property
    def is_closed(self) -> bool:
        return self._closed

    # ==================== IMessageLoop ====================

    def pump(self) -> bool:
        """阻塞获取并分发下一条平台消息；收到退出请求后返回 False"""
        self._assert_loop_thread("pump")
        if self._closed or self._stop_requested:
            return False
        self._ensure_wake_window()

        msg = wintypes.MSG()
        result = user32.GetMessageW(byref(msg), None, 0, 0)

        if result == 0:  # WM_QUIT（外部投递）
            self._stop_requested = True
            return False
        if result == -1:
            logger.error("GetMessageW failed: %s", kernel32.GetLastError())
            self._stop_requested = True
            return False

        if msg.message == _WM_WAKEUP:
            # 唤醒后立即排空所有已就绪消息（含唤醒过程中产生的 WM_PAINT）
            self._drain_messages()
            return not self._stop_requested
        user32.TranslateMessage(byref(msg))
        user32.DispatchMessageW(byref(msg))

        return True

    def wake(self) -> None:
        """唤醒阻塞的 ``pump``（线程安全；未创建唤醒窗口时 no-op）"""
        if self._closed or self._wake_hwnd is None:
            return
        user32.PostMessageW(self._wake_hwnd, _WM_WAKEUP, 0, 0)

    def drain(self) -> bool:
        """非阻塞排空已就绪的平台消息；返回是否处理了消息"""
        self._assert_loop_thread("drain")
        if self._closed or self._stop_requested:
            return False
        self._ensure_wake_window()
        return self._drain_messages() > 0

    def stop(self) -> None:
        """请求退出消息循环（设置标志并唤醒 pump；幂等）"""
        self._assert_loop_thread("stop")
        if self._closed or self._stop_requested:
            return
        self._stop_requested = True
        self.wake()

    def close(self) -> None:
        """销毁唤醒窗口并注销窗口类（幂等）"""
        self._assert_loop_thread("close")
        if self._closed:
            return
        self._closed = True
        self._stop_requested = True
        self._destroy_wake_window()

    # ==================== 内部实现 ====================

    def _assert_loop_thread(self, action: str) -> None:
        if current_thread_id() != self._thread_id:
            raise RuntimeError(
                f"WindowsMessageLoop.{action} must run on the UI thread "
                f"(loop thread={self._thread_id})"
            )

    def _ensure_wake_window(self) -> None:
        if self._wake_hwnd is None and not self._closed:
            self._create_wake_window()

    def _create_wake_window(self) -> Optional[int]:
        """创建循环专属隐藏唤醒窗口（类名含实例 id，幂等）"""
        if self._wake_hwnd:
            return self._wake_hwnd

        class_name = f"LyncUIMessageLoop_{id(self)}"
        wake_hwnd, _ = create_message_window(class_name)
        if not wake_hwnd:
            logger.error("Failed to create message loop wake window (class=%s)", class_name)
            return None

        self._wake_hwnd = wake_hwnd
        self._wake_class_name = class_name
        return wake_hwnd

    def _destroy_wake_window(self) -> None:
        if self._wake_hwnd:
            user32.DestroyWindow(self._wake_hwnd)
            self._wake_hwnd = None
        if self._wake_class_name:
            user32.UnregisterClassW(self._wake_class_name, kernel32.GetModuleHandleW(None))
            self._wake_class_name = None

    def _drain_messages(self) -> int:
        msg = wintypes.MSG()
        processed = 0
        # PM_REMOVE = 1：取出并移除消息
        while user32.PeekMessageW(byref(msg), None, 0, 0, 1):
            if msg.message == _WM_WAKEUP:
                continue
            if msg.message == 0x0012:  # WM_QUIT（外部投递）
                self._stop_requested = True
                break
            user32.TranslateMessage(byref(msg))
            user32.DispatchMessageW(byref(msg))
            processed += 1
        return processed


__all__ = ["WindowsMessageLoop"]
