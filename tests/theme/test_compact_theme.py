"""compact 紧凑主题测试（T11）。"""

import pytest

from tiny_gui.core import Color
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import BoxConstraints, Tag
from tiny_gui.ui._metrics import (
    alert_metrics,
    cascader_metrics,
    control_metrics,
    descriptions_metrics,
    menu_metrics,
    popconfirm_metrics,
    result_metrics,
    segmented_metrics,
    skeleton_metrics,
    statistic_metrics,
    table_metrics,
    tabs_metrics,
    tag_metrics,
    tooltip_metrics,
    tree_metrics,
    tree_select_metrics,
)
from tiny_gui.ui.enums import ComponentSize


@pytest.fixture
def compact_theme():
    theme = Theme(SeedTokens(name="test-light-compact", compact=True))
    theme_manager.register(theme)
    try:
        yield theme
    finally:
        theme_manager.set_theme("light")


class TestCompactDerivation:
    def test_font_sizes(self):
        t = Theme(SeedTokens(name="c-font", compact=True))
        assert (t.font_size_xs, t.font_size_sm, t.font_size_base, t.font_size_lg, t.font_size_xl) == (
            10,
            10,
            12,
            14,
            16,
        )
        assert t.font_size_xxl == 22

    def test_line_heights(self):
        t = Theme(SeedTokens(name="c-line", compact=True))
        assert (t.line_height_sm, t.line_height_base, t.line_height_lg, t.line_height_xl) == (
            18,
            20,
            22,
            24,
        )
        assert t.line_height_xxl == 30

    def test_heights(self):
        t = Theme(SeedTokens(name="c-height", compact=True))
        assert (t.height_small, t.height_default, t.height_large) == (21, 28, 35)

    def test_control_padding_unchanged(self):
        t = Theme(SeedTokens(name="c-pad", compact=True))
        assert t.control_padding_horizontal == 12
        assert t.control_padding_horizontal_sm == 8
        assert t.control_padding_horizontal_lg == 16
        assert t.control_padding_vertical == 4

    def test_spacing_unchanged(self):
        t = Theme(SeedTokens(name="c-space", compact=True))
        assert (t.spacing_xxs, t.spacing_xs, t.spacing_sm, t.spacing_md) == (4, 8, 12, 16)

    def test_radius_unchanged(self):
        t = Theme(SeedTokens(name="c-radius", compact=True))
        assert t.border_radius == 6
        assert t.border_radius_sm == 4

    def test_default_theme_upstream(self):
        t = Theme(SeedTokens())
        assert t.compact is False
        assert t.font_size_base == 14
        assert (t.height_small, t.height_default, t.height_large) == (24, 32, 40)

    def test_dark_compact_combination(self):
        t = Theme(SeedTokens(name="c-dark", is_dark=True, compact=True))
        light_dark = Theme(SeedTokens(name="c-dark-ref", is_dark=True))
        assert t.compact is True and t.is_dark is True
        # 颜色与尺寸正交：暗色色板一致，尺寸紧凑
        assert t.primary == light_dark.primary
        assert t.bg_container == light_dark.bg_container
        assert t.height_default == 28
        assert t.font_size_base == 12

    def test_dark_theme_derives_dark_neutrals(self):
        """is_dark=True 未显式给中性基色时沿用 AntD darkAlgorithm 基色。"""
        t = Theme(SeedTokens(name="c-dark-auto", is_dark=True))
        assert t.bg_container == Color.from_hex("#141414")
        assert t.bg_elevated == Color.from_hex("#1F1F1F")
        assert t.text == Color(255, 255, 255, 217)  # rgba(255,255,255,0.85)

    def test_dark_theme_respects_custom_neutrals(self):
        t = Theme(SeedTokens(name="c-dark-custom", is_dark=True, color_bg_base="#101010"))
        assert t.bg_container == Color.from_hex("#101010").mix(Color.from_hex("#FFFFFF"), 0.08)


