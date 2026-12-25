"""B2a 主题令牌回归：Table + Chart 内部间距 / 行高字面量 → metrics。

对应 ``docs/AUDIT_theme_2026-11-28_fixplan.md``：

- §B2 P2-1：Table 单元格内边距 / data_bar / 图标槽 / 省略号预留 → ``table_metrics()``；
- §B2 P2-2：Table 表头 / 汇总 / 自动换行间距 → ``header_padding_x`` /
  ``summary_padding_x`` / ``auto_wrap_extra``；
- §B2 P2-3：Table 行高 / 表头高三档 → ``row_height`` / ``header_height``（默认值=现状，
  见 §0.1 决策 B-3）；
- §B2 P2-4：Table 树箭头间距 → ``expand_arrow_gap``；
- §B2 P2-5：Chart 图例 / 标题 / 副标题 / 轴标签间距 → ``chart_metrics()``，并修正
  “测量读 ``y_label_gap``、绘制读 5” 的不一致；
- §B3-3：Table 卸载期切主题后重挂载，字体 / 内容缓存不得陈旧。

断言方式：注册唯一 name 的自定义主题 → ``SeedTokens(components={...})`` 覆盖 geometry，
在 layout / render 结果上做等价断言；退出时恢复原主题名。
"""

from __future__ import annotations

import itertools
import re
from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional

import pytest

from lyncui.platform.headless import HeadlessGraphicsContext, HeadlessRunner
from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import BoxConstraints, Chart, ComponentSize, Table, TableColumn, Window
from lyncui.ui._metrics import chart_metrics, table_metrics

_THEME_SEQ = itertools.count()
_DIGIT_RE = re.compile(r"^-?\d+(\.\d+)?$")


@contextmanager
def _seeded_theme(
    components: Optional[Dict[str, Dict[str, float]]] = None, **seed_kwargs: Any
) -> Iterator[Theme]:
    """注册唯一 name 的组件覆盖主题并切换；退出时恢复原主题名。"""
    original = theme_manager.current_theme.name
    name = f"_b2a_table_chart_{next(_THEME_SEQ)}"
    theme_manager.register(Theme(SeedTokens(name=name, components=components, **seed_kwargs)))
    try:
        theme_manager.set_theme(name)
        yield theme_manager.current_theme
    finally:
        theme_manager.set_theme(original)


# ==================== Table 渲染辅助 ====================


def _make_table(rows: Optional[List[Dict]] = None, **kwargs: Any) -> Table:
    columns: List[TableColumn] = kwargs.pop(
        "columns", [TableColumn(data_index="name", title="名称", width=160)]
    )
    data = rows if rows is not None else [{"key": "0", "name": "张三"}, {"key": "1", "name": "李四"}]
    return Table(columns=columns, data_source=data, **kwargs)


def _render_table(table: Table, width: float = 400, height: float = 300) -> HeadlessGraphicsContext:
    table.layout(BoxConstraints(0, width, 0, height))
    context = HeadlessGraphicsContext()
    table.render(context)
    return context


def _text_rect(context: HeadlessGraphicsContext, text: str, index: int = 0):
    """返回第 ``index`` 次绘制指定文本的 rect（渲染顺序稳定，用于同文多次出现）。"""
    found = [
        call["rect"]
        for call in context.calls
        if call["method"] == "draw_text" and call["text"] == text
    ]
    assert len(found) > index, f"未绘制文本 {text!r}；实际文本={context.texts()}"
    return found[index]


def _text_font_size(context: HeadlessGraphicsContext, text: str, index: int = 0) -> int:
    found = [
        call["font"].size
        for call in context.calls
        if call["method"] == "draw_text" and call["text"] == text
    ]
    assert len(found) > index, f"未绘制文本 {text!r}；实际文本={context.texts()}"
    return found[index]


# ==================== P2-1：单元格内边距 ====================


