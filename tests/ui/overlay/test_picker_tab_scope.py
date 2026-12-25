"""非 barrier 浮层焦点作用域协议（P2 残余 A：Picker 面板 Tab 限制）。

覆盖 ``OverlayHost`` 新增的焦点作用域协议（``set_focus_scope`` /
``focus_scope_root`` / ``is_in_focus_scope``）与 ``focus_order`` 过滤：

- 作用域根 = 最靠上的可见 ``focus_scope`` 条目；取消标记 / 出层 / 销毁后失效；
- Tab / Shift+Tab 在作用域条目子树内环绕，不下沉到页面内容；
- 作用域内无可聚焦组件时 Tab 无操作（不触发页面 focus-out）；
- ``barrier + focus_trap`` 条目更靠上时陷阱优先（modal 叠在面板上仍按陷阱遍历）；
- 只影响 Tab 遍历：外点关闭 / 命中 / barrier 语义不变。

均为 headless 测试（``HeadlessRunner``）。
"""

from lyncui.core.events import EventType
from lyncui.ui import BoxConstraints, Column, Component, Container, Text, Window

_TAB = 9


class _Focusable(Component):
    """最小可聚焦叶子（注册到 FocusManager，固定尺寸）。"""

    def __init__(self, name: str, **kwargs):
        super().__init__(**kwargs)
        self.name = name

    def layout(self, constraints: BoxConstraints):
        self.width, self.height = constraints.constrain(40, 20)
        return (self.width, self.height)

    def render(self, context):
        return

    def on_mount(self):
        window = self.get_root_window()
        if window is not None:
            window.focus_manager.register(self)

    def __repr__(self):
        return f"_Focusable({self.name})"


def _make_window(headless_runner, content=None):
    win = Window(title="focus-scope", width=400, height=300, child=content)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


def _panel_with(*children, width=200, height=150):
    """浮动面板容器（浮层条目根）。"""
    if children:
        return Container(width=width, height=height, child=Column(children=list(children)))
    return Container(width=width, height=height)


class TestFocusScopeApi:
    def test_defaults_to_no_scope(self, headless_runner):
        win, runner = _make_window(headless_runner, Text("page"))
        panel = _panel_with()
        win.show_overlay(panel, layer="popover")
        runner.pump_frame()

        assert win.overlay_host.focus_scope_root() is None
        assert win.overlay_host.is_in_focus_scope(panel) is False

    def test_mark_and_clear(self, headless_runner):
        inner = _Focusable("inner")
        panel = _panel_with(inner)
        win, runner = _make_window(headless_runner, Text("page"))
        host = win.overlay_host
        win.show_overlay(panel, layer="popover")
        runner.pump_frame()

        host.set_focus_scope(panel, True)
        assert host.focus_scope_root() is panel
        assert host.is_in_focus_scope(panel) is True
        assert host.is_in_focus_scope(inner) is True
        assert host.is_in_focus_scope(win) is False

        host.set_focus_scope(panel, False)
        assert host.focus_scope_root() is None
        assert host.is_in_focus_scope(inner) is False

    def test_clear_focus_scope_clears_all_marks(self, headless_runner):
        first = _panel_with()
        second = _panel_with()
        win, runner = _make_window(headless_runner, Text("page"))
        host = win.overlay_host
        win.show_overlay(first, layer="popover")
        win.show_overlay(second, layer="popover")
        runner.pump_frame()
        host.set_focus_scope(first, True)
        host.set_focus_scope(second, True)
        assert host.focus_scope_root() is second  # 插入序最靠上

        host.clear_focus_scope()
        assert host.focus_scope_root() is None

    def test_hidden_scope_entry_is_not_active(self, headless_runner):
        panel = _panel_with()
        win, runner = _make_window(headless_runner, Text("page"))
        host = win.overlay_host
        win.show_overlay(panel, layer="popover")
        runner.pump_frame()
        host.set_focus_scope(panel, True)
        assert host.focus_scope_root() is panel

        panel.visible = False
        assert host.focus_scope_root() is None

    def test_topmost_marked_entry_wins(self, headless_runner):
        first = _panel_with()
        second = _panel_with()
        win, runner = _make_window(headless_runner, Text("page"))
        host = win.overlay_host
        first_handle = win.show_overlay(first, layer="popover")
        second_handle = win.show_overlay(second, layer="popover")
        runner.pump_frame()
        host.set_focus_scope(first, True)
        host.set_focus_scope(second, True)
        assert host.focus_scope_root() is second

        second_handle.close()  # release：出层 + 隐藏 → 回落到下层作用域
        runner.pump_frame()
        assert host.focus_scope_root() is first
        assert first_handle.is_open is True


