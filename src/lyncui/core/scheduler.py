"""
帧调度绑定 — 参考 Flutter SchedulerBinding

将每帧分为明确的阶段，确保动画 tick、布局绘制、帧后回调按序执行：

  TRANSIENT   → 动画 ticker 更新（pre-frame）
  PERSISTENT  → 布局 + 绘制（build/layout/paint）
  POST_FRAME  → 帧后回调（测量、清理、一次性任务）

用法：
    scheduler = SchedulerBinding()

    # 注册动画 ticker（每帧自动调用，用完需重新注册）
    scheduler.add_transient_callback(my_ticker)

    # 注册帧后一次性回调
    scheduler.add_post_frame_callback(lambda: print("frame done"))

    # 在渲染循环中驱动
    scheduler.handle_begin_frame(delta)   # → TRANSIENT 阶段
    # ... 布局和绘制 ...                  # → PERSISTENT 阶段
    scheduler.handle_end_frame()          # → POST_FRAME 阶段
"""

from enum import IntEnum
from typing import Callable, List

from .logger import logger


class SchedulerPhase(IntEnum):
    """
    帧调度阶段枚举（参考 Flutter SchedulerBinding）

    阶段流转：IDLE → TRANSIENT → PERSISTENT → POST_FRAME → IDLE

    - IDLE:       空闲，无帧调度
    - TRANSIENT:  动画 ticker 更新（pre-frame）
    - PERSISTENT: 布局 + 绘制（build/layout/paint）
    - POST_FRAME: 帧后回调（测量、清理、一次性任务）
    """

    IDLE = 0
    TRANSIENT = 1
    PERSISTENT = 2
    POST_FRAME = 3


class SchedulerBinding:
    """
    帧调度绑定 — 参考 Flutter SchedulerBinding

    核心设计：
    1. transient 回调：每帧开始时执行，用于驱动动画 ticker。
       与 Flutter 一致，transient 回调执行后自动清空，
       需要持续接收帧的 ticker 应在回调中重新注册自身。
    2. post-frame 回调：帧结束后执行，用于一次性任务（测量、清理等）。
       执行后自动清空。
    3. phase 属性：当前帧阶段，外部可查询以决定行为。

    与 AnimationManager 的关系：
    - AnimationManager._process_frame() 在 TRANSIENT 阶段被调用
    - 外部组件可通过 add_transient_callback 注册自定义 ticker
    - 帧后任务（如布局测量）通过 add_post_frame_callback 注册
    """

    def __init__(self):
        self._phase = SchedulerPhase.IDLE
        self._transient_callbacks: List[Callable[[float], None]] = []
        self._post_frame_callbacks: List[Callable[[], None]] = []

    @property
    def phase(self) -> SchedulerPhase:
        """当前帧阶段"""
        return self._phase

    @property
    def is_idle(self) -> bool:
        """是否处于空闲阶段"""
        return self._phase == SchedulerPhase.IDLE

    # ── Transient 回调（动画 ticker） ──────────────────────

    def add_transient_callback(self, callback: Callable[[float], None]):
        """
        注册 transient 回调（动画 ticker）

        在 handle_begin_frame(delta) 中执行，接收 delta 时间参数。
        执行后自动清空，需要持续接收帧的 ticker 应在回调中重新注册自身。

        这与 Flutter 的 scheduleFrameCallback 行为一致：
        ticker 每帧调用 add_transient_callback(self) 来保持活跃。

        Args:
            callback: 回调函数，签名为 callback(delta: float) -> None

        Note:
            同一回调重复注册会被去重（每帧最多执行一次）。ticker 在回调中
            重新注册自身时无需先移除，不会造成每帧多次推进。
        """
        if callback not in self._transient_callbacks:
            self._transient_callbacks.append(callback)

    def remove_transient_callback(self, callback: Callable[[float], None]):
        """移除 transient 回调"""
        if callback in self._transient_callbacks:
            self._transient_callbacks.remove(callback)

    # ── Post-frame 回调（帧后一次性任务） ──────────────────

    def add_post_frame_callback(self, callback: Callable[[], None]):
        """
        注册帧后一次性回调

        在 handle_end_frame() 中执行，执行后自动清空。
        适用于：
        - 布局完成后获取组件尺寸
        - 动画结束后的清理
        - 下一帧前的状态同步

        Args:
            callback: 回调函数，签名为 callback() -> None
        """
        self._post_frame_callbacks.append(callback)

    def remove_post_frame_callback(self, callback: Callable[[], None]):
        """移除帧后回调"""
        if callback in self._post_frame_callbacks:
            self._post_frame_callbacks.remove(callback)

    # ── 帧生命周期 ────────────────────────────────────────

    def handle_begin_frame(self, delta: float):
        """
        处理帧开始阶段（TRANSIENT）

        执行所有 transient 回调，然后清空列表。
        回调中可以重新注册自身以持续接收帧通知。

        Args:
            delta: 距上一帧的时间间隔（秒）
        """
        self._phase = SchedulerPhase.TRANSIENT
        # 取出并清空，允许回调中重新注册
        callbacks = list(self._transient_callbacks)
        self._transient_callbacks.clear()
        for cb in callbacks:
            try:
                cb(delta)
            except Exception as e:
                logger.error("[Scheduler] Transient callback error: %s", e)

    def set_persistent_phase(self):
        """设置当前阶段为 PERSISTENT（布局 + 绘制）"""
        self._phase = SchedulerPhase.PERSISTENT

    def handle_end_frame(self):
        """
        处理帧结束阶段（POST_FRAME）

        执行所有 post-frame 回调，然后清空列表。
        回调执行完毕后回到 IDLE 状态。
        """
        self._phase = SchedulerPhase.POST_FRAME
        callbacks = list(self._post_frame_callbacks)
        self._post_frame_callbacks.clear()
        for cb in callbacks:
            try:
                cb()
            except Exception as e:
                logger.error("[Scheduler] Post-frame callback error: %s", e)
        self._phase = SchedulerPhase.IDLE

    # ── 查询 ──────────────────────────────────────────────

    @property
    def transient_callback_count(self) -> int:
        """当前注册的 transient 回调数量"""
        return len(self._transient_callbacks)

    @property
    def post_frame_callback_count(self) -> int:
        """当前注册的 post-frame 回调数量"""
        return len(self._post_frame_callbacks)

    def reset(self):
        """重置调度器状态（用于测试或窗口关闭）"""
        self._transient_callbacks.clear()
        self._post_frame_callbacks.clear()
        self._phase = SchedulerPhase.IDLE
