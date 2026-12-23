"""展示组件 compact 补档（F-DA-28，task-44）。

Avatar / Card / Progress / Badge / Empty / Divider 在 compact 主题下收缩尺寸 / 间距，
收缩值保持 2px / 4px 网格；非 compact 基线零变化（既有默认主题断言继续成立）。

约定：
- 布局 / 间距类收缩值落在 2px / 4px 网格；1px 线宽不参与收缩；
- 字号继续由主题字号阶梯（``font_size_sm`` …）派生，不在 compact 表里单独覆盖；
- compact 只替换值，schema 声明的 key 集合保持不变（整表替换不得丢 key）。
"""

from __future__ import annotations

import itertools

import pytest

from tests.ui.display._spy_context import SpyContext
from tiny_gui.core.text_utils import estimate_text_width
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import Avatar, Badge, BoxConstraints, Card, Divider, Empty, Progress, Text
from tiny_gui.ui._metrics import (
    _SCHEMA_KEYS,
    avatar_metrics,
    badge_metrics,
    card_metrics,
    divider_metrics,
    empty_metrics,
    progress_metrics,
)
from tiny_gui.ui.enums import ComponentSize

_SEQ = itertools.count()
_SMALL = ComponentSize.SMALL
_MEDIUM = ComponentSize.MEDIUM
_LARGE = ComponentSize.LARGE
_SIZES = (_SMALL, _MEDIUM, _LARGE)

#: 非 compact 基线（task-44 前的默认值，改动即视觉回归）
_AVATAR_BASELINE = {_SMALL: 24, _MEDIUM: 32, _LARGE: 40}
_CARD_BASELINE = {
    "padding": 24,
    "header_padding": 24,
    "actions_padding": 12,
    "content_gap": 8,
}
_PROGRESS_BASELINE = {
    _SMALL: {"bar_height": 6, "circle_size": 60},
    _MEDIUM: {"bar_height": 8, "circle_size": 120},
    _LARGE: {"bar_height": 12, "circle_size": 160},
}
_BADGE_BASELINE = {
    "count_size": 16,
    "dot_size": 6,
    "offset": 4,
    "text_width_ratio": 70,
    # Phase 3 ComponentToken：字号 / 字重 / 内边距
    "font_size": 12,
    # antd Badge textFontWeight = 'normal'(400)
    "font_weight": 400,
    "padding": 4,
    # antd Badge statusSize
    "status_size": 6,
}
_EMPTY_BASELINE = {
    "icon_size": 100,
    "padding": 8,
    # Phase 3 ComponentToken：图形 / 文案几何与字号
    "gap": 8,
    "description_font_size": 14,
    "details_font_size": 12,
    "border_width": 1,
    "graphic_radius": 4,
    "description_weight": 400,
    "details_weight": 400,
}
_DIVIDER_BASELINE = {
    "margin_vertical": 24,
    "margin_vertical_with_title": 16,
    "margin_vertical_small": 8,
    "margin_vertical_medium": 16,
    "margin_horizontal": 8,
    "title_padding": 16,
    "line_width": 1,
    "dash_on": 5,
    "dash_off": 3,
    # Phase 3 ComponentToken：标题字号 / 字重（plain 档单独成 key）
    "title_font_size": 16,
    "plain_title_font_size": 14,
    # antd -with-text fontWeight = 500
    "title_font_weight": 500,
    "plain_title_font_weight": 400,
}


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
    name = f"_display_compact_{next(_SEQ)}"
    theme_manager.register(Theme(SeedTokens(name=name, compact=True)))
    theme_manager.set_theme(name)
    try:
        yield theme_manager.current_theme
    finally:
        theme_manager.set_theme(original)


def _is_2px_grid(value: int) -> bool:
    return value > 0 and value % 2 == 0


def _is_4px_grid(value: int) -> bool:
    return value > 0 and value % 4 == 0


