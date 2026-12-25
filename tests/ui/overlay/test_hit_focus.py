"""命中 / 焦点 / barrier / 焦点陷阱（O1.4）

验收面（TODO O1.4）：

- barrier 三态与 0.7 一致（命中浮层 / barrier 未命中 None / 落到内容 / fallback）；
- 焦点遮挡按插入序：内容看所有可见 barrier 条目，条目只看其上方条目；
- Tab / Shift+Tab 遍历：内容逻辑树在前、条目按插入序，被遮挡者不参与；
- ``focus_trap``（modal / loading / fullscreen）内 Tab 不逃逸；
- 浮层出现/隐藏后校正焦点与鼠标捕获。
"""

from lyncui.core.events import EventType
from lyncui.ui import BoxConstraints, Column, Component, Container, Modal, Text, Window


class _Focusable(Component):
    """最小可聚焦叶子（注册到 FocusManager，固定尺寸）。"""

    def __init__(self, name: str, **kwargs):
        super().__init__(**kwargs)
        self.name = name
        self.focus_events = []

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(40, 20)
        return (self.width, self.height)

    def render(self, context):
        return

    def on_mount(self):
        window = self.get_root_window()
        if window is not None:
            window.focus_manager.register(self)

    def handle_event(self, event):
        self.focus_events.append(event.type)
        super().handle_event(event)

    def __repr__(self):
        return f"_Focusable({self.name})"


def _make_window(headless_runner, content=None):
    win = Window(title="hit-focus", width=400, height=300, child=content)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


def _modal_with(*names):
    return Modal(child=Column(children=[_Focusable(name) for name in names]))


class TestBarrierTriState:
    def test_hit_focus_and_content_fallback(self, headless_runner):
        content = Container(width=400, height=300)
        win, runner = _make_window(headless_runner, content)
        panel = Container(width=100, height=100)
        win.show_overlay(panel, layer="modal")
        runner.pump_frame()

        # 1) 命中浮层 → 返回该组件
        assert win.find_component_at(10, 10) is panel
        # 2) barrier 未命中 → 拦截（None）
        assert win.find_component_at(200, 200) is None

        win.overlay_host.release(panel)
        runner.pump_frame()
        # 3) 非 barrier / 已出栈 → 落到内容区
        assert win.find_component_at(200, 200) is content
        # 4) 内容区也没有 → window fallback
        assert win.find_component_at(500, 500) is None

    def test_non_barrier_layer_does_not_block_lower_content(self, headless_runner):
        content = Container(width=400, height=300)
        win, runner = _make_window(headless_runner, content)
        panel = Container(width=100, height=100)
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        assert win.find_component_at(10, 10) is panel
        assert win.find_component_at(200, 200) is content


class TestFocusOcclusion:
    def test_content_focus_blocked_by_visible_barrier(self, headless_runner):
        """barrier 条目遮挡其下方内容（内容区 = 插入序下方）。"""
        inner = _Focusable("a")
        win, runner = _make_window(headless_runner, Column(children=[inner]))
        modal = _modal_with("c1")
        win.show_overlay(modal, layer="modal")
        runner.pump_frame()

        assert win.overlay_host.is_blocked_by_opaque(inner) is True
        # 焦点陷阱协议（F-INFRA-03）：barrier 条目打开时焦点移入条目内，
        # 不留在被遮挡的内容上。
        focused = win.focus_manager.get_focused()
        assert focused is not None
        assert win.overlay_host._entry_root_of(focused) is modal
        # 被遮挡内容不可聚焦：请求被拒绝，焦点仍留在 modal 内
        win.focus_manager.request_focus(inner)
        assert win.focus_manager.get_focused() is focused

        c1 = modal._children[0]._children[0]
        assert win.overlay_host.is_blocked_by_opaque(c1) is False
        win.focus_manager.request_focus(c1)
        assert win.focus_manager.get_focused() is c1

    def test_lower_overlay_blocked_but_upper_overlay_allowed(self, headless_runner):
        """barrier 条目只遮挡其下方（插入序更早）的条目。"""
        win, runner = _make_window(headless_runner, Text("content"))
        lower = _Focusable("lower")
        upper = _Focusable("upper")
        win.show_overlay(lower, layer="tooltip")
        modal = _modal_with("c1")
        win.show_overlay(modal, layer="modal")  # barrier 在中间
        win.show_overlay(upper, layer="tooltip")  # 后插入 → 在 modal 之上
        runner.pump_frame()

        assert win.overlay_host.is_blocked_by_opaque(lower) is True
        assert win.overlay_host.is_blocked_by_opaque(upper) is False
        # 焦点陷阱协议：焦点已在 modal 条目内；被遮挡的下层条目不可聚焦
        focused = win.focus_manager.get_focused()
        assert focused is not None
        assert win.overlay_host._entry_root_of(focused) is modal
        win.focus_manager.request_focus(lower)
        assert win.focus_manager.get_focused() is focused
        win.focus_manager.request_focus(upper)
        assert win.focus_manager.get_focused() is upper

    def test_hidden_barrier_restores_focusability(self, headless_runner):
        inner = _Focusable("a")
        win, runner = _make_window(headless_runner, Column(children=[inner]))
        modal = _modal_with("c1")
        win.show_overlay(modal, layer="modal")
        runner.pump_frame()
        # 焦点陷阱协议：打开即把焦点移入 modal（不清空、也不留在被遮挡内容上）
        assert win.focus_manager.get_focused() is not inner
        assert win.focus_manager.get_focused() is not None

        modal.hide()
        runner.pump_frame()

        assert win.overlay_host.is_blocked_by_opaque(inner) is False
        win.focus_manager.request_focus(inner)
        assert win.focus_manager.get_focused() is inner


