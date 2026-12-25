"""测试 run_in_background 和 BackgroundTask

线程同步不使用 ``time.sleep``：完成用 ``Thread.join``，取消/阻塞用
``threading.Event``，避免固定等待时间造成的慢测与随机失败。
"""

import threading

import pytest

from lyncui.core import EventLoop, TaskPriority, set_active_window
from lyncui.core.background import BackgroundTask, run_in_background


def _join(task: BackgroundTask, timeout: float = 2.0) -> None:
    """等待任务进入终态（替代 time.sleep）。

    默认 ``daemon=True`` 的任务跑在共享线程池上，没有专属 ``_thread``，
    因此统一用公开的 ``task.wait()``；专属线程任务额外 join 线程确保已退出。
    """
    assert task.wait(timeout), f"background task did not finish in time: state={task.state}"
    thread = task._thread
    if thread is not None:
        thread.join(timeout)
        assert not thread.is_alive(), "background thread did not finish in time"


def _join_all(*tasks: BackgroundTask, timeout: float = 2.0) -> None:
    for task in tasks:
        _join(task, timeout)


def test_basic_success():
    """基本成功场景：后台执行，结果回主线程"""
    loop = EventLoop()
    results = []

    task = run_in_background(
        fn=lambda: 42,
        on_complete=lambda r: results.append(r),
        event_loop=loop,
    )

    _join(task)

    assert task.state == BackgroundTask.COMPLETED
    assert task.result == 42

    loop.process_events()
    assert results == [42]


def test_error_handling():
    """错误处理：后台函数抛异常，on_error 在主线程执行"""
    loop = EventLoop()
    errors = []

    def bad_fn():
        raise ValueError("something went wrong")

    task = run_in_background(
        fn=bad_fn,
        on_error=lambda e: errors.append(str(e)),
        event_loop=loop,
    )

    _join(task)

    assert task.state == BackgroundTask.FAILED
    assert isinstance(task.error, ValueError)

    loop.process_events()
    assert errors == ["something went wrong"]


def test_cancel_task():
    """取消任务：cancel 后 on_complete 不被调用"""
    loop = EventLoop()
    results = []
    started = threading.Event()
    release = threading.Event()

    def slow_fn():
        started.set()
        release.wait(5)
        return "should not reach"

    task = run_in_background(
        fn=slow_fn,
        on_complete=lambda r: results.append(r),
        event_loop=loop,
    )

    assert started.wait(2)
    assert task.state == BackgroundTask.RUNNING

    task.cancel()
    release.set()
    _join(task)

    assert task.is_cancelled()
    assert task.state == BackgroundTask.CANCELLED

    loop.process_events()
    assert results == []


def test_cooperative_cancel():
    """协作式取消：后台函数检查 is_cancelled() 主动退出"""
    loop = EventLoop()
    results = []
    started = threading.Event()

    def cooperative_fn(task):
        started.set()
        # 等待取消信号（等价于协作式轮询 is_cancelled）
        task._cancel_event.wait(5)
        return None

    task = run_in_background(
        fn=lambda t: cooperative_fn(t),
        on_complete=lambda r: results.append(r),
        event_loop=loop,
        pass_task=True,
    )

    assert started.wait(2)
    task.cancel()
    _join(task)

    assert task.state == BackgroundTask.CANCELLED

    loop.process_events()
    assert results == []


def test_pass_task():
    """pass_task=True：后台函数接收 BackgroundTask 参数"""
    loop = EventLoop()
    results = []

    def fn_with_task(task):
        assert isinstance(task, BackgroundTask)
        assert not task.is_cancelled()
        return "ok"

    task = run_in_background(
        fn=fn_with_task,
        on_complete=lambda r: results.append(r),
        event_loop=loop,
        pass_task=True,
    )

    _join(task)

    assert task.state == BackgroundTask.COMPLETED
    loop.process_events()
    assert results == ["ok"]


def test_no_callbacks():
    """无回调：fn 执行完毕，不报错"""
    loop = EventLoop()
    task = run_in_background(fn=lambda: "hello", event_loop=loop)

    _join(task)

    assert task.state == BackgroundTask.COMPLETED
    assert task.result == "hello"


def test_no_on_error():
    """无 on_error：异常被记录但不崩溃"""
    loop = EventLoop()

    def bad_fn():
        raise RuntimeError("boom")

    task = run_in_background(fn=bad_fn, event_loop=loop)

    _join(task)

    assert task.state == BackgroundTask.FAILED
    assert isinstance(task.error, RuntimeError)


