import time
from datetime import date, datetime

import pytest

from lyncui import create_signal
from lyncui.core.events import EventType
from lyncui.ui import BoxConstraints, DatePicker, Window


def _settle_open(runner, picker, timeout: float = 2.0) -> None:
    """确定性推进入场动画到稳定 pose（pose 命中同源，面板内点击前须沉降）。"""
    overlay = picker._overlay
    if overlay is None:  # 禁用 / 只读等未打开面板的路径
        return
    window = picker.get_root_window()
    manager = window.animation_manager
    for _ in range(10):
        if not overlay._anim_ctrl.is_animation_active():
            return
        manager._last_frame_time = time.perf_counter() - 1.0 / 15.0
        runner.pump_frame()


class TestDatePicker:
    def test_default(self):
        d = DatePicker()
        assert d.value == ""
        assert d.placeholder == "请选择日期"
        assert d.enabled is True
        assert d.panel_visible is False
        assert d.show_time is False

    def test_with_value(self):
        d = DatePicker(value="2024-06-15")
        assert d.value == "2024-06-15"

    def test_value_normalized(self):
        d = DatePicker(value="2024-6-5")
        assert d.value == "2024-06-05"

    def test_format_slash(self):
        d = DatePicker(value="2024/06/15", format="YYYY/MM/DD")
        assert d.value == "2024/06/15"

    def test_format_python_strftime_compatible(self):
        d = DatePicker(value="2024-06-15", format="%Y/%m/%d")
        assert d.value == "2024/06/15"

    def test_format_change_updates_value_display(self):
        d = DatePicker(value="2024-06-15")
        d.format = "YYYY/MM/DD"
        assert d.value == "2024/06/15"
        d.value = "2024/07/01"
        assert d.value == "2024/07/01"

    def test_invalid_value_keeps_previous(self):
        d = DatePicker(value="2024-06-15")
        d.value = "不是日期"
        assert d.value == "2024-06-15"

    def test_clear_value(self):
        d = DatePicker(value="2024-06-15")
        d.value = ""
        assert d.value == ""

    def test_placeholder(self):
        d = DatePicker(placeholder="请选择")
        assert d.placeholder == "请选择"

    def test_size(self):
        small = DatePicker(size="small")
        large = DatePicker(size="large")
        assert small.effective_height < large.effective_height
        assert small.effective_font_size < large.effective_font_size

    def test_layout(self):
        d = DatePicker()
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = d.layout(constraints)
        assert w > 0
        assert h > 0
        assert h == d.effective_height

    def test_reactive_value_binding(self):
        value, set_value = create_signal("2024-06-15")
        d = DatePicker(value=value)
        assert d.value == "2024-06-15"
        set_value("2024-07-01")
        assert d.value == "2024-07-01"


