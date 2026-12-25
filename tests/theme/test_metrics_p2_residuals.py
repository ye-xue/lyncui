"""P2 残余 B 主题回归（task-33 / AUDIT_design_2026-11-30）：

- F-CHART-13 / F-CHART-14（残余）：Chart 无 compact 度量表 —— ``chart_metrics()``
  在 compact 主题下收缩标题 / 副标题 / 图例高度、轴标签间距与图例色块尺寸，
  收缩后布局类数值保持 4px 网格；非 compact 值保持迁移前基线（零视觉变化）。
- F-PRIM-12：Scrollbar 轨道圆角 ``border_radius_sm`` 与滑块 ``fixed_size // 2``
  不同源 → 统一为尺寸派生胶囊（同一 ``radius`` 出口），视觉 / 布局尺寸不变。
- F-TB-15 残余 / F-TB-17 副项的 Table 几何 metrics 断言见
  ``tests/ui/display/test_table_geometry_metrics.py``。

断言方式：注册唯一 name 的自定义主题并切换，退出时恢复原主题名；渲染断言用
``SpyContext`` 捕获 ``draw_rectangle`` 的 ``radius`` / 矩形几何。
"""

import itertools

import pytest

from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import BoxConstraints, Scrollbar
from lyncui.ui._metrics import _SCHEMA_KEYS, chart_metrics, scrollbar_metrics
from tests.ui.display._spy_context import SpyContext

_THEME_SEQ = itertools.count()
_COMPACT_THEME_NAME = "_p2_metrics_residual_compact"

#: Chart 非 compact 基线（主题圆角类键单独断言，见 ``test_chart_default_metrics_unchanged``）
_CHART_DEFAULT_BASELINE = {
    "title_height": 22,
    "subtitle_height": 16,
    "legend_height": 20,
    "x_axis_height": 20,
    "y_label_gap": 5,
    "axis_top_margin": 5,
    "char_width": 7,
    "paint_margin": 4,
    "legend_swatch_size": 10,
    "legend_gap": 6,
    "legend_item_gap": 16,
    "legend_padding_y": 4,
    "title_padding_y": 4,
    "subtitle_padding_y": 4,
    "x_label_gap": 5,
}

#: Chart compact 收缩目标（值均落在 4px 网格；char_width 随轴字号口径不缩）
_CHART_COMPACT_EXPECTED = {
    "title_height": 20,
    "subtitle_height": 12,
    "legend_height": 16,
    "x_axis_height": 16,
    "y_label_gap": 4,
    "axis_top_margin": 4,
    "paint_margin": 4,
    "legend_swatch_size": 8,
    "legend_gap": 4,
    "legend_item_gap": 12,
    "legend_padding_y": 4,
    "title_padding_y": 4,
    "subtitle_padding_y": 4,
    "x_label_gap": 4,
}

#: compact 下必须落在 4px 网格的布局 / 间距类键（字号度量 char_width 与
#: 主题圆角派生键不参与：它们不是布局间距）
_CHART_GRID_KEYS = (
    "title_height",
    "subtitle_height",
    "legend_height",
    "x_axis_height",
    "y_label_gap",
    "axis_top_margin",
    "paint_margin",
    "legend_swatch_size",
    "legend_gap",
    "legend_item_gap",
    "legend_padding_y",
    "title_padding_y",
    "subtitle_padding_y",
    "x_label_gap",
)


@pytest.fixture
def default_theme():
    """切回默认 light 主题，测试结束恢复原主题。"""
    original = theme_manager.current_theme.name
    theme_manager.set_theme("light")
    try:
        yield theme_manager.current_theme
    finally:
        theme_manager.set_theme(original)


@pytest.fixture
def compact_theme():
    """注册并切到 compact 主题，测试结束恢复原主题。"""
    original = theme_manager.current_theme.name
    theme = Theme(SeedTokens(name=_COMPACT_THEME_NAME, compact=True))
    theme_manager.register(theme)
    theme_manager.set_theme(_COMPACT_THEME_NAME)
    try:
        yield theme
    finally:
        theme_manager.set_theme(original)


# ==================== Chart compact 度量表 ====================


