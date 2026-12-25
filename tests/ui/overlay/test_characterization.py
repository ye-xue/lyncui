"""浮层行为基线（O0.2 characterization）

目的：在 O0–O4 的破坏性重构期间锁定**当前行为**，让每一步都能回答「行为没变」。
本文件只使用既定公开入口（``Window.show_overlay`` / ``overlays`` /
``OverlayHost`` 查询 API），**不改生产代码**。

行为 → 权威用例（前者为本文件，后者为已存在的用例）：

| 行为 | 用例 |
|:---|:---|
| z 序（入栈 / 重排） | ``TestOrderBaseline``、``test_overlay_layers.TestLayerOrder`` |
| barrier 三态命中 | ``test_overlay_layers.TestHitTriState`` |
| 焦点遮挡（按插入序） | ``test_overlay_layers.TestFocusBlockingByEntryOrder``、``TestOrderBaseline`` |
| 点击外部关闭 | ``TestOutsideDismissBaseline``、``test_overlay_placement.TestOutsidePress`` |
| owner 级联销毁 | ``TestOwnerCascadeBaseline``、``tests/ui/test_overlay_owner_lifecycle.py`` |
| placement 四方向 / 翻转 / 夹取 | ``test_overlay_placement.TestResolvePosition`` / ``TestPlacementLayout`` |
| 出栈复用 / dispose | ``TestRetainedLayerBaseline``、``test_overlay_layers.TestHiddenLayerLifecycle`` |
| Message / Notification / Modal 生命周期 | ``TestLifecycleBaseline``、``tests/ui/feedback/test_message.py`` 等 |
| DComp 视觉组与脏区归因 | ``tests/ui/test_window_layers.py``（类标记 characterization） |
| 声明即占层（现状） | ``TestDeclaredOverlayBaseline``（O1.3 改为惰性 adopt，此用例将翻转） |

O5 迁移约定：本文件用例断言的都是「语义」而非实现细节，迁移到新 API 时只替换
入口（``show_overlay`` / 宿主查询），不断言新行为。
"""

import pytest

from lyncui.core.events import EventType
from lyncui.platform.rendering import BASE_LAYER
from lyncui.ui import BoxConstraints, Column, Component, Container, OverlayComponent, Text, Window

pytestmark = pytest.mark.characterization


class _Probe(Component):
    """最小叶子：固定首选尺寸，记录绘制/卸载次数与外点关闭回调。"""

    def __init__(self, preferred=(100, 100), **kwargs):
        super().__init__(**kwargs)
        self._preferred = preferred
        self.paint_count = 0
        self.unmount_count = 0
        self.outside_presses = []

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(*self._preferred)
        return (self.width, self.height)

    def render(self, context):
        self.paint_count += 1

    def on_unmount(self):
        self.unmount_count += 1

    def _on_overlay_outside_press(self, x, y):
        self.outside_presses.append((x, y))
        self.visible = False
        self.request_layout()


class _DeclaredPanel(OverlayComponent):
    """声明式浮层：``default_layer`` 的 v0.7.0 等价物（类属性 + 挂载自注册）。"""

    default_layer = "modal"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.visible = False


def _make_window(headless_runner, width=320, height=240):
    win = Window(title="characterization", width=width, height=height)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


def _entries_in_visual_order(win):
    """当前帧视觉组里的条目 token（不含 BASE_LAYER），按插入序（底 → 顶）。"""
    return [token for token, _component in win.overlay_host._visual_layers() if token is not BASE_LAYER]


# ==================== z 序 ====================


