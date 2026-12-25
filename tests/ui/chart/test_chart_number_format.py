"""Chart 数字格式 / 轴标签宽度 / hover 色板测试（审计 F-CHART-15 / 17 / 18 邻近）。

覆盖：
- 统一数字格式化：千分位、``precision``、``unit`` 后缀、None/NaN → ``-``；
- ``_format_tick`` 与数值标签（``_render_bar_value`` / ``show_values``）共用同一出口；
- 轴标签宽度 CJK 感知（``estimate_text_width``），``paint_bounds`` 外扩正确；
- hover 提亮取主题 ``X_hover`` / palette[5] 档位，不再 RGB +30。
"""

from typing import Any

import pytest

from lyncui.core import Color
from lyncui.theme import theme_manager
from lyncui.ui import Chart, Window
from lyncui.ui._metrics import chart_metrics, resolve_component_tokens
from lyncui.ui._semantic_colors import make_variants

# ==================== 统一数字格式化 ====================


class TestFormatNumber:
    def test_thousands_separator(self):
        assert Chart._format_number(1234) == "1,234"
        assert Chart._format_number(1234567) == "1,234,567"
        assert Chart._format_number(-1234) == "-1,234"

    def test_auto_precision(self):
        """默认自动：整数无小数、小数保留 1 位。"""
        assert Chart._format_number(0) == "0"
        assert Chart._format_number(100.0) == "100"
        assert Chart._format_number(1.5) == "1.5"
        assert Chart._format_number(1234.56) == "1,234.6"

    def test_explicit_precision(self):
        assert Chart._format_number(1234.567, precision=2) == "1,234.57"
        assert Chart._format_number(1234.567, precision=0) == "1,235"
        assert Chart._format_number(1, precision=2) == "1.00"

    def test_unit_suffix(self):
        assert Chart._format_number(1234, unit="元") == "1,234元"
        assert Chart._format_number(12.5, unit="%") == "12.5%"

    @pytest.mark.parametrize("value", [None, float("nan"), float("inf"), "abc", object()])
    def test_empty_or_invalid_renders_dash(self, value: Any):
        """空值 / NaN / 非数值 → ``-``（不产生 "nan" / "None" 文本）。"""
        assert Chart._format_number(value) == "-"

    def test_negative_zero_normalized(self):
        assert Chart._format_number(-0.0) == "0"

    def test_format_tick_delegates(self):
        """``_format_tick`` 与数值标签共用同一格式化函数（千分位同样生效）。"""
        assert Chart._format_tick(0.0) == "0"
        assert Chart._format_tick(1.0) == "1"
        assert Chart._format_tick(1.5) == "1.5"
        assert Chart._format_tick(100.0) == "100"
        assert Chart._format_tick(1234.0) == "1,234"

    def test_format_value_uses_instance_precision_unit(self):
        chart = Chart(precision=2, unit="%")
        assert chart._format_value(0.5) == "0.50%"
        assert chart._format_value(None) == "-"


class TestPrecisionUnitProperties:
    def test_defaults(self):
        chart = Chart()
        assert chart.precision is None
        assert chart.unit == ""

    def test_setters(self):
        chart = Chart()
        chart.precision = 1
        chart.unit = "万"
        assert chart.precision == 1
        assert chart.unit == "万"

    @pytest.mark.parametrize("bad", [-1, 1.5, True])
    def test_invalid_precision_raises(self, bad):
        with pytest.raises(ValueError):
            Chart(precision=bad)

    def test_unit_none_becomes_empty(self):
        assert Chart(unit=None).unit == ""


# ==================== 渲染：标签 / 刻度统一格式化 ====================


class TestRenderedNumberFormat:
    @staticmethod
    def _mount(chart: Chart, *, width: int = 560, height: int = 360):
        window = Window(title="chart-fmt", width=width, height=height, child=chart)
        return window

    def test_bar_value_labels_thousands(self, headless_runner):
        chart = Chart(type="bar", data=[1234, 2345], labels=["A", "B"], show_values=True)
        runner = headless_runner(self._mount(chart))
        ctx = runner.pump_frame()
        texts = ctx.texts()
        assert "1,234" in texts
        assert "2,345" in texts

    def test_bar_value_labels_precision(self, headless_runner):
        chart = Chart(type="bar", data=[1.5, 2.25], labels=["A", "B"], show_values=True, precision=2)
        runner = headless_runner(self._mount(chart))
        ctx = runner.pump_frame()
        texts = ctx.texts()
        assert "1.50" in texts
        assert "2.25" in texts

    def test_unit_applied_to_labels_and_ticks(self, headless_runner):
        chart = Chart(type="bar", data=[1234, 2345], labels=["A", "B"], show_values=True, unit="元")
        runner = headless_runner(self._mount(chart))
        ctx = runner.pump_frame()
        texts = ctx.texts()
        assert "1,234元" in texts
        # 轴刻度同样带单位（统一格式化出口）
        assert any(text.endswith("元") and text != "1,234元" for text in texts)

    def test_line_show_values_formatted(self, headless_runner):
        chart = Chart(type="line", data=[1234, 2345], labels=["A", "B"], show_values=True)
        runner = headless_runner(self._mount(chart))
        ctx = runner.pump_frame()
        texts = ctx.texts()
        assert "1,234" in texts
        assert "2,345" in texts

    def test_none_value_tooltip_renders_dash(self):
        """空值在 tooltip 中渲染 ``-``，不出现 "None" / "nan"。"""
        chart = Chart(data=[None], labels=["A"])
        text = chart._series_point_label(0, 0)
        assert text == "A: -"
        assert "None" not in text
        assert "nan" not in text.lower()

    def test_bar_tooltip_formatted(self):
        chart = Chart(type="bar", data=[1234], labels=["A"])
        chart._hit_test_bar(0, 0)  # 无缓存柱体时不命中，仅验证不抛错
        chart._cached_bars[(0, 0)] = (0.0, 0.0, 10.0, 10.0)
        chart._hit_test_bar(5, 5)
        assert chart._tooltip_text == "A: 1,234"


