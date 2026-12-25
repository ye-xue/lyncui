"""Picker 面板键盘导航回归（P1-B 浮层键盘协议 B / 审计 F-PK-02）。

覆盖：

- 打开面板后 ↑↓←→ 在**日历网格**（DatePicker）与**时间面板**（TimePicker）移动
  键盘焦点（内部游标；真实 FocusManager 焦点仍在触发器 Input，保证 ESC /
  键入语义不变）；
- 日期面板的键盘焦点格绘制统一焦点环（``ui/_focus_ring.py``：fill alpha ==
  ``FOCUS_RING_ALPHA``，按 ``FOCUS_RING_SPREAD`` 画在格子内缘）并随方向键移动；
- Enter 选中并关闭（DatePicker / DatePicker(showTime) / TimePicker）；ESC 关闭
  面板且焦点回到触发器；
- 键入态（``_edit_dirty``）下 Enter / 方向键仍归输入框（既有提交语义不回归）。

均为 headless 测试（``HeadlessRunner`` + ``HeadlessGraphicsContext``）。
"""

import time
from datetime import date
from datetime import time as dt_time

import pytest

from lyncui.core.events import EventType
from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.ui import DatePicker, TimePicker, Window
from lyncui.ui.form.datepicker import _KeyboardCalendar
from tests.ui._focus_ring_helpers import ring_calls, ring_visual_rect

_LEFT, _UP, _RIGHT, _DOWN, _ENTER, _ESCAPE = 37, 38, 39, 40, 13, 27


# ==================== 公共辅助 ====================


def _settle_open(runner, picker) -> None:
    """确定性推进入场动画到稳定 pose（与既有 Picker 测试同款）。"""
    overlay = picker._overlay
    if overlay is None:
        return
    window = picker.get_root_window()
    manager = window.animation_manager
    for _ in range(10):
        if not overlay._anim_ctrl.is_animation_active():
            return
        manager._last_frame_time = time.perf_counter() - 1.0 / 15.0
        runner.pump_frame()


def _open(headless_runner, picker, width: int = 900, height: int = 700):
    window = Window(title="picker-kbd", width=width, height=height, children=[picker])
    runner = headless_runner(window)
    runner.pump_frame()
    picker._show_panel()
    runner.pump_frame()
    _settle_open(runner, picker)
    return runner, window


def _press(runner, key_code: int) -> None:
    runner.dispatch_key(EventType.KEY_DOWN, key_code)


def _render(component):
    """独立 headless 绘制上下文（局部坐标，便于断言焦点环几何）。"""
    ctx = HeadlessGraphicsContext()
    component.render(ctx)
    return ctx


def _focus_ring_rects(ctx):
    """键盘焦点环的外边界（外侧描边，局部坐标）。"""
    return [
        ring_visual_rect(call)
        for call in ring_calls(ctx.find_calls("draw_rectangle"))
        if ring_visual_rect(call).width < 60
    ]


# ==================== DatePicker：日历网格导航 ====================


