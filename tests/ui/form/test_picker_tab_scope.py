"""Picker 面板 Tab 焦点作用域（P2 残余 A 回归）。

覆盖 ``DatePicker`` / ``TimePicker`` 面板（``popover`` 非 barrier 浮层）的
Tab 焦点作用域协议：

- 面板打开期间宿主注册焦点作用域；Tab / Shift+Tab 焦点停在触发器 Input
  （面板内无独立可聚焦件），面板保持打开，页面其它可聚焦组件不可达；
- Tab 事件被吞掉，不再下沉到页面（不触发触发器 focus-out 误关面板）；
- ESC / Enter（选中即关闭）/ 外点关闭后作用域清理，Tab 恢复页面顺序；
- Select 下拉不注册作用域（非 Picker 家族不回归）。

均为 headless 测试（``HeadlessRunner``）。
"""

import time

from lyncui.core.events import EventType
from lyncui.ui import Column, DatePicker, Input, Select, TimePicker, Window

_TAB = 9
_ENTER = 13
_ESCAPE = 27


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


def _open(headless_runner, picker):
    """窗口内容顺序：before → picker（触发器）→ after（全部可聚焦 Input）。"""
    before = Input(placeholder="before")
    after = Input(placeholder="after")
    window = Window(
        title="picker-tab-scope",
        width=900,
        height=700,
        child=Column(children=[before, picker, after]),
    )
    runner = headless_runner(window)
    runner.pump_frame()
    picker._show_panel()
    runner.pump_frame()
    _settle_open(runner, picker)
    return before, after, runner, window


def _tab(runner, backward: bool = False) -> None:
    runner.dispatch_key(EventType.KEY_DOWN, _TAB, shift=backward)


# ==================== TimePicker ====================


class TestTimePickerTabScope:
    def test_open_registers_scope_and_tab_stays_on_trigger(self, headless_runner):
        picker = TimePicker(value="13:45:30")
        before, after, runner, window = _open(headless_runner, picker)
        host = window.overlay_host

        assert picker.panel_visible is True
        assert host.focus_scope_root() is picker._overlay
        assert window.focus_manager.get_focused() is picker._trigger_input

        for _ in range(3):
            _tab(runner)
            assert window.focus_manager.get_focused() is picker._trigger_input
            assert picker.panel_visible is True

        # Shift+Tab 同理：（面板作用域内无可聚焦件 → 不移动、不逃逸）
        _tab(runner, backward=True)
        assert window.focus_manager.get_focused() is picker._trigger_input
        assert picker.panel_visible is True
        assert window.focus_manager.get_focused() not in (before, after)

    def test_tab_event_is_swallowed_by_scope(self, headless_runner):
        picker = TimePicker(value="13:45:30")
        _before, _after, runner, window = _open(headless_runner, picker)
        page_key_events = []
        window.overlay_host.base_layer.on(
            EventType.KEY_DOWN, lambda event: page_key_events.append(event)
        )

        _tab(runner)

        # 作用域内无可用目标：Tab 被吞掉，不冒泡到页面 / 内容区
        assert page_key_events == []
        assert picker.panel_visible is True

    def test_escape_closes_panel_and_restores_page_tab_order(self, headless_runner):
        picker = TimePicker(value="13:45:30")
        _before, after, runner, window = _open(headless_runner, picker)
        host = window.overlay_host
        assert host.focus_scope_root() is picker._overlay

        runner.dispatch_key(EventType.KEY_DOWN, _ESCAPE)
        runner.pump_frame()

        assert picker.panel_visible is False
        assert host.focus_scope_root() is None
        assert window.focus_manager.get_focused() is picker._trigger_input

        _tab(runner)
        assert window.focus_manager.get_focused() is after

    def test_enter_commit_closes_panel_and_clears_scope(self, headless_runner):
        picker = TimePicker(value="13:45:30")
        _before, after, runner, window = _open(headless_runner, picker)

        runner.dispatch_key(EventType.KEY_DOWN, _ENTER)
        runner.pump_frame()

        assert picker.panel_visible is False
        assert window.overlay_host.focus_scope_root() is None
        assert window.focus_manager.get_focused() is picker._trigger_input

        _tab(runner)
        assert window.focus_manager.get_focused() is after

    def test_outside_click_closes_panel_and_clears_scope(self, headless_runner):
        picker = TimePicker(value="13:45:30")
        _before, _after, runner, window = _open(headless_runner, picker)
        assert window.overlay_host.focus_scope_root() is picker._overlay

        # 触发框与面板之外（窗口右下角）
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 850, 650)
        runner.pump_frame()

        assert picker.panel_visible is False
        assert window.overlay_host.focus_scope_root() is None


# ==================== DatePicker ====================


class TestDatePickerTabScope:
    def test_open_registers_scope_and_tab_stays_on_trigger(self, headless_runner):
        picker = DatePicker(value="2024-06-15")
        _before, _after, runner, window = _open(headless_runner, picker)

        assert picker.panel_visible is True
        assert window.overlay_host.focus_scope_root() is picker._overlay

        for backward in (False, True, False):
            _tab(runner, backward=backward)
            assert window.focus_manager.get_focused() is picker._trigger_input
            assert picker.panel_visible is True
        # 真实焦点未被面板抢走（面板键盘游标另行驱动）
        assert window.overlay_host.focus_scope_root() is picker._overlay

    def test_escape_clears_scope(self, headless_runner):
        picker = DatePicker(value="2024-06-15")
        _before, after, runner, window = _open(headless_runner, picker)

        runner.dispatch_key(EventType.KEY_DOWN, _ESCAPE)
        runner.pump_frame()
        assert window.overlay_host.focus_scope_root() is None

        _tab(runner)
        assert window.focus_manager.get_focused() is after


# ==================== 非 Picker 家族不回归 ====================


class TestNonPickerDropdownUnchanged:
    def test_select_dropdown_does_not_register_scope(self, headless_runner):
        select = Select(
            options=[{"label": f"选项{i}", "value": f"选项{i}"} for i in range(5)]
        )
        other = Input(placeholder="other")
        window = Window(
            title="select-scope",
            width=400,
            height=300,
            child=Column(children=[select, other]),
        )
        runner = headless_runner(window)
        runner.pump_frame()

        select._open_dropdown()
        runner.pump_frame()

        # Select 下拉不注册焦点作用域：Tab 行为保持现状（不回归）
        assert window.overlay_host.focus_scope_root() is None
        runner.dispatch_key(EventType.KEY_DOWN, _TAB)
        assert window.focus_manager.get_focused() is other
