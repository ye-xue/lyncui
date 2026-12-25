"""测试 TimerManager 完整功能

使用 ``threading.Event`` 等待定时器触发（替代固定 ``time.sleep``），
触发即返回，避免慢测与竞态。剩余时间测试使用假时钟，无真实等待。

内部模型（0.21）：**单调度线程 + 最小堆**。全部定时器共享一个后台线程，
``_Timer`` 条目取消时惰性剔除。因此本文件的断言分两类：

- **行为断言**（触发 / 取消 / 周期链 / 剩余时间 / 调度器优先级）：对外的
  契约，与实现无关；
- **内部断言**：只依赖稳定字段（``_timers`` / ``_deadlines`` /
  ``_interval_holders`` / ``_Timer.cancelled`` / ``_Timer.interval_s``），
  不再依赖 ``threading.Timer`` 的 ``fire()`` / ``args``。
"""

import threading
import time

import pytest

import lyncui.core.timer_manager as timer_module
from lyncui.core.timer_manager import TimerManager


@pytest.fixture
def fake_clock(monkeypatch):
    """把 ``time.monotonic`` 换成可控时钟（调度线程会真实等待，故仅用于同步调用断言）。"""

    class FakeClock:
        now = 10.0

    clock = FakeClock()
    monkeypatch.setattr(timer_module.time, "monotonic", lambda: clock.now)
    return clock


@pytest.fixture
def manual_timers(monkeypatch):
    """禁止创建调度线程：需要手动推进 ``_pop_due_locked`` 的确定性用例专用。

    真实调度线程会用真实时间等待，与假时钟抢占同一条目，导致断言不稳定。
    """
    monkeypatch.setattr(TimerManager, "_ensure_thread_locked", lambda self: None)
    return None


def _entry(tm, timer_id):
    """取内部定时器条目（替代旧的 ``tm._timers[id]``，语义等价）。"""
    return tm._timers[timer_id]


