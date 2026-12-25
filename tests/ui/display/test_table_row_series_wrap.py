"""Table row_series_number / auto_wrap_text / 双击事件测试。"""

import pytest

from lyncui.ui import BoxConstraints, Table, TableColumn
from lyncui.ui.display.virtual_table import TableRowSeriesNumber


def _rows(count=5):
    return [{"key": str(i), "c0": f"row-{i}"} for i in range(count)]


def _columns(width=100):
    return [TableColumn("c0", "C0", width=width)]


class TestRowSeriesNumber:
    def test_text_mode_creates_leading_column(self):
        table = Table(
            columns=_columns(),
            data_source=_rows(),
            row_series_number={"width": 70, "title": "#", "format": lambda i, r: f"{i + 1}."},
        )
        assert table._columns[0] is table._row_series_column
        assert table._columns[0].width == 70
        assert table._columns[0].title == "#"
        assert table._row_series_number.display_value(0, {}) == "1."
        # 内部列不出现在用户列查询里
        assert table._row_series_column not in table.columns
        assert table._row_series_column not in table.get_visible_columns()

    def test_checkbox_mode_drives_row_selection(self):
        table = Table(
            columns=_columns(),
            data_source=_rows(),
            row_series_number={"cell_type": "checkbox"},
        )
        assert table.row_selection is not None
        assert table.row_selection.type == "checkbox"
        table._toggle_row_selection(0)
        assert table.get_selected_rows() == [0]
        table._toggle_select_all()
        assert table.get_selected_rows() == list(range(5))
        assert table._selection_check_state() == "all"

    def test_radio_mode_keeps_single_selection(self):
        table = Table(
            columns=_columns(),
            data_source=_rows(),
            row_series_number={"cell_type": "radio"},
        )
        table._toggle_row_selection(0)
        table._toggle_row_selection(3)
        assert table.get_selected_rows() == [3]

    def test_conflicts_with_row_selection(self):
        with pytest.raises(ValueError):
            Table(
                columns=_columns(),
                data_source=_rows(),
                row_selection={"type": "checkbox"},
                row_series_number={"cell_type": "checkbox"},
            )

    def test_unknown_key_rejected(self):
        with pytest.raises(ValueError):
            TableRowSeriesNumber.from_value({"drag_order": True})

    def test_field_shows_record_value(self):
        config = TableRowSeriesNumber(field="id")
        assert config.display_value(0, {"id": 1000}) == "1000"
        assert TableRowSeriesNumber().display_value(4, {}) == "5"

    def test_icon_and_header_icon(self):
        table = Table(
            columns=_columns(),
            data_source=_rows(),
            row_series_number={"title": "No.", "header_icon": "#", "icon": "★"},
        )
        assert table._row_series_column.title == "# No."

    def test_style_resolution_and_resize_flag(self):
        config = TableRowSeriesNumber(
            style=lambda i, r: {"color": "#ff0000"},
            header_style={"color": "#00ff00"},
            disable_column_resize=True,
        )
        assert config.resolve_style(0, {}) == {"color": "#ff0000"}
        assert config.resolve_header_style() == {"color": "#00ff00"}
        table = Table(columns=_columns(), data_source=_rows(), row_series_number=config)
        assert table._row_series_column.resizable is False

    def test_disable_removes_column(self):
        table = Table(columns=_columns(), data_source=_rows(), row_series_number=True)
        assert table._row_series_column is not None
        table.row_series_number = None
        assert table._row_series_column is None
        assert len(table._columns) == 1

    def test_column_order_keeps_internal_columns_first(self):
        table = Table(
            columns=[TableColumn("a", "A"), TableColumn("b", "B")],
            data_source=_rows(),
            row_key="key",
            row_series_number=True,
            row_selection={"type": "checkbox"},
        )
        table.set_column_order(["b", "a"])
        assert table._columns[0] is table._row_series_column
        assert table._columns[1] is table._selection_column
        assert [c.key for c in table._columns[2:]] == ["b", "a"]
        table.move_column(0, 3)
        assert table._columns[0] is table._row_series_column