class TestTabTraversal:
    def test_tab_cycles_content_in_tree_order(self, headless_runner):
        a = _Focusable("a")
        b = _Focusable("b")
        win, runner = _make_window(headless_runner, Column(children=[a, b]))

        win.focus_manager.focus_next()
        assert win.focus_manager.get_focused() is a
        win.focus_manager.focus_next()
        assert win.focus_manager.get_focused() is b
        win.focus_manager.focus_next()
        assert win.focus_manager.get_focused() is a
        win.focus_manager.focus_next(backward=True)
        assert win.focus_manager.get_focused() is b

    def test_tab_key_moves_focus_and_is_consumed(self, headless_runner):
        a = _Focusable("a")
        b = _Focusable("b")
        win, runner = _make_window(headless_runner, Column(children=[a, b]))

        runner.dispatch_key(EventType.KEY_DOWN, key_code=9)  # Tab
        assert win.focus_manager.get_focused() is a
        runner.dispatch_key(EventType.KEY_DOWN, key_code=9)
        assert win.focus_manager.get_focused() is b
        runner.dispatch_key(EventType.KEY_DOWN, key_code=9, shift=True)  # Shift+Tab
        assert win.focus_manager.get_focused() is a

    def test_modal_focus_trap_keeps_tab_inside(self, headless_runner):
        a = _Focusable("a")
        b = _Focusable("b")
        win, runner = _make_window(headless_runner, Column(children=[a, b]))
        modal = _modal_with("c1", "c2")
        win.show_overlay(modal, layer="modal")
        runner.pump_frame()

        order = win.focus_manager.focus_order()
        # Modal 自身的关闭件 / 按钮现在也是合法的焦点停靠点（P1-A 焦点接入），
        # 无 name 的组件不参与命名断言；关键契约是「内容 a/b 被 barrier 遮挡不参与」。
        names = [getattr(component, "name", None) for component in order]
        assert [name for name in names if name] == ["c1", "c2"]

        # Tab 环绕不逃逸：连续 Tab 只在 modal 内组件间移动，永不到达内容 a/b
        focused_names = []
        for _ in range(len(order) + 2):
            runner.dispatch_key(EventType.KEY_DOWN, key_code=9)
            focused = win.focus_manager.get_focused()
            focused_names.append(getattr(focused, "name", None))
        assert "c1" in focused_names and "c2" in focused_names
        assert all(name in (None, "c1", "c2") for name in focused_names)


class TestHiddenFocus:
    """隐藏浮层 / 隐藏祖先子树不参与焦点（2026-11-10 架构审查修复）"""

    def test_hidden_overlay_excluded_from_focus(self, headless_runner):
        win, runner = _make_window(headless_runner, Text("content"))
        inner = _Focusable("p1")
        panel = Column(children=[inner])
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()

        assert inner in win.focus_manager.focus_order()

        panel.visible = False
        runner.pump_frame()
        assert win.focus_manager.focus_order() == []
        win.focus_manager.request_focus(inner)
        assert win.focus_manager.get_focused() is None

    def test_hidden_content_ancestor_excluded_from_focus(self, headless_runner):
        inner = _Focusable("a")
        box = Column(children=[inner])
        win, runner = _make_window(headless_runner, box)
        assert win.focus_manager.focus_order() == [inner]

        box.visible = False
        runner.pump_frame()
        assert win.focus_manager.focus_order() == []
        win.focus_manager.request_focus(inner)
        assert win.focus_manager.get_focused() is None


class TestInteractionRefresh:
    def test_focus_and_mouse_capture_released_when_blocked(self, headless_runner):
        inner = _Focusable("a")
        win, runner = _make_window(headless_runner, Column(children=[inner]))
        win.focus_manager.request_focus(inner)
        win.focus_manager.request_mouse_capture(inner)
        assert win.focus_manager.get_focused() is inner
        assert win.focus_manager.get_mouse_capture() is inner

        modal = _modal_with("c1")
        win.show_overlay(modal, layer="modal")
        runner.pump_frame()

        # 焦点陷阱协议：焦点移入 modal 内（不落在被遮挡内容上）；鼠标捕获仍被释放
        focused = win.focus_manager.get_focused()
        assert focused is not None and focused is not inner
        assert win.focus_manager.get_mouse_capture() is None
