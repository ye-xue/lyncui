"""浮层焦点陷阱协议（P1-B / 审计 F-FB-06 / F-FB-07 / F-INFRA-03）。

覆盖：

- **Modal**：打开即把焦点移入对话框（首个可聚焦子组件）、关闭动画收尾后归还
  打开前焦点；打开前无焦点则关闭后清空；声明式 ``open=`` / 服务 ``window.modal``
  路径同样生效；嵌套 modal 逐层归还。
- **Drawer**：ESC 关闭（非受控自动隐藏 / 受控在 ``on_close`` 中更新 open 信号）、
  打开初始焦点进入、关闭归还；``keyboard=False`` 不响应 ESC。
- **OverlayHost**：``barrier + focus_trap`` 条目打开 → 焦点进入条目内首个可聚焦
  组件；release / dispose → 归还打开前焦点；条目内无可聚焦组件时清空焦点；
  Tab 环绕不逃逸到被遮挡内容（``focus_order`` 陷阱过滤）。

动效关闭（``set_motion_tier("off")``）使退场动画同步收尾：焦点归还在
``_on_animation_settled(False)`` 执行，测试因此可确定性断言。
"""

import pytest

from tiny_gui.core import create_signal
from tiny_gui.core.events import EventType
from tiny_gui.ui import BoxConstraints, Column, Component, Container, Drawer, Modal, Text, Window
from tiny_gui.ui.motion import reset_motion_state, set_motion_tier

_ESC = 27
_TAB = 9


@pytest.fixture(autouse=True)
def _motion_off():
    """关闭动效：退场动画同步收尾，焦点归还时机确定。"""
    set_motion_tier("off")
    yield
    reset_motion_state()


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
    win = Window(title="focus-trap", width=400, height=300, child=content)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


def _entry_root(win, component):
    """组件所属浮层条目根（内容区组件返回 None）。"""
    return win.overlay_host._entry_root_of(component)


def _assert_focus_inside(win, entry_root):
    focused = win.focus_manager.get_focused()
    assert focused is not None, "打开浮层后焦点应进入条目，而不是清空"
    assert _entry_root(win, focused) is entry_root
    return focused


