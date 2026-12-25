"""compact 覆盖矩阵 + 4px 网格一致性回归（Console / PerfOverlay / GridView / Icon / Empty）。

对应审计项：
- F-GT-06：compact 覆盖矩阵缺口（console / perf_overlay / grid_view / icon / empty 无映射）；
- F-GT-08：面板级 padding 偏离 4px 网格（Console 水平 6 / PerfOverlay 10 / GridView 10）；
- F-GT-12 / F-CON-05：Console 行高改用 ``line_height_sm`` 令牌（日志行高 20）；
- Icon compact 尺寸：未显式 ``size`` 时按主题基准字号派生，显式 size 优先（§17）。

约定：
- 面板级 padding / spacing / width 必须落在 4px 网格上（compact 收缩后同样成立）；
- 行高 / 字号类令牌随主题字号阶梯派生（compact 基准字号 12 → 行高 18），
  属于字体度量，不参与 4px 网格断言。
"""

import pytest

from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import GridView, Icon, PerformanceOverlay, Window
from lyncui.ui._metrics import (
    _SCHEMA_KEYS,
    console_metrics,
    empty_metrics,
    grid_view_metrics,
    icon_metrics,
    perf_overlay_metrics,
)
from lyncui.ui.display.empty import Empty
from lyncui.ui.feedback.console import Console

_COMPACT_THEME_NAME = "_p2_compact_coverage"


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


def _is_4px_grid(value: int) -> bool:
    return value > 0 and value % 4 == 0


# ==================== 默认主题：4px 网格基线 ====================


def test_console_default_metrics_on_4px_grid(default_theme):
    metrics = console_metrics()
    assert metrics["padding_x"] == 8
    assert metrics["padding_y"] == 4
    assert _is_4px_grid(metrics["padding_x"])
    assert _is_4px_grid(metrics["padding_y"])
    # 行高走 line_height_sm 令牌（日志/代码行高 20，GUIDE_design §3.3）
    assert metrics["line_height"] == default_theme.line_height_sm == 20
    assert metrics["line_spacing"] == 2
    assert metrics["scrollbar_gap"] == 2


def test_perf_overlay_default_metrics_on_4px_grid(default_theme):
    metrics = perf_overlay_metrics()
    assert metrics["padding"] == 12
    assert _is_4px_grid(metrics["padding"])
    assert _is_4px_grid(metrics["width"])
    assert _is_4px_grid(metrics["corner_margin"])
    assert perf_overlay_metrics()["close_size"] == 12
    assert PerformanceOverlay().get_preferred_size()[0] == 232


def test_grid_view_default_metrics_on_4px_grid(default_theme):
    metrics = grid_view_metrics()
    assert metrics["spacing"] == 12
    assert metrics["run_spacing"] == 12
    assert _is_4px_grid(metrics["spacing"])
    assert _is_4px_grid(metrics["run_spacing"])


def test_icon_default_size_derives_from_font_size_base(default_theme):
    metrics = icon_metrics()
    assert metrics["size"] == default_theme.font_size_base + 2 == 16
    assert _is_4px_grid(metrics["size"])
    # 空态图标默认 100（controlHeightLG 40 × 2.5，4px 网格）
    assert empty_metrics()["icon_size"] == 100
    assert _is_4px_grid(empty_metrics()["icon_size"])


# ==================== compact：覆盖矩阵收缩 ====================


def test_console_compact_metrics_shrink(compact_theme):
    metrics = console_metrics()
    # padding_x 8 → 4（4px 网格），line_spacing 2 → 0（收缩）
    assert metrics["padding_x"] == 4
    assert _is_4px_grid(metrics["padding_x"])
    assert metrics["padding_x"] < 8
    assert metrics["padding_y"] == 4
    assert metrics["line_spacing"] == 0
    assert metrics["line_spacing"] < 2
    # 行高随 line_height_sm 令牌收缩（20 → 18）；字号已随主题（font_size_sm 12 → 10）
    assert metrics["line_height"] == compact_theme.line_height_sm == 18
    assert metrics["line_height"] < 20
    assert compact_theme.font_size_sm == 10


def test_perf_overlay_compact_metrics_shrink(compact_theme):
    metrics = perf_overlay_metrics()
    assert metrics["width"] == 200
    assert metrics["padding"] == 8
    assert _is_4px_grid(metrics["width"])
    assert _is_4px_grid(metrics["padding"])
    assert metrics["width"] < 232
    assert metrics["padding"] < 12
    # header / FPS 行 / 波动图与内容间距同步收缩，保持面板不塌
    assert metrics["header_height"] == 16
    assert metrics["fps_row_height"] == 28
    assert metrics["chart_height"] == 36
    assert metrics["content_gap"] == 4
    assert metrics["header_height"] < 18
    assert metrics["fps_row_height"] < 30
    assert metrics["chart_height"] < 42


def test_grid_view_compact_metrics_shrink(compact_theme):
    metrics = grid_view_metrics()
    assert metrics["spacing"] == 8
    assert metrics["run_spacing"] == 8
    assert _is_4px_grid(metrics["spacing"])
    assert _is_4px_grid(metrics["run_spacing"])
    assert metrics["spacing"] < 12


