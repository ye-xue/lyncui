"""测试 Component 基类和 BoxConstraints"""

from lyncui.core.events import CustomEvent, Event, EventType
from lyncui.ui import BoxConstraints, Component, Key
from lyncui.ui.enums import ComponentType


class SimpleComponent(Component):
    """用于测试的简单组件子类"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)


# ==================== BoxConstraints ====================


def test_box_constraints_default():
    c = BoxConstraints()
    assert c.min_width == 0
    assert c.max_width == float("inf")
    assert c.min_height == 0
    assert c.max_height == float("inf")


def test_box_constraints_tight():
    c = BoxConstraints.tight(100, 50)
    assert c.min_width == 100
    assert c.max_width == 100
    assert c.min_height == 50
    assert c.max_height == 50
    assert c.is_tight()


def test_box_constraints_loose():
    c = BoxConstraints.loose(200, 100)
    assert c.min_width == 0
    assert c.max_width == 200
    assert c.min_height == 0
    assert c.max_height == 100
    assert not c.is_tight()


def test_box_constraints_expand():
    c = BoxConstraints.expand()
    assert c.min_width == 0
    assert c.max_width == float("inf")
    assert c.min_height == 0
    assert c.max_height == float("inf")


def test_box_constraints_constrain():
    c = BoxConstraints.loose(100, 50)
    w, h = c.constrain(200, 80)
    assert w == 100  # clamped to max
    assert h == 50  # clamped to max


def test_box_constraints_constrain_min():
    c = BoxConstraints(min_width=20, max_width=100, min_height=10, max_height=50)
    w, h = c.constrain(5, 3)
    assert w == 20  # raised to min
    assert h == 10  # raised to min


# ==================== Key ====================


def test_key_creation():
    k = Key("test")
    assert k.value == "test"


def test_key_value_equality():
    k1 = Key("a")
    k2 = Key("a")
    assert k1 == k2
    assert hash(k1) == hash(k2)


def test_key_inequality():
    k1 = Key("a")
    k2 = Key("b")
    assert k1 != k2


# ==================== Component Construction ====================


def test_component_defaults():
    c = SimpleComponent()
    assert c.width == 0
    assert c.height == 0
    assert c.offset_x == 0
    assert c.offset_y == 0
    assert c.x == 0
    assert c.y == 0
    assert c.visible is True
    assert c.enabled is True
    assert c.children == []
    assert c.parent is None
    assert c.key is None


def test_component_with_id():
    c = SimpleComponent(id="my_id")
    assert c.id == "my_id"


def test_component_with_key_string():
    c = SimpleComponent(key="my_key")
    assert c.key is not None
    assert c.key.value == "my_key"


def test_component_with_key_object():
    k = Key("my_key")
    c = SimpleComponent(key=k)
    assert c.key is k


def test_component_visible_default_true():
    c = SimpleComponent()
    assert c.visible is True


def test_component_visible_setter():
    c = SimpleComponent()
    c.visible = False
    assert c.visible is False
    c.visible = True
    assert c.visible is True


def test_component_enabled_default_true():
    c = SimpleComponent()
    assert c.enabled is True


def test_component_disabled_setter():
    c = SimpleComponent()
    assert c.disabled is False
    c.disabled = True
    assert c.enabled is False
    assert c.disabled is True


# ==================== Children Management ====================


def test_add_child():
    parent = SimpleComponent()
    child = SimpleComponent()
    parent.add_child(child)
    assert child in parent._children
    assert child.parent is parent


def test_remove_child():
    parent = SimpleComponent()
    child = SimpleComponent()
    parent.add_child(child)
    parent.remove_child(child)
    assert child not in parent._children
    assert child.parent is None


def test_remove_child_nonexistent():
    parent = SimpleComponent()
    child = SimpleComponent()
    parent.remove_child(child)  # should not raise


def test_children_is_copy():
    parent = SimpleComponent()
    child = SimpleComponent()
    parent.add_child(child)
    children = parent.children
    children.clear()
    assert len(parent._children) == 1


def test_clear_children():
    parent = SimpleComponent()
    c1 = SimpleComponent()
    c2 = SimpleComponent()
    parent.add_child(c1)
    parent.add_child(c2)
    parent.clear_children()
    assert parent._children == []
    assert c1.parent is None
    assert c2.parent is None


def test_insert_child():
    parent = SimpleComponent()
    c1 = SimpleComponent()
    c2 = SimpleComponent()
    parent.add_child(c1)
    parent.insert_child(0, c2)
    assert parent._children[0] is c2
    assert parent._children[1] is c1


def test_remove_child_at():
    parent = SimpleComponent()
    c1 = SimpleComponent()
    parent.add_child(c1)
    removed = parent.remove_child_at(0)
    assert removed is c1
    assert c1.parent is None


def test_replace_child():
    parent = SimpleComponent()
    old = SimpleComponent()
    new = SimpleComponent()
    parent.add_child(old)
    parent.replace_child(old, new)
    assert new in parent._children
    assert old not in parent._children
    assert new.parent is parent
    assert old.parent is None


def test_swap_children():
    parent = SimpleComponent()
    c1 = SimpleComponent()
    c2 = SimpleComponent()
    parent.add_child(c1)
    parent.add_child(c2)
    parent.swap_children(0, 1)
    assert parent._children[0] is c2
    assert parent._children[1] is c1


# ==================== set_bounds_internal ====================


def test_set_bounds_internal():
    parent = SimpleComponent()
    child = SimpleComponent()
    parent.add_child(child)
    parent.set_bounds_internal(10, 20, 100, 50)
    assert parent.offset_x == 10
    assert parent.offset_y == 20
    assert parent.width == 100
    assert parent.height == 50


def test_set_bounds_internal_updates_absolute():
    parent = SimpleComponent()
    child = SimpleComponent()
    parent.set_bounds_internal(0, 0, 200, 100)
    parent.add_child(child)
    child.set_bounds_internal(10, 20, 50, 30)
    # x/y 为惰性缓存：由 update_absolute_position 从 offset 链计算
    parent.update_absolute_position()
    assert child.x == 10
    assert child.y == 20


# ==================== contains_point / hit_test ====================


def test_contains_point_inside():
    c = SimpleComponent()
    c.set_bounds_internal(0, 0, 100, 50)
    assert c.contains_point(50, 25) is True


def test_contains_point_outside():
    c = SimpleComponent()
    c.set_bounds_internal(0, 0, 100, 50)
    assert c.contains_point(200, 200) is False


def test_contains_point_on_edge():
    c = SimpleComponent()
    c.set_bounds_internal(0, 0, 100, 50)
    assert c.contains_point(0, 0) is True
    assert c.contains_point(100, 50) is True


def test_hit_test_inside():
    c = SimpleComponent()
    c.set_bounds_internal(10, 20, 100, 50)
    c.update_absolute_position()
    assert c.hit_test(50, 40) is True


def test_hit_test_outside():
    c = SimpleComponent()
    c.set_bounds_internal(10, 20, 100, 50)
    c.update_absolute_position()
    assert c.hit_test(5, 10) is False  # (5,10) is outside component at (10,20,100,50)


def test_find_component_at_returns_self():
    c = SimpleComponent()
    c.set_bounds_internal(0, 0, 100, 50)
    result = c.find_component_at(50, 25)
    assert result is c


def test_find_component_at_none_when_invisible():
    c = SimpleComponent()
    c.visible = False
    c.set_bounds_internal(0, 0, 100, 50)
    result = c.find_component_at(50, 25)
    assert result is None


def test_find_component_at_none_when_outside():
    c = SimpleComponent()
    c.set_bounds_internal(0, 0, 100, 50)
    result = c.find_component_at(200, 200)
    assert result is None


def test_find_component_at_returns_child():
    parent = SimpleComponent()
    child = SimpleComponent()
    parent.add_child(child)
    parent.set_bounds_internal(0, 0, 100, 100)
    child.set_bounds_internal(10, 10, 50, 50)
    result = parent.find_component_at(30, 30)
    assert result is child


# ==================== Layout Defaults ====================


def test_layout_default():
    c = SimpleComponent()
    w, h = c.layout(BoxConstraints.loose(200, 100))
    assert w == 100  # default width
    assert h == 30  # default height


def test_layout_respects_constraints():
    c = SimpleComponent()
    w, h = c.layout(BoxConstraints.tight(50, 20))
    assert w == 50
    assert h == 20


# ==================== Event Handling ====================


def test_on_and_off():
    c = SimpleComponent()
    calls = []

    def handler(e):
        calls.append("called")

    c.on(EventType.MOUSE_DOWN, handler)
    assert EventType.MOUSE_DOWN in c._event_callbacks

    c.off(EventType.MOUSE_DOWN)
    assert EventType.MOUSE_DOWN not in c._event_callbacks


def test_on_capture():
    c = SimpleComponent()
    calls = []

    def handler(e):
        calls.append("capture")

    c.on(EventType.MOUSE_DOWN, handler, capture=True)
    assert EventType.MOUSE_DOWN in c._capture_callbacks

    c.off(EventType.MOUSE_DOWN, capture=True)
    assert EventType.MOUSE_DOWN not in c._capture_callbacks


def test_handle_event_bubbling():
    c = SimpleComponent()
    calls = []

    def handler(e):
        calls.append("bubble")

    c.on(EventType.MOUSE_CLICK, handler)

    event = CustomEvent("test")
    event.type = EventType.MOUSE_CLICK
    event.event_phase = Event.AT_TARGET
    c.handle_event(event)
    assert len(calls) == 1


def test_handle_event_capture():
    c = SimpleComponent()
    calls = []

    def handler(e):
        calls.append("capture")

    c.on(EventType.MOUSE_DOWN, handler, capture=True)

    event = CustomEvent("test")
    event.type = EventType.MOUSE_DOWN
    event.event_phase = Event.CAPTURING_PHASE
    c.handle_event(event)
    assert len(calls) == 1


# ==================== Mount / Unmount ====================


def test_mount_calls_lifecycle():
    c = SimpleComponent()
    assert c._is_mounted is False

    c.mount()
    assert c._is_mounted is True


def test_mount_only_once():
    c = SimpleComponent()
    c.mount()
    c.mount()  # should not raise or change state
    assert c._is_mounted is True


def test_unmount_cleans_subscriptions():
    c = SimpleComponent()
    c._effect_cleanups.append(lambda: None)
    assert len(c._effect_cleanups) == 1
    c.unmount()
    assert len(c._effect_cleanups) == 0


def test_unmount_not_mounted():
    """卸载未挂载的组件不应报错"""
    c = SimpleComponent()
    c.unmount()  # should not raise


def test_mount_recurses_children():
    parent = SimpleComponent()
    child = SimpleComponent()
    parent.add_child(child)

    parent.mount()
    assert child._is_mounted is True


def test_unmount_recurses_children():
    parent = SimpleComponent()
    child = SimpleComponent()
    parent.add_child(child)
    parent.mount()

    parent.unmount()
    assert child._is_mounted is False


class _MountTracker(Component):
    """记录生命周期钩子调用（挂载传播测试用）"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.lifecycle = []

    def before_mount(self):
        self.lifecycle.append("before_mount")

    def on_mount(self):
        self.lifecycle.append("on_mount")

    def on_unmount(self):
        self.lifecycle.append("on_unmount")


