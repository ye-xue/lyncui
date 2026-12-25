"""Scrollbar / Splitter compact 档回归（F-PRIM-15 / F-GT-06）。

覆盖：
- 非 compact（light）基线值不变；
- compact 收缩值锁定（scrollbar 8 → 6 / 20 → 16；splitter 按 -2 / -4 收缩）；
- 收缩值保持 2px 倍数，``handle_thickness`` 1px 线宽是可见性下限不收缩；
- compact 只替换值、不增删 schema key（整表替换不得丢 key）；
- 组件层经 ``ui/_metrics.py`` 出口读 compact 值，实例覆盖优先于 compact。

约定（AGENTS §6 / §17）：
- 组件禁止在构造期快照主题值，尺寸一律经 ``effective_xxx`` / metrics 出口读取；
- compact 属于主题档位，值走 ``_metrics.py``，不得在组件内写 compact 分支。
"""

import pytest

from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import Scrollbar, Splitter
from lyncui.ui._metrics import (
    _SCHEMA_KEYS,
    COMPONENT_METRICS_SCHEMA,
    METRICS_SCHEMAS,
    scrollbar_metrics,
    splitter_metrics,
)
from lyncui.ui.enums import ComponentSize

_COMPACT_THEME_NAME = "_p3_compact_lowlevel"

#: 非 compact 基线（antd 默认语义值，改动即视觉回归）
_DEFAULT_SCROLLBAR = {"size": 8, "min_thumb_size": 20}
_DEFAULT_SPLITTER = {
    "bar_size": 6,
    "handle_size": 20,
    "handle_thickness": 1,
    "icon_size": 8,
    "button_size": 20,
    # Phase 3 ComponentToken：折叠按钮圆角（compact 不收缩）
    "border_radius": 4,
}

#: compact 收缩值（保持 2px 倍数；1px 线宽除外）
_COMPACT_SCROLLBAR = {"size": 6, "min_thumb_size": 16}
_COMPACT_SPLITTER = {
    "bar_size": 4,
    "handle_size": 16,
    "handle_thickness": 1,
    "icon_size": 6,
    "button_size": 16,
    "border_radius": 4,
}


@pytest.fixture
def default_theme():
    """切到默认 light 主题，测试结束恢复原主题。"""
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
    theme_manager.register(Theme(SeedTokens(name=_COMPACT_THEME_NAME, compact=True)))
    theme_manager.set_theme(_COMPACT_THEME_NAME)
    try:
        yield theme_manager.current_theme
    finally:
        theme_manager.set_theme(original)


def _is_2px_multiple(value: int) -> bool:
    return value > 0 and value % 2 == 0


# ==================== 非 compact 基线：旧值零变化 ====================


def test_scrollbar_default_metrics_unchanged(default_theme):
    assert scrollbar_metrics() == _DEFAULT_SCROLLBAR


def test_splitter_default_metrics_unchanged(default_theme):
    assert splitter_metrics() == _DEFAULT_SPLITTER


# ==================== compact：收缩值锁定 ====================


def test_scrollbar_compact_metrics_shrink(compact_theme):
    metrics = scrollbar_metrics()
    assert metrics == _COMPACT_SCROLLBAR
    assert metrics["size"] < _DEFAULT_SCROLLBAR["size"]
    assert metrics["min_thumb_size"] < _DEFAULT_SCROLLBAR["min_thumb_size"]
    assert _is_2px_multiple(metrics["size"])
    assert _is_2px_multiple(metrics["min_thumb_size"])


def test_splitter_compact_metrics_shrink(compact_theme):
    metrics = splitter_metrics()
    assert metrics == _COMPACT_SPLITTER
    for key in ("bar_size", "handle_size", "icon_size", "button_size"):
        assert metrics[key] < _DEFAULT_SPLITTER[key], key
        assert _is_2px_multiple(metrics[key]), key
    # 1px 分割线是可见性下限：compact 不收缩（否则线消失）
    assert metrics["handle_thickness"] == _DEFAULT_SPLITTER["handle_thickness"] == 1


