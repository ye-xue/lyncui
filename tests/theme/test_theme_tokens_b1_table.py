"""B1：Table（virtual_table）主题令牌回归测试（P1-1～P1-7）。

对应 ``docs/AUDIT_theme_2026-11-28_fixplan.md`` §B1（B-1 / B-2 决策）：

- P1-1 / P1-2 / P1-4：自绘 checkbox（选择列 / 数据列表头 / 数据单元格）与
  image 占位圆角 → ``theme.border_radius_sm``（默认 4；``border_radius=14`` 时 12）。
- P1-3：Progress 列圆角 = ``min(table_metrics()["bar_radius"], bar_height / 2)``，
  ``bar_height = font_size_xs + 6``；默认 ``bar_radius=100`` → 16 高条取 8
  （↔视觉 4→8），组件覆盖 ``bar_radius=4`` 生效。
- P1-5：列拖拽高亮 → ``theme.border_radius_xs``（``border_radius=14`` 时 10）。
- P1-6：编辑错误文本字号 → ``theme.font_size_xs``（``font_size_base=17`` 时 13）。
- P1-7：空态图标字号 → ``empty_metrics()["icon_size"]``（compact 下 40；与 ``Empty``
  / ``draw_empty_state`` 同一口径，见审计附录 D「空态通道统一」）。
- 保留 light↔dark 冒烟：``border_radius=14`` 两种主题下渲染均不报错且圆角跟随令牌。

测试采用「组件直连 + SpyContext」方式捕获 ``draw_rectangle`` 的 ``radius``；
字体断言用 ``MagicMock`` 捕获 ``draw_text`` 传入的 ``Font`` 参数。
每个自定义主题使用唯一 name 注册，退出 ``with`` 时在 ``finally`` 中恢复原主题。
"""

from __future__ import annotations

import itertools
from contextlib import contextmanager
from typing import Iterator, List
from unittest.mock import MagicMock

from tests.ui.display._spy_context import SpyContext
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import BoxConstraints
from tiny_gui.ui._metrics import empty_metrics, table_metrics
from tiny_gui.ui.display.virtual_table import Table, TableColumn
from tiny_gui.ui.enums import TableCellType

_theme_seq = itertools.count()


@contextmanager
def _active_theme(**seed_kwargs) -> Iterator[Theme]:
    """注册唯一 name 的自定义主题并激活；退出时恢复原主题。"""
    original = theme_manager.current_theme.name
    name = f"_b1_table_theme_{next(_theme_seq)}"
    theme = Theme(SeedTokens(name=name, **seed_kwargs))
    theme_manager.register(theme)
    theme_manager.set_theme(name)
    try:
        yield theme
    finally:
        theme_manager.set_theme(original)


def _make_columns() -> List[TableColumn]:
    return [
        TableColumn(data_index="name", title="名称", width=100),
        TableColumn(data_index="check", title="勾选", width=80, cell_type=TableCellType.CHECKBOX),
        TableColumn(data_index="progress", title="进度", width=120, cell_type=TableCellType.PROGRESS),
        TableColumn(data_index="img", title="图片", width=80, cell_type=TableCellType.IMAGE),
    ]


def _make_table(check_values=(True, False), row_selection=None) -> Table:
    """构造一个已布局的 Table（含 checkbox / progress / image 列）。"""
    data = [
        {"name": f"row{i}", "check": checked, "progress": 0.5, "img": chr(ord("A") + i)}
        for i, checked in enumerate(check_values)
    ]
    table = Table(columns=_make_columns(), data_source=data, row_selection=row_selection)
    table.layout(BoxConstraints.tight(500, 300))
    return table


def _column_by_type(table: Table, cell_type: TableCellType) -> TableColumn:
    return next(col for col in table._columns if col.cell_type is cell_type)


def _rect_radii(ctx) -> List[float]:
    """SpyContext 中所有 draw_rectangle 的 radius 序列。"""
    return [call["radius"] for call in ctx.calls if call["method"] == "draw_rectangle"]


