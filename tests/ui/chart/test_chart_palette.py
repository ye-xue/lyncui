"""Chart 分类调色板测试（P1：分类色与语义色分离）。

覆盖：

- ``chart_colors(theme)``：10 个、互不相同、不占用 ``error`` / ``success`` /
  ``warning`` 语义 token；
- 派生算法：首色即主题 ``primary``，其余档位按 36° 色相旋转并保持 primary 的
  饱和度 / 明度；
- 亮 / 暗主题各自派生且不同；
- Chart 默认配色使用该调色板；切主题（含暗色）后默认色刷新；
- 显式 ``colors`` / dataset ``color`` / ``slice_color`` 覆盖逻辑不变。
"""

from __future__ import annotations

import itertools
from contextlib import contextmanager
from typing import Any, Iterator

from lyncui.core import Color
from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import Chart
from lyncui.ui._component_tokens import chart_colors

_THEME_SEQ = itertools.count()
_CATEGORICAL_COUNT = 10
_HUE_STEP = 360.0 / _CATEGORICAL_COUNT


@contextmanager
def _seeded_theme(**seed_kwargs: Any) -> Iterator[Theme]:
    """注册唯一 name 的种子主题并切换；退出时恢复原主题。"""
    original = theme_manager.current_theme.name
    name = f"_chart_palette_theme_{next(_THEME_SEQ)}"
    theme_manager.register(Theme(SeedTokens(name=name, **seed_kwargs)))
    try:
        theme_manager.set_theme(name)
        yield theme_manager.current_theme
    finally:
        theme_manager.set_theme(original)


def _semantic_tokens(theme: Theme) -> set:
    """分类色不得占用的语义 token（状态色）。"""
    return {theme.error, theme.success, theme.warning}


# ==================== 调色板派生算法 ====================


class TestChartPaletteResolver:
    def test_returns_ten_distinct_colors(self):
        palette = chart_colors(theme_manager.current_theme)
        assert len(palette) == _CATEGORICAL_COUNT
        assert all(isinstance(color, Color) for color in palette)
        assert len({color.to_hex() for color in palette}) == _CATEGORICAL_COUNT

    def test_does_not_reuse_semantic_tokens(self):
        """分类色 != error / success / warning（旧实现直接复用语义色）。"""
        for theme in (theme_manager.current_theme, Theme(SeedTokens(name="_probe_dark", is_dark=True))):
            semantic = _semantic_tokens(theme)
            assert semantic.isdisjoint(chart_colors(theme))

    def test_derives_by_primary_hue_rotation(self):
        """首色 == primary；相邻档位色相 +36° 且保持 primary 的 S / V。"""
        theme = theme_manager.current_theme
        hue, saturation, value = theme.primary.to_hsv()
        expected = [Color.from_hsv((hue + index * _HUE_STEP) % 360.0, saturation, value) for index in range(10)]
        palette = chart_colors(theme)
        assert palette == expected
        assert palette[0] == theme.primary

    def test_light_and_dark_derive_different_palettes(self):
        light = theme_manager.current_theme
        dark = Theme(SeedTokens(name="_probe_dark", is_dark=True))
        light_palette = chart_colors(light)
        dark_palette = chart_colors(dark)
        assert light_palette != dark_palette
        assert dark_palette[0] == dark.primary
        assert len({color.to_hex() for color in dark_palette}) == _CATEGORICAL_COUNT

    def test_primary_equal_to_semantic_token_is_adjusted(self):
        """种子把 primary 设成语义色时，分类色仍不得与语义 token 同值。"""
        with _seeded_theme(color_primary="#52c41a") as theme:
            assert theme.primary == theme.success  # 前置：种子让 primary 与 success 同值
            palette = chart_colors(theme)
            assert theme.success not in palette
            assert palette[0] != theme.primary


# ==================== Chart 默认配色 ====================


class TestChartDefaultColors:
    def test_default_colors_use_theme_palette(self):
        theme = theme_manager.current_theme
        chart = Chart(data=[1, 2, 3])
        assert chart.colors == chart_colors(theme)
        assert _semantic_tokens(theme).isdisjoint(chart.colors)

    def test_theme_switch_refreshes_default_colors(self):
        chart = Chart(data=[1, 2, 3])
        chart.mount()
        try:
            with _seeded_theme(color_primary="#FF0000") as theme:
                assert chart.colors == chart_colors(theme)
                assert chart.colors[0] == Color.from_hex("#FF0000")
        finally:
            chart.unmount()

    def test_dark_theme_switch_refreshes_default_colors(self):
        chart = Chart(data=[1, 2, 3])
        chart.mount()
        original = theme_manager.current_theme.name
        light_palette = list(chart.colors)
        try:
            theme_manager.set_theme("dark")
            dark = theme_manager.current_theme
            assert dark.is_dark
            assert chart.colors == chart_colors(dark)
            assert chart.colors != light_palette
            assert _semantic_tokens(dark).isdisjoint(chart.colors)
        finally:
            theme_manager.set_theme(original)
            chart.unmount()

    def test_explicit_colors_override_and_survive_theme_switch(self):
        custom = [Color.from_hex("#123456"), Color.from_hex("#654321")]
        chart = Chart(data=[1, 2, 3], colors=custom)
        chart.mount()
        original = theme_manager.current_theme.name
        try:
            theme_manager.set_theme("dark")
            assert chart.colors == custom
        finally:
            theme_manager.set_theme(original)
            chart.unmount()
        # colors=None 恢复主题默认调色板
        chart.colors = None
        assert chart.colors == chart_colors(theme_manager.current_theme)

    def test_series_and_slice_colors_use_palette(self):
        palette = chart_colors(theme_manager.current_theme)
        chart = Chart(datasets=[{"data": [1, 2]}, {"data": [3, 4]}])
        assert chart._get_series_color(0) == palette[0]
        assert chart._get_series_color(1) == palette[1]

        override = Color.from_hex("#ABCDEF")
        chart_with_dataset_color = Chart(datasets=[{"data": [1], "color": override}])
        assert chart_with_dataset_color._get_series_color(0) == override

        chart_with_slice_color = Chart(type="doughnut", datasets=[{"data": [1, 2], "slice_color": [None, override]}])
        assert chart_with_slice_color._get_slice_color(0) == palette[0]
        assert chart_with_slice_color._get_slice_color(1) == override