class TestDatePickerPanel:
    @staticmethod
    def _open(headless_runner, **kwargs):
        picker = DatePicker(**kwargs)
        window = Window(title="T", width=600, height=400, children=[picker])
        runner = headless_runner(window)
        runner.pump_frame()
        picker._show_panel()
        runner.pump_frame()
        _settle_open(runner, picker)
        return picker, window, runner

    def test_open_builds_calendar(self, headless_runner):
        picker, _, _ = self._open(headless_runner, value="2024-06-15")
        assert picker.panel_visible is True
        assert picker._calendar_panel is not None
        assert picker._calendar_panel.selected == date(2024, 6, 15)
        assert (picker._calendar_panel.view_year, picker._calendar_panel.view_month) == (2024, 6)
        # 浮层子树随入栈挂载
        assert picker._panel._is_mounted is True
        assert picker._calendar_panel._is_mounted is True

    def test_panel_renders_calendar(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="2024-06-15")
        ctx = runner.pump_frame()
        assert "2024年" in ctx.texts()
        assert "6月" in ctx.texts()
        assert "15" in ctx.texts()
        assert "今天" in ctx.texts()

    def test_click_date_commits_and_closes(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="2024-06-15")
        calendar = picker._calendar_panel
        cell = calendar._cells[calendar._cell_index[date(2024, 6, 20)]]
        x, y = cell.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)
        assert picker.value == "2024-06-20"
        assert picker.panel_visible is False

    def test_click_date_fires_on_change(self, headless_runner):
        changes = []
        picker, _, runner = self._open(headless_runner, value="2024-06-15", on_change=changes.append)
        calendar = picker._calendar_panel
        cell = calendar._cells[calendar._cell_index[date(2024, 6, 1)]]
        x, y = cell.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)
        assert changes == ["2024-06-01"]

    def test_date_pick_without_value(self, headless_runner):
        picker, _, runner = self._open(headless_runner)
        calendar = picker._calendar_panel
        assert calendar is not None
        calendar.set_view(2024, 6)
        runner.pump_frame()
        cell = calendar._cells[calendar._cell_index[date(2024, 6, 10)]]
        x, y = cell.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)
        assert picker.value == "2024-06-10"

    def test_view_navigation_does_not_change_value(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="2024-06-15")
        calendar = picker._calendar_panel
        calendar._next_month()
        assert (calendar.view_year, calendar.view_month) == (2024, 7)
        calendar._prev_year()
        assert (calendar.view_year, calendar.view_month) == (2023, 7)
        runner.pump_frame()
        assert picker.value == "2024-06-15"

    def test_reopen_keeps_selected_month(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="2024-06-15")
        picker._calendar_panel._next_month()
        picker._hide_panel()
        runner.pump_frame()
        picker._show_panel()
        runner.pump_frame()
        assert picker._calendar_panel is not None
        assert (picker._calendar_panel.view_year, picker._calendar_panel.view_month) == (2024, 7)
        assert picker._calendar_panel.selected == date(2024, 6, 15)

    def test_outside_click_closes_panel(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="2024-06-15")
        runner.click(590, 390)
        assert picker.panel_visible is False

    def test_esc_closes_panel(self, headless_runner):
        picker, window, runner = self._open(headless_runner, value="2024-06-15")
        assert window.focus_manager.get_focused() is picker._trigger_input
        runner.dispatch_key(EventType.KEY_DOWN, 27)  # Escape
        assert picker.panel_visible is False

    def test_trigger_click_opens_panel(self, headless_runner):
        picker = DatePicker(value="2024-06-15")
        window = Window(title="T", width=600, height=400, children=[picker])
        runner = headless_runner(window)
        runner.pump_frame()
        runner.click(20, 10)
        assert picker.panel_visible is True

    def test_disabled_cannot_open(self, headless_runner):
        picker, _, _ = self._open(headless_runner, value="2024-06-15", disabled=True)
        assert picker.panel_visible is False

    def test_show_today_false_hides_footer(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="2024-06-15", show_today=False)
        ctx = runner.pump_frame()
        assert "今天" not in ctx.texts()
        assert picker._panel.height == pytest.approx(picker._calendar_panel.height)

    def test_footer_today_commits_and_closes(self, headless_runner):
        changes = []
        picker, _, _ = self._open(headless_runner, on_change=changes.append)
        picker._footer_today()
        assert picker.value == date.today().strftime("%Y-%m-%d")
        assert changes == [picker.value]
        assert picker.panel_visible is False


