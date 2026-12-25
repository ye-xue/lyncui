"""Chart 响应式降级回归（AUDIT_design_2026-12-06 P1-2 / GUIDE_design §3.6 / §4.1）。

覆盖：
- 首选尺寸口径：不小于 280×200 最小可读尺寸（``Chart.MIN_WIDTH`` / ``MIN_HEIGHT``）；
- 窄画布（< 280）隐藏图例、绘图区回收图例行高；
- 图例总宽超出容器时逐项省略 "…"，``start_x`` 不为负、文本不越出组件；
- 多分类 / 窄宽时轴标签按可用宽度抽稀，不再互相覆盖；
- ``show_values`` 数值标签按包围盒碰撞抽稀。

断言基于 ``HeadlessGraphicsContext`` 的确定性测量（ASCII 半角 / CJK 全角）。
"""

from lyncui.ui import Chart, Window
from lyncui.ui._metrics import resolve_component_tokens

_LEGEND_FONT_SIZE = 12


def _mount(headless_runner, chart: Chart, width: int, height: int):
    window = Window(title="chart-responsive", width=width, height=height, child=chart)
    runner = headless_runner(window)
    ctx = runner.pump_frame()
    return runner, ctx


def _legend_text_calls(chart: Chart, ctx):
    """本帧图例文本：字号 12 且文本属于系列名（含溢出省略号）。

    轴标签同为 12px 后不能只按字号区分：按系列名前缀过滤，避免把 "A"/"B"/"C"
    轴标签误计入图例。
    """
    labels = [str(dataset.get("label", ""))[:2] for dataset in chart.datasets]
    return [
        call
        for call in ctx.calls
        if call.get("method") == "draw_text"
        and getattr(call.get("font"), "size", None) == _LEGEND_FONT_SIZE
        and call["rect"].y >= chart.height - 60
        and any(label and call["text"].startswith(label) for label in labels)
    ]


def test_preferred_size_never_below_minimum():
    for chart_type in ("line", "bar", "scatter", "bubble", "pie", "doughnut", "radar", "polarArea"):
        chart = Chart(type=chart_type)
        width, height = chart.get_preferred_size()
        assert width >= Chart.MIN_WIDTH
        assert height >= Chart.MIN_HEIGHT


def test_narrow_canvas_hides_legend_and_reclaims_rows(headless_runner):
    chart = Chart(
        type="line",
        datasets=[
            {"label": "系列一", "data": [1, 2, 3]},
            {"label": "系列二", "data": [3, 2, 1]},
            {"label": "系列三", "data": [2, 2, 2]},
        ],
        labels=["A", "B", "C"],
    )
    _runner, ctx = _mount(headless_runner, chart, width=260, height=240)

    assert chart.width == 260
    assert chart._legend_is_visible() is False
    assert chart._legend_offset() == 0.0
    assert _legend_text_calls(chart, ctx) == []


def test_legend_overflow_truncates_instead_of_negative_start_x(headless_runner):
    chart = Chart(
        type="line",
        datasets=[
            {"label": "系列名称很长很长一", "data": [1, 2, 3]},
            {"label": "系列名称很长很长二", "data": [3, 2, 1]},
            {"label": "系列名称很长很长三", "data": [2, 2, 2]},
            {"label": "系列名称很长很长四", "data": [1, 3, 2]},
        ],
        labels=["A", "B", "C"],
    )
    _runner, ctx = _mount(headless_runner, chart, width=280, height=260)

    assert chart._legend_is_visible() is True
    assert chart._legend_offset() == 20.0
    legend_calls = _legend_text_calls(chart, ctx)
    assert len(legend_calls) == 4
    for call in legend_calls:
        rect = call["rect"]
        assert call["text"].endswith("…")
        assert rect.x >= 0.0
        assert rect.x + rect.width <= chart.width + 0.01


def test_crowded_axis_labels_are_thinned(headless_runner):
    labels = [f"类别{i}" for i in range(12)]
    chart = Chart(type="bar", data=list(range(12)), labels=labels)
    _runner, ctx = _mount(headless_runner, chart, width=320, height=260)

    # 轴标签字号走 Chart 组件 token（P2 已从 10 收口到 12），按行分组后同一行内不得水平重叠。
    axis_font_size = float(resolve_component_tokens("Chart")["axis_font_size"])
    axis_calls = [
        call
        for call in ctx.calls
        if call.get("method") == "draw_text"
        and getattr(call.get("font"), "size", None) == axis_font_size
        and call["text"] in labels
    ]
    assert 0 < len(axis_calls) < len(labels)

    rows: dict = {}
    for call in axis_calls:
        rows.setdefault(round(call["rect"].y, 3), []).append(call["rect"])
    for row_rects in rows.values():
        row_rects.sort(key=lambda rect: rect.x)
        for prev, current in zip(row_rects, row_rects[1:]):
            assert prev.x + prev.width <= current.x + 0.01


def test_show_values_labels_are_collision_thinned(headless_runner):
    chart = Chart(
        type="line",
        # 等高一排点：数值标签横排必然碰撞，验证碰撞抽稀（起伏数据标签错位不算碰撞）。
        data=[10] * 40,
        labels=[str(index) for index in range(40)],
        show_values=True,
    )
    _runner, _ctx = _mount(headless_runner, chart, width=300, height=260)

    drawn = len(chart._value_label_rects)
    assert 0 < drawn < 40


def test_below_minimum_canvas_still_renders_without_legend(headless_runner):
    chart = Chart(type="line", data=[1, 2, 3, 4], labels=["A", "B", "C", "D"])
    _runner, ctx = _mount(headless_runner, chart, width=200, height=220)

    assert chart.width == 200
    assert chart._legend_is_visible() is False
    assert ctx.method_count("draw_text") > 0
    assert ctx.method_count("draw_line") > 0
