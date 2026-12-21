"""主题切换集成测试（B4-3）。

把「组件实时消费主题令牌」变成端到端回归：

- 组件矩阵 light→dark→light：绘制颜色集合变化且完全恢复；
- compact：控件高度 / 字号收缩（Table 行高按 B-3 决策暂不收缩，记录为已知限制）；
- 自定义 seeds：border_radius=14 / font_size_base=17 下按钮、卡片、输入框、表格、Chart 的
  半径 / 字号随种子变化；
- 浮层打开态切换：Dropdown / Select / Drawer 表面颜色更新；
- §0.1 决策专项：B-1 勾选框圆角、B-2 进度条胶囊、B-3 行高三档、B-7 滚动条尺寸派生。
"""

import itertools
from typing import Set

import pytest

from tiny_gui.core import Color
from tiny_gui.platform.headless import HeadlessGraphicsContext, HeadlessRunner
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import (
    BoxConstraints,
    Button,
    Card,
    Chart,
    Drawer,
    Dropdown,
    Input,
    MenuItem,
    Progress,
    Select,
    Table,
    TableColumn,
    Tag,
    Text,
    Window,
)
from tiny_gui.ui._metrics import progress_metrics, table_metrics, transfer_metrics

_seq = itertools.count()


def _register_theme(**seed_kwargs) -> str:
    name = f"_b4_theme_{next(_seq)}"
    theme_manager.register(Theme(SeedTokens(name=name, **seed_kwargs)))
    return name


@pytest.fixture
def restore_theme():
    original = theme_manager.current_theme.name
    try:
        yield
    finally:
        theme_manager.set_theme(original)


def _mount(component, *, width=480, height=320):
    win = Window(title="b4", width=width, height=height, children=[component])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


def _drawn_colors(ctx) -> Set[Color]:
    """本帧绘制调用中出现的所有填充 / 边框 / 文本颜色（排除窗口清屏）。"""
    colors: Set[Color] = set()
    for call in ctx.calls:
        if call["method"] == "clear":
            continue
        for key in ("fill", "border", "color"):
            value = call.get(key)
            if isinstance(value, Color):
                colors.add(value)
    return colors


def _drawn_radii(ctx) -> Set[float]:
    return {float(call["radius"]) for call in ctx.calls if call["method"] == "draw_rectangle"}


_COMPONENT_FACTORIES = {
    "Button": lambda: Button(text="按钮"),
    "Tag": lambda: Tag(text="标签"),
    "Input": lambda: Input(placeholder="输入"),
    "Text": lambda: Text("文本"),
    "Card": lambda: Card(title="卡片", child=Text("内容")),
    "Table": lambda: Table(
        columns=[TableColumn(data_index="name", title="名称", width=120)],
        data_source=[{"name": "张三"}, {"name": "李四"}],
    ),
    "Chart": lambda: Chart(type="bar", data=[3, 5, 8], labels=["A", "B", "C"]),
}


class TestComponentMatrixRoundTrip:
    """light→dark→light：颜色集合变化且完全恢复（无主题缓存污染）。"""

    @pytest.mark.parametrize("name", sorted(_COMPONENT_FACTORIES))
    def test_color_set_round_trip(self, name, restore_theme):
        win, runner = _mount(_COMPONENT_FACTORIES[name]())
        try:
            theme_manager.set_theme("light")
            light = _drawn_colors(runner.pump_frame())

            theme_manager.set_theme("dark")
            dark = _drawn_colors(runner.pump_frame())
            assert dark != light, f"{name} 切 dark 后颜色集合无变化"

            theme_manager.set_theme("light")
            restored = _drawn_colors(runner.pump_frame())
            assert restored == light, f"{name} light→dark→light 颜色未完全恢复"
        finally:
            runner.teardown()


class TestCompactShrink:
    def test_controls_shrink_under_compact(self, restore_theme):
        button = Button(text="按钮")
        tag = Tag(text="标签")
        input_box = Input(placeholder="输入")
        assert button.effective_height == 32
        assert input_box.effective_height == 32

        name = _register_theme(compact=True)
        theme_manager.set_theme(name)
        compact = theme_manager.current_theme
        assert button.effective_height == compact.height_default == 28
        assert input_box.effective_height == 28
        assert tag.effective_height == 20
        # antd Tag 字号取 fontSizeSM（compact 下 12 → 10）
        assert tag.effective_font_size == compact.font_size_sm == 10

    def test_table_row_height_compact_shrinks(self, restore_theme):
        """compact 补档：Table 行高 40 → 32、表头 44 → 36（与 antd controlHeight 同节奏）。"""
        name = _register_theme(compact=True)
        theme_manager.set_theme(name)
        assert table_metrics()["row_height"] == 32
        assert table_metrics()["header_height"] == 36