class TestTableCheckboxRadius:
    """P1-1 / P1-2：Table 自绘 checkbox 圆角来自 border_radius_sm（B-1）。"""

    def test_default_theme_checkbox_radius_is_sm_token(self):
        """默认主题下选择列 / 数据 checkbox 圆角 = sm（4，取代旧字面量 3）。"""
        with _active_theme() as theme:
            assert theme.border_radius_sm == 4
            table = _make_table(row_selection={"type": "checkbox"})
            checkbox_col = _column_by_type(table, TableCellType.CHECKBOX)
            ctx = SpyContext()
            table._draw_selection_checkbox(ctx, 0, 0, 16, "none")
            table._render_checkbox_cell(ctx, checkbox_col, True, 0, 0, 50, 40)
            table._render_checkbox_cell(ctx, checkbox_col, False, 0, 0, 50, 40)
            assert _rect_radii(ctx) == [4, 4, 4]

    def test_checkbox_radius_follows_seed(self):
        """border_radius=14 时选择列 / 表头 / 数据 checkbox radius 均 == sm(12)。"""
        with _active_theme(border_radius=14) as theme:
            assert theme.border_radius_sm == 12
            table = _make_table(row_selection={"type": "checkbox"})
            ctx = SpyContext()

            # 选择列：未选 / 半选 / 全选表头 + 选中 / 未选中数据格
            table._render_selection_header(ctx, 0, 0, 50, 44)
            table.select_row(0)
            table._render_selection_header(ctx, 0, 0, 50, 44)
            table._render_selection_cell(ctx, 0, 0, 0, 50, 40)
            table._render_selection_cell(ctx, 1, 0, 0, 50, 40)
            table.select_row(1)
            table._render_selection_header(ctx, 0, 0, 50, 44)

            # 数据 checkbox 列：表头三态（全选 / 半选 / 未选）+ 数据单元两态
            for checks in ((True, False), (True, True), (False, False)):
                other = _make_table(check_values=checks)
                other_col = _column_by_type(other, TableCellType.CHECKBOX)
                other._render_header_checkbox(ctx, other_col, 0, 0, 50, 44)
                other._render_checkbox_cell(ctx, other_col, True, 0, 0, 50, 40)
                other._render_checkbox_cell(ctx, other_col, False, 0, 0, 50, 40)

            radii = _rect_radii(ctx)
            assert radii
            # 半选内方块 radius=0；复选框外框圆角全部跟随 sm(12)
            assert set(radii) == {0, 12}


class TestTableImageAndDragRadius:
    """P1-4 / P1-5：image 占位与列拖拽高亮圆角跟随主题令牌。"""

    def test_image_placeholder_radius_follows_sm(self):
        with _active_theme(border_radius=14) as theme:
            assert theme.border_radius_sm == 12
            table = _make_table()
            image_col = _column_by_type(table, TableCellType.IMAGE)
            ctx = SpyContext()
            table._render_image_cell(ctx, image_col, "A", 0, 0, 80, 40)
            assert _rect_radii(ctx) == [12]

    def test_column_drag_highlight_radius_follows_xs(self):
        with _active_theme(border_radius=14) as theme:
            assert theme.border_radius_xs == 10
            table = _make_table()
            table._dragging_col_idx = 0
            ctx = SpyContext()
            table._render_single_col_title(
                ctx,
                table._columns[0],
                0,
                0,
                100,
                44,
                table._get_body_font(),
                theme.text,
                col_idx=0,
            )
            # 第一个矩形是填充高亮（直角），第二个是描边高亮（border_radius_xs）
            assert _rect_radii(ctx) == [0.0, 10]


