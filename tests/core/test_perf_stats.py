"""测试 PerfStats 性能统计收集器"""

import pytest

from lyncui.core.perf_stats import PerfStats


class TestPerfStats:
    def test_default_state(self):
        ps = PerfStats()
        assert ps.render_stats["frame_count"] == 0
        assert ps.layout_stats["layout_count"] == 0
        assert ps.event_stats["event_count"] == 0
        assert ps.animation_stats["frame_count"] == 0

    def test_record_render_frame(self):
        ps = PerfStats()
        ps.record_render_frame(16.5, {"layout": 5.0, "paint": 8.0})
        assert ps.render_stats["frame_count"] == 1
        assert ps.render_stats["total_time"] == 16.5
        assert ps.render_stats["min_time"] == 16.5
        assert ps.render_stats["max_time"] == 16.5

    def test_record_render_frame_multiple(self):
        ps = PerfStats()
        ps.record_render_frame(10.0, {})
        ps.record_render_frame(20.0, {})
        ps.record_render_frame(15.0, {})
        assert ps.render_stats["frame_count"] == 3
        assert ps.render_stats["total_time"] == 45.0
        assert ps.render_stats["min_time"] == 10.0
        assert ps.render_stats["max_time"] == 20.0

    def test_record_render_frame_stages(self):
        ps = PerfStats()
        ps.record_render_frame(20.0, {"layout": 5.0, "paint": 10.0})
        ps.record_render_frame(30.0, {"layout": 8.0, "paint": 15.0})

        layout_stage = ps.render_stats["stages"]["layout"]
        assert layout_stage["count"] == 2
        assert layout_stage["total"] == 13.0
        assert layout_stage["min"] == 5.0
        assert layout_stage["max"] == 8.0

    def test_record_render_frame_with_component_times(self):
        ps = PerfStats()
        ps.record_render_frame(
            20.0, {}, component_times={"Button": {"count": 2, "total": 5.0}, "Text": {"count": 1, "total": 3.0}}
        )
        assert ps._component_stats["Button"]["count"] == 2
        assert ps._component_stats["Text"]["total"] == 3.0

    def test_record_layout(self):
        ps = PerfStats()
        ps.record_layout(3.5, 5)
        assert ps.layout_stats["layout_count"] == 1
        assert ps.layout_stats["total_time"] == 3.5
        assert ps.layout_stats["min_time"] == 3.5
        assert ps.layout_stats["max_time"] == 3.5
        assert ps.layout_stats["components_layouted"] == 5

    def test_record_layout_multiple(self):
        ps = PerfStats()
        ps.record_layout(2.0, 1)
        ps.record_layout(4.0, 3)
        assert ps.layout_stats["layout_count"] == 2
        assert ps.layout_stats["total_time"] == 6.0
        assert ps.layout_stats["components_layouted"] == 4

    def test_record_event(self):
        ps = PerfStats()
        ps.record_event("click", 1.5)
        assert ps.event_stats["event_count"] == 1
        assert ps.event_stats["total_time"] == 1.5

    def test_record_event_by_type(self):
        ps = PerfStats()
        ps.record_event("click", 1.0)
        ps.record_event("click", 2.0)
        ps.record_event("keydown", 0.5)
        assert ps.event_stats["by_type"]["click"]["count"] == 2
        assert ps.event_stats["by_type"]["click"]["total_time"] == 3.0
        assert ps.event_stats["by_type"]["keydown"]["count"] == 1

    def test_record_animation_frame(self):
        ps = PerfStats()
        ps.record_animation_frame(5.0, 3)
        assert ps.animation_stats["frame_count"] == 1
        assert ps.animation_stats["total_time"] == 5.0
        assert ps.animation_stats["active_animations"] == 3

    def test_get_render_summary_when_no_data(self):
        ps = PerfStats()
        assert ps.get_render_summary() == {}

    def test_get_render_summary(self):
        ps = PerfStats()
        ps.record_render_frame(10.0, {"layout": 4.0})
        ps.record_render_frame(20.0, {"layout": 6.0})

        summary = ps.get_render_summary()
        assert summary["frames"] == 2
        assert summary["avg_frame_time"] == 15.0
        assert summary["min_frame_time"] == 10.0
        assert summary["max_frame_time"] == 20.0
        assert "fps" in summary
        assert summary["fps"] == 1000.0 / 15.0

    def test_get_render_summary_with_stages(self):
        ps = PerfStats()
        ps.record_render_frame(20.0, {"layout": 5.0, "paint": 10.0})

        summary = ps.get_render_summary()
        assert "stages" in summary
        assert summary["stages"]["layout"]["avg"] == 5.0
        assert summary["stages"]["paint"]["avg"] == 10.0

    def test_get_layout_summary_when_no_data(self):
        ps = PerfStats()
        assert ps.get_layout_summary() == {}

    def test_get_layout_summary(self):
        ps = PerfStats()
        ps.record_layout(3.0, 5)
        ps.record_layout(5.0, 3)

        summary = ps.get_layout_summary()
        assert summary["layout_count"] == 2
        assert summary["avg_layout_time"] == 4.0
        assert summary["min_layout_time"] == 3.0
        assert summary["max_layout_time"] == 5.0
        assert summary["total_layout_time"] == 8.0
        assert summary["components_layouted"] == 8

    def test_get_event_summary_when_no_data(self):
        ps = PerfStats()
        assert ps.get_event_summary() == {}

    def test_get_event_summary(self):
        ps = PerfStats()
        ps.record_event("click", 2.0)
        ps.record_event("click", 4.0)

        summary = ps.get_event_summary()
        assert summary["event_count"] == 2
        assert summary["avg_event_time"] == 3.0
        assert summary["total_event_time"] == 6.0
        assert "by_type" in summary
        assert summary["by_type"]["click"]["count"] == 2

    def test_get_animation_summary_when_no_data(self):
        ps = PerfStats()
        assert ps.get_animation_summary() == {}

    def test_get_animation_summary(self):
        ps = PerfStats()
        ps.record_animation_frame(3.0, 2)
        ps.record_animation_frame(5.0, 1)

        summary = ps.get_animation_summary()
        assert summary["animation_frames"] == 2
        assert summary["avg_update_time"] == 4.0
        assert summary["total_animation_time"] == 8.0
        assert summary["current_active"] == 1

    def test_print_frame_report_does_not_crash(self):
        ps = PerfStats(print_interval=1)
        ps.print_frame_report(
            {
                "render_count": 5,
                "get_window_size": 1.0,
                "begin_paint": 0.5,
                "clear_background": 0.3,
                "layout": 3.0,
                "render_components": 8.0,
                "end_paint": 0.2,
                "total": 15.0,
            },
            component_times={
                "Button": {"count": 2, "total": 3.0},
                "Text": {"count": 1, "total": 1.5},
            },
        )

    def test_print_frame_report_respects_interval(self):
        ps = PerfStats(print_interval=3)
        ps.print_frame_report({"total": 10.0})
        ps.print_frame_report({"total": 10.0})
        assert ps._frame_count == 2

    def test_print_full_report_does_not_crash(self):
        ps = PerfStats()
        ps.record_render_frame(16.5, {"layout": 5.0, "paint": 8.0})
        ps.record_layout(3.0, 5)
        ps.record_event("click", 1.5)
        ps.record_animation_frame(4.0, 2)
        ps.print_full_report()


