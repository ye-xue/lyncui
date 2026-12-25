"""测试 before_mount 生命周期钩子"""

from lyncui.ui import Text


class _TestComponent(Text):
    """测试组件 - 验证生命周期执行顺序"""

    def __init__(self, name: str, **kwargs):
        super().__init__(text=f"{name}: Init", **kwargs)
        self.name = name
        self.events = []

    def before_mount(self):
        self.events.append("before_mount")
        self.text = f"{self.name}: Before Mount"

    def on_mount(self):
        self.events.append("on_mount")
        self.text = f"{self.name}: Mounted"

    def on_unmount(self):
        self.events.append("on_unmount")


def test_lifecycle_hooks_order():
    """测试生命周期钩子执行顺序"""
    comp = _TestComponent("Component-1", font_size=18)

    # 模拟挂载
    if hasattr(comp, "mount"):
        comp.mount()

    expected = ["before_mount", "on_mount"]
    assert comp.events == expected, f"期望 {expected}，实际 {comp.events}"


def test_unmount_hook():
    """测试卸载钩子"""
    comp = _TestComponent("Component-1", font_size=18)

    if hasattr(comp, "mount"):
        comp.mount()
    if hasattr(comp, "unmount"):
        comp.unmount()

    assert "on_unmount" in comp.events
