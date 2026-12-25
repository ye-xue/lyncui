"""测试 Window.enable_perf_stats 公开 API 与无头统计采集。

覆盖：
- 默认禁用；启用创建 PerfStats 实例；重复启用幂等；禁用释放实例
- 无头驱动多帧后 PerfStats 采集到帧数据与分位数
- 首帧布局 stage 汇入布局统计（layout_count / p95_layout_time）
- 未启用时无任何统计实例（零开销路径）
"""

from lyncui.core.events import EventType
from lyncui.ui import Column, Text, Window


class TestEnablePerfStats:
    def test_disabled_by_default(self):
        win = Window(title="T", width=200, height=150)
        assert win._enable_perf_stats is False
        assert getattr(win, "perf_stats", None) is None

    def test_enable_creates_stats_instance(self):
        win = Window(title="T", width=200, height=150)
        win.enable_perf_stats(True)
        assert win._enable_perf_stats is True
        assert win.perf_stats is not None

    def test_enable_is_idempotent(self):
        win = Window(title="T", width=200, height=150)
        win.enable_perf_stats(True)
        first = win.perf_stats
        win.enable_perf_stats(True)
        assert win.perf_stats is first

    def test_disable_releases_stats(self):
        win = Window(title="T", width=200, height=150)
        win.enable_perf_stats(True)
        win.enable_perf_stats(False)
        assert win._enable_perf_stats is False
        assert win.perf_stats is None


class TestHeadlessPerfCollection:
    def test_frames_recorded_with_percentiles(self, headless_runner):
        win = Window(
            title="T",
            width=300,
            height=200,
            child=Column(children=[Text(text=f"row {i}") for i in range(20)]),
        )
        win.enable_perf_stats(True)
        runner = headless_runner(win)

        for _ in range(5):
            runner.pump_frame()

        summary = win.perf_stats.get_render_summary()
        assert summary["frames"] == 5
        assert summary["p50_frame_time"] > 0
        assert summary["p95_frame_time"] >= summary["p50_frame_time"]

    def test_layout_stage_recorded_on_first_frame(self, headless_runner):
        win = Window(title="T", width=200, height=150, child=Text(text="hello"))
        win.enable_perf_stats(True)
        runner = headless_runner(win)

        runner.pump_frame()

        layout = win.perf_stats.get_layout_summary()
        assert layout["layout_count"] == 1
        assert layout["p95_layout_time"] > 0

    def test_no_stats_when_disabled(self, headless_runner):
        win = Window(title="T", width=200, height=150, child=Text(text="hello"))
        runner = headless_runner(win)

        runner.pump_frame()

        assert getattr(win, "perf_stats", None) is None

    def test_frame_metrics_recording_follows_perf_stats(self, headless_runner):
        win = Window(title="T", width=200, height=150, child=Text(text="hello"))
        runner = headless_runner(win)

        assert win.frame_metrics.sample_count == 0
        win.enable_perf_stats(True)
        runner.pump_frame()
        assert win.frame_metrics.sample_count >= 1

        win.enable_perf_stats(False)
        before = win.frame_metrics.sample_count
        runner.pump_frame()
        assert win.frame_metrics.sample_count == before

    def test_handled_events_are_recorded(self, headless_runner):
        """被正常处理的鼠标/键盘事件也计入统计（回归：提前返回路径曾漏计）"""
        win = Window(title="T", width=300, height=200, child=Text(text="hello"))
        win.enable_perf_stats(True)
        runner = headless_runner(win)
        runner.pump_frame()

        runner.click(50, 15)  # 命中 Text：MOUSE_DOWN / MOUSE_UP 均在鼠标分支提前返回
        runner.dispatch_key(EventType.KEY_DOWN, key_code=65)

        summary = win.perf_stats.get_event_summary()
        assert summary["event_count"] >= 3
        assert summary["by_type"]["EventType.MOUSE_DOWN"]["count"] == 1
        assert summary["by_type"]["EventType.MOUSE_UP"]["count"] == 1
        assert summary["by_type"]["EventType.KEY_DOWN"]["count"] == 1
