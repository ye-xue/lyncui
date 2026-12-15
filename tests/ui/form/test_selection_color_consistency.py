"""单选 / 多选配色统一回归（antd 默认口径）。

覆盖：
- RadioGroup 组级 color 的 hover / SOLID active 派生；
- Cascader / TreeSelect 组件颜色 schema 与 Select chip / Checkbox token 复用；
- Table checkbox / radio 三处绘制统一 + Checkbox v6 半选形态；
- Tree / Transfer / Table 禁用勾选与标记 token；
- Cascader 多选已选行选中底色。
"""

import itertools

import pytest

from tiny_gui.core import Color
from tiny_gui.platform.headless import HeadlessGraphicsContext
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import (
    BoxConstraints,
    Cascader,
    Checkbox,
    Radio,
    RadioButton,
    RadioGroup,
    Transfer,
    Tree,
    TreeSelect,
)
from tiny_gui.ui._metrics import radio_metrics, resolve_component_tokens
from tiny_gui.ui._semantic_colors import make_variants
from tiny_gui.ui.display.tree import TreeNode
from tiny_gui.ui.display.virtual_table import Table, TableColumn
from tiny_gui.ui.enums import ComponentSize
from tiny_gui.ui.form.cascader import _CascaderPanel, _CheckMark
from tiny_gui.ui.form.transfer import TransferItem

_seq = itertools.count()


@pytest.fixture
def theme_scope():
    original = theme_manager.current_theme.name

    def _make(components=None):
        name = f"_sel_color_{next(_seq)}"
        theme_manager.register(
            Theme(SeedTokens(name=name, components=components))
        )
        theme_manager.set_theme(name)
        return theme_manager.current_theme

    yield _make
    theme_manager.set_theme(original)


def _fills(ctx):
    return [call["fill"] for call in ctx.calls if call["method"] == "draw_rectangle"]


def _borders(ctx):
    return [call["border"] for call in ctx.calls if call["method"] == "draw_rectangle"]


def _line_colors(ctx):
    return [call["color"] for call in ctx.calls if call["method"] == "draw_line"]


def _text_colors(ctx, text):
    return [call["color"] for call in ctx.calls if call["method"] == "draw_text" and call["text"] == text]


class TestRadioGroupCustomColor:
    def test_group_color_hover_uses_derived_hover(self, theme_scope):
        theme = theme_scope()
        base = Color.from_hex("#52c41a")
        group = RadioGroup(
            value="a",
            color=base,
            children=[Radio(text="A", value="a")],
        )
        radio = group.children[0]
        radio.layout(BoxConstraints(0, 200, 0, 100))
        radio._hovered = True
        radio._dot_progress.snap_to(1.0)
        radio._border_progress.snap_to(1.0)
        ctx = HeadlessGraphicsContext()
        radio.render(ctx)
        hover = make_variants(base, theme=theme).hover
        assert hover in _fills(ctx)
        assert hover in _borders(ctx)
        assert theme.primary_hover not in _fills(ctx)

    def test_group_color_solid_button_active_uses_derived_active(self, theme_scope):
        theme = theme_scope()
        base = Color.from_hex("#52c41a")
        group = RadioGroup(
            value="a",
            color=base,
            button_style="solid",
            children=[RadioButton(text="A", value="a")],
        )
        button = group.children[0]
        button.layout(BoxConstraints(0, 200, 0, 100))
        button._pressed = True
        ctx = HeadlessGraphicsContext()
        button.render(ctx)
        active = make_variants(base, theme=theme).active
        assert active in _fills(ctx)


