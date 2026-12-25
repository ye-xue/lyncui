"""Button 焦点接入回归（P1-A 逐组件焦点环参考实现，审计 F-DA-09）。

验证统一焦点环基础设施（``ui/_focus_ring.py``）在真实组件上的接入：
- ``on_mount`` 注册 FocusManager、``on_unmount`` 注销；
- focus-visible 绘制 2px 10% 外环 + 1px primary 边框，未聚焦零绘制；
- ``paint_bounds`` 外扩（视觉外扩不扩大命中）；
- 键盘 Enter / Space 与鼠标点击等价（原生 Event 回调链）。
"""

from unittest.mock import MagicMock

from lyncui.core.events import EventType, KeyEvent, KeyInputEvent
from lyncui.ui import Button, Window
from lyncui.ui._focus_ring import FOCUS_RING_ALPHA, FOCUS_RING_SPREAD


def _mount(headless_runner, child, width=240, height=120):
    window = Window(title="T", width=width, height=height, child=child)
    runner = headless_runner(window)
    ctx = runner.pump_frame()
    return runner, window, ctx


_KEY_CODES = {"enter": 13, "space": 32}


def _press(runner, key_name: str):
    key = KeyEvent(key_code=_KEY_CODES[key_name], char=None)
    event = KeyInputEvent(EventType.KEY_DOWN, key)
    runner.window.handle_event(event)


def test_button_registers_and_unregisters_focus(headless_runner):
    button = Button(text="确定")
    window = Window(title="T", width=240, height=120, child=button)
    runner = headless_runner(window)
    runner.pump_frame()

    assert button in window.focus_manager._focusable_components
    runner.teardown()
    assert button not in window.focus_manager._focusable_components


def _ring_calls(ctx):
    """本次绘制中的统一焦点环（alpha == FOCUS_RING_ALPHA 的描边）。"""
    return [
        call
        for call in ctx.draw_rectangle.call_args_list
        if call.kwargs.get("fill_color") is None
        and call.kwargs.get("border_color") is not None
        and call.kwargs["border_color"].a == FOCUS_RING_ALPHA
    ]


def test_button_paints_focus_ring_only_when_focused(headless_runner):
    button = Button(text="确定")
    _runner, window, _ctx = _mount(headless_runner, button)

    ctx = MagicMock()
    button.render(ctx)
    assert _ring_calls(ctx) == []

    window.focus_manager.request_focus(button)
    ctx = MagicMock()
    button.render(ctx)
    rings = _ring_calls(ctx)
    assert len(rings) == 1
    glow = rings[0]
    # 外侧描边路径外扩 spread/2，外边界仍是 -spread
    assert glow.args[0].x == -FOCUS_RING_SPREAD / 2
    assert glow.kwargs["border_width"] == FOCUS_RING_SPREAD
    # 1px 实色边框通道
    assert any(call.kwargs.get("border_color") is not None for call in ctx.draw_rectangle.call_args_list)


def test_button_paint_bounds_expands_for_focus_ring():
    button = Button(text="确定")
    button.width, button.height = 80, 32
    x, y, w, h = button.paint_bounds()
    assert (x, y) == (-FOCUS_RING_SPREAD, -FOCUS_RING_SPREAD)
    assert (w, h) == (80 + FOCUS_RING_SPREAD * 2, 32 + FOCUS_RING_SPREAD * 2)


def test_button_keyboard_enter_and_space_activate_click(headless_runner):
    clicks = []
    button = Button(text="确定", on_click=lambda e: clicks.append(e))
    runner, window, _ctx = _mount(headless_runner, button)
    window.focus_manager.request_focus(button)

    _press(runner, "enter")
    _press(runner, "space")

    assert len(clicks) == 2
    # 便捷回调收到原生 Event
    assert clicks[0].type == EventType.MOUSE_CLICK


def test_button_keyboard_does_not_activate_when_disabled(headless_runner):
    clicks = []
    button = Button(text="确定", disabled=True, on_click=lambda e: clicks.append(e))
    runner, window, _ctx = _mount(headless_runner, button)

    # 禁用组件不可聚焦（FocusManager 拒绝），直接派发也不得触发
    window.focus_manager.request_focus(button)
    _press(runner, "enter")

    assert clicks == []