def test_chart_default_metrics_unchanged(default_theme):
    """非 compact：Chart 度量保持迁移前基线（零视觉变化）。"""
    metrics = chart_metrics()
    for key, expected in _CHART_DEFAULT_BASELINE.items():
        assert metrics[key] == expected, key
    # 圆角键仍跟随主题 Alias（compact / 自定义 border_radius 均动态读）
    assert metrics["legend_swatch_radius"] == default_theme.border_radius_xs
    assert metrics["background_radius"] == default_theme.border_radius_lg
    assert metrics["bar_radius"] == default_theme.border_radius_xs


def test_chart_metrics_keys_match_schema(default_theme):
    assert set(chart_metrics()) == set(_SCHEMA_KEYS["chart"])


def test_chart_compact_metrics_shrink(compact_theme):
    """compact：标题 / 副标题 / 图例高与轴标签间距、图例色块小幅收缩。"""
    metrics = chart_metrics()
    for key, expected in _CHART_COMPACT_EXPECTED.items():
        assert metrics[key] == expected, key
    # 有明确可收缩空间的键必须小于默认基线
    for key in (
        "title_height",
        "subtitle_height",
        "legend_height",
        "x_axis_height",
        "y_label_gap",
        "axis_top_margin",
        "legend_swatch_size",
        "legend_gap",
        "legend_item_gap",
        "x_label_gap",
    ):
        assert metrics[key] < _CHART_DEFAULT_BASELINE[key], key
    # char_width 跟随轴字号口径（compact 的 font_size_xs 与默认一致 → 不单独缩）
    assert metrics["char_width"] == _CHART_DEFAULT_BASELINE["char_width"] == 7


def test_chart_compact_values_keep_4px_grid(compact_theme):
    """compact 收缩值必须落在 4px 网格上（避免 22 / 10 / 5 类非网格值）。"""
    metrics = chart_metrics()
    for key in _CHART_GRID_KEYS:
        value = metrics[key]
        assert value > 0, key
        assert value % 4 == 0, f"{key}={value} 不在 4px 网格"


def test_chart_compact_keeps_theme_radius_tokens(compact_theme):
    """compact 只缩几何，圆角仍由主题 Alias 派生（不被 4px 网格断言波及）。"""
    metrics = chart_metrics()
    assert metrics["legend_swatch_radius"] == compact_theme.border_radius_xs
    assert metrics["background_radius"] == compact_theme.border_radius_lg
    assert metrics["bar_radius"] == compact_theme.border_radius_xs


def test_chart_compact_keys_stable(compact_theme):
    """compact 只替换值，key 集合与 schema 一致（整表替换不得丢 key）。"""
    assert set(chart_metrics()) == set(_SCHEMA_KEYS["chart"])


def test_chart_compact_layout_reads_compact_metrics(compact_theme):
    """compact 布局偏移 / 绘图区高度读收缩后的 metrics，且渲染不报错。"""
    from lyncui.platform.headless import HeadlessGraphicsContext
    from lyncui.ui import Chart

    chart = Chart(
        type="line",
        datasets=[{"label": "系列A", "data": [10, 20, 30]}],
        labels=["一月", "二月", "三月"],
        title="主标题",
        subtitle="副标题",
    )
    chart.layout(BoxConstraints(0, 400, 0, 300))
    metrics = chart_metrics()

    assert chart._title_offset() == pytest.approx(float(metrics["title_height"])) == 20.0
    assert chart._subtitle_offset() == pytest.approx(float(metrics["subtitle_height"])) == 12.0
    assert chart._legend_offset() == pytest.approx(float(metrics["legend_height"])) == 16.0

    top_extra = 20.0 + 12.0 + float(metrics["axis_top_margin"])
    bottom_extra = 16.0 + float(metrics["x_axis_height"])
    _x, plot_y, _w, plot_h = chart._get_plot_area(y_axis_width=30.0)
    assert plot_y == pytest.approx(top_extra)
    assert plot_h == pytest.approx(chart.height - top_extra - bottom_extra)

    ctx = HeadlessGraphicsContext()
    chart.render(ctx)
    assert ctx.method_count("draw_rectangle") > 0 or ctx.method_count("draw_line") > 0


# ==================== Scrollbar 胶囊圆角（F-PRIM-12） ====================


