"""窗口键盘状态契约（修饰键快照 / 失焦合成 KEY_UP / 按键 repeat）

覆盖：
- 键盘事件携带修饰键变化时先派发 MODIFIERS_CHANGED
- 窗口失焦时按 LIFO 为仍按下的键合成 KEY_UP（is_synthetic=True），并复位修饰键
- 重复 KEY_DOWN 不产生重复的合成释放；二次失焦不重复合成
- 组件便捷回调 ``on_modifiers_changed`` 可接收事件
"""

from tiny_gui.core.events import (
    EventType,
    KeyEvent,
    KeyInputEvent,
    WindowEvent,
    WindowInputEvent,
)
from tiny_gui.ui import Button, Window


def _setup(headless_runner):
    button = Button("K")
    window = Window(title="T", width=400, height=300, child=button)
    runner = headless_runner(window)
    runner.pump_frame()
    window.focus_manager.request_focus(button)
    return runner, window, button


def _blur(window):
    window.handle_event(WindowInputEvent(EventType.WINDOW_BLUR, WindowEvent()))


class TestModifiersChanged:
    def test_modifiers_event_precedes_key_event_and_only_fires_on_change(self, headless_runner):
        runner, window, button = _setup(headless_runner)
        order = []
        mods = []
        button.on(EventType.MODIFIERS_CHANGED, lambda e: order.append(("mod", e.modifiers.ctrl)))
        button.on(EventType.KEY_DOWN, lambda e: order.append(("key", e.key.ctrl)))
        button.on(EventType.MODIFIERS_CHANGED, lambda e: mods.append(e.modifiers.ctrl))

        runner.dispatch_key(EventType.KEY_DOWN, 83, ctrl=True)
        runner.dispatch_key(EventType.KEY_UP, 83, ctrl=True)
        runner.dispatch_key(EventType.KEY_UP, 17, ctrl=False)

        # 一次 ctrl 从无到有，一次从有到无；同状态不重复派发
        assert mods == [True, False]
        assert order[:2] == [("mod", True), ("key", True)]

    def test_on_modifiers_changed_convenience_callback(self, headless_runner):
        received = []
        button = Button("K", on_modifiers_changed=lambda e: received.append(e.modifiers.alt))
        window = Window(title="T", width=400, height=300, child=button)
        runner = headless_runner(window)
        runner.pump_frame()
        window.focus_manager.request_focus(button)

        runner.dispatch_key(EventType.KEY_DOWN, 65, alt=True)

        assert received == [True]


class TestFocusLossKeyboardCleanup:
    def test_blur_synthesizes_key_up_lifo_and_keeps_focus(self, headless_runner):
        runner, window, button = _setup(headless_runner)
        key_ups = []
        button.on(EventType.KEY_UP, lambda e: key_ups.append(e))

        runner.dispatch_key(EventType.KEY_DOWN, 65)
        runner.dispatch_key(EventType.KEY_DOWN, 66)
        runner.dispatch_key(EventType.KEY_DOWN, 65)  # 重复按下（如自动重复）不增加条目
        _blur(window)

        assert [e.key.key_code for e in key_ups] == [66, 65]
        assert all(e.key.is_synthetic for e in key_ups)
        assert all(e.key.repeat is False for e in key_ups)
        assert window.focus_manager.get_focused_component() is button

        _blur(window)
        assert [e.key.key_code for e in key_ups] == [66, 65]

    def test_blur_resets_modifiers_and_emits_changed(self, headless_runner):
        runner, window, button = _setup(headless_runner)
        mods = []
        button.on(EventType.MODIFIERS_CHANGED, lambda e: mods.append((e.modifiers.ctrl, e.modifiers.alt)))
        key_ups = []
        button.on(EventType.KEY_UP, lambda e: key_ups.append(e))

        runner.dispatch_key(EventType.KEY_DOWN, 83, ctrl=True, alt=True)
        _blur(window)

        assert mods == [(True, True), (False, False)]
        assert len(key_ups) == 1
        assert key_ups[0].key.is_synthetic is True

        # 失焦后无按键状态残留：后续普通按键的默认修饰键快照不再触发变化事件
        runner.dispatch_key(EventType.KEY_UP, 83)
        assert mods == [(True, True), (False, False)]

    def test_repeat_flag_preserved_on_key_event(self, headless_runner):
        runner, window, button = _setup(headless_runner)
        received = []
        button.on(EventType.KEY_DOWN, lambda e: received.append(e.key.repeat))

        window.handle_event(
            KeyInputEvent(EventType.KEY_DOWN, KeyEvent(key_code=65, repeat=True))
        )
        window.handle_event(
            KeyInputEvent(EventType.KEY_DOWN, KeyEvent(key_code=65, repeat=False))
        )

        assert received == [True, False]
