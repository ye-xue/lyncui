"""Notification 服务（O3.2）

- ``window.notification.open(title=..., description=...)`` 无需把视图放进树；
- 视图懒创建一次，挂在 ``"notification"`` 命名层；
- ``add_item`` / ``close`` / ``clear`` / max_count / duration 与组件版一致；
- 窗口关闭清理定时器与服务，不触发用户 ``on_close``。
"""

import pytest

from lyncui.core.animation import AnimationFrame
from lyncui.core.events import EventType, MouseEvent, MouseInputEvent
from lyncui.ui import BoxConstraints, Text, Window
from lyncui.ui.enums import NotificationType
from lyncui.ui.feedback.notification import NotificationItem


def _make_window(headless_runner):
    win = Window(title="notification-service", width=400, height=300, child=Text("content"))
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


def _step(view, seconds):
    motions = [item.motion for item in view.items]
    for motion in motions:
        if motion is not None:
            motion.controller.on_animation_frame(AnimationFrame(seconds, seconds))
    view.layout(BoxConstraints(0, 400, 0, 300))


def _hover(view):
    g = view._layouts[view.items[-1]]
    event = MouseInputEvent(EventType.MOUSE_MOVE, MouseEvent(x=g.paint_x + 100, y=g.paint_y + 20))
    event.current_target = view
    view._handle_mouse_move(event)


class _TimerClock:
    """确定性模拟窗口定时器；保存过期回调以验证 timer_id 防陈旧调用。"""

    def __init__(self, window, monkeypatch):
        self.now = 0
        self.next_id = 0
        self.pending = {}
        self.callbacks = {}
        self.delays = {}
        monkeypatch.setattr(window.timer_manager, "set_timer", self.set_timer)
        monkeypatch.setattr(window.timer_manager, "kill_timer", self.kill_timer)
        monkeypatch.setattr(window.timer_manager, "get_remaining_time_ms", self.remaining)
        monkeypatch.setattr(window.timer_manager, "get_active_timer_count", lambda: len(self.pending))

    def set_timer(self, callback, interval_ms):
        self.next_id += 1
        tid = self.next_id
        self.pending[tid] = self.now + interval_ms
        self.callbacks[tid] = callback
        self.delays[tid] = interval_ms
        return tid

    def kill_timer(self, tid):
        self.pending.pop(tid, None)

    def remaining(self, tid):
        deadline = self.pending.get(tid)
        return deadline - self.now if deadline is not None and deadline > self.now else None

    def advance(self, ms):
        self.now += ms
        for tid, deadline in list(self.pending.items()):
            if deadline <= self.now and tid in self.pending:
                del self.pending[tid]
                self.callbacks[tid]()


