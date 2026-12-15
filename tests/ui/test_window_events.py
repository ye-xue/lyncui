"""窗口事件语义测试（WINDOW_RESIZE / MINIMIZE / MAXIMIZE / RESTORE）

覆盖：
- WINDOW_RESIZE：标记重布局 + 请求重绘（逻辑尺寸与 on_resize 通知由 _on_paint 统一处理，
  事件本身不重复通知）
- WINDOW_MINIMIZE：挂起帧循环（停动画定时器、置挂起标志、清在途帧标记）
- WINDOW_MAXIMIZE / WINDOW_RESTORE：恢复帧循环（有活跃动画时重新调度；无动画不调度）
- 挂起期间即便发生绘制（WM_PAINT），帧循环也不会被重启
- 以上事件均停止传播
"""

from tiny_gui.core.animation import Animatable
from tiny_gui.core.events import EventType, WindowEvent, WindowInputEvent
from tiny_gui.ui import Text, Window


class _ActiveAnim(Animatable):
    """永久活跃的动画桩（驱动 AnimationManager.has_active_animations 为 True）"""

    def is_animation_active(self) -> bool:
        return True


def _win_event(event_type: EventType) -> WindowInputEvent:
    return WindowInputEvent(event_type, WindowEvent())


def _methods_since(headless_window, index: int):
    return [c["method"] for c in headless_window.calls[index:]]


# ==================== WINDOW_RESIZE ====================


class TestWindowResizeEvent:
    def test_resize_marks_relayout_and_requests_repaint(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        win._needs_layout = False

        start = len(runner.headless_window.calls)
        ev = _win_event(EventType.WINDOW_RESIZE)
        win.handle_event(ev)

        assert win._needs_layout is True
        assert "invalidate_rect" in _methods_since(runner.headless_window, start)
        assert ev.is_stopped is True

    def test_resize_event_does_not_duplicate_on_resize_callback(self, headless_runner):
        """WINDOW_RESIZE 只标脏：on_resize 通知仍由 _on_paint 尺寸检测统一触发"""
        calls = []
        win = Window(
            title="T",
            width=400,
            height=300,
            child=Text("hi"),
            on_resize=lambda nw, nh, ow, oh: calls.append((nw, nh)),
        )
        runner = headless_runner(win)
        runner.pump_frame()

        win.handle_event(_win_event(EventType.WINDOW_RESIZE))

        assert calls == []


# ==================== 平台事件优先级 ====================


class TestPlatformEventPriority:
    """平台事件与帧交付同级（HIGH）：同优先级 FIFO，先入队先处理。"""

    def test_platform_event_before_frame_is_handled_first(self):
        win = Window(title="T", width=400, height=300)
        order = []
        win.handle_event = lambda event: order.append("event")  # type: ignore[method-assign]

        win.dispatch_event(_win_event(EventType.WINDOW_RESIZE))
        win.post_frame_callback(lambda: order.append("frame"))
        win.event_loop.process_events()

        assert order == ["event", "frame"]

    def test_pointer_leave_before_frame_is_handled_first(self):
        win = Window(title="T", width=400, height=300)
        order = []
        win.handle_mouse_leave = lambda: order.append("leave")  # type: ignore[method-assign]

        win.on_pointer_leave()
        win.post_frame_callback(lambda: order.append("frame"))
        win.event_loop.process_events()

        assert order == ["leave", "frame"]

    def test_capture_lost_before_frame_is_handled_first(self):
        win = Window(title="T", width=400, height=300)
        order = []
        win.handle_capture_lost = lambda: order.append("capture_lost")  # type: ignore[method-assign]

        win.on_capture_lost()
        win.post_frame_callback(lambda: order.append("frame"))
        win.event_loop.process_events()

        assert order == ["capture_lost", "frame"]


# ==================== WINDOW_MINIMIZE / MAXIMIZE / RESTORE ====================


class TestMinimizePausesFrameLoop:
    def test_minimize_suspends_frame_loop(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()

        start = len(runner.headless_window.calls)
        ev = _win_event(EventType.WINDOW_MINIMIZE)
        win.handle_event(ev)

        assert win._animations_paused is True
        assert win._frame_scheduled is False
        assert "stop_animation_timer" in _methods_since(runner.headless_window, start)
        assert ev.is_stopped is True

    def test_restore_resumes_and_reschedules_with_active_animation(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        anim = _ActiveAnim()
        win.animation_manager.register(anim)
        try:
            win.handle_event(_win_event(EventType.WINDOW_MINIMIZE))

            start = len(runner.headless_window.calls)
            ev = _win_event(EventType.WINDOW_RESTORE)
            win.handle_event(ev)

            assert win._animations_paused is False
            assert win._frame_scheduled is True
            assert "schedule_repaint" in _methods_since(runner.headless_window, start)
            assert ev.is_stopped is True
        finally:
            win.animation_manager.unregister(anim)

    def test_maximize_resumes_frame_loop(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        anim = _ActiveAnim()
        win.animation_manager.register(anim)
        try:
            win.handle_event(_win_event(EventType.WINDOW_MINIMIZE))

            start = len(runner.headless_window.calls)
            win.handle_event(_win_event(EventType.WINDOW_MAXIMIZE))

            assert win._animations_paused is False
            assert "schedule_repaint" in _methods_since(runner.headless_window, start)
        finally:
            win.animation_manager.unregister(anim)

    def test_resume_without_active_animation_does_not_schedule(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()

        win.handle_event(_win_event(EventType.WINDOW_MINIMIZE))
        start = len(runner.headless_window.calls)
        win.handle_event(_win_event(EventType.WINDOW_RESTORE))

        assert win._animations_paused is False
        assert "schedule_repaint" not in _methods_since(runner.headless_window, start)

    def test_paint_while_paused_does_not_restart_frame_loop(self, headless_runner):
        """挂起期间即便发生绘制（WM_PAINT），也不会重新调度动画帧"""
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        anim = _ActiveAnim()
        win.animation_manager.register(anim)
        try:
            win.handle_event(_win_event(EventType.WINDOW_MINIMIZE))

            start = len(runner.headless_window.calls)
            runner.pump_frame()
            runner.pump_frame()

            assert win._animations_paused is True
            assert "schedule_repaint" not in _methods_since(runner.headless_window, start)
        finally:
            win.animation_manager.unregister(anim)
