"""TableColumn 列定义独立测试。"""

import pytest

from lyncui.ui.display.virtual_table import TableColumn
from lyncui.ui.display.virtual_table.column import TableColumn as TableColumnDirect
from lyncui.ui.enums import (
    TableCellType,
    TableColumnAlign,
    TableColumnWidthMode,
)


class TestColumnImport:
    def test_same_class(self):
        assert TableColumn is TableColumnDirect

    def test_class_location(self):
        assert TableColumn.__module__ == "lyncui.ui.display.virtual_table.column"

    def test_class_name(self):
        assert TableColumn.__name__ == "TableColumn"


class TestColumnDefaults:
    def test_minimal_init(self):
        col = TableColumn(data_index="name", title="名称")
        assert col.data_index == "name"
        assert col.key == "name"
        assert col.title == "名称"
        assert col.width is None
        assert col.sorter is False
        assert col.cell_type == TableCellType.TEXT
        assert col.render is None
        assert col.cell_style is None
        assert col.resizable is True
        assert col.visible is True
        assert col.editable is False
        assert col.editor == "text"
        assert col.validator is None
        assert col.draggable is False
        assert col.conditional_format is None

    def test_explicit_key_differs_from_data_index(self):
        col = TableColumn(data_index="user_name", title="姓名", key="name_col")
        assert col.data_index == "user_name"
        assert col.key == "name_col"

    def test_width_mode_default_is_fixed(self):
        col = TableColumn(data_index="x", title="X")
        assert col.width_mode == TableColumnWidthMode.FIXED

    def test_align_default_is_left(self):
        col = TableColumn(data_index="x", title="X")
        assert col.align == TableColumnAlign.LEFT

    def test_cell_type_none_defaults_to_text(self):
        col = TableColumn(data_index="x", title="X", cell_type=None)
        assert col.cell_type == TableCellType.TEXT


class TestColumnEnumConversion:
    @pytest.mark.parametrize(
        "mode_str,expected",
        [
            ("fixed", TableColumnWidthMode.FIXED),
            ("auto", TableColumnWidthMode.AUTO),
            ("min", TableColumnWidthMode.MIN),
            ("max", TableColumnWidthMode.MAX),
        ],
    )
    def test_width_mode_str_conversion(self, mode_str, expected):
        col = TableColumn(data_index="x", title="X", width_mode=mode_str)
        assert col.width_mode == expected

    @pytest.mark.parametrize(
        "align_str,expected",
        [
            ("left", TableColumnAlign.LEFT),
            ("center", TableColumnAlign.CENTER),
            ("right", TableColumnAlign.RIGHT),
        ],
    )
    def test_align_str_conversion(self, align_str, expected):
        col = TableColumn(data_index="x", title="X", align=align_str)
        assert col.align == expected

    @pytest.mark.parametrize(
        "cell_type_str,expected",
        [
            ("text", TableCellType.TEXT),
            ("link", TableCellType.LINK),
            ("progress", TableCellType.PROGRESS),
            ("checkbox", TableCellType.CHECKBOX),
            ("radio", TableCellType.RADIO),
            ("image", TableCellType.IMAGE),
        ],
    )
    def test_cell_type_str_conversion(self, cell_type_str, expected):
        col = TableColumn(data_index="x", title="X", cell_type=cell_type_str)
        assert col.cell_type == expected

    def test_width_mode_enum_passthrough(self):
        col = TableColumn(data_index="x", title="X", width_mode=TableColumnWidthMode.AUTO)
        assert col.width_mode == TableColumnWidthMode.AUTO

    def test_align_enum_passthrough(self):
        col = TableColumn(data_index="x", title="X", align=TableColumnAlign.CENTER)
        assert col.align == TableColumnAlign.CENTER


class TestRenderValue:
    def test_render_string(self):
        col = TableColumn(
            data_index="price",
            title="价格",
            render=lambda v, row, idx: f"${v:.2f}",
        )
        assert col.format_value(9.5, {"price": 9.5}, 0) == "$9.50"

    def test_render_component_returns_empty_text(self):
        from lyncui.ui.display.text import Text

        col = TableColumn(data_index="x", title="X", render=lambda v, row, idx: Text(text=str(v)))
        assert col.format_value("x", {"x": "x"}, 0) == ""

    def test_str_fallback(self):
        col = TableColumn(data_index="x", title="X")
        assert col.format_value(42, {"x": 42}, 0) == "42"
        assert col.format_value("hello", {"x": "hello"}, 0) == "hello"

    def test_none_value_returns_empty(self):
        col = TableColumn(data_index="x", title="X")
        assert col.format_value(None, {"x": None}, 0) == ""


class TestColumnWidthConstraints:
    def test_explicit_width(self):
        col = TableColumn(data_index="x", title="X", width=200)
        assert col.width == 200

    def test_min_max_width(self):
        col = TableColumn(data_index="x", title="X", min_width=50, max_width=300)
        assert col.min_width == 50
        assert col.max_width == 300

    def test_sorter_callable(self):
        def cmp(a, b):
            return 0

        col = TableColumn(data_index="x", title="X", sorter=cmp)
        assert col.sorter is cmp

    def test_all_edit_params(self):
        def validator(v, row, idx):
            return True

        col = TableColumn(
            data_index="x",
            title="X",
            editable=True,
            editor="number",
            validator=validator,
        )
        assert col.editable is True
        assert col.editor == "number"
        assert col.validator is validator

    def test_conditional_format(self):
        cfg = {"type": "data_bar", "min": 0, "max": 100}
        col = TableColumn(data_index="x", title="X", conditional_format=cfg)
        assert col.conditional_format is cfg