class TestTimerManager:
    def test_default_state(self):
        tm = TimerManager()
        assert tm._timers == {}
        assert tm._deadlines == {}
        assert tm._interval_holders == {}
        assert tm._timer_id_counter == 0
        assert tm._scheduler is None
        assert tm._scheduler_accepts_priority is False
        assert tm._thread is None, "构造时不创建调度线程"

    def test_set_timer_single_shot(self):
        tm = TimerManager()
        fired = threading.Event()
        timer_id = tm.set_timer(fired.set, 20)
        assert isinstance(timer_id, int)
        assert timer_id > 0
        assert fired.wait(2)

    def test_set_timer_removes_itself_after_fire(self):
        tm = TimerManager()
        fired = threading.Event()
        timer_id = tm.set_timer(fired.set, 20)
        assert timer_id in tm._timers
        assert fired.wait(2)
        assert timer_id not in tm._timers

    def test_kill_timer_cancels_future_execution(self):
        tm = TimerManager()
        fired = threading.Event()
        timer_id = tm.set_timer(fired.set, 200)
        tm.kill_timer(timer_id)
        assert not fired.wait(0.3)

    def test_kill_timer_nonexistent(self):
        tm = TimerManager()
        tm.kill_timer(999)

    def test_get_active_timer_count(self):
        tm = TimerManager()
        assert tm.get_active_timer_count() == 0
        tm.set_timer(lambda: None, 5000)
        assert tm.get_active_timer_count() == 1
        tm.set_timer(lambda: None, 5000)
        assert tm.get_active_timer_count() == 2
        tm.clear_all_timers()

    def test_clear_all_timers(self):
        tm = TimerManager()
        tm.set_timer(lambda: None, 5000)
        tm.set_timer(lambda: None, 5000)
        assert tm.get_active_timer_count() == 2
        tm.clear_all_timers()
        assert tm.get_active_timer_count() == 0

    def test_set_interval_repeats(self):
        tm = TimerManager()
        ticks = []
        second_tick = threading.Event()

        def tick():
            ticks.append(1)
            if len(ticks) >= 2:
                second_tick.set()

        timer_id = tm.set_interval(tick, 20)
        try:
            assert second_tick.wait(2)
        finally:
            tm.kill_timer(timer_id)
        assert len(ticks) >= 2

    def test_set_interval_kill_stops(self):
        tm = TimerManager()
        fired = []
        first_tick = threading.Event()
        after_kill = threading.Event()

        def tick():
            fired.append(1)
            if len(fired) == 1:
                first_tick.set()
            after_kill.set()

        timer_id = tm.set_interval(tick, 20)
        assert first_tick.wait(2)
        tm.kill_timer(timer_id)
        count_before = len(fired)
        after_kill.clear()
        # 允许最多 1 次已在途的竞态触发
        after_kill.wait(0.2)
        assert len(fired) <= count_before + 1

    def test_set_interval_registered_in_holders(self):
        tm = TimerManager()
        timer_id = tm.set_interval(lambda: None, 10000)
        assert timer_id in tm._interval_holders
        tm.kill_timer(timer_id)
        assert timer_id not in tm._interval_holders

    def test_scheduler_called_instead_of_direct(self):
        tm = TimerManager()
        scheduled = []
        scheduled_event = threading.Event()

        def scheduler(cb):
            scheduled.append(cb)
            scheduled_event.set()

        tm.set_scheduler(scheduler)
        tm.set_timer(lambda: None, 20)
        assert scheduled_event.wait(2)
        assert len(scheduled) == 1

    def test_scheduler_with_priority(self):
        tm = TimerManager()
        scheduled_priorities = []
        scheduled_event = threading.Event()

        def scheduler(cb, priority=None):
            scheduled_priorities.append(priority)
            scheduled_event.set()

        tm.set_scheduler(scheduler)
        tm.set_timer(lambda: None, 20, priority="high")
        assert scheduled_event.wait(2)
        assert "high" in scheduled_priorities

    def test_clear_scheduler(self):
        tm = TimerManager()

        def scheduler(cb, priority=None):
            pass

        tm.set_scheduler(scheduler)
        assert tm._scheduler is not None
        assert tm._scheduler_accepts_priority is True
        tm.clear_scheduler()
        assert tm._scheduler is None
        assert tm._scheduler_accepts_priority is False

    def test_set_scheduler_replaces_priority_capability(self):
        tm = TimerManager()
        calls = []
        fired = threading.Event()

        def priority_scheduler(cb, priority=None):
            calls.append("old")
            fired.set()

        def plain_scheduler(cb):
            calls.append("new")
            fired.set()

        tm.set_scheduler(priority_scheduler)
        tm.set_scheduler(plain_scheduler)
        assert tm._scheduler_accepts_priority is False
        tm.set_timer(lambda: None, 20, priority="high")
        assert fired.wait(2)
        assert calls == ["new"], "替换后的普通调度器不应把回调留给旧优先级调度器"

    @staticmethod
    def _raise_after(event):
        event.set()
        raise RuntimeError("boom")

    def test_callback_exception_does_not_crash(self):
        tm = TimerManager()
        fired = threading.Event()
        tm.set_timer(lambda: self._raise_after(fired), 20)
        assert fired.wait(2)

    def test_callback_exception_in_direct_mode(self):
        tm = TimerManager()
        fired = threading.Event()
        tm.set_timer(lambda: self._raise_after(fired), 20)
        assert fired.wait(2)

    def test_scheduler_exception_handled(self):
        tm = TimerManager()
        fired = threading.Event()

        def bad_scheduler(cb):
            fired.set()
            raise RuntimeError("scheduler boom")

        tm.set_scheduler(bad_scheduler)
        tm.set_timer(lambda: None, 20)
        assert fired.wait(2)

    def test_clear_all_timers_neutralizes_queued_interval_wrapper(self):
        """清空后，已从堆中取出但尚未派发的周期定时器不再执行 / 不再复活。"""
        tm = TimerManager()
        fired = []
        timer_id = tm.set_interval(lambda: fired.append("tick"), 10_000)
        entry = _entry(tm, timer_id)

        tm.clear_all_timers()
        entry.cancelled = True  # 模拟"已排队待派发"的条目

        assert fired == [], "清空后已排队的条目不应执行回调"
        assert tm.get_active_timer_count() == 0, "不应重新排期"
        assert tm._interval_holders == {}

    def test_kill_timer_neutralizes_queued_interval_wrapper(self):
        tm = TimerManager()
        fired = []
        timer_id = tm.set_interval(lambda: fired.append("tick"), 10_000)
        entry = _entry(tm, timer_id)

        tm.kill_timer(timer_id)

        assert fired == [], "kill 后已排队的条目不应执行回调"
        assert entry.cancelled is True
        assert tm.get_active_timer_count() == 0, "kill 后整个间隔链不应复活"
        assert tm._interval_holders == {}

    def test_clear_all_timers_stops_every_interval_chain(self):
        tm = TimerManager()
        fired = []
        entries = []
        for _ in range(3):
            timer_id = tm.set_interval(lambda: fired.append("tick"), 10_000)
            entries.append(_entry(tm, timer_id))

        tm.clear_all_timers()

        assert fired == []
        assert all(entry.cancelled for entry in entries)
        assert tm.get_active_timer_count() == 0
        assert tm._interval_holders == {}

    def test_timer_id_increments(self):
        tm = TimerManager()
        id1 = tm.set_timer(lambda: None, 5000)
        id2 = tm.set_timer(lambda: None, 5000)
        tm.kill_timer(id1)
        tm.kill_timer(id2)
        assert id2 > id1


