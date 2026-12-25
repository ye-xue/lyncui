"""后台任务：线程执行器与进程执行器（同一套对外 API）。

``run_in_background()`` 是 LyncUI 的后台任务入口。它有两种执行载体，由
``executor`` 参数选择，**其余参数、返回句柄、回调时序、状态机完全一致**：

- ``executor="thread"``（默认）：后台线程执行，结果经事件循环回到主线程。
  适合 I/O 等待（网络 / 文件 / sleep）。**CPU 密集型计算不要用线程**：
  纯 Python 计算线程会争抢 GIL，把 UI 线程的帧间隔从 16.6ms 拖到 100ms+。
- ``executor="process"``：子进程执行，彻底绕开 GIL。进程启动有固定开销
  （Windows spawn 约 0.1~0.2s，含解释器启动），适合秒级以上的计算任务。

选择依据（实测数据见 ``docs/GUIDE_implementation_patterns.md``）：

| 任务特征 | 用哪种 |
|:---|:---|
| ``time.sleep`` / 网络 / 磁盘等 I/O 等待 | ``thread`` |
| numpy / 正则 / json 等已释放 GIL 的 C 调用 | ``thread``（大型单次调用除外，见下） |
| 纯 Python 循环、大量对象创建 | ``process`` |
| 单次长时间持有 GIL 的 C 调用（如 ``re.findall`` 扫数十 MB） | ``process`` |

两种载体对外行为一致的部分：

- 状态流转 ``PENDING → RUNNING → COMPLETED / CANCELLED / FAILED``；
- ``on_complete`` / ``on_error`` 在主线程执行，接收**值**而非事件；
- ``pass_task=True`` 时 fn 收到带 ``is_cancelled()`` 的句柄；
- ``task.cancel()`` 是**协作式**取消（不强制中断执行体）；
- ``task.result`` / ``task.error`` / ``task.is_done`` 语义相同。

process 模式独有：

- ``task.terminate()``：强制终止子进程（线程模式退化为协作式 ``cancel()``，
  Python 无法安全中断线程）；
- ``timeout`` 参数：超时后自动终止子进程并走 ``on_error(TimeoutError)``。

process 模式的**硬性约束**（Windows 上 ``spawn`` 语义决定，无法绕过）：

1. ``fn`` 必须可 pickle —— 模块级函数、``functools.partial``、可 pickle 的
   实例方法。**lambda / 闭包 / 局部函数不可用**（提交时即报 ``TypeError``）。
2. 子进程会**重新导入** ``__main__`` 模块。因此会被执行的顶层代码必须放在
   ``if __name__ == "__main__":`` 之内，否则子进程会重复建窗口 / 起事件循环。
3. ``pass_task=True`` 时 fn 收到的是精简句柄 ``ProcessTaskHandle``
   （只有 ``is_cancelled()``），不是父进程里的 ``BackgroundTask`` 实例。
4. 冻结应用（PyInstaller 等）需在入口调用 ``multiprocessing.freeze_support()``。
"""

import multiprocessing
import os
import pickle
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Optional, Tuple, TypeVar

from .event_loop import EventLoop, TaskPriority
from .logger import logger

T = TypeVar("T")

#: 执行载体
THREAD = "thread"
PROCESS = "process"
_EXECUTORS = (THREAD, PROCESS)

#: 子进程 → 父进程的结果标签
_OUTCOME_OK = "ok"
_OUTCOME_ERROR = "error"
_OUTCOME_CANCELLED = "cancelled"

#: 监控线程轮询子进程管道的间隔（秒）；决定任务完成的感知延迟上限
_POLL_INTERVAL_S = 0.02

#: 结果到达后等待子进程自行退出的宽限期（秒），超时则 terminate
_EXIT_GRACE_S = 2.0


class ProcessTaskHandle:
    """子进程内收到的任务句柄（``pass_task=True`` + ``executor="process"``）。

    只暴露跨进程有意义的能力：``is_cancelled()``。父进程的
    ``BackgroundTask`` 持有 threading 原语，无法序列化给子进程，故以本类
    替代；两者在 fn 内的用法一致（都只读取消标志）。
    """

    __slots__ = ("_event",)

    def __init__(self, event: Any):
        self._event = event

    def is_cancelled(self) -> bool:
        """父进程是否已请求取消（跨进程共享事件）。"""
        return bool(self._event.is_set())


