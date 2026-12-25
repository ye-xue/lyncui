"""adopt / release / dispose 与惰性采用（O1.3）

验收面（TODO O1.3）：

- 声明但未 ``show`` 的浮层不占层（惰性 adopt）；
- ``adopt`` → ``release`` → ``adopt`` 复用同一实例与同一命名层，不重新 mount；
- ``dispose`` / 声明者卸载 / 窗口关闭三条路径均不泄漏、不双卸载；
- 重入 adopt 不产生第二个层/条目；
- 挂载失败回滚，不留"栈里有、树里没有"的幽灵状态；
- owner 级联沿 ``logical_parent``。
"""

import pytest

from lyncui.ui import BoxConstraints, Column, Container, Message, OverlayComponent, Text, Window
from lyncui.ui.overlay import OverlayHost


class _Panel(OverlayComponent):
    """默认不可见的浮层组件（惰性采用路径）。"""

    default_layer = "modal"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.visible = False
        self.mount_count = 0
        self.unmount_count = 0

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(80, 40)
        return (self.width, self.height)

    def render(self, context):
        return

    def on_mount(self):
        self.mount_count += 1
        super().on_mount()

    def on_unmount(self):
        self.unmount_count += 1
        super().on_unmount()


class _ReentrantPanel(_Panel):
    """on_mount 内再次 adopt 自己（模拟旧自注册路径）。"""

    def on_mount(self):
        super().on_mount()
        host = OverlayHost.of(self)
        if host is not None:
            host.adopt(self, layer="modal")


def _make_window(headless_runner, content=None):
    win = Window(title="adoption", width=320, height=240, child=content)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestLazyAdoption:
    def test_declared_panel_does_not_occupy_layer_until_show(self, headless_runner):
        panel = _Panel()
        page = Column(children=[Text("page"), panel])
        win, runner = _make_window(headless_runner, page)
        runner.pump_frame()

        assert panel.visible is False
        assert win.overlay_host.layer_for(panel) is None
        assert win.overlay_host._entry_count == 0
        assert panel.mount_count == 1
        assert panel.unmount_count == 0

        panel.show()
        runner.pump_frame()

        layer = win.overlay_host.layer_for(panel)
        assert layer is not None and layer.name == "modal"
        assert win.overlay_host.contains(panel) is True
        assert panel.parent is layer
        assert panel.logical_parent is page

    def test_default_visible_container_is_adopted_on_mount(self, headless_runner):
        message = Message()
        _win, runner = _make_window(headless_runner, message)
        runner.pump_frame()

        # 默认可见的容器型浮层保持 0.7「随树可见」语义（服务化在 O3.2）
        assert message.visible is True
        assert _win.overlay_host.layer_for(message) is not None

    def test_show_is_idempotent(self, headless_runner):
        panel = _Panel()
        page = Column(children=[Text("page"), panel])
        win, runner = _make_window(headless_runner, page)

        panel.show()
        runner.pump_frame()
        layer = win.overlay_host.layer_for(panel)
        panel.show()
        runner.pump_frame()

        assert win.overlay_host.layer_for(panel) is layer
        assert win.overlay_host._entry_count == 1
        assert panel.mount_count == 1


