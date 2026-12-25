"""Chart 圆角回归测试（P2 收尾 A：背景 / 图例色块圆角）。

覆盖：

- ``chart_metrics()["background_radius"] == theme.border_radius_lg``（背景作为
  「表面」走 lg 档；默认主题 border_radius=6 → lg=8）；
- ``chart_metrics()["legend_swatch_radius"]`` 存在且 == ``theme.border_radius_xs``；
- 渲染：背景 ``draw_rectangle`` 圆角取 metric ``background_radius``；图例色块圆角取
  ``legend_swatch_radius``，且与用户 ``bar_radius`` 解耦（``bar_radius=0`` 时图例仍圆角）；
- 主题种子切换（border_radius=14）后背景 / 图例圆角同步刷新。
"""

from __future__ import annotations

import itertools
from contextlib import contextmanager
from typing import Any, Iterator, List
from unittest.mock import MagicMock

from lyncui.core import Color
from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import BoxConstraints, Chart
from lyncui.ui._metrics import chart_metrics

_THEME_SEQ = itertools.count()


@contextmanager
def _seeded_theme(**seed_kwargs: Any) -> Iterator[Theme]:
    """注册唯一 name 的种子主题并切换；退出时恢复原主题（与既有主题测试一致）。"""
    original = theme_manager.current_theme.name
    name = f"_chart_radius_theme_{next(_THEME_SEQ)}"
    theme_manager.register(Theme(SeedTokens(name=name, **seed_kwargs)))
    try:
        theme_manager.set_theme(name)
        yield theme_manager.current_theme
    finally:
        theme_manager.set_theme(original)


def _render_chart(chart: Chart) -> MagicMock:
    chart.layout(BoxConstraints.tight(400.0, 250.0))
    context = MagicMock()
    context.measure_text.return_value = (12.0, 12.0)
    chart.render(context)
    return context


def _draws(context: MagicMock) -> List[Any]:
    return context.draw_rectangle.call_args_list


def _swatch_calls(context: MagicMock) -> List[Any]:
    """图例色块：``legend_swatch_size`` × ``legend_swatch_size`` 的小方块。"""
    size = float(chart_metrics()["legend_swatch_size"])
    return [call for call in _draws(context) if call.args[0].width == size and call.args[0].height == size]


def _bar_calls(context: MagicMock) -> List[Any]:
    """柱状图矩形（排除图例色块）。"""
    swatches = _swatch_calls(context)
    return [call for call in _draws(context) if call not in swatches]


def _background_call(context: MagicMock, chart: Chart) -> Any:
    """整块背景：与组件布局矩形等大的 draw_rectangle（首个绘制调用）。"""
    draws = _draws(context)
    assert draws, "Chart 未绘制任何矩形"
    background = draws[0]
    assert background.args[0].width == chart.width
    assert background.args[0].height == chart.height
    return background


def _bar_chart(**kwargs: Any) -> Chart:
    return Chart(type="bar", data=[10, 20, 30], labels=["A", "B", "C"], **kwargs)


# ==================== metrics 关系 ====================


class TestChartRadiusMetrics:
    def test_background_radius_equals_border_radius_lg(self):
        """背景圆角作为「表面」走 lg 档（默认主题 8；自定义 border_radius 同步）。"""
        theme = theme_manager.current_theme
        metrics = chart_metrics()
        assert metrics["background_radius"] == theme.border_radius_lg

    def test_legend_swatch_radius_exists_and_equals_border_radius_xs(self):
        theme = theme_manager.current_theme
        metrics = chart_metrics()
        assert "legend_swatch_radius" in metrics
        assert metrics["legend_swatch_radius"] == theme.border_radius_xs

    def test_metrics_track_seeded_theme_radii(self):
        """主题种子切换后：background_radius 跟随 lg，legend_swatch_radius 跟随 xs。"""
        with _seeded_theme(border_radius=14) as theme:
            metrics = chart_metrics()
            assert theme.border_radius_lg == 16
            assert theme.border_radius_xs == 10
            assert metrics["background_radius"] == theme.border_radius_lg == 16
            assert metrics["legend_swatch_radius"] == theme.border_radius_xs == 10


# ==================== 渲染取用 metrics ====================


class TestChartRadiusRendering:
    def test_background_draws_metric_radius(self):
        chart = _bar_chart(background_color=Color(245, 247, 250, 255))
        context = _render_chart(chart)
        background = _background_call(context, chart)
        assert background.kwargs["radius"] == float(chart_metrics()["background_radius"])

    def test_legend_swatch_draws_metric_radius(self):
        chart = _bar_chart()
        context = _render_chart(chart)
        swatches = _swatch_calls(context)
        assert swatches
        assert all(
            call.kwargs["radius"] == float(chart_metrics()["legend_swatch_radius"]) for call in swatches
        )

    def test_legend_swatch_radius_decoupled_from_bar_radius(self):
        """用户显式 bar_radius=0 时柱变直角，但图例色块圆角仍取独立 metric。"""
        chart = _bar_chart(bar_radius=0)
        context = _render_chart(chart)

        bars = _bar_calls(context)
        assert bars
        assert all(call.kwargs["radius"] == 0 for call in bars)

        swatch_radius = float(chart_metrics()["legend_swatch_radius"])
        assert swatch_radius > 0
        swatches = _swatch_calls(context)
        assert swatches
        assert all(call.kwargs["radius"] == swatch_radius for call in swatches)

    def test_rendering_tracks_seeded_theme_radii(self):
        with _seeded_theme(border_radius=14) as theme:
            chart = _bar_chart(background_color=Color(245, 247, 250, 255))
            context = _render_chart(chart)

            background = _background_call(context, chart)
            assert background.kwargs["radius"] == float(theme.border_radius_lg)

            swatches = _swatch_calls(context)
            assert swatches
            assert all(call.kwargs["radius"] == float(theme.border_radius_xs) for call in swatches)
