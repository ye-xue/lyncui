"""Window 服务属性与清理（O3.5）

- ``window.message`` / ``notification`` / ``loading`` / ``dialog`` 只读、懒创建；
- 窗口 close / unmount 统一 dispose 服务：无残留服务 / 定时器 / 层条目；
- 多 window（headless）隔离；关闭后访问服务抛明确错误。
"""

import pytest

from lyncui.ui import Text, Window
from lyncui.ui.services.dialog import ModalService
from lyncui.ui.services.loading import LoadingService
from lyncui.ui.services.message import MessageService
from lyncui.ui.services.notification import NotificationService


def _make_window(headless_runner):
    win = Window(title="window-services", width=400, height=300, child=Text("content"))
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestServiceProperties:
    def test_four_services_are_lazy_readonly(self, headless_runner):
        win, _runner = _make_window(headless_runner)

        assert isinstance(win.message, MessageService)
        assert isinstance(win.notification, NotificationService)
        assert isinstance(win.loading, LoadingService)
        assert isinstance(win.modal, ModalService)
        # 懒创建后同一实例
        assert win.message is win.message
        assert win.modal is win.modal

    def test_services_share_window_and_host(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        for service in (win.message, win.notification, win.loading, win.modal):
            assert service.window is win

    def test_services_are_per_window(self, headless_runner):
        win_a, runner_a = _make_window(headless_runner)
        win_b, runner_b = _make_window(headless_runner)

        names = ("message", "notification", "loading", "modal")
        for name in names:
            assert getattr(win_a, name) is not getattr(win_b, name)


class TestTeardown:
    def test_window_close_disposes_all_services_without_residue(self, headless_runner):
        win, runner = _make_window(headless_runner)
        services = (win.message, win.notification, win.loading, win.modal)

        win.message.success("msg")  # timer
        win.notification.open(title="n", duration=100.0)  # timer
        win.loading.show("loading")  # layer entry
        win.modal.info("modal")  # modal layer entry
        runner.pump_frame()
        assert win.timer_manager.get_active_timer_count() >= 2

        win.close()

        for service in services:
            assert service.is_disposed is True
        assert win.timer_manager.get_active_timer_count() == 0
        # 所有命名层都不再持有条目
        for layer in win.overlay_host.layers:
            assert layer.children == []
        assert win.overlay_host._entry_count == 0

    def test_window_unmount_disposes_services(self, headless_runner):
        win, runner = _make_window(headless_runner)
        message_service = win.message
        win.message.success("msg")
        runner.pump_frame()

        win.unmount()

        assert message_service.is_disposed is True
        assert win.timer_manager.get_active_timer_count() == 0

    def test_closed_window_raises_on_service_access(self, headless_runner):
        win, _runner = _make_window(headless_runner)
        win.close()

        with pytest.raises(RuntimeError):
            win.message
        with pytest.raises(RuntimeError):
            win.loading

    def test_window_isolated_teardown(self, headless_runner):
        win_a, runner_a = _make_window(headless_runner)
        win_b, runner_b = _make_window(headless_runner)
        win_a.message.success("A")
        win_b.message.success("B")
        runner_a.pump_frame()
        runner_b.pump_frame()

        win_a.close()

        assert win_b.message.is_disposed is False
        assert len(win_b.message.active_messages) == 1
        win_b.close()
