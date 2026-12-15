"""B1 主题令牌修复回归：display / form / chart 圆角与预览计数颜色。

对应 ``docs/AUDIT_theme_2026-11-28_fixplan.md`` B1 表 P1-8～P1-17 与 §0.1 决策
B-1 / B-2 / B-7：

- 勾选框 / 缩略图 / 面板 / 按钮 / 图例圆角在 render（或组件重建）时读
  ``theme_manager.current_theme``，随 ``border_radius`` 种子变化；
- 进度条 / Tree 内条 / Transfer 自绘滚动条为尺寸派生胶囊，不随主题圆角种子变化。
"""

from __future__ import annotations

import itertools
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any, Dict, Iterator, List, Optional
from unittest.mock import MagicMock

from tests.ui.display._spy_context import SpyContext
from tiny_gui.core import Color
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import (
    BoxConstraints,
    Chart,
    PreviewGroup,
    Text,
    Transfer,
    TransferItem,
    Tree,
    TreeNode,
    Upload,
    UploadFile,
    Window,
)
from tiny_gui.ui._metrics import transfer_metrics, upload_metrics
from tiny_gui.ui.display.image import _show_image_preview

_THEME_SEQ = itertools.count()


@contextmanager
def _seeded_theme(**seed_kwargs: Any) -> Iterator[Theme]:
    """注册唯一 name 的种子主题并切换；退出时恢复原主题。"""
    original = theme_manager.current_theme.name
    name = f"_b1_display_theme_{next(_THEME_SEQ)}"
    theme_manager.register(Theme(SeedTokens(name=name, **seed_kwargs)))
    try:
        theme_manager.set_theme(name)
        yield theme_manager.current_theme
    finally:
        theme_manager.set_theme(original)


def _rect_calls(context: SpyContext) -> List[Dict[str, Any]]:
    return [call for call in context.calls if call["method"] == "draw_rectangle"]


def _find_text(component, marker: str) -> Optional[Text]:
    """在组件子树中查找 ``text`` 含 marker 的 Text（用于定位预览计数）。"""
    if isinstance(component, Text) and marker in component.text:
        return component
    for child in getattr(component, "_children", ()):
        found = _find_text(child, marker)
        if found is not None:
            return found
    return None


class TestImageThemeTokens:
    def test_preview_group_thumbnail_radius_follows_border_radius_sm(self, headless_runner):
        """P1-8：PreviewGroup 缩略图圆角随 border_radius_sm（14 → 12）。"""
        with _seeded_theme(border_radius=14) as theme:
            assert theme.border_radius_sm == 12
            group = PreviewGroup(
                sources=["missing-a.png", "missing-b.png"], width=60, height=40
            )
            thumbs = list(group._root._children)
            assert [thumb.radius for thumb in thumbs] == [12, 12]

            win = Window(title="t", width=400, height=300, child=group)
            runner = headless_runner(win)
            try:
                context = runner.pump_frame()
                radii = [
                    call["radius"]
                    for call in context.calls
                    if call["method"] == "draw_rectangle"
                ]
                # 两个缩略图加载失败 → 占位色块各以 border_radius_sm 绘制
                assert radii.count(float(theme.border_radius_sm)) >= 2
            finally:
                runner.teardown()

    def test_preview_counter_color_follows_text_light_solid(self):
        """P1-9：预览计数颜色走 text_light_solid，而非硬编码白色字面量。"""

        class _FakeWindow:
            width = 800
            height = 600

            def __init__(self):
                self.overlays: List[Any] = []

            def show_overlay(self, component, **kwargs):
                self.overlays.append(component)
                return SimpleNamespace(close=lambda: None)

        with _seeded_theme(
            overrides={"white": "#123456", "text_light_solid": "#ABCDEF"}
        ) as theme:
            # 让 white 与 text_light_solid 不同，证明计数颜色读的是后者
            assert theme.white == Color.from_hex("#123456")
            assert theme.text_light_solid == Color.from_hex("#ABCDEF")

            window = _FakeWindow()
            _show_image_preview(window, ["missing.png"], 0)
            assert len(window.overlays) == 1
            counter = _find_text(window.overlays[0], " / ")
            assert counter is not None
            assert counter.color == theme.text_light_solid
            assert counter.color != theme.white