def test_add_child_before_parent_mount_not_mounted():
    parent = SimpleComponent()
    child = _MountTracker()
    parent.add_child(child)
    assert child._is_mounted is False

    parent.mount()
    assert child._is_mounted is True
    assert child.lifecycle == ["before_mount", "on_mount"]


def test_add_child_to_mounted_parent_auto_mounts():
    """挂载传播：父已挂载时新增子组件立即挂载（与 remove_child 自动卸载对称）"""
    parent = SimpleComponent()
    parent.mount()
    child = _MountTracker()
    parent.add_child(child)
    assert child._is_mounted is True
    assert child.lifecycle == ["before_mount", "on_mount"]


def test_insert_child_to_mounted_parent_auto_mounts():
    parent = SimpleComponent()
    parent.mount()
    child = _MountTracker()
    parent.insert_child(0, child)
    assert child._is_mounted is True


def test_replace_child_on_mounted_parent_swaps_mount_state():
    parent = SimpleComponent()
    old = _MountTracker()
    parent.add_child(old)
    parent.mount()

    new = _MountTracker()
    parent.replace_child(old, new)
    assert old._is_mounted is False
    assert old.lifecycle[-1] == "on_unmount"
    assert new._is_mounted is True
    assert new.lifecycle == ["before_mount", "on_mount"]