def test_icon_compact_size_follows_font_size_base(compact_theme):
    assert compact_theme.font_size_base == 12
    assert icon_metrics()["size"] == compact_theme.font_size_base + 2 == 14
    assert icon_metrics()["size"] < 16


def test_empty_compact_icon_size_shrinks(compact_theme):
    # antd compact：controlHeightLG 35 × 2.5 ≈ 88（4px 网格）
    assert empty_metrics()["icon_size"] == 88
    assert empty_metrics()["icon_size"] < 100
    assert _is_4px_grid(empty_metrics()["icon_size"])


# ==================== metrics key 稳定性 ====================


def test_metrics_keys_stable_across_themes(default_theme, compact_theme):
    """compact 只替换值，保持 schema 声明的 key 集合不变。"""
    assert set(console_metrics()) == set(_SCHEMA_KEYS["console"])
    assert set(perf_overlay_metrics()) == set(_SCHEMA_KEYS["perf_overlay"])
    # Phase 3：Empty 补了图形 / 文案几何与字号 token，key 集合仍以 schema 为唯一来源
    assert set(empty_metrics()) == set(_SCHEMA_KEYS["empty"])
    assert {"icon_size", "padding", "gap", "description_font_size"} <= set(empty_metrics())
    assert set(icon_metrics()) == set(_SCHEMA_KEYS["icon"]) == {"size", "border_radius"}
    assert set(grid_view_metrics()) == set(_SCHEMA_KEYS["grid_view"]) == {"spacing", "run_spacing"}


# ==================== 组件读取层：默认值 / 显式值优先 ====================


def test_console_instance_reads_metrics_padding(default_theme):
    console = Console()
    assert console.padding_x == 8
    assert console.padding_y == 4
    assert console.line_spacing == 2


def test_console_instance_compact_padding(compact_theme):
    console = Console()
    assert console.padding_x == 4
    assert console.line_spacing == 0


def test_icon_size_default_derived_in_default_theme(default_theme):
    assert Icon().size == 16


def test_icon_size_default_and_explicit_priority(compact_theme):
    # compact：默认派生收缩到 14
    assert Icon().size == 14
    # 显式 size 优先（compact 下不收缩）
    assert Icon(size=24).size == 24
    assert Icon(size=16).size == 16
    # 运行期赋值同样走「显式值优先」
    icon = Icon()
    icon.size = 20
    assert icon.size == 20
    icon.size = None
    assert icon.size == 14  # 回到 compact 派生默认值


def test_grid_view_spacing_default_and_explicit_priority(compact_theme):
    assert GridView().spacing == 8
    assert GridView().run_spacing == 8
    assert GridView(spacing=20, run_spacing=24).spacing == 20
    assert GridView(spacing=20, run_spacing=24).run_spacing == 24
    grid = GridView()
    grid.spacing = 32
    assert grid.spacing == 32
    grid.spacing = None
    assert grid.spacing == 8  # 回到 compact 派生默认值
    assert grid.run_spacing == 8


def test_empty_default_image_uses_compact_icon_size(compact_theme):
    empty = Empty()
    assert empty._image_widget is not None
    assert empty._image_widget.size == 88


def test_perf_overlay_preferred_width_compact(compact_theme):
    assert PerformanceOverlay().get_preferred_size()[0] == 200


# ==================== Console 行高：line_height 令牌驱动 ====================


def _mount_console(headless_runner):
    console = Console()
    console.write("line")
    window = Window(title="console-line-height", width=320, height=160, children=[console])
    runner = headless_runner(window)
    runner.pump_frame()
    return console, window, runner


def test_console_default_line_height_token(default_theme, headless_runner):
    console, _window, _runner = _mount_console(headless_runner)
    metric = console._metrics[0]
    # 行高节拍 = line_h + line_spacing = line_height 令牌（20）
    assert metric.line_h + console.line_spacing == console_metrics()["line_height"] == 20


def test_console_compact_line_height_token(compact_theme, headless_runner):
    console, _window, _runner = _mount_console(headless_runner)
    metric = console._metrics[0]
    # compact：行高 18（line_height_sm）+ 行间距 0 = 18，小于默认 20
    assert metric.line_h + console.line_spacing == console_metrics()["line_height"] == 18
    assert metric.line_h + console.line_spacing < 20


def test_console_metrics_component_override_keeps_line_height_key(default_theme):
    """Console 组件覆盖可作用于新增 line_height 键（只增不删的 schema 接线验证）。"""
    name = "_p2_console_line_height_override"
    theme_manager.register(
        Theme(SeedTokens(name=name, components={"Console": {"line_height": 24}}))
    )
    original = theme_manager.current_theme.name
    theme_manager.set_theme(name)
    try:
        assert console_metrics()["line_height"] == 24
        assert set(console_metrics()) == set(_SCHEMA_KEYS["console"])
    finally:
        theme_manager.set_theme(original)
