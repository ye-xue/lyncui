"""Phase 6.2: 双窗口动画与帧调度互相隔离。

覆盖：
- 每个窗口的 AnimationManager / 帧调度独立：pump A 不推进 B 的动画
- 最小化 B 只挂起 B 的帧循环，A 继续调度并推进动画
- 关闭 B 清理 B 的动画，A 的动画与帧循环不受影响
"""

from lyncui.core.animation import AnimationController
from lyncui.core.events import EventType, WindowEvent, WindowInputEvent
from lyncui.platform.headless import HeadlessMessageLoop, HeadlessRenderer, HeadlessRunner
from lyncui.ui import App, Text


def _make_window(app, title):
    renderer = HeadlessRenderer(width=200, height=120)
    win = app.create_window(
        open=False,
        title=title,
        width=200,
        height=120,
        child=Text(title),
        renderer=renderer,
    )
    runner = HeadlessRunner(win)
    runner.setup()
    app.attach_window(win)
    return win, runner


def _start_animation(win):
    controller = AnimationController(duration=10.0)
    win.animation_manager.register(controller)
    controller.forward()
    return controller


def _minimize(win):
    win.handle_event(WindowInputEvent(EventType.WINDOW_MINIMIZE, WindowEvent()))


def _methods(runner):
    return [call["method"] for call in runner.headless_window.calls]


def test_frame_scheduling_and_animations_are_per_window():
    app = App(quit_on_last_window_closed=False, message_loop=HeadlessMessageLoop())
    win_a, runner_a = _make_window(app, "A")
    win_b, runner_b = _make_window(app, "B")
    ctrl_a = _start_animation(win_a)
    ctrl_b = _start_animation(win_b)

    try:
        # 只驱动 A：A 的动画推进并重新调度，B 完全不动
        for _ in range(3):
            runner_a.pump_frame()

        assert ctrl_a.value > 0.0
        assert ctrl_b.value == 0.0
        assert win_a._frame_scheduled is True
        assert win_b._frame_scheduled is False
        assert win_a.animation_manager.has_active_animations() is True
        assert win_b.animation_manager.has_active_animations() is True
        assert _methods(runner_a).count("schedule_repaint") >= 1
        assert "schedule_repaint" not in _methods(runner_b)

        # 最小化 B：只挂起 B 的帧定时器，A 的帧状态不受影响
        _minimize(win_b)

        assert win_b._animations_paused is True
        assert win_b._frame_scheduled is False
        assert "stop_animation_timer" in _methods(runner_b)
        assert win_a._animations_paused is False

        a_value = ctrl_a.value
        runner_a.pump_frame()
        assert ctrl_a.value > a_value
        assert win_a._frame_scheduled is True

        # 关闭 B：B 的动画被清理，A 继续推进
        win_b.close()

        assert app.windows == (win_a,)
        assert win_b.animation_manager._animatables == []
        assert win_a.animation_manager.has_active_animations() is True

        a_value = ctrl_a.value
        runner_a.pump_frame()
        assert ctrl_a.value > a_value
        assert win_a._frame_scheduled is True
    finally:
        win_a.close()
        win_b.close()
        runner_a.teardown()
        runner_b.teardown()
        app.shutdown()
