"""测试 FocusManager 焦点管理器"""

from lyncui.core.events import EventType
from lyncui.core.focus_manager import FocusManager


class _MockComponent:
    """模拟组件，用于焦点测试"""

    def __init__(self, name=""):
        self.name = name
        self._focus_in_count = 0
        self._focus_out_count = 0
        self._last_event = None
        self._on_focus_called = False
        self._on_blur_called = False
        self._event_callbacks = {}
        self._event_callbacks[EventType.FOCUS_IN] = lambda e: self.on_focus()
        self._event_callbacks[EventType.FOCUS_OUT] = lambda e: self.on_blur()

    def on_focus(self):
        self._on_focus_called = True

    def on_blur(self):
        self._on_blur_called = True

    def handle_event(self, event):
        self._last_event = event
        if event.type == EventType.FOCUS_IN:
            self._focus_in_count += 1
        elif event.type == EventType.FOCUS_OUT:
            self._focus_out_count += 1
        # 模拟真实组件基类的 handle_event：派发到 _event_callbacks
        if event.type in self._event_callbacks:
            self._event_callbacks[event.type](event)


class TestFocusManager:
    def test_default_state(self):
        fm = FocusManager()
        assert fm.get_focused() is None
        assert len(fm._focusable_components) == 0

    def test_register(self):
        fm = FocusManager()
        comp = _MockComponent()
        fm.register(comp)
        assert comp in fm._focusable_components
        assert len(fm._focusable_components) == 1

    def test_register_multiple(self):
        fm = FocusManager()
        c1 = _MockComponent("c1")
        c2 = _MockComponent("c2")
        fm.register(c1)
        fm.register(c2)
        assert len(fm._focusable_components) == 2

    def test_unregister(self):
        fm = FocusManager()
        comp = _MockComponent()
        fm.register(comp)
        fm.unregister(comp)
        assert comp not in fm._focusable_components
        assert fm.get_focused() is None

    def test_unregister_nonexistent(self):
        fm = FocusManager()
        comp = _MockComponent()
        fm.unregister(comp)
        assert fm.get_focused() is None

    def test_request_focus(self):
        fm = FocusManager()
        comp = _MockComponent()
        fm.register(comp)
        fm.request_focus(comp)
        assert fm.get_focused() is comp
        assert fm.has_focus(comp) is True

    def test_request_focus_switches_focus(self):
        fm = FocusManager()
        c1 = _MockComponent("c1")
        c2 = _MockComponent("c2")
        fm.register(c1)
        fm.register(c2)

        fm.request_focus(c1)
        assert fm.get_focused() is c1

        fm.request_focus(c2)
        assert fm.get_focused() is c2
        assert fm.has_focus(c1) is False

    def test_request_focus_same_component(self):
        fm = FocusManager()
        comp = _MockComponent()
        fm.register(comp)
        fm.request_focus(comp)
        fm.request_focus(comp)
        assert fm.get_focused() is comp

    def test_clear_focus(self):
        fm = FocusManager()
        comp = _MockComponent()
        fm.register(comp)
        fm.request_focus(comp)
        fm.clear_focus()
        assert fm.get_focused() is None

    def test_clear_focus_when_none_focused(self):
        fm = FocusManager()
        fm.clear_focus()
        assert fm.get_focused() is None

    def test_unregister_focused_component(self):
        fm = FocusManager()
        comp = _MockComponent()
        fm.register(comp)
        fm.request_focus(comp)
        fm.unregister(comp)
        assert fm.get_focused() is None
        assert comp not in fm._focusable_components

    def test_on_focus_called(self):
        fm = FocusManager()
        comp = _MockComponent()
        fm.register(comp)
        fm.request_focus(comp)
        assert comp._on_focus_called is True

    def test_on_blur_called(self):
        fm = FocusManager()
        c1 = _MockComponent("c1")
        c2 = _MockComponent("c2")
        fm.register(c1)
        fm.register(c2)

        fm.request_focus(c1)
        fm.request_focus(c2)
        assert c1._on_blur_called is True
        assert c2._on_focus_called is True

    def test_on_blur_called_on_clear(self):
        fm = FocusManager()
        comp = _MockComponent()
        fm.register(comp)
        fm.request_focus(comp)
        fm.clear_focus()
        assert comp._on_blur_called is True

    def test_has_focus(self):
        fm = FocusManager()
        c1 = _MockComponent("c1")
        c2 = _MockComponent("c2")
        fm.register(c1)
        fm.register(c2)

        assert fm.has_focus(c1) is False
        fm.request_focus(c1)
        assert fm.has_focus(c1) is True
        assert fm.has_focus(c2) is False

    def test_mouse_capture(self):
        fm = FocusManager()
        comp = _MockComponent()
        fm.request_mouse_capture(comp)
        assert fm.get_mouse_capture() is comp
        assert fm.has_mouse_capture(comp) is True

    def test_release_mouse_capture(self):
        fm = FocusManager()
        comp = _MockComponent()
        fm.request_mouse_capture(comp)
        fm.release_mouse_capture(comp)
        assert fm.get_mouse_capture() is None

    def test_release_mouse_capture_no_arg(self):
        fm = FocusManager()
        comp = _MockComponent()
        fm.request_mouse_capture(comp)
        fm.release_mouse_capture()
        assert fm.get_mouse_capture() is None

    def test_release_mouse_capture_different_component(self):
        fm = FocusManager()
        c1 = _MockComponent("c1")
        c2 = _MockComponent("c2")
        fm.request_mouse_capture(c1)
        fm.release_mouse_capture(c2)
        assert fm.get_mouse_capture() is c1

    def test_has_mouse_capture(self):
        fm = FocusManager()
        c1 = _MockComponent("c1")
        c2 = _MockComponent("c2")
        fm.request_mouse_capture(c1)
        assert fm.has_mouse_capture(c1) is True
        assert fm.has_mouse_capture(c2) is False

    def test_dispatch_keyboard_no_focus(self):
        fm = FocusManager()
        result = fm.dispatch_keyboard_event("mock_event")
        assert result is False

    def test_dispatch_keyboard_with_focus(self):
        from lyncui.core.events import EventType

        fm = FocusManager()
        comp = _MockComponent()
        fm.register(comp)
        fm.request_focus(comp)

        class _MockKeyboardEvent:
            type = EventType.KEY_DOWN
            is_stopped = False

        def on_key(event):
            comp._last_event = event

        comp._event_callbacks[EventType.KEY_DOWN] = on_key

        event = _MockKeyboardEvent()
        fm.dispatch_keyboard_event(event)
        assert comp._last_event is event

    def test_cleanup(self):
        fm = FocusManager()
        c1 = _MockComponent("c1")
        c2 = _MockComponent("c2")
        fm.register(c1)
        fm.register(c2)
        fm.request_focus(c1)
        fm.request_mouse_capture(c2)

        fm.cleanup()
        assert len(fm._focusable_components) == 0
        assert fm.get_focused() is None
        assert fm.get_mouse_capture() is None

    def test_request_focus_none(self):
        fm = FocusManager()
        fm.request_focus(None)
        assert fm.get_focused() is None

    def test_unregister_during_focus_switch(self):
        fm = FocusManager()
        c1 = _MockComponent("c1")
        c2 = _MockComponent("c2")
        fm.register(c1)
        fm.register(c2)
        fm.request_focus(c1)
        fm.unregister(c1)
        assert fm.get_focused() is None
        fm.request_focus(c2)
        assert fm.get_focused() is c2


