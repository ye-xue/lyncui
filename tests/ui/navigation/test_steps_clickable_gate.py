"""Steps 可点击闸门回归（审计「Steps 无 on_change 时点击仍切换」）。

已确认语义（2026-12-02）：
- 未配置 ``on_change`` 的 Steps 是纯展示组件：点击不切换 ``current``、不请求
  焦点、不显示 hover 反馈，光标保持箭头；
- 配置 ``on_change`` 且未 disabled 时行为不变：hover 显示 HAND，点击切换并回调；
- disabled 不响应点击 / 不抢焦点；
- 程序化 ``next`` / ``prev`` / ``reset`` / ``current=`` API 不依赖 ``on_change``。

F-NAV-27 的 hover 反馈闸门（``_hover_feedback_enabled``）同时作为可交互闸门。
"""

from lyncui.core.events import EventType, MouseEvent, MouseInputEvent
from lyncui.platform.headless import HeadlessRunner
from lyncui.platform.window import CursorType
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Steps, Window
from lyncui.ui.navigation.steps import StepItem


def _steps(**kwargs):
    return Steps(
        items=[StepItem("one"), StepItem("two"), StepItem("three")],
        **kwargs,
    )


def _mount(steps, width=640, height=160):
    window = Window(title="Steps gate", width=width, height=height, children=[steps])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    return window, runner


def _step_center(steps, index):
    """步骤 index 的窗口客户区坐标（水平布局：每步等分宽度）。"""
    step_w = steps.width / len(steps.items)
    abs_x, abs_y = steps.get_absolute_position()
    return abs_x + step_w * index + step_w / 2, abs_y + step_w / 4


def _move_mouse_to_step(runner, steps, index):
    runner.move_mouse(int(_step_center(steps, index)[0]), int(_step_center(steps, index)[1]))
    return runner.pump_frame()


def _click_step(runner, steps, index):
    x, y = _step_center(steps, index)
    runner.click(int(x), int(y))


def _title_color(ctx, text):
    for call in ctx.calls:
        if call.get("method") == "draw_text" and call.get("text") == text:
            return call["color"]
    raise AssertionError(f"未绘制标题 {text!r}")


class TestStepsWithoutOnChangeIsNotClickable:
    """无 on_change = 纯展示：不切换 / 不聚焦 / 箭头光标 / 无 hover。"""

    def test_click_does_not_switch_or_focus(self):
        steps = _steps(current=0)
        window, runner = _mount(steps)
        try:
            _click_step(runner, steps, 2)
            assert steps.current == 0
            assert steps._focus_index == 0
            assert steps.is_focused() is False
            assert window.focus_manager.get_focused() is None
        finally:
            runner.teardown()

    def test_mouse_move_keeps_arrow_cursor_and_no_hover(self):
        steps = _steps()
        _, runner = _mount(steps)
        try:
            ctx = _move_mouse_to_step(runner, steps, 1)
            assert steps._hovered_step == -1
            assert runner.headless_window.cursor == CursorType.ARROW
            # 标题均保持普通文本色（无 primary hover 反馈）
            theme = theme_manager.current_theme
            assert _title_color(ctx, "one") == theme.text
            assert _title_color(ctx, "two") == theme.text
            assert _title_color(ctx, "three") == theme.text
        finally:
            runner.teardown()

    def test_removing_on_change_at_runtime_disables_click(self):
        changes = []
        steps = _steps(on_change=changes.append)
        _, runner = _mount(steps)
        try:
            steps.on_change = None
            _click_step(runner, steps, 2)
            assert steps.current == 0
            assert changes == []
            assert steps._hover_feedback_enabled is False
        finally:
            runner.teardown()


class TestStepsClickableWithOnChange:
    """存在 on_change 且未 disabled：点击仍切换并回调，hover 仍显示 HAND。"""

    def test_click_switches_and_calls_back(self):
        changes = []
        steps = _steps(on_change=changes.append)
        window, runner = _mount(steps)
        try:
            _click_step(runner, steps, 2)
            assert steps.current == 2
            assert changes == [2]
            assert window.focus_manager.get_focused() is steps
            # 重复点击当前步骤：幂等，不重复回调
            _click_step(runner, steps, 2)
            assert changes == [2]
        finally:
            runner.teardown()

    def test_hover_shows_hand_cursor_and_primary_title(self):
        steps = _steps(on_change=lambda index: None)
        _, runner = _mount(steps)
        try:
            ctx = _move_mouse_to_step(runner, steps, 1)
            assert steps._hovered_step == 1
            assert runner.headless_window.cursor == CursorType.HAND
            assert _title_color(ctx, "two") == theme_manager.current_theme.primary
        finally:
            runner.teardown()


class TestStepsDisabled:
    """disabled：点击 / 光标 / 焦点全部不响应（即使配置了 on_change）。"""

    def test_disabled_click_does_not_switch_or_focus(self):
        changes = []
        steps = _steps(on_change=changes.append, disabled=True)
        window, runner = _mount(steps)
        try:
            _click_step(runner, steps, 1)
            assert steps.current == 0
            assert changes == []
            assert window.focus_manager.get_focused() is None
        finally:
            runner.teardown()

    def test_disabled_mouse_move_keeps_arrow_cursor(self):
        steps = _steps(on_change=lambda index: None, disabled=True)
        _, runner = _mount(steps)
        try:
            runner.move_mouse(int(_step_center(steps, 1)[0]), int(_step_center(steps, 1)[1]))
            runner.pump_frame()
            assert steps._hovered_step == -1
            assert runner.headless_window.cursor == CursorType.ARROW
        finally:
            runner.teardown()


class TestStepsProgrammaticApi:
    """程序化 API 不依赖 on_change（不经过鼠标点击闸门）。"""

    def test_next_prev_reset_without_on_change(self):
        steps = _steps()
        assert steps.current == 0
        steps.next()
        assert steps.current == 1
        steps.next()
        assert steps.current == 2
        steps.next()
        assert steps.current == 2
        steps.prev()
        assert steps.current == 1
        steps.reset()
        assert steps.current == 0

    def test_current_setter_without_on_change(self):
        steps = _steps()
        steps.current = 2
        assert steps.current == 2
        steps.current = 99
        assert steps.current == 2
        steps.current = -1
        assert steps.current == 0


class TestStepsMouseDownHandlerDirect:
    """直接调用 handler：闸门早于坐标解析，负坐标 / 无 mouse 事件均安全。"""

    def test_no_on_change_returns_before_geometry(self):
        steps = _steps()
        event = MouseInputEvent(EventType.MOUSE_DOWN, MouseEvent(300, 10))
        event.target = steps
        event.current_target = steps
        steps.layout(BoxConstraints.tight(480, 60))
        steps._handle_mouse_down(event)
        assert steps.current == 0

    def test_negative_local_coordinates_still_guarded_when_clickable(self):
        steps = _steps(current=2, on_change=lambda index: None)
        event = MouseInputEvent(EventType.MOUSE_DOWN, MouseEvent(-3, -3))
        event.target = steps
        event.current_target = steps
        steps.layout(BoxConstraints.tight(480, 60))
        steps._handle_mouse_down(event)
        assert steps.current == 2
