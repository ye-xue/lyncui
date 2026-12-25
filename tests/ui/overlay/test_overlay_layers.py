"""OverlayHost / BaseLayer / OverlayLayer 单元测试

覆盖目标模型核心不变量：
- host 是 Window 唯一直接子组件，自身与层均 tight 窗口；
- 层内子组件收到 loose 窗口约束并定位 (0, 0)；
- z 序 = 条目插入序（层名只提供预设）；
- barrier 三态命中与按插入序的焦点遮挡；
- 隐藏条目复用、窗口 resize 重布局、全树卸载；
- Modal 单组件 modal 条目单 token。
"""

import pytest

from lyncui.platform.rendering import BASE_LAYER
from lyncui.ui import BoxConstraints, Component, Container, Message, Modal, OverlayComponent, Text, Window


class _Probe(Component):
    """记录收到的约束与实际绘制次数的最小叶子组件。"""

    def __init__(self, preferred=(10, 10), **kwargs):
        super().__init__(**kwargs)
        self._preferred = preferred
        self.constraints = []
        self.paint_count = 0
        self.unmount_count = 0

    def layout(self, constraints: BoxConstraints):
        self.constraints.append(
            (
                constraints.min_width,
                constraints.max_width,
                constraints.min_height,
                constraints.max_height,
            )
        )
        self.width, self.height = constraints.constrain(*self._preferred)
        return (self.width, self.height)

    def render(self, context):
        self.paint_count += 1

    def on_unmount(self):
        self.unmount_count += 1