# ==================== convert_enum ====================


def test_convert_enum_from_enum():
    result = Component.convert_enum(ComponentType.PRIMARY, ComponentType)
    assert result == ComponentType.PRIMARY


def test_convert_enum_from_string():
    result = Component.convert_enum("primary", ComponentType)
    assert result == ComponentType.PRIMARY


def test_convert_enum_from_string_case_insensitive():
    result = Component.convert_enum("PRIMARY", ComponentType)
    assert result == ComponentType.PRIMARY


def test_convert_enum_from_kebab_case():
    # 'space-between' should convert to the matching enum value
    from lyncui.ui.enums import MainAxisAlignment

    result = Component.convert_enum("space-between", MainAxisAlignment)
    assert isinstance(result, MainAxisAlignment)
    assert result == MainAxisAlignment.SPACE_BETWEEN


def test_convert_enum_invalid_raises():
    import pytest

    with pytest.raises(ValueError):
        Component.convert_enum("invalid_value", ComponentType)


def test_convert_enum_reactive_getter_passthrough():
    """响应式 getter 原样返回（由属性绑定管道求值后再转换）"""
    from lyncui import create_signal

    getter, _ = create_signal(ComponentType.PRIMARY)
    assert Component.convert_enum(getter, ComponentType) is getter


# ==================== virtual_children / all_children ====================


