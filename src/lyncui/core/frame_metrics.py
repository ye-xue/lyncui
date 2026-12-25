"""帧节奏采样（实时性能浮层的数据源）。

与 ``PerfStats`` 的分工：

- ``PerfStats``：显式开启（``enable_perf_stats=True``）的分阶段诊断统计，
  负责日志报表与事件 / 布局 / 动画分项；关闭时零开销。
- ``FrameMetrics``：**按需开启**的轻量帧节奏采样，只记录「每帧起始时间 +
  本帧耗时」，固定容量环形缓冲、不写日志、不做分阶段计时，供
  ``PerformanceOverlay`` 读取实时 FPS 与帧耗时。默认关闭；显示性能浮层、
  ``Window.enable_frame_metrics(True)`` 或 ``enable_perf_stats(True)`` 时才记录。

唯一记录点是 ``Window`` 的每帧绘制末尾（``on_paint``），因此 FPS 反映的是
**窗口实际提交帧的节奏**（空闲时无帧 = 0 FPS，而不是"显示器刷新率"）。

时间来源仅用于性能统计，符合 AGENTS §8.4 的 ``time.*`` 白名单。
"""

import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Deque, List, Optional, Sequence, Tuple

#: 没有新帧超过该间隔即视为空闲（秒）：空闲时 FPS 归零，不把"用户 3 秒没操作"
#: 误算成 0.3 FPS，也不把这段间隔计入卡顿。
IDLE_GAP_SECONDS = 0.3

#: 默认统计窗口（秒）：FPS / 分位数均反映最近 1 秒。
DEFAULT_WINDOW_SECONDS = 1.0

#: 显式目标帧率的合理上限（防止异常刷新率把图表比例撑坏）。
MAX_TARGET_FPS = 1000


@dataclass(frozen=True)
class FrameSample:
    """单帧采样。

    Attributes:
        timestamp: 帧起始时间（秒，``clock`` 的时间基准）。
        interval_ms: 距上一帧的间隔（毫秒；首帧为 0）。
        duration_ms: 本帧绘制耗时（毫秒，含动画 / 布局 / 绘制）。
    """

    timestamp: float
    interval_ms: float
    duration_ms: float
    layout_ms: float = 0.0
    render_ms: float = 0.0


@dataclass(frozen=True)
class FrameSnapshot:
    """某个时刻的帧统计快照（不可变，可安全跨线程携带）。"""

    fps: float
    target_fps: int
    frame_time_ms: float
    p50_ms: float
    p95_ms: float
    p99_ms: float
    max_ms: float
    jank_count: int
    dropped_frames: int
    samples: int
    idle: bool
    layout_p50_ms: float = 0.0
    layout_p95_ms: float = 0.0
    render_p50_ms: float = 0.0
    render_p95_ms: float = 0.0
    event_rate: float = 0.0
    event_p50_ms: float = 0.0
    event_p95_ms: float = 0.0

    @classmethod
    def empty(cls, target_fps: int = 60) -> "FrameSnapshot":
        """无样本快照（浮层首帧 / 重置后使用）。"""
        return cls(
            fps=0.0,
            target_fps=target_fps,
            frame_time_ms=0.0,
            p50_ms=0.0,
            p95_ms=0.0,
            p99_ms=0.0,
            max_ms=0.0,
            jank_count=0,
            dropped_frames=0,
            samples=0,
            idle=True,
        )