# ==================== 子进程入口（必须模块级，spawn 需要按名导入） ====================


def _dump_outcome(outcome: str, payload: Any) -> Tuple[Optional[bytes], Optional[Exception]]:
    """序列化结果；失败时返回 ``(None, 原因)`` 而不是抛出。"""
    try:
        return pickle.dumps((outcome, payload), protocol=pickle.HIGHEST_PROTOCOL), None
    except Exception as exc:  # 结果对象不可 pickle（含自定义异常）
        return None, exc


def _process_entry(conn: Any, cancel_event: Any, fn: Callable, pass_task: bool) -> None:
    """子进程入口：执行 fn，把 ``(outcome, payload)`` 序列化后写回管道。

    任何异常（含结果序列化失败）都必须带回父进程，否则父进程只能看到
    "子进程无结果退出"，定位成本极高。
    """
    outcome = _OUTCOME_ERROR
    payload: Any = None
    try:
        payload = fn(ProcessTaskHandle(cancel_event)) if pass_task else fn()
        outcome = _OUTCOME_CANCELLED if cancel_event.is_set() else _OUTCOME_OK
    except BaseException as exc:  # noqa: BLE001 - 子进程边界：任何异常都要回传
        outcome, payload = _OUTCOME_ERROR, exc

    blob, dump_error = _dump_outcome(outcome, payload)
    if blob is None:
        kind = "result" if outcome != _OUTCOME_ERROR else "exception"
        blob, _ = _dump_outcome(
            _OUTCOME_ERROR,
            RuntimeError(f"background process task {kind} is not picklable: {dump_error}"),
        )
    try:
        if blob is not None:
            conn.send_bytes(blob)
    except Exception:  # pragma: no cover - 父进程已关闭管道（取消/退出）
        logger.debug("[BACKGROUND] failed to send result to parent", exc_info=True)
    finally:
        try:
            conn.close()
        except Exception:  # pragma: no cover
            pass


# ==================== 任务句柄 ====================


class BackgroundTask:
    """
    后台任务句柄

    由 run_in_background() 返回，可用于取消任务或查询状态。

    状态流转：
        PENDING → RUNNING → COMPLETED
                 └──→ CANCELLED
                 └──→ FAILED
    """

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"

    def __init__(self):
        self._state = self.PENDING
        self._result: Any = None
        self._error: Optional[BaseException] = None
        self._thread: Optional[threading.Thread] = None
        self._cancel_event = threading.Event()
        # 完成信号：wait() / 测试用它替代 _thread.join（线程池任务的 _thread 为 None）
        self._done_event = threading.Event()
        # process 模式：子进程与跨进程取消标志；thread 模式保持 None
        self._process: Any = None
        self._process_cancel_event: Any = None
        self._executor = THREAD

    @property
    def state(self) -> str:
        return self._state

    @property
    def result(self) -> Any:
        if self._state != self.COMPLETED:
            raise RuntimeError(f"Task is {self._state}, not COMPLETED")
        return self._result

    @property
    def error(self) -> Optional[BaseException]:
        return self._error

    @property
    def is_done(self) -> bool:
        return self._state in (self.COMPLETED, self.CANCELLED, self.FAILED)

    @property
    def executor(self) -> str:
        """执行载体：``"thread"`` 或 ``"process"``。"""
        return self._executor

    def wait(self, timeout: Optional[float] = None) -> bool:
        """阻塞直到任务进入终态（或超时），返回是否已完成。

        线程池任务没有专属线程句柄，等待应统一用本方法而不是内部字段。
        """
        if self.is_done:
            return True
        return self._done_event.wait(timeout)

    def cancel(self):
        """
        请求取消任务（协作式，两种载体语义一致）

        注意：这不会强制中断执行体（Python 没有安全的线程/进程中断机制），
        而是设置取消标志。被取消的函数可以通过 is_cancelled() 检查
        并主动退出。如果后台函数不检查取消标志，它仍会执行完毕，
        但 on_complete 不会被调用。

        process 模式下若子进程不检查标志，可用 ``terminate()`` 强制结束。
        """
        if self._state in (self.PENDING, self.RUNNING):
            self._cancel_event.set()
            # 跨进程：把取消意图同步给子进程（ProcessTaskHandle.is_cancelled）
            process_event = self._process_cancel_event
            if process_event is not None:
                try:
                    process_event.set()
                except Exception:  # pragma: no cover - 子进程已退出时管道失效
                    logger.debug("[BACKGROUND] failed to signal process cancel", exc_info=True)
            if self._state == self.PENDING:
                self._set_state(self.CANCELLED)
            logger.debug("[BACKGROUND] Cancel requested for task")

    def terminate(self) -> None:
        """终止任务。

        process 模式强制杀死子进程；thread 模式退化为协作式 ``cancel()``
        （Python 无法安全中断线程，不做伪强杀）。
        """
        self.cancel()
        process = self._process
        if process is not None and process.is_alive():
            process.terminate()
            logger.debug("[BACKGROUND] Process terminated on request")

    def is_cancelled(self) -> bool:
        """
        后台函数可以调用此方法检查是否被取消

        用法：
            def long_task(task):
                for item in large_list:
                    if task.is_cancelled():
                        return None
                    process(item)
                return result

            task = run_in_background(lambda t: long_task(t), pass_task=True)
        """
        return self._cancel_event.is_set()

    def _set_state(self, state: str) -> None:
        """写入终态并唤醒 ``wait()``（终态不可逆，调用方保证只写一次）。"""
        self._state = state
        if state in (self.COMPLETED, self.CANCELLED, self.FAILED):
            self._done_event.set()

    def __repr__(self) -> str:  # pragma: no cover - 便于日志排查
        return f"<BackgroundTask executor={self._executor} state={self._state}>"