class TestCompactOverrides:
    def test_overrides_final(self):
        t = Theme(
            SeedTokens(
                name="c-ovr",
                compact=True,
                overrides={"height_default": 30, "font_size_base": 13},
            )
        )
        assert t.height_default == 30
        assert t.font_size_base == 13

    def test_unknown_token(self):
        with pytest.raises(ValueError):
            Theme(SeedTokens(name="c-bad", compact=True, overrides={"nope": 1}))

    def test_compact_not_overridable(self):
        with pytest.raises(ValueError):
            Theme(SeedTokens(name="c-prot", compact=True, overrides={"compact": False}))

    def test_component_overrides(self):
        t = Theme(
            SeedTokens(
                name="c-comp",
                compact=True,
                components={"Tag": {"height": 26}, "Segmented": {"height": 30}},
            )
        )
        theme_manager.register(t)
        try:
            theme_manager.set_theme("c-comp")
            assert tag_metrics(ComponentSize.MEDIUM)["height"] == 26
            assert segmented_metrics(ComponentSize.MEDIUM)["height"] == 30
        finally:
            theme_manager.set_theme("light")


class TestCompactMetrics:
    def test_control(self, compact_theme):
        theme_manager.set_theme(compact_theme.name)
        medium = control_metrics(ComponentSize.MEDIUM)
        assert medium == {
            "height": 28,
            "font_size": 12,
            "padding_x": 12,
            "padding_y": 4,
            "icon_gap": 4,
            "addon_pad_x": 11,
            "resize_handle_size": 12,
        }
        assert control_metrics(ComponentSize.SMALL)["height"] == 21
        assert control_metrics(ComponentSize.LARGE)["height"] == 35

    def test_tag_and_tabs(self, compact_theme):
        theme_manager.set_theme(compact_theme.name)
        assert [tag_metrics(size)["height"] for size in ComponentSize] == [18, 20, 24]
        assert [tabs_metrics(size)["tab_height"] for size in ComponentSize] == [28, 34, 40]

    def test_menu_context_tree(self, compact_theme):
        theme_manager.set_theme(compact_theme.name)
        assert menu_metrics()["item_height"] == 32
        assert menu_metrics()["indent"] == 24
        assert tree_metrics()["indent"] == 20

    def test_tooltip_popover_alert(self, compact_theme):
        theme_manager.set_theme(compact_theme.name)
        tooltip = tooltip_metrics()
        # Phase 3：Tooltip 增加字号 / 圆角 / 字重 token；紧凑断言只锁定内边距与最小宽度
        assert {key: tooltip[key] for key in ("padding_v", "padding_h", "min_width")} == {
            "padding_v": 4,
            "padding_h": 6,
            # antd minWidth = borderRadius×2 + sizePopupArrow(16) = 28（与档位无关）
            "min_width": 28,
        }
        # antd：Tooltip 字号继承 fontSize（font_size_base），紧凑档随 12
        assert tooltip["font_size"] == theme_manager.current_theme.font_size_base
        assert popconfirm_metrics()["padding_v"] == 10
        alert = alert_metrics()
        assert (alert["padding_v"], alert["padding_h"]) == (4, 8)
        assert (alert["padding_v_with_desc"], alert["padding_h_with_desc"]) == (20, 24)
        assert (alert["icon_size"], alert["icon_size_with_desc"]) == (12, 22)

    def test_new_component_metrics(self, compact_theme):
        theme_manager.set_theme(compact_theme.name)
        assert skeleton_metrics()["row_height"] == 14
        assert descriptions_metrics(ComponentSize.MEDIUM)["padding_v"] == 8
        assert statistic_metrics()["value_font_size"] == 22
        assert result_metrics()["icon_size"] == 56
        assert segmented_metrics(ComponentSize.MEDIUM)["item_padding_x"] == 9
        assert popconfirm_metrics()["min_width"] == 160
        assert cascader_metrics(ComponentSize.MEDIUM)["menu_width"] == 160
        assert tree_select_metrics()["max_height"] == 280
        # 表格 tree_indent 属于组件固定尺寸，compact 不改变；F-TB-18：15 → 16（4px 网格）
        assert table_metrics()["tree_indent"] == 16

    def test_theme_switch_updates_metrics(self, compact_theme):
        theme_manager.set_theme("light")
        assert control_metrics(ComponentSize.MEDIUM)["height"] == 32
        theme_manager.set_theme(compact_theme.name)
        assert control_metrics(ComponentSize.MEDIUM)["height"] == 28
        theme_manager.set_theme("light")
        assert control_metrics(ComponentSize.MEDIUM)["height"] == 32

    def test_component_layout_compact(self, compact_theme):
        theme_manager.set_theme(compact_theme.name)
        tag = Tag(text="标签")
        tag.layout(BoxConstraints(0, 200, 0, 200))
        assert tag.height == 20
        # antd Tag 字号取 fontSizeSM（compact 下 fontSize 12 → SM 10）
        assert tag.effective_font_size == 10
