"""测试键盘/鼠标快捷键绑定系统"""

from unittest.mock import MagicMock

from lyncui.core.events import EventType, KeyEvent, KeyInputEvent, MouseEvent, MouseInputEvent
from lyncui.ui.core import BoxConstraints, Component
from lyncui.ui.shortcuts import Actions, Shortcut, Shortcuts


class _MockChild(Component):
    def __init__(self, preferred_w=50, preferred_h=50):
        super().__init__()
        self._pref_w = preferred_w
        self._pref_h = preferred_h
        self.render_calls = 0

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints: BoxConstraints):
        self._intrinsic_size = constraints.constrain(self._pref_w, self._pref_h)
        self.width, self.height = self._intrinsic_size
        return self._intrinsic_size

    def render(self, ctx):
        self.render_calls += 1


class _MockKeyData:
    def __init__(self, key_name, ctrl=False, shift=False, alt=False):
        self.key_name = key_name
        self.ctrl = ctrl
        self.shift = shift
        self.alt = alt


class _MockKeyEvent(KeyInputEvent):
    def __init__(self, key_name="", ctrl=False, shift=False, alt=False):
        # 根据按键名反推 key_code，让 key_name 属性正确工作
        key_code = self._name_to_code(key_name)
        key_data = KeyEvent(key_code=key_code, ctrl=ctrl, shift=shift, alt=alt)
        super().__init__(EventType.KEY_DOWN, key_data)
        self._stopped = False

    @staticmethod
    def _name_to_code(name):
        mapping = {
            "S": 83,
            "s": 83,
            "O": 79,
            "o": 79,
            "C": 67,
            "c": 67,
            "X": 88,
            "x": 88,
            "A": 65,
            "a": 65,
            "F": 70,
            "f": 70,
            "F1": 112,
            "Delete": 46,
            "Escape": 27,
            "Enter": 13,
            "Tab": 9,
            "Space": 32,
            "Backspace": 8,
        }
        # 数字键
        if name and len(name) == 1 and name.isdigit():
            return 48 + int(name)
        return mapping.get(name, 0)

    def stop_propagation(self):
        self._stopped = True


