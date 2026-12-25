"""Chart 系列形状标记（F-CHART-18 可访问性：颜色不是唯一系列区分）。

审计发现点类图表（折线 / 散点 / 雷达）仅用颜色区分多系列，色觉障碍用户无法辨识。
本组测试覆盖 ``series_symbols``：

- 默认开启：折线 / 雷达 / 散点按系列索引绘制 circle / square / triangle / diamond
  形状标记（图表 0 系列仍为圆点，单系列图表视觉零变化）；
- 图例色块形状与系列标记同步（三角形 / 菱形用 ``draw_polygon``，方形用直角矩形）；
- ``series_symbols=False`` 回退到既有纯圆点 / 圆角色块，无形状图元；
- 形状只影响绘制，不改变首选尺寸与布局结果；
- 柱状 / 饼图保留既有编码（不引入形状，图例色块仍为圆角矩形）。
"""

from __future__ import annotations

from lyncui.ui import BoxConstraints, Chart, Window


def _render(headless_runner, chart: Chart, *, width: int = 420, height: int = 260):
    """把 chart 挂到窗口渲染一帧，返回记录绘制调用的 headless context。"""
    window = Window(title="chart-symbols", width=width, height=height, child=chart)
    runner = headless_runner(window)
    return runner.pump_frame()


def _line_datasets():
    return [
        {"label": "A", "data": [10, 20, 30]},
        {"label": "B", "data": [15, 25, 35]},
        {"label": "C", "data": [20, 30, 40]},
        {"label": "D", "data": [25, 35, 45]},
    ]


def _symbols_off_ellipse_count(series_count: int = 4, points: int = 3) -> int:
    """series_symbols=False 时每个数据点 = 外圈 + 内芯两个椭圆。"""
    return series_count * points * 2


# ==================== 折线图：四种形状 ====================


class TestLineSeriesSymbols:
    def test_default_enabled(self):
        assert Chart().series_symbols is True

    def test_each_series_uses_distinct_shape(self, headless_runner):
        chart = Chart(
            type="line",
            datasets=_line_datasets(),
            labels=["P1", "P2", "P3"],
            legend=False,
        )
        ctx = _render(headless_runner, chart)

        # series 0 = circle：3 点 × (外圈 + 内芯)
        assert ctx.method_count("draw_ellipse") == 6
        # series 0 以外不再绘制椭圆（形状是颜色之外的通道）
        assert ctx.method_count("draw_rectangle") == 0
        # series 1 = square / 2 = triangle / 3 = diamond：均为多边形标记
        polygons = ctx.find_calls("draw_polygon")
        point_counts = [len(call["points"]) for call in polygons]
        assert point_counts.count(3) == 3, "三角形标记应有 3 个顶点"
        assert point_counts.count(4) == 6, "方形 + 菱形标记应为 4 顶点多边形"
        methods = {call["method"] for call in ctx.calls}
        assert {"draw_ellipse", "draw_polygon"} <= methods

    def test_symbols_off_restores_circle_only(self, headless_runner):
        chart = Chart(
            type="line",
            datasets=_line_datasets(),
            labels=["P1", "P2", "P3"],
            legend=False,
            series_symbols=False,
        )
        ctx = _render(headless_runner, chart)

        assert ctx.method_count("draw_ellipse") == _symbols_off_ellipse_count()
        assert ctx.method_count("draw_polygon") == 0
        assert ctx.method_count("draw_rectangle") == 0

    def test_runtime_toggle_changes_next_frame(self, headless_runner):
        chart = Chart(type="line", datasets=_line_datasets(), labels=["P1", "P2", "P3"], legend=False)
        window = Window(title="chart-symbols-toggle", width=420, height=260, child=chart)
        runner = headless_runner(window)
        assert runner.pump_frame().method_count("draw_polygon") == 9

        chart.series_symbols = False
        ctx = runner.pump_frame()
        assert ctx.method_count("draw_polygon") == 0
        assert ctx.method_count("draw_ellipse") == _symbols_off_ellipse_count()


# ==================== 雷达 / 散点 ====================