class TestFocusScopeTabTraversal:
    def test_tab_cycles_inside_scope(self, headless_runner):
        content_a = _Focusable("content-a")
        content_b = _Focusable("content-b")
        f1 = _Focusable("f1")
        f2 = _Focusable("f2")
        win, runner = _make_window(headless_runner, Column(children=[content_a, content_b]))
        win.focus_manager.request_focus(content_a)

        panel = _panel_with(f1, f2)
        win.show_overlay(panel, layer="popover")
        win.overlay_host.set_focus_scope(panel, True)
        runner.pump_frame()

        names = []
        for _ in range(3):
            runner.dispatch_key(EventType.KEY_DOWN, _TAB)
            names.append(getattr(win.focus_manager.get_focused(), "name", None))
        # 顺序集合 = 作用域子树内可聚焦件；页面内容不参与
        assert names == ["f1", "f2", "f1"]

        # Shift+Tab 反向环绕，同样不逃逸
        runner.dispatch_key(EventType.KEY_DOWN, _TAB, shift=True)
        assert getattr(win.focus_manager.get_focused(), "name", None) == "f2"

    def test_focus_outside_scope_enters_scope_on_tab(self, headless_runner):
        content_a = _Focusable("content-a")
        f1 = _Focusable("f1")
        win, runner = _make_window(headless_runner, Column(children=[content_a]))
        win.focus_manager.request_focus(content_a)

        panel = _panel_with(f1)
        win.show_overlay(panel, layer="popover")
        win.overlay_host.set_focus_scope(panel, True)
        runner.pump_frame()

        runner.dispatch_key(EventType.KEY_DOWN, _TAB)
        assert win.focus_manager.get_focused() is f1

    def test_tab_noop_when_scope_has_no_focusable(self, headless_runner):
        content_a = _Focusable("content-a")
        content_b = _Focusable("content-b")
        win, runner = _make_window(headless_runner, Column(children=[content_a, content_b]))
        focus_outs = []
        content_a.on(EventType.FOCUS_OUT, lambda event: focus_outs.append(event))
        win.focus_manager.request_focus(content_a)

        panel = _panel_with()  # 面板内无任何可聚焦组件
        win.show_overlay(panel, layer="popover")
        win.overlay_host.set_focus_scope(panel, True)
        runner.pump_frame()

        for _ in range(3):
            runner.dispatch_key(EventType.KEY_DOWN, _TAB)
        # 作用域内无可聚焦件：Tab 无操作，不下沉到页面（不触发 focus-out）
        assert win.focus_manager.get_focused() is content_a
        assert focus_outs == []

    def test_release_clears_scope_and_restores_page_order(self, headless_runner):
        content_a = _Focusable("content-a")
        content_b = _Focusable("content-b")
        f1 = _Focusable("f1")
        win, runner = _make_window(headless_runner, Column(children=[content_a, content_b]))
        win.focus_manager.request_focus(content_a)

        panel = _panel_with(f1)
        handle = win.show_overlay(panel, layer="popover")
        win.overlay_host.set_focus_scope(panel, True)
        runner.pump_frame()
        runner.dispatch_key(EventType.KEY_DOWN, _TAB)
        assert win.focus_manager.get_focused() is f1

        handle.close()
        runner.pump_frame()
        assert win.overlay_host.focus_scope_root() is None

        win.focus_manager.request_focus(content_a)
        runner.dispatch_key(EventType.KEY_DOWN, _TAB)
        assert win.focus_manager.get_focused() is content_b

    def test_dispose_clears_scope_mark(self, headless_runner):
        content_a = _Focusable("content-a")
        win, runner = _make_window(headless_runner, Column(children=[content_a]))
        win.focus_manager.request_focus(content_a)

        panel = _panel_with(_Focusable("f1"))
        handle = win.show_overlay(panel, layer="popover")
        win.overlay_host.set_focus_scope(panel, True)
        runner.pump_frame()
        assert win.overlay_host.focus_scope_root() is panel

        handle.dispose()
        runner.pump_frame()
        assert win.overlay_host.focus_scope_root() is None
        assert win.overlay_host.is_in_focus_scope(panel) is False