class TestTableCellMetrics:
    def test_text_cell_padding_reads_cell_padding_x(self):
        table = _make_table()
        default_x = _text_rect(_render_table(table), "张三").x
        assert default_x == pytest.approx(float(table_metrics()["cell_padding_x"]))

        with _seeded_theme({"Table": {"cell_padding_x": 24}}):
            themed_x = _text_rect(_render_table(table), "张三").x
        assert themed_x == pytest.approx(24.0)
        # 默认 cell_padding_x = 16（antd cellPaddingInline），覆盖到 24 相差 8
        assert themed_x == default_x + 8.0

    def test_data_bar_padding_reads_data_bar_padding(self):
        table = _make_table(
            columns=[
                TableColumn(
                    data_index="name",
                    title="名称",
                    width=160,
                    conditional_format={"type": "data_bar", "min": 0, "max": 100},
                )
            ],
            rows=[{"key": "0", "name": 50}],
        )
        default_pad = float(table_metrics()["data_bar_padding"])
        context = _render_table(table)
        col_width = table._get_col_widths(table.width)[0]
        rects = [
            r
            for r in context.rects()
            if r.width == pytest.approx(col_width - default_pad * 2)
        ]
        assert rects, "未找到 data_bar 背景矩形"
        assert rects[0].x == pytest.approx(default_pad)

        with _seeded_theme({"Table": {"data_bar_padding": 10}}):
            rects = [
                r
                for r in _render_table(table).rects()
                if r.width == pytest.approx(col_width - 20)
            ]
        assert rects, "覆盖 data_bar_padding 后未找到背景矩形"
        assert rects[0].x == pytest.approx(10.0)

    def test_icon_set_text_avoids_icon_slot(self):
        table = _make_table(
            columns=[
                TableColumn(
                    data_index="name",
                    title="名称",
                    width=200,
                    conditional_format={
                        "type": "icon_set",
                        "icons": [(0, "▲"), (50, "●")],
                        "colors": ["#52C41A", "#F5222D"],
                    },
                )
            ],
            rows=[{"key": "0", "name": 80}],
        )
        metrics = table_metrics()
        expected_default = float(metrics["cell_padding_x"]) + float(metrics["icon_slot"])
        ctx = _render_table(table)
        assert _text_rect(ctx, "80").x == pytest.approx(expected_default)
        assert _text_rect(ctx, "●").width == pytest.approx(float(metrics["icon_slot"]))

        with _seeded_theme({"Table": {"icon_slot": 40}}):
            assert _text_rect(_render_table(table), "80").x == pytest.approx(expected_default + 16)


# ==================== P2-2：表头 / 汇总 / 自动换行 ====================


class TestTableHeaderSummaryWrapMetrics:
    def test_header_padding_reads_header_padding_x(self):
        table = _make_table()
        default_x = _text_rect(_render_table(table), "名称").x
        assert default_x == pytest.approx(float(table_metrics()["header_padding_x"]))

        with _seeded_theme({"Table": {"header_padding_x": 20}}):
            assert _text_rect(_render_table(table), "名称").x == pytest.approx(20.0)

    def test_background_group_header_padding_reads_header_padding_x(self):
        table = _make_table(
            columns=[
                TableColumn(data_index="name", title="名称", width=160),
                TableColumn(data_index="age", title="年龄", width=120),
            ],
            rows=[{"key": "0", "name": "张三", "age": 30}],
            header_groups=[{"title": "分组标题", "cols": ["name", "age"]}],
        )
        with _seeded_theme({"Table": {"header_padding_x": 20}}):
            assert _text_rect(_render_table(table), "分组标题").x == pytest.approx(20.0)

    def test_summary_padding_reads_summary_padding_x(self):
        table = _make_table(summary={"height": 36, "cells": {"name": {"text": "合计"}}})
        default_x = _text_rect(_render_table(table), "合计").x
        assert default_x == pytest.approx(float(table_metrics()["summary_padding_x"]))

        with _seeded_theme({"Table": {"summary_padding_x": 20}}):
            assert _text_rect(_render_table(table), "合计").x == pytest.approx(20.0)

    def test_auto_wrap_height_reads_auto_wrap_extra(self):
        long_text = "自动换行文本" * 8
        table = _make_table(
            rows=[{"key": "0", "name": long_text}],
            auto_wrap_text=True,
        )
        table.layout(BoxConstraints(0, 400, 0, 300))
        row = table._get_row_data(0)
        assert row is not None

        default_height = table._auto_wrap_height(row, 0)
        # 长文本必须换行，否则 auto_wrap_extra 不会参与比较
        assert default_height > table.row_height

        with _seeded_theme({"Table": {"auto_wrap_extra": 20}}):
            themed_height = table._auto_wrap_height(row, 0)
        assert themed_height == pytest.approx(default_height + 12)


# ==================== P2-3：行高 / 表头高三档 ====================