class TestRadarAndScatterSymbols:
    def test_radar_series_shapes(self, headless_runner):
        chart = Chart(
            type="radar",
            labels=["A", "B", "C"],
            legend=False,
            datasets=[
                {"label": "R1", "data": [10, 20, 30]},
                {"label": "R2", "data": [15, 25, 35]},
                {"label": "R3", "data": [20, 30, 40]},
            ],
        )
        ctx = _render(headless_runner, chart, width=320, height=320)

        assert ctx.method_count("draw_ellipse") == 6  # series 0 circle
        assert ctx.method_count("draw_rectangle") == 0
        # series 1 square（4 顶点）+ series 2 triangle（3 顶点）
        polygons = ctx.find_calls("draw_polygon")
        assert len(polygons) == 6
        assert sorted(len(call["points"]) for call in polygons) == [3, 3, 3, 4, 4, 4]

    def test_scatter_series_shapes(self, headless_runner):
        chart = Chart(
            type="scatter",
            legend=False,
            datasets=[
                {"label": "S1", "data": [{"x": 1, "y": 2}, {"x": 2, "y": 3}]},
                {"label": "S2", "data": [{"x": 2, "y": 4}, {"x": 3, "y": 5}]},
                {"label": "S3", "data": [{"x": 3, "y": 6}, {"x": 4, "y": 7}]},
            ],
        )
        ctx = _render(headless_runner, chart)

        assert ctx.method_count("draw_ellipse") == 2
        assert ctx.method_count("draw_rectangle") == 0
        polygons = ctx.find_calls("draw_polygon")
        assert len(polygons) == 4
        assert sorted(len(call["points"]) for call in polygons) == [3, 3, 4, 4]

    def test_scatter_symbols_off(self, headless_runner):
        chart = Chart(
            type="scatter",
            legend=False,
            series_symbols=False,
            datasets=[
                {"label": "S1", "data": [{"x": 1, "y": 2}]},
                {"label": "S2", "data": [{"x": 2, "y": 3}]},
            ],
        )
        ctx = _render(headless_runner, chart)
        assert ctx.method_count("draw_ellipse") == 2
        assert ctx.method_count("draw_polygon") == 0
        assert ctx.method_count("draw_rectangle") == 0


# ==================== 图例色块形状同步 ====================


class TestLegendSwatchSymbols:
    def test_legend_swatches_follow_series_symbols(self, headless_runner):
        chart = Chart(type="line", datasets=_line_datasets(), labels=["P1", "P2", "P3"], show_dots=False)
        ctx = _render(headless_runner, chart)

        # 图例 4 项：circle + square 为矩形色块，triangle / diamond 为多边形
        assert ctx.method_count("draw_rectangle") == 2
        polygons = ctx.find_calls("draw_polygon")
        assert len(polygons) == 2
        assert sorted(len(call["points"]) for call in polygons) == [3, 4]

    def test_legend_swatches_circle_only_when_disabled(self, headless_runner):
        chart = Chart(
            type="line",
            datasets=_line_datasets(),
            labels=["P1", "P2", "P3"],
            show_dots=False,
            series_symbols=False,
        )
        ctx = _render(headless_runner, chart)
        assert ctx.method_count("draw_rectangle") == 4
        assert ctx.method_count("draw_polygon") == 0

    def test_bar_chart_keeps_existing_encoding(self, headless_runner):
        """柱状图保留既有编码：无形状标记，图例色块仍为圆角矩形。"""
        chart = Chart(
            type="bar",
            labels=["A", "B", "C"],
            datasets=[
                {"label": "B1", "data": [10, 20, 30]},
                {"label": "B2", "data": [15, 25, 35]},
            ],
        )
        ctx = _render(headless_runner, chart)
        assert ctx.method_count("draw_polygon") == 0
        assert ctx.method_count("draw_ellipse") == 0

    def test_pie_chart_legend_unchanged(self, headless_runner):
        chart = Chart(type="pie", data=[10, 20, 30], labels=["A", "B", "C"])
        ctx = _render(headless_runner, chart, width=320, height=320)
        assert ctx.method_count("draw_polygon") == 0


# ==================== 布局不变 ====================


class TestSymbolsLayoutInvariant:
    def test_preferred_size_and_layout_unchanged(self):
        chart_on = Chart(type="line", datasets=_line_datasets(), labels=["P1", "P2", "P3"])
        chart_off = Chart(
            type="line", datasets=_line_datasets(), labels=["P1", "P2", "P3"], series_symbols=False
        )
        assert chart_on.get_preferred_size() == chart_off.get_preferred_size()

        constraints = BoxConstraints.tight(400.0, 250.0)
        assert chart_on.layout(constraints) == chart_off.layout(constraints)
        assert chart_on.width == chart_off.width
        assert chart_on.height == chart_off.height

    def test_render_does_not_mutate_layout(self, headless_runner):
        chart = Chart(type="line", datasets=_line_datasets(), labels=["P1", "P2", "P3"])
        window = Window(title="chart-symbols-layout", width=420, height=260, child=chart)
        runner = headless_runner(window)
        runner.pump_frame()
        width, height = chart.width, chart.height
        runner.pump_frame()
        assert (chart.width, chart.height) == (width, height)
