"""``run_in_background(executor="process")`` 的契约测试。

与 ``test_background.py`` 对照：同一个入口、同一套参数、同一个
``BackgroundTask`` 句柄与状态机——只是执行载体换成子进程，从而绕开 GIL。

Windows 上 ``multiprocessing`` 使用 ``spawn``：子进程会重新导入本模块，
因此可被提交的函数全部定义在 ``background_process_helpers``（模块级）。

注意：``multiprocessing`` 依赖命名管道，在部分受限环境下不可用
（``PermissionError: [WinError 5]``）。本文件的用例统一通过 ``_spawn_available``
跳过，保证受限环境仍能跑完整测试集。
"""

import functools
import threading
import time

import pytest

from lyncui.core import EventLoop
from lyncui.core.background import BackgroundTask, ProcessTaskHandle, run_in_background

from . import background_process_helpers as helpers


def _spawn_available() -> bool:
    """探测当前环境能否创建 multiprocessing 管道（受限沙箱会拒绝）。"""
    try:
        ctx = __import__("multiprocessing").get_context()
        receiver, sender = ctx.Pipe(duplex=False)
        sender.close()
        receiver.close()
        return True
    except Exception:
        return False


requires_spawn = pytest.mark.skipif(
    not _spawn_available(), reason="multiprocessing pipes unavailable in this environment"
)


def _wait_done(task: BackgroundTask, timeout: float = 60.0) -> None:
    """等待任务进入终态（公共 ``wait()``；进程任务另有监控线程不计入）。"""
    assert task.wait(timeout), f"task did not finish in time: state={task.state}"


