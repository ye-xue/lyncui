"""``run_in_background`` 线程池契约（回归"每次调用起一个 OS 线程"）。

历史实现每个任务都 ``threading.Thread(...).start()``：200 个任务 = 200 个
线程。改为共享有界线程池后，线程数由池容量决定，与任务数解耦。

``daemon=False`` 例外：线程池 worker 全是守护线程，无法满足"不阻塞进程退出"
的语义，因此这一档保留专属线程（并有独立用例覆盖）。
"""

import threading
import time

import pytest

from lyncui.core import EventLoop
from lyncui.core.background import (
    BackgroundTask,
    _thread_pool_size,
    run_in_background,
    shutdown_thread_pool,
)


@pytest.fixture(autouse=True)
def _clean_pool():
    """每个用例后关闭线程池，避免污染其他测试的线程计数。"""
    yield
    shutdown_thread_pool(wait=True)


def _wait_all(tasks, timeout=10.0):
    for task in tasks:
        assert task.wait(timeout), f"task did not finish: state={task.state}"


def test_thread_count_is_bounded_by_pool_size():
    """200 个任务不会创建 200 个线程。"""
    loop = EventLoop()
    release = threading.Event()
    base = threading.active_count()

    tasks = [run_in_background(fn=release.wait, event_loop=loop) for _ in range(200)]
    try:
        # 池按需增长到容量上限即停（不会因任务数而继续增长）
        deadline = time.monotonic() + 5
        while threading.active_count() < base + 1 and time.monotonic() < deadline:
            time.sleep(0.01)
        time.sleep(0.2)
        grown = threading.active_count() - base
        assert grown <= _thread_pool_size(), f"线程数 {grown} 超过池容量 {_thread_pool_size()}"
        assert grown < 200, "线程数不应随任务数线性增长"
    finally:
        release.set()
        _wait_all(tasks)


def test_all_tasks_still_complete_when_pool_is_saturated():
    """池满时任务排队（保持 PENDING），不会丢任务。"""
    loop = EventLoop()
    results = []
    tasks = [
        run_in_background(fn=lambda i=i: results.append(i), on_complete=None, event_loop=loop)
        for i in range(50)
    ]
    _wait_all(tasks, timeout=20)

    assert all(task.state == BackgroundTask.COMPLETED for task in tasks)
    assert sorted(results) == list(range(50))


def test_pool_workers_are_reused_across_sequential_tasks():
    """顺序提交多个任务：线程复用，不会每次新建。"""
    loop = EventLoop()
    first = run_in_background(fn=lambda: threading.current_thread().name, event_loop=loop)
    assert first.wait(5)
    name = first.result
    base = threading.active_count()

    for _ in range(20):
        task = run_in_background(fn=lambda: threading.current_thread().name, event_loop=loop)
        assert task.wait(5)
        assert task.result == name, "顺序任务应复用同一个池线程"
    assert threading.active_count() <= base


def test_cancel_while_queued_skips_callback():
    """排队中被取消：仍会拿到线程执行，但不触发 on_complete、状态为 CANCELLED。"""
    loop = EventLoop()
    release = threading.Event()
    results = []

    blockers = [
        run_in_background(fn=release.wait, event_loop=loop) for _ in range(_thread_pool_size())
    ]
    queued = run_in_background(
        fn=lambda: "should be skipped",
        on_complete=results.append,
        event_loop=loop,
    )
    queued.cancel()
    release.set()
    _wait_all(blockers + [queued], timeout=20)

    assert queued.state == BackgroundTask.CANCELLED
    loop.process_events()
    assert results == []


def test_wait_returns_false_on_timeout():
    loop = EventLoop()
    release = threading.Event()
    task = run_in_background(fn=release.wait, event_loop=loop)
    try:
        assert task.wait(0.05) is False
        assert task.is_done is False
    finally:
        release.set()
        assert task.wait(5)


def test_wait_returns_true_when_already_done():
    loop = EventLoop()
    task = run_in_background(fn=lambda: 1, event_loop=loop)
    assert task.wait(5)
    assert task.wait(0.01) is True
    assert task.result == 1


def test_shutdown_pool_recreates_on_demand():
    """关闭线程池后再次提交仍可用（惰性重建）。"""
    shutdown_thread_pool(wait=True)
    loop = EventLoop()
    task = run_in_background(fn=lambda: 7, event_loop=loop)
    assert task.wait(5)
    assert task.result == 7


def test_daemon_false_still_uses_dedicated_thread():
    """daemon=False 必须走专属非守护线程（池 worker 都是守护线程）。"""
    loop = EventLoop()
    release = threading.Event()
    task = run_in_background(fn=release.wait, daemon=False, event_loop=loop)
    try:
        assert task._thread is not None
        assert task._thread.daemon is False
    finally:
        task.cancel()
        release.set()
        assert task.wait(5)


def test_pool_size_override_env(monkeypatch):
    monkeypatch.setenv("LYNCUI_BACKGROUND_THREADS", "12")
    assert _thread_pool_size() == 12

    monkeypatch.setenv("LYNCUI_BACKGROUND_THREADS", "0")
    assert _thread_pool_size() >= 4, "非法值回落默认"

    monkeypatch.setenv("LYNCUI_BACKGROUND_THREADS", "abc")
    assert _thread_pool_size() >= 4
