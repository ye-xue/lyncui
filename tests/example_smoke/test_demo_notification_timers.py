"""demo_notification：堆叠展开（hover）暂停自动关闭，移出后按剩余时间继续。"""

from examples.feedback import demo_notification
from lyncui.core.animation import AnimationFrame
from lyncui.core.events import EventType, MouseEvent, MouseInputEvent
from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import BoxConstraints


class _TimerClock:
    def __init__(self, window, monkeypatch):
        self.now = 0
        self.next_id = 0
        self.pending = {}
        self.callbacks = {}
        monkeypatch.setattr(window.timer_manager, "set_timer", self.set_timer)
        monkeypatch.setattr(window.timer_manager, "kill_timer", self.kill_timer)
        monkeypatch.setattr(window.timer_manager, "get_remaining_time_ms", self.remaining)

    def set_timer(self, callback, interval_ms):
        self.next_id += 1
        tid = self.next_id
        self.pending[tid] = self.now + interval_ms
        self.callbacks[tid] = callback
        return tid

    def kill_timer(self, tid):
        self.pending.pop(tid, None)

    def remaining(self, tid):
        deadline = self.pending.get(tid)
        return deadline - self.now if deadline is not None and deadline > self.now else None

    def advance(self, ms):
        self.now += ms
        for tid, deadline in list(self.pending.items()):
            if deadline <= self.now and tid in self.pending:
                del self.pending[tid]
                self.callbacks[tid]()


def _find_button(root, text):
    stack = [root]
    while stack:
        node = stack.pop()
        if getattr(node, "text", None) == text and callable(getattr(node, "on_click", None)):
            return node
        stack.extend(getattr(node, "_children", []))
    return None


def _step(view, seconds):
    for item in view.items:
        if item.motion is not None:
            item.motion.controller.on_animation_frame(AnimationFrame(seconds, seconds))
    view.layout(BoxConstraints(0, 800, 0, 450))


def _hover(view):
    latest = view.items[-1]
    geometry = view._layouts[latest]
    event = MouseInputEvent(
        EventType.MOUSE_MOVE, MouseEvent(x=geometry.paint_x + 100, y=geometry.paint_y + 20)
    )
    event.current_target = view
    view._handle_mouse_move(event)


def test_stack_expand_pauses_and_resumes_auto_close(headless_runner, monkeypatch):
    window = demo_notification.create_demo_window()
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    clock = _TimerClock(window, monkeypatch)

    button = _find_button(window, "3秒")
    for _ in range(4):
        button.on_click(None)
        runner.pump_frame()

    view = window.notification.view
    items = window.notification.items
    assert len(items) == 4
    assert all(item.timer_id is not None for item in items)
    assert view._collapsed(view._active_items())

    clock.advance(1000)
    _hover(view)
    assert all(item.remaining_ms is not None for item in items)
    _step(view, 0.3)
    assert not view._collapsed(view._active_items())

    view._handle_mouse_leave(None)
    assert all(item.remaining_ms is None for item in items)

    clock.advance(3500)
    assert window.notification.items == []
    _step(view, 0.3)
    _step(view, 0.3)
    assert view.items == []
