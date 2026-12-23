"""导航域 compact 覆盖（F-NAV-26，task-42）。

Pagination / Steps / Breadcrumb / Dropdown 在 compact 主题下收缩高度 / 间距，
收缩值保持 2px / 4px 网格；非 compact 基线零变化（既有默认主题断言继续成立）。

约定：
- 布局 / 间距类收缩值必须落在 2px / 4px 网格（``value % 2 == 0``）；
- 字号继续由主题字号阶梯（``font_size_sm`` …）派生，不在 compact 表里单独覆盖；
- compact 只替换值，schema 声明的 key 集合保持不变（整表替换不得丢 key）。
"""

import itertools

import pytest

from tiny_gui.platform.headless import HeadlessGraphicsContext
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import BoxConstraints, Breadcrumb, Pagination, Steps
from tiny_gui.ui._metrics import (
    _SCHEMA_KEYS,
    breadcrumb_metrics,
    dropdown_metrics,
    pagination_metrics,
    steps_metrics,
)
from tiny_gui.ui.enums import ComponentSize
from tiny_gui.ui.navigation.breadcrumb import BreadcrumbItem
from tiny_gui.ui.navigation.steps import StepItem

_SEQ = itertools.count()
_SIZES = (ComponentSize.SMALL, ComponentSize.MEDIUM, ComponentSize.LARGE)
_MEDIUM = ComponentSize.MEDIUM

#: 非 compact 基线（迁移前字面量 / task-42 前的默认值）
_PAGINATION_BASELINE = {
    "btn_size": {ComponentSize.SMALL: 24, ComponentSize.MEDIUM: 32, ComponentSize.LARGE: 40},
    # antd：small 12（最小正文）/ 默认 14 / large 14
    "font_size": {ComponentSize.SMALL: 12, ComponentSize.MEDIUM: 14, ComponentSize.LARGE: 14},
    # antd itemSpacing：small marginXXS(4) / 默认 marginXS(8) / large marginSM(12)
    "gap": {ComponentSize.SMALL: 4, ComponentSize.MEDIUM: 8, ComponentSize.LARGE: 12},
    "simple_label_pad": 8,
    "total_gap": 16,
    "jump_gap": 6,
    "extra_gap": 4,
    "arrow_size": 12,
    "size_select_width": 92,
    "jump_input_width": {
        ComponentSize.SMALL: 48,
        ComponentSize.MEDIUM: 50,
        ComponentSize.LARGE: 50,
    },
}

_STEPS_BASELINE = {
    "step_height": 80,
    "step_width": 160,
    "preferred_height": 60,
    "circle_radius": 16,
    "circle_gap": 4,
    "title_gap": 4,
    "desc_gap": 2,
    "line_gap": 4,
    "vertical_text_gap": 8,
    "vertical_width": 200,
    "check_size": 4,
    "number_size": 8,
    "icon_slot": 20,
    # antd Steps：titleFontSize=fontSizeLG / iconFontSize=fontSize(14)；
    # 标题无 fontWeight 声明（400）；rail-size=lineWidth(1)
    "title_font_size": 16,
    "desc_font_size": 14,
    "number_font_size": 14,
    "title_weight": 400,
    "number_weight": 600,
    "desc_weight": 400,
    "line_width": 1,
    "check_line_width": 2,
}

_BREADCRUMB_BASELINE = {"line_height": 20, "separator_margin_x": 8}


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
    name = f"_nav_compact_{next(_SEQ)}"
    theme = Theme(SeedTokens(name=name, compact=True))
    theme_manager.register(theme)
    theme_manager.set_theme(name)
    try:
        yield theme
    finally:
        theme_manager.set_theme(original)


def _is_2px_grid(value: int) -> bool:
    return value > 0 and value % 2 == 0


# ==================== 非 compact 基线零变化 ====================