class TestUploadThemeTokens:
    def test_row_radius_follows_theme_and_bar_radius_is_half_height(self):
        """P1-10 行底走 border_radius_sm；P1-11 进度条半径 = bar_height/2。"""
        upload = Upload(
            file_list=[
                UploadFile(
                    name="a.txt",
                    path="a.txt",
                    size=10,
                    progress=50.0,
                    status="uploading",
                )
            ]
        )
        upload.layout(BoxConstraints.tight(360.0, 200.0))
        with _seeded_theme(border_radius=14) as theme:
            context = SpyContext()
            upload.render(context)
        assert theme.border_radius_sm == 12

        metrics = upload_metrics()
        rects = _rect_calls(context)
        drop_zone = [c for c in rects if c["rect"].height == metrics["drop_height"]]
        row_bg = [c for c in rects if c["rect"].height == metrics["row_height"] - 2]
        bars = [c for c in rects if c["rect"].height == metrics["bar_height"]]

        # antd Dragger 外框圆角 = borderRadiusLG；行圆角 = borderRadiusSM
        assert drop_zone and drop_zone[0]["radius"] == theme.border_radius_lg
        assert drop_zone[0]["dash"] is True  # Dragger 为虚线边框
        assert row_bg and row_bg[0]["radius"] == theme.border_radius_sm
        # 进度条 track + 50% fill 两条，胶囊半径 = 条高/2（不随 border_radius 种子变化）
        assert len(bars) == 2
        expected_bar_radius = metrics["bar_height"] / 2
        assert expected_bar_radius == 2
        assert all(call["radius"] == expected_bar_radius for call in bars)


class TestTreeThemeTokens:
    def test_checkbox_radius_follows_theme_and_inner_bar_is_size_derived(self):
        """P1-12 勾选框走 border_radius_sm；半选为 antd Checkbox v6 居中方块。"""
        checked = TreeNode(title="A", key="a")
        unchecked = TreeNode(title="B", key="b")
        parent = TreeNode(title="P", key="p", children=[checked, unchecked])
        tree = Tree(tree_data=[parent], checkable=True, checked_keys=["a"])

        with _seeded_theme(border_radius=14) as theme:
            context = SpyContext()
            tree._draw_checkbox(context, checked, 0.0, 0.0)
            tree._draw_checkbox(context, unchecked, 0.0, 0.0)
            tree._draw_checkbox(context, parent, 0.0, 0.0)
        assert theme.border_radius_sm == 12

        rects = _rect_calls(context)
        from tiny_gui.ui._metrics import tree_metrics

        checkbox_size = tree_metrics()["checkbox_size"]
        boxes = [
            call
            for call in rects
            if call["rect"].width == call["rect"].height and call["rect"].width > 2
        ]
        outer_boxes = [call for call in boxes if call["rect"].width == checkbox_size]
        inner_squares = [call for call in boxes if call["rect"].width == checkbox_size / 2]

        # 全选 / 未选 / 半选三态各一个外框
        assert len(outer_boxes) == 3
        assert all(call["radius"] == theme.border_radius_sm for call in outer_boxes)
        # 半选内方块：边长 = 外框一半，直角
        assert len(inner_squares) == 1
        assert inner_squares[0]["radius"] == 0


