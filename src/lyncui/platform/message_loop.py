"""进程/主线程级平台消息循环抽象

消息队列是线程级资源，不是窗口级资源：

- Windows：线程消息队列 + ``GetMessage`` / ``PeekMessage``；
- macOS：``NSApplication`` / ``CFRunLoop``（必须主线程）；
- Linux X11：``XNextEvent`` / 对 display fd 做 poll；
- Wayland：``wl_display_dispatch`` / event queue。

因此 ``IMessageLoop`` 不绑定窗口，由平台后端提供进程内单例，
``lyncui.platform.get_message_loop()`` 延迟创建。UI 层的事件循环
（``core.event_loop.EventLoop``）只依赖 ``pump`` / ``wake`` / ``drain``
三个方法；``stop`` / ``close`` 由窗口或进程生命周期调用。

线程约束：``pump`` / ``drain`` / ``stop`` / ``close`` 必须在创建该循环的
UI 线程调用；``wake`` 可从任意线程调用（用于后台任务提交后唤醒阻塞）。
"""

from abc import ABC, abstractmethod


class IMessageLoop(ABC):
    """平台消息循环抽象（进程内单例，绑定 UI 线程）"""

    @abstractmethod
    def pump(self) -> bool:
        """阻塞等待并分发平台消息

        Returns:
            True 继续运行；False 表示收到退出请求或循环已关闭
        """
        pass

    @abstractmethod
    def wake(self) -> None:
        """唤醒阻塞中的 ``pump``（线程安全，可从任意线程调用）"""
        pass

    @abstractmethod
    def drain(self) -> bool:
        """非阻塞排空已就绪的平台消息

        Returns:
            是否处理了至少一条消息
        """
        pass

    @abstractmethod
    def stop(self) -> None:
        """请求退出消息循环（幂等；必须在循环所在线程调用）"""
        pass

    @abstractmethod
    def close(self) -> None:
        """释放循环占用的平台资源（幂等；必须在循环所在线程调用）"""
        pass


__all__ = ["IMessageLoop"]