class TestDatePickerShowTime:
    def test_default_format_and_need_confirm(self):
        picker = DatePicker(show_time=True)
        assert picker.format == "YYYY-MM-DD HH:mm:ss"
        assert picker.need_confirm is True
        assert picker.show_time is True

    def test_value_parsing_and_display(self):
        picker = DatePicker(show_time=True, value="2024-06-15 13:45:30")
        assert picker.value == "2024-06-15 13:45:30"
        picker.value = "2024-06-15 13:45"
        assert picker.value == "2024-06-15 13:45:00"
        picker.value = "2024-06-15"
        assert picker.value == "2024-06-15 00:00:00"

    def test_format_minutes_only(self):
        picker = DatePicker(show_time=True, value="2024-06-15 13:45", format="YYYY-MM-DD HH:mm")
        assert picker.value == "2024-06-15 13:45"

    def test_need_confirm_false_commits_immediately(self):
        picker = DatePicker(show_time=True, need_confirm=False)
        assert picker.need_confirm is False

    def test_show_time_toggle_updates_default_format(self):
        picker = DatePicker()
        assert picker.format == "YYYY-MM-DD"
        picker.show_time = True
        assert picker.format == "YYYY-MM-DD HH:mm:ss"
        assert picker.need_confirm is True
        picker.show_time = False
        assert picker.format == "YYYY-MM-DD"

    def test_explicit_format_is_kept(self):
        picker = DatePicker(show_time=True, format="YYYY/MM/DD HH:mm")
        picker.show_time = False
        assert picker.format == "YYYY/MM/DD HH:mm"

    def test_explicit_need_confirm_false_is_kept_on_show_time_toggle(self):
        picker = DatePicker(need_confirm=False)
        picker.show_time = True
        assert picker.need_confirm is False

    @staticmethod
    def _open(headless_runner, **kwargs):
        picker = DatePicker(**kwargs)
        window = Window(title="T", width=900, height=700, children=[picker])
        runner = headless_runner(window)
        runner.pump_frame()
        picker._show_panel()
        runner.pump_frame()
        _settle_open(runner, picker)
        return picker, window, runner

    def test_panel_builds_calendar_and_time_panel(self, headless_runner):
        picker, _, _ = self._open(
            headless_runner, show_time=True, value="2024-06-15 13:45:30"
        )
        assert picker.panel_visible is True
        assert picker._calendar_panel is not None
        assert picker._time_panel is not None
        assert picker._calendar_panel.selected == date(2024, 6, 15)
        assert (picker._calendar_panel.view_year, picker._calendar_panel.view_month) == (2024, 6)
        assert picker._panel._is_mounted is True

    def test_panel_renders_calendar_and_time_labels(self, headless_runner):
        picker, _, runner = self._open(
            headless_runner, show_time=True, value="2024-06-15 13:47:39"
        )
        ctx = runner.pump_frame()
        assert "2024年" in ctx.texts()
        assert "47" in ctx.texts()
        assert "39" in ctx.texts()
        assert "此刻" in ctx.texts()
        assert "确定" in ctx.texts()

    def test_click_date_keeps_time_and_keeps_panel_open(self, headless_runner):
        picker, _, runner = self._open(
            headless_runner, show_time=True, value="2024-06-15 13:45:30"
        )
        calendar = picker._calendar_panel
        cell = calendar._cells[calendar._cell_index[date(2024, 6, 20)]]
        x, y = cell.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)
        assert picker.value == "2024-06-20 13:45:30"
        assert picker.panel_visible is True

    def test_click_time_keeps_date(self, headless_runner):
        picker, _, runner = self._open(
            headless_runner, show_time=True, value="2024-06-15 13:45:30"
        )
        hour_col = picker._time_panel.columns[0]
        row = hour_col._rows[14]
        x, y = row.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)
        assert picker.value == "2024-06-15 14:45:30"

    def test_need_confirm_requires_ok(self, headless_runner):
        changes = []
        picker, _, runner = self._open(
            headless_runner,
            show_time=True,
            value="2024-06-15 13:45:30",
            on_change=changes.append,
        )
        calendar = picker._calendar_panel
        cell = calendar._cells[calendar._cell_index[date(2024, 6, 20)]]
        x, y = cell.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)
        assert picker.value == "2024-06-20 13:45:30"
        assert changes == []
        picker._on_footer_ok()
        assert picker.value == "2024-06-20 13:45:30"
        assert changes == ["2024-06-20 13:45:30"]
        assert picker.panel_visible is False

    def test_outside_click_cancels_unconfirmed_draft(self, headless_runner):
        changes = []
        picker, _, runner = self._open(
            headless_runner,
            show_time=True,
            value="2024-06-15 13:45:30",
            on_change=changes.append,
        )
        calendar = picker._calendar_panel
        cell = calendar._cells[calendar._cell_index[date(2024, 6, 20)]]
        x, y = cell.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)
        assert picker.value == "2024-06-20 13:45:30"
        runner.click(890, 690)
        assert picker.panel_visible is False
        assert picker.value == "2024-06-15 13:45:30"
        assert changes == []

    def test_esc_cancels_unconfirmed_draft(self, headless_runner):
        picker, _, runner = self._open(
            headless_runner, show_time=True, value="2024-06-15 13:45:30"
        )
        calendar = picker._calendar_panel
        cell = calendar._cells[calendar._cell_index[date(2024, 6, 20)]]
        x, y = cell.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)
        runner.dispatch_key(EventType.KEY_DOWN, 27)
        assert picker.panel_visible is False
        assert picker.value == "2024-06-15 13:45:30"

    def test_footer_now_sets_current_datetime(self, headless_runner):
        picker, _, runner = self._open(headless_runner, show_time=True)
        picker._footer_now()
        assert picker.value.startswith(datetime.now().strftime("%Y-%m-%d"))
        assert picker.panel_visible is True

    def test_month_view_hides_time_panel(self, headless_runner):
        picker, _, runner = self._open(
            headless_runner, show_time=True, value="2024-06-15 13:45:30"
        )
        picker._calendar_panel.set_view_mode("month")
        runner.pump_frame()
        assert picker._time_panel.visible is False
        assert picker._panel.width < 400
        picker._calendar_panel.set_view_mode("date")
        runner.pump_frame()
        assert picker._time_panel.visible is True

    def test_need_confirm_true_without_show_time_is_ignored(self):
        picker = DatePicker(need_confirm=True)
        assert picker.need_confirm is True
        assert picker.show_time is False



class TestDatePickerTriggerTheme:
    """触发器为可编辑 Input：尺寸随主题档位同步，图标颜色切主题后更新"""

    def test_trigger_and_icon_follow_theme_after_switch(self):
        from lyncui.theme import theme_manager

        d = DatePicker()
        d.mount()
        original = theme_manager.current_theme.name
        try:
            theme_manager.set_theme("dark")
            dark = theme_manager.current_theme
            assert d._trigger_input.value == ""
            assert d._trigger_input.placeholder == "请选择日期"
            assert d._trigger_icon.color == dark.text_quaternary
            assert d._trigger_input.effective_font_size == d.effective_font_size
            assert d._trigger_input.preferred_height == d.effective_height
        finally:
            theme_manager.set_theme(original)
            d.unmount()

    def test_listener_removed_on_unmount(self):
        from lyncui.theme import theme_manager

        d = DatePicker()
        d.mount()
        assert d._on_theme_changed in theme_manager._listeners
        d.unmount()
        assert d._on_theme_changed not in theme_manager._listeners