def _normalize_executor(value: Any) -> str:
    """校验并归一化执行载体（大小写 / 空白容错）。"""
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in _EXECUTORS:
            return normalized
    expected = ", ".join(repr(item) for item in _EXECUTORS)
    raise ValueError(f"executor must be one of {{{expected}}}, got {value!r}")


def _resolve_event_loop(event_loop: Optional[EventLoop]) -> EventLoop:
    """定位回调所在的事件循环（多窗口优先 App，回退活动窗口）。"""
    loop = event_loop
    if loop is None:
        # 多窗口架构：优先使用当前 App 的共享 EventLoop；
        # 兼容尚未创建 App 的单窗口预运行阶段，回退到活动窗口的 loop。
        from .app_context import get_active_window, get_current_app

        app = get_current_app()
        if app is not None:
            loop = getattr(app, "event_loop", None)
        if loop is None:
            window = get_active_window()
            if window is not None:
                loop = getattr(window, "event_loop", None)
    if loop is None:
        raise RuntimeError(
            "no event_loop available; pass event_loop= explicitly "
            "or create an App/Window first (their event_loop is used by default)"
        )
    return loop


def _ensure_picklable(fn: Callable) -> None:
    """提交前校验 fn 可被子进程导入（spawn 语义），失败时给出可操作的提示。"""
    try:
        pickle.dumps(fn, protocol=pickle.HIGHEST_PROTOCOL)
    except Exception as exc:
        raise TypeError(
            "executor='process' requires a picklable fn (module-level function, "
            "functools.partial, or a picklable bound method); lambdas, closures and "
            "local functions cannot cross the process boundary. "
            f"Got {getattr(fn, '__qualname__', fn)!r}: {exc}"
        ) from exc


# ==================== 线程执行器 ====================


def _run_thread_task(
    task: BackgroundTask,
    fn: Callable,
    on_complete: Optional[Callable[[Any], None]],
    on_error: Optional[Callable[[BaseException], None]],
    loop: EventLoop,
    priority: TaskPriority,
    pass_task: bool,
) -> None:
    """执行线程任务体（线程池 worker 与专属线程共用同一份实现）。"""
    task._state = BackgroundTask.RUNNING
    try:
        if pass_task:
            result = fn(task)
        else:
            result = fn()

        if task.is_cancelled():
            task._set_state(BackgroundTask.CANCELLED)
            logger.debug("[BACKGROUND] Task cancelled, skipping on_complete")
            return

        task._result = result
        # 先投递回调再进终态：``wait()`` 返回时回调必已入队，
        # 调用方随后 process_events() 一定能看到它（顺序可预期）。
        if on_complete:
            loop.post_event(lambda r=result: on_complete(r), priority)
        task._set_state(BackgroundTask.COMPLETED)

    except Exception as exc:
        task._error = exc

        if task.is_cancelled():
            task._set_state(BackgroundTask.CANCELLED)
            return

        logger.error("[BACKGROUND] Task failed: %s", exc)
        if on_error:
            loop.post_event(lambda e=exc: on_error(e), priority)
        else:
            loop.post_event(
                lambda e=exc: logger.error("[BACKGROUND] Unhandled error in background task: %s", e),
                priority,
            )
        task._set_state(BackgroundTask.FAILED)