class TestShortcut:
    def test_structured_constructor(self):
        sc = Shortcut(ctrl=True, key="S")
        assert sc.ctrl is True
        assert sc.shift is False
        assert sc.alt is False
        assert sc.key == "S"

    def test_shift_alt_constructor(self):
        sc = Shortcut(shift=True, alt=True, key="A")
        assert sc.ctrl is False
        assert sc.shift is True
        assert sc.alt is True
        assert sc.key == "A"

    def test_string_single_key(self):
        sc = Shortcut(key="s")
        assert sc.ctrl is False
        assert sc.shift is False
        assert sc.alt is False
        assert sc.key == "S"

    def test_string_ctrl_s(self):
        sc = Shortcut(key="ctrl+s")
        assert sc.ctrl is True
        assert sc.shift is False
        assert sc.alt is False
        assert sc.key == "S"

    def test_string_ctrl_shift_s(self):
        sc = Shortcut(key="ctrl+shift+s")
        assert sc.ctrl is True
        assert sc.shift is True
        assert sc.alt is False
        assert sc.key == "S"

    def test_string_alt_enter(self):
        sc = Shortcut(key="alt+enter")
        assert sc.alt is True
        assert sc.key == "Enter"

    def test_string_ctrl_o(self):
        sc = Shortcut(key="ctrl+o")
        assert sc.ctrl is True
        assert sc.key == "O"

    def test_string_function_key(self):
        sc = Shortcut(key="f1")
        assert sc.key == "F1"

    def test_string_arrow_up(self):
        sc = Shortcut(key="arrowup")
        assert sc.key == "ArrowUp"

    def test_string_arrow_down(self):
        sc = Shortcut(key="arrowdown")
        assert sc.key == "ArrowDown"

    def test_string_escape(self):
        sc = Shortcut(key="escape")
        assert sc.key == "Escape"

    def test_string_tab(self):
        sc = Shortcut(key="tab")
        assert sc.key == "Tab"

    def test_string_backspace(self):
        sc = Shortcut(key="backspace")
        assert sc.key == "Backspace"

    def test_string_delete(self):
        sc = Shortcut(key="delete")
        assert sc.key == "Delete"

    def test_string_space(self):
        sc = Shortcut(key="space")
        assert sc.key == "Space"

    def test_matches_exact(self):
        sc = Shortcut(ctrl=True, key="S")
        event = _MockKeyEvent(key_name="S", ctrl=True)
        assert sc.matches(event) is True

    def test_matches_case_insensitive(self):
        sc = Shortcut(ctrl=True, key="S")
        event = _MockKeyEvent(key_name="s", ctrl=True)
        assert sc.matches(event) is True

    def test_matches_false_wrong_key(self):
        sc = Shortcut(ctrl=True, key="S")
        event = _MockKeyEvent(key_name="X", ctrl=True)
        assert sc.matches(event) is False

    def test_matches_false_wrong_modifier(self):
        sc = Shortcut(ctrl=True, key="S")
        event = _MockKeyEvent(key_name="S", ctrl=False)
        assert sc.matches(event) is False

    def test_matches_false_extra_modifier(self):
        sc = Shortcut(ctrl=True, key="S")
        event = _MockKeyEvent(key_name="S", ctrl=True, shift=True)
        assert sc.matches(event) is False

    def test_matches_no_key_data(self):
        sc = Shortcut(ctrl=True, key="S")
        event = _MockKeyEvent(key_name="")
        assert sc.matches(event) is False

    def test_matches_no_key_attr(self):
        sc = Shortcut(ctrl=True, key="S")
        mock = MagicMock()
        del mock.key
        assert sc.matches(mock) is False

    def test_equality(self):
        a = Shortcut(ctrl=True, key="S")
        b = Shortcut(key="ctrl+s")
        assert a == b

    def test_inequality(self):
        a = Shortcut(ctrl=True, key="S")
        b = Shortcut(key="ctrl+o")
        assert a != b

    def test_not_equal_to_other_type(self):
        sc = Shortcut(ctrl=True, key="S")
        assert sc != "ctrl+s"

    def test_hash_consistent(self):
        a = Shortcut(ctrl=True, key="S")
        b = Shortcut(key="ctrl+s")
        assert hash(a) == hash(b)

    def test_repr(self):
        sc = Shortcut(ctrl=True, key="S")
        assert repr(sc) == "Ctrl+S"

    def test_repr_shift_alt(self):
        sc = Shortcut(shift=True, alt=True, key="X")
        rep = repr(sc)
        assert "Shift" in rep
        assert "Alt" in rep
        assert "X" in rep

    def test_string_with_shift_and_alt(self):
        sc = Shortcut(key="shift+alt+f")
        assert sc.shift is True
        assert sc.alt is True
        assert sc.key == "F"

    def test_number_key(self):
        sc = Shortcut(ctrl=True, key="1")
        assert sc.key == "1"

    def test_string_number_key(self):
        sc = Shortcut(key="ctrl+2")
        assert sc.ctrl is True
        assert sc.key == "2"


