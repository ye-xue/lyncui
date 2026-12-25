"""全局插入序 z 序（ADR 0005）

- 后 adopt / show / 服务新增条目在上；层名只提供预设，不参与 z 序；
- 命中、焦点顺序、barrier 遮挡均按条目插入序；
- focus_trap 取最靠上的可见 barrier 条目限制 Tab 范围。
"""

from lyncui.platform.rendering import BASE_LAYER
from lyncui.ui import BoxConstraints, Column, Component, Container, Text, Window


class _Focusable(Component):
    """最小可聚焦叶子（挂载时注册到 FocusManager）。"""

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
    win = Window(title="z-order", width=400, height=300, child=content)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


def _tokens(win):
    return [token for token, _component in win.overlay_host._visual_layers()]


def _focus_names(win):
    return [component.name for component in win.focus_manager.focus_order()]


class TestInsertionOrder:
    def test_later_adopt_is_on_top(self, headless_runner):
        win, runner = _make_window(headless_runner)
        first = Container(width=100, height=100)
        second = Container(width=100, height=100)

        win.show_overlay(first, layer="tooltip")
        win.show_overlay(second, layer="modal")
        runner.pump_frame()

        assert win.overlays == (first, second)
        assert _tokens(win) == [BASE_LAYER, first, second]
        assert win.find_component_at(10, 10) is second

    def test_hit_order_follows_insertion_across_layers(self, headless_runner):
        win, runner = _make_window(headless_runner)
        lower = Container(width=100, height=100)
        upper = Container(width=100, height=100)
        win.show_overlay(lower, layer="tooltip")
        win.show_overlay(upper, layer="popover")
        runner.pump_frame()

        assert win.find_component_at(10, 10) is upper
        win.overlay_host.move_to_front(lower)
        assert win.find_component_at(10, 10) is lower

    def test_to_front_and_back_cross_layers(self, headless_runner):
        win, runner = _make_window(headless_runner)
        modal = Container(width=100, height=100)
        tip = Container(width=100, height=100)
        modal_handle = win.show_overlay(modal, layer="modal")
        win.show_overlay(tip, layer="tooltip")
        runner.pump_frame()
        assert win.overlays == (modal, tip)

        modal_handle.to_front()
        assert win.overlays == (tip, modal)
        modal_handle.to_back()
        assert win.overlays == (modal, tip)

    def test_release_then_readopt_returns_to_top(self, headless_runner):
        win, runner = _make_window(headless_runner)
        first = Container(width=100, height=100)
        second = Container(width=100, height=100)
        win.show_overlay(first, layer="tooltip")
        win.show_overlay(second, layer="tooltip")
        runner.pump_frame()

        win.overlay_host.release(first)
        runner.pump_frame()
        assert win.overlays == (second,)

        win.show_overlay(first, layer="tooltip")
        runner.pump_frame()
        assert win.overlays == (second, first)
        assert win.find_component_at(10, 10) is first

    def test_repeated_show_overlay_promotes_adopted_component(self, headless_runner):
        win, runner = _make_window(headless_runner)
        first = Container(width=100, height=100)
        second = Container(width=100, height=100)
        win.show_overlay(first, layer="popover")
        win.show_overlay(second, layer="popover")
        runner.pump_frame()
        assert win.overlays == (first, second)

        win.show_overlay(first, layer="popover")
        runner.pump_frame()
        assert win.overlays == (second, first)
        assert win.overlay_host._entry_count == 2