class TestFocusVisibility:
    """隐藏组件不接收焦点（2026-11-10 架构审查修复）"""

    def test_request_focus_rejects_hidden_component(self):
        fm = FocusManager()
        comp = _MockComponent()
        comp.visible = False
        fm.request_focus(comp)
        assert fm.get_focused() is None

    def test_request_focus_rejects_hidden_ancestor(self):
        fm = FocusManager()
        parent = _MockComponent("parent")
        parent.visible = False
        child = _MockComponent("child")
        child.visible = True
        child.parent = parent
        fm.request_focus(child)
        assert fm.get_focused() is None

    def test_request_focus_allows_visible_chain(self):
        fm = FocusManager()
        parent = _MockComponent("parent")
        parent.visible = True
        child = _MockComponent("child")
        child.visible = True
        child.parent = parent
        fm.request_focus(child)
        assert fm.get_focused() is child


class TestFocusVisibleModality:
    """focus-visible 输入模态：键盘可见、指针隐藏（antd ``:focus-visible`` 语义）。"""

    def test_default_is_keyboard(self):
        fm = FocusManager()
        assert fm.is_focus_visible() is True

    def test_pointer_hides_and_keyboard_restores(self):
        fm = FocusManager()
        comp = _MockComponent("c")
        fm.register(comp)
        fm.request_focus(comp)

        fm.note_input(FocusManager.MODALITY_POINTER)
        assert fm.is_focus_visible() is False

        fm.note_input(FocusManager.MODALITY_KEYBOARD)
        assert fm.is_focus_visible() is True

    def test_programmatic_focus_keeps_current_modality(self):
        """程序化 request_focus 不重置模态（测试 / 键盘进入组件的既有行为）。"""
        fm = FocusManager()
        comp = _MockComponent("c")
        fm.register(comp)
        fm.note_input(FocusManager.MODALITY_POINTER)
        fm.request_focus(comp)
        assert fm.is_focus_visible() is False

    def test_modality_change_repaints_focused_component(self):
        fm = FocusManager()
        comp = _MockComponent("c")
        comp.request_repaint = lambda: setattr(comp, "_repainted", True)
        fm.register(comp)
        fm.request_focus(comp)

        fm.note_input(FocusManager.MODALITY_POINTER)
        assert getattr(comp, "_repainted", False) is True

    def test_unknown_modality_raises(self):
        fm = FocusManager()
        import pytest

        with pytest.raises(ValueError):
            fm.note_input("touch")
