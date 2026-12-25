"""测试 EventLoop 生命周期 & 非优先级功能"""

from lyncui.core.event_loop import (
    EventLoop,
    PriorityTask,
    TaskPriority,
)


class TestEventLoopLifecycle:
    def test_default_state(self):
        loop = EventLoop()
        assert loop._running is False
        assert loop._task_queue == []
        assert loop._platform_message_loop is None
        assert loop._processed_count == 0

    def test_start_sets_running(self):
        loop = EventLoop()
        loop.start()
        assert loop.is_running() is True

    def test_stop_sets_not_running(self):
        loop = EventLoop()
        loop.start()
        loop.stop()
        assert loop.is_running() is False

    def test_is_running_initial(self):
        loop = EventLoop()
        assert loop.is_running() is False

    def test_clear_removes_all_tasks(self):
        loop = EventLoop()
        loop.post_event(lambda: None)
        loop.post_event(lambda: None)
        assert len(loop._task_queue) == 2
        loop.clear()
        assert len(loop._task_queue) == 0

    def test_process_events_returns_count(self):
        loop = EventLoop()
        loop.post_event(lambda: None)
        count = loop.process_events()
        assert count == 1
        assert loop._processed_count == 1

    def test_process_events_respects_max_batch(self):
        loop = EventLoop()
        for _ in range(10):
            loop.post_event(lambda: None)
        count = loop.process_events(max_batch=3)
        assert count == 3
        remaining = loop.process_events(max_batch=10)
        assert remaining == 7

    def test_process_events_handles_callback_exception(self):
        loop = EventLoop()
        results = []
        loop.post_event(lambda: (_ for _ in ()).throw(RuntimeError("boom")))
        loop.post_event(lambda: results.append("ok"))
        count = loop.process_events()
        assert count == 1
        assert results == ["ok"]

    def test_process_events_empty_queue(self):
        loop = EventLoop()
        count = loop.process_events()
        assert count == 0

    def test_get_stats(self):
        loop = EventLoop()
        loop.post_event(lambda: None)
        loop.process_events()
        stats = loop.get_stats()
        assert stats["processed_count"] == 1
        assert stats["queue_size"] == 0
        assert "is_running" in stats

    def test_get_stats_with_pending(self):
        loop = EventLoop()
        loop.post_event(lambda: None)
        loop.post_event(lambda: None)
        stats = loop.get_stats()
        assert stats["queue_size"] == 2

    def test_platform_message_loop_set(self):
        loop = EventLoop()

        class _Loop:
            def pump(self):
                return True

            def wake(self):
                pass

            def drain(self):
                return False

        platform_loop = _Loop()
        loop.set_platform_message_loop(platform_loop)
        assert loop._platform_message_loop is platform_loop

    def test_run_without_platform_loop_raises(self):
        loop = EventLoop()
        try:
            loop.run()
        except RuntimeError as exc:
            assert "set_platform_message_loop" in str(exc)
        else:
            raise AssertionError("run() should require a platform message loop")

    def test_run_uses_drain_between_batches(self):
        """验证 run() inner loop 在批次间调用 drain() 而非 wake()"""
        loop = EventLoop()
        call_log = []

        class _Loop:
            def __init__(self):
                self.pump_calls = 0

            def pump(self):
                self.pump_calls += 1
                call_log.append("pump")
                return self.pump_calls < 3

            def wake(self):
                call_log.append("wake")

            def drain(self):
                call_log.append("drain")
                return False

        # 提交超过 max_batch 的事件，触发 inner loop 多批次
        # post_event 在 set_platform_message_loop 之前调用，不会触发 wake
        for _ in range(70):
            loop.post_event(lambda: None)

        loop.set_platform_message_loop(_Loop())
        loop.run()

        assert "drain" in call_log
        assert "wake" not in call_log

    def test_post_event_calls_wake(self):
        loop = EventLoop()
        called = []

        class _Loop:
            def pump(self):
                return False

            def wake(self):
                called.append(True)

            def drain(self):
                return False

        loop.set_platform_message_loop(_Loop())
        loop.post_event(lambda: None)
        assert len(called) == 1

    def test_post_event_wake_exception_handled(self):
        loop = EventLoop()

        class _Loop:
            def pump(self):
                return False

            def wake(self):
                raise RuntimeError("wake error")

            def drain(self):
                return False

        loop.set_platform_message_loop(_Loop())
        loop.post_event(lambda: None)


class TestPriorityTask:
    def test_priority_ordering(self):
        a = PriorityTask(TaskPriority.HIGH, lambda: None, 10)
        b = PriorityTask(TaskPriority.LOW, lambda: None, 5)
        assert a < b

    def test_sequence_ordering_same_priority(self):
        a = PriorityTask(TaskPriority.NORMAL, lambda: None, 5)
        b = PriorityTask(TaskPriority.NORMAL, lambda: None, 10)
        assert a < b

    def test_equality(self):
        a = PriorityTask(TaskPriority.NORMAL, lambda: None, 5)
        b = PriorityTask(TaskPriority.NORMAL, lambda: None, 5)
        assert a == b

    def test_inequality(self):
        a = PriorityTask(TaskPriority.HIGH, lambda: None, 5)
        b = PriorityTask(TaskPriority.LOW, lambda: None, 5)
        assert a != b

    def test_run_handles_callback_args(self):
        results = []
        loop = EventLoop()
        loop.post_event(lambda: results.append("done"))
        loop.process_events()
        assert results == ["done"]