def _render(component, width: float = 120, height: float = 120) -> SpyContext:
    component.layout(BoxConstraints.tight(width, height))
    context = SpyContext()
    component.render(context)
    return context


def _schema_getters():
    return {
        "avatar": lambda: avatar_metrics(_MEDIUM),
        "card": card_metrics,
        "progress": lambda: progress_metrics(_MEDIUM),
        "badge": badge_metrics,
        "empty": empty_metrics,
        "divider": divider_metrics,
    }


# ==================== 非 compact 基线零变化 ====================


class TestNonCompactBaseline:
    def test_avatar_baseline_unchanged(self, default_theme):
        assert [avatar_metrics(size)["size"] for size in _SIZES] == [24, 32, 40]
        # antd：方形圆角 sm/md/lg = borderRadiusSM/BorderRadiusLG；三档文字字号统一 14
        assert set(avatar_metrics(_MEDIUM)) == {
            "size",
            "border_radius",
            "text_weight",
            "font_size",
            "icon_font_size",
        }
        assert avatar_metrics(_SMALL)["border_radius"] == 4
        assert avatar_metrics(_MEDIUM)["border_radius"] == 6
        assert avatar_metrics(_MEDIUM)["text_weight"] == 600
        assert avatar_metrics(_MEDIUM)["font_size"] == 14

    def test_card_baseline_unchanged(self, default_theme):
        assert card_metrics() == {
            # antd Card：bodyPadding / headerPadding = paddingLG(24)，actions 上下 paddingSM(12)
            "padding": 24,
            "header_padding": 24,
            "header_gap": 4,
            "content_gap": 8,
            "actions_gap": 16,
            "actions_padding": 12,
            "loading_size": 24,
            # 回退首选尺寸（原组件内字面量 300×200，迁入 metrics 后基线不变）
            "preferred_width": 300,
            "preferred_height": 200,
            # Phase 1 ComponentToken：标题 / 副标题字号、表面圆角与描边（Alias 派生）
            "header_font_size": 16,
            # antd headerHeight 公式的垂直内边距 = seed padding(16)
            "header_vertical_pad": 16,
            "subtitle_font_size": 12,
            "border_radius": 8,
            "border_width": 1,
        }

    def test_progress_baseline_unchanged(self, default_theme):
        for size in _SIZES:
            metrics = progress_metrics(size)
            assert metrics["bar_height"] == _PROGRESS_BASELINE[size]["bar_height"]
            assert metrics["circle_size"] == _PROGRESS_BASELINE[size]["circle_size"]
            assert metrics["info_gap"] == 8
            assert metrics["info_pad"] == 4

    def test_badge_baseline_unchanged(self, default_theme):
        assert badge_metrics() == _BADGE_BASELINE

    def test_empty_baseline_unchanged(self, default_theme):
        assert empty_metrics() == _EMPTY_BASELINE

    def test_divider_baseline_unchanged(self, default_theme):
        assert divider_metrics() == _DIVIDER_BASELINE
        # 默认值继续由主题 Alias 派生（自定义 spacing / 字号种子时同样跟随）
        assert divider_metrics()["margin_vertical"] == default_theme.spacing_lg
        assert divider_metrics()["margin_vertical_with_title"] == default_theme.spacing_md
        assert divider_metrics()["title_padding"] == default_theme.font_size_lg


# ==================== compact 收缩 ====================


