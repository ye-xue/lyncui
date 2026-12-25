import pytest

from lyncui.ui import BoxConstraints, Progress


class TestProgress:
    def test_default(self):
        p = Progress()
        assert p.percent == 0
        assert p.indeterminate is False
        assert p.type.value == "line"
        assert p.show_info is True

    def test_with_value(self):
        p = Progress(percent=50)
        assert p.percent == 50

    def test_percentage(self):
        p = Progress(percent=50)
        assert p.percent == 50.0

    def test_value_clamped(self):
        p = Progress(percent=150)
        assert p.percent == 100
        p2 = Progress(percent=-10)
        assert p2.percent == 0

    def test_circle_mode(self):
        p = Progress(percent=50, type="circle")
        assert p.type.value == "circle"

    def test_indeterminate(self):
        p = Progress(indeterminate=True)
        assert p.indeterminate is True

    def test_show_text(self):
        p = Progress(percent=75, show_info=True)
        assert p.show_info is True

    def test_default_bar_height(self):
        from lyncui.ui._metrics import progress_metrics
        from lyncui.ui.enums import ComponentSize

        p = Progress()
        assert p.bar_height is None
        assert p.effective_bar_height == progress_metrics(ComponentSize.MEDIUM)["bar_height"]

    def test_custom_bar_height(self):
        p = Progress(bar_height=20)
        assert p.bar_height == 20
        assert p.effective_bar_height == 20

    def test_default_circle_size(self):
        from lyncui.ui._metrics import progress_metrics
        from lyncui.ui.enums import ComponentSize

        p = Progress(type="circle")
        assert p.circle_size is None
        assert p.effective_circle_size == progress_metrics(ComponentSize.MEDIUM)["circle_size"]

    def test_custom_circle_size(self):
        p = Progress(type="circle", circle_size=120)
        assert p.circle_size == 120
        assert p.effective_circle_size == 120

    def test_layout_bar(self):
        p = Progress(percent=50)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = p.layout(constraints)
        assert w > 0
        assert h > 0

    def test_layout_circle(self):
        p = Progress(percent=50, type="circle")
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = p.layout(constraints)
        assert w > 0
        assert h > 0

    def test_value_setter(self):
        p = Progress(percent=0)
        p.percent = 80
        assert p.percent == 80

    def test_value_setter_clamped(self):
        p = Progress(percent=0)
        p.percent = 200
        assert p.percent == 100


class TestProgressDashboardAndFormat:
    def test_dashboard_type(self):
        p = Progress(percent=60, type="dashboard")
        assert p.type.value == "dashboard"
        assert p.get_preferred_size() == (p.effective_circle_size, p.effective_circle_size)

    def test_dashboard_rejects_indeterminate(self):
        with pytest.raises(ValueError):
            Progress(type="dashboard", indeterminate=True)

    def test_format_validation(self):
        with pytest.raises(ValueError):
            Progress(format="not-callable")

    @pytest.mark.parametrize("progress_type", ["line", "circle", "dashboard"])
    def test_format_text_rendered(self, headless_runner, progress_type):
        from lyncui.ui import Window

        p = Progress(percent=37.5, type=progress_type, format=lambda v: f"{v:.1f} 分")
        win = Window(title="progress", width=400, height=300, child=p)
        runner = headless_runner(win)
        try:
            ctx = runner.pump_frame()
            assert "37.5 分" in ctx.texts()
        finally:
            runner.teardown()

    def test_default_text_without_format(self, headless_runner):
        from lyncui.ui import Window

        p = Progress(percent=75)
        win = Window(title="progress", width=400, height=300, child=p)
        runner = headless_runner(win)
        try:
            ctx = runner.pump_frame()
            assert "75%" in ctx.texts()
        finally:
            runner.teardown()

    def test_format_runtime_update(self, headless_runner):
        from lyncui.ui import Window

        p = Progress(percent=20)
        win = Window(title="progress", width=400, height=300, child=p)
        runner = headless_runner(win)
        try:
            runner.pump_frame()
            p.format = lambda v: "完成"
            ctx = runner.pump_frame()
            assert "完成" in ctx.texts()
        finally:
            runner.teardown()


class TestProgressIndeterminateRendering:
    def _render(self, progress):
        from ._spy_context import SpyContext

        ctx = SpyContext()
        progress.render(ctx)
        return [c for c in ctx.calls if c["method"] == "draw_rectangle"]

    @pytest.mark.parametrize("drawn_x", [-50, -1, 0, 100, 140, 180, 199])
    def test_indicator_clamped_inside_track(self, drawn_x):
        p = Progress(indeterminate=True)
        p.layout(BoxConstraints(0, 400, 0, 100))
        bar_width = p.width * 0.3
        p._anim_offset = drawn_x + bar_width
        _track, indicator = self._render(p)
        x = indicator["rect"].x
        w = indicator["rect"].width
        assert x >= 0
        assert x + w <= p.width + 1e-6
        assert indicator["radius"] <= p.effective_bar_height / 2

    def test_indicator_fully_rounded_mid_track(self):
        p = Progress(indeterminate=True)
        p.layout(BoxConstraints(0, 400, 0, 100))
        bar_width = p.width * 0.3
        p._anim_offset = 100 + bar_width
        _track, indicator = self._render(p)
        assert indicator["rect"].width == pytest.approx(bar_width)
        assert indicator["radius"] == p.effective_bar_height / 2


class TestProgressCircleFull:
    def test_circle_100_requests_full_sweep(self):
        from ._spy_context import SpyContext

        p = Progress(percent=100, type="circle", show_info=False)
        p.layout(BoxConstraints(0, 400, 0, 400))
        ctx = SpyContext()
        p.render(ctx)
        arcs = [c for c in ctx.calls if c["method"] == "draw_arc"]
        assert arcs and arcs[0]["sweep_angle"] == pytest.approx(360)
