"""Window + OverlayHost 集成（O5.1，替代旧栈集成用例）

覆盖新模型的关键集成语义：

- Window 唯一直接子组件是 OverlayHost（tight 窗口）；
- 内容区走 ``add_child`` 等（BaseLayer，无条目）；
- 浮层走 ``show_overlay`` / ``overlays`` / ``host.release`` / ``host.dispose``；
- z 序 = 条目插入序；层“隐藏但保留”可复用；
- 视觉组 token：内容区 BASE_LAYER + 每个活动条目一个 token；
- barrier 命中 / 焦点遮挡按插入序；
- 窗口 resize / unmount / close 清理。
"""

from lyncui.core.events import EventType
from lyncui.platform.rendering import BASE_LAYER
from lyncui.ui import BoxConstraints, Column, Component, Container, Text, Window


class _Probe(Component):
    def __init__(self, name: str = "probe", **kwargs):
        super().__init__(**kwargs)
        self.name = name

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(10, 10)
        return (self.width, self.height)

    def render(self, context):
        return


def _make_window(headless_runner, child=None):
    win = Window(title="host-integration", width=400, height=300, child=child)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestWindowStructure:
    def test_window_has_single_tight_host_child(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        assert win._children == [win.overlay_host]
        assert win.overlay_host.width == win.width
        assert win.overlay_host.height == win.height

    def test_content_goes_to_base_layer_without_entries(self, headless_runner):
        content = Text("page")
        win, _runner = _make_window(headless_runner, content)
        host = win.overlay_host
        assert content.parent is host.base_layer
        assert host._entry_count == 0
        assert win.overlays == ()


class TestContentOperations:
    def test_add_insert_remove_replace(self, headless_runner):
        win, runner = _make_window(headless_runner)
        a, b, c = Text("a"), Text("b"), Text("c")

        win.add_child(a)
        win.add_child(b)
        runner.pump_frame()
        base = win.overlay_host.base_layer
        assert base.children == [a, b]

        win.insert_child(0, c)
        assert base.children == [c, a, b]

        win.remove_child(a)
        assert base.children == [c, b]

        replacement = Text("b2")
        win.replace_child(b, replacement)
        assert base.children == [c, replacement]
        assert win.overlay_host._entry_count == 0

        win.clear_children()
        assert base.children == []
        assert win.overlay_host._entry_count == 0


class TestOverlayLifecycle:
    def test_show_release_dispose(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = Container(width=80, height=40)

        win.show_overlay(panel, layer="popover")
        runner.pump_frame()
        host = win.overlay_host
        layer = host.layer_for(panel)
        assert layer is not None and layer.name == "popover"
        assert host.contains(panel) is True
        assert host._get_entry(panel).barrier is False
        assert win.overlays == (panel,)
        assert win.find_component_at(5, 5) is panel

        host.release(panel)
        runner.pump_frame()
        assert host.contains(panel) is False
        assert host.layer_for(panel) is layer  # 隐藏但保留层
        assert panel.visible is False
        assert win.find_component_at(5, 5) is not panel

        host.dispose(panel)
        assert host.layer_for(panel) is None
        assert panel._is_mounted is False
        assert win.overlays == ()

    def test_modal_barrier_blocks_and_hides_lower_hits(self, headless_runner):
        content = Container(width=400, height=300)
        win, runner = _make_window(headless_runner, content)
        modal = Container(width=400, height=300)

        win.show_overlay(modal, layer="modal")
        runner.pump_frame()

        assert win.overlay_host._get_entry(modal).barrier is True
        assert win.overlay_host.is_blocked_by_opaque(content) is True
        assert win.find_component_at(200, 150) is modal

        win.overlay_host.release(modal)
        runner.pump_frame()
        assert win.overlay_host.is_blocked_by_opaque(content) is False
        assert win.find_component_at(200, 150) is content


class TestOrderAndLayers:
    def test_entry_visual_order_follows_insertion(self, headless_runner):
        win, runner = _make_window(headless_runner)
        tip = Container(width=20, height=20)
        modal = Container(width=20, height=20)

        win.show_overlay(modal, layer="modal")
        win.show_overlay(tip, layer="tooltip")
        runner.pump_frame()

        tokens = [token for token, _component in win.overlay_host._visual_layers()]
        assert tokens == [BASE_LAYER, modal, tip]
        # 命中按插入序：后显示的 tip 在上
        assert win.find_component_at(5, 5) is tip

    def test_same_layer_entries_follow_insertion(self, headless_runner):
        win, runner = _make_window(headless_runner)
        first = Container(width=40, height=40)
        second = Container(width=40, height=40)

        win.show_overlay(first, layer="popover")
        win.show_overlay(second, layer="popover")
        runner.pump_frame()
        layer = win.overlay_host.layer_for(first)
        assert layer is win.overlay_host.layer_for(second)
        assert layer.children == [first, second]
        assert win.find_component_at(5, 5) is second

        win.overlay_host.move_to_front(first)
        runner.pump_frame()
        assert win.overlays == (second, first)
        assert win.find_component_at(5, 5) is first

    def test_named_layers_are_available_presets(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        host = win.overlay_host
        loading = host.get_layer("loading")
        modal = host.get_layer("modal")
        tooltip = host.get_layer("tooltip")
        assert loading is not None and modal is not None and tooltip is not None
        # 层名单顺序只是预设创建顺序，不决定 z 序
        assert set(host.layer_names) >= {"loading", "modal", "tooltip"}


class TestResizeAndTeardown:
    def test_resize_relayouts_host_and_layers(self, headless_runner):
        win, runner = _make_window(headless_runner)
        modal = Container(width=10, height=10)
        win.show_overlay(modal, layer="modal")
        runner.pump_frame()

        win.width = 600
        win.height = 400
        win.request_layout()
        runner.pump_frame()

        assert win.overlay_host.width == 600
        assert win.overlay_host.height == 400
        layer = win.overlay_host.layer_for(modal)
        assert layer is not None and layer.width == 600 and layer.height == 400

    def test_unmount_cleans_overlays(self, headless_runner):
        win, runner = _make_window(headless_runner)
        tip = Container(width=20, height=20)
        win.show_overlay(tip, layer="tooltip")
        runner.pump_frame()

        win.unmount()

        assert win.overlay_host.contains(tip) is False
        assert tip._is_mounted is False
        assert win.overlay_host._entry_count == 0

    def test_close_clears_entries(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.show_overlay(Container(width=20, height=20), layer="tooltip")
        runner.pump_frame()
        assert win.overlay_host._entry_count == 1

        win.close()

        assert win.overlay_host._entry_count == 0
        for layer in win.overlay_host.layers:
            assert layer.children == []


class TestKeyboardFocusOrder:
    def test_focus_trap_modal_keeps_focus_inside(self, headless_runner):
        from lyncui.ui import Button

        page = Column(children=[Button(text="outside")])
        win, runner = _make_window(headless_runner, page)
        outside = page.children[0]
        win.focus_manager.request_focus(outside)
        assert win.focus_manager.get_focused() is outside

        win.show_overlay(Container(width=400, height=300), layer="modal")
        runner.pump_frame()
        assert win.focus_manager.get_focused() is None

        runner.dispatch_key(EventType.KEY_DOWN, key_code=9)  # Tab
        runner.pump_frame()
        # modal 层无 focusable：焦点不得回落到被遮挡的内容区
        assert win.focus_manager.get_focused() is None
