"""TableColumn.cell_style 扩展键测试。

覆盖：color / bg_color / 字形（font_size / font_weight / italic / underline /
strikeout）/ align / 边框（border_color / border_width / border_radius）、
空单元格占位、link 单元格、非文本单元格盒样式、render 返回字典优先、
语义色跟随主题切换、非法值容错告警、树形列整格盒样式。
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import pytest

from tiny_gui.core import Color
from tiny_gui.theme import theme_manager
from tiny_gui.ui import BoxConstraints, Table, TableColumn
from tiny_gui.ui.enums import TableCellType, TableColumnAlign

from ._spy_context import SpyContext

_ROW0 = {"key": "0", "name": "row0", "link": "打开", "progress": 0.5}


def _render(table: Table, width: float = 300, height: float = 200) -> Tuple[Table, SpyContext]:
    table.layout(BoxConstraints.tight(width, height))
    ctx = SpyContext()
    table.paint(ctx)
    return table, ctx


def _make_table(
    cell_style: Any,
    *,
    data_index: str = "name",
    data: Optional[List[Dict]] = None,
    table_kwargs: Optional[Dict[str, Any]] = None,
    **column_kwargs: Any,
) -> Table:
    col = TableColumn(
        data_index=data_index,
        title="列",
        width=120,
        cell_style=cell_style,
        **column_kwargs,
    )
    source = data if data is not None else [dict(_ROW0)]
    return Table(columns=[col], data_source=source, **(table_kwargs or {}))


def _text_call(ctx: SpyContext, text: str) -> Dict[str, Any]:
    calls = [call for call in ctx.calls if call["method"] == "draw_text" and call["text"] == text]
    assert calls, f"未找到文本 {text!r} 的 draw_text 调用"
    return calls[0]


def _rect_calls(ctx: SpyContext) -> List[Dict[str, Any]]:
    return [call for call in ctx.calls if call["method"] == "draw_rectangle"]


def _fills(ctx: SpyContext) -> List[Any]:
    return [call["fill"] for call in _rect_calls(ctx)]


def _border_calls(ctx: SpyContext) -> List[Dict[str, Any]]:
    return [call for call in _rect_calls(ctx) if call["border"] is not None]


# ==================== 颜色：color / bg_color / border_color ====================


def test_cell_style_text_color_literal():
    table = _make_table(lambda v, r, i: {"color": "#123456"})
    _, ctx = _render(table)
    call = _text_call(ctx, "row0")
    assert call["color"] == Color.from_hex("#123456")


def test_cell_style_bg_color_fills_cell_rect():
    table = _make_table(lambda v, r, i: {"bg_color": "#123456"})
    table, ctx = _render(table)
    matches = [call for call in _rect_calls(ctx) if call["fill"] == Color.from_hex("#123456")]
    assert len(matches) == 1
    rect = matches[0]["rect"]
    assert rect.width == pytest.approx(table.width)
    assert rect.y == pytest.approx(table._header_height)
    assert rect.height == pytest.approx(table._row_height)


def test_cell_style_bg_color_follows_theme_switch():
    original = theme_manager.current_theme.name
    theme_manager.set_theme("light")
    try:
        light = theme_manager.current_theme
        table_light = _make_table(lambda v, r, i: {"bg_color": "primary"})
        _, ctx_light = _render(table_light)
        assert light.primary in _fills(ctx_light)

        theme_manager.set_theme("dark")
        dark = theme_manager.current_theme
        assert dark.primary != light.primary
        table_dark = _make_table(lambda v, r, i: {"bg_color": "primary"})
        _, ctx_dark = _render(table_dark)
        assert dark.primary in _fills(ctx_dark)
        assert light.primary not in _fills(ctx_dark)
    finally:
        theme_manager.set_theme(original)


# ==================== 字形与对齐 ====================


def test_cell_style_font_keys_override_body_font():
    style = {
        "font_size": 18,
        "font_weight": 700,
        "italic": True,
        "underline": True,
        "strikeout": True,
    }
    table = _make_table(lambda v, r, i: style)
    _, ctx = _render(table)
    font = _text_call(ctx, "row0")["font"]
    assert font.size == 18
    assert font.weight == 700
    assert font.italic is True
    assert font.underline is True
    assert font.strikeout is True
    # 未覆盖的字形字段沿用正文缓存字体（数值列等宽数字）
    assert font.tabular is True


def test_cell_style_font_size_float_rounds_to_int():
    table = _make_table(lambda v, r, i: {"font_size": 17.6})
    _, ctx = _render(table)
    assert _text_call(ctx, "row0")["font"].size == 18


def test_cell_style_align_overrides_column_align():
    def x_for(style_align: Any) -> float:
        table = _make_table(lambda v, r, i: {"align": style_align})
        _, ctx = _render(table)
        return _text_call(ctx, "row0")["rect"].x

    left_x = x_for("left")
    center_x = x_for("center")
    right_x = x_for(TableColumnAlign.RIGHT)
    assert left_x < center_x < right_x


def test_cell_style_without_text_keys_keeps_defaults():
    table = _make_table(lambda v, r, i: {"bg_color": "#123456"})
    table, ctx = _render(table)
    call = _text_call(ctx, "row0")
    assert call["font"] is table._get_body_font()
    assert call["color"] == table._tokens()["text"]


# ==================== 边框 ====================


def test_cell_style_border_all_keys():
    style = {"border_color": "#112233", "border_width": 2.5, "border_radius": 4}
    table = _make_table(lambda v, r, i: style)
    _, ctx = _render(table)
    borders = _border_calls(ctx)
    assert len(borders) == 1
    border = borders[0]
    assert border["border"] == Color.from_hex("#112233")
    assert border["border_width"] == pytest.approx(2.5)
    assert border["radius"] == pytest.approx(4.0)
    assert border["fill"] is None
    assert border["rect"].width == pytest.approx(300)


def test_cell_style_border_width_only_uses_theme_border_token():
    table = _make_table(lambda v, r, i: {"border_width": 2})
    table, ctx = _render(table)
    borders = _border_calls(ctx)
    assert len(borders) == 1
    assert borders[0]["border"] == table._tokens()["border"]
    assert borders[0]["border_width"] == pytest.approx(2.0)


def test_cell_style_border_color_only_defaults_width_one_and_accepts_semantic_token():
    table = _make_table(lambda v, r, i: {"border_color": "warning"})
    _, ctx = _render(table)
    borders = _border_calls(ctx)
    assert len(borders) == 1
    assert borders[0]["border"] == theme_manager.current_theme.warning
    assert borders[0]["border_width"] == pytest.approx(1.0)


def test_cell_style_zero_border_width_draws_no_border():
    table = _make_table(lambda v, r, i: {"border_color": "#112233", "border_width": 0})
    _, ctx = _render(table)
    assert _border_calls(ctx) == []


def test_cell_style_bg_with_radius_uses_radius_on_fill():
    table = _make_table(lambda v, r, i: {"bg_color": "#123456", "border_radius": 5})
    _, ctx = _render(table)
    matches = [call for call in _rect_calls(ctx) if call["fill"] == Color.from_hex("#123456")]
    assert len(matches) == 1
    assert matches[0]["radius"] == pytest.approx(5.0)


# ==================== 单元格类型 / 优先级 ====================


def test_cell_style_applies_to_empty_cell_placeholder():
    table = _make_table(
        lambda v, r, i: {"color": "warning", "bg_color": "#010203", "font_size": 16},
        data=[{"key": "0", "name": ""}],
    )
    _, ctx = _render(table)
    call = _text_call(ctx, "-")
    assert call["color"] == theme_manager.current_theme.warning
    assert call["font"].size == 16
    assert Color.from_hex("#010203") in _fills(ctx)


def test_cell_style_applies_to_link_cell():
    style = {"color": "#112233", "bg_color": "#445566", "font_size": 16, "align": "right"}
    table = _make_table(lambda v, r, i: style, data_index="link", cell_type=TableCellType.LINK)
    _, ctx = _render(table)
    call = _text_call(ctx, "打开")
    assert call["color"] == Color.from_hex("#112233")
    assert call["font"].size == 16
    lines = [c for c in ctx.calls if c["method"] == "draw_line"]
    assert any(c["color"] == Color.from_hex("#112233") for c in lines)
    assert Color.from_hex("#445566") in _fills(ctx)


def test_cell_style_box_applies_to_non_text_cell():
    table = _make_table(
        lambda v, r, i: {"bg_color": "#112233"},
        data_index="progress",
        cell_type=TableCellType.PROGRESS,
    )
    _, ctx = _render(table)
    assert Color.from_hex("#112233") in _fills(ctx)


def test_render_returned_dict_takes_priority_over_cell_style():
    called: List[bool] = []

    def cell_style(value, record, index):
        called.append(True)
        return {"bg_color": "#070809", "color": "#0a0b0c"}

    table = _make_table(
        cell_style,
        render=lambda value, record, index: {"bg_color": "#010203", "color": "#040506"},
    )
    _, ctx = _render(table)
    fills = _fills(ctx)
    assert Color.from_hex("#010203") in fills
    assert Color.from_hex("#070809") not in fills
    assert called == []


# ==================== 容错与告警 ====================


def test_cell_style_invalid_values_warn_and_fallback(caplog):
    style = {
        "color": "no_such_token",
        "bg_color": 123,
        "font_size": -1,
        "font_weight": "bold",
        "italic": 1,
        "underline": "yes",
        "align": "diagonal",
        "border_color": "bad_token",
        "border_width": -2,
        "border_radius": "x",
        "unknown_key": "ignored",
    }
    table = _make_table(lambda v, r, i: style)
    with caplog.at_level(logging.WARNING, logger="tiny_gui"):
        table, ctx = _render(table)
    call = _text_call(ctx, "row0")
    assert call["font"] is table._get_body_font()
    assert call["color"] == table._tokens()["text"]
    assert _border_calls(ctx) == []
    messages = [record.getMessage() for record in caplog.records]
    assert any("cell_style 颜色无效" in message for message in messages)
    assert any("cell_style 样式值无效" in message for message in messages)


def test_cell_style_callback_exception_or_non_dict_is_ignored():
    def raising(value, record, index):
        raise RuntimeError("boom")

    for callback in (raising, lambda v, r, i: "not-a-dict"):
        table = _make_table(callback)
        table, ctx = _render(table)
        call = _text_call(ctx, "row0")
        assert call["font"] is table._get_body_font()
        assert call["color"] == table._tokens()["text"]


# ==================== 树形列 ====================


def test_cell_style_box_covers_full_cell_on_tree_expand_column():
    data = [
        {
            "key": "a",
            "name": "父A",
            "children": [{"key": "a1", "name": "子A1"}],
        }
    ]
    style = {"bg_color": "#112233"}
    table = _make_table(
        lambda v, r, i: style,
        data=data,
        table_kwargs={"default_expanded_row_keys": ["a"]},
    )
    table, ctx = _render(table)
    matches = [call for call in _rect_calls(ctx) if call["fill"] == Color.from_hex("#112233")]
    assert matches
    # 树形列内容缩进不裁剪盒样式：背景覆盖整格（表格宽度 300）
    widths = sorted(call["rect"].width for call in matches)
    assert widths[-1] == pytest.approx(300)