def _start_thread_task(
    task: BackgroundTask,
    fn: Callable,
    on_complete: Optional[Callable[[Any], None]],
    on_error: Optional[Callable[[BaseException], None]],
    loop: EventLoop,
    priority: TaskPriority,
    pass_task: bool,
    daemon: bool,
) -> None:
    """启动线程任务。

    - ``daemon=True``（默认）走**共享有界线程池**：线程数不随任务数增长，
      避免"每次调用起一个 OS 线程"（历史上 200 个任务 = 200 个线程）。
    - ``daemon=False`` 用专属线程：线程池的 worker 全部是守护线程，无法满足
      "不阻塞进程退出"的语义，因此这一档必须独立成线程。

    池满时任务在队列中排队（状态保持 ``PENDING``），不会丢任务也不会额外
    起线程。
    """
    args = (task, fn, on_complete, on_error, loop, priority, pass_task)
    if daemon:
        _get_thread_pool().submit(_run_thread_task, *args)
        return

    thread = threading.Thread(target=_run_thread_task, args=args, daemon=False)
    task._thread = thread
    thread.start()


def _thread_pool_size() -> int:
    """线程池容量：等待型任务用不上太多线程，4~8 足够。

    默认 ``min(8, max(4, cpu_count))``；可用环境变量
    ``LYNCUI_BACKGROUND_THREADS`` 覆盖（大量并发 I/O 时可调大）。
    core 层不依赖 ``platform.hints``（依赖方向：core < platform），故直接读
    环境变量；这里只需构造时读一次，无需程序化覆盖。
    """
    raw = os.environ.get("LYNCUI_BACKGROUND_THREADS", "").strip()
    if raw:
        try:
            value = int(raw)
        except ValueError:
            logger.warning(
                "Invalid LYNCUI_BACKGROUND_THREADS=%r (expected int); using default", raw
            )
        else:
            if value > 0:
                return value
            logger.warning("LYNCUI_BACKGROUND_THREADS=%r must be > 0; using default", raw)
    cpu = os.cpu_count() or 4
    return min(8, max(4, cpu))


_thread_pool: Optional[ThreadPoolExecutor] = None
_thread_pool_lock = threading.Lock()


def _get_thread_pool() -> ThreadPoolExecutor:
    """惰性创建进程内共享线程池（守护线程，不阻止解释器退出）。"""
    global _thread_pool
    with _thread_pool_lock:
        if _thread_pool is None:
            _thread_pool = ThreadPoolExecutor(
                max_workers=_thread_pool_size(),
                thread_name_prefix="lyncui-bg",
            )
        return _thread_pool


def shutdown_thread_pool(wait: bool = True) -> None:
    """关闭共享线程池（测试 / 进程退出前调用；之后的提交会重建新池）。

    幂等。``wait=False`` 时已提交的任务会继续跑完，但不阻塞调用方。
    """
    global _thread_pool
    with _thread_pool_lock:
        pool, _thread_pool = _thread_pool, None
    if pool is not None:
        pool.shutdown(wait=wait)


# ==================== 进程执行器 ====================


def _terminate_process(process: Any) -> None:
    """终止子进程并回收（幂等；已退出时不动作）。"""
    try:
        if process.is_alive():
            process.terminate()
        process.join(_EXIT_GRACE_S)
    except Exception:  # pragma: no cover - 进程已被回收
        logger.debug("[BACKGROUND] failed to terminate process", exc_info=True)


