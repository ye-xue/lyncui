"""声明父 / 宿主父分离（O1.1）

ADR 0004 §5 不变量 1/2/6：每个组件有 ``logical_parent``（声明关系）与 ``parent``
（宿主关系）。采用（adopt）只改宿主父，不改声明父：

- context、事件捕获/冒泡、生命周期所有权沿 ``logical_parent``；
- layout / paint / hit-test / 绝对坐标沿 ``parent``；
- ``logical_children`` 是只读投影，不驱动 layout / mount / unmount。

本文件锁定 O1.1 的验收标准：普通组件零行为变化；被采用组件保留声明者；
事件与 context 跨采用；声明者卸载级联销毁且不重复 unmount。
"""

from lyncui.core import create_context, use_context
from lyncui.core.events import EventType
from lyncui.ui import BoxConstraints, Column, Component, OverlayComponent, Padding, Provider, Text, Window

CTX = create_context("default")


class _BoxMixin:
    """固定首选尺寸 + 单子组件布局的最小实现。"""

    def __init__(self, preferred=(100, 100), **kwargs):
        self._preferred = preferred
        super().__init__(**kwargs)

    def layout(self, constraints: BoxConstraints):
        width, height = constraints.constrain(*self._preferred)
        for child in self._children:
            child_w, child_h = child.layout(BoxConstraints.loose(width, height))
            child.set_bounds_internal(0, 0, child_w, child_h)
        self.width, self.height = width, height
        return (self.width, self.height)

    def render(self, context):
        return


class _Box(_BoxMixin, Component):
    pass


class _Panel(_BoxMixin, OverlayComponent):
    default_layer = "modal"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.visible = False


class _ContextProbe(_Box):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.ctx_value = None

    def on_mount(self):
        self.ctx_value = use_context(CTX)


def _make_window(headless_runner, content=None):
    win = Window(title="logical-parent", width=400, height=300, child=content)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


# ==================== 基础语义 ====================


class TestLogicalParentBasics:
    def test_inline_component_logical_parent_is_parent(self, headless_runner):
        page = Column(children=[Text("a"), Text("b")])
        _win, _runner = _make_window(headless_runner, page)

        assert page.logical_parent is page.parent
        assert page.parent is not None
        child = page.children[0]
        assert child.logical_parent is page
        assert page.logical_children == page.children

    def test_adopted_component_keeps_declarer_as_logical_parent(self, headless_runner):
        panel = _Panel()
        page = Column(children=[Text("page"), panel])
        win, runner = _make_window(headless_runner, page)

        panel.show()
        runner.pump_frame()

        layer = win.overlay_host.layer_for(panel)
        assert layer is not None
        # 宿主父改变、声明父不变
        assert panel.parent is layer
        assert panel.logical_parent is page
        # 声明子投影包含被采用组件，宿主子列表不包含
        assert panel in page.logical_children
        assert panel not in page.children

    def test_nested_declaration_keeps_nearest_declarer(self, headless_runner):
        panel = _Panel()
        inner = Column(children=[Text("inner"), panel])
        outer = Column(children=[Text("outer"), inner])
        win, runner = _make_window(headless_runner, outer)

        panel.show()
        runner.pump_frame()

        assert panel.logical_parent is inner
        assert panel in inner.logical_children
        assert panel not in outer.logical_children
        assert outer.logical_children == [child for child in outer.children]

    def test_window_level_overlay_is_declared_by_window(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = _Box()

        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        assert panel.parent is win.overlay_host.layer_for(panel)
        assert panel.logical_parent is win
        assert panel in win.logical_children

    def test_internal_layers_are_not_logical_children(self, headless_runner):
        panel = _Panel()
        page = Column(children=[Text("page"), panel])
        win, runner = _make_window(headless_runner, page)
        panel.show()
        runner.pump_frame()

        layer = win.overlay_host.layer_for(panel)
        assert layer not in page.logical_children
        assert win.overlay_host not in page.logical_children
        # 宿主树仍按 parent：base -> manager -> window
        assert win.overlay_host.parent is win
        assert page.parent is win.overlay_host.base_layer


# ==================== 事件路径 ====================


class TestEventPath:
    def test_bubble_and_capture_reach_declarer(self, headless_runner):
        panel = _Panel(preferred=(100, 100))
        probe = _Box(preferred=(50, 50))
        panel.add_child(probe)

        page = Column(children=[Text("page"), panel])
        # 页面偏移到 (20, 10)：用于验证 local 坐标相对 current_target
        holder = Padding(padding=(20, 10, 0, 0), child=page)
        win, runner = _make_window(headless_runner, holder)

        events = []

        def on_page_capture(event):
            events.append(("capture", event.local_x, event.local_y))

        def on_page_bubble(event):
            events.append(("bubble", event.local_x, event.local_y))

        page.on(EventType.MOUSE_DOWN, on_page_capture, capture=True)
        page.on(EventType.MOUSE_DOWN, on_page_bubble)

        panel.show()
        runner.pump_frame()

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 10, 10)

        # 命中沿宿主树（浮层在 (0,0)，probe 为 target）；捕获/冒泡沿声明树
        assert win.find_component_at(10, 10) is probe
        phases = [name for name, _x, _y in events]
        assert phases == ["capture", "bubble"]
        # local 坐标随 current_target 切换：页面绝对位置 (20, 10)
        assert events[0][1:] == (-10, 0)
        assert events[1][1:] == (-10, 0)

    def test_stop_propagation_at_declarer_handler(self, headless_runner):
        panel = _Panel()
        page = Column(children=[Text("page"), panel])
        win, runner = _make_window(headless_runner, page)

        calls = []
        outer = _Box(preferred=(400, 300))
        outer.on(EventType.MOUSE_DOWN, lambda event: calls.append("outer"))

        page.on(
            EventType.MOUSE_DOWN,
            lambda event: (calls.append("page"), event.stop_propagation()),
        )

        panel.show()
        runner.pump_frame()
        win.add_child(outer)  # 内容区兜底目标（未被命中时不会触发）

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 5, 5)

        assert calls == ["page"]
        assert win.find_component_at(5, 5) is panel