def _make_window(headless_runner, width=320, height=240):
    win = Window(title="manager", width=width, height=height)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestManagerConstraints:
    def test_manager_and_layers_are_tight_to_window(self, headless_runner):
        win, runner = _make_window(headless_runner)
        manager = win.overlay_host
        assert win._children == [manager]

        content = _Probe()
        win.add_child(content)
        panel = _Probe()
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        for node in (manager, manager.base_layer, manager.layer_for(panel)):
            assert (node.width, node.height) == (win.width, win.height)
            assert (node.offset_x, node.offset_y) == (0, 0)

    def test_layer_children_receive_loose_window_constraints(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = _Probe(preferred=(50, 40))
        win.add_child(content)
        panel = _Probe(preferred=(60, 30))
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        for probe in (content, panel):
            min_w, max_w, min_h, max_h = probe.constraints[-1]
            assert (min_w, min_h) == (0, 0)
            assert (max_w, max_h) == (win.width, win.height)
            assert (probe.offset_x, probe.offset_y) == (0, 0)

    def test_resize_relayouts_all_layers(self, headless_runner):
        win, runner = _make_window(headless_runner)
        manager = win.overlay_host
        content = _Probe()
        win.add_child(content)
        panel = _Probe()
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        runner.resize(500, 400)
        runner.pump_frame()

        assert (manager.width, manager.height) == (500, 400)
        assert (manager.base_layer.width, manager.base_layer.height) == (500, 400)
        layer = manager.layer_for(panel)
        assert (layer.width, layer.height) == (500, 400)
        for probe in (content, panel):
            _min_w, max_w, _min_h, max_h = probe.constraints[-1]
            assert (max_w, max_h) == (500, 400)


@pytest.mark.characterization
class TestEntryOrder:
    def test_visual_layers_follow_insertion_order(self, headless_runner):
        win, runner = _make_window(headless_runner)
        manager = win.overlay_host

        first = _Probe()
        second = _Probe()
        win.show_overlay(first, layer="tooltip")
        win.show_overlay(second, layer="tooltip")
        runner.pump_frame()

        # 每条目一个视觉组 token；token 顺序 = 插入序
        tooltip_layer = manager.layer_for(first)
        assert manager.layer_for(second) is tooltip_layer
        tokens = [token for token, _component in manager._visual_layers()]
        assert tokens == [BASE_LAYER, first, second]
        assert tooltip_layer.children == [first, second]

    def test_z_order_follows_insertion_after_reorder(self, headless_runner):
        win, runner = _make_window(headless_runner)
        manager = win.overlay_host
        content = _Probe()
        win.add_child(content)
        first = _Probe()
        second = _Probe()
        win.show_overlay(first, layer="tooltip")
        win.show_overlay(second, layer="tooltip")
        runner.pump_frame()

        # 覆盖层从上到下命中插入序末尾（栈顶）组件
        assert win.find_component_at(5, 5) is second
        win.overlay_host.move_to_front(first)
        assert win.find_component_at(5, 5) is first
        # 视觉组 token 顺序跟随插入序；层内子节点顺序不再影响 z
        assert [t for t, _c in manager._visual_layers()] == [BASE_LAYER, second, first]
        tooltip_layer = manager.layer_for(first)
        assert tooltip_layer.children == [first, second]


@pytest.mark.characterization
class TestHitTriState:
    def test_barrier_blocks_penetration(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=320, height=240)
        win.add_child(content)
        panel = Container(width=100, height=100)
        win.show_overlay(panel, layer="modal")
        runner.pump_frame()

        # 命中浮层 → 返回组件
        assert win.find_component_at(10, 10) is panel
        # barrier 未命中 → 阻断（None）
        assert win.find_component_at(200, 200) is None

    def test_non_barrier_miss_falls_through_to_content(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=320, height=240)
        win.add_child(content)
        panel = Container(width=100, height=100)
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        assert win.find_component_at(10, 10) is panel
        assert win.find_component_at(200, 200) is content

    def test_everything_missed_returns_window_fallback(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        assert win.find_component_at(10, 10) is win


@pytest.mark.characterization
class TestFocusBlockingByEntryOrder:
    def test_content_blocked_by_any_visible_barrier(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Text("content")
        win.add_child(content)
        modal = Container(width=50, height=50)
        win.show_overlay(modal, layer="modal")
        runner.pump_frame()

        assert win.overlay_host.is_blocked_by_opaque(content) is True
        # 浮层自身不被自己的 barrier 遮挡
        assert win.overlay_host.is_blocked_by_opaque(modal) is False

    def test_overlay_blocked_only_by_entries_above(self, headless_runner):
        """ADR 0005：barrier 条目只遮挡其下方（插入序更早）的条目与内容。"""
        win, _runner = _make_window(headless_runner)
        content = Text("content")
        win.add_child(content)
        lower = Container(width=50, height=50)
        middle = Container(width=50, height=50)
        win.show_overlay(lower, layer="tooltip")
        win.show_overlay(middle, layer="tooltip", barrier=True)
        # modal 最后插入 → 在中间 barrier 条目之上，也遮挡 middle
        upper = Container(width=50, height=50)
        win.show_overlay(upper, layer="modal")

        assert win.overlay_host.is_blocked_by_opaque(lower) is True
        assert win.overlay_host.is_blocked_by_opaque(middle) is True
        assert win.overlay_host.is_blocked_by_opaque(upper) is False
        assert win.overlay_host.is_blocked_by_opaque(content) is True


@pytest.mark.characterization
class TestHiddenLayerLifecycle:
    def test_pop_hides_and_repush_reuses_same_layer(self, headless_runner):
        win, runner = _make_window(headless_runner)
        manager = win.overlay_host
        panel = _Probe()
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()
        layer = manager.layer_for(panel)
        assert layer.child is panel

        win.overlay_host.release(panel)
        runner.pump_frame()
        assert panel.visible is False
        assert manager.layer_for(panel) is layer
        assert manager._visual_layers() == [(BASE_LAYER, manager.base_layer)]

        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()
        assert manager.layer_for(panel) is layer
        assert panel.visible is True

    def test_window_unmount_unmounts_hidden_layers(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = _Probe()
        win.add_child(content)
        panel = _Probe()
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        win.overlay_host.release(panel)
        assert panel.visible is False

        win.unmount()
        assert content.unmount_count == 1
        assert panel.unmount_count == 1
        assert win.overlay_host._entry_count == 0


class _HookProbe(OverlayComponent):
    """记录 show/hide 钩子调用的浮层组件（不自动注册到栈）。"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.hook_events = []

    def _on_show(self):
        self.hook_events.append("show")

    def _on_hide(self):
        self.hook_events.append("hide")


class TestOverlayVisibilitySemantics:
    def test_show_overlay_runs_component_show_hook(self, headless_runner):
        win, runner = _make_window(headless_runner)
        probe = _HookProbe()
        probe.visible = False

        win.show_overlay(probe, layer="tooltip")
        runner.pump_frame()
        assert probe.visible is True
        assert probe.hook_events == ["show"]

        win.overlay_host.release(probe)
        assert probe.visible is False
        assert probe.hook_events == ["show", "hide"]

        win.show_overlay(probe, layer="tooltip")
        assert probe.visible is True
        assert probe.hook_events == ["show", "hide", "show"]

    def test_show_overlay_drives_animated_overlay(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        modal = Modal()
        win.show_overlay(modal, layer="modal")
        assert modal.visible is True
        assert modal._anim_ctrl.is_running is True

        win.overlay_host.release(modal)
        assert modal._visible is False
        assert modal._anim_ctrl.is_animation_active() is True

    def test_show_overlay_message_view_does_not_create_items(self, headless_runner):
        win, runner = _make_window(headless_runner)
        message = Message()
        win.show_overlay(message, layer="message")
        runner.pump_frame()
        assert message.visible is True
        assert message.items == []

        win.overlay_host.release(message)
        assert message.visible is False

        # Message 视图的 show/hide 走基类可见性语义；条目只由 append_item 创建
        win.show_overlay(message, layer="message")
        assert message.visible is True
        assert message.items == []

    def test_overlay_layer_visible_setter_delegates_to_child(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = _Probe()
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()
        layer = win.overlay_host.layer_for(panel)

        layer.visible = False
        assert panel.visible is False
        assert layer.visible is False

        layer.visible = True
        assert panel.visible is True
        assert layer.visible is True


@pytest.mark.characterization
class TestModalModalSingleLayer:
    def test_dialog_modal_has_exactly_one_layer(self, headless_runner):
        win, runner = _make_window(headless_runner)
        dialog = win.modal.info("内容", title="提示").component
        runner.pump_frame()

        manager = win.overlay_host
        # O4.1 单组件：Modal 自身就是 modal 条目，只占一个视觉组 token
        layer = manager.layer_for(dialog)
        assert layer is not None and layer.name == "modal"
        tokens = [token for token, _component in manager._visual_layers()]
        assert tokens.count(dialog) == 1

        dialog.hide()
        runner.pump_frame()
        # 隐藏但保留层（可再次显示）
        assert manager.layer_for(dialog) is layer


class TestDetachChildContract:
    """ADR 0002 / T2.5：detach_child 必须同步清空单子组件包装器的 _child。"""

    def test_detach_child_clears_children_and_single_child_slot(self):
        from lyncui.ui import Opacity

        inner = _Probe()
        wrapper = Opacity(opacity=0.5, child=inner)
        assert wrapper._child is inner and inner.parent is wrapper

        wrapper.detach_child(inner)

        assert inner not in wrapper._children
        assert wrapper._child is None
        assert inner.parent is None

    def test_promoting_wrapper_child_to_overlay_stops_wrapper_painting(self, headless_runner):
        from lyncui.ui import Opacity

        win, runner = _make_window(headless_runner)
        inner = _Probe(preferred=(40, 20))
        wrapper = Opacity(opacity=0.5, child=inner)
        win.add_child(wrapper)
        runner.pump_frame()
        assert inner.paint_count == 1

        win.show_overlay(inner, layer="popover", owner=win)
        runner.pump_frame()

        # 已转移到独立浮层层：旧包装器不再持有/绘制它
        assert wrapper._child is None
        assert inner not in wrapper._children
        assert inner.parent is not None
        assert win.overlay_host.layer_for(inner) is not None