class TestOrderBaseline:
    def test_stack_order_is_visual_and_hit_order(self, headless_runner):
        win, runner = _make_window(headless_runner)
        first = _Probe()
        second = _Probe()
        win.show_overlay(first, layer="tooltip")
        win.show_overlay(second, layer="tooltip")
        runner.pump_frame()

        # 每条目一个视觉组 token；插入序 = z 序
        layer = win.overlay_host.layer_for(first)
        assert win.overlay_host.layer_for(second) is layer
        assert _entries_in_visual_order(win) == [first, second]
        assert layer.children == [first, second]
        assert win.find_component_at(5, 5) is second
        assert win.overlays == (first, second)

        win.overlay_host.move_to_front(first)
        assert _entries_in_visual_order(win) == [second, first]
        assert win.find_component_at(5, 5) is first
        assert win.overlays == (second, first)

    def test_z_authority_is_records_insertion_order(self, headless_runner):
        """**ADR 0005 基线**：z 序 = ``_records`` 条目插入序。

        宿主层与层内子节点顺序只承担布局职责，不再决定 z 序。
        """
        win, runner = _make_window(headless_runner)
        first = _Probe()
        second = _Probe()
        win.show_overlay(first, layer="tooltip")
        win.show_overlay(second, layer="tooltip")
        runner.pump_frame()

        manager = win.overlay_host
        layer = manager.layer_for(first)
        layer_order_before = [child.name for child in manager._children if hasattr(child, "name")]

        win.overlay_host.move_to_front(first)

        entries = [entry.component for entry in win.overlay_host._entries]
        assert entries == [second, first]
        # 层内子节点顺序不参与 z 序（仍为绑定顺序）
        assert layer.children == [first, second]
        # 命名层顺序不因条目重排改变
        assert [child.name for child in manager._children if hasattr(child, "name")] == layer_order_before


# ==================== 出栈复用 / dispose ====================


class TestRetainedLayerBaseline:
    def test_hide_retains_layer_and_reopen_reuses_it(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = _Probe()
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()
        layer = win.overlay_host.layer_for(panel)
        assert layer is not None and layer.child is panel

        win.overlay_host.release(panel)
        runner.pump_frame()

        # 出栈 = 隐藏并保留层与实例（不 unmount、不重建）
        assert panel.visible is False
        assert panel.unmount_count == 0
        assert win.overlay_host.layer_for(panel) is layer
        assert win.overlays == ()

        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        assert panel.visible is True
        assert win.overlay_host.layer_for(panel) is layer
        assert win.overlays == (panel,)

    def test_hidden_layer_excluded_from_visuals_hit_and_focus(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Text("content")
        win.add_child(content)
        modal = _Probe()
        win.show_overlay(modal, layer="modal")
        runner.pump_frame()

        assert win.overlay_host.is_blocked_by_opaque(content) is True

        win.overlay_host.release(modal)
        runner.pump_frame()

        # 隐藏但保留的条目不参与绘制/命中/焦点遮挡
        assert _entries_in_visual_order(win) == []
        assert win.find_component_at(5, 5) is not modal
        assert win.overlay_host.is_blocked_by_opaque(content) is False

    def test_dispose_unmounts_and_removes_layer(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = _Probe()
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        win.overlay_host.dispose(panel)

        assert win.overlay_host.layer_for(panel) is None
        assert win.overlay_host.contains(panel) is False
        assert panel.unmount_count == 1
        assert panel._is_mounted is False
        assert panel.parent is None


# ==================== owner 级联 ====================


class TestOwnerCascadeBaseline:
    def test_owner_unmount_disposes_active_and_retained_overlays(self, headless_runner):
        win, runner = _make_window(headless_runner)
        page = Column(children=[Text("page")])
        win.add_child(page)
        runner.pump_frame()

        active = _DeclaredPanel()
        retained = _DeclaredPanel()
        page.add_child(active)
        page.add_child(retained)
        active.show()
        retained.show()
        win.overlay_host.release(retained)  # 出栈但保留层

        assert active.logical_parent is page
        assert win.overlay_host.contains(active) is True
        assert win.overlay_host.contains(retained) is False
        assert win.overlay_host.layer_for(retained) is not None

        win.remove_child(page)  # 声明者卸载

        for panel in (active, retained):
            assert win.overlay_host.contains(panel) is False
            assert win.overlay_host.layer_for(panel) is None
            assert panel._is_mounted is False


# ==================== 惰性采用（O1.3） ====================


class TestDeclaredOverlayBaseline:
    def test_declared_but_hidden_overlay_does_not_occupy_layer(self, headless_runner):
        """O1.3：``OverlayComponent`` 挂载不建层，首次 ``show()`` 才 adopt。

        声明但从未显示的浮层不占层、不参与栈/命中；show 后才出现在层内。
        """
        win, runner = _make_window(headless_runner)
        page = Column(children=[Text("page")])
        win.add_child(page)
        runner.pump_frame()

        panel = _DeclaredPanel()
        page.add_child(panel)  # 挂载（未 show）
        runner.pump_frame()

        assert panel.visible is False
        assert win.overlay_host.layer_for(panel) is None
        assert win.overlay_host.contains(panel) is False
        assert win.find_component_at(5, 5) is not panel

        panel.show()
        runner.pump_frame()

        layer = win.overlay_host.layer_for(panel)
        assert layer is not None and layer.name == "modal"
        assert win.overlay_host.contains(panel) is True
        assert win.find_component_at(5, 5) is panel


# ==================== 点击外部关闭 ====================


class TestOutsideDismissBaseline:
    def test_outside_press_passes_through_and_component_notified(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=320, height=240)
        content_events = []
        content.on(EventType.MOUSE_DOWN, lambda event: content_events.append("down"))
        win.add_child(content)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(panel, layer="tooltip", dismiss_on_outside_click=True)
        runner.pump_frame()

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 200, 200)

        assert panel.outside_presses == [(200, 200)]
        assert panel.visible is False
        # 默认放行（Flutter consumeOutsideTap=false）：关闭浮层的同一击继续落到内容区
        assert content_events == ["down"]

    def test_consume_outside_press_swallows_event(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=320, height=240)
        content_events = []
        content.on(EventType.MOUSE_DOWN, lambda event: content_events.append("down"))
        win.add_child(content)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(panel, layer="tooltip", dismiss_on_outside_click=True, consume_outside_press=True)
        runner.pump_frame()

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 200, 200)

        assert panel.outside_presses == [(200, 200)]
        assert panel.visible is False
        assert content_events == []

    def test_inside_press_is_not_dismissed(self, headless_runner):
        win, runner = _make_window(headless_runner)
        content = Container(width=320, height=240)
        win.add_child(content)
        panel = _Probe(preferred=(120, 80))
        win.show_overlay(panel, layer="tooltip", dismiss_on_outside_click=True)
        runner.pump_frame()

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 10, 10)

        assert panel.outside_presses == []
        assert panel.visible is True