class TestShortcutsComponent:
    def test_default_state(self):
        s = Shortcuts()
        assert s._shortcuts == {}
        assert s._child is None

    def test_with_shortcuts_and_child(self):
        _MockChild()
        actions_called = []
        actions = Actions(actions={"save": lambda: actions_called.append(True)})
        s = Shortcuts(
            shortcuts={Shortcut(ctrl=True, key="S"): "save"},
            child=actions,
        )
        assert Shortcut(ctrl=True, key="S") in s._shortcuts
        assert s._child is actions

    def test_get_preferred_size_from_child(self):
        child = _MockChild(200, 100)
        s = Shortcuts(child=child)
        assert s.get_preferred_size() == (200, 100)

    def test_get_preferred_size_no_child(self):
        s = Shortcuts()
        assert s.get_preferred_size() == (0, 0)

    def test_layout_passthrough(self):
        child = _MockChild(150, 80)
        s = Shortcuts(child=child)
        constraints = BoxConstraints(min_width=0, max_width=300, min_height=0, max_height=300)
        s.layout(constraints)
        assert child.width == 150
        assert child.height == 80

    def test_match_triggers_action(self):
        actions_called = []
        child = _MockChild()
        actions = Actions(actions={"copy": lambda: actions_called.append(True)}, child=child)
        s = Shortcuts(
            shortcuts={Shortcut(ctrl=True, key="C"): "copy"},
        )
        child.parent = s
        s._children = [child]
        s._child = child
        actions.parent = child
        child._children = [actions]

        s.parent = actions

        event = _MockKeyEvent(key_name="C", ctrl=True)
        s._handle_event(event)

        assert len(actions_called) == 1
        assert event._stopped is True

    def test_no_match_does_nothing(self):
        actions = Actions(actions={"save": lambda: None})
        child = _MockChild()
        actions._child = child
        child.parent = actions
        s = Shortcuts(
            shortcuts={Shortcut(ctrl=True, key="S"): "save"},
        )
        child.parent = s
        child._children = [actions]
        s._children = [child]
        s._child = child
        s.parent = actions

        event = _MockKeyEvent(key_name="X", ctrl=True)
        s._handle_event(event)
        assert event._stopped is False

    def test_match_no_actions_component(self):
        child = _MockChild()
        s = Shortcuts(shortcuts={Shortcut(ctrl=True, key="S"): "save"}, child=child)

        event = _MockKeyEvent(key_name="S", ctrl=True)
        s._handle_event(event)

    def test_match_action_not_found(self):
        actions = Actions(actions={"other": lambda: None})
        child = _MockChild()
        s = Shortcuts(
            shortcuts={Shortcut(ctrl=True, key="S"): "save"},
            child=child,
        )
        child.parent = s
        actions.parent = child
        s._children = [child]
        child._children = [actions]
        s.parent = actions

        event = _MockKeyEvent(key_name="S", ctrl=True)
        s._handle_event(event)

    def test_find_actions_walks_up_tree(self):
        grandchild = _MockChild()
        actions = Actions(actions={"delete": lambda: None}, child=grandchild)
        child = _MockChild()
        s = Shortcuts(shortcuts={Shortcut(key="Delete"): "delete"}, child=child)
        child.parent = s
        actions.parent = s.parent
        s._children = [child]

    def test_action_exception_caught(self):
        def bad_action():
            raise RuntimeError("boom")

        actions = Actions(actions={"crash": bad_action})
        child = _MockChild()
        s = Shortcuts(
            shortcuts={Shortcut(key="F1"): "crash"},
            child=child,
        )
        child.parent = s
        actions.parent = child
        s._children = [child]
        child._children = [actions]
        s.parent = actions

        event = _MockKeyEvent(key_name="F1")
        s._handle_event(event)


class TestActionsComponent:
    def test_default_state(self):
        a = Actions()
        assert a._actions == {}
        assert a._child is None

    def test_with_actions(self):
        called = []
        a = Actions(actions={"test": lambda: called.append(True)})
        assert "test" in a._actions
        a._actions["test"]()
        assert len(called) == 1

    def test_with_child(self):
        child = _MockChild()
        a = Actions(actions={"x": lambda: None}, child=child)
        assert a._child is child
        assert child.parent is a

    def test_get_preferred_size_from_child(self):
        child = _MockChild(300, 200)
        a = Actions(child=child)
        assert a.get_preferred_size() == (300, 200)

    def test_get_preferred_size_no_child(self):
        a = Actions()
        assert a.get_preferred_size() == (0, 0)

    def test_layout_passthrough(self):
        child = _MockChild(120, 60)
        a = Actions(child=child)
        constraints = BoxConstraints(min_width=0, max_width=400, min_height=0, max_height=400)
        a.layout(constraints)
        assert child.width == 120
        assert child.height == 60


class _MockMouseData:
    def __init__(self, button="left", ctrl=False, shift=False, wheel_delta=0, wheel_delta_horizontal=0):
        self.button = button
        self.ctrl = ctrl
        self.shift = shift
        self.wheel_delta = wheel_delta
        self.wheel_delta_horizontal = wheel_delta_horizontal


class _MockMouseEvent(MouseInputEvent):
    def __init__(self, event_type=EventType.MOUSE_CLICK, button="left", ctrl=False, shift=False, wheel_delta=0):
        mouse_data = MouseEvent(x=0, y=0, button=button, ctrl=ctrl, shift=shift, wheel_delta=wheel_delta)
        super().__init__(event_type, mouse_data)
        self._stopped = False

    def stop_propagation(self):
        self._stopped = True