class TestAdoptReleaseDispose:
    def test_release_keeps_layer_and_instance_and_readopt_reuses(self, headless_runner):
        panel = _Panel()
        page = Column(children=[Text("page"), panel])
        win, runner = _make_window(headless_runner, page)
        panel.show()
        runner.pump_frame()
        layer = win.overlay_host.layer_for(panel)
        assert layer.children == [panel]

        win.overlay_host.release(panel)  # release
        runner.pump_frame()

        assert panel.visible is False
        assert panel.parent is layer  # 层内保留
        assert win.overlay_host.layer_for(panel) is layer
        assert win.overlay_host.contains(panel) is False
        assert panel.unmount_count == 0

        panel.show()  # 重新 open：复用实例与层，不重新 mount
        runner.pump_frame()

        assert win.overlay_host.layer_for(panel) is layer
        assert layer.children == [panel]
        assert win.overlay_host.contains(panel) is True
        assert panel.mount_count == 1

    def test_dispose_unmounts_once_and_clears_relations(self, headless_runner):
        panel = _Panel()
        page = Column(children=[Text("page"), panel])
        win, runner = _make_window(headless_runner, page)
        panel.show()
        runner.pump_frame()

        win.overlay_host.dispose(panel)
        runner.pump_frame()

        assert panel.unmount_count == 1
        assert win.overlay_host.layer_for(panel) is None
        assert win.overlay_host._entry_count == 0
        assert panel.parent is None
        assert panel.logical_parent is None

        # 幂等：重复 dispose 不产生第二次 unmount
        win.overlay_host.dispose(panel)
        assert panel.unmount_count == 1

    def test_dispose_after_release_is_allowed(self, headless_runner):
        panel = _Panel()
        win, runner = _make_window(headless_runner, Column(children=[Text("page"), panel]))
        panel.show()
        runner.pump_frame()
        win.overlay_host.release(panel)

        win.overlay_host.dispose(panel)

        assert panel.unmount_count == 1
        assert win.overlay_host.layer_for(panel) is None

    def test_adopt_updates_placement_and_layer(self, headless_runner):
        panel = _Panel()
        page = Column(children=[Text("page"), panel])
        win, runner = _make_window(headless_runner, page)
        panel.show()
        runner.pump_frame()
        old_layer = win.overlay_host.layer_for(panel)
        assert old_layer.name == "modal"

        win.overlay_host.adopt(panel, layer="tooltip", dismiss_on_outside_click=True)
        runner.pump_frame()

        new_layer = win.overlay_host.layer_for(panel)
        assert new_layer is not None and new_layer.name == "tooltip"
        assert panel not in old_layer.children
        entry = win.overlay_host._get_entry(panel)
        assert entry is not None and entry.dismiss_on_outside_click is True
        assert win.overlay_host._entry_count == 1

    def test_adopt_returns_handle_with_verbs(self, headless_runner):
        win, runner = _make_window(headless_runner)
        host = win.overlay_host
        first = Container(width=10, height=10)
        second = Container(width=10, height=10)

        handle = host.adopt(first, layer="popover")
        host.adopt(second, layer="popover")
        runner.pump_frame()
        assert host.active_overlay_components() == [first, second]

        handle.to_back()
        runner.pump_frame()
        assert host.active_overlay_components() == [first, second]

        handle.to_front()
        runner.pump_frame()
        assert host.active_overlay_components() == [second, first]
        assert handle.is_open is True

        handle.close()
        assert handle.is_open is False
        handle.dispose()
        assert host.layer_for(first) is None


class TestReentrantAdopt:
    def test_reentrant_adopt_does_not_duplicate_layer_or_entry(self, headless_runner):
        panel = _ReentrantPanel()
        page = Column(children=[Text("page"), panel])
        win, runner = _make_window(headless_runner, page)

        panel.show()
        runner.pump_frame()

        layer = win.overlay_host.layer_for(panel)
        assert layer is not None
        assert layer.children == [panel]
        assert win.overlay_host._entry_count == 1
        assert panel.mount_count == 1


class TestFailureRollback:
    def test_adopt_non_component_rolls_back(self, headless_runner):
        win, runner = _make_window(headless_runner)

        with pytest.raises(TypeError):
            win.overlay_host.adopt(object())
        runner.pump_frame()

        assert win.overlay_host._entry_count == 0
        assert not any(layer.children for layer in win.overlay_host.layers)


class TestOwnerCascade:
    def test_declarer_unmount_disposes_visible_and_released(self, headless_runner):
        visible = _Panel()
        released = _Panel()
        page = Column(children=[Text("page"), visible, released])
        win, runner = _make_window(headless_runner, page)
        visible.show()
        released.show()
        runner.pump_frame()
        win.overlay_host.release(released)

        win.remove_child(page)
        runner.pump_frame()

        for panel in (visible, released):
            assert panel.unmount_count == 1
            assert win.overlay_host.layer_for(panel) is None
            assert panel.logical_parent is None

    def test_window_close_disposes_all_once(self, headless_runner):
        first = _Panel()
        page = Column(children=[Text("page"), first])
        win, runner = _make_window(headless_runner, page)
        first.show()
        second_container = Container(width=20, height=20)
        win.show_overlay(second_container, layer="tooltip")
        runner.pump_frame()

        win.overlay_host._clear_overlay_entries()

        assert first.unmount_count == 1
        assert win.overlay_host.layer_for(first) is None
        assert win.overlay_host.layer_for(second_container) is None
        assert win.overlay_host._entry_count == 0