class TestCascaderTreeSelectTokens:
    def test_cascader_checkmark_reuses_checkbox_tokens(self, theme_scope):
        theme_scope(
            {
                "Checkbox": {
                    "checked_bg": "#112233",
                    "check_mark": "#445566",
                }
            }
        )
        mark = _CheckMark(checked=True, size=16)
        mark.layout(BoxConstraints.tight(16, 16))
        ctx = HeadlessGraphicsContext()
        mark.render(ctx)
        assert Color.from_hex("#112233") in _fills(ctx)
        assert _line_colors(ctx) == [Color.from_hex("#445566")] * 2

    def test_cascader_checkmark_disabled_uses_checkbox_disabled_tokens(self, theme_scope):
        theme_scope(
            {
                "Checkbox": {
                    "disabled_bg": "#010101",
                    "disabled_border": "#020202",
                    "disabled_mark": "#030303",
                }
            }
        )
        mark = _CheckMark(checked=True, size=16, disabled=True)
        mark.layout(BoxConstraints.tight(16, 16))
        ctx = HeadlessGraphicsContext()
        mark.render(ctx)
        assert Color.from_hex("#010101") in _fills(ctx)
        assert Color.from_hex("#020202") in _borders(ctx)
        assert _line_colors(ctx) == [Color.from_hex("#030303")] * 2

    def test_tree_select_trigger_tokens(self, theme_scope):
        theme_scope(
            {
                "TreeSelect": {
                    "selector_bg": "#010203",
                    "selector_border": "#040506",
                    "more_text": "#070809",
                }
            }
        )
        ts = TreeSelect(
            tree_data=[TreeNode("A", "a")],
            multiple=True,
            value=["a"],
        )
        ts.layout(BoxConstraints(0, 300, 0, 100))
        ctx = HeadlessGraphicsContext()
        ts.render(ctx)
        assert Color.from_hex("#010203") in _fills(ctx)
        assert Color.from_hex("#040506") in _borders(ctx)

    def test_tree_select_and_cascader_chips_use_select_chip_tokens(self, theme_scope):
        theme_scope(
            {
                "Select": {
                    "chip_bg": "#111111",
                    "chip_text": "#222222",
                    "disabled_text": "#333333",
                }
            }
        )
        ts = TreeSelect(
            tree_data=[TreeNode("A", "a")],
            multiple=True,
            value=["a"],
        )
        ts.layout(BoxConstraints(0, 300, 0, 100))
        ts_ctx = HeadlessGraphicsContext()
        ts.render(ts_ctx)
        assert Color.from_hex("#111111") in _fills(ts_ctx)
        assert _text_colors(ts_ctx, "A") == [Color.from_hex("#222222")]

        cascader = Cascader(
            options=[
                {
                    "value": "zj",
                    "label": "浙江",
                    "children": [{"value": "hz", "label": "杭州"}],
                }
            ],
            multiple=True,
            value=[["zj", "hz"]],
        )
        cascader.layout(BoxConstraints(0, 300, 0, 100))
        c_ctx = HeadlessGraphicsContext()
        cascader.render(c_ctx)
        assert Color.from_hex("#111111") in _fills(c_ctx)
        assert _text_colors(c_ctx, "浙江/杭州") == [Color.from_hex("#222222")]

        ts.disabled = True
        ts_ctx = HeadlessGraphicsContext()
        ts.render(ts_ctx)
        ts_disabled_color = resolve_component_tokens("Select")["disabled_text"]
        assert ts_disabled_color == Color.from_hex("#333333")
        assert _text_colors(ts_ctx, "A") == [Color.from_hex("#333333")]

    def test_cascader_multiple_checked_row_uses_selected_bg(self, theme_scope):
        theme_scope(
            {
                "Cascader": {
                    "option_selected_bg": "#123456",
                    "option_hover_bg": "#654321",
                }
            }
        )
        cascader = Cascader(options=[{"value": "zj", "label": "浙江"}], multiple=True)
        panel = _CascaderPanel(cascader)
        option = cascader.options[0]
        checked_row = panel._make_row(
            option, 0, [option], checked=True, show_checkbox=True, is_active=False
        )
        assert checked_row._cascader_base_bg == Color.from_hex("#123456")
        single_row = panel._make_row(
            option, 0, [option], checked=True, show_checkbox=True, is_active=True
        )
        assert single_row._cascader_base_bg == Color.from_hex("#123456")


class TestTreeAndTransferDisabledTokens:
    def test_tree_indeterminate_and_disabled_use_tree_tokens(self, theme_scope):
        theme_scope(
            {
                "Tree": {
                    "bg": "#010101",
                    "check_border": "#020202",
                    "check_bg": "#030303",
                    "check_bg_disabled": "#040404",
                    "check_border_disabled": "#050505",
                    "check_mark_disabled": "#060606",
                }
            }
        )
        child = TreeNode("子", "c1")
        sibling = TreeNode("女", "c2")
        parent = TreeNode("父", "p", children=[child, sibling])
        tree = Tree(tree_data=[parent], checkable=True, checked_keys=["c1"])
        ctx = HeadlessGraphicsContext()
        tree._draw_checkbox(ctx, parent, 0.0, 0.0)
        rects = [call for call in ctx.calls if call["method"] == "draw_rectangle"]
        assert rects[0]["fill"] == Color.from_hex("#010101")
        assert rects[0]["border"] == Color.from_hex("#020202")
        assert rects[1]["fill"] == Color.from_hex("#030303")

        parent.disabled = True
        ctx = HeadlessGraphicsContext()
        tree._draw_checkbox(ctx, parent, 0.0, 0.0)
        rects = [call for call in ctx.calls if call["method"] == "draw_rectangle"]
        assert rects[0]["fill"] == Color.from_hex("#040404")
        assert rects[0]["border"] == Color.from_hex("#050505")
        assert rects[1]["fill"] == Color.from_hex("#060606")

    def test_transfer_disabled_checkbox_uses_disabled_tokens(self, theme_scope):
        theme_scope(
            {
                "Transfer": {
                    "check_bg_disabled": "#010101",
                    "check_border_disabled": "#020202",
                    "check_mark_disabled": "#030303",
                }
            }
        )
        transfer = Transfer(
            data_source=[TransferItem(key="1", title="项目", disabled=True)]
        )
        transfer._left_checked = {"1"}
        transfer.layout(BoxConstraints(0, 600, 0, 300))
        ctx = HeadlessGraphicsContext()
        transfer.render(ctx)
        assert Color.from_hex("#010101") in _fills(ctx)
        assert Color.from_hex("#020202") in _borders(ctx)
        assert Color.from_hex("#030303") in _line_colors(ctx)