class TestNonCompactBaseline:
    def test_pagination_baseline_unchanged(self, default_theme):
        for size in _SIZES:
            metrics = pagination_metrics(size)
            assert metrics["btn_size"] == _PAGINATION_BASELINE["btn_size"][size]
            assert metrics["font_size"] == _PAGINATION_BASELINE["font_size"][size]
            for key in (
                "simple_label_pad",
                "total_gap",
                "jump_gap",
                "extra_gap",
                "arrow_size",
                "size_select_width",
            ):
                assert metrics[key] == _PAGINATION_BASELINE[key], key
            # per-size 维度（antd itemSpacing / quickJumperInputWidth）
            for key in ("gap", "jump_input_width"):
                assert metrics[key] == _PAGINATION_BASELINE[key][size], (key, size)

    def test_steps_baseline_unchanged(self, default_theme):
        metrics = steps_metrics()
        assert metrics == _STEPS_BASELINE
        # F-NAV-20：圆点 32 / 图标槽 20 已进 metrics
        assert metrics["circle_radius"] * 2 == 32
        assert metrics["icon_slot"] == 20

    def test_breadcrumb_baseline_unchanged(self, default_theme):
        metrics = breadcrumb_metrics()
        assert metrics["line_height"] == _BREADCRUMB_BASELINE["line_height"]
        assert metrics["line_height"] == default_theme.line_height_sm
        assert metrics["separator_margin_x"] == _BREADCRUMB_BASELINE["separator_margin_x"]

    def test_dropdown_baseline_unchanged(self, default_theme):
        # Dropdown 集中对齐 antd Dropdown 独立几何：controlHeight 32 / paddingXXS 4 /
        # 行间距 0 / item 圆角 borderRadiusSM 4 / 面板圆角 borderRadiusLG 8。
        from tiny_gui.ui._metrics import menu_metrics

        metrics = dropdown_metrics()
        assert set(metrics) == set(_SCHEMA_KEYS["dropdown"])
        assert metrics != menu_metrics()
        assert metrics["item_height"] == default_theme.height_default == 32
        assert metrics["item_pad_x"] == default_theme.control_padding_horizontal == 12
        assert metrics["panel_pad_y"] == 4
        assert metrics["item_margin_y"] == 0
        assert metrics["hover_inset"] == 4
        assert metrics["item_border_radius"] == default_theme.border_radius_sm == 4
        assert metrics["panel_border_radius"] == default_theme.border_radius_lg == 8
        assert metrics["font_size"] == default_theme.font_size_base == 14
        assert metrics["divider_height"] == 9
        # Menu 保持 antd vertical 40px 行高 + 4px 行间距，不受 Dropdown 影响。
        assert menu_metrics()["item_height"] == 40
        assert menu_metrics()["item_margin_y"] == 4


# ==================== compact 收缩 ====================


class TestCompactPagination:
    def test_compact_pagination_shrinks(self, compact_theme):
        for size in _SIZES:
            metrics = pagination_metrics(size)
            assert set(metrics) == set(_SCHEMA_KEYS["pagination"])
            assert metrics["btn_size"] < _PAGINATION_BASELINE["btn_size"][size]
            for key in (
                "simple_label_pad",
                "total_gap",
                "jump_gap",
                "extra_gap",
                "arrow_size",
                "size_select_width",
            ):
                assert metrics[key] < _PAGINATION_BASELINE[key], key
                assert _is_2px_grid(metrics[key]), key
            # per-size 维度（antd itemSpacing / quickJumperInputWidth）
            for key in ("gap", "jump_input_width"):
                assert metrics[key] < _PAGINATION_BASELINE[key][size], (key, size)
                assert _is_2px_grid(metrics[key]), (key, size)

    def test_compact_pagination_values(self, compact_theme):
        expected = {
            ComponentSize.SMALL: 20,
            ComponentSize.MEDIUM: 28,
            ComponentSize.LARGE: 36,
        }
        for size, btn_size in expected.items():
            metrics = pagination_metrics(size)
            assert metrics["btn_size"] == btn_size
            assert metrics["gap"] == 2
            assert metrics["arrow_size"] == 10

    def test_pagination_component_reads_compact_btn_size(self, compact_theme):
        pagination = Pagination(total=100)
        assert pagination.effective_btn_size == 28
        assert pagination.effective_gap == 2


