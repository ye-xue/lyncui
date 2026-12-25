"""P2-1: 绑定可重建生命周期测试

覆盖：
- unmount 只清理订阅、保留 getter；mount 重建订阅并同步最新值
- 移除→重新加入组件树后可继续响应信号变化（无"可见但永不更新"僵尸）
- 卸载期间切换为静态值：丢弃保留的 getter（不再重建）
- 卸载期间切换为新的响应式值：使用新 getter
"""

from lyncui import create_signal
from lyncui.ui import Column, Text, Window


class TestBindingRebuild:
    def test_unmount_keeps_getter_and_mount_rebinds(self):
        value, set_value = create_signal("A")
        text = Text(text=value)
        text.mount()

        assert text.text == "A"
        set_value("B")
        assert text.text == "B"

        text.unmount()
        assert text._reactive_bindings == {}
        assert text._detached_bindings.get("text") is value

        set_value("C")
        assert text.text == "B"  # 卸载后不再响应

        text.mount()
        assert text.text == "C"  # 重建订阅并同步最新值

        set_value("D")
        assert text.text == "D"

    def test_remove_and_re_add_to_tree(self, headless_runner):
        value, set_value = create_signal("A")
        text = Text(text=value)
        win = Window(title="t", width=300, height=200)
        runner = headless_runner(win)

        win.add_child(text)
        runner.pump_frame()
        assert text.text == "A"

        win.remove_child(text)
        set_value("B")
        assert text.text == "A"  # 移除后不再更新

        win.add_child(text)
        assert text.text == "B"  # 重新加入后重建订阅

        set_value("C")
        assert text.text == "C"

        runner.pump_frame()
        assert "C" in runner.context.texts()

    def test_multiple_unmount_mount_cycles(self):
        value, set_value = create_signal(0)
        text = Column(children=[Text(text=value)])

        for i in range(1, 4):
            text.mount()
            set_value(i)
            assert text.children[0].text == i
            text.unmount()
            set_value(i + 100)
            assert text.children[0].text == i  # 卸载后冻结

    def test_static_assignment_discards_detached_getter(self):
        value, set_value = create_signal("A")
        text = Text(text=value)
        text.mount()
        text.unmount()

        text.text = "static"  # 卸载期间切静态值
        assert "text" not in text._detached_bindings

        text.mount()
        set_value("B")
        assert text.text == "static"  # 不再重建旧绑定

    def test_reactive_reassignment_while_unmounted_uses_new_getter(self):
        value1, set_value1 = create_signal("A")
        value2, set_value2 = create_signal("X")
        text = Text(text=value1)
        text.mount()
        text.unmount()

        text.text = value2  # 卸载期间切换为新的响应式值
        assert "text" in text._reactive_bindings
        assert "text" not in text._detached_bindings

        text.mount()
        set_value1("ignored")
        set_value2("Y")
        assert text.text == "Y"
