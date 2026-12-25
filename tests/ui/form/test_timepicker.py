import time
from datetime import datetime
from datetime import time as dt_time

import pytest

from lyncui import create_signal
from lyncui.core.events import EventType
from lyncui.ui import BoxConstraints, TimePicker, Window


class TestTimePicker:
    def test_default(self):
        p = TimePicker()
        assert p.value == ""
        assert p.placeholder == "请选择时间"
        assert p.enabled is True
        assert p.panel_visible is False

    def test_with_value(self):
        p = TimePicker(value="13:45:30")
        assert p.value == "13:45:30"

    def test_value_without_seconds_normalized(self):
        p = TimePicker(value="13:45")
        assert p.value == "13:45:00"

    def test_format_12h(self):
        p = TimePicker(value="13:45:30", format="hh:mm:ss A")
        assert p.value == "01:45:30 PM"

    def test_format_python_strftime_compatible(self):
        p = TimePicker(value="13:45:30", format="%H:%M")
        assert p.value == "13:45"

    def test_format_change_updates_value_display(self):
        p = TimePicker(value="13:45:30")
        p.format = "hh:mm A"
        assert p.value == "01:45 PM"
        p.value = "01:45 PM"
        assert p.value == "01:45 PM"

    def test_invalid_value_keeps_previous(self):
        p = TimePicker(value="13:45:30")
        p.value = "不是时间"
        assert p.value == "13:45:30"

    def test_clear_value(self):
        p = TimePicker(value="13:45:30")
        p.value = ""
        assert p.value == ""

    def test_placeholder(self):
        p = TimePicker(placeholder="请选择")
        assert p.placeholder == "请选择"

    def test_size(self):
        small = TimePicker(size="small")
        large = TimePicker(size="large")
        assert small.effective_height < large.effective_height
        assert small.effective_font_size < large.effective_font_size
        # antd 面板尺寸与输入框 size 无关（timeCellHeight 28 / timeColumnWidth 56）
        assert small.effective_column_width == large.effective_column_width == 56

    def test_step_validation(self):
        p = TimePicker(hour_step=0, minute_step=-5, second_step=3)
        assert p.hour_step == 1
        assert p.minute_step == 1
        assert p.second_step == 3

    def test_layout(self):
        p = TimePicker()
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = p.layout(constraints)
        assert w > 0
        assert h > 0
        assert h == p.effective_height

    def test_reactive_value_binding(self):
        value, set_value = create_signal("13:45:30")
        p = TimePicker(value=value)
        assert p.value == "13:45:30"
        set_value("01:02:03")
        assert p.value == "01:02:03"