class TestCheckboxAndTableUnifiedDrawing:
    def test_checkbox_indeterminate_uses_component_token_not_instance_color(self, theme_scope):
        theme_scope({"Checkbox": {"checked_bg": "#010203"}})
        cb = Checkbox(
            indeterminate=True,
            color=Color.from_hex("#ff0000"),
        )
        cb.layout(BoxConstraints(0, 200, 0, 100))
        ctx = HeadlessGraphicsContext()
        cb.render(ctx)
        assert Color.from_hex("#010203") in _fills(ctx)
        assert Color.from_hex("#ff0000") not in _fills(ctx)

    def test_checkbox_disabled_indeterminate_uses_disabled_mark(self, theme_scope):
        theme_scope({"Checkbox": {"disabled_mark": "#010101"}})
        cb = Checkbox(indeterminate=True, disabled=True)
        cb.layout(BoxConstraints(0, 200, 0, 100))
        ctx = HeadlessGraphicsContext()
        cb.render(ctx)
        assert Color.from_hex("#010101") in _fills(ctx)

    def test_table_row_selection_partial_uses_checkbox_indeterminate_shape(self, theme_scope):
        theme_scope(
            {
                "Checkbox": {
                    "bg": "#010101",
                    "border": "#020202",
                    "checked_bg": "#030303",
                }
            }
        )
        table = Table(
            columns=[TableColumn(data_index="a", title="A")],
            data_source=[{"a": 1}],
            row_selection={"type": "checkbox"},
        )
        ctx = HeadlessGraphicsContext()
        table._draw_selection_checkbox(ctx, 0.0, 0.0, 16.0, "partial")
        rects = [call for call in ctx.calls if call["method"] == "draw_rectangle"]
        assert len(rects) == 2
        assert rects[0]["fill"] == Color.from_hex("#010101")
        assert rects[0]["border"] == Color.from_hex("#020202")
        assert rects[1]["fill"] == Color.from_hex("#030303")
        assert rects[1]["radius"] == 0

    def test_table_cells_and_header_use_checkbox_radio_tokens(self, theme_scope):
        theme_scope(
            {
                "Checkbox": {
                    "checked_bg": "#112233",
                    "bg": "#445566",
                    "border": "#778899",
                    "check_mark": "#aabbcc",
                },
                "Radio": {
                    "checked_bg": "#112234",
                    "dot": "#ddeeff",
                },
            }
        )
        col = TableColumn(data_index="check", title="勾选", cell_type="checkbox")
        table = Table(
            columns=[col],
            data_source=[{"check": True}, {"check": False}],
        )
        table.layout(BoxConstraints.tight(300, 200))
        ctx = HeadlessGraphicsContext()
        table._render_checkbox_cell(ctx, col, True, 0.0, 0.0, 50.0, 40.0)
        assert Color.from_hex("#112233") in _fills(ctx)
        assert _line_colors(ctx) == [Color.from_hex("#aabbcc")] * 2

        ctx = HeadlessGraphicsContext()
        table._render_checkbox_cell(ctx, col, False, 0.0, 0.0, 50.0, 40.0)
        assert Color.from_hex("#445566") in _fills(ctx)
        assert Color.from_hex("#778899") in _borders(ctx)

        ctx = HeadlessGraphicsContext()
        table._render_header_checkbox(ctx, col, 0.0, 0.0, 50.0, 44.0)
        assert Color.from_hex("#445566") in _fills(ctx)
        assert Color.from_hex("#112233") in _fills(ctx)

        radio_col = TableColumn(data_index="radio", title="单选", cell_type="radio")
        radio_table = Table(
            columns=[radio_col],
            data_source=[{"radio": "a"}],
        )
        radio_table.layout(BoxConstraints.tight(300, 200))
        ctx = HeadlessGraphicsContext()
        radio_table._render_radio_cell(ctx, radio_col, "a", 0.0, 0.0, 50.0, 40.0)
        assert Color.from_hex("#112234") in _fills(ctx)
        assert Color.from_hex("#ddeeff") in _fills(ctx)

    def test_table_row_radio_size_matches_radio_geometry(self, theme_scope):
        table = Table(
            columns=[TableColumn(data_index="a", title="A")],
            data_source=[{"a": 1}],
            row_selection={"type": "radio"},
        )
        ctx = HeadlessGraphicsContext()
        table._render_selection_cell(ctx, 0, 0.0, 0.0, 32.0, 40.0)
        rects = [call for call in ctx.calls if call["method"] == "draw_rectangle"]
        assert len(rects) == 1
        box_size = radio_metrics(ComponentSize.MEDIUM)["dot_size"]
        assert rects[0]["rect"].width == box_size
