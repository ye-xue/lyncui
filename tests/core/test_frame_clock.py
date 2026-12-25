"""FrameClock 状态机：请求 / 合并 / 取消 / 停止（确定性钩子驱动）。"""

import threading
import time

from lyncui.core.frame_clock import FrameClock


class _GatedWait:
    """可控的 wait_vsync：每次调用阻塞，直到测试放行。"""

    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()

    def __call__(self):
        self.entered.set()
        self.release.wait(5)
        self.entered.clear()

    def next_cycle(self):
        self.entered.clear()
        self.release.clear()


def _wait_until(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return False


def _make_clock():
    gate = _GatedWait()
    frames = []
    clock = FrameClock(gate, lambda: frames.append("frame"), name="test-frame-clock")
    return clock, gate, frames


def test_one_frame_per_vsync():
    clock, gate, frames = _make_clock()
    try:
        clock.request()
        assert gate.entered.wait(5)
        gate.release.set()
        assert _wait_until(lambda: len(frames) == 1)
        time.sleep(0.05)  # 空闲期不产生额外帧
        assert len(frames) == 1
        assert not gate.entered.is_set()  # 无请求时不再等待 vsync
    finally:
        clock.stop()


def test_repeated_requests_coalesce():
    clock, gate, frames = _make_clock()
    try:
        for _ in range(5):
            clock.request()
        assert gate.entered.wait(5)
        gate.release.set()
        assert _wait_until(lambda: len(frames) == 1)
        time.sleep(0.05)
        assert len(frames) == 1
    finally:
        clock.stop()


def test_cancel_drops_scheduled_frame():
    clock, gate, frames = _make_clock()
    try:
        clock.request()
        assert gate.entered.wait(5)
        clock.cancel()
        gate.release.set()
        time.sleep(0.05)
        assert frames == []

        # 取消后可重新请求：下一轮 vsync 正常投递
        gate.next_cycle()
        clock.request()
        assert gate.entered.wait(5)
        gate.release.set()
        assert _wait_until(lambda: len(frames) == 1)
    finally:
        clock.stop()


def test_stop_terminates_thread():
    clock, gate, _ = _make_clock()
    gate.release.set()  # 不阻塞在 vsync 上，确保线程能及时退出
    clock.request()
    clock.stop()
    clock._thread.join(timeout=5)
    assert clock.is_stopped
    assert not clock._thread.is_alive()


def test_request_after_stop_is_ignored():
    clock, gate, frames = _make_clock()
    gate.release.set()
    clock.stop()
    clock.request()
    time.sleep(0.05)
    assert frames == []