class TestModalFocusProtocol:
    def test_open_moves_focus_into_dialog_and_close_restores(self, headless_runner):
        opener = _Focusable("opener")
        win, runner = _make_window(headless_runner, Column(children=[opener]))
        win.focus_manager.request_focus(opener)

        modal = Modal(
            closable=False,
            footer=None,
            child=Column(children=[_Focusable("m1"), _Focusable("m2")]),
        )
        modal.show()
        runner.pump_frame()

        # 打开后焦点在对话框内首个可聚焦子组件上
        focused = _assert_focus_inside(win, modal)
        assert getattr(focused, "name", None) == "m1"

        modal.hide()
        runner.pump_frame()
        assert win.focus_manager.get_focused() is opener

    def test_close_clears_focus_when_none_before(self, headless_runner):
        win, runner = _make_window(headless_runner, Text("page"))
        assert win.focus_manager.get_focused() is None

        modal = Modal(
            closable=False,
            footer=None,
            child=Column(children=[_Focusable("m1")]),
        )
        modal.show()
        runner.pump_frame()
        _assert_focus_inside(win, modal)

        modal.hide()
        runner.pump_frame()
        assert win.focus_manager.get_focused() is None

    def test_declarative_open_signal_enters_and_restores(self, headless_runner):
        open_sig, set_open = create_signal(False)
        opener = _Focusable("opener")
        modal = Modal(
            open=open_sig,
            closable=False,
            footer=None,
            child=Column(children=[_Focusable("m1")]),
        )
        win, runner = _make_window(headless_runner, Column(children=[opener, modal]))
        win.focus_manager.request_focus(opener)

        set_open(True)
        runner.pump_frame()
        _assert_focus_inside(win, modal)

        set_open(False)
        runner.pump_frame()
        assert win.focus_manager.get_focused() is opener

    def test_service_modal_enters_and_restores(self, headless_runner):
        opener = _Focusable("opener")
        win, runner = _make_window(headless_runner, Column(children=[opener]))
        win.focus_manager.request_focus(opener)

        handle = win.modal.info("内容")
        runner.pump_frame()
        _assert_focus_inside(win, handle.component)

        handle.close()
        runner.pump_frame()
        assert win.focus_manager.get_focused() is opener

    def test_declarative_open_true_at_mount_enters_focus(self, headless_runner):
        """构造期 ``open=True``（挂载即打开）：首帧布局补齐初始焦点进入。"""
        modal = Modal(
            open=True,
            closable=False,
            footer=None,
            child=Column(children=[_Focusable("m1")]),
        )
        win, runner = _make_window(
            headless_runner, Column(children=[Text("page"), modal])
        )
        focused = _assert_focus_inside(win, modal)
        assert getattr(focused, "name", None) == "m1"

    def test_focus_falls_back_to_dialog_when_no_focusable_child(self, headless_runner):
        """无任何可聚焦子组件（无关闭件 / 无按钮）时焦点落到对话框自身。"""
        win, runner = _make_window(headless_runner, Text("page"))
        modal = Modal(closable=False, footer=None, content="只有文字")
        modal.show()
        runner.pump_frame()

        assert win.focus_manager.get_focused() is modal
        # 对话框自身持有焦点时 ESC 仍可关闭
        runner.dispatch_key(EventType.KEY_DOWN, _ESC)
        runner.pump_frame()
        assert modal._visible is False

    def test_focus_restored_after_close_animation_settles(self, headless_runner):
        """动效开启：焦点归还在关闭动画收尾后执行（barrier 退场期间不提前抢回）。"""
        set_motion_tier("full")
        opener = _Focusable("opener")
        win, runner = _make_window(headless_runner, Column(children=[opener]))
        win.focus_manager.request_focus(opener)

        modal = Modal(closable=False, footer=None, child=Column(children=[_Focusable("m1")]))
        modal.show()
        runner.pump_frame()
        _assert_focus_inside(win, modal)
        for _ in range(40):  # 入场动画走完
            win.animation_manager._process_frame(1 / 60)

        modal.hide()
        # 退场动画进行中：barrier 仍生效，焦点尚未归还
        assert modal._visible is False
        assert win.focus_manager.get_focused() is not opener

        for _ in range(40):  # 退场动画收尾 → _on_animation_settled(False) 归还焦点
            win.animation_manager._process_frame(1 / 60)
        assert win.focus_manager.get_focused() is opener

    def test_nested_modal_restores_layered(self, headless_runner):
        opener = _Focusable("opener")
        win, runner = _make_window(headless_runner, Column(children=[opener]))
        win.focus_manager.request_focus(opener)

        first = Modal(closable=False, footer=None, child=Column(children=[_Focusable("a1")]))
        first.show()
        runner.pump_frame()
        focus_in_first = _assert_focus_inside(win, first)

        second = Modal(closable=False, footer=None, child=Column(children=[_Focusable("b1")]))
        second.show()
        runner.pump_frame()
        _assert_focus_inside(win, second)

        # 关闭上层 → 焦点回到下层 modal 内（打开第二层前的焦点）
        second.hide()
        runner.pump_frame()
        assert win.focus_manager.get_focused() is focus_in_first

        # 关闭下层 → 焦点回到打开第一层前的组件
        first.hide()
        runner.pump_frame()
        assert win.focus_manager.get_focused() is opener


class TestDrawerFocusAndEsc:
    def test_initial_focus_and_close_restore(self, headless_runner):
        opener = _Focusable("opener")
        drawer = Drawer(title="抽屉")
        win, runner = _make_window(headless_runner, Column(children=[opener, drawer]))
        win.focus_manager.request_focus(opener)

        drawer.show()
        runner.pump_frame()
        assert win.focus_manager.get_focused() is drawer._close_button

        drawer.hide()
        runner.pump_frame()
        assert win.focus_manager.get_focused() is opener

    def test_esc_closes_uncontrolled(self, headless_runner):
        events = []
        page = Column()
        drawer = Drawer(title="抽屉", open=True, on_close=lambda event: events.append(event))
        page.add_child(drawer)
        win, runner = _make_window(headless_runner, page)

        # 打开即把焦点移入抽屉关闭件（CloseButton）
        assert win.focus_manager.get_focused() is drawer._close_button

        page_key_events = []
        page.on(EventType.KEY_DOWN, lambda event: page_key_events.append(event))
        runner.dispatch_key(EventType.KEY_DOWN, _ESC)
        runner.pump_frame()

        assert drawer._visible is False
        assert len(events) == 1
        # ESC 被抽屉消费：不冒泡到页面
        assert page_key_events == []

    def test_esc_controlled_updates_open_signal(self, headless_runner):
        open_sig, set_open = create_signal(True)
        drawer = Drawer(open=open_sig, on_close=lambda event: set_open(False))
        win, runner = _make_window(headless_runner, Column(children=[drawer]))
        assert drawer._visible is True
        assert win.focus_manager.get_focused() is drawer._close_button

        runner.dispatch_key(EventType.KEY_DOWN, _ESC)
        runner.pump_frame()

        # 受控路径：ESC 触发 on_close → 外部更新 open 信号 → 抽屉关闭
        assert open_sig() is False
        assert drawer._visible is False

    def test_keyboard_disabled_does_not_handle_esc(self, headless_runner):
        drawer = Drawer(title="抽屉", open=True, keyboard=False)
        win, runner = _make_window(headless_runner, Column(children=[drawer]))
        assert win.focus_manager.get_focused() is drawer._close_button

        runner.dispatch_key(EventType.KEY_DOWN, _ESC)
        runner.pump_frame()
        assert drawer._visible is True

    def test_service_drawer_falls_back_to_drawer_focus(self, headless_runner):
        """服务抽屉（modal 层条目）无关闭件 / 无子组件时焦点落到抽屉自身。"""
        win, runner = _make_window(headless_runner, Text("page"))
        handle = win.drawer.open(closable=False)
        runner.pump_frame()
        assert win.focus_manager.get_focused() is handle.component

        runner.dispatch_key(EventType.KEY_DOWN, _ESC)
        runner.pump_frame()
        assert handle.component._visible is False