def _process_monitor(
    task: BackgroundTask,
    process: Any,
    conn: Any,
    loop: EventLoop,
    on_complete: Optional[Callable[[Any], None]],
    on_error: Optional[Callable[[BaseException], None]],
    priority: TaskPriority,
    timeout: Optional[float],
) -> None:
    """父进程监控线程：等待子进程结果 → 更新状态 → 回调投递到主线程。

    监控线程本身只做阻塞等待与状态写入（不碰 UI），因此保持守护线程属性，
    不会阻止解释器退出。
    """
    deadline = None if not timeout or timeout <= 0 else time.monotonic() + timeout
    blob: Optional[bytes] = None
    timed_out = False

    while True:
        try:
            if conn.poll(_POLL_INTERVAL_S):
                blob = conn.recv_bytes()
                break
        except (EOFError, OSError):
            break  # 子进程已关闭管道但没有结果
        if not process.is_alive():
            break
        if deadline is not None and time.monotonic() >= deadline:
            timed_out = True
            break

    try:
        conn.close()
    except Exception:  # pragma: no cover
        pass

    if timed_out:
        _terminate_process(process)
    else:
        try:
            process.join(_EXIT_GRACE_S)
        except Exception:  # pragma: no cover
            pass
        if process.is_alive():  # pragma: no cover - 结果已到达但子进程卡在退出
            _terminate_process(process)

    # 取消优先：与线程执行器一致——用户已取消时不覆盖 CANCELLED、不回调
    if task.is_cancelled():
        task._set_state(BackgroundTask.CANCELLED)
        logger.debug("[BACKGROUND] Task cancelled, skipping on_complete")
        return

    # 解出结果（超时 / 无结果两条路径都不需要反序列化）
    if timed_out:
        error: BaseException = TimeoutError(f"background process task timed out after {timeout}s")
    elif blob is None:
        error = RuntimeError(
            f"background process task exited without a result (exitcode={getattr(process, 'exitcode', None)})"
        )
    else:
        try:
            outcome, payload = pickle.loads(blob)
        except Exception as exc:  # pragma: no cover - 管道数据损坏
            outcome, payload = _OUTCOME_ERROR, RuntimeError(f"invalid result payload: {exc}")
        if outcome == _OUTCOME_OK:
            task._result = payload
            # 与线程执行器一致：先投递回调再进终态（wait() 返回即可见）
            if on_complete:
                loop.post_event(lambda r=payload: on_complete(r), priority)
            task._set_state(BackgroundTask.COMPLETED)
            return
        if outcome == _OUTCOME_CANCELLED:
            task._set_state(BackgroundTask.CANCELLED)
            return
        error = payload if isinstance(payload, BaseException) else RuntimeError(str(payload))

    task._error = error
    logger.error("[BACKGROUND] Task failed: %s", error)
    if on_error:
        loop.post_event(lambda e=error: on_error(e), priority)
    else:
        loop.post_event(
            lambda e=error: logger.error("[BACKGROUND] Unhandled error in background task: %s", e),
            priority,
        )
    task._set_state(BackgroundTask.FAILED)


def _start_process_task(
    task: BackgroundTask,
    fn: Callable,
    on_complete: Optional[Callable[[Any], None]],
    on_error: Optional[Callable[[BaseException], None]],
    loop: EventLoop,
    priority: TaskPriority,
    pass_task: bool,
    daemon: bool,
    timeout: Optional[float],
) -> None:
    _ensure_picklable(fn)
    ctx = multiprocessing.get_context()
    cancel_event = ctx.Event()
    # duplex=False：父读子写；子进程拿到写端后由 spawn 负责句柄传递
    receiver, sender = ctx.Pipe(duplex=False)
    process = ctx.Process(target=_process_entry, args=(sender, cancel_event, fn, pass_task))
    process.daemon = daemon

    task._process = process
    task._process_cancel_event = cancel_event

    try:
        process.start()
    except Exception:
        for handle in (receiver, sender):
            try:
                handle.close()
            except Exception:  # pragma: no cover
                pass
        # 提交失败：不留半初始化的句柄（调用方拿到的是异常，不是 task）
        task._process = None
        task._process_cancel_event = None
        raise
    finally:
        # 父进程必须关闭写端，否则 EOF 永远不会到达（子进程崩溃时会一直等）
        try:
            sender.close()
        except Exception:  # pragma: no cover
            pass

    task._state = BackgroundTask.RUNNING

    # 进程监控线程独立于共享线程池：它长期阻塞在 conn.poll()，放进池会长期
    # 占住一个 worker，把池容量从线程任务手里扣走。进程任务本身是重量级的
    # （spawn 约 100ms+ 起），一个监控线程的开销相对可忽略。
    monitor = threading.Thread(
        target=_process_monitor,
        args=(task, process, receiver, loop, on_complete, on_error, priority, timeout),
        name="lyncui-bg-process-monitor",
        daemon=True,
    )
    task._thread = monitor
    monitor.start()


