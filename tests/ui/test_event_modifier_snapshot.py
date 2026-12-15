"""统一约定回归：所有鼠标事件数据对象携带完整修饰键快照（含 alt）。"""

from tiny_gui.core.events import EventType
from tiny_gui.ui import Button, Window


def _mount_button(headless_runner):
    button = Button("Hit")
    window = Window(title="T", width=400, height=300, child=button)
    runner = headless_runner(window)
    runner.pump_frame()
    return runner, window, button


def test_mouse_enter_event_carries_modifier_snapshot(headless_runner):
    runner, _window, button = _mount_button(headless_runner)
    entered = []
    button.on(EventType.MOUSE_ENTER, lambda e: entered.append(e))

    runner.dispatch_mouse(EventType.MOUSE_MOVE, 20, 16, ctrl=True, shift=True, alt=True)

    assert len(entered) == 1
    mouse = entered[0].mouse
    assert (mouse.ctrl, mouse.shift, mouse.alt) == (True, True, True)


def test_synthesized_click_carries_modifier_snapshot(headless_runner):
    runner, _window, button = _mount_button(headless_runner)
    clicks = []
    button.on(EventType.MOUSE_CLICK, lambda e: clicks.append(e))

    runner.dispatch_mouse(EventType.MOUSE_DOWN, 20, 16, alt=True, ctrl=True, shift=True)
    runner.dispatch_mouse(EventType.MOUSE_UP, 20, 16, alt=True, ctrl=True, shift=True)

    assert len(clicks) == 1
    mouse = clicks[0].mouse
    assert (mouse.ctrl, mouse.shift, mouse.alt) == (True, True, True)
