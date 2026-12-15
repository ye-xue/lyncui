"""测试事件系统"""

import pytest

from tiny_gui.core.events import (
    CustomEvent,
    Event,
    EventType,
    FocusEvent,
    FocusInputEvent,
    KeyEvent,
    KeyInputEvent,
    ModifiersEvent,
    ModifiersInputEvent,
    MouseEvent,
    MouseInputEvent,
    PaintEvent,
    ScrollEvent,
    ScrollInputEvent,
    WindowEvent,
    WindowInputEvent,
)

# ==================== EventType ====================


def test_event_type_values():
    assert EventType.MOUSE_DOWN is not None
    assert EventType.MOUSE_UP is not None
    assert EventType.MOUSE_CLICK is not None
    assert EventType.KEY_DOWN is not None
    assert EventType.KEY_UP is not None
    assert EventType.FOCUS_IN is not None
    assert EventType.FOCUS_OUT is not None
    assert EventType.PAINT is not None
    assert EventType.CUSTOM is not None
    assert EventType.WINDOW_CLOSE is not None
    assert EventType.WINDOW_RESIZE is not None


# ==================== Event (base) ====================


def test_event_phases():
    assert Event.CAPTURING_PHASE == 1
    assert Event.AT_TARGET == 2
    assert Event.BUBBLING_PHASE == 3


def test_event_stop_propagation():
    event = CustomEvent("test")
    assert event.is_stopped is False
    event.stop_propagation()
    assert event.is_stopped is True


def test_event_prevent_default():
    event = CustomEvent("test")
    assert event.is_handled is False
    event.prevent_default()
    assert event.is_handled is True


def test_event_phase_property():
    event = CustomEvent("test")
    assert event.event_phase == Event.AT_TARGET
    event.event_phase = Event.CAPTURING_PHASE
    assert event.event_phase == Event.CAPTURING_PHASE


def test_event_current_target():
    event = CustomEvent("test")
    assert event.current_target is None
    event.current_target = "some_component"
    assert event.current_target == "some_component"


# ==================== MouseEvent ====================


def test_mouse_event_creation():
    me = MouseEvent(x=100, y=200, button="left")
    assert me.x == 100
    assert me.y == 200
    assert me.button == "left"
    assert me.click_count == 1
    assert me.wheel_delta == 0
    assert me.shift is False
    assert me.ctrl is False


def test_mouse_event_immutable():
    me = MouseEvent(10, 20)

    with pytest.raises(AttributeError):
        me.x = 999


def test_mouse_event_is_left_button():
    assert MouseEvent(0, 0, "left").is_left_button is True
    assert MouseEvent(0, 0, "right").is_left_button is False


def test_mouse_event_is_right_button():
    assert MouseEvent(0, 0, "right").is_right_button is True
    assert MouseEvent(0, 0, "left").is_right_button is False


def test_mouse_event_copy_with():
    me = MouseEvent(10, 20, "left")
    copy = me.copy_with(x=30, button="right")
    assert copy.x == 30
    assert copy.y == 20  # unchanged
    assert copy.button == "right"


def test_mouse_event_wheel_delta():
    me = MouseEvent(0, 0, wheel_delta=120)
    assert me.wheel_delta == 120


def test_mouse_event_modifiers():
    me = MouseEvent(0, 0, shift=True, ctrl=True, alt=True)
    assert me.shift is True
    assert me.ctrl is True
    assert me.alt is True


def test_mouse_event_default_alt_and_copy_with_alt():
    me = MouseEvent(0, 0, alt=True)
    assert me.copy_with(x=1).alt is True
    assert MouseEvent(0, 0).alt is False


# ==================== KeyEvent ====================


def test_key_event_creation():
    ke = KeyEvent(key_code=65, char="A")
    assert ke.key_code == 65
    assert ke.char == "A"
    assert ke.ctrl is False
    assert ke.shift is False
    assert ke.alt is False
    assert ke.repeat is False
    assert ke.is_synthetic is False


def test_key_event_repeat_and_synthetic_flags():
    ke = KeyEvent(65, repeat=True, is_synthetic=True)
    assert ke.repeat is True
    assert ke.is_synthetic is True


def test_key_event_immutable():
    ke = KeyEvent(65)

    with pytest.raises(AttributeError):
        ke.key_code = 999


def test_key_event_key_name():
    assert KeyEvent(13).key_name == "Enter"
    assert KeyEvent(27).key_name == "Escape"
    assert KeyEvent(32).key_name == "Space"
    assert KeyEvent(65).key_name == "A"
    assert KeyEvent(48).key_name == "0"