class TestServiceOrdering:
    def test_notification_then_message_puts_message_on_top(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.notification.open(title="n")
        runner.pump_frame()
        win.message.success("m")
        runner.pump_frame()

        notification_view = win.notification.view
        message_view = win.message.view
        assert win.overlays == (notification_view, message_view)
        assert _tokens(win) == [BASE_LAYER, notification_view, message_view]

    def test_message_then_notification_puts_notification_on_top(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.message.success("m")
        runner.pump_frame()
        win.notification.open(title="n")
        runner.pump_frame()

        notification_view = win.notification.view
        message_view = win.message.view
        assert win.overlays == (message_view, notification_view)
        assert _tokens(win)[-1] is notification_view

    def test_repeated_service_item_promotes_its_view(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.notification.open(title="n1")
        runner.pump_frame()
        win.message.success("m")
        runner.pump_frame()
        notification_view = win.notification.view
        message_view = win.message.view
        assert win.overlays == (notification_view, message_view)

        # 同一视图追加新条目 → 视图重新置顶（不重复抖动）
        win.notification.open(title="n2")
        runner.pump_frame()
        assert win.overlays == (message_view, notification_view)
        assert _tokens(win)[-1] is notification_view

    def test_loading_after_modal_is_on_top_and_blocks_modal(self, headless_runner):
        win, runner = _make_window(headless_runner, Text("content"))
        dialog = win.modal.info("内容").component
        runner.pump_frame()
        win.loading.show("加载中")
        runner.pump_frame()

        loading_view = win.loading.view
        assert win.overlays == (dialog, loading_view)
        assert win.overlay_host.is_blocked_by_opaque(dialog) is True
        assert win.overlay_host.is_blocked_by_opaque(loading_view) is False

        # 关闭后再打开：loading 视图复用并重新置顶（即使 modal 之后打开）
        win.loading.hide()
        runner.pump_frame()
        dialog.hide()
        runner.pump_frame()
        win.modal.info("新内容")
        runner.pump_frame()
        win.loading.show("再次加载")
        runner.pump_frame()
        assert win.overlays[-1] is loading_view

    def test_dialog_after_tooltip_is_on_top(self, headless_runner):
        win, runner = _make_window(headless_runner)
        bubble = Container(width=100, height=100)
        win.show_overlay(bubble, layer="tooltip")
        runner.pump_frame()

        dialog = win.modal.info("内容").component
        runner.pump_frame()

        assert win.overlays == (bubble, dialog)
        assert win.find_component_at(10, 10) is dialog
        assert win.overlay_host.is_blocked_by_opaque(bubble) is True

    def test_service_stack_order(self, headless_runner):
        win, runner = _make_window(headless_runner, Text("content"))
        win.notification.open(title="n")
        runner.pump_frame()
        win.message.success("m")
        runner.pump_frame()
        dialog = win.modal.info("d").component
        runner.pump_frame()

        win.loading.show()
        runner.pump_frame()

        assert win.overlays == (
            win.notification.view,
            win.message.view,
            dialog,
            win.loading.view,
        )


class TestFocusOrdering:
    def test_focus_order_is_content_then_insertion(self, headless_runner):
        content_focus = _Focusable("content")
        win, runner = _make_window(headless_runner, Column(children=[content_focus]))
        first = _Focusable("first")
        second = _Focusable("second")
        win.show_overlay(first, layer="popover")
        win.show_overlay(second, layer="popover")
        runner.pump_frame()

        assert _focus_names(win) == ["content", "first", "second"]

        win.overlay_host.move_to_front(first)
        assert _focus_names(win) == ["content", "second", "first"]

    def test_barrier_only_blocks_entries_below(self, headless_runner):
        win, runner = _make_window(headless_runner, Text("content"))
        lower = _Focusable("lower")
        upper = _Focusable("upper")
        win.show_overlay(lower, layer="tooltip")
        win.show_overlay(Container(width=50, height=50), layer="modal")
        win.show_overlay(upper, layer="tooltip")
        runner.pump_frame()

        assert "lower" not in _focus_names(win)
        assert "upper" in _focus_names(win)

    def test_focus_trap_uses_topmost_barrier_entry(self, headless_runner):
        content_focus = _Focusable("content")
        win, runner = _make_window(headless_runner, Column(children=[content_focus]))
        modal_focus = _Focusable("modal")
        above_focus = _Focusable("above")
        win.show_overlay(modal_focus, layer="modal")
        win.show_overlay(above_focus, layer="tooltip")
        runner.pump_frame()

        # 最靠上的 trap 条目是 modal：范围 = modal 条目及其上方条目
        assert _focus_names(win) == ["modal", "above"]
        # P1-B：barrier 打开后焦点已自动进入浮层（F-FB-07），遍历顺序断言前
        # 先显式清空，保持原断言强度（trap 顶层 modal→above 环绕）
        win.focus_manager.clear_focus()
        win.focus_manager.focus_next()
        assert win.focus_manager.get_focused() is modal_focus
        win.focus_manager.focus_next()
        assert win.focus_manager.get_focused() is above_focus
        win.focus_manager.focus_next()
        assert win.focus_manager.get_focused() is modal_focus  # 环绕，不落回内容

        # 新的 trap 条目显示后成为范围起点：下方条目与内容被排除
        top_modal = _Focusable("top-modal")
        win.show_overlay(top_modal, layer="modal")
        runner.pump_frame()
        assert _focus_names(win) == ["top-modal"]