class TestShortcutMouse:
    def test_mouse_structured_constructor(self):
        sc = Shortcut(mouse="middle")
        assert sc.mouse == "middle"
        assert sc.key == ""
        assert sc.is_mouse_shortcut is True
        assert sc.is_double_click is False
        assert sc.is_wheel is False

    def test_mouse_with_ctrl(self):
        sc = Shortcut(ctrl=True, mouse="left")
        assert sc.ctrl is True
        assert sc.mouse == "left"
        assert sc.is_mouse_shortcut is True

    def test_mouse_double_click(self):
        sc = Shortcut(mouse="double_left")
        assert sc.mouse == "double_left"
        assert sc.is_double_click is True
        assert sc.is_wheel is False
        assert sc.mouse_button == "left"

    def test_mouse_double_right(self):
        sc = Shortcut(mouse="double_right")
        assert sc.is_double_click is True
        assert sc.mouse_button == "right"

    def test_mouse_wheel_up(self):
        sc = Shortcut(mouse="wheel_up")
        assert sc.mouse == "wheel_up"
        assert sc.is_wheel is True
        assert sc.is_double_click is False

    def test_mouse_wheel_down(self):
        sc = Shortcut(mouse="wheel_down")
        assert sc.is_wheel is True

    def test_ctrl_wheel_down(self):
        sc = Shortcut(ctrl=True, mouse="wheel_down")
        assert sc.ctrl is True
        assert sc.is_wheel is True

    def test_string_mouse_middle(self):
        sc = Shortcut(key="middle")
        assert sc.mouse == "middle"
        assert sc.key == ""
        assert sc.is_mouse_shortcut is True

    def test_string_ctrl_left(self):
        sc = Shortcut(key="ctrl+left")
        assert sc.ctrl is True
        assert sc.mouse == "left"
        assert sc.is_mouse_shortcut is True

    def test_string_double_left(self):
        sc = Shortcut(key="double_left")
        assert sc.mouse == "double_left"
        assert sc.is_double_click is True

    def test_string_wheel_up(self):
        sc = Shortcut(key="wheel_up")
        assert sc.mouse == "wheel_up"
        assert sc.is_wheel is True

    def test_string_ctrl_wheel_down(self):
        sc = Shortcut(key="ctrl+wheel_down")
        assert sc.ctrl is True
        assert sc.mouse == "wheel_down"
        assert sc.is_wheel is True

    def test_mouse_matches_click(self):
        sc = Shortcut(mouse="middle")
        event = _MockMouseEvent(event_type=EventType.MOUSE_CLICK, button="middle")
        assert sc.matches(event) is True

    def test_mouse_matches_ctrl_click(self):
        sc = Shortcut(ctrl=True, mouse="left")
        event = _MockMouseEvent(event_type=EventType.MOUSE_CLICK, button="left", ctrl=True)
        assert sc.matches(event) is True

    def test_mouse_no_match_wrong_button(self):
        sc = Shortcut(mouse="middle")
        event = _MockMouseEvent(event_type=EventType.MOUSE_CLICK, button="left")
        assert sc.matches(event) is False

    def test_mouse_no_match_wrong_ctrl(self):
        sc = Shortcut(ctrl=True, mouse="left")
        event = _MockMouseEvent(event_type=EventType.MOUSE_CLICK, button="left", ctrl=False)
        assert sc.matches(event) is False

    def test_double_click_matches(self):
        sc = Shortcut(mouse="double_left")
        event = _MockMouseEvent(event_type=EventType.MOUSE_DOUBLE_CLICK, button="left")
        assert sc.matches(event) is True

    def test_double_click_no_match_click_event(self):
        sc = Shortcut(mouse="double_left")
        event = _MockMouseEvent(event_type=EventType.MOUSE_CLICK, button="left")
        assert sc.matches(event) is False

    def test_wheel_up_matches(self):
        sc = Shortcut(mouse="wheel_up")
        event = _MockMouseEvent(event_type=EventType.MOUSE_WHEEL, wheel_delta=120)
        assert sc.matches(event) is True

    def test_wheel_down_matches(self):
        sc = Shortcut(mouse="wheel_down")
        event = _MockMouseEvent(event_type=EventType.MOUSE_WHEEL, wheel_delta=-120)
        assert sc.matches(event) is True

    def test_wheel_up_no_match_down(self):
        sc = Shortcut(mouse="wheel_up")
        event = _MockMouseEvent(event_type=EventType.MOUSE_WHEEL, wheel_delta=-120)
        assert sc.matches(event) is False

    def test_wheel_down_no_match_up(self):
        sc = Shortcut(mouse="wheel_down")
        event = _MockMouseEvent(event_type=EventType.MOUSE_WHEEL, wheel_delta=120)
        assert sc.matches(event) is False

    def test_ctrl_wheel_matches(self):
        sc = Shortcut(ctrl=True, mouse="wheel_up")
        event = _MockMouseEvent(event_type=EventType.MOUSE_WHEEL, wheel_delta=120, ctrl=True)
        assert sc.matches(event) is True

    def test_ctrl_wheel_no_match_no_ctrl(self):
        sc = Shortcut(ctrl=True, mouse="wheel_up")
        event = _MockMouseEvent(event_type=EventType.MOUSE_WHEEL, wheel_delta=120, ctrl=False)
        assert sc.matches(event) is False

    def test_mouse_no_match_key_event(self):
        sc = Shortcut(mouse="middle")
        event = _MockKeyEvent(key_name="S", ctrl=True)
        assert sc.matches(event) is False

    def test_key_no_match_mouse_event(self):
        sc = Shortcut(ctrl=True, key="S")
        event = _MockMouseEvent(event_type=EventType.MOUSE_CLICK, button="left")
        assert sc.matches(event) is False

    def test_mouse_equality(self):
        a = Shortcut(mouse="middle")
        b = Shortcut(key="middle")
        assert a == b

    def test_mouse_inequality(self):
        a = Shortcut(mouse="middle")
        b = Shortcut(mouse="left")
        assert a != b

    def test_mouse_hash_consistent(self):
        a = Shortcut(ctrl=True, mouse="left")
        b = Shortcut(key="ctrl+left")
        assert hash(a) == hash(b)

    def test_mouse_repr(self):
        sc = Shortcut(ctrl=True, mouse="middle")
        assert repr(sc) == "Ctrl+middle"

    def test_wheel_repr(self):
        sc = Shortcut(mouse="wheel_up")
        assert repr(sc) == "wheel_up"


