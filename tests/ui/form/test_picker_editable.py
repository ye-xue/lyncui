"""选择器触发器直接键入：键盘 / IME / 面板联动 / 提交 / 回退行为。"""

from datetime import date

from lyncui.core.events import EventType
from lyncui.ui import Column, DatePicker, Input, TimePicker, Window


def _make_window(headless_runner, *children):
    window = Window(title="picker-editable", width=520, height=420, children=list(children))
    runner = headless_runner(window)
    runner.pump_frame()
    return window, runner


def _focus_trigger(runner, picker):
    x, y = picker.get_absolute_position()
    runner.click(int(x) + 20, int(y) + 10)
    runner.pump_frame()


def _select_all(runner):
    runner.dispatch_key(EventType.KEY_DOWN, 65, ctrl=True)


class TestPickerEditableTrigger:
    def test_trigger_is_editable_input(self):
        assert isinstance(TimePicker()._trigger_input, Input)
        assert isinstance(DatePicker()._trigger_input, Input)
        assert isinstance(DatePicker(show_time=True)._trigger_input, Input)

    def test_trigger_renders_placeholder_and_value(self, headless_runner):
        picker = TimePicker(placeholder="选择时间")
        window, runner = _make_window(headless_runner, picker)
        assert "选择时间" in runner.pump_frame().texts()

        picker.value = "09:30:00"
        assert "09:30:00" in runner.pump_frame().texts()

    def test_click_opens_panel_and_focuses_input(self, headless_runner):
        picker = TimePicker(value="08:00:30")
        window, runner = _make_window(headless_runner, picker)
        _focus_trigger(runner, picker)

        assert picker.panel_visible is True
        assert window.focus_manager.get_focused() is picker._trigger_input
        assert picker._trigger_input.value == "08:00:30"

    def test_type_and_enter_commits_and_closes_panel(self, headless_runner):
        changes = []
        picker = TimePicker(on_change=changes.append)
        window, runner = _make_window(headless_runner, picker)
        _focus_trigger(runner, picker)

        runner.type_text("13:45:30")
        assert picker.value == "13:45:30"  # 合法值实时写回
        assert picker._trigger_input.value == "13:45:30"  # 触发器保留键入文本
        runner.press_key(13)  # Enter

        assert picker.value == "13:45:30"
        assert picker._trigger_input.value == "13:45:30"
        assert picker.panel_visible is False
        assert changes[-1] == "13:45:30"
        assert changes.count("13:45:30") == 1  # 提交不重复通知

    def test_type_without_opening_panel(self, headless_runner):
        picker = TimePicker()
        window, runner = _make_window(headless_runner, picker)
        window.focus_manager.request_focus(picker._trigger_input)

        runner.type_text("12:30")
        assert picker.value == "12:30:00"
        runner.press_key(13)

        assert picker.value == "12:30:00"
        assert picker.panel_visible is False

    def test_typed_text_keeps_draft_until_commit(self, headless_runner):
        picker = DatePicker()
        window, runner = _make_window(headless_runner, picker)
        _focus_trigger(runner, picker)

        runner.type_text("2024-6-1")
        assert picker.value == "2024-06-01"  # 状态按 format 规范化
        assert picker._trigger_input.value == "2024-6-1"  # 键入文本不被打断

        runner.press_key(13)
        assert picker._trigger_input.value == "2024-06-01"  # 提交后规范化显示

    def test_controlled_echo_does_not_interrupt_typing(self, headless_runner):
        picker = TimePicker()
        window, runner = _make_window(headless_runner, picker)
        _focus_trigger(runner, picker)

        runner.type_text("12:30:45")
        picker.value = picker.value  # 受控回环：on_change 把同值写回 value

        assert picker._trigger_input.value == "12:30:45"  # 键入文本不被回写覆盖
        assert picker.value == "12:30:45"

    def test_invalid_text_reverts_on_enter(self, headless_runner):
        changes = []
        picker = TimePicker(value="08:00:30", on_change=changes.append)
        window, runner = _make_window(headless_runner, picker)
        _focus_trigger(runner, picker)
        picker._trigger_input.cursor_pos = len(picker._trigger_input.value)

        runner.type_text("abc")
        runner.press_key(13)

        assert picker.value == "08:00:30"
        assert picker._trigger_input.value == "08:00:30"
        assert changes == []

    def test_escape_restores_pre_edit_value_and_closes(self, headless_runner):
        changes = []
        picker = TimePicker(value="08:00:30", on_change=changes.append)
        window, runner = _make_window(headless_runner, picker)
        _focus_trigger(runner, picker)
        _select_all(runner)
        runner.type_text("12:00:00")
        assert picker.value == "12:00:00"

        runner.press_key(27)  # Escape

        assert picker.value == "08:00:30"
        assert picker._trigger_input.value == "08:00:30"
        assert picker.panel_visible is False
        assert changes[-1] == "08:00:30"  # 外部状态跟随回滚

    def test_blur_commits_valid_text(self, headless_runner):
        picker = DatePicker()
        other = Input()
        window, runner = _make_window(headless_runner, Column(children=[picker, other]))
        _focus_trigger(runner, picker)
        runner.type_text("2024-06-15")

        window.focus_manager.request_focus(other)

        assert picker.value == "2024-06-15"
        assert picker._trigger_input.value == "2024-06-15"
        assert picker.panel_visible is False

    def test_ime_composition_commits_full_width_text(self, headless_runner):
        picker = TimePicker()
        window, runner = _make_window(headless_runner, picker)
        _focus_trigger(runner, picker)

        window.handle_ime_composition("１３：４５")
        window.handle_ime_composition_end("１３：４５：３０")
        runner.press_key(13)

        assert picker.value == "13:45:30"
        assert picker._trigger_input.value == "13:45:30"

    def test_outside_click_clears_focus_and_closes_panel(self, headless_runner):
        picker = TimePicker(value="08:00:30")
        window, runner = _make_window(headless_runner, picker)
        _focus_trigger(runner, picker)
        assert window.focus_manager.get_focused() is picker._trigger_input

        runner.click(500, 400)  # 触发框与面板之外

        assert picker.panel_visible is False
        assert window.focus_manager.get_focused() is None

    def test_outside_click_clears_focus_when_panel_closed(self, headless_runner):
        from lyncui.ui import Text

        picker = TimePicker(value="08:00:30")
        hint = Text(text="其它区域", selectable=False)  # 非可聚焦组件
        window, runner = _make_window(headless_runner, Column(children=[picker, hint]))
        _focus_trigger(runner, picker)
        picker._hide_panel()
        assert window.focus_manager.get_focused() is picker._trigger_input

        x, y = hint.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)

        assert window.focus_manager.get_focused() is None

    def test_click_trigger_while_panel_open_moves_cursor_and_keeps_panel(self, headless_runner):
        picker = TimePicker(value="08:00:30")
        window, runner = _make_window(headless_runner, picker)
        _focus_trigger(runner, picker)
        trigger_input = picker._trigger_input
        trigger_input.cursor_pos = len(trigger_input.value)  # 光标先置到末尾

        x, y = picker.get_absolute_position()
        runner.click(int(x) + 12, int(y) + 10)  # 点击文本行首（padding_x 起点）

        assert picker.panel_visible is True  # 面板保持打开
        assert trigger_input.cursor_pos == 0  # 光标移到点击位置
        assert window.focus_manager.get_focused() is trigger_input

    def test_click_inside_panel_keeps_focus(self, headless_runner):
        picker = TimePicker(value="08:00:30")
        window, runner = _make_window(headless_runner, picker)
        _focus_trigger(runner, picker)
        row = picker._time_panel.columns[0]._rows[10]
        x, y = row.get_absolute_position()

        runner.click(int(x) + 5, int(y) + 5)

        assert picker.value == "10:00:30"
        assert window.focus_manager.get_focused() is picker._trigger_input

    def test_time_panel_follows_typed_value(self, headless_runner):
        picker = TimePicker(value="08:00:30")
        window, runner = _make_window(headless_runner, picker)
        _focus_trigger(runner, picker)
        _select_all(runner)
        runner.type_text("10:20:30")

        panel = picker._time_panel
        assert panel.columns[0]._selected == 10
        assert panel.columns[1]._selected == 20
        assert panel.columns[2]._selected == 30

        # 继续键入非法内容：保持最后一次合法值的面板状态
        runner.type_text("zz")
        assert panel.columns[0]._selected == 10
        assert panel.columns[1]._selected == 20
        assert panel.columns[2]._selected == 30

    def test_date_panel_follows_typed_value(self, headless_runner):
        picker = DatePicker(value="2024-06-15")
        window, runner = _make_window(headless_runner, picker)
        _focus_trigger(runner, picker)
        _select_all(runner)
        runner.type_text("2024-07-04")

        calendar = picker._calendar_panel
        assert (calendar.view_year, calendar.view_month) == (2024, 7)
        assert calendar.selected == date(2024, 7, 4)
        # 弹窗实际重绘到新月份（不只是内部状态变化）
        texts = runner.pump_frame().texts()
        assert "2024年" in texts
        assert "7月" in texts

    def test_datetime_panel_follows_typed_value(self, headless_runner):
        picker = DatePicker(show_time=True, value="2024-06-15 08:00:30")
        window, runner = _make_window(headless_runner, picker)
        _focus_trigger(runner, picker)
        _select_all(runner)
        runner.type_text("2024-08-09 10:20:30")

        calendar = picker._calendar_panel
        assert (calendar.view_year, calendar.view_month) == (2024, 8)
        assert calendar.selected == date(2024, 8, 9)
        columns = picker._time_panel.columns
        assert [columns[0]._selected, columns[1]._selected, columns[2]._selected] == [10, 20, 30]

    def test_panel_pick_overrides_uncommitted_draft(self, headless_runner):
        picker = TimePicker(value="08:00:30")
        window, runner = _make_window(headless_runner, picker)
        _focus_trigger(runner, picker)

        picker._trigger_input.cursor_pos = len(picker._trigger_input.value)
        runner.type_text("xx")
        row = picker._time_panel.columns[0]._rows[10]
        x, y = row.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)

        assert picker.value == "10:00:30"
        assert picker._trigger_input.value == "10:00:30"

    def test_full_width_direct_value_is_accepted(self):
        assert DatePicker(value="２０２４－０６－１５").value == "2024-06-15"
        assert (
            DatePicker(show_time=True, value="２０２４－０６－１５　１３：４５：３０").value
            == "2024-06-15 13:45:30"
        )