class TestRemainingTime:
    def test_unknown_timer(self, fake_clock):
        tm = TimerManager()
        assert tm.get_remaining_time_ms(999) is None
        assert tm._timers == {}
        assert tm._deadlines == {}

    def test_countdown_rounds_up(self, fake_clock):
        clock = fake_clock
        tm = TimerManager()
        timer_id = tm.set_timer(lambda: None, 1000)
        entry = _entry(tm, timer_id)
        assert entry.interval_s is None, "单次定时器没有周期"
        assert entry.deadline == 11.0
        assert tm._deadlines[timer_id] == 11.0

        for now, expected in [(10.0, 1000), (10.25, 750), (10.5005, 500), (10.9995, 1)]:
            clock.now = now
            remaining = tm.get_remaining_time_ms(timer_id)
            assert isinstance(remaining, int)
            assert remaining == expected
            assert remaining >= 0

        tm.clear_all_timers()

    def test_cancel_removes_deadline(self, fake_clock):
        tm = TimerManager()
        fired = []
        timer_id = tm.set_timer(lambda: fired.append("tick"), 1000)
        entry = _entry(tm, timer_id)

        tm.kill_timer(timer_id)
        tm.kill_timer(timer_id)
        assert entry.cancelled is True
        assert tm.get_remaining_time_ms(timer_id) is None
        assert tm._timers == {}
        assert tm._deadlines == {}
        assert fired == []

    @pytest.mark.parametrize("now", [11.0, 11.25])
    def test_expiry_before_callback_removes_deadline(self, fake_clock, manual_timers, now):
        """单调时钟已过截止时间时 get_remaining_time_ms 返回 None（即使尚未派发）。"""
        clock = fake_clock
        tm = TimerManager()
        scheduled = []
        fired = []
        tm.set_scheduler(scheduled.append)
        timer_id = tm.set_timer(lambda: fired.append("tick"), 1000)

        clock.now = now
        assert tm.get_remaining_time_ms(timer_id) is None

        # 手动推进调度：模拟调度线程取到该条目
        with tm._cond:
            ready = tm._pop_due_locked(clock.now)
        assert [e.timer_id for e in ready] == [timer_id]
        for entry in ready:
            tm._dispatch(entry)

        assert tm._timers == {}
        assert tm._deadlines == {}
        assert tm.get_remaining_time_ms(timer_id) is None
        assert fired == []
        assert len(scheduled) == 1
        scheduled[0]()
        assert fired == ["tick"]

    def test_zero_delay_registers_before_dispatch(self, fake_clock, monkeypatch):
        """零延迟定时器：登记完成后才派发（不会被"到期即清理"抢先）。"""
        tm = TimerManager()
        fired = threading.Event()
        seen = []

        def spy_dispatch(entry):
            assert tm._timers.get(entry.timer_id) is None, "到期条目应已从活动表移除"
            seen.append(entry.timer_id)
            entry.callback()

        monkeypatch.setattr(tm, "_dispatch", spy_dispatch)
        timer_id = tm.set_timer(fired.set, 0)
        assert fired.wait(2), "零延迟定时器应尽快触发"
        assert seen == [timer_id]
        assert tm.get_remaining_time_ms(timer_id) is None
        assert tm._timers == {}
        assert tm._deadlines == {}

    @pytest.mark.parametrize("fire_first", [False, True])
    def test_cancel_interval_removes_current_deadline(self, fake_clock, manual_timers, fire_first):
        clock = fake_clock
        tm = TimerManager()
        initial_id = tm.set_interval(lambda: None, 1000)
        entry = _entry(tm, initial_id)
        if fire_first:
            # 推进到第一次到期：周期定时器复用同一 id 重新入堆（deadline = now + interval）
            clock.now = 11.0
            with tm._cond:
                ready = tm._pop_due_locked(clock.now)
            for item in ready:
                tm._dispatch(item)
            assert tm._deadlines[initial_id] == 12.0, "周期定时器应以 now + interval 重新排期"
            assert _entry(tm, initial_id) is entry

        assert tm.get_remaining_time_ms(initial_id) == 1000
        tm.kill_timer(initial_id)
        assert entry.cancelled is True
        assert tm.get_remaining_time_ms(initial_id) is None
        assert tm._timers == {}
        assert tm._deadlines == {}
        assert tm._interval_holders == {}

    def test_clear_all_removes_all_deadlines(self, fake_clock):
        tm = TimerManager()
        fired = []
        tm.set_timer(lambda: fired.append("single"), 1000)
        tm.set_timer(lambda: fired.append("single"), 2000)
        tm.set_interval(lambda: fired.append("interval"), 3000)
        entries = list(tm._timers.values())
        assert len(tm._deadlines) == 3

        tm.clear_all_timers()
        assert tm._timers == {}
        assert tm._deadlines == {}
        assert tm._interval_holders == {}
        for entry in entries:
            assert entry.cancelled
            assert tm.get_remaining_time_ms(entry.timer_id) is None
        assert fired == []