# ==================== 轴标签宽度（CJK 感知） ====================


class TestLabelWidth:
    def test_ascii_baseline_unchanged(self):
        """ASCII 轴宽保持既有 metrics 基线（不因 CJK 感知回归）。"""
        assert Chart._calc_label_width([]) == 0
        assert Chart._calc_label_width(["0", "1", "2"]) == (
            1 * chart_metrics()["char_width"] + chart_metrics()["y_label_gap"]
        )
        assert Chart._calc_label_width(["10", "100", "1000"]) == (
            4 * chart_metrics()["char_width"] + chart_metrics()["y_label_gap"]
        )

    def test_cjk_label_is_wider(self):
        """CJK 标签按全角字号估算，明显大于同字符数的 ASCII 估算。"""
        cjk = Chart._calc_label_width(["销售额"])
        ascii_same_len = Chart._calc_label_width(["ABC"])
        assert cjk > ascii_same_len

    def test_half_width_cjk_aware(self):
        assert Chart._calc_label_half_width(["销售额"]) > Chart._calc_label_half_width(["ABC"])

    def test_calc_label_width_uses_font_size_for_cjk(self):
        expected = (
            float(resolve_component_tokens("Chart")["axis_font_size"]) * 3
            + float(chart_metrics()["y_label_gap"])
        )
        assert Chart._calc_label_width(["销售额"]) == pytest.approx(expected)

    def test_paint_bounds_covers_axis_label_half_height(self):
        chart = Chart(data=[1, 2])
        chart.width, chart.height = 400.0, 250.0
        axis_font_size = float(resolve_component_tokens("Chart")["axis_font_size"])
        margin = max(float(chart_metrics()["paint_margin"]), axis_font_size / 2)
        assert chart.paint_bounds() == (
            -margin,
            -margin,
            400.0 + margin * 2,
            250.0 + margin * 2,
        )


# ==================== hover 提亮：主题档位 ====================


class TestHoverTint:
    def test_semantic_base_uses_theme_hover_token(self):
        theme = theme_manager.current_theme
        assert Chart._hover_tint(theme.primary) == theme.primary_hover
        assert Chart._hover_tint(theme.success) == theme.success_hover
        assert Chart._hover_tint(theme.warning) == theme.warning_hover
        assert Chart._hover_tint(theme.error) == theme.error_hover
        # antd 默认 colorInfo == colorPrimary：同色时命中先出现的 primary 档位
        if theme.info == theme.primary:
            assert Chart._hover_tint(theme.info) == theme.primary_hover
        else:
            assert Chart._hover_tint(theme.info) == theme.info_hover

    def test_custom_base_uses_palette_tier(self):
        """任意自定义基色按 ``make_variants`` 派生 palette[5] 档位。"""
        base = Color.from_hex("#123456")
        expected = make_variants(base).hover
        assert Chart._hover_tint(base) == expected
        # 不是旧 RGB +30 硬提亮
        assert Chart._hover_tint(base) != Color(
            min(255, base.r + 30), min(255, base.g + 30), min(255, base.b + 30)
        )

    def test_bar_hover_uses_theme_hover_color(self, headless_runner):
        theme = theme_manager.current_theme
        chart = Chart(type="bar", data=[10, 20], labels=["A", "B"])
        window = Window(title="chart-hover", width=560, height=360, child=chart)
        runner = headless_runner(window)
        runner.pump_frame()

        chart._hover_bar = (0, 0)
        ctx = runner.pump_frame()

        fills = [
            call["fill"]
            for call in ctx.calls
            if call["method"] == "draw_rectangle" and call["fill"] is not None
        ]
        assert theme.primary_hover in fills, "hover 柱体应使用主题 primary_hover 档位"

    def test_dark_theme_hover_is_theme_token(self, headless_runner):
        """暗色主题下 hover 同样取暗色 palette 的 X_hover 档位（不 +30 过曝）。"""
        from lyncui.theme import theme_manager as tm

        original = tm.current_theme.name
        try:
            tm.set_theme("dark")
            theme = tm.current_theme
            hover = Chart._hover_tint(theme.primary)
            assert hover == theme.primary_hover
            base = theme.primary
            assert hover != Color(
                min(255, base.r + 30), min(255, base.g + 30), min(255, base.b + 30)
            )
        finally:
            tm.set_theme(original)


def test_no_nan_text_anywhere(headless_runner):
    """回归：图例 / 轴 / 标签不出现 "nan" / "None" 文本。"""
    chart = Chart(type="bar", data=[1234.5, 2345.25], labels=["A", "B"], show_values=True, unit="%")
    window = Window(title="chart-nan", width=560, height=360, child=chart)
    runner = headless_runner(window)
    ctx = runner.pump_frame()
    joined = " ".join(ctx.texts()).lower()
    assert "nan" not in joined
    assert "none" not in joined