class TestCompactSteps:
    def test_compact_steps_shrinks(self, compact_theme):
        metrics = steps_metrics()
        assert set(metrics) == set(_SCHEMA_KEYS["steps"])
        # 圆点 32 → 28（直径收缩 4）；步宽 / 步高 / 间距小幅收缩
        assert metrics["circle_radius"] * 2 == 28
        for key in (
            "step_height",
            "step_width",
            "preferred_height",
            "circle_gap",
            "line_gap",
            "vertical_width",
            "icon_slot",
        ):
            assert metrics[key] < _STEPS_BASELINE[key], key
        # title_gap / vertical_text_gap 非 compact 基线已收到 4 / 8（网格下限），compact 保持同值
        assert metrics["title_gap"] == _STEPS_BASELINE["title_gap"] == 4
        assert metrics["vertical_text_gap"] == _STEPS_BASELINE["vertical_text_gap"] == 8
        for key in (
            "step_height",
            "step_width",
            "preferred_height",
            "circle_gap",
            "title_gap",
            "line_gap",
            "vertical_text_gap",
            "vertical_width",
            "icon_slot",
        ):
            assert _is_2px_grid(metrics[key]), key
        # 不再收缩的固定键保持基线
        assert metrics["desc_gap"] == _STEPS_BASELINE["desc_gap"]
        assert metrics["check_size"] == _STEPS_BASELINE["check_size"]
        assert metrics["number_size"] == _STEPS_BASELINE["number_size"]

    def test_steps_component_reads_compact_geometry(self, compact_theme):
        steps = Steps(
            items=[StepItem(title="a"), StepItem(title="b"), StepItem(title="c")],
            current=0,
        )
        ctx = HeadlessGraphicsContext()
        steps.layout(BoxConstraints.loose(3 * steps_metrics()["step_width"], 120))
        steps.paint(ctx)
        ellipses = [call for call in ctx.calls if call["method"] == "draw_ellipse"]
        assert ellipses
        assert all(call["rect"].width == 28.0 for call in ellipses)
        expected_height = max(
            float(steps_metrics()["preferred_height"]),
            2 * float(steps_metrics()["circle_radius"])
            + float(steps_metrics()["circle_gap"])
            + float(steps_metrics()["title_gap"])
            + float(steps_metrics()["title_font_size"])
            * float(compact_theme.line_height_lg)
            / float(compact_theme.font_size_lg),
        )
        assert steps.get_preferred_size() == pytest.approx(
            (float(3 * steps_metrics()["step_width"]), expected_height)
        )


class TestCompactBreadcrumb:
    def test_compact_breadcrumb_shrinks(self, compact_theme):
        metrics = breadcrumb_metrics()
        assert set(metrics) == set(_SCHEMA_KEYS["breadcrumb"])
        assert metrics["line_height"] == compact_theme.line_height_sm == 18
        assert metrics["line_height"] < _BREADCRUMB_BASELINE["line_height"]
        assert metrics["separator_margin_x"] == 4
        assert metrics["separator_margin_x"] < _BREADCRUMB_BASELINE["separator_margin_x"]
        assert _is_2px_grid(metrics["line_height"])
        assert _is_2px_grid(metrics["separator_margin_x"])

    def test_breadcrumb_component_reads_compact_line_height(self, compact_theme):
        crumb = Breadcrumb(items=[BreadcrumbItem(title="A", path="/a"), BreadcrumbItem(title="B")])
        crumb.layout(BoxConstraints(0, 400, 0, 60))
        assert crumb.height >= float(breadcrumb_metrics()["line_height"]) == 18.0
        # 分隔符左右留白按 compact metrics（4px）下传
        assert crumb._sep_nodes[0].padding == (4, 0, 4, 0)


class TestCompactDropdown:
    def test_compact_dropdown_shrinks(self, compact_theme):
        metrics = dropdown_metrics()
        assert set(metrics) == set(_SCHEMA_KEYS["dropdown"])
        # compact：antd controlHeight 32 → 28；面板留白 4 / 行间距 0 / 水平 padding 12 不变。
        assert metrics["item_height"] == compact_theme.height_default == 28
        assert metrics["font_size"] == 12
        assert metrics["panel_pad_y"] == 4
        assert metrics["item_margin_y"] == 0


# ==================== key 集合稳定性 ====================


def test_nav_metrics_keys_stable_across_themes(default_theme, compact_theme):
    """compact 只替换值，key 集合与 schema 声明一致（不得整表丢 key）。"""
    for schema, getter in (
        ("steps", steps_metrics),
        ("breadcrumb", breadcrumb_metrics),
    ):
        assert set(getter()) == set(_SCHEMA_KEYS[schema]), schema
    # Dropdown 独立 dropdown schema：几何不再随 Menu，key 集合与声明一致。
    from tiny_gui.ui._metrics import menu_metrics

    assert set(dropdown_metrics()) == set(_SCHEMA_KEYS["dropdown"])
    assert dropdown_metrics() != menu_metrics()
    for size in _SIZES:
        assert set(pagination_metrics(size)) == set(_SCHEMA_KEYS["pagination"])
