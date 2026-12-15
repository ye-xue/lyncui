"""RangePicker 区间选择测试。"""

import time
from datetime import date

from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.ui import Form, FormItem, RangePicker, Window
from tiny_gui.ui.form._calendar_panel import Calendar


def _mount(child, width=900, height=620):
    win = Window(title="t", width=width, height=height, children=[child])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


def _settle_panel(win, runner, frames: int = 10):
    """确定性推进面板入场 / 退场动画，让后续点击处于稳定 pose。

    headless 帧 delta 默认取墙钟（很小）；这里把上一帧时间设为「当前 - 1/15」，
    保证每帧取满 ``AnimationManager._MAX_DELTA``。
    """
    for _ in range(frames):
        win.animation_manager._last_frame_time = time.perf_counter() - 1.0 / 15.0
        runner.pump_frame()


def _cell_center(calendar: Calendar, target: date):
    index = calendar._cell_index[target]
    cell = calendar._cells[index]
    ax, ay = cell.get_absolute_position()
    return int(ax + cell.width / 2), int(ay + cell.height / 2)


def _weekday_only(day):
    return day.weekday() >= 5


class TestRangeValue:
    def test_value_parsing_and_format(self):
        picker = RangePicker(value=("2024-06-01", "2024-06-10"))
        assert picker.value == ("2024-06-01", "2024-06-10")
        assert picker.start_date == date(2024, 6, 1)
        assert picker.end_date == date(2024, 6, 10)
        assert picker.has_value()

    def test_reversed_value_swapped(self):
        picker = RangePicker(value=("2024-06-10", "2024-06-01"))
        assert picker.value == ("2024-06-01", "2024-06-10")

    def test_custom_format(self):
        picker = RangePicker(format="DD/MM/YYYY", value=("01/06/2024", "10/06/2024"))
        assert picker.value == ("01/06/2024", "10/06/2024")
        assert picker.start_date == date(2024, 6, 1)

    def test_empty_value(self):
        picker = RangePicker()
        assert picker.value == ("", "")
        assert not picker.has_value()


class TestRangeSelection:
    def test_two_step_selection(self):
        changes = []
        picker = RangePicker(on_change=lambda start, end: changes.append((start, end)))
        _, runner = _mount(picker)
        try:
            picker._open_panel()
            assert picker.panel_visible
            assert len(picker._calendars) == 2

            picker._on_calendar_pick(date(2024, 6, 5))
            assert picker.value == ("2024-06-05", "")
            assert picker.panel_visible
            assert picker._calendars[0]._range_start == date(2024, 6, 5)

            picker._on_calendar_pick(date(2024, 6, 20))
            assert picker.value == ("2024-06-05", "2024-06-20")
            assert picker.panel_visible is False
            assert changes == [("2024-06-05", "2024-06-20")]
        finally:
            runner.teardown()

    def test_second_pick_before_start_swaps(self):
        picker = RangePicker()
        _, runner = _mount(picker)
        try:
            picker._open_panel()
            picker._on_calendar_pick(date(2024, 6, 20))
            picker._on_calendar_pick(date(2024, 6, 5))
            assert picker.value == ("2024-06-05", "2024-06-20")
        finally:
            runner.teardown()

    def test_presets_apply_and_close(self):
        changes = []
        picker = RangePicker(
            presets=[{"label": "六月上旬", "value": (date(2024, 6, 1), date(2024, 6, 10))}],
            on_change=lambda start, end: changes.append((start, end)),
        )
        _, runner = _mount(picker)
        try:
            picker._open_panel()
            picker._apply_preset(picker.presets[0])
            assert picker.value == ("2024-06-01", "2024-06-10")
            assert picker.panel_visible is False
            assert changes == [("2024-06-01", "2024-06-10")]
        finally:
            runner.teardown()

    def test_invalid_presets_rejected(self):
        try:
            RangePicker(presets=[{"label": "bad", "value": (None, None)}])
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("非法 presets 应抛 ValueError")


class TestRangeDisabledDate:
    def test_calendar_rejects_disabled_day(self):
        picker = RangePicker(disabled_date=_weekday_only)
        _, runner = _mount(picker)
        try:
            picker._open_panel()
            left = picker._calendars[0]
            saturday = date(left.view_year, left.view_month, 1)
            while saturday.weekday() != 5:
                saturday = date(saturday.year, saturday.month, saturday.day + 1)
            assert left._is_disabled(saturday) is True
            index = left._cell_index[saturday]
            left._handle_cell_click(index)
            assert picker.value == ("", "")
        finally:
            runner.teardown()

    def test_datepicker_disabled_date(self):
        from tiny_gui.ui import DatePicker

        picker = DatePicker(disabled_date=_weekday_only)
        assert picker.disabled_date is _weekday_only


