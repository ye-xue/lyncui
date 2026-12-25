"""Message loading + key 原地更新测试。"""

from lyncui.ui import Text, Window
from lyncui.ui.enums import MessageType
from lyncui.ui.feedback.loading import Spin


def _make_window(headless_runner):
    win = Window(title="message-key", width=400, height=300, child=Text("content"))
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


class TestMessageLoading:
    def test_loading_uses_spin_and_no_timer_by_default(self, headless_runner):
        win, runner = _make_window(headless_runner)
        message_id = win.message.loading("提交中...", key="submit")
        runner.pump_frame()

        item = win.message.active_messages[0]
        assert item.id == message_id
        assert item.key == "submit"
        assert item.type == MessageType.LOADING
        assert item.duration == 0
        assert item.timer_id is None
        assert isinstance(item.parts["icon"], Spin)

    def test_key_update_loading_to_success(self, headless_runner):
        win, runner = _make_window(headless_runner)
        loading_id = win.message.loading("提交中...", key="submit")
        runner.pump_frame()
        old_icon = win.message.active_messages[0].parts["icon"]

        success_id = win.message.success("提交成功", key="submit")
        runner.pump_frame()

        assert success_id == loading_id
        assert len(win.message.active_messages) == 1
        item = win.message.active_messages[0]
        assert item.type == MessageType.SUCCESS
        assert item.content == "提交成功"
        assert item.parts["content"].text == "提交成功"
        assert item.parts["icon"] is not old_icon
        # 更新后按服务默认时长重新计时
        assert item.duration == win.message.duration
        assert item.timer_id is not None

    def test_key_update_loading_to_error(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.message.loading("提交中...", key="submit", duration=0)
        win.message.error("提交失败", key="submit", duration=0)
        runner.pump_frame()

        assert len(win.message.active_messages) == 1
        item = win.message.active_messages[0]
        assert item.type == MessageType.ERROR
        assert item.content == "提交失败"

    def test_distinct_keys_create_separate_messages(self, headless_runner):
        win, runner = _make_window(headless_runner)
        first = win.message.loading("A", key="a", duration=0)
        second = win.message.loading("B", key="b", duration=0)
        runner.pump_frame()

        assert first != second
        assert len(win.message.active_messages) == 2

    def test_update_resets_timer(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.message.loading("等待", key="k", duration=0)
        runner.pump_frame()
        item = win.message.active_messages[0]
        assert item.timer_id is None

        win.message.success("完成", key="k", duration=100)
        runner.pump_frame()
        assert item.timer_id is not None

        first_timer = item.timer_id
        win.message.success("继续", key="k", duration=100)
        runner.pump_frame()
        assert item.timer_id is not None
        assert item.timer_id != first_timer

    def test_old_queued_timeout_does_not_close_updated_message(self, headless_runner, monkeypatch):
        win, runner = _make_window(headless_runner)
        callbacks = []

        def set_timer(callback, interval_ms):
            callbacks.append(callback)
            return len(callbacks)

        monkeypatch.setattr(win.timer_manager, "set_timer", set_timer)
        monkeypatch.setattr(win.timer_manager, "kill_timer", lambda timer_id: None)
        win.message.info("Old", key="same", duration=1)
        runner.pump_frame()
        item = win.message.active_messages[0]
        win.message.success("Updated", key="same", duration=3)
        callbacks[0]()
        assert item.closing is False
        callbacks[1]()
        assert item.closing is True

    def test_hover_pauses_only_target_and_key_update_resets_remaining_time(self, headless_runner, monkeypatch):
        win, runner = _make_window(headless_runner)
        monkeypatch.setattr(win.timer_manager, "get_remaining_time_ms", lambda timer_id: 800)
        win.message.info("First", key="hovered", duration=100)
        win.message.info("Other", duration=100)
        runner.pump_frame()
        first, other = win.message.active_messages
        other_timer = other.timer_id
        view = win.message.view
        view._set_hovered_item(first)
        assert first.timer_id is None
        assert first.remaining_ms == 800
        assert other.timer_id == other_timer

        win.message.success("Updated", key="hovered", duration=2)
        assert first.timer_id is None
        assert first.remaining_ms == 2000
        win.message.pause_on_hover = False
        assert first.timer_id is not None
        assert first.remaining_ms is None
        win.message.pause_on_hover = True
        assert first.remaining_ms == 800
        win.message.success("Sticky", key="hovered", duration=0)
        view._set_hovered_item(None)
        assert first.timer_id is None
        assert first.remaining_ms is None

    def test_update_unknown_key_creates_new(self, headless_runner):
        win, runner = _make_window(headless_runner)
        win.message.success("A", duration=0)
        win.message.success("B", key="new", duration=0)
        runner.pump_frame()
        assert len(win.message.active_messages) == 2