class TestHostFocusTrap:
    def test_barrier_entry_focus_enter_and_release_restore(self, headless_runner):
        opener = _Focusable("opener")
        win, runner = _make_window(headless_runner, Column(children=[opener]))
        win.focus_manager.request_focus(opener)

        inner = _Focusable("inner")
        panel = Container(width=200, height=150, child=Column(children=[inner]))
        handle = win.show_overlay(panel, layer="modal")
        runner.pump_frame()

        assert win.focus_manager.get_focused() is inner

        handle.close()
        runner.pump_frame()
        assert win.focus_manager.get_focused() is opener

    def test_dispose_restores_focus(self, headless_runner):
        opener = _Focusable("opener")
        win, runner = _make_window(headless_runner, Column(children=[opener]))
        win.focus_manager.request_focus(opener)

        inner = _Focusable("inner")
        panel = Container(width=200, height=150, child=Column(children=[inner]))
        handle = win.show_overlay(panel, layer="modal")
        runner.pump_frame()
        assert win.focus_manager.get_focused() is inner

        handle.dispose()
        runner.pump_frame()
        assert win.focus_manager.get_focused() is opener

    def test_barrier_without_focusable_clears_and_restores(self, headless_runner):
        opener = _Focusable("opener")
        win, runner = _make_window(headless_runner, Column(children=[opener]))
        win.focus_manager.request_focus(opener)

        panel = Container(width=200, height=150)
        handle = win.show_overlay(panel, layer="modal")
        runner.pump_frame()

        # 条目内无可聚焦组件：焦点不得留在被遮挡内容上
        assert win.focus_manager.get_focused() is None

        handle.close()
        runner.pump_frame()
        assert win.focus_manager.get_focused() is opener

    def test_tab_does_not_escape_to_occluded_content(self, headless_runner):
        content_a = _Focusable("content-a")
        content_b = _Focusable("content-b")
        win, runner = _make_window(
            headless_runner, Column(children=[content_a, content_b])
        )
        win.focus_manager.request_focus(content_a)

        f1 = _Focusable("f1")
        f2 = _Focusable("f2")
        panel = Container(width=200, height=150, child=Column(children=[f1, f2]))
        win.show_overlay(panel, layer="modal")
        runner.pump_frame()
        assert win.focus_manager.get_focused() is f1

        focused_names = []
        for _ in range(5):
            runner.dispatch_key(EventType.KEY_DOWN, _TAB)
            focused = win.focus_manager.get_focused()
            focused_names.append(getattr(focused, "name", None))

        # Tab 环绕只停留在 barrier 条目内，不逃逸到被遮挡的内容
        assert set(focused_names) == {"f1", "f2"}

    def test_non_trap_barrier_does_not_take_focus(self, headless_runner):
        """barrier 但不带 focus_trap 的条目（tooltip + barrier=True）不接管焦点。"""
        opener = _Focusable("opener")
        win, runner = _make_window(headless_runner, Column(children=[opener]))
        win.focus_manager.request_focus(opener)

        inner = _Focusable("inner")
        panel = Container(width=200, height=150, child=Column(children=[inner]))
        win.show_overlay(panel, layer="tooltip", barrier=True)
        runner.pump_frame()

        # 无 focus_trap：不进入条目；旧焦点被 barrier 遮挡后清空
        assert win.focus_manager.get_focused() is None