class TestNotificationServiceBasics:
    def test_notify_creates_view_on_notification_layer(self, headless_runner):
        win, runner = _make_window(headless_runner)

        item = win.notification.open(title="构建完成", description="产物已写入 dist/")
        runner.pump_frame()

        view = win.notification.view
        assert isinstance(item, NotificationItem)
        assert view.parent is not win.overlay_host.base_layer
        layer = win.overlay_host.layer_for(view)
        assert layer is not None and layer.name == "notification"
        assert win.notification.items == [item]
        assert item.title == "构建完成"
        assert item.description == "产物已写入 dist/"
        assert item.type is NotificationType.INFO

    def test_view_created_once_and_shared(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.notification.open(title="a")
        view = win.notification.view
        win.notification.open(title="b", type="success")
        runner.pump_frame()

        assert win.notification.view is view
        assert [item.title for item in win.notification.items] == ["a", "b"]

    def test_add_item_and_close_by_item(self, headless_runner):
        win, runner = _make_window(headless_runner)
        first = NotificationItem(title="第一条")
        second = NotificationItem(title="第二条")
        win.notification.add_item(first)
        win.notification.add_item(second)
        runner.pump_frame()

        assert win.notification.destroy(first) is True
        assert win.notification.destroy(first) is False
        assert [item.title for item in win.notification.items] == ["第二条"]

        win.notification.destroy()
        assert win.notification.items == []

    def test_max_count_trims_oldest(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.notification.max_count = 2
        win.notification.open(title="1")
        win.notification.open(title="2")
        win.notification.open(title="3")
        runner.pump_frame()

        assert [item.title for item in win.notification.items] == ["2", "3"]

    def test_clear_removes_all_and_stops_timers(self, headless_runner, monkeypatch):
        win, runner = _make_window(headless_runner)
        timers = _TimerClock(win, monkeypatch)
        closed = []
        first = win.notification.open(title="1", duration=100.0, on_close=lambda: closed.append("1"))
        win.notification.open(title="2", duration=100.0, on_close=lambda: closed.append("2"))
        runner.pump_frame()
        assert first.timer_id is not None

        win.notification.destroy()
        runner.pump_frame()
        assert closed == []
        assert len(win.notification.view.items) == 2
        timers.advance(300)
        _step(win.notification.view, 0.3)

        assert win.notification.items == []
        assert win.notification.view.items == []
        assert closed == ["1", "2"]
        assert first.timer_id is None
        assert win.timer_manager.get_active_timer_count() == 0


class TestSeverityMethods:
    @pytest.mark.parametrize(
        "method, expected_type",
        [
            ("success", NotificationType.SUCCESS),
            ("info", NotificationType.INFO),
            ("warning", NotificationType.WARNING),
            ("error", NotificationType.ERROR),
        ],
    )
    def test_severity_methods_set_type(self, headless_runner, method, expected_type):
        win, runner = _make_window(headless_runner)
        item = getattr(win.notification, method)("标题", "描述")
        runner.pump_frame()

        assert item.type is expected_type
        assert item.title == "标题"
        assert item.description == "描述"
        assert win.notification.items == [item]

    def test_severity_methods_share_queue_and_limits(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.notification.max_count = 2
        win.notification.success("1")
        win.notification.warning("2")
        win.notification.error("3")
        runner.pump_frame()

        assert [item.title for item in win.notification.items] == ["2", "3"]
        assert [item.type for item in win.notification.items] == [
            NotificationType.WARNING,
            NotificationType.ERROR,
        ]

    def test_duration_zero_means_sticky(self, headless_runner):
        win, runner = _make_window(headless_runner)
        item = win.notification.info("常驻", duration=0)
        runner.pump_frame()
        assert item.timer_id is None

    def test_destroy_after_severity_method(self, headless_runner):
        win, runner = _make_window(headless_runner)
        item = win.notification.success("完成", duration=100.0)
        runner.pump_frame()
        assert win.notification.destroy(item) is True
        assert win.notification.items == []

    def test_loading_type_is_rejected(self, headless_runner):
        win, runner = _make_window(headless_runner)
        with pytest.raises(ValueError):
            win.notification.open(title="加载中", type="loading")


class TestTimersAndLifecycle:
    def test_duration_schedules_timer(self, headless_runner):
        win, runner = _make_window(headless_runner)
        item = win.notification.open(title="自动关闭", duration=100.0)
        runner.pump_frame()

        assert item.timer_id is not None
        assert win.timer_manager.get_active_timer_count() >= 1

    def test_auto_close_timeout_removes_item(self, headless_runner, monkeypatch):
        win, runner = _make_window(headless_runner)
        captured = {}
        closed = []

        def fake_set_timer(callback, interval_ms, priority=None):
            captured["callback"] = callback
            captured["interval_ms"] = interval_ms
            return 100

        monkeypatch.setattr(win.timer_manager, "set_timer", fake_set_timer)
        item = win.notification.open(
            title="自动关闭", duration=1.5, on_close=lambda: closed.append("closed")
        )
        runner.pump_frame()
        assert captured["interval_ms"] == 1500

        captured["callback"]()
        assert item.closing
        assert item in win.notification.view.items
        assert win.notification.items == []
        assert closed == []
        _step(win.notification.view, 0.3)

        assert win.notification.items == []
        assert win.notification.view.items == []
        assert closed == ["closed"]
        assert item.timer_id is None

    def test_close_stops_timer(self, headless_runner, monkeypatch):
        win, runner = _make_window(headless_runner)
        killed = []

        monkeypatch.setattr(win.timer_manager, "set_timer", lambda *args, **kwargs: 42)
        monkeypatch.setattr(win.timer_manager, "kill_timer", killed.append)

        item = win.notification.open(title="手动关闭", duration=100.0)
        runner.pump_frame()
        assert item.timer_id == 42

        assert win.notification.destroy(item) is True

        assert killed == [42]
        assert item.timer_id is None
        assert win.notification.items == []

    def test_window_close_cleans_timers_without_user_callback(self, headless_runner):
        win, runner = _make_window(headless_runner)
        closed = []
        item = win.notification.open(
            title="关闭窗口", duration=100.0, on_close=lambda: closed.append("closed")
        )
        runner.pump_frame()
        assert item.timer_id is not None
        view = win.notification.view

        win.close()

        assert closed == []
        assert item.timer_id is None
        assert win.timer_manager.get_active_timer_count() == 0
        assert win.overlay_host.layer_for(view) is None
        with pytest.raises(RuntimeError):
            win.notification.view

    def test_two_windows_isolated(self, headless_runner):
        win_a, runner_a = _make_window(headless_runner)
        win_b, runner_b = _make_window(headless_runner)
        win_a.notification.open(title="A")
        runner_a.pump_frame()
        runner_b.pump_frame()

        assert win_a.notification.view is not win_b.notification.view
        assert len(win_a.notification.items) == 1
        assert win_b.notification.items == []
        win_a.close()
        win_b.close()


class TestNotificationHoverAndExit:
    def test_pause_group_resume_remaining_and_add_while_paused(self, headless_runner, monkeypatch):
        win, runner = _make_window(headless_runner)
        timers = _TimerClock(win, monkeypatch)
        service = win.notification
        closed = []
        first = service.open("First", duration=1.5, on_close=lambda: closed.append("first"))
        second = service.open("Second", duration=2.0)
        sticky = service.open("Sticky", duration=0)
        runner.pump_frame()
        view = service.view
        _step(view, 0.2)
        old_ids = [first.timer_id, second.timer_id]
        timers.advance(400)
        _hover(view)
        assert service.pause_on_hover is True
        assert first.timer_id is None and second.timer_id is None
        assert first.remaining_ms == 1100 and second.remaining_ms == 1600
        assert sticky.remaining_ms is None
        _hover(view)  # 重复 hover 不覆盖已保存的剩余值
        timers.advance(10000)
        assert service.items == [first, second, sticky]
        added = service.open("While paused", duration=1.2)
        assert added.timer_id is None and added.remaining_ms == 1200
        assert not timers.pending
        view._handle_mouse_leave(None)
        assert timers.delays[first.timer_id] == 1100
        assert timers.delays[second.timer_id] == 1600
        assert timers.delays[added.timer_id] == 1200
        assert all(item.remaining_ms is None for item in service.items)
        for tid in old_ids:
            timers.callbacks[tid]()  # 已排队的旧计时回调不能关闭已续时的通知
        assert not first.closing and not second.closing
        timers.advance(1099)
        assert not first.closing
        timers.advance(1)
        assert first.closing and first not in service.items and first in view.items
        assert closed == []
        _step(view, 0.15)
        assert closed == []
        _step(view, 0.15)
        assert closed == ["first"]
        assert first not in view.items
        timers.callbacks[old_ids[0]]()
        assert closed == ["first"]

    def test_pause_on_hover_runtime_changes_preserve_remaining(self, headless_runner, monkeypatch):
        win, runner = _make_window(headless_runner)
        timers = _TimerClock(win, monkeypatch)
        service = win.notification
        item = service.open("Timed", duration=2)
        runner.pump_frame()
        _step(service.view, 0.2)
        timers.advance(300)
        _hover(service.view)
        assert item.remaining_ms == 1700
        service.pause_on_hover = False
        assert timers.delays[item.timer_id] == 1700
        timers.advance(400)
        added = service.open("Not paused", duration=1)
        assert timers.delays[added.timer_id] == 1000
        service.pause_on_hover = True
        assert item.remaining_ms == 1300 and item.timer_id is None
        assert added.remaining_ms == 1000 and added.timer_id is None
        service.view._handle_mouse_leave(None)
        assert timers.delays[item.timer_id] == 1300
        assert timers.delays[added.timer_id] == 1000

    def test_click_close_stops_timer_immediately_callbacks_wait(self, headless_runner, monkeypatch):
        win, runner = _make_window(headless_runner)
        timers = _TimerClock(win, monkeypatch)
        service = win.notification
        closed = []
        item = service.open("Close", duration=10, on_close=lambda: closed.append(True))
        runner.pump_frame()
        # 起点位移按卡片宽度（v6 卡片尺寸语义），需等入场完成卡片进入窗口后再点击。
        _step(service.view, 0.3)
        tid = item.timer_id
        from lyncui.ui._metrics import notification_metrics

        metrics = notification_metrics()
        g = service.view._layouts[item]
        close_cx = g.width - metrics["close_inset"]
        close_cy = metrics["padding_top"] + metrics["icon_size"] / 2
        runner.click(
            round(g.paint_x + close_cx * g.pose.scale),
            round(g.paint_y + close_cy * g.pose.scale),
        )
        assert item.closing and item.timer_id is None
        assert tid not in timers.pending
        assert service.items == [] and service.view.items == [item]
        assert closed == []
        _step(service.view, 0.15)
        assert closed == []
        _step(service.view, 0.15)
        assert closed == [True]
        assert service.view.items == []

    def test_limit_and_destroy_snapshot_include_no_duplicate_closes(self, headless_runner, monkeypatch):
        win, runner = _make_window(headless_runner)
        _TimerClock(win, monkeypatch)
        service = win.notification
        service.max_count = 2
        closed = []
        first = service.open("1", on_close=lambda: closed.append(1))
        second = service.open("2", on_close=lambda: closed.append(2))
        runner.pump_frame()
        _step(service.view, 0.2)
        third = service.open("3", on_close=lambda: closed.append(3))
        assert first.closing and service.items == [second, third]
        assert service.view.items == [first, second, third]
        assert closed == []
        assert service.destroy() is True
        assert service.destroy() is False
        assert service.destroy(first) is False
        assert service.items == []
        _step(service.view, 0.15)
        assert closed == []
        _step(service.view, 0.15)
        assert closed == [1, 2, 3]
        assert service.view.items == []

    @pytest.mark.parametrize("pause", [False, True])
    def test_view_unmount_cancels_service_timers_without_user_callback(self, headless_runner, monkeypatch, pause):
        win, runner = _make_window(headless_runner)
        timers = _TimerClock(win, monkeypatch)
        closed = []
        service = win.notification
        item = service.open("Timed", duration=10, on_close=lambda: closed.append(True))
        runner.pump_frame()
        view = service.view
        _step(view, 0.2)
        if pause:
            _hover(view)
            assert item.remaining_ms is not None
        view.unmount()
        assert item.timer_id is None and item.remaining_ms is None
        assert service.items == []
        assert not service._hovered
        assert not timers.pending
        assert closed == []
        assert win.animation_manager.get_active_count() == 0

    def test_dispose_cancels_paused_and_exiting_without_callbacks(self, headless_runner, monkeypatch):
        win, runner = _make_window(headless_runner)
        timers = _TimerClock(win, monkeypatch)
        service = win.notification
        closed = []
        for i in range(4):
            service.open(str(i), duration=10, on_close=lambda: closed.append(True))
        runner.pump_frame()
        view = service.view
        _step(view, 0.2)
        _hover(view)
        _step(view, 0.2)
        items = view.items
        assert all(item.remaining_ms is not None for item in items)
        service.destroy(items[0])
        _step(view, 0.1)
        motions = [item.motion for item in items]
        callbacks = list(timers.callbacks.values())
        service.dispose_service()
        assert all(item.timer_id is None and item.remaining_ms is None for item in items)
        assert not timers.pending
        assert all(not motion.controller.is_running for motion in motions)
        for callback in callbacks:
            callback()
        assert win.animation_manager.get_active_count() == 0
        assert closed == []
        assert win.overlay_host.layer_for(view) is None
