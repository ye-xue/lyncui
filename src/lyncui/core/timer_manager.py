"""
定时器管理器 - 跨平台实现

**单调度线程 + 最小堆**：全部定时器共用一个后台调度线程，线程按最早到期时间
``Condition.wait(timeout)``；没有定时器时线程自动退出（空闲零线程、零 CPU）。

历史实现为「每个定时器一个 ``threading.Timer`` 线程」，且 ``set_interval``
每次触发都新起一个线程——100 个 100ms 间隔定时器实测产生 **804 个新线程/秒**，
``kill_timer`` 之后仍残留大量线程。改为单调度线程后定时器数量与线程数量解耦。

符合平台无关性原则，组件可以通过统一的接口使用定时器。

支持主线程调度：通过 ``set_scheduler()`` 设置调度器，确保 UI 更新在主线程执行。
支持优先级：如果调度器支持优先级参数，可以指定定时器回调的优先级。

线程模型：

- 有定时器时恰好 **1** 个后台线程（``lyncui-timer``），承载全部定时器；
- 全部定时器取消 / 清空后线程退出，再次 ``set_timer`` 时按需重建；
- 回调若已 ``set_scheduler``（``Window`` 默认接入 ``event_loop.post_event``），
  只是入队、立即返回；**未设置调度器**时回调直接在调度线程执行，因此长耗时
  回调会推迟同线程内其他定时器的触发（需要并发请在回调里自行派发）。
"""

import heapq
import inspect
import math
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from .logger import logger


class _Timer:
    """单个定时器（同时是堆元素与句柄）。

    取消采用惰性剔除：``cancelled=True`` 后堆内条目留在原处，由调度线程在
    取堆顶时丢弃。这样 ``kill_timer`` 是 O(1)，批量清理也是 O(n)。
    """

    __slots__ = ("timer_id", "deadline", "interval_s", "callback", "priority", "cancelled", "sequence")

    def __init__(
        self,
        timer_id: int,
        deadline: float,
        interval_s: Optional[float],
        callback: Callable,
        priority: Any,
        sequence: int,
    ):
        self.timer_id = timer_id
        self.deadline = deadline
        # None = 单次定时器；float = 周期定时器（秒）
        self.interval_s = interval_s
        self.callback = callback
        self.priority = priority
        self.cancelled = False
        self.sequence = sequence

    def __lt__(self, other: "_Timer") -> bool:
        if self.deadline != other.deadline:
            return self.deadline < other.deadline
        return self.sequence < other.sequence

    def __repr__(self) -> str:  # pragma: no cover - 便于调试
        return f"<_Timer id={self.timer_id} deadline={self.deadline:.3f} interval={self.interval_s}>"


