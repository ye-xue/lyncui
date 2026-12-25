"""Message 服务（O3.2 / C1b）

- ``window.message.*`` 无需把视图放进树即可使用；
- 服务持有 id 计数、max_count / duration / closable 配置、等待队列与自动关闭定时器；
  ``duration`` 单位为秒（0 = 不自动关闭）；
- 视图懒创建一次，挂在 ``"message"`` 命名层，只负责条目渲染与动画；
- 窗口级（跨页面）；窗口关闭清理定时器与服务。
"""

import pytest

from lyncui.core import Router
from lyncui.ui import Column, RouterView, Text, Window
from lyncui.ui.enums import MessageType


def _make_window(headless_runner, content=None):
    win = Window(title="message-service", width=400, height=300, child=content)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestMessageServiceBasics:
    def test_shortcuts_without_adding_to_tree(self, headless_runner):
        win, runner = _make_window(headless_runner, Text("content"))

        message_id = win.message.success("保存成功")
        runner.pump_frame()

        view = win.message.view
        assert isinstance(message_id, int)
        assert win.overlay_host.layer_for(view) is not None
        assert win.overlay_host.layer_for(view).name == "message"
        assert view in win.overlays
        assert len(win.message.active_messages) == 1
        assert win.message.active_messages[0].content == "保存成功"
        # 内容区不包含视图
        assert view.parent is not win.overlay_host.base_layer

    def test_view_is_created_once(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.message.success("a")
        view = win.message.view
        win.message.warning("b")
        win.message.error("c")
        win.message.info("d")
        runner.pump_frame()

        assert win.message.view is view
        assert len(win.message.active_messages) == 4
        assert len(win.overlays) == 1  # 一个视图组件
        assert [item.type for item in win.message.active_messages] == [
            MessageType.SUCCESS,
            MessageType.WARNING,
            MessageType.ERROR,
            MessageType.INFO,
        ]

    def test_show_returns_id_and_schedules_timer(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.message.max_count = 0
        message_id = win.message.open("带时长", duration=100.0)
        runner.pump_frame()

        msg = win.message.active_messages[0]
        assert msg.id == message_id
        assert msg.timer_id is not None
        assert win.timer_manager.get_active_timer_count() >= 1

    def test_service_configuration_applies_to_items(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.message.max_count = 0
        win.message.duration = 5.0
        win.message.default_closable = True

        win.message.open("默认配置")
        win.message.open("覆盖配置", duration=0.8, closable=False)
        runner.pump_frame()

        first, second = win.message.active_messages
        assert first.duration == 5.0
        assert first.closable is True
        assert second.duration == 0.8
        assert second.closable is False

    def test_view_has_no_items_before_show(self, headless_runner):
        win, runner = _make_window(headless_runner)
        view = win.message.view
        runner.pump_frame()
        assert view.items == []
        assert win.message.active_messages == []


class TestQueueSemantics:
    def test_max_count_removes_oldest_instead_of_queueing(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.message.max_count = 2

        first = win.message.open("第一条")
        second = win.message.open("第二条")
        third = win.message.open("第三条")
        runner.pump_frame()

        assert [item.id for item in win.message.active_messages] == [second, third]
        assert win.message.destroy(first) is False

    def test_unlimited_when_none_or_zero(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.message.max_count = None
        for index in range(6):
            win.message.open(f"m{index}")
        assert len(win.message.active_messages) == 6
        win.message.max_count = 0
        win.message.open("extra")
        assert len(win.message.active_messages) == 7


class TestManualClose:
    def test_close_removes_message_after_exit(self, headless_runner):
        win, runner = _make_window(headless_runner)
        message_id = win.message.open("手动关闭", duration=100.0)
        runner.pump_frame()
        msg = win.message.active_messages[0]
        view = win.message.view

        win.message.destroy(message_id)
        # 退出动画期间保留
        assert msg.closing is True
        assert msg in win.message.active_messages

        # 动画自然结束（on_end）→ 真正移除
        view._finish_close_item(msg)
        runner.pump_frame()

        assert all(m.id != message_id for m in win.message.active_messages)

    def test_close_unknown_id_is_silent(self, headless_runner):
        win, runner = _make_window(headless_runner)
        assert win.message.destroy(999999) is False
        runner.pump_frame()
        assert win.message.active_messages == []

    def test_destroy_newest_message(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.message.max_count = 1
        win.message.open("活跃")
        newest_id = win.message.open("等待")
        runner.pump_frame()
        assert [m.id for m in win.message.active_messages] == [newest_id]

        assert win.message.destroy(newest_id) is True
        msg = win.message.active_messages[0]
        win.message.view._finish_close_item(msg)
        runner.pump_frame()
        assert win.message.active_messages == []

    def test_close_accepts_item_or_id(self, headless_runner):
        win, runner = _make_window(headless_runner)
        first_id = win.message.open("第一条", duration=100.0)
        second_id = win.message.open("第二条", duration=100.0)
        runner.pump_frame()
        first = next(item for item in win.message.active_messages if item.id == first_id)

        assert win.message.destroy(first) is True
        assert win.message.destroy(999999) is False
        assert win.message.destroy(second_id) is True

    def test_destroy_fires_on_close_after_exit(self, headless_runner):
        win, runner = _make_window(headless_runner)
        closed = []
        win.message.max_count = 1
        win.message.open("活跃")
        newest_id = win.message.open("等待", duration=0, on_close=lambda: closed.append("pending"))
        runner.pump_frame()

        assert win.message.destroy(newest_id) is True
        msg = next(m for m in win.message.active_messages if m.id == newest_id)
        win.message.view._finish_close_item(msg)

        assert closed == ["pending"]
        assert win.message.active_messages == []

    def test_on_close_fires_after_exit_animation(self, headless_runner):
        win, runner = _make_window(headless_runner)
        closed = []
        message_id = win.message.open("退出回调", duration=0, on_close=lambda: closed.append("closed"))
        runner.pump_frame()
        msg = win.message.active_messages[0]
        view = win.message.view

        assert win.message.destroy(message_id) is True
        assert closed == []  # 退出动画期间尚未移除

        view._finish_close_item(msg)
        assert closed == ["closed"]

        win.message.destroy()
        assert closed == ["closed"]  # 同一条目不会重复回调

    def test_zero_duration_does_not_schedule_timer(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.message.open("常驻", duration=0)
        runner.pump_frame()

        assert win.message.active_messages[0].timer_id is None
        assert win.timer_manager.get_active_timer_count() == 0

    def test_auto_close_timeout_removes_message(self, headless_runner, monkeypatch):
        win, runner = _make_window(headless_runner)
        captured = {}

        def fake_set_timer(callback, interval_ms, priority=None):
            captured["callback"] = callback
            captured["interval_ms"] = interval_ms
            return 100

        monkeypatch.setattr(win.timer_manager, "set_timer", fake_set_timer)

        message_id = win.message.open("自动关闭", duration=1.2)
        runner.pump_frame()
        msg = win.message.active_messages[0]
        assert captured["interval_ms"] == 1200

        captured["callback"]()
        assert msg.closing is True

        win.message.view._finish_close_item(msg)
        assert all(m.id != message_id for m in win.message.active_messages)


class TestClear:
    def test_clear_removes_active_and_pending(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.message.max_count = 1
        win.message.open("活跃")
        win.message.open("等待")
        runner.pump_frame()
        assert win.message.active_messages

        win.message.destroy()
        assert all(item.closing for item in win.message.active_messages)
        for _ in range(20):
            win.animation_manager._process_frame(1 / 60)
            runner.pump_frame()

        assert win.message.active_messages == []
        assert win.message.view.items == []

    def test_clear_fires_on_close_once_for_active_and_pending(self, headless_runner):
        win, runner = _make_window(headless_runner)
        closed = []
        win.message.max_count = 1
        win.message.open("活跃", duration=0, on_close=lambda: closed.append("active"))
        win.message.open("等待", duration=0, on_close=lambda: closed.append("pending"))
        runner.pump_frame()

        win.message.destroy()
        assert closed == ["active"]
        for _ in range(20):
            win.animation_manager._process_frame(1 / 60)
            runner.pump_frame()

        assert closed == ["active", "pending"]
        assert win.message.active_messages == []


class TestWindowLifecycle:
    def test_window_close_disposes_service_and_timers(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.message.max_count = 0
        win.message.open("关窗口", duration=100.0)
        runner.pump_frame()
        assert win.timer_manager.get_active_timer_count() >= 1
        view = win.message.view

        win.close()

        assert win.timer_manager.get_active_timer_count() == 0
        assert win.overlay_host.layer_for(view) is None
        with pytest.raises(RuntimeError):
            win.message.view

    def test_window_close_does_not_fire_on_close(self, headless_runner):
        win, runner = _make_window(headless_runner)
        closed = []
        win.message.open("关窗口", duration=0, on_close=lambda: closed.append("closed"))
        runner.pump_frame()

        win.close()

        assert closed == []

    def test_two_windows_are_isolated(self, headless_runner):
        win_a, runner_a = _make_window(headless_runner)
        win_b, runner_b = _make_window(headless_runner)

        win_a.message.success("A")
        runner_a.pump_frame()
        runner_b.pump_frame()

        assert win_a.message.view is not win_b.message.view
        assert len(win_a.message.active_messages) == 1
        assert win_b.message.active_messages == []
        win_b.close()
        win_a.close()


class TestRouteSwitch:
    def test_window_level_message_survives_route_change(self, headless_runner):
        router = Router(
            routes=[
                {"path": "/a", "component": lambda: Column(children=[Text("A")])},
                {"path": "/b", "component": lambda: Column(children=[Text("B")])},
            ],
            initial="/a",
        )
        view = RouterView()
        win = Window(title="message-router", width=400, height=300, child=view, router=router)
        runner = headless_runner(win)
        runner.pump_frame()

        win.message.success("跨页面")
        runner.pump_frame()
        message_view = win.message.view

        router.push("/b")
        runner.pump_frame()

        assert win.overlay_host.layer_for(message_view) is not None
        assert len(win.message.active_messages) == 1
        assert win.message.view is message_view