class TestRangeInteraction:
    def test_trigger_click_opens_and_outside_click_closes(self):
        picker = RangePicker()
        _, runner = _mount(picker)
        try:
            trigger_y = int(picker.effective_height / 2)
            runner.click(10, trigger_y)
            assert picker.panel_visible is True
            runner.pump_frame()
            # antd：再次点击输入框保持面板打开（不切换关闭）
            runner.click(10, trigger_y)
            assert picker.panel_visible is True
            # 点击面板外关闭
            runner.click(880, 600)
            assert picker.panel_visible is False
        finally:
            runner.teardown()

    def test_clear_button_closes_panel(self):
        picker = RangePicker(value=("2024-06-01", "2024-06-10"))
        _, runner = _mount(picker)
        try:
            runner.click(10, int(picker.effective_height / 2))
            runner.pump_frame()
            assert picker.panel_visible
            x, y, size = picker._clear_rect()
            abs_x, abs_y = picker.get_absolute_position()
            runner.click(int(abs_x + x + size / 2), int(abs_y + y + size / 2))
            assert picker.value == ("", "")
            assert picker.panel_visible is False
        finally:
            runner.teardown()

    def test_clear_button(self):
        cleared = []
        picker = RangePicker(value=("2024-06-01", "2024-06-10"), on_clear=lambda: cleared.append(True))
        _, runner = _mount(picker)
        try:
            runner.move_mouse(10, 10)
            x, y, size = picker._clear_rect()
            abs_x, abs_y = picker.get_absolute_position()
            assert picker._trigger.clear_visible()
            runner.click(int(abs_x + x + size / 2), int(abs_y + y + size / 2))
            assert picker.value == ("", "")
            assert cleared == [True]
        finally:
            runner.teardown()

    def test_allow_clear_false(self):
        picker = RangePicker(value=("2024-06-01", "2024-06-10"), allow_clear=False)
        _, runner = _mount(picker)
        try:
            runner.move_mouse(10, 10)
            assert picker._trigger.clear_visible() is False
        finally:
            runner.teardown()

    def test_trigger_renders_values_and_placeholder(self):
        picker = RangePicker(value=("2024-06-01", "2024-06-10"))
        _, runner = _mount(picker)
        try:
            ctx = runner.pump_frame()
            assert "2024-06-01" in ctx.texts()
            assert "2024-06-10" in ctx.texts()
            assert "~" in ctx.texts()
        finally:
            runner.teardown()

        empty_picker = RangePicker()
        _, runner = _mount(empty_picker)
        try:
            ctx = runner.pump_frame()
            assert "开始日期" in ctx.texts()
            assert "结束日期" in ctx.texts()
        finally:
            runner.teardown()


class TestRangeCalendarHighlight:
    def test_range_style(self):
        from tiny_gui.theme import theme_manager

        calendar = Calendar(value=date(2024, 6, 1), year=2024, month=6)
        calendar.set_range(date(2024, 6, 5), date(2024, 6, 20))
        middle = calendar._cell_index[date(2024, 6, 10)]
        assert calendar._cells[middle].bg_color == theme_manager.current_theme.primary_bg
        start = calendar._cell_index[date(2024, 6, 5)]
        assert calendar._cells[start].bg_color == theme_manager.current_theme.primary

    def test_adjacent_spill_cells_do_not_show_range_styles(self):
        from tiny_gui.theme import theme_manager

        calendar = Calendar(year=2026, month=12)
        calendar.set_range(date(2026, 12, 9), date(2027, 1, 6))
        spill = calendar._cells[calendar._cell_index[date(2027, 1, 6)]]
        assert spill.bg_color != theme_manager.current_theme.primary
        start = calendar._cells[calendar._cell_index[date(2026, 12, 9)]]
        assert start.bg_color == theme_manager.current_theme.primary

        jan_calendar = Calendar(year=2027, month=1)
        jan_calendar.set_range(date(2026, 12, 9), date(2027, 1, 6))
        jan_end = jan_calendar._cells[jan_calendar._cell_index[date(2027, 1, 6)]]
        assert jan_end.bg_color == theme_manager.current_theme.primary


class TestRangeClickThrough:
    """真实鼠标点击（浮层内点击沿 logical_parent 冒泡，不得切换面板）。"""

    def test_first_pick_keeps_panel_open_and_second_pick_closes(self):
        picker = RangePicker()
        win, runner = _mount(picker)
        try:
            runner.click(10, int(picker.effective_height / 2))
            runner.pump_frame()
            assert picker.panel_visible
            _settle_panel(win, runner)  # 面板 slide-up 入场结束后再点击
            left = picker._calendars[0]
            start = date(left.view_year, left.view_month, 10)
            runner.click(*_cell_center(left, start))
            runner.pump_frame()
            assert picker.panel_visible is True
            assert picker.value == (start.isoformat(), "")

            left = picker._calendars[0]
            end = date(left.view_year, left.view_month, 20)
            runner.click(*_cell_center(left, end))
            runner.pump_frame()
            assert picker.panel_visible is False
            assert picker.value == (start.isoformat(), end.isoformat())
        finally:
            runner.teardown()

    def test_new_start_with_existing_range_keeps_panel_open(self):
        picker = RangePicker(value=("2026-11-01", "2026-11-10"))
        win, runner = _mount(picker)
        try:
            runner.click(10, int(picker.effective_height / 2))
            runner.pump_frame()
            _settle_panel(win, runner)
            left = picker._calendars[0]
            day = date(left.view_year, left.view_month, 20)
            runner.click(*_cell_center(left, day))
            runner.pump_frame()
            assert picker.panel_visible is True
            assert picker.value == (day.isoformat(), "")
        finally:
            runner.teardown()

    def test_panel_blank_click_keeps_panel_open(self):
        picker = RangePicker(presets=[{"label": "本月", "value": (date(2026, 11, 1), date(2026, 11, 30))}])
        win, runner = _mount(picker)
        try:
            runner.click(10, int(picker.effective_height / 2))
            runner.pump_frame()
            _settle_panel(win, runner)
            panel = picker._panel
            ax, ay = panel.get_absolute_position()
            runner.click(int(ax + panel.width - 3), int(ay + 3))
            runner.pump_frame()
            assert picker.panel_visible is True
        finally:
            runner.teardown()