class TimerManager:
    """
    定时器管理器

    提供跨平台的定时器功能，**全部定时器共享一个后台调度线程**。
    支持定时器的创建、取消和管理。

    使用示例：
        # 通常通过 window.timer_manager 使用（Window 已实例化并配置好调度器）。
        # 独立使用时需自行实例化并 set_scheduler() 将回调投递到主线程事件循环，
        # 否则回调会在调度线程直接执行，访问 UI 不安全。
        from lyncui.core import TimerManager

        timer_manager = TimerManager()
        timer_manager.set_scheduler(event_loop.post_event)

        timer_id = timer_manager.set_timer(
            callback=my_callback,
            interval_ms=3000
        )

        timer_manager.kill_timer(timer_id)
    """

    def __init__(self):
        self._timers: Dict[int, _Timer] = {}
        self._deadlines: Dict[int, float] = {}
        self._interval_holders: Dict[int, list] = {}  # initial_timer_id -> [current_timer_id]
        self._timer_id_counter = 0
        self._sequence_counter = 0
        # 调度线程与堆：_cond 同时保护堆、字典与线程生命周期标志
        self._cond = threading.Condition()
        self._heap: List[_Timer] = []
        self._thread: Optional[threading.Thread] = None
        self._shutdown = False
        self._scheduler: Optional[Callable[..., None]] = None  # 主线程调度器
        self._scheduler_accepts_priority = False  # 调度器是否支持 priority 关键字

    # ==================== 公开 API ====================

    def set_timer(self, callback: Callable, interval_ms: int, priority=None) -> int:
        """
        设置单次定时器

        Args:
            callback: 定时器触发时的回调函数
            interval_ms: 间隔时间（毫秒）
            priority: 可选的优先级，如果调度器支持优先级则使用

        Returns:
            定时器ID
        """
        return self._schedule(callback, interval_ms, priority, repeat=False)

    def set_interval(self, callback: Callable, interval_ms: int, priority=None) -> int:
        """
        ✅ 设置重复定时器（每隔一段时间再次执行）

        Args:
            callback: 定时器触发时的回调函数
            interval_ms: 间隔时间（毫秒）。**必须 > 0**：周期为 0 会让调度线程
                         空转占满一个核，因此这里钳制到 1ms 并记录一次告警
            priority: 可选的优先级，如果调度器支持优先级则使用

        Returns:
            定时器ID（用于 kill_timer 取消整个周期链）

        Example:
            # 每秒执行一次
            timer_id = timer_manager.set_interval(lambda: print("tick"), 1000)

            # 停止定时器
            timer_manager.kill_timer(timer_id)
        """
        effective_ms = interval_ms
        if effective_ms <= 0:
            logger.warning(
                "set_interval(%r) requires interval_ms > 0 (got %s); clamping to 1ms to avoid a busy loop",
                getattr(callback, "__qualname__", callback),
                interval_ms,
            )
            effective_ms = 1
        timer_id = self._schedule(callback, effective_ms, priority, repeat=True)
        with self._cond:
            # 周期定时器复用同一 id：holder 保留映射语义（按初始 id 取消整条链）
            self._interval_holders[timer_id] = [timer_id]
        return timer_id

    def kill_timer(self, timer_id: int):
        """
        取消定时器

        如果 timer_id 对应的是一个间隔定时器（通过 set_interval 创建），
        整个周期链都会停止。

        Args:
            timer_id: 定时器ID（set_interval 或 set_timer 返回的ID）
        """
        with self._cond:
            self._cancel_locked(timer_id)
            # 堆顶若被取消，唤醒调度线程重新挑选下一个到期项
            self._cond.notify()

    def clear_all_timers(self):
        """清除所有定时器（含周期定时器；已排队的回调不再触发）。

        清空后调度线程会因无定时器而退出，不残留后台线程。
        """
        with self._cond:
            for entry in self._timers.values():
                entry.cancelled = True
            self._timers.clear()
            self._deadlines.clear()
            for holder in self._interval_holders.values():
                holder[0] = None
            self._interval_holders.clear()
            self._heap.clear()
            self._cond.notify_all()

    def get_remaining_time_ms(self, timer_id: int) -> Optional[int]:
        """查询剩余毫秒（向上取整）；未知或单调时钟已到期返回 None。"""
        with self._cond:
            deadline = self._deadlines.get(timer_id)
            if deadline is None:
                return None
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            return math.ceil(remaining * 1000)

    def get_active_timer_count(self) -> int:
        """获取活动定时器数量"""
        with self._cond:
            return len(self._timers)

    def set_scheduler(self, scheduler: Callable[[Callable], None]):
        """
        设置主线程调度器

        用于将定时器回调调度到主线程执行，避免线程安全问题。

        Args:
            scheduler: 调度函数，接收一个callback并在主线程执行它

        示例：
            # 使用queue.Queue实现
            import queue
            ui_queue = queue.Queue()

            def scheduler(callback):
                ui_queue.put(callback)

            timer_manager.set_scheduler(scheduler)

            # 在主线程的消息循环中定期处理队列
            while True:
                try:
                    callback = ui_queue.get_nowait()
                    callback()
                except queue.Empty:
                    break
        """
        self._scheduler = scheduler
        # 检查调度器是否支持优先级参数（如 event_loop.post_event）
        self._scheduler_accepts_priority = "priority" in inspect.signature(scheduler).parameters

    def clear_scheduler(self):
        """清除主线程调度器（同时复位优先级能力，避免旧能力残留）"""
        self._scheduler = None
        self._scheduler_accepts_priority = False

    # ==================== 内部实现 ====================

    def _schedule(self, callback: Callable, interval_ms: int, priority, *, repeat: bool) -> int:
        """登记定时器并确保调度线程存活。"""
        interval_s = None if not repeat else max(0.0, interval_ms / 1000.0)
        delay_s = max(0.0, interval_ms / 1000.0)
        with self._cond:
            self._timer_id_counter += 1
            timer_id = self._timer_id_counter
            self._sequence_counter += 1
            entry = _Timer(
                timer_id=timer_id,
                deadline=time.monotonic() + delay_s,
                interval_s=interval_s,
                callback=callback,
                priority=priority,
                sequence=self._sequence_counter,
            )
            self._timers[timer_id] = entry
            self._deadlines[timer_id] = entry.deadline
            heapq.heappush(self._heap, entry)
            self._ensure_thread_locked()
            self._cond.notify()
        return timer_id

    def _cancel_locked(self, timer_id: int) -> None:
        """取消定时器（调用方持有 ``_cond``）。"""
        holder = self._interval_holders.pop(timer_id, None)
        if holder is not None:
            # 周期定时器：先把 holder 置空，回调期间再被取消时不会再排期
            current_id = holder[0]
            holder[0] = None
            if current_id is not None:
                self._forget_locked(current_id)
            return
        self._forget_locked(timer_id)

    def _forget_locked(self, timer_id: int) -> None:
        entry = self._timers.pop(timer_id, None)
        if entry is not None:
            entry.cancelled = True
        self._deadlines.pop(timer_id, None)

    def _ensure_thread_locked(self) -> None:
        """确保调度线程存活（调用方持有 ``_cond``）。"""
        if self._shutdown:
            return
        if self._thread is not None and self._thread.is_alive():
            return
        thread = threading.Thread(target=self._run, name="lyncui-timer", daemon=True)
        self._thread = thread
        thread.start()

    def _run(self) -> None:
        """调度线程主循环：等到最早到期时间 → 批量取出到期项 → 锁外派发。"""
        while True:
            with self._cond:
                if self._shutdown:
                    return
                ready = self._wait_for_due_locked()
                if ready is None:
                    # 已无定时器：线程退出（空闲零线程），后续 set_timer 会重建
                    self._thread = None
                    return
            for entry in ready:
                self._dispatch(entry)

    def _wait_for_due_locked(self) -> Optional[List[_Timer]]:
        """阻塞到有定时器到期，返回到期列表；无任何定时器时返回 None。

        调用方持有 ``_cond``。返回时已释放到期条目（从字典与堆移除）。
        """
        while True:
            if self._shutdown:
                return None
            self._discard_cancelled_locked()
            if not self._heap:
                return None
            now = time.monotonic()
            delay = self._heap[0].deadline - now
            if delay > 0:
                self._cond.wait(delay)
                continue
            return self._pop_due_locked(now)

    def _discard_cancelled_locked(self) -> None:
        while self._heap and self._heap[0].cancelled:
            heapq.heappop(self._heap)

    def _pop_due_locked(self, now: float) -> List[_Timer]:
        """取出全部到期条目并按到期时间排序（调用方持有 ``_cond``）。"""
        ready: List[_Timer] = []
        while self._heap and self._heap[0].deadline <= now:
            entry = heapq.heappop(self._heap)
            if entry.cancelled:
                continue
            self._timers.pop(entry.timer_id, None)
            self._deadlines.pop(entry.timer_id, None)
            if entry.interval_s is not None:
                # 周期定时器：以「现在 + 间隔」重新入堆。
                # 不用 deadline + interval：调度线程被长回调拖慢时会连续补发，
                # 对 UI 定时器（轮播 / 自动隐藏）而言补发是错误语义。
                self._sequence_counter += 1
                entry.deadline = now + entry.interval_s
                entry.sequence = self._sequence_counter
                self._timers[entry.timer_id] = entry
                self._deadlines[entry.timer_id] = entry.deadline
                heapq.heappush(self._heap, entry)
            ready.append(entry)
        return ready

    def _dispatch(self, entry: _Timer) -> None:
        """派发一次回调（锁外执行；异常隔离，不影响其他定时器）。"""
        scheduler = self._scheduler
        if scheduler is not None:
            try:
                if entry.priority is not None and self._scheduler_accepts_priority:
                    scheduler(entry.callback, priority=entry.priority)
                else:
                    scheduler(entry.callback)
            except Exception as e:
                logger.error("Timer scheduler error (timer_id=%s): %s", entry.timer_id, e)
            return
        # 未设置调度器：在调度线程直接执行（调用方需自行保证线程安全）
        try:
            entry.callback()
        except Exception as e:
            logger.error("Timer callback error (timer_id=%s): %s", entry.timer_id, e)

    # ==================== 关闭 ====================

    def shutdown(self, wait: bool = False) -> None:
        """停止调度线程并清空全部定时器（窗口销毁 / 进程退出前调用）。

        幂等；``wait=True`` 时等待调度线程退出（最多 1 秒）。
        """
        self.clear_all_timers()
        with self._cond:
            self._shutdown = True
            self._cond.notify_all()
            thread = self._thread
        if wait and thread is not None:
            thread.join(1.0)


# 注意：不再提供模块级全局单例。
# TimerManager 必须由 Window（或显式使用者）实例化并调用 set_scheduler()
# 将回调投递到主线程事件循环。导出全局单例会导致回调在后台线程直接执行
# （set_scheduler 从未被调用），访问 UI 不安全。