class TestCompactDisplayMetrics:
    def test_avatar_compact_sizes(self, compact_theme):
        expected = {_SMALL: 20, _MEDIUM: 28, _LARGE: 36}
        for size in _SIZES:
            value = avatar_metrics(size)["size"]
            assert value == expected[size]
            assert value == _AVATAR_BASELINE[size] - 4
            assert value >= 20
            assert _is_4px_grid(value)

    def test_card_compact_shrinks(self, compact_theme):
        metrics = card_metrics()
        assert metrics["padding"] == 16
        assert metrics["header_padding"] == 16
        assert metrics["actions_padding"] == 8
        assert metrics["content_gap"] == 4
        for key in _CARD_BASELINE:
            assert metrics[key] < _CARD_BASELINE[key], key
            assert _is_4px_grid(metrics[key]), key
        # 未列入收缩项的键保持默认值
        assert metrics["header_gap"] == 4
        assert metrics["actions_gap"] == 16
        assert metrics["loading_size"] == 24

    def test_progress_compact_shrinks(self, compact_theme):
        expected_bar = {_SMALL: 4, _MEDIUM: 6, _LARGE: 10}
        # 基线环形 60/120/160 各 -8（compact 收缩量不变）
        expected_circle = {_SMALL: 52, _MEDIUM: 112, _LARGE: 152}
        for size in _SIZES:
            metrics = progress_metrics(size)
            assert metrics["bar_height"] == expected_bar[size]
            assert metrics["bar_height"] < _PROGRESS_BASELINE[size]["bar_height"]
            assert metrics["bar_height"] >= 4
            assert _is_2px_grid(metrics["bar_height"])
            assert metrics["circle_size"] == expected_circle[size]
            assert metrics["circle_size"] == _PROGRESS_BASELINE[size]["circle_size"] - 8
            assert _is_4px_grid(metrics["circle_size"])
            # 其余间距 -2（≥4）
            assert metrics["info_gap"] == 6
            assert metrics["info_gap"] < 8 and metrics["info_gap"] >= 4
            assert metrics["info_pad"] == 4  # 已达 ≥4 下限，不再收缩

    def test_badge_compact_shrinks(self, compact_theme):
        metrics = badge_metrics()
        assert metrics["count_size"] == 14
        assert metrics["dot_size"] == 4
        assert metrics["offset"] == 2
        # text_width_ratio 是文本估算口径（与尺寸无关），不参与 compact 收缩
        for key in ("count_size", "dot_size", "offset"):
            assert metrics[key] < _BADGE_BASELINE[key], key
            assert _is_2px_grid(metrics[key]), key
        assert metrics["text_width_ratio"] == _BADGE_BASELINE["text_width_ratio"]

    def test_empty_compact_shrinks(self, compact_theme):
        metrics = empty_metrics()
        assert metrics["icon_size"] == 88
        assert metrics["padding"] == 4
        assert metrics["icon_size"] < _EMPTY_BASELINE["icon_size"]
        assert metrics["padding"] < _EMPTY_BASELINE["padding"]
        assert _is_4px_grid(metrics["icon_size"])
        assert _is_4px_grid(metrics["padding"])

    def test_divider_compact_shrinks(self, compact_theme):
        metrics = divider_metrics()
        assert metrics["margin_vertical"] == 20
        assert metrics["margin_vertical_with_title"] == 12
        assert metrics["margin_vertical_medium"] == 12
        assert metrics["margin_vertical_small"] == 8
        assert metrics["margin_horizontal"] == 8
        assert metrics["title_padding"] == 12
        # 1px 线宽不参与收缩
        assert metrics["line_width"] == 1
        # 虚线节拍 5/3 → 4/2（2px 节拍）
        assert metrics["dash_on"] == 4
        assert metrics["dash_off"] == 2
        for key in (
            "margin_vertical",
            "margin_vertical_with_title",
            "margin_vertical_medium",
            "margin_vertical_small",
            "margin_horizontal",
            "title_padding",
        ):
            assert _is_4px_grid(metrics[key]), key
        assert metrics["margin_vertical"] < _DIVIDER_BASELINE["margin_vertical"]
        assert metrics["margin_vertical_with_title"] < _DIVIDER_BASELINE["margin_vertical_with_title"]
        assert metrics["title_padding"] < _DIVIDER_BASELINE["title_padding"]
        assert metrics["dash_on"] < _DIVIDER_BASELINE["dash_on"]
        assert metrics["dash_off"] < _DIVIDER_BASELINE["dash_off"]


# ==================== metrics key 稳定性 ====================


