"""Chart 挖空区域表面色测试（P2：暗色表面跟随）。

Chart 的数据点内芯（折线 / 雷达）与环形中心属于「挖空」，应透出图表所在
表面：显式 ``background_color`` 优先，否则取 ``theme.bg_layout``；不再固定
用 ``theme.bg_container``（暗色主题下会与页面底色形成亮斑）。

覆盖 3 处绘制点 + 亮 / 暗主题 + 主题切换后渲染期动态跟随。
"""

from __future__ import annotations

import itertools
from contextlib import contextmanager
from typing import Any, Iterator, List
from unittest.mock import MagicMock

from lyncui.core import Color
from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import BoxConstraints, Chart

_THEME_SEQ = itertools.count()


@contextmanager
def _seeded_theme(**seed_kwargs: Any) -> Iterator[Theme]:
    """注册唯一 name 的种子主题并切换；退出时恢复原主题。"""
    original = theme_manager.current_theme.name
    name = f"_chart_surface_theme_{next(_THEME_SEQ)}"
    theme_manager.register(Theme(SeedTokens(name=name, **seed_kwargs)))
    try:
        theme_manager.set_theme(name)
        yield theme_manager.current_theme
    finally:
        theme_manager.set_theme(original)


def _render(chart: Chart) -> MagicMock:
    """按 400x250 布局并渲染，返回记录绘制调用的 mock context。"""
    chart.layout(BoxConstraints.tight(400.0, 250.0))
    context = MagicMock()
    context.measure_text.return_value = (12.0, 12.0)
    chart.render(context)
    return context


def _ellipse_fills(context: MagicMock) -> List[Any]:
    return [call.args[1] for call in context.draw_ellipse.call_args_list]


def _dot_inner_fills(context: MagicMock) -> List[Any]:
    """数据点内芯：内圈（半径 1.5）椭圆；外圈半径为 3（hover 时 6）。"""
    return [call.args[1] for call in context.draw_ellipse.call_args_list if call.args[0].width < 4.0]


def _line_chart(**kwargs: Any) -> Chart:
    return Chart(type="line", data=[1, 2, 3], labels=["A", "B", "C"], **kwargs)


def _radar_chart(**kwargs: Any) -> Chart:
    return Chart(type="radar", data=[1, 2, 3], labels=["A", "B", "C"], **kwargs)


def _doughnut_chart(**kwargs: Any) -> Chart:
    return Chart(
        type="doughnut",
        data=[10, 20, 30],
        labels=["A", "B", "C"],
        show_labels=False,
        show_percent=False,
        **kwargs,
    )


# ==================== 3 处挖空绘制点 ====================


class TestChartSurfaceColor:
    def test_line_dot_inner_uses_bg_layout(self):
        theme = theme_manager.current_theme
        fills = _dot_inner_fills(_render(_line_chart()))
        assert len(fills) == 3
        assert all(fill == theme.bg_layout for fill in fills)
        assert all(fill != theme.bg_container for fill in fills)

    def test_radar_dot_inner_uses_bg_layout(self):
        theme = theme_manager.current_theme
        fills = _dot_inner_fills(_render(_radar_chart()))
        assert len(fills) == 3
        assert all(fill == theme.bg_layout for fill in fills)
        assert all(fill != theme.bg_container for fill in fills)

    def test_doughnut_center_uses_bg_layout(self):
        theme = theme_manager.current_theme
        assert _ellipse_fills(_render(_doughnut_chart())) == [theme.bg_layout]

    def test_explicit_background_color_wins(self):
        background = Color(10, 20, 30)
        line_fills = _dot_inner_fills(_render(_line_chart(background_color=background)))
        assert line_fills and all(fill == background for fill in line_fills)
        radar_fills = _dot_inner_fills(_render(_radar_chart(background_color=background)))
        assert radar_fills and all(fill == background for fill in radar_fills)
        assert _ellipse_fills(_render(_doughnut_chart(background_color=background))) == [background]


# ==================== 暗色主题 / 动态跟随 ====================


class TestChartSurfaceDarkTheme:
    def test_dark_theme_uses_bg_layout_not_bg_container(self):
        with _seeded_theme(is_dark=True) as theme:
            assert theme.bg_layout != theme.bg_container

            line_fills = _dot_inner_fills(_render(_line_chart()))
            assert line_fills and all(fill == theme.bg_layout for fill in line_fills)
            assert all(fill != theme.bg_container for fill in line_fills)

            radar_fills = _dot_inner_fills(_render(_radar_chart()))
            assert radar_fills and all(fill == theme.bg_layout for fill in radar_fills)
            assert all(fill != theme.bg_container for fill in radar_fills)

            assert _ellipse_fills(_render(_doughnut_chart())) == [theme.bg_layout]

    def test_surface_follows_theme_switch_at_render_time(self):
        chart = _line_chart()
        light_theme = theme_manager.current_theme
        light_fills = _dot_inner_fills(_render(chart))
        assert light_fills and all(fill == light_theme.bg_layout for fill in light_fills)

        with _seeded_theme(is_dark=True) as dark_theme:
            assert dark_theme.bg_layout != light_theme.bg_layout
            dark_fills = _dot_inner_fills(_render(chart))
            assert dark_fills and all(fill == dark_theme.bg_layout for fill in dark_fills)
            assert all(fill != dark_theme.bg_container for fill in dark_fills)

    def test_explicit_background_wins_in_dark_theme(self):
        background = Color(1, 2, 3)
        with _seeded_theme(is_dark=True):
            assert _ellipse_fills(_render(_doughnut_chart(background_color=background))) == [background]
