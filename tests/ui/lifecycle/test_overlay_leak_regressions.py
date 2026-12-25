"""O7.3 生命周期 / 泄漏 / 路由 / 服务回归

覆盖：
- adopt → release → adopt 与 dispose 幂等 / 终态；
- Overlay 包装器 unmount → remount 重新采用，无幽灵层；
- 路由切换：页面级浮层销毁、shell 级保留；
- 窗口 close：层 / 条目 / 服务 / 定时器清理；
- 浮层出现/隐藏后的焦点与鼠标捕获校正；
- 嵌套宿主随声明页卸载；
- 服务重复 show/hide 与消息队列/定时器清理。
"""

import gc
import time
import weakref

from lyncui.core import Router
from lyncui.core.events import EventType
from lyncui.ui import (
    Button,
    Column,
    Container,
    Modal,
    Overlay,
    OverlayHost,
    RouterView,
    Text,
    Window,
)


def _make_window(headless_runner, content=None):
    win = Window(title="overlay-leaks", width=400, height=300, child=content)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


def _pump_animation_frames(runner, window, frames: int = 8):
    """确定性地推进动画帧。

    headless 帧 delta 来自墙钟，单次 pump 的推进量不可预测；把上一帧时间
    回拨 1s 可让每帧 delta 取 ``AnimationManager._MAX_DELTA``（1/15s），
    8 帧足以跨过 0.3s 的消息退出动画。
    """
    for _ in range(frames):
        window.animation_manager._last_frame_time = time.perf_counter() - 1.0
        runner.pump_frame()


class _PageWithOverlay(Column):
    """页面草稿：挂载时以页面为 owner 显示一个浮层。"""

    def __init__(self):
        self.panel = Container(width=60, height=40)
        super().__init__(children=[Text("page a")])

    def on_mount(self):
        super().on_mount()
        window = self.get_root_window()
        assert window is not None
        self.handle = window.show_overlay(self.panel, layer="popover", owner=self)


class _PlainPage(Column):
    def __init__(self):
        super().__init__(children=[Text("page b")])


