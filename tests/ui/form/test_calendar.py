"""公开 Calendar 组件测试。"""

from datetime import date

import pytest

from lyncui.core.events import EventType
from lyncui.ui import Calendar, Window


def _cell_center(calendar: Calendar, target: date):
    index = calendar._cell_index[target]
    cell = calendar._cells[index]
    ax, ay = cell.get_absolute_position()
    return int(ax + cell.width / 2), int(ay + cell.height / 2)


def _button_center(button):
    ax, ay = button.get_absolute_position()
    return int(ax + button.width / 2), int(ay + button.height / 2)


def test_calendar_exports():
    from lyncui.ui import form

    assert form.Calendar is Calendar


def test_value_setter_updates_view_and_selection():
    calendar = Calendar(value=date(2024, 6, 15))
    assert calendar.value == date(2024, 6, 15)
    assert (calendar.view_year, calendar.view_month) == (2024, 6)

    calendar.value = date(2024, 8, 1)
    assert calendar.value == date(2024, 8, 1)
    assert (calendar.view_year, calendar.view_month) == (2024, 8)


def test_min_date_greater_than_max_date_raises():
    with pytest.raises(ValueError):
        Calendar(min_date=date(2024, 6, 20), max_date=date(2024, 6, 10))


def test_click_selects_date_and_fires_on_change(headless_runner):
    changes = []
    calendar = Calendar(value=date(2024, 6, 15), on_change=changes.append)
    window = Window(title="T", width=400, height=400, child=calendar)
    runner = headless_runner(window)
    runner.pump_frame()

    x, y = _cell_center(calendar, date(2024, 6, 18))
    runner.dispatch_mouse(EventType.MOUSE_DOWN, x, y)

    assert changes == [date(2024, 6, 18)]


def test_out_of_range_date_is_not_selectable(headless_runner):
    changes = []
    calendar = Calendar(
        value=date(2024, 6, 15),
        min_date=date(2024, 6, 10),
        max_date=date(2024, 6, 20),
        on_change=changes.append,
    )
    window = Window(title="T", width=400, height=400, child=calendar)
    runner = headless_runner(window)
    runner.pump_frame()

    x, y = _cell_center(calendar, date(2024, 6, 5))
    runner.dispatch_mouse(EventType.MOUSE_DOWN, x, y)
    assert changes == []

    x, y = _cell_center(calendar, date(2024, 6, 15))
    runner.dispatch_mouse(EventType.MOUSE_DOWN, x, y)
    assert changes == [date(2024, 6, 15)]


def test_min_max_setters_refresh_styles(headless_runner):
    calendar = Calendar(value=date(2024, 6, 15))
    window = Window(title="T", width=400, height=400, child=calendar)
    runner = headless_runner(window)
    runner.pump_frame()

    out_of_range = date(2024, 6, 5)
    index = calendar._cell_index[out_of_range]
    calendar.min_date = date(2024, 6, 10)
    assert calendar._is_disabled(out_of_range)
    assert calendar._cell_texts[index].color is not None


def test_theme_switch_keeps_calendar_usable(headless_runner):
    from lyncui.theme import theme_manager

    calendar = Calendar(value=date(2024, 6, 15))
    window = Window(title="T", width=400, height=400, child=calendar)
    runner = headless_runner(window)
    runner.pump_frame()

    original = theme_manager.current_theme.name
    theme_manager.set_theme("dark")
    try:
        runner.pump_frame()
        assert calendar.value == date(2024, 6, 15)
        assert calendar._title_year_label.font_size == theme_manager.current_theme.font_size_base
    finally:
        theme_manager.set_theme(original)


def test_week_starts_monday_and_shows_adjacent_dates():
    calendar = Calendar(year=2024, month=6)
    assert calendar._weekday_labels[0].text == "一"
    assert calendar._cell_dates[0] == date(2024, 5, 27)
    assert calendar._cell_index[date(2024, 6, 1)] == 5
    assert calendar._cell_dates[-1] == date(2024, 7, 7)


def test_click_adjacent_date_selects_and_switches_month(headless_runner):
    changes = []
    calendar = Calendar(value=date(2024, 6, 15), on_change=changes.append)
    window = Window(title="T", width=400, height=400, child=calendar)
    runner = headless_runner(window)
    runner.pump_frame()

    x, y = _cell_center(calendar, date(2024, 7, 3))
    runner.dispatch_mouse(EventType.MOUSE_DOWN, x, y)

    assert changes == [date(2024, 7, 3)]
    assert calendar.value == date(2024, 7, 3)
    assert (calendar.view_year, calendar.view_month) == (2024, 7)


def test_month_and_year_views_switch(headless_runner):
    calendar = Calendar(value=date(2024, 6, 15))
    window = Window(title="T", width=400, height=400, child=calendar)
    runner = headless_runner(window)
    runner.pump_frame()

    calendar.set_view_mode("month")
    runner.pump_frame()
    assert calendar.view_mode == "month"
    assert all(cell.visible for cell in calendar._month_cells)
    assert not calendar._cells[0].visible

    calendar._handle_month_click(7)  # 8 月
    runner.pump_frame()
    assert calendar.view_mode == "date"
    assert calendar.view_month == 8
    assert calendar.value == date(2024, 6, 15)

    calendar.set_view_mode("year")
    runner.pump_frame()
    assert calendar.view_mode == "year"
    calendar._handle_year_click(7)  # 2020 + 7
    runner.pump_frame()
    assert calendar.view_mode == "date"
    assert calendar.view_year == 2027


def test_super_nav_buttons_step_year_in_date_view(headless_runner):
    calendar = Calendar(value=date(2024, 6, 15))
    window = Window(title="T", width=400, height=400, child=calendar)
    runner = headless_runner(window)
    runner.pump_frame()

    runner.click(*_button_center(calendar._nav_super_next))
    runner.pump_frame()
    assert (calendar.view_year, calendar.view_month) == (2025, 6)
    assert calendar.value == date(2024, 6, 15)

    runner.click(*_button_center(calendar._nav_super_prev))
    runner.pump_frame()
    assert (calendar.view_year, calendar.view_month) == (2024, 6)


def test_super_nav_buttons_step_decade_in_year_view(headless_runner):
    calendar = Calendar(value=date(2024, 6, 15))
    window = Window(title="T", width=400, height=400, child=calendar)
    runner = headless_runner(window)
    runner.pump_frame()

    calendar.set_view_mode("year")
    runner.pump_frame()
    assert calendar._year_start == 2020

    runner.click(*_button_center(calendar._nav_super_next))
    runner.pump_frame()
    assert calendar._year_start == 2030
    assert calendar._year_texts[0].text == "2030"

    runner.click(*_button_center(calendar._nav_super_prev))
    runner.pump_frame()
    assert calendar._year_start == 2020