class TestDatePickerKeyboardNavigation:
    @staticmethod
    def _open(headless_runner, **kwargs):
        picker = DatePicker(**kwargs)
        runner, window = _open(headless_runner, picker)
        calendar = picker._calendar_panel
        assert isinstance(calendar, _KeyboardCalendar)
        return picker, window, runner, calendar

    def test_arrows_move_calendar_focus(self, headless_runner):
        picker, window, runner, calendar = self._open(headless_runner, value="2024-06-15")
        assert calendar.keyboard_focus_date == date(2024, 6, 15)

        _press(runner, _RIGHT)
        assert calendar.keyboard_focus_date == date(2024, 6, 16)
        _press(runner, _DOWN)
        assert calendar.keyboard_focus_date == date(2024, 6, 23)
        _press(runner, _LEFT)
        assert calendar.keyboard_focus_date == date(2024, 6, 22)
        _press(runner, _UP)
        assert calendar.keyboard_focus_date == date(2024, 6, 15)

        # 键盘导航不移动真实焦点：焦点仍在触发器（ESC / 键入语义依赖）
        assert window.focus_manager.get_focused() is picker._trigger_input
        assert picker.panel_visible is True

    def test_arrows_cross_month_and_switch_view(self, headless_runner):
        _picker, _window, runner, calendar = self._open(
            headless_runner, value="2024-06-30"
        )
        _press(runner, _RIGHT)
        assert calendar.keyboard_focus_date == date(2024, 7, 1)
        assert (calendar.view_year, calendar.view_month) == (2024, 7)

        _press(runner, _LEFT)
        assert calendar.keyboard_focus_date == date(2024, 6, 30)
        assert (calendar.view_year, calendar.view_month) == (2024, 6)

    def test_keyboard_focus_ring_visible_and_follows_focus(self, headless_runner):
        _picker, _window, runner, calendar = self._open(
            headless_runner, value="2024-06-15"
        )
        rings = _focus_ring_rects(_render(calendar))
        assert len(rings) == 1
        first = rings[0]
        focus_cell = calendar._cells[calendar._cell_index[calendar.keyboard_focus_date]]
        # 环画在格子内缘：外边界就是格子本身
        assert first.x == pytest.approx(focus_cell.offset_x)
        assert first.y == pytest.approx(focus_cell.offset_y)
        assert first.width == pytest.approx(focus_cell.width)

        _press(runner, _RIGHT)
        runner.pump_frame()
        rings = _focus_ring_rects(_render(calendar))
        assert len(rings) == 1
        moved_cell = calendar._cells[calendar._cell_index[calendar.keyboard_focus_date]]
        assert moved_cell is not focus_cell
        # 焦点环随键盘焦点移动一格（单元格列宽步进）
        assert rings[0].x == pytest.approx(first.x + calendar._cell_w)

    def test_enter_selects_focused_date_and_closes(self, headless_runner):
        changes = []
        picker, window, runner, calendar = self._open(
            headless_runner, value="2024-06-15", on_change=changes.append
        )
        _press(runner, _RIGHT)
        _press(runner, _RIGHT)
        assert calendar.keyboard_focus_date == date(2024, 6, 17)

        _press(runner, _ENTER)

        assert picker.value == "2024-06-17"
        assert changes == ["2024-06-17"]
        assert picker.panel_visible is False
        # 关闭后焦点仍归触发器（面板导航未抢焦点）
        assert window.focus_manager.get_focused() is picker._trigger_input

    def test_enter_on_month_view_switches_view_and_keeps_panel_open(self, headless_runner):
        picker, _window, runner, calendar = self._open(
            headless_runner, value="2024-06-15"
        )
        calendar.set_view_mode("month")
        runner.pump_frame()
        assert calendar.view_mode == "month"
        assert calendar.keyboard_focus_index == 5  # 6 月 = 索引 5

        _press(runner, _RIGHT)
        assert calendar.keyboard_focus_index == 6
        _press(runner, _ENTER)

        assert calendar.view_mode == "date"
        assert calendar.view_month == 7
        assert picker.panel_visible is True

    def test_escape_closes_panel_and_restores_trigger_focus(self, headless_runner):
        picker, window, runner, _calendar = self._open(
            headless_runner, value="2024-06-15"
        )
        assert window.focus_manager.get_focused() is picker._trigger_input

        _press(runner, _ESCAPE)

        assert picker.panel_visible is False
        assert window.focus_manager.get_focused() is picker._trigger_input

    def test_typing_then_enter_keeps_commit_semantics(self, headless_runner):
        """键入态：Enter / 方向键归输入框（既有“Enter 提交键入”不回归）。"""
        picker, _window, runner, calendar = self._open(
            headless_runner, value="2024-06-15"
        )
        # Ctrl+A 全选后覆盖键入（触发器保留既有文本，直接键入会插入到光标处）
        runner.dispatch_key(EventType.KEY_DOWN, 65, ctrl=True)
        runner.type_text("2024-07-01")
        assert picker._edit_dirty is True
        # 合法值实时写回会联动面板（焦点格跟随选中日期），记录键入后的游标
        cursor_after_typing = calendar.keyboard_focus_date

        _press(runner, _RIGHT)
        # 键入态方向键不移动面板键盘焦点（交回输入框移动光标）
        assert calendar.keyboard_focus_date == cursor_after_typing

        _press(runner, _ENTER)
        assert picker.value == "2024-07-01"
        assert picker.panel_visible is False


class TestDatePickerShowTimeKeyboard:
    def test_enter_on_date_confirms_draft_and_closes(self, headless_runner):
        changes = []
        picker = DatePicker(
            show_time=True, value="2024-06-15 13:45:30", on_change=changes.append
        )
        runner, _window = _open(headless_runner, picker)
        calendar = picker._calendar_panel
        assert isinstance(calendar, _KeyboardCalendar)

        _press(runner, _RIGHT)
        _press(runner, _ENTER)

        assert picker.value == "2024-06-16 13:45:30"
        assert changes == ["2024-06-16 13:45:30"]
        assert picker.panel_visible is False


# ==================== TimePicker：时间面板导航 ====================


class TestTimePickerKeyboardNavigation:
    @staticmethod
    def _open(headless_runner, **kwargs):
        picker = TimePicker(**kwargs)
        runner, window = _open(headless_runner, picker)
        return picker, window, runner, picker._time_panel

    def test_up_down_changes_selected_time(self, headless_runner):
        picker, window, runner, panel = self._open(
            headless_runner, value="13:45:30"
        )
        columns = panel.columns
        assert [column.unit for column in columns] == ["hour", "minute", "second"]
        assert picker._kbd_time_column == 0

        _press(runner, _DOWN)
        assert columns[0]._selected == 14
        assert picker._draft_time == dt_time(14, 45, 30)
        assert picker.value == "14:45:30"

        _press(runner, _UP)
        assert columns[0]._selected == 13
        assert picker.value == "13:45:30"

        # ←→ 切换列焦点；↑↓ 作用于当前列
        _press(runner, _RIGHT)
        assert picker._kbd_time_column == 1
        _press(runner, _DOWN)
        assert columns[1]._selected == 46
        assert picker.value == "13:46:30"

        _press(runner, _RIGHT)
        assert picker._kbd_time_column == 2
        _press(runner, _LEFT)
        _press(runner, _LEFT)
        assert picker._kbd_time_column == 0

        assert window.focus_manager.get_focused() is picker._trigger_input
        assert picker.panel_visible is True

    def test_enter_commits_and_closes(self, headless_runner):
        picker, window, runner, _panel = self._open(
            headless_runner, value="13:45:30"
        )
        _press(runner, _DOWN)
        _press(runner, _ENTER)

        assert picker.value == "14:45:30"
        assert picker.panel_visible is False
        assert window.focus_manager.get_focused() is picker._trigger_input

    def test_escape_closes_panel_and_restores_trigger_focus(self, headless_runner):
        picker, window, runner, _panel = self._open(
            headless_runner, value="13:45:30"
        )
        _press(runner, _ESCAPE)

        assert picker.panel_visible is False
        assert window.focus_manager.get_focused() is picker._trigger_input
