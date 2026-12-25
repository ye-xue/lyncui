"""
事件循环管理器 - 核心架构组件

负责统一管理所有UI事件的调度和执行，确保：
1. 所有事件在主线程按顺序执行
2. 平台无关的事件处理机制
3. 支持事件优先级、批处理等高级功能
"""

import heapq
import time
from enum import IntEnum
from threading import Lock
from typing import Callable, Dict, Optional, Protocol

from .logger import logger

#: 单次 ``pump`` 之后连续排空 UI 回调的时间预算（秒）。
#:
#: 早于本预算的版本用 ``while True`` 一直排空队列：只要生产者（后台任务高频
#: ``post_event``）比消费（每批 64 个）快，内层循环就永不返回，``pump()``
#: 再也拿不到控制权——``WM_PAINT`` 不被处理、输入不再被读取，界面冻结；
#: 而且内层循环不检查 ``_running``，``App.quit()`` 也退不出去。
#: 取 8ms（60Hz 一帧 16.6ms 的一半）：留出绘制与输入的时间，同时保证
#: 单帧内仍能消化上千个轻量回调。
_DRAIN_BUDGET_S = 0.008

#: 每轮最多连续排空的批次数（``_DRAIN_BUDGET_S`` 之外的硬上限，避免空转）
_MAX_DRAIN_ROUNDS = 32


class TaskPriority(IntEnum):
    """
    任务优先级枚举（参考 Flutter SchedulerBinding 的优先级设计）

    优先级从高到低：
    - IMMEDIATE: 立即执行，最高优先级，用于紧急任务
    - HIGH: 高优先级，用于用户交互事件（如触摸、点击）
    - NORMAL: 普通优先级，默认优先级，用于一般UI更新
    - LOW: 低优先级，用于后台任务、数据预加载等
    - IDLE: 空闲优先级，最低优先级，仅在系统空闲时执行

    数值越小，优先级越高
    """

    IMMEDIATE = 0  # 立即执行
    HIGH = 1  # 高优先级（对应用户交互/touch）
    NORMAL = 2  # 普通优先级（对应动画/animation）
    LOW = 3  # 低优先级
    IDLE = 4  # 空闲优先级


class PlatformMessageLoop(Protocol):
    """平台消息循环的结构化契约（由 ``platform.IMessageLoop`` 实现）

    core 层不反向依赖 platform；EventLoop 只要求这三个方法。
    """

    def pump(self) -> bool:
        """阻塞等待并分发平台消息；返回 False 表示退出"""
        ...

    def wake(self) -> None:
        """唤醒阻塞中的 ``pump``（线程安全）"""
        ...

    def drain(self) -> bool:
        """非阻塞排空已就绪的平台消息；返回是否处理了消息"""
        ...


class PriorityTask:
    """
    带优先级的任务封装

    Attributes:
        priority: 任务优先级
        callback: 要执行的回调函数
        sequence: 序列号，用于同优先级任务的FIFO排序
    """

    def __init__(self, priority: TaskPriority, callback: Callable, sequence: int):
        self.priority = priority
        self.callback = callback
        self.sequence = sequence

    def __lt__(self, other: "PriorityTask") -> bool:
        """比较运算符，用于优先级队列排序"""
        if self.priority != other.priority:
            return self.priority < other.priority
        return self.sequence < other.sequence

    def __eq__(self, other: object) -> bool:
        """相等运算符"""
        if not isinstance(other, PriorityTask):
            return NotImplemented
        return self.priority == other.priority and self.sequence == other.sequence


