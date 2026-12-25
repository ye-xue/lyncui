"""FrameMetrics（实时性能浮层数据源）单元测试。

覆盖：FPS 窗口计算、空闲归零、帧耗时 / 分位数、卡顿与丢帧计数、
环形缓冲容量、重置与参数校验。
"""

import pytest

from lyncui.core.frame_metrics import FrameMetrics


class _Clock:
    """可推进的假时钟（避免测试依赖真实墙钟）。"""

    def __init__(self, now: float = 0.0):
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _record_steady(metrics: FrameMetrics, clock: _Clock, frames: int, fps: int = 60, duration_ms: float = 4.0):
    interval = 1.0 / fps
    for _ in range(frames):
        metrics.record_frame(duration_ms=duration_ms, timestamp=clock.now)
        clock.advance(interval)


class TestSnapshot:
    def test_empty(self):
        metrics = FrameMetrics()
        snapshot = metrics.snapshot()
        assert snapshot.idle is True
        assert snapshot.fps == 0.0
        assert snapshot.samples == 0

    def test_single_frame_has_no_rate(self):
        clock = _Clock()
        metrics = FrameMetrics(clock=clock)
        metrics.record_frame(5.0, timestamp=clock.now)

        snapshot = metrics.snapshot(now=clock.now)

        assert snapshot.idle is True
        assert snapshot.fps == 0.0
        assert snapshot.samples == 1

    def test_steady_60fps(self):
        clock = _Clock()
        metrics = FrameMetrics(clock=clock)
        _record_steady(metrics, clock, frames=61)

        snapshot = metrics.snapshot(now=clock.now)

        assert snapshot.idle is False
        assert 59.0 <= snapshot.fps <= 61.0
        assert 16.0 <= snapshot.frame_time_ms <= 17.0
        assert snapshot.p50_ms == pytest.approx(4.0)
        assert snapshot.jank_count == 0
        assert snapshot.dropped_frames == 0

    def test_idle_after_gap_resets_rate_and_jank(self):
        clock = _Clock()
        metrics = FrameMetrics(clock=clock)
        _record_steady(metrics, clock, frames=20)
        clock.advance(1.0)

        snapshot = metrics.snapshot(now=clock.now)

        assert snapshot.idle is True
        assert snapshot.fps == 0.0
        assert snapshot.jank_count == 0
        assert snapshot.samples == 0

    def test_jank_and_dropped_frames(self):
        clock = _Clock()
        metrics = FrameMetrics(clock=clock)
        metrics.record_frame(4.0, timestamp=clock.now)
        # 一帧 50ms（60Hz 下约丢 2 帧），随后恢复
        clock.advance(0.05)
        for _ in range(20):
            metrics.record_frame(4.0, timestamp=clock.now)
            clock.advance(1.0 / 60.0)

        snapshot = metrics.snapshot(now=clock.now)

        assert snapshot.jank_count >= 1
        assert snapshot.dropped_frames >= 1

    def test_percentiles_and_max(self):
        clock = _Clock()
        metrics = FrameMetrics(clock=clock)
        for index in range(50):
            metrics.record_frame(float(index + 1), timestamp=clock.now)
            clock.advance(0.01)

        snapshot = metrics.snapshot(now=clock.now)

        assert snapshot.p50_ms < snapshot.p95_ms <= snapshot.p99_ms <= snapshot.max_ms
        assert snapshot.max_ms == pytest.approx(50.0)

    def test_idle_can_be_treated_as_stall(self):
        clock = _Clock()
        metrics = FrameMetrics(clock=clock)
        metrics.record_frame(4.0, timestamp=clock.now)
        clock.advance(0.5)
        metrics.record_frame(4.0, timestamp=clock.now)
        clock.advance(1.0)

        idle = metrics.snapshot(now=clock.now)
        stall = metrics.snapshot(now=clock.now, idle_as_stall=True)

        assert idle.idle is True and idle.fps == 0.0
        assert stall.idle is False and stall.fps == 0.0
        assert stall.jank_count >= 1
        assert stall.dropped_frames >= 1

    def test_rate_is_capped_at_target(self):
        clock = _Clock()
        metrics = FrameMetrics(clock=clock, target_fps=60)
        # 背靠背记录（模拟 headless 集中 pump）：不应显示几千 FPS
        for _ in range(30):
            metrics.record_frame(1.0, timestamp=clock.now)
            clock.advance(0.0001)

        snapshot = metrics.snapshot(now=clock.now)

        assert snapshot.fps <= 60 * 1.05 + 1e-6


