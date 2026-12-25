"""AUDIT_design_2026-12-06 P2 回归：字号收口 / 数字口径（GUIDE_design §2.2 / §3.5）。

覆盖：
- Chart 轴标签 10 → 12（组件 token）；
- Timeline 时间戳 10 → 12；
- Table 编辑校验 / 图片占位 10 → 12；
- Progress 环形信息字号夹到字阶（≤24），大档不再出现 32；
- Spin.tip 12/400 + line_height_sm 20；LoadingService spinner 回到 24 / compact 20；
- PerfOverlay 指标标签 / 值 12、无样本明细显示 `--`、compact 关闭件收缩；
- Font tabular-nums 能力。
"""

import pytest

from lyncui.core import Font
from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Chart, Progress, Spin, Timeline, TimelineItem, Window
from lyncui.ui._metrics import (
    chart_metrics,
    loading_metrics,
    perf_overlay_metrics,
    resolve_component_tokens,
)
from lyncui.ui.services.loading import _LoadingView


def _text_calls(ctx, text: str):
    return [call for call in ctx.find_calls("draw_text") if call["text"] == text]


def _render_component(component, width: float = 400.0, height: float = 300.0):
    component.layout(BoxConstraints(0, width, 0, height))
    ctx = HeadlessGraphicsContext()
    component.render(ctx)
    return ctx


# ==================== 字号 token ====================


def test_chart_axis_font_is_sm():
    theme = theme_manager.current_theme
    assert resolve_component_tokens("Chart")["axis_font_size"] == theme.font_size_sm == 12
    assert chart_metrics()["axis_font_size"] == 12


def test_timeline_timestamp_font_is_sm():
    theme = theme_manager.current_theme
    assert resolve_component_tokens("Timeline")["time_font_size"] == theme.font_size_sm == 12

    timeline = Timeline(items=[TimelineItem("创建", "初始化", "2024-01-01")])
    ctx = _render_component(timeline, 300, 200)
    calls = _text_calls(ctx, "2024-01-01")
    assert len(calls) == 1
    assert calls[0]["font"].size == 12


def test_table_edit_error_and_image_placeholder_fonts_are_sm():
    from lyncui.ui import Table, TableColumn

    table = Table(
        columns=[TableColumn("name", "Name", width=120)],
        data_source=[{"key": "0", "name": "row"}],
    )
    tokens = resolve_component_tokens("Table", table.size)
    assert tokens["edit_error_font_size"] == theme_manager.current_theme.font_size_sm == 12
    assert tokens["image_placeholder_font_size"] == theme_manager.current_theme.font_size_sm == 12


def test_progress_circle_info_font_clamped_to_type_scale():
    theme = theme_manager.current_theme
    large = Progress(percent=50, type="circle", size="large")
    assert large.effective_circle_size == 160
    assert large.effective_info_font_size == 24  # 160 // 5 = 32 → 夹到 ≤24 的字阶
    assert large.effective_info_font_size in {
        theme.font_size_xs,
        theme.font_size_sm,
        theme.font_size_base,
        theme.font_size_lg,
        theme.font_size_xl,
        theme.font_size_xxl,
    }

    ctx = _render_component(large, 200, 200)
    calls = _text_calls(ctx, "50%")
    assert len(calls) == 1
    assert calls[0]["font"].size == 24

    medium = Progress(percent=50, type="circle", size="medium")
    assert medium.effective_info_font_size == 24  # 120 // 5 = 24（字阶内）
    custom = Progress(percent=50, type="circle", circle_size=112)
    assert custom.effective_info_font_size == 18  # 112 // 5 = 22 → 最近字阶 18
    explicit = Progress(percent=50, type="circle", size="large", font_size=14)
    assert explicit.effective_info_font_size == 14


def test_spin_tip_uses_sm_font_and_line_height():
    theme = theme_manager.current_theme
    spin = Spin(tip="Loading")
    ctx = _render_component(spin, 300, 100)
    calls = _text_calls(ctx, "Loading")
    assert len(calls) == 1
    assert calls[0]["font"].size == theme.font_size_sm == 12
    assert calls[0]["rect"].height == theme.line_height_sm == 20
    # 宽度估算同样使用 12 字号（不再按 14 预留）
    assert spin.width == pytest.approx(24 + 8 + len("Loading") * 12 * 0.6)


def test_loading_service_spinner_uses_size_scale():
    view = _LoadingView()
    view.layout(BoxConstraints(0, 400, 0, 300))
    assert loading_metrics()["spinner_size"] == 24
    assert view._spinner.size == 24


def test_perf_overlay_labels_are_sm_and_no_sample_details_show_dashes():
    from lyncui.ui import PerformanceOverlay

    overlay = PerformanceOverlay()
    overlay.layout(BoxConstraints(0, 232, 0, 400))
    ctx = HeadlessGraphicsContext()
    overlay.render(ctx)

    frame_calls = [
        call
        for call in ctx.find_calls("draw_text")
        if call["text"] in ("FRAME", "CPU", "P95", "JANK", "DROP")
    ]
    assert frame_calls
    assert all(call["font"].size == 12 for call in frame_calls), frame_calls

    texts = [call["text"] for call in ctx.find_calls("draw_text")]
    assert "--" in texts
    assert "0.0 ms" not in texts and "0/s" not in texts


def test_perf_overlay_compact_shrinks_close_size():
    from lyncui.theme import SeedTokens, Theme

    original = theme_manager.current_theme
    theme = Theme(SeedTokens(name="_p2_perf_compact", compact=True))
    theme_manager.register(theme)
    theme_manager.set_theme(theme.name)
    try:
        metrics = perf_overlay_metrics()
        assert metrics["close_size"] == 10
        assert metrics["close_size"] < 12
    finally:
        theme_manager.set_theme(original.name)


def test_font_tabular_numeric_feature():
    plain = Font(size=12)
    tabular = Font(size=12, tabular=True)
    assert plain != tabular
    assert tabular.tabular is True
    assert hash(plain) != hash(tabular)
    # OpenType 'tnum' = 't' | 'n'<<8 | 'u'<<16 | 'm'<<24
    from lyncui.platform.windows.d2d_com import DWRITE_FONT_FEATURE_TAG_TABULAR_FIGURES

    assert DWRITE_FONT_FEATURE_TAG_TABULAR_FIGURES == 0x6D756E74


def test_chart_draws_axis_labels_at_axis_token(headless_runner):
    chart = Chart(data=[10, 20, 30], labels=["A", "B", "C"])
    window = Window(title="chart-axis", width=400, height=260, child=chart)
    runner = headless_runner(window)
    ctx = runner.pump_frame()

    axis_calls = [call for call in ctx.find_calls("draw_text") if call["text"] in ("A", "B", "C")]
    assert axis_calls
    assert all(call["font"].size == 12 for call in axis_calls)
    # 轴刻度 / 数值标签使用等宽数字（tabular-nums）
    assert all(call["font"].tabular is True for call in axis_calls)


def test_table_and_console_numeric_text_use_tabular_fonts():
    from lyncui.ui import Console, Table, TableColumn

    table = Table(
        columns=[TableColumn("n", "N", width=120)],
        data_source=[{"key": "0", "n": 1234}],
    )
    assert table._get_body_font().tabular is True

    console = Console()
    from lyncui.ui.feedback.console import ConsoleLine

    assert console._line_font(ConsoleLine(text="12:00:01 1234")).tabular is True