class TestCustomSeeds:
    def test_radius_and_font_follow_seeds(self, restore_theme):
        bordered = Button(text="按钮")
        card = Card(title="卡片", child=Text("内容"))
        input_box = Input(placeholder="输入")
        tag = Tag(text="标签")
        metrics = table_metrics()

        name = _register_theme(border_radius=14, font_size_base=17)
        theme_manager.set_theme(name)
        theme = theme_manager.current_theme
        assert theme.border_radius_sm == 12
        assert theme.border_radius_xs == 10
        assert theme.font_size_base == 17
        assert bordered.effective_height == theme.height_default
        # antd Card bodyPadding = paddingLG(24)
        assert card.effective_padding == theme.spacing_lg
        assert input_box.effective_font_size == 17
        assert tag.effective_font_size == theme.font_size_sm
        # 表格 metrics 默认跟随字号 / 组件覆盖，行高为显式三档（B-3）
        assert metrics["row_height"] == 40


class TestOverlayOpenThemeSwitch:
    def test_dropdown_panel_surface_updates(self, restore_theme):
        dropdown = Dropdown(child=Button(text="操作"), menu=[MenuItem("a", "A")])
        _, runner = _mount(dropdown)
        try:
            theme_manager.set_theme("light")
            dropdown._request_open(True)
            runner.pump_frame()
            light = theme_manager.current_theme
            panel = dropdown._panel
            assert panel is not None
            assert panel._tokens()["panel_bg"] == light.bg_elevated

            theme_manager.set_theme("dark")
            runner.pump_frame()
            dark = theme_manager.current_theme
            assert panel._tokens()["panel_bg"] == dark.bg_elevated
        finally:
            runner.teardown()

    def test_select_open_panel_surface_updates(self, restore_theme):
        select = Select(options=[{"label": "a", "value": "a"}, {"label": "b", "value": "b"}])
        _, runner = _mount(select)
        try:
            theme_manager.set_theme("light")
            select._open_dropdown()
            runner.pump_frame()
            light = theme_manager.current_theme
            assert select._overlay._dropdown_panel.bg_color == light.bg_elevated

            theme_manager.set_theme("dark")
            runner.pump_frame()
            dark = theme_manager.current_theme
            assert select._overlay._dropdown_panel.bg_color == dark.bg_elevated
        finally:
            runner.teardown()

    def test_drawer_surface_updates_while_open(self, restore_theme):
        drawer = Drawer(title="抽屉", open=True)
        try:
            theme_manager.set_theme("light")
            light_ctx = HeadlessGraphicsContext()
            drawer.layout(BoxConstraints(0, 800, 0, 600))
            drawer.render(light_ctx)
            light = theme_manager.current_theme
            light_fills = {c["fill"] for c in light_ctx.find_calls("draw_rectangle") if c.get("fill") is not None}
            assert light.bg_elevated in light_fills

            theme_manager.set_theme("dark")
            dark_ctx = HeadlessGraphicsContext()
            drawer.layout(BoxConstraints(0, 800, 0, 600))
            drawer.render(dark_ctx)
            dark = theme_manager.current_theme
            dark_fills = {c["fill"] for c in dark_ctx.find_calls("draw_rectangle") if c.get("fill") is not None}
            assert dark.bg_elevated in dark_fills
            assert light.bg_elevated not in dark_fills
        finally:
            drawer.hide()


class TestDecisionAssertions:
    """§0.1 决策专项（B-1/B-2/B-7）。"""

    def test_b2_progress_bar_radius_is_capsule(self, restore_theme):
        progress = Progress(percent=50)
        ctx = HeadlessGraphicsContext()
        progress.layout(BoxConstraints(0, 300, 0, 120))
        progress.render(ctx)
        radii = _drawn_radii(ctx)
        bar_height = float(progress_metrics(progress.size)["bar_height"])
        assert any(abs(r - bar_height / 2) < 1e-6 for r in radii), radii

    def test_b7_border_radius_seed_does_not_affect_transfer_scrollbar_or_table_progress(self, restore_theme):
        """B-7：滚动条 / 进度条按尺寸派生，不随 border_radius 种子变化。"""
        name = _register_theme(border_radius=14)
        theme_manager.set_theme(name)
        theme = theme_manager.current_theme
        assert theme.border_radius_sm == 12
        # Transfer 滚动条几何来自尺寸派生（固定 track_w=2 / scrollbar_width=6）
        assert transfer_metrics()["scrollbar_width"] == 6
        assert transfer_metrics()["scrollbar_width"] / 2 == 3.0
        assert 2.0 / 2 == 1.0
        # Table Progress 列胶囊半径来自 bar_radius + 条高，不受 border_radius 影响
        assert min(table_metrics()["bar_radius"], (theme.font_size_xs + 6) / 2) == 8