def test_result_access_before_complete():
    """未完成时访问 result 应抛异常"""
    loop = EventLoop()
    blocker = threading.Event()
    task = run_in_background(fn=blocker.wait, event_loop=loop)

    try:
        _ = task.result
        assert False, "Should have raised RuntimeError"
    except RuntimeError as e:
        assert "not COMPLETED" in str(e)

    task.cancel()
    blocker.set()
    _join(task)


def test_is_done():
    """is_done 属性：完成后为 True"""
    loop = EventLoop()
    task = run_in_background(fn=lambda: 1, event_loop=loop)
    task2 = run_in_background(fn=lambda: 1 / 0, event_loop=loop)
    _join_all(task, task2)

    assert task.is_done is True
    assert task.state == BackgroundTask.COMPLETED
    assert task2.is_done is True
    assert task2.state == BackgroundTask.FAILED


def test_priority():
    """优先级：回调通过 event_loop 的优先级投递"""
    loop = EventLoop()
    order = []

    low = run_in_background(
        fn=lambda: "low",
        on_complete=lambda r: order.append("low"),
        event_loop=loop,
        priority=TaskPriority.LOW,
    )
    high = run_in_background(
        fn=lambda: "high",
        on_complete=lambda r: order.append("high"),
        event_loop=loop,
        priority=TaskPriority.HIGH,
    )
    _join_all(low, high)

    loop.process_events()

    assert order == ["high", "low"]


def test_custom_event_loop():
    """自定义事件循环：多线程场景"""
    loop_a = EventLoop()
    loop_b = EventLoop()
    results_a = []
    results_b = []

    task_a = run_in_background(
        fn=lambda: "A",
        on_complete=lambda r: results_a.append(r),
        event_loop=loop_a,
    )
    task_b = run_in_background(
        fn=lambda: "B",
        on_complete=lambda r: results_b.append(r),
        event_loop=loop_b,
    )
    _join_all(task_a, task_b)

    loop_a.process_events()
    assert results_a == ["A"]
    assert results_b == []

    loop_b.process_events()
    assert results_b == ["B"]


def test_daemon_thread():
    """daemon=True 走共享线程池（无专属线程）；daemon=False 用专属非守护线程。"""
    loop = EventLoop()
    blocker = threading.Event()
    blocker2 = threading.Event()
    task = run_in_background(fn=blocker.wait, event_loop=loop)
    assert task._thread is None, "默认任务在线程池上运行，不应占用专属线程"

    task2 = run_in_background(fn=blocker2.wait, daemon=False, event_loop=loop)
    assert task2._thread is not None
    assert task2._thread.daemon is False

    task.cancel()
    task2.cancel()
    blocker.set()
    blocker2.set()
    _join_all(task, task2)


# ==================== BackgroundTask 状态机边界测试 ====================


def test_pending_initial_state():
    """PENDING 初始状态"""
    task = BackgroundTask()
    assert task.state == BackgroundTask.PENDING
    assert task.is_done is False
    assert task._thread is None
    assert task._cancel_event.is_set() is False


def test_cancel_pending_task():
    """PENDING 状态下 cancel() 直接跳到 CANCELLED"""
    task = BackgroundTask()
    task.cancel()
    assert task.state == BackgroundTask.CANCELLED
    assert task.is_done is True


def test_cancel_idempotent_on_completed():
    """已 COMPLETED 的任务 cancel 无副作用"""
    loop = EventLoop()
    task = run_in_background(fn=lambda: 42, event_loop=loop)
    _join(task)
    assert task.state == BackgroundTask.COMPLETED
    task.cancel()
    assert task.state == BackgroundTask.COMPLETED


def test_cancel_idempotent_on_failed():
    """已 FAILED 的任务 cancel 无副作用"""
    loop = EventLoop()
    task = run_in_background(fn=lambda: 1 / 0, event_loop=loop)
    _join(task)
    assert task.state == BackgroundTask.FAILED
    task.cancel()
    assert task.state == BackgroundTask.FAILED