def _render_scrollbar(bar: Scrollbar) -> SpyContext:
    ctx = SpyContext()
    bar.render(ctx)
    return ctx


def _rect_calls(ctx: SpyContext):
    return [call for call in ctx.calls if call["method"] == "draw_rectangle"]


def test_scrollbar_radius_is_capsule_derived_from_size(default_theme):
    """胶囊半径 = 轨道粗细 / 2；只读 metrics 尺寸派生，不硬编码。"""
    bar = Scrollbar()
    assert bar.fixed_size == float(scrollbar_metrics()["size"]) == 8.0
    assert bar.radius == bar.fixed_size / 2 == 4.0


def test_scrollbar_radius_follows_metrics_size_override(default_theme):
    """组件覆盖 ``Scrollbar.size`` 时胶囊半径同步（同一 metrics 来源）。"""
    name = f"_p2_scrollbar_size_{next(_THEME_SEQ)}"
    theme_manager.register(Theme(SeedTokens(name=name, components={"Scrollbar": {"size": 10}})))
    original = theme_manager.current_theme.name
    theme_manager.set_theme(name)
    try:
        bar = Scrollbar()
        assert bar.fixed_size == 10.0
        assert bar.radius == 5.0 == bar.fixed_size / 2
    finally:
        theme_manager.set_theme(original)


def test_scrollbar_track_and_thumb_share_same_radius(default_theme):
    """轨道与滑块 radius 相等且同源；视觉尺寸不变（轨道 = 组件矩形）。"""
    bar = Scrollbar(
        mode="always",
        content_size=300,
        viewport_size=100,
        max_scroll=100,
        scroll_offset=0,
    )
    bar.layout(BoxConstraints.tight(8.0, 100.0))
    ctx = _render_scrollbar(bar)
    rects = _rect_calls(ctx)
    assert len(rects) == 2, "ALWAYS 模式应绘制轨道 + 滑块"

    track, thumb = rects
    assert track["radius"] == thumb["radius"] == bar.radius == 4.0
    # 视觉尺寸不变：轨道铺满组件矩形，滑块宽 = 轨道粗细，长度按内容比例
    assert (track["rect"].width, track["rect"].height) == (8, 100)
    assert thumb["rect"].width == 8
    assert thumb["rect"].height == pytest.approx(bar.thumb_rect.height)
    assert thumb["rect"].height >= bar.min_thumb_size


def test_scrollbar_radius_not_theme_border_radius(default_theme):
    """自定义 ``border_radius`` 不再改变滚动条圆角（尺寸派生，F-PRIM-12）。"""
    name = f"_p2_scrollbar_radius_{next(_THEME_SEQ)}"
    theme_manager.register(Theme(SeedTokens(name=name, border_radius=14)))
    original = theme_manager.current_theme.name
    theme_manager.set_theme(name)
    try:
        theme = theme_manager.current_theme
        assert theme.border_radius_sm == 12
        bar = Scrollbar(mode="always", content_size=300, viewport_size=100, max_scroll=100)
        bar.layout(BoxConstraints.tight(8.0, 100.0))
        rects = _rect_calls(_render_scrollbar(bar))
        assert len(rects) == 2
        for call in rects:
            assert call["radius"] == bar.radius == 4.0
            assert call["radius"] != float(theme.border_radius_sm)
    finally:
        theme_manager.set_theme(original)


def test_scrollbar_layout_unchanged(default_theme):
    """圆角统一不改变布局：首选尺寸 / 布局尺寸 / 滑块长度口径保持。"""
    bar = Scrollbar(content_size=300, viewport_size=100, max_scroll=100)
    assert bar.get_preferred_size() == (8.0, 100)
    bar.layout(BoxConstraints.tight(8.0, 100.0))
    assert (bar.width, bar.height) == (8, 100)
    assert bar.thumb_rect.width == 8
    assert bar.thumb_rect.height == pytest.approx(bar.thumb_extent(100.0))

    horizontal = Scrollbar(orientation="horizontal", content_size=300, viewport_size=100, max_scroll=100)
    assert horizontal.get_preferred_size() == (100, 8.0)
    horizontal.layout(BoxConstraints.tight(100.0, 8.0))
    assert (horizontal.width, horizontal.height) == (100, 8)
