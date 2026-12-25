"""公开 TimePanel 组件测试。"""

from datetime import time

from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, TimePanel


def test_time_panel_exports():
    from lyncui.ui import form

    assert form.TimePanel is TimePanel


def test_default_format_has_three_columns():
    panel = TimePanel(value=time(13, 45, 30))
    assert [column.unit for column in panel.columns] == ["hour", "minute", "second"]
    assert panel.value == time(13, 45, 30)


def test_format_controls_columns():
    assert [c.unit for c in TimePanel(format="HH:mm").columns] == ["hour", "minute"]
    assert [c.unit for c in TimePanel(format="hh:mm A").columns] == [
        "hour",
        "minute",
        "period",
    ]


def test_show_seconds_override():
    panel = TimePanel(value=time(13, 45, 30), format="HH:mm:ss", show_seconds=False)
    assert [c.unit for c in panel.columns] == ["hour", "minute"]


def test_value_setter_moves_selection():
    panel = TimePanel(value=time(8, 0, 0))
    panel.value = time(22, 30, 0)
    assert panel.value == time(22, 30, 0)
    assert panel.columns[0]._selected == 22
    assert panel.columns[1]._selected == 30


def test_pick_fires_on_change_with_time():
    changes = []
    panel = TimePanel(value=time(8, 0, 0), on_change=changes.append)
    panel.columns[0]._pick(11)
    assert panel.value == time(11, 0, 0)
    assert changes == [time(11, 0, 0)]


def test_12h_period_pick_converts_to_24h():
    changes = []
    panel = TimePanel(value=time(13, 0, 0), format="hh:mm A", on_change=changes.append)
    period_column = panel.columns[2]
    assert period_column._selected == 1
    period_column._pick(0)
    assert panel.value == time(1, 0, 0)
    assert changes == [time(1, 0, 0)]


def test_steps_limit_candidates():
    panel = TimePanel(value=time(0, 0, 0), hour_step=6, minute_step=15, show_seconds=False)
    assert list(panel.columns[0]._values) == [0, 6, 12, 18]
    assert list(panel.columns[1]._values) == [0, 15, 30, 45]


def test_selected_cells_align_to_column_top():
    panel = TimePanel(value=time(22, 48, 45))
    panel.layout(BoxConstraints(0, 500, 0, 500))
    for column, selected in zip(panel.columns, (22, 48, 45)):
        assert column._rows[selected].offset_y == 0


def test_end_value_can_scroll_to_top_with_trailing_spacer():
    panel = TimePanel(value=time(23, 59, 59))
    panel.layout(BoxConstraints(0, 500, 0, 500))
    for column in panel.columns:
        assert column._rows[column._values[-1]].offset_y == 0
        assert column._list.max_scroll > 0


def test_cell_geometry_matches_antd():
    panel = TimePanel(value=time(13, 45, 30))
    panel.layout(BoxConstraints(0, 500, 0, 500))
    column = panel.columns[0]
    row = column._rows[13]
    highlight = column._highlights[13]
    assert column.width == 56
    assert row.width == 48  # 56 - 8px scrollbar
    assert highlight.width == 40  # 左右各 4px 内边距
    assert highlight.height == 28
    assert highlight.border_radius == 4
    assert column._list.scrollbar.thumb_color == theme_manager.current_theme.text_tertiary


def test_columns_after_first_have_separator():
    panel = TimePanel(value=time(13, 45, 30))
    assert panel.columns[0]._show_separator is False
    assert panel.columns[1]._show_separator is True
    assert panel.columns[2]._show_separator is True


def test_pick_scrolls_selected_to_top():
    panel = TimePanel(value=time(8, 0, 0))
    panel.layout(BoxConstraints(0, 500, 0, 500))
    column = panel.columns[0]
    column._pick(11)
    assert column._selected == 11
    assert column._list.scroll_offset == 11 * 28
    panel.layout(BoxConstraints(0, 500, 0, 500))
    assert column._rows[11].offset_y == 0



def test_theme_switch_preserves_value(headless_runner):
    from lyncui.theme import theme_manager
    from lyncui.ui import Window

    panel = TimePanel(value=time(13, 45, 30))
    window = Window(title="T", width=400, height=400, child=panel)
    runner = headless_runner(window)
    runner.pump_frame()

    original = theme_manager.current_theme.name
    theme_manager.set_theme("dark")
    try:
        runner.pump_frame()
        assert panel.value == time(13, 45, 30)
        assert len(panel.columns) == 3
        assert panel.columns[0]._selected == 13
    finally:
        theme_manager.set_theme(original)