class TestFocusScopeTrapPriority:
    def test_modal_focus_trap_takes_priority_over_scope(self, headless_runner):
        content_a = _Focusable("content-a")
        content_b = _Focusable("content-b")
        win, runner = _make_window(headless_runner, Column(children=[content_a, content_b]))
        win.focus_manager.request_focus(content_a)

        picker_panel = _panel_with()  # 非 barrier 面板作用域（无焦点件）
        win.show_overlay(picker_panel, layer="popover")
        win.overlay_host.set_focus_scope(picker_panel, True)
        runner.pump_frame()

        f1 = _Focusable("f1")
        f2 = _Focusable("f2")
        modal_panel = _panel_with(f1, f2)
        modal_handle = win.show_overlay(modal_panel, layer="modal")
        runner.pump_frame()
        assert win.focus_manager.get_focused() is f1  # 陷阱进入

        names = []
        for _ in range(3):
            runner.dispatch_key(EventType.KEY_DOWN, _TAB)
            names.append(getattr(win.focus_manager.get_focused(), "name", None))
        # modal barrier trap 优先：Tab 在 modal 内环绕，不被下层 scope 裁剪
        assert names == ["f2", "f1", "f2"]

        # 陷阱关闭后下层作用域重新生效：无焦点件 → Tab 无操作，不落到页面
        modal_handle.close()
        runner.pump_frame()
        assert win.overlay_host.focus_scope_root() is picker_panel
        assert win.focus_manager.get_focused() is content_a
        runner.dispatch_key(EventType.KEY_DOWN, _TAB)
        assert win.focus_manager.get_focused() is content_a


class TestFocusScopeDoesNotChangeOtherSemantics:
    def test_outside_press_still_closes_scope_panel(self, headless_runner):
        win, runner = _make_window(headless_runner, Text("page"))
        panel = _panel_with()
        win.show_overlay(panel, layer="popover", dismiss_on_outside_click=True)
        win.overlay_host.set_focus_scope(panel, True)
        runner.pump_frame()
        assert win.overlay_host.focus_scope_root() is panel

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 380, 280)
        runner.pump_frame()
        # 外点关闭语义不变；作用域随隐藏自动失效
        assert panel.visible is False
        assert win.overlay_host.focus_scope_root() is None

    def test_non_barrier_scope_does_not_block_hit_testing(self, headless_runner):
        content_a = _Focusable("content-a")
        win, runner = _make_window(headless_runner, Column(children=[content_a]))
        panel = _panel_with(width=100, height=100)
        win.show_overlay(panel, layer="popover")
        win.overlay_host.set_focus_scope(panel, True)
        runner.pump_frame()

        # 面板外命中仍落到内容区（非 barrier 语义未变）
        hit = win.find_component_at(300, 250)
        assert hit is not None
        assert win.overlay_host.is_blocked_by_opaque(content_a) is False
