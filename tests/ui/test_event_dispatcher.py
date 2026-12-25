"""P2-4: EventDispatcher 独立单测

覆盖：
- 三阶段事件流：捕获（根→目标）→ 目标 → 冒泡（目标→根）
- capture=True 回调仅捕获阶段触发；stop_propagation 行为
- KEY_DOWN 无焦点树遍历
- 悬停追踪：ENTER/LEAVE 沿公共祖先链分发（DOM mouseenter/mouseleave 语义）
"""

from types import SimpleNamespace

from lyncui.core.events import Event, EventType, MouseEvent, MouseInputEvent
from lyncui.ui.core import Component
from lyncui.ui.window.event_dispatcher import EventDispatcher


class _SimpleEvent(Event):
    def __init__(self, event_type: EventType = EventType.MOUSE_MOVE):
        super().__init__(event_type)

    def get_data(self):
        return None


class _Target(Component):
    """可注册回调的测试组件"""

    def __init__(self):
        super().__init__()
        self.log = []


def _make_tree():
    root = Component()
    parent = _Target()
    child = _Target()
    sibling = _Target()
    root.add_child(parent)
    parent.add_child(child)
    parent.add_child(sibling)
    return root, parent, child, sibling


class TestThreePhaseDispatch:
    def test_capture_target_bubble_order(self):
        """root 为传播边界（不派发到自身），捕获/冒泡围绕目标组件"""
        root, parent, child, _ = _make_tree()
        dispatcher = EventDispatcher(root)

        order = []
        parent.on(EventType.MOUSE_MOVE, lambda e: order.append("parent-bubble"))
        parent.on(EventType.MOUSE_MOVE, lambda e: order.append("parent-capture"), capture=True)
        child.on(EventType.MOUSE_MOVE, lambda e: order.append("target"))

        dispatcher.dispatch(_SimpleEvent(), child)

        assert order == ["parent-capture", "target", "parent-bubble"]

    def test_capture_stop_prevents_target_and_bubble(self):
        root, parent, child, _ = _make_tree()
        dispatcher = EventDispatcher(root)

        order = []

        def block(event):
            order.append("block")
            event.stop_propagation()

        parent.on(EventType.MOUSE_MOVE, block, capture=True)
        child.on(EventType.MOUSE_MOVE, lambda e: order.append("target"))
        parent.on(EventType.MOUSE_MOVE, lambda e: order.append("bubble"))

        dispatcher.dispatch(_SimpleEvent(), child)

        assert order == ["block"]

    def test_bubble_stop_prevents_further_propagation(self):
        root, parent, child, _ = _make_tree()
        dispatcher = EventDispatcher(root)

        order = []

        def stop(event):
            order.append("parent")
            event.stop_propagation()

        parent.on(EventType.MOUSE_MOVE, stop)
        root.on(EventType.MOUSE_MOVE, lambda e: order.append("root"))

        dispatcher.dispatch(_SimpleEvent(), child)

        assert order == ["parent"]

    def test_bubble_false_skips_bubble_phase(self):
        root, parent, child, _ = _make_tree()
        dispatcher = EventDispatcher(root)

        order = []
        parent.on(EventType.MOUSE_MOVE, lambda e: order.append("parent"))
        child.on(EventType.MOUSE_MOVE, lambda e: order.append("target"))

        dispatcher.dispatch(_SimpleEvent(), child, bubble=False)

        assert order == ["target"]

    def test_key_dispatch_to_tree(self):
        root, _, child, sibling = _make_tree()
        dispatcher = EventDispatcher(root)

        received = []
        sibling.on(EventType.KEY_DOWN, lambda e: received.append("sibling"))
        child.on(EventType.KEY_DOWN, lambda e: received.append("child"))

        dispatcher.dispatch_key_to_tree(_SimpleEvent(EventType.KEY_DOWN))

        assert "child" in received


class TestHoverTracking:
    def _enter_leave_event(self):
        return SimpleNamespace(mouse=SimpleNamespace(x=1, y=1))

    def test_enter_path_root_first(self):
        root, parent, child, _ = _make_tree()
        dispatcher = EventDispatcher(root)

        enters = []
        parent.on(EventType.MOUSE_ENTER, lambda e: enters.append("parent"))
        child.on(EventType.MOUSE_ENTER, lambda e: enters.append("child"))

        dispatcher.handle_pointer_motion(self._enter_leave_event(), child)

        assert enters == ["parent", "child"]

    def test_move_between_siblings_no_parent_echo(self):
        root, parent, child, sibling = _make_tree()
        dispatcher = EventDispatcher(root)

        # 先进入 child（初始化悬停路径），再注册监听观察兄弟切换
        dispatcher.handle_pointer_motion(self._enter_leave_event(), child)

        log = []
        parent.on(EventType.MOUSE_ENTER, lambda e: log.append("parent-enter"))
        parent.on(EventType.MOUSE_LEAVE, lambda e: log.append("parent-leave"))
        child.on(EventType.MOUSE_LEAVE, lambda e: log.append("child-leave"))
        sibling.on(EventType.MOUSE_ENTER, lambda e: log.append("sibling-enter"))

        dispatcher.handle_pointer_motion(self._enter_leave_event(), sibling)

        assert log == ["child-leave", "sibling-enter"]

    def test_leave_all_on_pointer_exit(self):
        root, parent, child, _ = _make_tree()
        dispatcher = EventDispatcher(root)

        leaves = []
        parent.on(EventType.MOUSE_LEAVE, lambda e: leaves.append("parent"))
        child.on(EventType.MOUSE_LEAVE, lambda e: leaves.append("child"))

        dispatcher.handle_pointer_motion(self._enter_leave_event(), child)
        dispatcher.handle_pointer_motion(self._enter_leave_event(), None)

        assert leaves == ["child", "parent"]

    def test_take_last_component_resets(self):
        root, _, child, _ = _make_tree()
        dispatcher = EventDispatcher(root)

        assert dispatcher.tracking_initialized is False
        dispatcher.handle_pointer_motion(self._enter_leave_event(), child)
        assert dispatcher.tracking_initialized is True
        assert dispatcher.take_last_component() is child
        assert dispatcher.last_component is None


class TestMouseEventSource:
    def test_enter_leave_events_do_not_bubble(self):
        root, parent, child, _ = _make_tree()
        dispatcher = EventDispatcher(root)

        parent_received = []
        parent.on(EventType.MOUSE_ENTER, lambda e: parent_received.append(e))

        dispatcher.handle_pointer_motion(SimpleNamespace(mouse=SimpleNamespace(x=1, y=1)), child)

        # parent 收到自己的 ENTER（路径成员），但 child 的 ENTER 不冒泡到 parent
        assert len(parent_received) == 1

    def test_enter_leave_event_type(self):
        root, _, child, _ = _make_tree()
        dispatcher = EventDispatcher(root)

        received = []
        child.on(EventType.MOUSE_ENTER, lambda e: received.append(e))

        dispatcher.handle_pointer_motion(SimpleNamespace(mouse=SimpleNamespace(x=1, y=1)), child)

        assert isinstance(received[0], MouseInputEvent)
        assert isinstance(received[0].mouse, MouseEvent)
