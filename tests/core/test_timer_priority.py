"""测试定时器管理器的优先级功能

使用 ``threading.Event`` 等待定时器回调投递到事件循环（替代固定 sleep），
再显式 ``process_events()`` 排空队列。
"""

import threading

from lyncui.core import EventLoop, TaskPriority, TimerManager


def test_timer_with_priority():
    """测试定时器支持优先级参数"""
    loop = EventLoop()
    timer_mgr = TimerManager()

    execution_order = []
    posted_count = [0]
    all_posted = threading.Event()

    def scheduler(cb, priority=None):
        posted_count[0] += 1
        if posted_count[0] >= 4:
            all_posted.set()
        loop.post_event(cb, priority)

    timer_mgr.set_scheduler(scheduler)

    for interval_ms, label, priority in (
        (10, "LOW", TaskPriority.LOW),
        (10, "IMMEDIATE", TaskPriority.IMMEDIATE),
        (10, "NORMAL", TaskPriority.NORMAL),
        (10, "HIGH", TaskPriority.HIGH),
    ):
        timer_mgr.set_timer(lambda lbl=label: execution_order.append(lbl), interval_ms=interval_ms, priority=priority)

    assert all_posted.wait(2)
    loop.process_events()

    expected_order = ["IMMEDIATE", "HIGH", "NORMAL", "LOW"]
    assert execution_order == expected_order, f"期望 {expected_order}, 实际 {execution_order}"


def test_interval_with_priority():
    """测试重复定时器支持优先级"""
    timer_mgr = TimerManager()

    execution_count = [0]
    priorities = []
    enough = threading.Event()

    def scheduler(cb, priority=None):
        priorities.append(priority)
        cb()  # 直接执行，隔离事件循环时序

    def tick():
        execution_count[0] += 1
        if execution_count[0] >= 3:
            enough.set()

    timer_mgr.set_scheduler(scheduler)
    timer_id = timer_mgr.set_interval(tick, interval_ms=20, priority=TaskPriority.HIGH)
    try:
        assert enough.wait(2)
        assert execution_count[0] >= 3
        assert priorities and all(p == TaskPriority.HIGH for p in priorities)
    finally:
        timer_mgr.kill_timer(timer_id)


def test_timer_without_priority():
    """测试定时器不使用优先级时正常工作"""
    loop = EventLoop()
    timer_mgr = TimerManager()

    executed = [False]
    posted = threading.Event()

    def scheduler(cb, priority=None):
        posted.set()
        loop.post_event(cb, priority)

    def mark():
        executed[0] = True

    timer_mgr.set_scheduler(scheduler)
    timer_mgr.set_timer(mark, interval_ms=10)

    assert posted.wait(2)
    loop.process_events()
    assert executed[0], "定时器应该被执行"