# ==================== 公开入口 ====================


def run_in_background(
    fn: Callable[..., T],
    on_complete: Optional[Callable[[T], None]] = None,
    on_error: Optional[Callable[[BaseException], None]] = None,
    event_loop: Optional[EventLoop] = None,
    priority: TaskPriority = TaskPriority.NORMAL,
    pass_task: bool = False,
    daemon: bool = True,
    executor: str = THREAD,
    timeout: Optional[float] = None,
) -> BackgroundTask:
    """
    在后台执行耗时函数，完成后将回调投递到主线程事件循环

    这是 LyncUI 的 "Web Worker"——后台执行耗时操作，结果通过事件循环
    安全地回到主线程更新 UI。

    Args:
        fn: 要在后台执行的函数。如果 pass_task=True，签名为 fn(task)，
            否则签名为 fn() -> result
        on_complete: 成功回调，在主线程执行，接收 fn 的返回值
        on_error: 错误回调，在主线程执行，接收异常对象
        event_loop: 目标事件循环。None 时默认使用当前 Window 的 event_loop
                    （多窗口架构见 core.app_context）。尚未创建 App/Window 时
                    必须显式传入
        priority: 回调在事件循环中的优先级，默认 NORMAL
        pass_task: 是否将任务句柄传递给 fn，用于支持取消检查
        daemon: 执行体是否为守护体（默认 True，主程序退出时自动结束）。
                thread 模式作用于线程；process 模式作用于子进程，
                父进程退出时子进程随之结束
        executor: 执行载体。``"thread"``（默认，I/O 等待）或 ``"process"``
                  （CPU 密集型计算，绕开 GIL）。见模块文档的选型表
        timeout: 秒；仅 ``executor="process"`` 可用。超时后强制终止子进程并
                 走 ``on_error``（收到 ``TimeoutError``）。None / 0 表示不超时

    Returns:
        BackgroundTask 实例，可用于取消任务或查询状态（两种载体一致）

    基本用法：
        from lyncui.core import run_in_background

        def on_click():
            run_in_background(
                fn=lambda: requests.get(url).json(),
                on_complete=lambda data: update_ui(data)
            )

    带错误处理：
        run_in_background(
            fn=fetch_data,
            on_complete=update_ui,
            on_error=lambda e: show_error(str(e))
        )

    CPU 密集型任务（绕开 GIL）：
        # fn 必须是模块级函数（可 pickle），不能是 lambda / 闭包
        def compute_primes(limit):
            ...

        run_in_background(
            fn=compute_primes,
            on_complete=render_result,
            on_error=show_error,
            executor="process",
            timeout=60.0,
        )

    支持取消：
        def long_task(task):
            results = []
            for item in large_list:
                if task.is_cancelled():
                    return None
                results.append(process(item))
            return results

        task = run_in_background(
            fn=lambda t: long_task(t),
            on_complete=update_ui,
            pass_task=True
        )
        # 用户点击取消按钮时
        task.cancel()

    多线程场景：
        # 多窗口/自定义事件循环：显式传入
        run_in_background(
            fn=fetch_data,
            on_complete=update_ui,
            event_loop=self.event_loop
        )
    """
    mode = _normalize_executor(executor)
    if timeout is not None and mode == THREAD:
        raise ValueError(
            "timeout only applies to executor='process'; a thread cannot be interrupted, "
            "so use task.cancel() + cooperative checks inside fn instead"
        )

    loop = _resolve_event_loop(event_loop)
    task = BackgroundTask()
    task._executor = mode

    if mode == PROCESS:
        _start_process_task(task, fn, on_complete, on_error, loop, priority, pass_task, daemon, timeout)
    else:
        _start_thread_task(task, fn, on_complete, on_error, loop, priority, pass_task, daemon)

    return task