def test_metrics_keys_stable_in_default_theme(default_theme):
    for schema, getter in _schema_getters().items():
        assert set(getter()) == set(_SCHEMA_KEYS[schema]), schema


def test_metrics_keys_stable_in_compact_theme(compact_theme):
    for schema, getter in _schema_getters().items():
        assert set(getter()) == set(_SCHEMA_KEYS[schema]), schema


def test_component_override_wins_over_compact(default_theme):
    """优先级：组件覆盖 > compact 档位（AGENTS §6 / §17）。"""
    name = f"_display_compact_override_{next(_SEQ)}"
    theme_manager.register(
        Theme(
            SeedTokens(
                name=name,
                compact=True,
                components={"Avatar": {"size": 48}, "Divider": {"margin_vertical": 30}},
            )
        )
    )
    try:
        theme_manager.set_theme(name)
        assert avatar_metrics(_MEDIUM)["size"] == 48
        assert divider_metrics()["margin_vertical"] == 30
    finally:
        theme_manager.set_theme(default_theme.name)


# ==================== 组件读取层 ====================


class TestComponentConsumption:
    def test_avatar_reads_compact_size_and_font(self, compact_theme):
        # antd：三档 textFontSize 均为 fontSize；compact 档随主题字号阶梯（12）
        medium = Avatar(text="张", size="medium")
        assert medium.effective_avatar_size == 28
        assert medium.effective_font_size == compact_theme.font_size_base == 12

        small = Avatar(text="张", size="small")
        assert small.effective_avatar_size == 20
        assert small.effective_font_size == compact_theme.font_size_base == 12

        large = Avatar(text="张", size="large")
        assert large.effective_avatar_size == 36
        assert large.effective_font_size == compact_theme.font_size_base == 12

        # 显式像素尺寸优先于 compact 档位
        assert Avatar(text="张", size=64).effective_avatar_size == 64

    def test_card_reads_compact_padding(self, compact_theme):
        card = Card(title="标题", children=[Text(text="内容")])
        assert card.effective_padding == 16
        assert card.effective_header_padding == 16

        explicit = Card(title="标题", children=[Text(text="内容")], padding=20, header_padding=18)
        assert explicit.effective_padding == 20
        assert explicit.effective_header_padding == 18

    def test_progress_reads_compact_metrics(self, compact_theme):
        bar = Progress(percent=50)
        assert bar.effective_bar_height == 6
        gap = progress_metrics(bar.size)["info_gap"]
        assert bar._info_width == pytest.approx(
            estimate_text_width(bar._info_text(), bar.effective_font_size) + gap
        )
        # 首选高度使用 info_pad 下限（compact 保持 4）
        assert bar.get_preferred_size()[1] == max(
            bar.effective_bar_height, bar.effective_font_size + progress_metrics(bar.size)["info_pad"]
        )

        circle = Progress(percent=50, type="circle")
        assert circle.effective_circle_size == 112

        # 显式值优先于 compact 档位
        assert Progress(percent=50, bar_height=10).effective_bar_height == 10
        assert Progress(percent=50, type="circle", circle_size=200).effective_circle_size == 200

    def test_badge_reads_compact_geometry(self, compact_theme):
        count = Badge(count=8)
        # antd：角标中心落在锚点右上角（inset 0）
        assert count._badge_inset == 0
        context = _render(count, 24, 24)
        ellipses = [call for call in context.calls if call["method"] == "draw_ellipse"]
        assert ellipses and ellipses[-1]["rect"].height == pytest.approx(14.0)  # count_size

        dot = Badge(dot=True)
        dot_context = _render(dot, 24, 24)
        dot_ellipses = [call for call in dot_context.calls if call["method"] == "draw_ellipse"]
        assert dot_ellipses and dot_ellipses[-1]["rect"].height == pytest.approx(4.0)  # dot_size

    def test_empty_reads_compact_padding(self, compact_theme):
        empty = Empty()
        assert empty.padding == 4
        assert empty.spacing == compact_theme.spacing_xs == 8
        image_widget = empty._image_widget
        assert image_widget is not None
        assert image_widget.size == 88

    def test_divider_reads_compact_metrics(self, compact_theme):
        divider = Divider()
        assert divider.margin_vertical == 20
        assert divider.title_padding == 12
        assert divider.line_width == 1
        assert divider._segment_pattern() == (4, 2)

        with_title = Divider(title="标题")
        assert with_title.margin_vertical == 12
        assert with_title.title_padding == 12

        assert Divider(size="small").margin_vertical == 8
        assert Divider(size="medium").margin_vertical == 12
        assert Divider(size="large").margin_vertical == 20
        assert Divider(size="large", title="标题").margin_vertical == 12
        # plain 标题留白跟随标题字号（compact font_size_base = 12）
        assert Divider(title="标题", plain=True).title_padding == compact_theme.font_size_base == 12

        # 显式值优先
        assert Divider(margin_vertical=30).margin_vertical == 30
        assert Divider(title="x", title_padding=6).title_padding == 6

        # 虚线段按 compact 节拍绘制（首段宽度 = dash_on）
        dashed = Divider(variant="dashed")
        dashed_context = _render(dashed, 200, 24)
        rects = [call for call in dashed_context.calls if call["method"] == "draw_rectangle"]
        assert rects and rects[0]["rect"].width == pytest.approx(4.0)