class TestStageAndEventMetrics:
    def test_stage_timings_use_only_frames_that_measured(self):
        clock = _Clock()
        metrics = FrameMetrics(clock=clock)
        for index in range(10):
            metrics.record_frame(
                5.0,
                timestamp=clock.now,
                layout_ms=1.0 if index % 2 == 0 else 0.0,
                render_ms=2.0,
            )
            clock.advance(0.016)

        snapshot = metrics.snapshot(now=clock.now)

        assert snapshot.layout_p50_ms == pytest.approx(1.0)
        assert snapshot.layout_p95_ms == pytest.approx(1.0)
        assert snapshot.render_p50_ms == pytest.approx(2.0)
        assert snapshot.render_p95_ms == pytest.approx(2.0)

    def test_event_rate_and_percentiles(self):
        clock = _Clock()
        metrics = FrameMetrics(clock=clock)
        for _index in range(11):
            timestamp = clock.now
            metrics.record_frame(4.0, timestamp=timestamp)
            metrics.record_event(0.75, timestamp=timestamp)
            clock.advance(0.1)

        snapshot = metrics.snapshot(now=clock.now)

        # 窗口 [0.1, 1.1] 内 10 个事件（t=0.1..1.0），1 秒窗口 → 10/s
        assert snapshot.event_rate == pytest.approx(10.0)
        assert snapshot.event_p50_ms == pytest.approx(0.75)
        assert snapshot.event_p95_ms == pytest.approx(0.75)

    def test_no_events_reports_zero(self):
        clock = _Clock()
        metrics = FrameMetrics(clock=clock)
        _record_steady(metrics, clock, frames=10)

        snapshot = metrics.snapshot(now=clock.now)

        assert snapshot.event_rate == 0.0
        assert snapshot.event_p50_ms == 0.0
        assert snapshot.event_p95_ms == 0.0

    def test_reset_clears_events(self):
        clock = _Clock()
        metrics = FrameMetrics(clock=clock)
        metrics.record_event(2.0, timestamp=clock.now)
        _record_steady(metrics, clock, frames=5)

        metrics.reset()
        snapshot = metrics.snapshot(now=clock.now)

        assert snapshot.event_rate == 0.0


class TestBufferAndReset:
    def test_capacity_is_bounded(self):
        clock = _Clock()
        metrics = FrameMetrics(clock=clock, capacity=10)
        _record_steady(metrics, clock, frames=30)

        assert metrics.sample_count == 10

    def test_reset_clears_samples_and_rate(self):
        clock = _Clock()
        metrics = FrameMetrics(clock=clock)
        _record_steady(metrics, clock, frames=20)

        metrics.reset()

        assert metrics.sample_count == 0
        assert metrics.snapshot(now=clock.now).fps == 0.0

    def test_target_fps_validation(self):
        metrics = FrameMetrics()
        with pytest.raises(ValueError):
            FrameMetrics(target_fps=0)
        with pytest.raises(ValueError):
            metrics.set_target_fps(-1)

    def test_set_target_updates_snapshot_target(self):
        metrics = FrameMetrics(target_fps=60)
        metrics.set_target_fps(144)
        assert metrics.snapshot().target_fps == 144


class TestHistory:
    def test_history_buckets(self):
        clock = _Clock()
        metrics = FrameMetrics(clock=clock)
        _record_steady(metrics, clock, frames=120)

        history = metrics.fps_history(bucket_seconds=0.1, duration_seconds=1.0, now=clock.now)

        assert len(history) == 10
        recent = [value for value in history[-5:] if value is not None]
        assert recent
        assert all(50.0 <= value <= 61.0 for value in recent)

    def test_history_empty_buckets_are_none(self):
        clock = _Clock(now=10.0)
        metrics = FrameMetrics(clock=clock)
        _record_steady(metrics, clock, frames=5)

        history = metrics.fps_history(bucket_seconds=0.1, duration_seconds=1.0, now=clock.now)

        assert history[0] is None
        assert any(value is not None for value in history)