class TestTableProgressRadius:
    """P1-3：Progress 列圆角 = min(bar_radius, bar_height/2)（B-2）。"""

    @staticmethod
    def _render_radii() -> List[float]:
        table = _make_table()
        progress_col = _column_by_type(table, TableCellType.PROGRESS)
        ctx = SpyContext()
        table._render_progress_cell(ctx, progress_col, 0.5, 0, 0, 120, 40)
        return _rect_radii(ctx)

    def test_default_progress_bar_is_capsule(self):
        """默认 bar_radius=100 被半高钳制：16 高条 radius=8（旧字面量 4）。"""
        with _active_theme() as theme:
            expected = min(table_metrics()["bar_radius"], (theme.font_size_xs + 6) / 2)
            assert expected == 8
            assert self._render_radii() == [expected, expected]

    def test_component_bar_radius_override(self):
        """SeedTokens(components={"Table": {"bar_radius": 4}}) 生效（不再固定 4/8）。"""
        with _active_theme(components={"Table": {"bar_radius": 4}}) as theme:
            expected = min(table_metrics()["bar_radius"], (theme.font_size_xs + 6) / 2)
            assert expected == 4
            assert self._render_radii() == [expected, expected]


class TestTableFontTokens:
    """P1-6 / P1-7：编辑错误文本与空态图标字号来自 font_size_* 令牌。"""

    def test_edit_error_font_follows_sm(self):
        with _active_theme(font_size_base=17) as theme:
            assert theme.font_size_sm == 15
            table = _make_table()
            table._edit_error = "值不合法"
            table._editing_cell = (0, 0)
            table._editor_component = None
            ctx = MagicMock()
            table._render_editor(ctx, 0, 0, 120, 40)
            error_calls = [call for call in ctx.draw_text.call_args_list if call.args[0] == "值不合法"]
            assert len(error_calls) == 1
            assert error_calls[0].args[2].size == 15

    def test_empty_tip_font_follows_empty_metrics(self):
        """compact 主题下空态图标字号收缩到 ``empty_metrics()["icon_size"]``（100 → 88）。

        与 ``Empty`` / ``draw_empty_state`` 同一口径（审计附录 D 空态通道统一）。
        """
        with _active_theme(compact=True) as theme:
            assert theme.font_size_xxl == 22
            table = _make_table()
            table._empty_tip = {"text": "暂无数据", "icon": "X"}
            ctx = MagicMock()
            table._render_empty_tip(ctx)
            icon_calls = [call for call in ctx.draw_text.call_args_list if call.args[0] == "X"]
            assert len(icon_calls) == 1
            assert icon_calls[0].args[2].size == empty_metrics()["icon_size"]
            assert icon_calls[0].args[2].size == 88
            assert icon_calls[0].args[2].size != 24


class TestRadiusThemeSwitch:
    """P1 收口：border_radius=14 下 light↔dark 渲染均不报错且圆角跟随种子。"""

    def test_light_and_dark_both_render_with_seeded_radius(self):
        with _active_theme(border_radius=14) as light:
            table = _make_table(row_selection={"type": "checkbox"})
            ctx_light = SpyContext()
            table.paint(ctx_light)
            radii_light = set(_rect_radii(ctx_light))

        with _active_theme(border_radius=14, is_dark=True) as dark:
            table.layout(BoxConstraints.tight(500, 300))
            ctx_dark = SpyContext()
            table.paint(ctx_dark)
            radii_dark = set(_rect_radii(ctx_dark))
            # 空态（图标 + 文本）在暗色主题下也正常渲染且字号随令牌
            table._empty_tip = {"text": "暂无数据", "icon": "X"}
            font_ctx = MagicMock()
            table._render_empty_tip(font_ctx)
            icon_calls = [call for call in font_ctx.draw_text.call_args_list if call.args[0] == "X"]
            assert icon_calls[0].args[2].size == empty_metrics()["icon_size"]

        assert light.border_radius_sm == 12
        assert dark.border_radius_sm == 12
        assert 12 in radii_light and 12 in radii_dark
        # xs(10) 只用于列拖拽高亮，不参与常规单元格绘制
        assert 10 not in radii_light and 10 not in radii_dark