def _drain_until(loop: EventLoop, predicate, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        loop.process_events()
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("expected callback was not delivered to the event loop")


def _wait_running(task: BackgroundTask, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while task.state != BackgroundTask.RUNNING and time.monotonic() < deadline:
        time.sleep(0.01)


# ==================== 成功路径 ====================


@requires_spawn
def test_process_success():
    loop = EventLoop()
    results = []

    task = run_in_background(
        fn=helpers.square_sum,
        on_complete=results.append,
        event_loop=loop,
        executor="process",
    )
    _wait_done(task)

    assert task.executor == "process"
    assert task.state == BackgroundTask.COMPLETED
    assert task.result == sum(i * i for i in range(10))

    _drain_until(loop, lambda: results)
    assert results == [task.result]


@requires_spawn
def test_process_returns_container():
    """可 pickle 的容器结果照常回传。"""
    loop = EventLoop()
    task = run_in_background(fn=helpers.echo_default, event_loop=loop, executor="process")
    _wait_done(task)

    assert task.state == BackgroundTask.COMPLETED
    assert task.result == {"answer": 42, "items": [1, 2, 3], "nested": {"ok": True}}


@requires_spawn
def test_process_accepts_partial():
    """functools.partial 可 pickle，是 process 模式传参的标准做法。"""
    loop = EventLoop()
    results = []
    task = run_in_background(
        fn=functools.partial(helpers.square_sum, 20),
        on_complete=results.append,
        event_loop=loop,
        executor="process",
    )
    _wait_done(task)

    assert task.state == BackgroundTask.COMPLETED
    assert task.result == sum(i * i for i in range(20))
    _drain_until(loop, lambda: results)


# ==================== 错误路径 ====================


@requires_spawn
def test_process_error_propagates_type():
    """子进程异常对象跨进程回传，类型与消息保留。"""
    loop = EventLoop()
    errors = []

    task = run_in_background(
        fn=helpers.raise_value_error,
        on_error=errors.append,
        event_loop=loop,
        executor="process",
    )
    _wait_done(task)

    assert task.state == BackgroundTask.FAILED
    assert isinstance(task.error, ValueError)
    assert str(task.error) == "boom from child"

    _drain_until(loop, lambda: errors)
    assert isinstance(errors[0], ValueError)


@requires_spawn
def test_process_unpicklable_result_becomes_error():
    """结果不可 pickle 时降级为 FAILED + 可读错误，而不是父进程卡死。"""
    loop = EventLoop()
    task = run_in_background(fn=helpers.return_unpicklable, event_loop=loop, executor="process")
    _wait_done(task)

    assert task.state == BackgroundTask.FAILED
    assert "not picklable" in str(task.error)


@requires_spawn
def test_process_no_on_error_does_not_crash():
    """无 on_error 时只记录日志（与线程执行器一致）。"""
    loop = EventLoop()
    task = run_in_background(fn=helpers.raise_value_error, event_loop=loop, executor="process")
    _wait_done(task)

    assert task.state == BackgroundTask.FAILED
    loop.process_events()


# ==================== 取消 / 终止 / 超时 ====================


@requires_spawn
def test_process_cooperative_cancel():
    loop = EventLoop()
    results = []

    task = run_in_background(
        fn=helpers.cooperative_count,
        on_complete=results.append,
        event_loop=loop,
        executor="process",
        pass_task=True,
    )
    _wait_running(task)
    task.cancel()
    _wait_done(task)

    assert task.state == BackgroundTask.CANCELLED
    loop.process_events()
    assert results == []


@requires_spawn
def test_process_handle_exposes_is_cancelled():
    """pass_task=True 时子进程收到精简句柄，能正常读完整个任务。"""
    loop = EventLoop()
    received = []

    task = run_in_background(
        fn=helpers.cooperative_count,
        on_complete=received.append,
        event_loop=loop,
        executor="process",
        pass_task=True,
    )
    _wait_done(task)

    assert task.state == BackgroundTask.COMPLETED
    assert task.result == "done"
    _drain_until(loop, lambda: received)
    assert received == ["done"]
    # 父进程句柄仍是对外统一的 BackgroundTask
    assert isinstance(task, BackgroundTask)


def test_process_task_handle_is_minimal():
    """ProcessTaskHandle 只暴露跨进程能力（is_cancelled），不伪装成 BackgroundTask。"""
    fake_event = threading.Event()
    handle = ProcessTaskHandle(fake_event)

    assert handle.is_cancelled() is False
    fake_event.set()
    assert handle.is_cancelled() is True
    assert not hasattr(handle, "result")
    assert not hasattr(handle, "terminate")


@requires_spawn
def test_process_terminate():
    loop = EventLoop()
    results = []

    task = run_in_background(
        fn=helpers.busy_forever,
        on_complete=results.append,
        event_loop=loop,
        executor="process",
    )
    _wait_running(task)
    task.terminate()
    _wait_done(task)

    assert task.state == BackgroundTask.CANCELLED
    loop.process_events()
    assert results == []


@requires_spawn
def test_process_timeout():
    loop = EventLoop()
    errors = []

    task = run_in_background(
        fn=helpers.busy_forever,
        on_error=errors.append,
        event_loop=loop,
        executor="process",
        timeout=0.2,
    )
    _wait_done(task)

    assert task.state == BackgroundTask.FAILED
    assert isinstance(task.error, TimeoutError)
    _drain_until(loop, lambda: errors)
    assert isinstance(errors[0], TimeoutError)


def test_thread_executor_rejects_timeout():
    """timeout 只对进程有效：线程无法被中断，直接报错而不是静默忽略。"""
    with pytest.raises(ValueError, match="timeout only applies"):
        run_in_background(fn=lambda: None, event_loop=EventLoop(), timeout=1.0)


def test_terminate_is_cooperative_for_thread():
    """线程模式 terminate() 退化为协作式取消（不试图强杀线程）。"""
    loop = EventLoop()
    release = threading.Event()
    task = run_in_background(fn=release.wait, event_loop=loop)

    task.terminate()
    assert task.is_cancelled()

    release.set()
    assert task.wait(5)
    assert task.state == BackgroundTask.CANCELLED


# ==================== 参数校验 / API 一致性 ====================


def test_invalid_executor_rejected():
    with pytest.raises(ValueError, match="executor must be one of"):
        run_in_background(fn=lambda: None, event_loop=EventLoop(), executor="greenlet")


@requires_spawn
def test_executor_accepts_case_and_whitespace():
    loop = EventLoop()
    task = run_in_background(fn=helpers.square_sum, event_loop=loop, executor="  Process ")
    _wait_done(task)

    assert task.executor == "process"
    assert task.state == BackgroundTask.COMPLETED


def test_default_executor_is_thread():
    loop = EventLoop()
    task = run_in_background(fn=lambda: 1, event_loop=loop)

    assert task.executor == "thread"
    assert task.wait(5)


def test_process_rejects_lambda_before_spawning():
    """lambda / 闭包无法跨进程：提交期即报错，给出可操作提示。"""
    with pytest.raises(TypeError, match="picklable"):
        run_in_background(fn=lambda: 1, event_loop=EventLoop(), executor="process")


def test_process_requires_event_loop():
    with pytest.raises(RuntimeError, match="no event_loop available"):
        run_in_background(fn=helpers.square_sum, executor="process")


def test_pending_cancel_matches_thread_semantics():
    """PENDING 状态取消：句柄直接 CANCELLED（两种载体一致）。"""
    task = BackgroundTask()
    task.cancel()

    assert task.state == BackgroundTask.CANCELLED
    assert task.is_done is True


@requires_spawn
def test_process_task_repr_mentions_executor():
    loop = EventLoop()
    task = run_in_background(fn=helpers.square_sum, event_loop=loop, executor="process")

    assert "executor=process" in repr(task)
    _wait_done(task)