# ==================== Message / Notification / Modal 生命周期 ====================


class TestLifecycleBaseline:
    def test_message_show_queue_and_layer_lifecycle(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.message.max_count = 2
        win.message.duration = 10000.0
        view = win.message.view
        runner.pump_frame()

        layer = win.overlay_host.layer_for(view)
        assert layer is not None and layer.name == "message"

        first_id = win.message.open("第一条")
        win.message.open("第二条")
        third_id = win.message.open("第三条")
        runner.pump_frame()

        # 上限语义：max_count=2，第三条到达时移除最旧条目不排队
        assert len(win.message.active_messages) == 2
        remaining_ids = [m.id for m in win.message.active_messages]
        assert first_id not in remaining_ids
        assert remaining_ids[-1] == third_id
        assert win.overlay_host.contains(view) is True

        win.message.destroy(third_id)
        view.hide()  # 宿主隐藏：层保留、实例复用
        runner.pump_frame()

        assert view.visible is False
        assert win.overlay_host.layer_for(view) is layer
        # 组件级 hide 只切可见性，条目仍在（出栈请用 host.release）
        assert win.overlays == (view,)
        assert win.find_component_at(5, 5) is win

    def test_dialog_is_single_modal_layer_component(self, headless_runner):
        win, runner = _make_window(headless_runner)

        dialog = win.modal.info("内容", title="提示").component
        runner.pump_frame()

        layer = win.overlay_host.layer_for(dialog)
        assert layer is not None and layer.name == "modal"
        assert _entries_in_visual_order(win) == [dialog]
        assert dialog.visible is True
        # 遮罩命中由 Modal 自身处理（barrier 层）
        assert win.find_component_at(5, 5) is dialog

        dialog.hide()
        runner.pump_frame()

        # 隐藏保留层与实例（可再次 show），不再参与命中
        assert win.overlay_host.layer_for(dialog) is layer
        assert win.overlays == (dialog,)  # 组件级 hide 不改变栈成员
        assert win.find_component_at(5, 5) is not dialog

        dialog.show()
        runner.pump_frame()
        assert win.overlay_host.layer_for(dialog) is layer
        assert win.find_component_at(5, 5) is dialog