def test_cancel_idempotent_on_cancelled():
    """已 CANCELLED 的任务 cancel 无副作用"""
    loop = EventLoop()
    started = threading.Event()

    def wait_cancel(task):
        started.set()
        task._cancel_event.wait(5)

    task = run_in_background(
        fn=lambda t: wait_cancel(t),
        event_loop=loop,
        pass_task=True,
    )

    assert started.wait(2)
    assert task.state == BackgroundTask.RUNNING
    task.cancel()
    _join(task)
    assert task.state == BackgroundTask.CANCELLED
    task.cancel()
    assert task.state == BackgroundTask.CANCELLED


def test_error_property_before_failure():
    """未失败时 task.error 返回 None"""
    loop = EventLoop()
    blocker = threading.Event()
    task = run_in_background(fn=blocker.wait, event_loop=loop)
    assert task.error is None
    task.cancel()
    blocker.set()
    _join(task)


def test_exception_then_cancelled_race():
    """后台函数中途检查 is_cancelled 并抛异常 — 应标记为 CANCELLED"""
    loop = EventLoop()
    results = []

    def race_fn(task):
        task._cancel_event.set()
        raise ValueError("should be swallowed")

    task = run_in_background(
        fn=lambda t: race_fn(t),
        on_complete=lambda r: results.append(r),
        event_loop=loop,
        pass_task=True,
    )

    _join(task)
    assert task.state == BackgroundTask.CANCELLED
    loop.process_events()
    assert results == []


def test_on_complete_callback_throws():
    """on_complete 回调抛异常不崩溃"""
    loop = EventLoop()

    def bad_callback(result):
        raise RuntimeError("callback boom")

    task = run_in_background(
        fn=lambda: 42,
        on_complete=bad_callback,
        event_loop=loop,
    )

    _join(task)
    assert task.state == BackgroundTask.COMPLETED
    assert task.result == 42

    loop.process_events()


def test_on_error_callback_throws():
    """on_error 回调抛异常不崩溃"""
    loop = EventLoop()

    def bad_error_callback(err):
        raise RuntimeError("error callback boom")

    task = run_in_background(
        fn=lambda: 1 / 0,
        on_error=bad_error_callback,
        event_loop=loop,
    )

    _join(task)
    assert task.state == BackgroundTask.FAILED

    loop.process_events()


def test_no_event_loop_raises():
    """无 event_loop 且无当前 Window 时应 raise RuntimeError，而非静默兜底创建空 EventLoop。

    旧实现会新建一个没有平台消息泵的 EventLoop，导致 on_complete/on_error
    回调被 post_event 到一个永远不会被 process 的队列，静默丢失。
    现在改为显式报错，把隐性约束变显性。
    """
    with pytest.raises(RuntimeError, match="no event_loop available"):
        run_in_background(fn=lambda: "fallback")


def test_default_event_loop_uses_active_window():
    """单窗口兼容路径：无 App 时默认使用 active Window 的 event_loop。"""
    loop = EventLoop()
    results = []

    class FakeWindow:
        event_loop = loop

    set_active_window(FakeWindow())
    try:
        task = run_in_background(
            fn=lambda: "ok",
            on_complete=lambda r: results.append(r),
        )
    finally:
        set_active_window(None)

    _join(task)
    assert task.state == BackgroundTask.COMPLETED

    loop.process_events()
    assert results == ["ok"]


def test_pass_task_with_exception():
    """pass_task=True 且后台函数抛异常"""
    loop = EventLoop()
    errors = []

    def bad_with_task(task):
        assert isinstance(task, BackgroundTask)
        raise ValueError("task error")

    task = run_in_background(
        fn=lambda t: bad_with_task(t),
        on_error=lambda e: errors.append(str(e)),
        event_loop=loop,
        pass_task=True,
    )

    _join(task)
    assert task.state == BackgroundTask.FAILED
    assert isinstance(task.error, ValueError)

    loop.process_events()
    assert errors == ["task error"]


def test_thread_attribute_only_for_dedicated_thread():
    """``_thread`` 仅专属线程任务有值；线程池任务用 ``wait()`` 等待。"""
    loop = EventLoop()
    pooled = run_in_background(fn=lambda: 42, event_loop=loop)
    assert pooled._thread is None
    _join(pooled)

    blocker = threading.Event()
    dedicated = run_in_background(fn=blocker.wait, daemon=False, event_loop=loop)
    assert isinstance(dedicated._thread, threading.Thread)
    dedicated.cancel()
    blocker.set()
    _join(dedicated)