class TestTableRowHeightMetrics:
    def test_default_presets_match_metrics(self):
        """默认行高 / 表头高 = 迁移前字面量（零视觉变化基线）。"""
        for size, expected in (
            (ComponentSize.SMALL, (32.0, 36.0)),
            (ComponentSize.MEDIUM, (40.0, 44.0)),
            (ComponentSize.LARGE, (48.0, 52.0)),
        ):
            table = _make_table(size=size)
            metrics = table_metrics(size)
            assert (table.row_height, table.header_height) == (
                float(metrics["row_height"]),
                float(metrics["header_height"]),
            )
            assert (table.row_height, table.header_height) == expected

    def test_construction_reads_component_override(self):
        with _seeded_theme({"Table": {"row_height": 48, "header_height": 56}}):
            table = _make_table()
        assert table.row_height == 48.0
        assert table.header_height == 56.0

    def test_theme_switch_reapplies_preset_when_not_explicit(self):
        table = _make_table()
        table.mount()
        try:
            assert (table.row_height, table.header_height) == (40.0, 44.0)
            with _seeded_theme({"Table": {"row_height": 48, "header_height": 56}}):
                assert (table.row_height, table.header_height) == (48.0, 56.0)
            # 恢复默认主题：档位默认值跟随回 40 / 44
            assert (table.row_height, table.header_height) == (40.0, 44.0)
        finally:
            table.unmount()

    def test_explicit_heights_not_overwritten_on_theme_switch(self):
        table = _make_table(row_height=36, header_height=50)
        table.mount()
        try:
            with _seeded_theme({"Table": {"row_height": 48, "header_height": 56}}):
                assert (table.row_height, table.header_height) == (36.0, 50.0)
        finally:
            table.unmount()


# ==================== P2-4：树箭头间距 ====================


class TestTableTreeArrowGap:
    def _tree_table(self) -> Table:
        return Table(
            columns=[TableColumn(data_index="name", title="名称", width=220)],
            data_source=[
                {
                    "key": "1",
                    "name": "父节点",
                    "children": [{"key": "2", "name": "子节点"}],
                }
            ],
            default_expand_all_rows=True,
        )

    def test_tree_text_offset_reads_expand_arrow_gap(self):
        table = self._tree_table()
        metrics = table_metrics()
        expected_default = (
            float(metrics["expand_icon_size"])
            + float(metrics["expand_arrow_gap"])
            + float(metrics["expand_column_padding"])
            + float(metrics["cell_padding_x"])
        )
        assert _text_rect(_render_table(table), "父节点").x == pytest.approx(expected_default)

        with _seeded_theme({"Table": {"expand_arrow_gap": 20}}):
            # 差值 = 自定义 gap 20 - 默认 gap（不再是旧字面量 6 的 +14）
            assert _text_rect(_render_table(table), "父节点").x == pytest.approx(
                expected_default + 20 - float(metrics["expand_arrow_gap"])
            )


# ==================== P2-5：Chart 图例 / 标题 / 轴标签 ====================


def _make_chart() -> Chart:
    return Chart(
        type="line",
        datasets=[
            {"label": "系列A", "data": [10, 20, 30]},
            {"label": "系列B", "data": [15, 25, 35]},
        ],
        labels=["一月", "二月", "三月"],
        title="主标题",
        subtitle="副标题",
    )


def _render_chart(chart: Chart) -> HeadlessGraphicsContext:
    chart.layout(BoxConstraints(0, 400, 0, 300))
    context = HeadlessGraphicsContext()
    chart.render(context)
    return context