def test_key_event_is_ctrl_pressed():
    assert KeyEvent(65, ctrl=True).is_ctrl_pressed is True
    assert KeyEvent(65).is_ctrl_pressed is False


def test_key_event_is_shift_pressed():
    assert KeyEvent(65, shift=True).is_shift_pressed is True
    assert KeyEvent(65).is_shift_pressed is False


def test_key_event_character():
    assert KeyEvent(65, char="A").character == "A"
    assert KeyEvent(65).character == "A"  # from key_code
    assert KeyEvent(8).character is None  # Backspace


# ==================== ModifiersEvent ====================


def test_modifiers_event_creation():
    me = ModifiersEvent(ctrl=True, shift=False, alt=True)
    assert me.ctrl is True
    assert me.shift is False
    assert me.alt is True


def test_modifiers_event_immutable():
    me = ModifiersEvent(ctrl=True)

    with pytest.raises(AttributeError):
        me.ctrl = False


def test_modifiers_input_event_type():
    event = ModifiersInputEvent(EventType.MODIFIERS_CHANGED, ModifiersEvent(ctrl=True))
    assert event.type == EventType.MODIFIERS_CHANGED
    assert event.modifiers.ctrl is True


# ==================== WindowEvent ====================


def test_window_event_creation():
    we = WindowEvent(width=800, height=600, x=100, y=50)
    assert we.width == 800
    assert we.height == 600
    assert we.x == 100
    assert we.y == 50


def test_window_event_immutable():
    we = WindowEvent(800, 600)

    with pytest.raises(AttributeError):
        we.width = 1024


def test_window_event_partial():
    we = WindowEvent(width=800)
    assert we.width == 800
    assert we.height is None
    assert we.x is None
    assert we.y is None


# ==================== FocusEvent ====================


def test_focus_event_creation():
    fe = FocusEvent(component="old_comp", related_target="new_comp")
    assert fe.component == "old_comp"
    assert fe.related_target == "new_comp"


# ==================== ScrollEvent ====================


def test_scroll_event_creation():
    se = ScrollEvent(
        scroll_offset=100.0, max_scroll=500.0, viewport_size=200.0, content_size=700.0, direction="horizontal"
    )
    assert se.scroll_offset == 100.0
    assert se.max_scroll == 500.0
    assert se.direction == "horizontal"


# ==================== PaintEvent ====================


def test_paint_event():
    event = PaintEvent()
    assert event.type == EventType.PAINT
    assert not hasattr(event, "get_data")


# ==================== CustomEvent ====================


def test_custom_event():
    event = CustomEvent("my_event", data={"key": "value"})
    assert event.name == "my_event"
    assert event.custom_data == {"key": "value"}
    assert not hasattr(event, "get_data")


# ==================== Typed Event Wrappers ====================


def test_mouse_event_type():
    mouse = MouseEvent(100, 200)
    event = MouseInputEvent(EventType.MOUSE_DOWN, mouse)
    assert event.type == EventType.MOUSE_DOWN
    assert event.mouse.x == 100
    assert event.mouse.y == 200
    assert not hasattr(event, "get_data")


def test_key_event_type():
    key = KeyEvent(65, "A")
    event = KeyInputEvent(EventType.KEY_DOWN, key)
    assert event.type == EventType.KEY_DOWN
    assert event.key.key_code == 65
    assert not hasattr(event, "get_data")


def test_window_event_type():
    win = WindowEvent(800, 600)
    event = WindowInputEvent(EventType.WINDOW_RESIZE, win)
    assert event.type == EventType.WINDOW_RESIZE
    assert event.window.width == 800
    assert not hasattr(event, "get_data")


def test_focus_event_type():
    focus = FocusEvent("old_comp")
    event = FocusInputEvent(EventType.FOCUS_IN, focus)
    assert event.type == EventType.FOCUS_IN
    assert event.focus.component == "old_comp"
    assert not hasattr(event, "get_data")


def test_scroll_event_type():
    scroll = ScrollEvent(scroll_offset=50.0)
    event = ScrollInputEvent(EventType.SCROLL, scroll)
    assert event.type == EventType.SCROLL
    assert event.scroll.scroll_offset == 50.0
    assert not hasattr(event, "get_data")


# ==================== @final 装饰器测试 ====================


def test_mouse_event_is_final():
    """MouseEvent 标记为 @final（类型检查器层面禁止继承）"""
    assert getattr(MouseEvent, "__final__", False) is True


def test_key_event_is_final():
    """KeyEvent 标记为 @final"""
    assert getattr(KeyEvent, "__final__", False) is True