class TestPerfStatsPercentiles:
    """分位数（P50/P95/P99）与样本缓冲测试。"""

    def test_percentile_linear_interpolation(self):
        samples = [10.0, 20.0, 30.0, 40.0]
        assert PerfStats._percentile(samples, 0.0) == 10.0
        assert PerfStats._percentile(samples, 0.5) == 25.0
        assert PerfStats._percentile(samples, 1.0) == 40.0

    def test_percentile_single_and_empty(self):
        assert PerfStats._percentile([], 0.95) == 0.0
        assert PerfStats._percentile([7.5], 0.95) == 7.5

    def test_percentile_p95_known_series(self):
        samples = [float(i) for i in range(1, 101)]  # 1..100
        assert PerfStats._percentile(samples, 0.95) == pytest.approx(95.05)

    def test_render_summary_includes_percentiles(self):
        ps = PerfStats()
        ps.record_render_frame(10.0, {})
        ps.record_render_frame(20.0, {})
        ps.record_render_frame(30.0, {})

        summary = ps.get_render_summary()
        assert summary["p50_frame_time"] == 20.0
        assert summary["p95_frame_time"] == pytest.approx(29.0)
        assert summary["p99_frame_time"] == pytest.approx(29.8)

    def test_layout_summary_includes_percentiles(self):
        ps = PerfStats()
        ps.record_layout(2.0, 1)
        ps.record_layout(6.0, 1)

        summary = ps.get_layout_summary()
        assert summary["p50_layout_time"] == 4.0
        assert summary["p95_layout_time"] == pytest.approx(5.8)

    def test_layout_samples_from_render_frames_skip_zero(self):
        """重绘帧（layout=0）不参与布局分位数，避免稀释布局成本。"""
        ps = PerfStats()
        ps.record_render_frame(10.0, {"layout": 2.0})
        ps.record_render_frame(11.0, {"layout": 0.0})
        ps.record_render_frame(12.0, {"layout": 4.0})

        layout = ps.get_layout_summary()
        assert layout["layout_count"] == 2
        assert layout["total_layout_time"] == 6.0
        assert layout["p50_layout_time"] == 3.0

    def test_percentile_buffer_capacity_keeps_latest(self):
        ps = PerfStats(percentile_buffer_size=3)
        for value in (1.0, 2.0, 3.0, 4.0, 5.0):
            ps.record_render_frame(value, {})

        summary = ps.get_render_summary()
        assert summary["frames"] == 5  # 累计计数不受缓冲影响
        assert summary["p50_frame_time"] == 4.0  # 仅保留最近 3 个样本 [3, 4, 5]

    def test_reset_clears_percentile_samples(self):
        ps = PerfStats()
        ps.record_render_frame(100.0, {"layout": 50.0})
        ps.reset()
        ps.record_render_frame(5.0, {})

        summary = ps.get_render_summary()
        assert summary["frames"] == 1
        assert summary["p95_frame_time"] == 5.0
        assert ps.get_layout_summary() == {}

    def test_layout_summary_empty_when_no_layout_samples(self):
        ps = PerfStats()
        ps.record_render_frame(10.0, {"layout": 0.0})
        assert ps.get_layout_summary() == {}

