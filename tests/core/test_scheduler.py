"""SchedulerBinding 语义测试（T4.6）

覆盖：transient 回调去重（每帧最多一次）/ transient 自动清空与回调内重注册 /
三阶段相位流转 / post-frame 回调执行与清空。
"""

from lyncui.core.scheduler import SchedulerBinding, SchedulerPhase


def test_transient_duplicate_registration_runs_once():
    scheduler = SchedulerBinding()
    calls = []

    def tick(delta):
        calls.append(delta)

    scheduler.add_transient_callback(tick)
    scheduler.add_transient_callback(tick)
    scheduler.add_transient_callback(tick)
    assert scheduler.transient_callback_count == 1

    scheduler.handle_begin_frame(0.016)
    assert calls == [0.016]


def test_transient_cleared_after_frame_and_reregister():
    scheduler = SchedulerBinding()
    calls = []

    def tick(delta):
        calls.append(delta)
        scheduler.add_transient_callback(tick)  # 每帧重注册（ticker 模式）

    scheduler.add_transient_callback(tick)
    scheduler.handle_begin_frame(0.016)
    assert scheduler.transient_callback_count == 1
    scheduler.handle_begin_frame(0.016)
    assert calls == [0.016, 0.016]


def test_transient_equal_bound_methods_are_deduplicated():
    class Ticker:
        def __init__(self):
            self.calls = 0

        def tick(self, delta):
            self.calls += 1

    scheduler = SchedulerBinding()
    ticker = Ticker()
    scheduler.add_transient_callback(ticker.tick)
    scheduler.add_transient_callback(ticker.tick)

    scheduler.handle_begin_frame(0.016)
    assert ticker.calls == 1


def test_phase_flow_and_post_frame_callbacks():
    scheduler = SchedulerBinding()
    order = []

    assert scheduler.phase is SchedulerPhase.IDLE
    assert scheduler.is_idle is True

    scheduler.add_transient_callback(lambda delta: order.append(("transient", delta)))
    scheduler.add_post_frame_callback(lambda: order.append(("post", None)))

    scheduler.handle_begin_frame(0.01)
    assert scheduler.phase is SchedulerPhase.TRANSIENT
    scheduler.set_persistent_phase()
    assert scheduler.phase is SchedulerPhase.PERSISTENT
    scheduler.handle_end_frame()

    assert order == [("transient", 0.01), ("post", None)]
    assert scheduler.phase is SchedulerPhase.IDLE
    assert scheduler.post_frame_callback_count == 0


def test_reset_clears_callbacks_and_phase():
    scheduler = SchedulerBinding()
    scheduler.add_transient_callback(lambda delta: None)
    scheduler.add_post_frame_callback(lambda: None)
    scheduler.set_persistent_phase()

    scheduler.reset()

    assert scheduler.transient_callback_count == 0
    assert scheduler.post_frame_callback_count == 0
    assert scheduler.phase is SchedulerPhase.IDLE