class TestTransferThemeTokens:
    def test_checkbox_button_and_scrollbar_radii(self, monkeypatch):
        """P1-14/15 勾选框与穿梭按钮走 border_radius_sm；P1-16 滚动条尺寸派生。"""
        import tiny_gui.ui.form.transfer as transfer_module

        # 中间按钮图标用字形缓存绘制，与圆角无关：桩掉避免依赖渲染后端
        monkeypatch.setattr(transfer_module, "paint_glyph_cached", lambda *args, **kwargs: None)

        items = [TransferItem(key=str(i), title=f"item{i}") for i in range(20)]
        transfer = Transfer(data_source=items, target_keys=["0"])
        transfer.layout(BoxConstraints.tight(480.0, 160.0))
        transfer._left_checked = {"1"}

        with _seeded_theme(border_radius=14) as theme:
            context = SpyContext()
            transfer.render(context)
        assert theme.border_radius_sm == 12

        metrics = transfer_metrics()
        assert metrics["scrollbar_width"] == 6
        rects = _rect_calls(context)
        checkboxes = [
            call
            for call in rects
            if call["rect"].width == 14 and call["rect"].height == 14
        ]
        buttons = [
            call
            for call in rects
            if call["rect"].width == 28 and call["rect"].height == 28
        ]
        track = [
            call
            for call in rects
            if call["rect"].width == 2
            and call["rect"].height == transfer.height - transfer._header_height - 4
        ]
        thumb = [call for call in rects if call["rect"].width == 6]

        # 左栏可见行含 1 个已勾选 + 若干未勾选，右栏 1 个未勾选
        assert len(checkboxes) >= 2
        assert any(call["fill"] == theme.primary for call in checkboxes)  # 已勾选
        assert any(call["fill"] == theme.bg_container for call in checkboxes)  # 未勾选
        assert all(call["radius"] == theme.border_radius_sm for call in checkboxes)
        assert len(buttons) == 2
        assert all(call["radius"] == theme.border_radius_sm for call in buttons)
        # 自绘滚动条：track 宽 2 → 半径 1；thumb 宽 scrollbar_width(6) → 半径 3
        assert len(track) == 1
        assert track[0]["radius"] == 1.0
        assert len(thumb) == 1
        assert thumb[0]["radius"] == metrics["scrollbar_width"] / 2 == 3
        # border_radius=14 下滚动条半径仍为尺寸派生值（B-7：不进主题圆角种子）
        assert track[0]["radius"] != theme.border_radius_sm
        assert thumb[0]["radius"] != theme.border_radius_sm


def _render_chart(chart: Chart) -> MagicMock:
    chart.layout(BoxConstraints.tight(400.0, 250.0))
    context = MagicMock()
    context.measure_text.return_value = (12.0, 12.0)
    chart.render(context)
    return context


def _bar_calls(context: MagicMock) -> List[Any]:
    """柱状图矩形（排除图例色块 10×10；这些用例不画背景）。"""
    return [
        call
        for call in context.draw_rectangle.call_args_list
        if not (call.args[0].width == 10 and call.args[0].height == 10)
    ]


class TestChartThemeTokens:
    def test_background_and_legend_radii_follow_theme(self):
        """P2：背景圆角 = border_radius_lg（表面 8 档），图例色块 = border_radius_xs。"""
        with _seeded_theme(border_radius=14) as theme:
            chart = Chart(
                type="bar",
                data=[10, 20, 30],
                labels=["A", "B", "C"],
                background_color=Color.from_hex("#F5F7FA"),
            )
            context = _render_chart(chart)
        assert theme.border_radius_lg == 16
        assert theme.border_radius_xs == 10

        draws = context.draw_rectangle.call_args_list
        background = draws[0]
        assert background.args[0].width == chart.width
        assert background.args[0].height == chart.height
        assert background.kwargs["radius"] == theme.border_radius_lg

        swatches = [
            call
            for call in draws
            if call.args[0].width == 10 and call.args[0].height == 10
        ]
        assert swatches
        assert all(call.kwargs["radius"] == theme.border_radius_xs for call in swatches)

    def test_bar_radius_default_follows_theme_xs_and_explicit_value_wins(self):
        """Chart 备注：bar_radius=None 回退 border_radius_xs；显式 6 仍为 6。"""
        with _seeded_theme(border_radius=14) as theme:
            default_context = _render_chart(
                Chart(type="bar", data=[10, 20, 30], labels=["A", "B", "C"])
            )
            explicit_context = _render_chart(
                Chart(
                    type="bar",
                    data=[10, 20, 30],
                    labels=["A", "B", "C"],
                    bar_radius=6,
                )
            )
            assert theme.border_radius_xs == 10

        default_bars = _bar_calls(default_context)
        explicit_bars = _bar_calls(explicit_context)
        assert default_bars and all(
            call.kwargs["radius"] == theme.border_radius_xs for call in default_bars
        )
        assert explicit_bars and all(call.kwargs["radius"] == 6 for call in explicit_bars)

        # 图例圆角与 bar_radius 解耦：显式 bar_radius 时图例仍跟随 border_radius_xs
        explicit_swatches = [
            call
            for call in explicit_context.draw_rectangle.call_args_list
            if call.args[0].width == 10 and call.args[0].height == 10
        ]
        assert explicit_swatches
        assert all(
            call.kwargs["radius"] == theme.border_radius_xs for call in explicit_swatches
        )