class FrameMetrics:
    """固定容量帧节奏采样器（每个 Window 一个实例；默认不记录，按需调用）。

    Args:
        capacity: 环形缓冲容量（帧数）；默认 600，60 FPS 下覆盖约 10 秒。
        target_fps: 目标帧率（通常取显示器刷新率），用于卡顿阈值与图表比例。
        clock: 时间源（测试可注入假时钟）；默认 ``time.perf_counter``。
    """

    DEFAULT_CAPACITY = 600
    DEFAULT_EVENT_CAPACITY = 4096

    def __init__(
        self,
        capacity: int = DEFAULT_CAPACITY,
        target_fps: int = 60,
        clock: Optional[Callable[[], float]] = None,
        event_capacity: int = DEFAULT_EVENT_CAPACITY,
    ):
        if capacity <= 1:
            raise ValueError("capacity must be > 1")
        self._clock: Callable[[], float] = clock or time.perf_counter
        self._samples: Deque[FrameSample] = deque(maxlen=int(capacity))
        self._events: Deque[Tuple[float, float]] = deque(maxlen=max(1, int(event_capacity)))
        self._target_fps = self._validate_target(target_fps)
        self._last_timestamp: Optional[float] = None

    # ==================== 配置 ====================

    @staticmethod
    def _validate_target(target_fps: int) -> int:
        value = int(target_fps)
        if value <= 0:
            raise ValueError("target_fps must be > 0")
        return min(value, MAX_TARGET_FPS)

    @property
    def target_fps(self) -> int:
        """目标帧率（Hz）。"""
        return self._target_fps

    def set_target_fps(self, target_fps: int) -> None:
        """更新目标帧率（窗口移动到不同刷新率的显示器后调用）。"""
        self._target_fps = self._validate_target(target_fps)

    # ==================== 采样 ====================

    def record_frame(
        self,
        duration_ms: float = 0.0,
        timestamp: Optional[float] = None,
        *,
        layout_ms: float = 0.0,
        render_ms: float = 0.0,
    ) -> None:
        """记录一帧（由 Window 每帧绘制末尾调用一次）。

        Args:
            duration_ms: 本帧耗时（毫秒）；负值按 0 处理。
            timestamp: 帧起始时间（秒）；None 时读取 ``clock()``。
            layout_ms: 本帧布局耗时（毫秒）；非布局帧传 0。
            render_ms: 本帧绘制耗时（毫秒，不含布局）。
        """
        now = self._clock() if timestamp is None else float(timestamp)
        last = self._last_timestamp
        interval_ms = 0.0 if last is None else max(0.0, (now - last) * 1000.0)
        self._samples.append(
            FrameSample(
                timestamp=now,
                interval_ms=interval_ms,
                duration_ms=max(0.0, float(duration_ms)),
                layout_ms=max(0.0, float(layout_ms)),
                render_ms=max(0.0, float(render_ms)),
            )
        )
        self._last_timestamp = now

    def record_event(self, duration_ms: float, timestamp: Optional[float] = None) -> None:
        """记录一次事件处理耗时（仅在性能观测开启时由 Window 调用）。"""
        now = self._clock() if timestamp is None else float(timestamp)
        self._events.append((now, max(0.0, float(duration_ms))))

    def reset(self) -> None:
        """清空样本（重新开始统计）。"""
        self._samples.clear()
        self._events.clear()
        self._last_timestamp = None

    @property
    def sample_count(self) -> int:
        """当前缓冲中的帧数。"""
        return len(self._samples)

    # ==================== 快照 ====================

    def snapshot(
        self,
        now: Optional[float] = None,
        window_seconds: float = DEFAULT_WINDOW_SECONDS,
        *,
        idle_as_stall: bool = False,
    ) -> FrameSnapshot:
        """计算最近 ``window_seconds`` 的帧统计。

        Args:
            now: 当前时间（秒）；None 时读取 ``clock()``。测试可显式传入。
            window_seconds: 统计窗口（秒），至少 0.05。
            idle_as_stall: 把「超过空闲阈值没有新帧」视为卡顿而非空闲。性能浮层可见
                时本来就应持续出帧，长时间无帧是冻结而非用户空闲——此时返回
                ``fps=0`` / ``idle=False``（并计入 jank / dropped），让波动图画出
                红色下探；没有历史帧（启动首帧）仍按空闲处理。
        """
        target = self._target_fps
        if not self._samples:
            return FrameSnapshot.empty(target)

        current = self._clock() if now is None else float(now)
        idle = (current - self._samples[-1].timestamp) > IDLE_GAP_SECONDS
        window = max(0.05, float(window_seconds))
        start = current - window
        recent = [sample for sample in self._samples if sample.timestamp >= start]

        event_rate, event_p50, event_p95 = self._event_stats(current, window)

        if idle:
            if idle_as_stall and len(self._samples) >= 2:
                # 持续出帧的观察者（性能浮层）遇到长间隔 = 掉帧 / 冻结，
                # 返回一次 0 FPS 样本，避免被波动图当成"用户空闲"留白。
                last = self._samples[-1]
                target_interval = 1000.0 / target
                # 冻结时长 = 距最后一帧的间隔（首帧间隔为 0 时也成立）
                stall_ms = max(last.interval_ms, (current - last.timestamp) * 1000.0)
                return FrameSnapshot(
                    fps=0.0,
                    target_fps=target,
                    frame_time_ms=0.0,
                    p50_ms=last.duration_ms,
                    p95_ms=last.duration_ms,
                    p99_ms=last.duration_ms,
                    max_ms=last.duration_ms,
                    jank_count=1 if stall_ms > target_interval * 1.5 else 0,
                    dropped_frames=max(0, int(round(stall_ms / target_interval)) - 1),
                    samples=1,
                    idle=False,
                    layout_p50_ms=last.layout_ms,
                    layout_p95_ms=last.layout_ms,
                    render_p50_ms=last.render_ms,
                    render_p95_ms=last.render_ms,
                    event_rate=event_rate,
                    event_p50_ms=event_p50,
                    event_p95_ms=event_p95,
                )
            return FrameSnapshot(
                fps=0.0,
                target_fps=target,
                frame_time_ms=0.0,
                p50_ms=0.0,
                p95_ms=0.0,
                p99_ms=0.0,
                max_ms=0.0,
                jank_count=0,
                dropped_frames=0,
                samples=len(recent),
                idle=True,
            )

        if len(recent) < 2:
            return FrameSnapshot(
                fps=0.0,
                target_fps=target,
                frame_time_ms=0.0,
                p50_ms=0.0,
                p95_ms=0.0,
                p99_ms=0.0,
                max_ms=0.0,
                jank_count=0,
                dropped_frames=0,
                samples=len(recent),
                idle=True,
            )

        span = max(1e-9, recent[-1].timestamp - recent[0].timestamp)
        fps = min((len(recent) - 1) / span, target * 1.05)
        frame_time_ms = 1000.0 / fps if fps > 0 else 0.0

        durations = [sample.duration_ms for sample in recent]
        target_interval = 1000.0 / target
        intervals = [
            sample.interval_ms
            for sample in recent
            if 0 < sample.interval_ms <= IDLE_GAP_SECONDS * 1000.0
        ]
        jank_count = sum(1 for interval in intervals if interval > target_interval * 1.5)
        dropped_frames = sum(
            max(0, int(round(interval / target_interval)) - 1) for interval in intervals
        )
        layout_values = [sample.layout_ms for sample in recent if sample.layout_ms > 0]
        render_values = [sample.render_ms for sample in recent if sample.render_ms > 0]

        return FrameSnapshot(
            fps=fps,
            target_fps=target,
            frame_time_ms=frame_time_ms,
            p50_ms=_percentile(durations, 0.50),
            p95_ms=_percentile(durations, 0.95),
            p99_ms=_percentile(durations, 0.99),
            max_ms=max(durations),
            jank_count=jank_count,
            dropped_frames=dropped_frames,
            samples=len(recent),
            idle=False,
            layout_p50_ms=_percentile(layout_values, 0.50),
            layout_p95_ms=_percentile(layout_values, 0.95),
            render_p50_ms=_percentile(render_values, 0.50),
            render_p95_ms=_percentile(render_values, 0.95),
            event_rate=event_rate,
            event_p50_ms=event_p50,
            event_p95_ms=event_p95,
        )

    def _event_stats(self, current: float, window: float) -> Tuple[float, float, float]:
        """最近 ``window`` 秒的事件频率与处理耗时（P50 / P95）。"""
        start = current - window
        recent = [duration for timestamp, duration in self._events if timestamp >= start]
        if not recent:
            return (0.0, 0.0, 0.0)
        return (
            len(recent) / window,
            _percentile(recent, 0.50),
            _percentile(recent, 0.95),
        )

    def fps_history(
        self,
        bucket_seconds: float = 0.1,
        duration_seconds: float = 5.0,
        now: Optional[float] = None,
    ) -> List[Optional[float]]:
        """按时间桶回溯最近 ``duration_seconds`` 的 FPS 序列（浮层首帧预填用）。

        每个桶的值为该桶内帧数 / 桶时长；没有帧的桶返回 ``None``（图表留空），
        因此空闲期不会被画成 0 FPS 的"卡死"尖峰。

        Args:
            bucket_seconds: 桶宽（秒），必须 > 0。
            duration_seconds: 回溯总时长（秒）。
            now: 当前时间（秒）；None 时读取 ``clock()``。
        """
        bucket = max(0.01, float(bucket_seconds))
        duration = max(bucket, float(duration_seconds))
        count = max(1, int(round(duration / bucket)))
        current = self._clock() if now is None else float(now)
        start = current - count * bucket

        buckets: List[int] = [0] * count
        for sample in self._samples:
            if sample.timestamp < start or sample.interval_ms <= 0:
                continue
            index = int((sample.timestamp - start) / bucket)
            if 0 <= index < count:
                buckets[index] += 1

        target = float(self._target_fps) * 1.05
        history: List[Optional[float]] = []
        for frames in buckets:
            history.append(min(frames / bucket, target) if frames > 0 else None)
        return history


def _percentile(samples: Sequence[float], q: float) -> float:
    """线性插值分位数（与 numpy.percentile 默认 'linear' 一致）。"""
    if not samples:
        return 0.0
    ordered = sorted(samples)
    n = len(ordered)
    if n == 1:
        return ordered[0]
    rank = (n - 1) * q
    lo = int(rank)
    hi = min(lo + 1, n - 1)
    frac = rank - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


__all__ = ["FrameMetrics", "FrameSample", "FrameSnapshot"]