class TestShortcutsWithMouse:
    def test_mouse_click_triggers_action(self):
        actions_called = []
        child = _MockChild()
        actions = Actions(actions={"paste": lambda: actions_called.append(True)}, child=child)
        s = Shortcuts(
            shortcuts={Shortcut(mouse="middle"): "paste"},
        )
        child.parent = s
        s._children = [child]
        s._child = child
        actions.parent = child
        child._children = [actions]
        s.parent = actions

        event = _MockMouseEvent(event_type=EventType.MOUSE_CLICK, button="middle")
        s._handle_event(event)

        assert len(actions_called) == 1
        assert event._stopped is True

    def test_ctrl_wheel_triggers_action(self):
        actions_called = []
        child = _MockChild()
        actions = Actions(actions={"zoom_in": lambda: actions_called.append(True)}, child=child)
        s = Shortcuts(
            shortcuts={Shortcut(ctrl=True, mouse="wheel_up"): "zoom_in"},
        )
        child.parent = s
        s._children = [child]
        s._child = child
        actions.parent = child
        child._children = [actions]
        s.parent = actions

        event = _MockMouseEvent(event_type=EventType.MOUSE_WHEEL, wheel_delta=120, ctrl=True)
        s._handle_event(event)

        assert len(actions_called) == 1
        assert event._stopped is True

    def test_double_click_triggers_action(self):
        actions_called = []
        child = _MockChild()
        actions = Actions(actions={"rename": lambda: actions_called.append(True)}, child=child)
        s = Shortcuts(
            shortcuts={Shortcut(mouse="double_left"): "rename"},
        )
        child.parent = s
        s._children = [child]
        s._child = child
        actions.parent = child
        child._children = [actions]
        s.parent = actions

        event = _MockMouseEvent(event_type=EventType.MOUSE_DOUBLE_CLICK, button="left")
        s._handle_event(event)

        assert len(actions_called) == 1
        assert event._stopped is True