# ==================== context 跨采用 ====================


class TestContextAcrossAdoption:
    def test_late_child_reads_provider_at_declaration_site(self, headless_runner):
        page = Column(children=[Text("page")])
        provider = Provider(context=CTX, value="provided", child=lambda: page)
        win, runner = _make_window(headless_runner, provider)

        # 命令式采用：组件在 Provider 作用域外挂载（_context_node 为空），
        # 晚到子组件必须沿 logical_parent 读到声明处的 Provider。
        panel = _Panel()
        win.show_overlay(panel, layer="modal", owner=page)
        runner.pump_frame()

        probe = _ContextProbe()
        panel.add_child(probe)
        runner.pump_frame()

        assert probe.ctx_value == "provided"


# ==================== 所有权级联 ====================


class TestOwnershipCascade:
    def test_declarer_unmount_disposes_overlay_once(self, headless_runner):
        panel = _Panel()
        page = Column(children=[Text("page"), panel])
        win, runner = _make_window(headless_runner, page)
        panel.show()
        runner.pump_frame()

        unmounts = []
        panel.on(EventType.MOUSE_DOWN, lambda event: None)
        original_on_unmount = panel.on_unmount

        def _on_unmount():
            unmounts.append("panel")
            original_on_unmount()

        panel.on_unmount = _on_unmount  # type: ignore[method-assign]

        win.remove_child(page)

        assert unmounts == ["panel"]
        assert panel._is_mounted is False
        assert panel.logical_parent is None
        assert win.overlay_host.layer_for(panel) is None
        assert panel not in page.logical_children

        # 幂等：重复卸载不产生第二次 on_unmount
        page.unmount()
        assert unmounts == ["panel"]

    def test_dispose_clears_logical_parent(self, headless_runner):
        panel = _Panel()
        page = Column(children=[Text("page"), panel])
        win, runner = _make_window(headless_runner, page)
        panel.show()
        runner.pump_frame()
        assert panel.logical_parent is page

        win.overlay_host.dispose(panel)

        assert panel.logical_parent is None
        assert panel not in page.logical_children

    def test_hidden_retained_overlay_is_still_logical_child(self, headless_runner):
        panel = _Panel()
        page = Column(children=[Text("page"), panel])
        win, runner = _make_window(headless_runner, page)
        panel.show()
        runner.pump_frame()

        win.overlay_host.release(panel)  # 出栈保留层

        assert panel.visible is False
        assert panel.parent is not None  # 层仍持有
        assert panel.logical_parent is page


# ==================== logical_children 不驱动布局/挂载 ====================


class TestLogicalChildrenDoNotDriveLayout:
    def test_logical_children_does_not_relayout_adopted_child(self, headless_runner):
        panel = _Panel(preferred=(90, 40))
        page = Column(children=[Text("page"), panel])
        win, runner = _make_window(headless_runner, page)
        panel.show()
        runner.pump_frame()

        # 被采用组件由宿主层布局：offset/size 来自层 (0,0) 与自身首选尺寸
        assert (panel.offset_x, panel.offset_y) == (0, 0)
        assert (panel.width, panel.height) == (90, 40)
        assert panel in page.logical_children
        assert win.overlay_host.layer_for(panel).child is panel

    def test_layout_and_hit_test_follow_host_parent(self, headless_runner):
        panel = _Panel(preferred=(60, 30))
        page = Column(children=[Text("page"), panel])
        win, runner = _make_window(headless_runner, page)
        panel.show()
        runner.pump_frame()

        # 视觉/命中在窗口层 (0,0)，不在页面内流的 Column 位置
        assert win.find_component_at(5, 5) is panel
        assert panel.get_absolute_position() == (0.0, 0.0)
        assert panel.parent is win.overlay_host.layer_for(panel)
        assert panel.parent.parent is win.overlay_host