class TestChartSpacingMetrics:
    def test_legend_swatch_gap_item_gap_read_metrics(self):
        chart = _make_chart()
        ctx = _render_chart(chart)
        swatches = ctx.rects()
        assert len(swatches) == 2
        default_size = float(chart_metrics()["legend_swatch_size"])
        assert swatches[0].width == pytest.approx(default_size)
        # 图例色块 → 文本：legend_gap
        assert _text_rect(ctx, "系列A").x - swatches[0].x == pytest.approx(
            default_size + float(chart_metrics()["legend_gap"])
        )

        with _seeded_theme({"Chart": {"legend_swatch_size": 14, "legend_gap": 10}}):
            themed = _render_chart(chart)
            themed_swatches = themed.rects()
            assert themed_swatches[0].width == pytest.approx(14.0)
            assert _text_rect(themed, "系列A").x - themed_swatches[0].x == pytest.approx(
                14.0 + 10.0
            )

        # legend_item_gap：第二个图例条目相对第一个的推进距离随 token 变化
        with _seeded_theme({"Chart": {"legend_item_gap": 26}}):
            themed = _render_chart(chart)
            themed_swatches = themed.rects()
        default_advance = swatches[1].x - swatches[0].x
        themed_advance = themed_swatches[1].x - themed_swatches[0].x
        assert themed_advance == pytest.approx(default_advance + 10)

    def test_legend_padding_y_reads_metrics(self):
        chart = _make_chart()
        default_y = _render_chart(chart).rects()[0].y
        with _seeded_theme({"Chart": {"legend_padding_y": 10}}):
            themed_y = _render_chart(chart).rects()[0].y
        assert themed_y == pytest.approx(default_y + 6)

    def test_title_and_subtitle_padding_read_metrics(self):
        chart = _make_chart()
        ctx = _render_chart(chart)
        assert _text_rect(ctx, "主标题").y == pytest.approx(float(chart_metrics()["title_padding_y"]))
        default_subtitle_y = _text_rect(ctx, "副标题").y

        with _seeded_theme({"Chart": {"title_padding_y": 10, "subtitle_padding_y": 10}}):
            themed = _render_chart(chart)
            assert _text_rect(themed, "主标题").y == pytest.approx(10.0)
            assert _text_rect(themed, "副标题").y == pytest.approx(default_subtitle_y + 6)

    def test_x_label_gap_reads_metrics(self):
        chart = _make_chart()
        default_y = _text_rect(_render_chart(chart), "一月").y
        with _seeded_theme({"Chart": {"x_label_gap": 12}}):
            themed_y = _text_rect(_render_chart(chart), "一月").y
        assert themed_y == pytest.approx(default_y + 7)

    def test_y_label_gap_measure_and_draw_share_metric(self):
        """回归：测量读 ``y_label_gap``、绘制曾硬编码 5 的不一致。"""
        chart = _make_chart()
        ctx = HeadlessGraphicsContext()
        chart._labels = ["一月", "二月"]
        with _seeded_theme({"Chart": {"y_label_gap": 12}}):
            chart._draw_axes(
                ctx,
                plot_x=100.0,
                plot_y=50.0,
                plot_w=200.0,
                plot_h=100.0,
                min_val=0.0,
                max_val=100.0,
                ticks=[0, 50, 100],
                num_points=2,
            )
            y_gap = float(chart_metrics()["y_label_gap"])
        tick_calls = [
            call
            for call in ctx.calls
            if call["method"] == "draw_text" and _DIGIT_RE.match(call["text"])
        ]
        assert tick_calls, f"未绘制 y 轴刻度文本；实际文本={ctx.texts()}"
        for call in tick_calls:
            rect = call["rect"]
            # y 刻度文本右边缘距轴（plot_x=100）应恰为 y_label_gap
            assert rect.x + rect.width == pytest.approx(100.0 - y_gap)


# ==================== B3-3：卸载 → 切 compact → 重挂载 ====================


class TestTableRemountThemeCache:
    def test_remount_after_compact_switch_uses_new_font(self):
        original_theme = theme_manager.current_theme.name
        table = _make_table()
        window = Window(title="b3-3", width=480, height=320, children=[table])
        runner = HeadlessRunner(window)
        runner.setup()
        try:
            context = runner.pump_frame()
            assert table._get_body_font().size == 14
            assert _text_font_size(context, "张三") == 14
            assert _text_font_size(context, "名称") == 14

            # 卸载期间切换 compact（卸载后监听已移除，重挂载必须自行失效缓存）
            table.unmount()
            compact_name = f"_b2a_compact_{next(_THEME_SEQ)}"
            theme_manager.register(Theme(SeedTokens(name=compact_name, compact=True)))
            theme_manager.set_theme(compact_name)
            try:
                table.mount()
                context = runner.pump_frame()
                # 正文（字体缓存）与表头（逐帧读主题）都必须按新主题字号重建
                assert table._get_body_font().size == 12
                assert _text_font_size(context, "张三") == 12
                assert _text_font_size(context, "名称") == 12
            finally:
                theme_manager.set_theme(original_theme)
        finally:
            runner.teardown()