# ==================== schema / 组件别名登记 ====================


def test_schema_keys_stable_across_themes(compact_theme):
    """compact 整表替换只改值，schema 声明的 key 集合必须保持。"""
    assert set(scrollbar_metrics()) == set(_SCHEMA_KEYS["scrollbar"]) == {"size", "min_thumb_size"}
    assert set(splitter_metrics()) == set(_SCHEMA_KEYS["splitter"]) == set(_DEFAULT_SPLITTER)


def test_component_alias_registered_for_compact_override():
    """紧凑值必须能被 ``components=`` 覆盖，故 schema / 别名登记必须存在。"""
    assert COMPONENT_METRICS_SCHEMA["Scrollbar"] == "scrollbar"
    assert COMPONENT_METRICS_SCHEMA["Splitter"] == "splitter"
    assert METRICS_SCHEMAS["Scrollbar"] is METRICS_SCHEMAS["scrollbar"]
    assert METRICS_SCHEMAS["Splitter"] is METRICS_SCHEMAS["splitter"]
    for size in ComponentSize:
        assert set(METRICS_SCHEMAS["scrollbar"][size]) == set(_SCHEMA_KEYS["scrollbar"])
        assert set(METRICS_SCHEMAS["splitter"][size]) == set(_SCHEMA_KEYS["splitter"])


# ==================== 组件读取层 ====================


def test_scrollbar_component_reads_compact_metrics(compact_theme):
    bar = Scrollbar()
    assert bar.fixed_size == 6.0
    assert bar.min_thumb_size == 16.0
    # 胶囊圆角 = 轨道 / 2，随 compact 自动收缩（F-PRIM-12）
    assert bar.radius == 3.0
    assert bar.get_preferred_size()[0] == 6.0


def test_scrollbar_thumb_extent_uses_compact_min_thumb(compact_theme):
    """compact 绝对下限生效：轨道 100 的比例下限 8 < 16，滑块按 16 起步。"""
    bar = Scrollbar(content_size=1000, viewport_size=100, max_scroll=900)
    assert bar.thumb_extent(100) == 16.0

    theme_manager.set_theme("light")
    assert bar.thumb_extent(100) == 20.0


def test_splitter_component_reads_compact_metrics(compact_theme):
    assert Splitter().bar_size == 4


def test_explicit_component_override_wins_over_compact(compact_theme):
    """优先级：组件覆盖 > compact 档位（AGENTS §6 / §17）。"""
    name = "_p3_compact_lowlevel_override"
    theme_manager.register(
        Theme(
            SeedTokens(
                name=name,
                compact=True,
                components={
                    "Scrollbar": {"size": 10, "min_thumb_size": 24},
                    "Splitter": {"bar_size": 10},
                },
            )
        )
    )
    original = theme_manager.current_theme.name
    theme_manager.set_theme(name)
    try:
        assert scrollbar_metrics()["size"] == 10
        assert scrollbar_metrics()["min_thumb_size"] == 24
        assert splitter_metrics()["bar_size"] == 10
        # 未覆盖的 compact 收缩值保持
        assert splitter_metrics()["handle_size"] == 16
    finally:
        theme_manager.set_theme(original)


# ==================== 主题切换：缓存失效 ====================


def test_theme_switch_updates_lowlevel_metrics(compact_theme):
    assert scrollbar_metrics()["size"] == 6
    assert splitter_metrics()["bar_size"] == 4

    theme_manager.set_theme("light")
    assert scrollbar_metrics() == _DEFAULT_SCROLLBAR
    assert splitter_metrics() == _DEFAULT_SPLITTER

    theme_manager.set_theme(_COMPACT_THEME_NAME)
    assert scrollbar_metrics() == _COMPACT_SCROLLBAR
    assert splitter_metrics() == _COMPACT_SPLITTER
