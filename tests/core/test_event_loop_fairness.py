"""EventLoop 公平性回归测试。

三个历史缺陷（都与 GIL 无关，纯调度逻辑）：

1. ``run()`` 内层排空循环没有时间预算：生产者（后台任务高频 ``post_event``）
   比消费（每批 64 个）快时，内层循环永不返回，``pump()`` 再也拿不到控制权
   —— ``WM_PAINT`` 不被处理、输入不再读取，界面冻结。实测 100 万个积压事件时
   有 7.08s 完全进不到 ``pump()``。
2. 内层循环不检查 ``_running``：上述状态下 ``App.quit()`` 只置标志，退不出去。
3. 帧交付用 ``NORMAL`` 优先级投递：队列里积压成千上万条普通回调时，本帧排在
   它们之后，表现为"界面卡住"而不是掉帧。

本文件锁定修复后的契约：``pump()`` 的调用间隔有上限，``stop()`` 最多延迟
一个预算，帧交付不被普通回调挤压。
"""

import threading
import time

import pytest

from lyncui.core.event_loop import _DRAIN_BUDGET_S, EventLoop, TaskPriority


class _RecordingLoop:
    """平台消息循环桩：记录每次 pump 的时刻，可设定退出条件。"""

    def __init__(self, stop_after=None):
        self.pump_times = []
        self.drain_calls = 0
        self._stop_after = stop_after

    def pump(self):
        self.pump_times.append(time.monotonic())
        if self._stop_after is not None and len(self.pump_times) >= self._stop_after:
            return False
        return True

    def wake(self):
        pass

    def drain(self):
        self.drain_calls += 1
        return True

    def gaps_ms(self):
        return [(b - a) * 1000.0 for a, b in zip(self.pump_times, self.pump_times[1:])]


def _flood(loop, stop, chunk=2000):
    """后台线程：尽可能快地投递事件，模拟"进度回调刷屏"。"""
    while not stop.is_set():
        for _ in range(chunk):
            loop.post_event(lambda: None)


def test_pump_is_not_starved_by_backlog():
    """队列积压时 pump() 仍按预算周期性获得控制权（修复前会饿死 7 秒级）。"""
    loop = EventLoop()
    platform = _RecordingLoop(stop_after=40)
    loop.set_platform_message_loop(platform)

    stop = threading.Event()
    producer = threading.Thread(target=_flood, args=(loop, stop), daemon=True)
    producer.start()
    try:
        loop.run()
    finally:
        stop.set()
        producer.join(5)

    gaps = platform.gaps_ms()
    assert gaps, "应至少产生两次 pump"
    worst = max(gaps)
    # 预算 8ms + 一批回调的执行开销；给足 10x 余量，仍远小于修复前的秒级
    assert worst < _DRAIN_BUDGET_S * 1000 * 10, f"pump 间隔过长: {worst:.1f}ms"


def test_stop_exits_promptly_under_backlog():
    """积压状态下 stop() 必须能在有限时间内让 run() 返回（修复前退不出去）。"""
    loop = EventLoop()
    platform = _RecordingLoop()  # 永不主动返回 False
    loop.set_platform_message_loop(platform)

    stop = threading.Event()
    producer = threading.Thread(target=_flood, args=(loop, stop), daemon=True)
    producer.start()

    runner = threading.Thread(target=loop.run, daemon=True)
    runner.start()

    # 让生产者与消费者都跑起来（积压不要求达到某个具体量级：
    # 只要生产者持续投递，"内层循环是否会饿死 pump" 就已被验证）
    deadline = time.monotonic() + 5
    while loop.get_stats()["processed_count"] == 0 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert loop.get_stats()["processed_count"] > 0, "run() 应已开始处理事件"

    started = time.monotonic()
    loop.stop()
    runner.join(5)
    exit_latency = time.monotonic() - started

    stop.set()
    producer.join(5)

    assert not runner.is_alive(), "stop() 后 run() 必须退出"
    assert exit_latency < 2.0, f"stop() 到退出的延迟过长: {exit_latency:.2f}s"


def test_backlog_does_not_grow_unbounded_while_running():
    """预算生效后，消费速度不会长期为 0（否则积压无限增长）。"""
    loop = EventLoop()
    platform = _RecordingLoop(stop_after=30)
    loop.set_platform_message_loop(platform)

    stop = threading.Event()
    producer = threading.Thread(target=_flood, args=(loop, stop), daemon=True)
    producer.start()
    try:
        loop.run()
    finally:
        stop.set()
        producer.join(5)

    assert loop.get_stats()["processed_count"] > 0, "运行期间必须实际处理事件"


def test_frame_delivery_uses_high_priority():
    """帧交付走 HIGH：普通回调积压时不会被排在队尾。"""
    loop = EventLoop()
    order = []

    # 先塞入大量普通回调，再投递"帧"
    for _ in range(500):
        loop.post_event(lambda: order.append("normal"))
    loop.post_event(lambda: order.append("frame"), TaskPriority.HIGH)

    loop.process_events(max_batch=600)

    assert order[0] == "frame", "帧交付必须先于积压的普通回调执行"
    assert order.count("normal") == 500


def test_priority_order_preserved_within_budget():
    """预算只影响何时回到 pump()，不改变同优先级 FIFO 与优先级序。"""
    loop = EventLoop()
    order = []
    loop.post_event(lambda: order.append("n1"), TaskPriority.NORMAL)
    loop.post_event(lambda: order.append("h1"), TaskPriority.HIGH)
    loop.post_event(lambda: order.append("n2"), TaskPriority.NORMAL)
    loop.post_event(lambda: order.append("i1"), TaskPriority.IMMEDIATE)

    loop.process_events()

    assert order == ["i1", "h1", "n1", "n2"]


def test_drain_stops_at_max_rounds():
    """硬轮次上限：即使预算未用尽（回调极快），也不会在一轮里排空无限队列。"""
    loop = EventLoop()
    platform = _RecordingLoop(stop_after=2)
    loop.set_platform_message_loop(platform)
    for _ in range(100_000):
        loop.post_event(lambda: None)

    loop.run()

    # 两轮 pump，每轮最多 _MAX_DRAIN_ROUNDS*64 个，远小于 10 万
    assert loop.get_stats()["queue_size"] > 0, "不应在一轮内排空 10 万条（需要保持 pump 公平）"


class _ImmediateStopLoop(_RecordingLoop):
    def pump(self):
        super().pump()
        return len(self.pump_times) < 3


def test_run_returns_false_when_platform_stops():
    loop = EventLoop()
    loop.set_platform_message_loop(_ImmediateStopLoop())
    loop.run()
    assert loop.is_running() is False


def test_run_requires_platform_loop():
    with pytest.raises(RuntimeError, match="set_platform_message_loop"):
        EventLoop().run()