class TestTimePickerPanel:
    @staticmethod
    def _open(headless_runner, **kwargs):
        picker = TimePicker(**kwargs)
        window = Window(title="T", width=500, height=400, children=[picker])
        runner = headless_runner(window)
        runner.pump_frame()
        picker._show_panel()
        runner.pump_frame()
        _settle_open(runner, picker)
        return picker, window, runner

    def test_open_builds_three_columns(self, headless_runner):
        picker, _, _ = self._open(headless_runner, value="08:00:30")
        assert picker.panel_visible is True
        panel = picker._time_panel
        assert len(panel.columns) == 3
        # 面板子树随浮层挂载（request_repaint 不被挂载守卫吞掉）
        assert picker._panel._is_mounted is True
        assert panel._is_mounted is True

    def test_panel_renders_time_labels(self, headless_runner):
        """回归：TimePanel 为普通 Component，须显式绘制子组件，否则时间列不可见。"""
        picker, _, runner = self._open(headless_runner, value="13:47:39")
        ctx = runner.pump_frame()
        assert picker.panel_visible is True
        assert "47" in ctx.texts()  # 分钟列可见
        assert "39" in ctx.texts()  # 秒列可见

    def test_format_determines_columns(self, headless_runner):
        picker, _, _ = self._open(headless_runner, value="13:45", format="HH:mm")
        panel = picker._time_panel
        assert len(panel.columns) == 2
        assert [c.unit for c in panel.columns] == ["hour", "minute"]

    def test_12h_columns_include_period(self, headless_runner):
        picker, _, _ = self._open(headless_runner, value="13:45", format="hh:mm A")
        panel = picker._time_panel
        assert [c.unit for c in panel.columns] == ["hour", "minute", "period"]
        hour_col = panel.columns[0]
        assert hour_col._selected == 1  # 13:45 → 01 PM
        period_col = panel.columns[2]
        assert period_col._selected == 1

    def test_initial_selection_and_scroll(self, headless_runner):
        picker, _, _ = self._open(headless_runner, value="12:30:45")
        panel = picker._time_panel
        assert panel.columns[0]._selected == 12
        assert panel.columns[1]._selected == 30
        assert panel.columns[2]._selected == 45
        # 选中项自动滚动到可见区域
        hour_list = panel.columns[0]._list
        assert hour_list.scroll_offset > 0

    def test_click_hour_commits_value(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="08:00:30")
        panel = picker._time_panel
        row = panel.columns[0]._rows[10]
        x, y = row.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)
        assert picker.value == "10:00:30"
        # 即时提交后面板保持打开
        assert picker.panel_visible is True

    def test_clicked_value_scrolls_to_column_top(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="08:00:30")
        column = picker._time_panel.columns[0]
        row = column._rows[11]
        x, y = row.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)
        assert picker.value == "11:00:30"
        assert _wait_until(
            runner, lambda: abs(column._list.scroll_offset - 11 * 28) < 1e-6
        )
        assert column._rows[11].offset_y == pytest.approx(0, abs=1e-6)

    def test_click_period_converts_12h(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="01:00:00", format="hh:mm:ss A")
        panel = picker._time_panel
        period_col = panel.columns[3]
        pm_row = period_col._rows[1]
        x, y = pm_row.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)
        assert picker.value == "01:00:00 PM"

    def test_on_change_fires_with_formatted_value(self, headless_runner):
        changes = []
        picker, _, runner = self._open(headless_runner, value="08:00:30", on_change=changes.append)
        panel = picker._time_panel
        row = panel.columns[1]._rows[2]
        x, y = row.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)
        assert changes == ["08:02:30"]

    def test_selection_highlight_moves(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="08:00:30")
        panel = picker._time_panel
        hour_col = panel.columns[0]
        row = hour_col._rows[10]
        x, y = row.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)
        assert hour_col._selected == 10

    def test_wheel_scrolls_column_and_relayouts(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="00:00:00")
        picker._on_time_change(dt_time(0, 0, 0))
        panel = picker._time_panel
        hour_list = panel.columns[0]._list
        assert hour_list.max_scroll > 0
        row0 = panel.columns[0]._rows[0]
        x, y = row0.get_absolute_position()
        runner.dispatch_mouse(EventType.MOUSE_WHEEL, int(x) + 5, int(y) + 5, wheel_delta=-120)
        assert hour_list.scroll_offset > 0
        # 滚动后由正常 layout pass 重排子项 offset（浮层不再手工重布局）
        runner.pump_frame()
        assert panel.columns[0]._rows[0].offset_y < 0

    def test_outside_click_closes_panel(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="08:00:30")
        runner.click(490, 390)
        assert picker.panel_visible is False

    def test_esc_closes_panel(self, headless_runner):
        picker, window, runner = self._open(headless_runner, value="08:00:30")
        assert window.focus_manager.get_focused() is picker._trigger_input
        runner.dispatch_key(EventType.KEY_DOWN, 27)  # Escape
        assert picker.panel_visible is False

    def test_trigger_click_opens_panel(self, headless_runner):
        picker = TimePicker(value="08:00:30")
        window = Window(title="T", width=500, height=400, children=[picker])
        runner = headless_runner(window)
        runner.pump_frame()
        runner.click(20, 10)
        assert picker.panel_visible is True

    def test_disabled_cannot_open(self, headless_runner):
        picker, _, _ = self._open(headless_runner, disabled=True)
        assert picker.panel_visible is False

    def test_format_change_while_open_rebuilds_panel(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="08:00:30")
        picker.format = "hh:mm A"
        runner.pump_frame()
        panel = picker._time_panel
        assert [c.unit for c in panel.columns] == ["hour", "minute", "period"]
        assert picker.panel_visible is True

    def test_hover_highlights_row(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="08:00:30")
        hour_col = picker._time_panel.columns[0]
        row = hour_col._rows[10]
        x, y = row.get_absolute_position()
        runner.dispatch_mouse(EventType.MOUSE_MOVE, int(x) + 5, int(y) + 5)
        assert hour_col._hovered_value == 10

    def test_panel_shows_now_footer(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="08:00:30")
        ctx = runner.pump_frame()
        assert "此刻" in ctx.texts()
        assert "确定" not in ctx.texts()
        assert picker._panel.height == pytest.approx(262)

    def test_show_now_false_hides_footer(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="08:00:30", show_now=False)
        ctx = runner.pump_frame()
        assert "此刻" not in ctx.texts()
        assert picker._panel.height == pytest.approx(224)

    def test_need_confirm_defers_commit(self, headless_runner):
        changes = []
        picker, _, runner = self._open(
            headless_runner, value="08:00:30", need_confirm=True, on_change=changes.append
        )
        ctx = runner.pump_frame()
        assert "确定" in ctx.texts()
        row = picker._time_panel.columns[0]._rows[10]
        x, y = row.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)
        assert picker.value == "10:00:30"
        assert changes == []
        assert picker.panel_visible is True
        picker._on_footer_ok()
        assert changes == ["10:00:30"]
        assert picker.panel_visible is False

    def test_need_confirm_cancel_on_outside_click(self, headless_runner):
        changes = []
        picker, _, runner = self._open(
            headless_runner, value="08:00:30", need_confirm=True, on_change=changes.append
        )
        row = picker._time_panel.columns[0]._rows[10]
        x, y = row.get_absolute_position()
        runner.click(int(x) + 5, int(y) + 5)
        assert picker.value == "10:00:30"
        runner.click(490, 390)
        assert picker.panel_visible is False
        assert picker.value == "08:00:30"
        assert changes == []

    def test_footer_now_updates_value(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="08:00:30")
        picker._footer_now()
        assert picker.value.startswith(datetime.now().strftime("%H:%M"))

    def test_footer_now_link_click_updates_value(self, headless_runner):
        """回归：footer 链接经 on_click(event) 派发，处理函数必须接收 event 参数。"""
        picker, _, runner = self._open(headless_runner, value="01:02:03")
        _settle_open(runner, picker)
        link = picker._panel._children[0].footer._children[1]._children[0]._children[0]
        x, y = link.get_absolute_position()
        runner.click(int(x + link.width / 2), int(y + link.height / 2))
        runner.pump_frame()
        assert picker.value.startswith(datetime.now().strftime("%H:%M"))

    def test_footer_now_link_click_need_confirm_writes_draft(self, headless_runner):
        """回归：need_confirm 下点击“此刻”只写草稿、面板保持打开。"""
        picker, _, runner = self._open(headless_runner, value="01:02:03", need_confirm=True)
        _settle_open(runner, picker)
        link = picker._panel._children[0].footer._children[1]._children[0]._children[0]
        x, y = link.get_absolute_position()
        runner.click(int(x + link.width / 2), int(y + link.height / 2))
        runner.pump_frame()
        assert picker.panel_visible is True
        assert picker._selected_time == dt_time(1, 2, 3)
        picker._on_footer_ok()
        assert picker._selected_time.hour == datetime.now().hour

    def test_panel_fades_out_before_release(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="08:00:30")
        _settle_open(runner, picker)
        picker._hide_panel()
        assert picker.panel_visible is False
        assert picker._overlay.visible is True
        assert picker._overlay.is_closing is True
        assert _wait_until(runner, lambda: not picker._overlay.visible)
        assert picker._overlay.visible is False

    def test_reopen_during_fade_out_reverses_animation(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="08:00:30")
        _settle_open(runner, picker)
        picker._hide_panel()
        assert picker._overlay.is_closing is True
        picker._show_panel()
        runner.pump_frame()
        assert picker.panel_visible is True
        assert picker._overlay.is_closing is False
        assert picker._overlay.visible is True

    def test_closing_panel_is_not_interactive(self, headless_runner):
        picker, _, runner = self._open(headless_runner, value="08:00:30")
        _settle_open(runner, picker)
        row = picker._time_panel.columns[0]._rows[10]
        x, y = row.get_absolute_position()
        picker._hide_panel()
        runner.click(int(x) + 5, int(y) + 5)
        assert picker.value == "08:00:30"

    def test_panel_flips_above_when_near_window_bottom(self, headless_runner):
        from lyncui.ui import Column, SizedBox

        picker = TimePicker(value="08:00:30")
        window = Window(
            title="T",
            width=500,
            height=260,
            children=[Column(children=[SizedBox(height=200), picker])],
        )
        runner = headless_runner(window)
        runner.pump_frame()
        picker._show_panel()
        runner.pump_frame()
        assert picker.panel_visible is True
        # 下方空间不足，面板翻转到触发器上方
        assert picker._panel.offset_y < picker.get_absolute_position()[1]


def _settle_open(runner, picker, timeout: float = 2.0) -> None:
    """确定性推进入场动画到稳定 pose。

    审计批次 2 起选择器入场带 slide / scale 绘制期 pose，命中按 pose 逆变换
    与视觉同源（AGENTS §18）——面板内点击断言必须等 pose 沉降后再交互。
    """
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


def _wait_until(runner, predicate, timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        runner.pump_frame()
        if predicate():
            return True
        time.sleep(0.016)
    return predicate()
