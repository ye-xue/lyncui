"""PerformanceOverlay / window.perf_overlay 测试。

覆盖：服务懒创建与显隐、四角停靠、关闭按钮命中与回调、帧指标采集、
浮层采样、隐藏暂停、小窗口约束、窗口销毁清理。
"""

import pytest

from lyncui.core.animation import AnimationFrame
from lyncui.core.events import EventType
from lyncui.ui import PerformanceOverlay, PerfOverlayCorner, Window


def _make_window(headless_runner, width=400, height=300):
    win = Window(title="Perf", width=width, height=height)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestService:
    def test_lazy_creation(self, headless_runner):
        win, runner = _make_window(headless_runner)

        assert win.perf_overlay.view is None
        assert win.perf_overlay.is_visible is False

        overlay = win.perf_overlay.show()
        runner.pump_frame()

        assert win.perf_overlay.view is overlay
        assert win.perf_overlay.is_visible is True
        assert overlay.visible is True
        assert overlay.width > 0
        assert overlay.height > 0

    def test_show_is_idempotent(self, headless_runner):
        win, runner = _make_window(headless_runner)
        first = win.perf_overlay.show()
        runner.pump_frame()
        second = win.perf_overlay.show()
        runner.pump_frame()

        assert first is second
        assert len(win.overlays) == 1

    def test_toggle_and_hide(self, headless_runner):
        win, runner = _make_window(headless_runner)

        win.perf_overlay.toggle()
        runner.pump_frame()
        assert win.perf_overlay.is_visible is True

        win.perf_overlay.toggle()
        runner.pump_frame()
        assert win.perf_overlay.is_visible is False

        win.perf_overlay.show()
        runner.pump_frame()
        win.perf_overlay.hide()
        runner.pump_frame()
        assert win.perf_overlay.is_visible is False

    def test_rejects_invalid_target_fps(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        with pytest.raises(ValueError):
            win.perf_overlay.show(target_fps=0)

    def test_target_fps_override(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.perf_overlay.show(target_fps=120)
        runner.pump_frame()

        assert win.perf_overlay.target_fps == 120
        assert win.frame_metrics.target_fps == 120
        assert win.perf_overlay.view is not None
        assert win.perf_overlay.view.snapshot.target_fps == 120


class TestPlacement:
    def test_top_right(self, headless_runner):
        win, runner = _make_window(headless_runner)
        overlay = win.perf_overlay.show()
        runner.pump_frame()

        assert overlay.offset_x + overlay.width == pytest.approx(win.width - 8)
        assert overlay.offset_y == pytest.approx(8)

    @pytest.mark.parametrize(
        "corner",
        [
            PerfOverlayCorner.TOP_LEFT,
            PerfOverlayCorner.TOP_RIGHT,
            PerfOverlayCorner.BOTTOM_LEFT,
            PerfOverlayCorner.BOTTOM_RIGHT,
        ],
    )
    def test_four_corners_stay_inside_window(self, headless_runner, corner):
        win, runner = _make_window(headless_runner)
        overlay = win.perf_overlay.show()
        overlay.corner = corner
        runner.pump_frame()

        assert overlay.offset_x >= 0
        assert overlay.offset_y >= 0
        assert overlay.offset_x + overlay.width <= win.width
        assert overlay.offset_y + overlay.height <= win.height

        if corner in (PerfOverlayCorner.TOP_LEFT, PerfOverlayCorner.BOTTOM_LEFT):
            assert overlay.offset_x == pytest.approx(8)
        else:
            assert overlay.offset_x + overlay.width == pytest.approx(win.width - 8)
        if corner in (PerfOverlayCorner.TOP_LEFT, PerfOverlayCorner.TOP_RIGHT):
            assert overlay.offset_y == pytest.approx(8)
        else:
            assert overlay.offset_y + overlay.height == pytest.approx(win.height - 8)

    def test_corner_accepts_string(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        overlay = PerformanceOverlay(corner="bottomLeft")
        assert overlay.corner is PerfOverlayCorner.BOTTOM_LEFT

    def test_small_window_constrains_overlay(self, headless_runner):
        win, runner = _make_window(headless_runner, width=120, height=100)
        overlay = win.perf_overlay.show()
        runner.pump_frame()

        assert overlay.width <= win.width
        assert overlay.height <= win.height
        assert overlay.offset_x + overlay.width <= win.width
        assert overlay.offset_y + overlay.height <= win.height


class TestCloseButton:
    def test_click_closes_and_invokes_callback(self, headless_runner):
        win, runner = _make_window(headless_runner)
        overlay = win.perf_overlay.show()
        runner.pump_frame()

        closed = []
        overlay.on_close = lambda: closed.append(True)
        hit = overlay._close_hit_rect()
        runner.click(
            int(overlay.offset_x + hit.x + hit.width / 2),
            int(overlay.offset_y + hit.y + hit.height / 2),
        )

        assert overlay.visible is False
        assert win.perf_overlay.is_visible is False
        assert closed == [True]

    def test_click_outside_close_keeps_overlay(self, headless_runner):
        win, runner = _make_window(headless_runner)
        overlay = win.perf_overlay.show()
        runner.pump_frame()

        runner.click(int(overlay.offset_x + 10), int(overlay.offset_y + 60))

        assert overlay.visible is True


class TestFrameSampling:
    def test_frame_metrics_are_on_demand(self, headless_runner):
        win, runner = _make_window(headless_runner)
        for _ in range(4):
            runner.pump_frame()

        # 未显示浮层、未开启统计：默认不采样（零每帧开销）
        assert win.frame_metrics.sample_count == 0

        win.enable_frame_metrics(True)
        for _ in range(4):
            runner.pump_frame()
        assert win.frame_metrics.sample_count >= 4
        snapshot = win.frame_metrics.snapshot()
        assert snapshot.samples > 0
        assert snapshot.p50_ms >= 0

        before = win.frame_metrics.sample_count
        win.enable_frame_metrics(False)
        runner.pump_frame()
        assert win.frame_metrics.sample_count == before

    def test_overlay_samples_snapshot_and_history(self, headless_runner):
        win, runner = _make_window(headless_runner)
        overlay = win.perf_overlay.show()
        runner.pump_frame()

        # 注入稳定的 10 FPS 历史（模拟低帧率场景），再用假时钟触发一次采样
        win.frame_metrics.reset()
        base = 1000.0
        for index in range(11):
            win.frame_metrics.record_frame(3.0, timestamp=base + index * 0.1)
        overlay._clock = lambda: base + 1.0
        overlay.on_animation_frame(AnimationFrame(timestamp=base + 1.0, delta_time=0.016))

        snapshot = overlay.snapshot
        assert 9.0 <= snapshot.fps <= 11.0
        assert snapshot.jank_count > 0
        assert len(overlay._history) == overlay.HISTORY_POINTS
        assert overlay._history[-1] is not None

    def test_long_frame_gap_is_charted_as_stall(self, headless_runner):
        win, runner = _make_window(headless_runner)
        overlay = win.perf_overlay.show()
        runner.pump_frame()

        win.frame_metrics.reset()
        win.frame_metrics.record_frame(3.0, timestamp=1000.0)
        win.frame_metrics.record_frame(3.0, timestamp=1000.016)
        overlay._clock = lambda: 1001.0
        overlay._last_sample_at = None
        overlay._sampled_once = True
        overlay.on_animation_frame(AnimationFrame(timestamp=1001.0, delta_time=0.016))

        assert overlay.snapshot.idle is False
        assert overlay.snapshot.fps == 0.0
        assert overlay.snapshot.jank_count >= 1
        assert overlay._history[-1] == 0.0

    def test_hidden_overlay_pauses_animation(self, headless_runner):
        win, runner = _make_window(headless_runner)
        overlay = win.perf_overlay.show()
        runner.pump_frame()
        assert overlay.is_animation_active() is True
        assert overlay.is_animation_paused() is False

        win.perf_overlay.hide()
        runner.pump_frame()

        assert overlay.is_animation_paused() is True
        assert win.animation_manager.has_active_animations() is False

    def test_no_timers_used(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.perf_overlay.show()
        runner.pump_frame()

        assert win.timer_manager.get_active_timer_count() == 0

    def test_render_output_contains_metrics(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.perf_overlay.show()
        ctx = runner.pump_frame()

        texts = ctx.texts()
        for label in (
            "PERF",
            "FPS",
            "FRAME",
            "CPU",
            "LAYOUT",
            "DRAW",
            "EVENT",
            "EVT/s",
            "ANIM",
            "LAYERS",
            "P95",
            "JANK",
            "DROP",
            "QUEUE",
        ):
            assert label in texts
        assert any("Hz" in text for text in texts)

    def test_probe_enabled_only_while_visible(self, headless_runner):
        win, runner = _make_window(headless_runner)
        assert win._frame_probe_enabled is False

        overlay = win.perf_overlay.show()
        runner.pump_frame()
        assert win._frame_probe_enabled is True

        overlay.hide()
        runner.pump_frame()
        assert win._frame_probe_enabled is False

    def test_stage_timings_and_event_rate_collected(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.perf_overlay.show()
        runner.pump_frame()
        runner.pump_frame()

        snapshot = win.frame_metrics.snapshot()
        assert snapshot.layout_p50_ms > 0
        assert snapshot.render_p50_ms > 0

        runner.click(50, 250)  # 浮层之外：产生 MOUSE_DOWN / MOUSE_UP
        snapshot = win.frame_metrics.snapshot()
        assert snapshot.event_rate > 0
        assert snapshot.event_p50_ms >= 0

    def test_runtime_metrics_sampled(self, headless_runner):
        win, runner = _make_window(headless_runner)
        overlay = win.perf_overlay.show()
        runner.pump_frame()

        overlay._sample_runtime_metrics()

        assert overlay._active_animations >= 1  # 浮层自身的驱动动画
        assert overlay._layers >= 2  # 内容层 + 浮层
        assert overlay._queue_size >= 0


class TestLifecycle:
    def test_window_unmount_disposes_service(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.perf_overlay.show()
        runner.pump_frame()

        runner.teardown()
        win.unmount()

        assert win._perf_probe_count == 0
        with pytest.raises(RuntimeError):
            _ = win.perf_overlay

    def test_window_level_key_listener_is_not_required(self, headless_runner):
        """性能浮层不绑定全局快捷键，显隐只走服务 API（避免吞应用按键）。"""
        win, runner = _make_window(headless_runner)
        overlay = win.perf_overlay.show()
        runner.pump_frame()

        runner.dispatch_key(EventType.KEY_DOWN, 0x7B)  # F12

        assert overlay.visible is True