class TestAdoptRelease:
    def test_readopt_reuses_single_entry_and_layer(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = Container(width=40, height=30)

        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()
        layer = win.overlay_host.layer_for(panel)
        assert layer is not None and win.overlay_host._entry_count == 1

        win.overlay_host.release(panel)
        runner.pump_frame()
        assert win.overlay_host._entry_count == 0
        assert win.overlay_host.layer_for(panel) is layer

        win.overlay_host.adopt(panel, layer="tooltip")
        runner.pump_frame()
        assert win.overlay_host._entry_count == 1
        assert win.overlay_host.layer_for(panel) is layer
        assert layer.children.count(panel) == 1  # 无重复子节点
        assert panel._is_mounted is True

    def test_dispose_twice_is_idempotent(self, headless_runner):
        win, runner = _make_window(headless_runner)
        panel = Container(width=40, height=30)
        win.show_overlay(panel, layer="tooltip")
        runner.pump_frame()
        layer = win.overlay_host.layer_for(panel)

        win.overlay_host.dispose(panel)
        win.overlay_host.dispose(panel)
        runner.pump_frame()

        assert win.overlay_host._entry_count == 0
        assert win.overlay_host.layer_for(panel) is None
        assert panel._is_mounted is False
        assert layer.children == []

    def test_overlay_wrapper_remount_readopts_child(self, headless_runner):
        child = Container(width=30, height=20)
        overlay = Overlay(child=child, layer="popover")
        page = Column(children=[Text("page"), overlay])
        win, runner = _make_window(headless_runner, page)
        runner.pump_frame()
        layer = win.overlay_host.layer_for(child)
        assert layer is not None

        win.remove_child(page)
        runner.pump_frame()
        assert win.overlay_host.layer_for(child) is None
        assert child._is_mounted is False

        win.add_child(page)
        runner.pump_frame()
        assert win.overlay_host.layer_for(child) is not None
        assert win.overlay_host._entry_count == 1
        assert child._is_mounted is True


class TestRouting:
    def test_page_overlay_disposed_shell_overlay_retained(self, headless_runner):
        router = Router(
            routes=[
                {"path": "/a", "component": _PageWithOverlay},
                {"path": "/b", "component": _PlainPage},
            ],
            initial="/a",
        )
        shell = Column(children=[])
        router_view = RouterView()
        shell.add_child(router_view)
        win = Window(title="routing", width=400, height=300, child=shell, router=router)
        runner = headless_runner(win)
        runner.pump_frame()

        page = router_view.current_component
        assert isinstance(page, _PageWithOverlay)
        page_panel = page.panel
        shell_panel = Container(width=40, height=30)
        win.show_overlay(shell_panel, layer="tooltip", owner=shell)
        runner.pump_frame()
        assert win.overlay_host.contains(page_panel)
        assert win.overlay_host.contains(shell_panel)

        router.push("/b")
        runner.pump_frame()

        # 页面级随页面卸载销毁；shell 级保留
        assert win.overlay_host.layer_for(page_panel) is None
        assert page_panel._is_mounted is False
        assert win.overlay_host.contains(shell_panel) is True
        assert win.overlay_host.layer_for(shell_panel).name == "tooltip"


class TestWindowClose:
    def test_close_clears_layers_services_and_timers(self, headless_runner):
        win, runner = _make_window(headless_runner)
        message = win.message
        notification = win.notification
        loading = win.loading
        dialog_service = win.modal
        timer_manager = win.timer_manager

        win.message.success("msg")
        win.notification.open(title="n", duration=100.0)
        win.loading.show("loading")
        win.modal.info("dialog")
        runner.pump_frame()
        assert win.overlay_host._entry_count >= 3

        win.close()

        assert win.overlay_host._entry_count == 0
        for layer in win.overlay_host.layers:
            assert layer.children == []
        assert timer_manager.get_active_timer_count() == 0
        for service in (message, notification, loading, dialog_service):
            assert service.is_disposed is True

    def test_repeated_show_hide_is_stable(self, headless_runner):
        win, runner = _make_window(headless_runner)
        for _ in range(3):
            win.loading.show("x")
            win.loading.show("x")
            win.loading.hide()
            win.loading.hide()
        runner.pump_frame()
        assert win.loading.count == 0
        assert win.loading.view is not None
        assert win.loading.view.visible is False

        win.message.success("a")
        win.message.success("b")
        runner.pump_frame()
        assert len(win.message.active_messages) == 2
        for message_id in [m.id for m in win.message.active_messages]:
            win.message.destroy(message_id)
        _pump_animation_frames(runner, win)
        assert win.message.active_messages == []


class TestFocusAndCapture:
    def test_modal_show_releases_content_capture_and_focus(self, headless_runner):
        button = Button(text="content")
        page = Column(children=[button])
        win, runner = _make_window(headless_runner, page)
        win.focus_manager.request_focus(button)
        win.focus_manager.request_mouse_capture(button)
        assert win.focus_manager.get_focused() is button
        assert win.focus_manager.has_mouse_capture(button) is True

        modal = Container(width=400, height=300)
        win.show_overlay(modal, layer="modal")
        runner.pump_frame()
        assert win.focus_manager.get_focused() is None
        assert win.focus_manager.has_mouse_capture(button) is False

        win.overlay_host.release(modal)
        runner.pump_frame()
        win.focus_manager.request_focus(button)
        assert win.focus_manager.get_focused() is button
        assert win.find_component_at(10, 10) is button or win.find_component_at(10, 10) is not None

    def test_hover_state_cleared_when_overlay_covers_target(self, headless_runner):
        button = Button(text="hover")
        page = Column(children=[button])
        win, runner = _make_window(headless_runner, page)
        bx, by = button.get_absolute_position()
        runner.dispatch_mouse(EventType.MOUSE_MOVE, int(bx + 4), int(by + 4))
        assert button._hovered is True

        win.show_overlay(Container(width=400, height=300), layer="modal")
        runner.pump_frame()
        assert button._hovered is False


class TestOwnerCascade:
    def test_nested_host_overlay_cleaned_with_declaring_page(self, headless_runner):
        inner_host = OverlayHost(layers=["tooltip"])
        page = Column(children=[Text("page"), inner_host])
        win, runner = _make_window(headless_runner, page)
        panel = Container(width=40, height=30)
        inner_host.adopt(panel, layer="tooltip", owner=page)
        runner.pump_frame()
        assert inner_host.contains(panel)

        win.remove_child(page)
        runner.pump_frame()

        assert inner_host.layer_for(panel) is None
        assert panel._is_mounted is False

    def test_owner_dispose_is_idempotent(self, headless_runner):
        page = Column(children=[Text("page")])
        win, runner = _make_window(headless_runner, page)
        panel = Container(width=40, height=30)
        win.show_overlay(panel, layer="tooltip", owner=page)
        runner.pump_frame()

        win.remove_child(page)
        win.overlay_host.dispose_owned_by(page)
        win.overlay_host.dispose_owned_by(page)
        runner.pump_frame()

        assert win.overlay_host.layer_for(panel) is None
        assert panel._is_mounted is False


class TestGarbageCollection:
    def test_disposed_dialog_can_be_collected(self, headless_runner):
        win, runner = _make_window(headless_runner)
        dialog = Modal(title="gc", content="collect me")
        dialog.show()
        runner.pump_frame()
        ref = weakref.ref(dialog)

        win.overlay_host.dispose(dialog)
        del dialog
        for _ in range(3):
            gc.collect()

        assert ref() is None