class TestRangePanelViews:
    def test_panels_are_adjacent_months(self):
        picker = RangePicker(value=("2026-01-05", "2026-06-10"))
        _, runner = _mount(picker)
        try:
            picker._open_panel()
            left, right = picker._calendars
            assert (left.view_year, left.view_month) == (2026, 1)
            assert (right.view_year, right.view_month) == (2026, 2)
        finally:
            runner.teardown()

    def test_far_end_pick_anchors_right_panel_to_end_month(self):
        picker = RangePicker()
        _, runner = _mount(picker)
        try:
            picker._open_panel()
            picker._on_calendar_pick(date(2026, 6, 10))
            picker._on_calendar_pick(date(2026, 9, 20))
            assert picker._view_left == (2026, 8)
            assert picker._view_right == (2026, 9)
        finally:
            runner.teardown()

    def test_near_end_pick_keeps_start_as_left_panel(self):
        picker = RangePicker()
        _, runner = _mount(picker)
        try:
            picker._open_panel()
            picker._on_calendar_pick(date(2026, 6, 10))
            picker._on_calendar_pick(date(2026, 7, 5))
            assert picker._view_left == (2026, 6)
            assert picker._view_right == (2026, 7)
        finally:
            runner.teardown()


class TestRangeHoverPreview:
    def test_hover_previews_pending_range(self):
        from tiny_gui.theme import theme_manager

        picker = RangePicker()
        _, runner = _mount(picker)
        try:
            picker._open_panel()
            left = picker._calendars[0]
            start = date(left.view_year, left.view_month, 5)
            middle = date(left.view_year, left.view_month, 10)
            hovered = date(left.view_year, left.view_month, 15)
            picker._on_calendar_pick(start)
            left = picker._calendars[0]
            left._handle_cell_enter(left._cell_index[hovered])
            t = theme_manager.current_theme
            assert left._cells[left._cell_index[hovered]].bg_color == t.primary
            assert left._cells[left._cell_index[middle]].bg_color == t.primary_bg
        finally:
            runner.teardown()

    def test_hover_without_start_only_highlights_cell(self):
        from tiny_gui.theme import theme_manager

        picker = RangePicker()
        _, runner = _mount(picker)
        try:
            picker._open_panel()
            left = picker._calendars[0]
            hovered = date(left.view_year, left.view_month, 15)
            left._handle_cell_enter(left._cell_index[hovered])
            t = theme_manager.current_theme
            assert left._cells[left._cell_index[hovered]].bg_color == t.fill_tertiary
        finally:
            runner.teardown()

    def test_hover_today_keeps_today_border_and_shows_hover_bg(self):
        from tiny_gui.theme import theme_manager

        picker = RangePicker()
        _, runner = _mount(picker)
        try:
            picker._open_panel()
            left = picker._calendars[0]
            today = date(left.view_year, left.view_month, 15)
            left._today = today
            left._refresh()
            index = left._cell_index[today]
            left._handle_cell_enter(index)
            t = theme_manager.current_theme
            cell = left._cells[index]
            assert cell.bg_color == t.fill_tertiary
            assert cell.border_color == t.primary
            assert cell.border_width == t.line_width
        finally:
            runner.teardown()


class TestRangeFormIntegration:
    def test_form_item_collects_range(self):
        picker = RangePicker()
        item = FormItem(
            name="period",
            label="周期",
            rules=[{"required": True, "message": "请选择周期"}],
            child=picker,
        )
        form = Form(children=[item])
        _, runner = _mount(form)
        try:
            picker._open_panel()
            picker._on_calendar_pick(date(2024, 6, 1))
            picker._on_calendar_pick(date(2024, 6, 10))
            assert form.values["period"] == ("2024-06-01", "2024-06-10")
            assert form.validate_fields() == {}

            form.set_field_value("period", ("", ""))
            assert form.validate_fields() == {"period": "请选择周期"}
            assert picker._trigger is not None
        finally:
            runner.teardown()
