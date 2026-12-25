"""平台无关的帧节拍器：按垂直同步把帧投递到 UI 线程。

把「请求 / 合并 / 取消 / 线程 / 状态机」从平台实现中抽出，平台只提供两个钩子：

- ``wait_vsync()``：阻塞到下一个垂直同步（无合成器时钟时由钩子自行兜底睡眠）；
- ``notify_frame()``：在节拍线程调用，线程安全地把一次帧交付投递到 UI 线程。

节拍线程只在存在帧请求时等待一次 vsync，空闲时阻塞在条件变量上，不消耗 CPU，
也不触碰 UI 状态。一个垂直同步最多投递一帧：重复 ``request()`` 合并，
``cancel()`` 可撤销尚未投递的一帧。
"""

import threading
from typing import Callable

from .logger import logger


class FrameClock:
    """按垂直同步投递帧回调的节拍器。

    用法（仅 UI 线程调用 request/cancel/stop）::

        clock = FrameClock(wait_vsync=wait_vsync, notify_frame=notify)
        clock.request()   # 请求下一帧：下一次 vsync 时调用 notify_frame
        clock.cancel()    # 取消未投递的请求（动画结束/最小化）
        clock.stop()      # 窗口销毁：线程退出
    """

    def __init__(
        self,
        wait_vsync: Callable[[], None],
        notify_frame: Callable[[], None],
        name: str = "lyncui-frame-clock",
    ):
        self._wait_vsync = wait_vsync
        self._notify_frame = notify_frame
        self._cond = threading.Condition()
        self._wanted = False  # 有帧请求尚未排定
        self._scheduled = False  # 已排定、正在等待 vsync 的一帧
        self._stopped = False
        self._thread = threading.Thread(target=self._run, name=name, daemon=True)
        self._thread.start()

    # ==================== UI 线程接口 ====================

    def request(self) -> None:
        """请求在下一个垂直同步投递一帧（重复请求合并为一次）。"""
        with self._cond:
            if self._stopped:
                return
            self._wanted = True
            self._cond.notify()

    def cancel(self) -> None:
        """取消尚未投递的帧请求（含正在等待 vsync 的那一帧）。"""
        with self._cond:
            self._wanted = False
            self._scheduled = False

    def stop(self) -> None:
        """停止节拍线程（幂等；不等待线程退出，避免阻塞窗口销毁）。"""
        with self._cond:
            self._stopped = True
            self._wanted = False
            self._scheduled = False
            self._cond.notify_all()

    @property
    def is_stopped(self) -> bool:
        with self._cond:
            return self._stopped

    # ==================== 节拍线程 ====================

    def _run(self) -> None:
        while True:
            with self._cond:
                while not self._stopped and not (self._wanted and not self._scheduled):
                    self._cond.wait(0.2)
                if self._stopped:
                    return
                # 排定一帧后立刻释放锁：等待 vsync 期间到来的新请求
                # 由下一轮循环排定，保证一个垂直同步最多投递一帧。
                self._wanted = False
                self._scheduled = True
            self._wait_vsync()
            with self._cond:
                # 用属性读取而非直接读字段：mypy 会把上一处 ``if self._stopped`` 的
                # 收窄结果沿用到本函数末尾，误判本分支不可达（线程间写入不可见）。
                if self.is_stopped:
                    return
                if not self._scheduled:
                    # 等待期间被 cancel（动画结束/最小化）：不投递这一帧
                    continue
                self._scheduled = False
            self._post_frame()

    def _post_frame(self) -> None:
        try:
            self._notify_frame()
        except Exception:  # pragma: no cover - 窗口已销毁/宿主拒绝投递属预期
            logger.debug("[FrameClock] notify_frame failed", exc_info=True)


__all__ = ["FrameClock"]