class TestNonCompactComponentGeometry:
    def test_avatar_default_geometry(self, default_theme):
        medium = Avatar(text="张", size="medium")
        assert medium.effective_avatar_size == 32
        assert medium.effective_font_size == default_theme.font_size_base == 14

    def test_card_default_padding(self, default_theme):
        card = Card(title="标题", children=[Text(text="内容")])
        assert card.effective_padding == 24
        assert card.effective_header_padding == 24

    def test_progress_default_geometry(self, default_theme):
        assert Progress(percent=50).effective_bar_height == 8
        assert Progress(percent=50, type="circle").effective_circle_size == 120

    def test_badge_default_geometry(self, default_theme):
        # antd：角标中心落在锚点右上角（inset 0）
        assert Badge(count=8)._badge_inset == 0
        context = _render(Badge(count=8), 24, 24)
        ellipses = [call for call in context.calls if call["method"] == "draw_ellipse"]
        assert ellipses and ellipses[-1]["rect"].height == pytest.approx(16.0)
        assert Badge(dot=True)._badge_inset == 0

    def test_empty_default_padding(self, default_theme):
        empty = Empty()
        assert empty.padding == 8
        image_widget = empty._image_widget
        assert image_widget is not None
        assert image_widget.size == 100

    def test_divider_default_geometry(self, default_theme):
        divider = Divider()
        assert divider.margin_vertical == 24
        assert divider.title_padding == default_theme.font_size_lg == 16
        assert divider.line_width == 1
        assert divider._segment_pattern() == (5, 3)
        assert Divider(title="标题").margin_vertical == 16
        assert Divider(title="标题", plain=True).title_padding == default_theme.font_size_base == 14


def test_components_follow_theme_switch(default_theme):
    """运行期切换 compact 后，组件下一帧重读 metrics（不缓存构造期值）。"""
    avatar = Avatar(text="张", size="medium")
    card = Card(title="标题", children=[Text(text="内容")])
    divider = Divider()
    assert avatar.effective_avatar_size == 32
    assert card.effective_padding == 24
    assert divider.margin_vertical == 24

    name = f"_display_compact_switch_{next(_SEQ)}"
    theme_manager.register(Theme(SeedTokens(name=name, compact=True)))
    try:
        theme_manager.set_theme(name)
        assert avatar.effective_avatar_size == 28
        assert card.effective_padding == 16
        assert divider.margin_vertical == 20
    finally:
        theme_manager.set_theme(default_theme.name)