class EventLoop:
    """
    统一事件循环管理器

    ✅ 核心架构原则：
    - 所有UI事件（平台事件 + 组件事件）都通过这个事件循环处理
    - 保证线程安全和时序一致性
    - 平台无关，可以在不同平台上复用
    """

    def __init__(self):
        # ✅ 优先级任务队列（使用 heapq 实现最小堆）
        self._task_queue: list = []
        self._sequence_counter = 0  # 用于保证同优先级任务的FIFO顺序

        # 事件循环状态
        self._running = False
        self._lock = Lock()

        # 统计信息（用于调试）
        self._processed_count = 0

        # ✅ 平台层提供的消息循环（进程/线程级，不是每窗口）
        self._platform_message_loop: Optional[PlatformMessageLoop] = None

    def start(self):
        """启动事件循环"""
        with self._lock:
            self._running = True

    def stop(self):
        """停止事件循环"""
        with self._lock:
            self._running = False

    def is_running(self) -> bool:
        """检查事件循环是否正在运行"""
        with self._lock:
            return self._running

    def post_event(self, callback: Callable, priority: TaskPriority = TaskPriority.NORMAL):
        """
        提交一个事件到事件循环

        Args:
            callback: 要在主线程执行的回调函数
            priority: 任务优先级，默认为 NORMAL

        这是唯一的事件入口点，所有事件都应该通过这个方法提交

        优先级说明：
        - IMMEDIATE: 紧急任务，立即执行
        - HIGH: 用户交互事件（触摸、点击等）
        - NORMAL: 一般UI更新（默认）
        - LOW: 后台任务、数据预加载
        - IDLE: 空闲时执行的任务
        """
        with self._lock:
            task = PriorityTask(priority, callback, self._sequence_counter)
            self._sequence_counter += 1
            heapq.heappush(self._task_queue, task)

        # ✅ 如果有平台消息循环，调用 wake() 唤醒阻塞的 pump
        if self._platform_message_loop:
            try:
                self._platform_message_loop.wake()
            except Exception as e:
                logger.error("[EVENT LOOP] Wake function error: %s", e)

    def process_events(self, max_batch: int = 64):
        """
        处理事件队列中的事件（按优先级顺序）

        应该在主线程的消息循环中定期调用
        高优先级的任务会先于低优先级的任务执行
        同优先级的任务按照FIFO顺序执行

        Args:
            max_batch: 单次处理的最大事件数量，防止长时间阻塞消息循环。
                       超过此数量后剩余事件将在下一次调用中处理。
                       默认 64，能处理正常负载同时保证 UI 响应性。

        Returns:
            处理的事件数量
        """
        count = 0
        while count < max_batch:
            try:
                with self._lock:
                    if not self._task_queue:
                        break
                    task = heapq.heappop(self._task_queue)

                task.callback()
                count += 1
                self._processed_count += 1
            except Exception as e:
                logger.error("[EVENT LOOP] Error processing event: %s", e)

        return count

    def get_stats(self) -> dict:
        """获取事件循环统计信息"""
        with self._lock:
            queue_size = len(self._task_queue)
            # 统计各优先级的任务数量
            priority_counts: Dict[str, int] = {}
            for task in self._task_queue:
                priority_name = TaskPriority(task.priority).name
                priority_counts[priority_name] = priority_counts.get(priority_name, 0) + 1

            return {
                "queue_size": queue_size,
                "processed_count": self._processed_count,
                "is_running": self._running,
                "priority_distribution": priority_counts,
            }

    def clear(self):
        """清空事件队列"""
        with self._lock:
            self._task_queue.clear()

    def set_platform_message_loop(self, loop: PlatformMessageLoop):
        """设置平台消息循环（进程/线程级）

        Args:
            loop: 实现 ``pump`` / ``wake`` / ``drain`` 的平台消息循环。
                  Windows 由 ``WindowsMessageLoop`` 提供，headless 由
                  ``HeadlessMessageLoop`` 提供。

        执行模型：

            run() 主循环
              │
              ▼
            loop.pump()  ← 阻塞等待并分发平台消息；返回 False → 退出
              │
              ▼
            process_events()  ← 执行 UI 回发队列
              │
              ▼
            队列仍有 pending？ → loop.drain()（非阻塞排空）→ 回到 process_events()
        """
        self._platform_message_loop = loop

    def run(self):
        """
        运行主事件循环

        ✅ 这是框架的主入口点，会一直运行直到收到退出信号。
        平台层通过 ``IMessageLoop`` 提供阻塞的消息获取与非阻塞排空。

        架构设计：
        - 主循环在核心层，控制整体节奏
        - 平台消息循环可以阻塞，不会影响定时器回调
        - 每轮都必须回到 ``pump()``：平台消息（``WM_PAINT`` / 输入）与 UI 回调
          交替推进，任何一方都不能无限独占线程

        执行顺序：
        1. 调用平台消息循环 ``pump()``（处理平台消息 + 提交事件到队列）
        2. 在 **固定时间预算** 内排空 UI 回调（``_drain_budget_s``），期间用
           ``drain()`` 非阻塞排空平台消息，让"UI 回调触发的平台消息"及时呈现
        3. 预算或批次用尽后立刻回到第 1 步（不会无限占住线程）

        **公平性契约**（回归用例见 ``tests/core/test_event_loop_fairness.py``）：

        - 队列积压再多，``pump()`` 的调用间隔也不超过
          ``_drain_budget_s + 一批回调耗时``——否则后台高频投递会让
          ``WM_PAINT`` 永远排不上，界面表现为冻结；
        - 每轮排空前重查 ``_running``，``stop()`` / ``App.quit()`` 最多延迟
          一个预算即可退出；
        - 预算只影响"什么时候回到平台消息"，不改变回调的相对顺序（同优先级
          FIFO、高优先级先执行）。
        """
        if self._platform_message_loop is None:
            raise RuntimeError("Platform message loop not set. Call set_platform_message_loop() first.")

        with self._lock:
            self._running = True

        try:
            while self._running:
                # 第1步：阻塞获取并分发平台消息
                should_continue = self._platform_message_loop.pump()
                if not should_continue:
                    break

                # 第2步：预算内排空 UI 回调（有限轮次 + 有限时长）
                self._drain_ui_queue()
        finally:
            with self._lock:
                self._running = False

    def _drain_ui_queue(self) -> int:
        """在时间预算内排空 UI 回调队列，返回本轮执行的回调数量。

        每次 ``drain()`` 前都重查 ``_running``：``stop()`` 可能来自其他线程或
        某个回调内部（``App.quit()``），此时必须尽快把控制权交回主循环，
        而不是把一个已经积压数十万条的队列排完。
        """
        started = time.monotonic()
        processed = 0
        platform_loop = self._platform_message_loop
        for _ in range(_MAX_DRAIN_ROUNDS):
            processed += self.process_events()
            with self._lock:
                has_pending = bool(self._task_queue)
            if not has_pending or not self._running:
                break
            if time.monotonic() - started >= _DRAIN_BUDGET_S:
                break
            if platform_loop is None:  # pragma: no cover - run() 已保证非 None
                break
            try:
                platform_loop.drain()
            except Exception as e:
                logger.error("[EVENT LOOP] Drain function error: %s", e)
        return processed