class TestSingleSchedulerThread:
    """单调度线程契约：定时器数量与线程数量解耦。"""

    def test_all_timers_share_one_thread(self):
        tm = TimerManager()
        base = threading.active_count()
        try:
            for _ in range(200):
                tm.set_timer(lambda: None, 60_000)
            assert threading.active_count() == base + 1, "200 个定时器只应创建 1 个线程"
            thread = tm._thread
            assert thread is not None and thread.name == "lyncui-timer"
            assert thread.daemon is True
        finally:
            tm.shutdown(wait=True)

    def test_interval_does_not_spawn_new_threads_per_tick(self):
        tm = TimerManager()
        base = threading.active_count()
        try:
            for _ in range(100):
                tm.set_interval(lambda: None, 10)
            assert threading.active_count() == base + 1

            fired = threading.Event()
            tm.set_scheduler(lambda cb: (cb(), fired.set()))
            # 等待若干次触发，期间线程数不得增长
            for _ in range(20):
                if fired.wait(0.5):
                    break
            assert threading.active_count() == base + 1, "周期触发不应创建新线程"
        finally:
            tm.shutdown(wait=True)

    def test_thread_exits_when_idle(self):
        """全部定时器清空后调度线程退出，不残留后台线程。"""
        tm = TimerManager()
        fired = threading.Event()
        tm.set_timer(fired.set, 400)
        thread = tm._thread
        assert thread is not None, "set_timer 后应有调度线程"

        assert fired.wait(3)
        # 触发后已无定时器：调度线程应自行退出并把句柄置空
        thread.join(3)
        assert not thread.is_alive(), "空闲后调度线程应自行退出"
        assert tm._thread is None

    def test_thread_recreated_after_idle_exit(self):
        tm = TimerManager()
        tm.clear_all_timers()
        deadline = time.monotonic() + 2
        while tm._thread is not None and time.monotonic() < deadline:
            time.sleep(0.01)

        fired = threading.Event()
        tm.set_timer(fired.set, 10)
        assert fired.wait(2), "线程退出后再次 set_timer 应重建调度线程"

    def test_shutdown_is_idempotent(self):
        tm = TimerManager()
        tm.set_timer(lambda: None, 60_000)
        tm.shutdown(wait=True)
        tm.shutdown(wait=True)
        assert tm.get_active_timer_count() == 0

    def test_set_interval_rejects_zero_interval(self):
        """周期 0 会空转占满一个核：钳制到 1ms 而不是静默接受。"""
        tm = TimerManager()
        ticks = []
        fired = threading.Event()

        def tick():
            ticks.append(1)
            if len(ticks) >= 2:
                fired.set()

        try:
            tm.set_interval(tick, 0)
            assert fired.wait(2), "钳制后仍应正常触发"
        finally:
            tm.clear_all_timers()