class TestAutoWrapText:
    def test_wrap_splits_by_width(self):
        table = Table(columns=_columns(), data_source=_rows(), auto_wrap_text=True)
        table.layout(BoxConstraints.tight(200, 200))
        lines = table._wrap_text_to_width("abcdefghij", 35, table._get_body_font())
        assert len(lines) >= 2
        assert "".join(lines) == "abcdefghij"

    def test_row_height_grows_with_wrapped_lines(self):
        table = Table(
            columns=_columns(width=80),
            data_source=[{"key": "0", "c0": "x" * 40}],
            auto_wrap_text=True,
        )
        table.layout(BoxConstraints.tight(120, 400))
        assert table._get_row_height_at(0) > table.row_height

    def test_column_width_change_recomputes_heights(self):
        table = Table(
            columns=_columns(width=80),
            data_source=[{"key": "0", "c0": "x" * 40}],
            auto_wrap_text=True,
        )
        table.layout(BoxConstraints.tight(120, 400))
        tall = table._get_row_height_at(0)
        table.set_column_widths({"c0": 400.0})
        table.layout(BoxConstraints.tight(120, 400))
        assert table._get_row_height_at(0) < tall

    def test_non_text_columns_not_wrapped(self):
        col = TableColumn("c0", "C0", width=80, cell_type="progress")
        table = Table(columns=[col], data_source=[{"key": "0", "c0": 50}], auto_wrap_text=True)
        table.layout(BoxConstraints.tight(200, 200))
        assert table._get_row_height_at(0) == table.row_height


class TestDoubleClickEvents:
    @staticmethod
    def _event(x=50, y=64):
        class _Evt:
            mouse = object()
            local_x = x
            local_y = y

        return _Evt()

    def test_cell_and_row_double_click_callbacks(self):
        cells = []
        rows = []
        table = Table(
            columns=_columns(),
            data_source=_rows(),
            on_cell_double_click=lambda r, c, v: cells.append((r, c, v)),
            on_row_double_click=lambda r, data: rows.append((r, data["c0"])),
        )
        table.layout(BoxConstraints.tight(300, 300))
        table._handle_double_click(self._event())
        assert cells == [(0, 0, "row-0")]
        assert rows == [(0, "row-0")]

    def test_callbacks_are_replaceable_at_runtime(self):
        calls = []
        table = Table(columns=_columns(), data_source=_rows())
        table.layout(BoxConstraints.tight(300, 300))
        table.on_cell_double_click = lambda r, c, v: calls.append((r, c, v))
        table._handle_double_click(self._event())
        table.on_cell_double_click = None
        table._handle_double_click(self._event())
        assert calls == [(0, 0, "row-0")]


class TestRenderSmoke:
    def test_row_series_checkbox_click_selects(self):
        from lyncui.platform.headless import HeadlessRunner
        from lyncui.ui import Window

        table = Table(
            columns=_columns(width=80),
            data_source=[{"key": "0", "c0": "x" * 60}],
            auto_wrap_text=True,
            row_series_number={"cell_type": "checkbox"},
        )
        win = Window(title="t", width=400, height=300, children=[table])
        runner = HeadlessRunner(win)
        runner.setup()
        try:
            runner.pump_frame()
            row_h = table._get_row_height_at(0)
            runner.click(30, int(table.header_height + row_h / 2))
            runner.pump_frame()
            assert table.get_selected_rows() == [0]
        finally:
            runner.teardown()

    def test_row_series_text_renders_number(self):
        from lyncui.platform.headless import HeadlessRunner
        from lyncui.ui import Window

        table = Table(columns=_columns(), data_source=_rows(), row_series_number=True)
        win = Window(title="t", width=400, height=300, children=[table])
        runner = HeadlessRunner(win)
        runner.setup()
        try:
            ctx = runner.pump_frame()
            assert "1" in ctx.texts()
        finally:
            runner.teardown()