class ComponentWithVirtualChildren(SimpleComponent):
    @property
    def virtual_children(self):
        return [self._virtual_child] if hasattr(self, "_virtual_child") else []


def test_virtual_children_default():
    c = SimpleComponent()
    assert c.virtual_children == []


def test_all_children_includes_virtual():
    parent = ComponentWithVirtualChildren()
    real_child = SimpleComponent()
    virtual_child = SimpleComponent()
    parent._virtual_child = virtual_child
    parent.add_child(real_child)

    all_kids = parent.all_children
    assert real_child in all_kids
    assert virtual_child in all_kids


# ==================== get_absolute_position ====================


def test_get_absolute_position_no_parent():
    c = SimpleComponent()
    c.set_bounds_internal(10, 20, 100, 50)
    x, y = c.get_absolute_position()
    assert x == 10
    assert y == 20


def test_get_absolute_position_with_parent():
    parent = SimpleComponent()
    child = SimpleComponent()
    parent.add_child(child)
    parent.set_bounds_internal(5, 5, 200, 100)
    child.set_bounds_internal(10, 20, 50, 30)
    x, y = child.get_absolute_position()
    # parent is at (5,5) absolute, child offset (10,20) within parent
    # but parent has no absolute position set, so parent.x/y are (0,0)
    # absolute = parent.x + child.offset_x = 0 + 10 = 10
    # after update_absolute_position: parent.x = 5, child.x = 5 + 10 = 15
    parent.update_absolute_position()
    x, y = child.get_absolute_position()
    assert x == 15
    assert y == 25


# ==================== update_absolute_position ====================


def test_update_absolute_position():
    parent = SimpleComponent()
    child = SimpleComponent()
    parent.add_child(child)
    parent.set_bounds_internal(0, 0, 200, 100)
    child.set_bounds_internal(10, 20, 50, 30)
    parent.update_absolute_position()

    assert parent.x == 0
    assert parent.y == 0
    assert child.x == 10
    assert child.y == 20


def test_update_absolute_position_nested():
    grandparent = SimpleComponent()
    parent = SimpleComponent()
    child = SimpleComponent()
    grandparent.add_child(parent)
    parent.add_child(child)

    grandparent.set_bounds_internal(5, 5, 200, 100)
    parent.set_bounds_internal(10, 10, 100, 50)
    child.set_bounds_internal(5, 5, 50, 30)
    grandparent.update_absolute_position()

    assert grandparent.x == 5
    assert parent.x == 15  # 5 + 10
    assert child.x == 20  # 5 + 10 + 5


# ==================== request_repaint / request_layout ====================


def test_request_repaint_no_window():
    """没有关联窗口时不应报错"""
    c = SimpleComponent()
    c.request_repaint()  # should not raise


def test_request_layout_no_window():
    """没有关联窗口时不应报错"""
    c = SimpleComponent()
    c.request_layout()  # should not raise


# ==================== convenience callback registration ====================


def test_on_click_callback():
    calls = []
    c = SimpleComponent(on_click=lambda e=None: calls.append("click"))
    event = CustomEvent("test")
    event.type = EventType.MOUSE_CLICK
    event.event_phase = Event.AT_TARGET
    c.handle_event(event)
    assert len(calls) == 1


def test_on_click_disabled_no_callback():
    calls = []
    c = SimpleComponent(on_click=lambda e=None: calls.append("click"), disabled=True)
    event = CustomEvent("test")
    event.type = EventType.MOUSE_CLICK
    event.event_phase = Event.AT_TARGET
    c.handle_event(event)
    assert len(calls) == 0


# ==================== lifecycle hooks ====================


def test_before_mount_called():
    class TestComp(SimpleComponent):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.before_mount_called = False

        def before_mount(self):
            self.before_mount_called = True

    c = TestComp()
    c.mount()
    assert c.before_mount_called is True


def test_on_mount_called():
    class TestComp(SimpleComponent):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.on_mount_called = False

        def on_mount(self):
            self.on_mount_called = True

    c = TestComp()
    c.mount()
    assert c.on_mount_called is True


def test_on_unmount_called():
    class TestComp(SimpleComponent):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.on_unmount_called = False

        def on_unmount(self):
            self.on_unmount_called = True

    c = TestComp()
    c.mount()
    c.unmount()
    assert c.on_unmount_called is True
