"""测试完整的生命周期管理和响应式清理"""

from lyncui import create_signal
from lyncui.ui import Text


class _TestComponent(Text):
    """测试组件 - 跟踪生命周期调用"""

    def __init__(self, name: str, text="", **kwargs):
        super().__init__(text=text, **kwargs)
        self.name = name
        self.lifecycle_calls = []

    def before_mount(self):
        self.lifecycle_calls.append("before_mount")

    def on_mount(self):
        self.lifecycle_calls.append("on_mount")

    def on_unmount(self):
        self.lifecycle_calls.append("on_unmount")


def test_complete_lifecycle():
    """测试完整的生命周期流程"""
    count, set_count = create_signal(0)
    comp = _TestComponent(name="TestComp", text=count)

    comp.mount()
    assert comp.lifecycle_calls == ["before_mount", "on_mount"]

    set_count(1)
    assert comp.text == 1

    comp.unmount()
    assert comp.lifecycle_calls == ["before_mount", "on_mount", "on_unmount"]
    assert not comp._is_mounted

    if hasattr(comp, "_reactive_bindings"):
        assert len(comp._reactive_bindings) == 0, "清理后订阅应为0"


def test_nested_components():
    """测试嵌套组件的生命周期"""
    count, set_count = create_signal(0)

    parent = _TestComponent(name="Parent", text=count)
    child1 = _TestComponent(name="Child1", text=lambda: f"Child1: {count()}")
    child2 = _TestComponent(name="Child2", text=lambda: f"Child2: {count()}")

    parent.add_child(child1)
    parent.add_child(child2)

    parent.mount()

    assert parent.lifecycle_calls == ["before_mount", "on_mount"]
    assert child1.lifecycle_calls == ["before_mount", "on_mount"]
    assert child2.lifecycle_calls == ["before_mount", "on_mount"]

    parent.unmount()

    assert not parent._is_mounted
    assert not child1._is_mounted
    assert not child2._is_mounted
