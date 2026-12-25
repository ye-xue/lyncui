"""Headless 消息循环桩（测试/CI 用）"""

from typing import List

from ..message_loop import IMessageLoop


class HeadlessMessageLoop(IMessageLoop):
    """非阻塞消息循环桩

    ``pump`` 立即返回（不阻塞），供不进入真实消息循环的 headless 测试
    验证生命周期；真实 GUI 后端必须提供阻塞实现。
    """

    def __init__(self):
        self._stopped = False
        self.calls: List[str] = []

    @property
    def is_stopped(self) -> bool:
        return self._stopped

    def pump(self) -> bool:
        self.calls.append("pump")
        return not self._stopped

    def wake(self) -> None:
        self.calls.append("wake")

    def drain(self) -> bool:
        self.calls.append("drain")
        return False

    def stop(self) -> None:
        self.calls.append("stop")
        self._stopped = True

    def close(self) -> None:
        self.calls.append("close")
        self._stopped = True


__all__ = ["HeadlessMessageLoop"]
