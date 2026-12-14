#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
后台任务完整功能演示

展示 run_in_background 的完整用法：
- 基本用法：后台执行，结果回主线程更新 UI
- 取消任务：协作式取消，实时进度更新
- 错误处理：捕获异常并显示
- 任务状态：查询任务生命周期状态
- 线程 vs 进程：CPU 密集型任务为什么必须用 executor="process"
  （线程版不做 sleep 让出 GIL，直接演示界面卡住的代价）

核心原则：
- 后台执行体只做数据计算，不操作 UI 组件
- UI 更新通过 on_complete 回调在主线程执行
- I/O 等待用线程，纯 Python 计算用进程（绕开 GIL）
"""

import math
import multiprocessing
import random
import time

from tiny_gui import BackgroundTask, create_memo, create_signal, run_in_background
from tiny_gui.core import Color
from tiny_gui.ui import (
    Button,
    Column,
    Divider,
    DotLoading,
    ListView,
    Progress,
    Row,
    SimpleLoading,
    SizedBox,
    Spin,
    Text,
    Window,
)


def is_prime(n):
    if n < 2:
        return False
    for i in range(2, int(math.sqrt(n)) + 1):
        if n % i == 0:
            return False
    return True


# 取消标志检查间隔：process 载体的每次 is_cancelled() 都要拿一次跨进程信号量
# （约 1.7µs），逐个数检查会白给 200 万次循环加 3~4 秒；每 4096 次查一次，
# 取消延迟仍在 10ms 量级。
_CANCEL_CHECK_INTERVAL = 4096


# ---- executor="process" 的作业函数必须是模块级（可 pickle），不能是 lambda / 闭包 ----
def count_primes(task=None, limit=2000000):
    """统计 limit 以内质数个数（纯 Python 计算，进程 / 线程载体共用同一份作业）。

    默认 200 万：纯 Python 计算需要数秒，足以暴露两种载体的差异——子进程让 UI
    保持流畅，线程会长期占住 GIL 把界面拖住。

    ``run_in_background(pass_task=True)`` 会把任务句柄传给第一个参数，循环里
    按间隔检查 ``is_cancelled()``，两种载体都能协作式取消。
    """
    total = 0
    for i in range(2, limit):
        if task is not None and i % _CANCEL_CHECK_INTERVAL == 0 and task.is_cancelled():
            return -1
        if is_prime(i):
            total += 1
    return total


def create_demo_window():
    # ==================== 示例 1：基本用法 ====================
    status1, set_status1 = create_signal("就绪")
    result1, set_result1 = create_signal("")

    def on_fetch(event):
        set_status1("加载中...")
        set_result1("")

        def fetch_data():
            time.sleep(2)
            return f"数据加载完成！随机数: {random.randint(1, 100)}"

        run_in_background(
            fn=fetch_data,
            on_complete=lambda data: (set_status1("完成"), set_result1(data)),
            on_error=lambda e: (set_status1("失败"), set_result1(str(e))),
        )

    loading1 = create_memo(lambda: status1() == "加载中...")

    # ==================== 示例 2：取消任务 ====================
    status2, set_status2 = create_signal("就绪")
    progress2, set_progress2 = create_signal(0)
    _task_holder = [None]

    def on_start(event):
        set_status2("处理中...")
        set_progress2(0)

        def long_task(task):
            for i in range(1, 101):
                if task.is_cancelled():
                    return None
                time.sleep(0.05)
            return "全部处理完成！"

        def on_complete(data):
            if data is not None:
                set_status2("完成")
                set_progress2(100)
            else:
                set_status2("已取消")

        task = run_in_background(
            fn=lambda t: long_task(t),
            on_complete=on_complete,
            pass_task=True,
        )
        _task_holder[0] = task

        def update_progress():
            if _task_holder[0] and not _task_holder[0].is_done:
                current = progress2()
                if current < 95:
                    set_progress2(current + 1)
                window.timer_manager.set_timer(update_progress, 100)

        update_progress()

    def on_cancel(event):
        if _task_holder[0]:
            _task_holder[0].cancel()
            set_status2("正在取消...")

    loading2 = create_memo(lambda: status2() == "处理中...")

    # ==================== 示例 3：错误处理 ====================
    status3, set_status3 = create_signal("就绪")
    error3, set_error3 = create_signal("")

    def on_success(event):
        set_status3("执行中...")
        set_error3("")
        run_in_background(
            fn=lambda: (time.sleep(1), "操作成功！")[1],
            on_complete=lambda r: (set_status3("成功"), set_error3(r)),
            on_error=lambda e: (set_status3("失败"), set_error3(str(e))),
        )

    def on_fail(event):
        set_status3("执行中...")
        set_error3("")
        run_in_background(
            fn=lambda: (_ for _ in ()).throw(ValueError("模拟的后台任务错误")),
            on_complete=lambda r: (set_status3("成功"), set_error3(r)),
            on_error=lambda e: (set_status3("失败"), set_error3(f"错误: {e}")),
        )

    def on_random(event):
        set_status3("执行中...")
        set_error3("")

        def risky_task():
            time.sleep(1.5)
            if random.random() > 0.5:
                return "随机成功！"
            raise RuntimeError("随机失败！")

        run_in_background(
            fn=risky_task,
            on_complete=lambda r: (set_status3("成功"), set_error3(r)),
            on_error=lambda e: (set_status3("失败"), set_error3(f"错误: {e}")),
        )

    loading3 = create_memo(lambda: status3() == "执行中...")

    # ==================== 示例 4：任务状态查询 ====================
    status4, set_status4 = create_signal("等待操作...")
    is_running4, set_running4 = create_signal(False)
    _task_holder2 = [None]

    def on_start_state(event):
        set_status4("任务运行中...")
        set_running4(True)
        _task_holder2[0] = run_in_background(
            fn=lambda: (time.sleep(3), "任务结果数据")[1],
            on_complete=lambda r: (set_status4(f"完成: {r}"), set_running4(False)),
            on_error=lambda e: (set_status4(f"失败: {e}"), set_running4(False)),
        )

    def on_check_state(event):
        task = _task_holder2[0]
        if task is None:
            set_status4("还没有创建任务")
            return
        state_map = {
            BackgroundTask.PENDING: "等待中",
            BackgroundTask.RUNNING: "运行中",
            BackgroundTask.COMPLETED: "已完成",
            BackgroundTask.CANCELLED: "已取消",
            BackgroundTask.FAILED: "已失败",
        }
        cn_state = state_map.get(task.state, task.state)
        if task.state == BackgroundTask.COMPLETED:
            set_status4(f"状态: {cn_state} | 结果: {task.result}")
        elif task.state == BackgroundTask.FAILED:
            set_status4(f"状态: {cn_state} | 错误: {task.error}")
        else:
            set_status4(f"状态: {cn_state} | 是否完成: {task.is_done}")

    loading4 = create_memo(lambda: is_running4())

    # ==================== 示例 5：CPU 密集型任务与 UI 响应性 ====================
    status5, set_status5 = create_signal("就绪")
    cpu_progress, set_cpu_progress = create_signal(0)
    cpu_result, set_cpu_result = create_signal("")
    _task_holder5 = [None]

    def _track_progress(task):
        """进度条只是示意：后台仍在计算时每 100ms 推进一点。

        线程载体占住 GIL 时，主线程上这个 100ms 定时器也会被拖慢甚至停住，
        进度条一起卡住——这正是要演示的卡顿。
        """

        def update_cpu_progress():
            if not task.is_done:
                cur = cpu_progress()
                if cur < 95:
                    set_cpu_progress(cur + 0.7)
                window.timer_manager.set_timer(update_cpu_progress, 100)

        update_cpu_progress()

    def on_start_cpu_process(event):
        """executor="process"：纯 Python 计算不抢 UI 线程的 GIL。"""
        set_status5("计算中（进程）...")
        set_cpu_progress(0)
        set_cpu_result("")

        task = run_in_background(
            fn=count_primes,
            on_complete=lambda count: (
                set_status5("完成"),
                set_cpu_progress(100),
                set_cpu_result(f"200 万以内共 {count} 个质数（子进程计算）"),
            ),
            on_error=lambda e: (set_status5("失败"), set_cpu_result(str(e))),
            executor="process",
            pass_task=True,
            timeout=120.0,
        )
        _task_holder5[0] = task
        _track_progress(task)

    def on_start_cpu_thread(event):
        """executor="thread" 对照：同一份纯计算，不做任何 sleep 让出 GIL。

        纯 Python 循环会长期占住 GIL，主线程拿不到解释器，界面直接卡住。
        """
        set_status5("计算中（线程）...")
        set_cpu_progress(0)
        set_cpu_result("")

        task = run_in_background(
            fn=count_primes,
            on_complete=lambda count: (
                set_status5("完成"),
                set_cpu_progress(100),
                set_cpu_result(f"200 万以内共 {count} 个质数（线程：界面被 GIL 拖住）"),
            ),
            on_error=lambda e: (set_status5("失败"), set_cpu_result(str(e))),
            executor="thread",
            pass_task=True,
        )
        _task_holder5[0] = task
        _track_progress(task)

    def on_cancel_cpu(event):
        task = _task_holder5[0]
        if task is None:
            return
        # 进程模式可强杀；线程模式 terminate 退化为协作式取消
        task.terminate()
        set_status5("已取消")

    loading5 = create_memo(lambda: status5() in ("计算中（进程）...", "计算中（线程）..."))

    # ==================== 构建 UI ====================
    content = Column(
        children=[
            Text(text="run_in_background 后台任务完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示基本用法、取消任务、错误处理、状态查询、CPU 密集计算", color="info", font_size=14),
            SizedBox(height=30),
            # ========== 示例 1：基本用法 ==========
            Text(text="1  基本用法 — 后台执行，结果回主线程", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="点击按钮模拟 2 秒的异步数据获取，完成后结果自动回主线程更新 UI", color="info", font_size=12),
            SizedBox(height=12),
            Row(
                children=[
                    Spin(
                        child=Button(
                            text="获取数据（模拟 2 秒）",
                            type="primary",
                            on_click=on_fetch,
                        ),
                        spinning=loading1,
                        size=20,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text=status1, font_size=14, strong=True),
                            SizedBox(height=4),
                            Text(text=result1, font_size=14),
                        ],
                        spacing=0,
                    ),
                ],
                cross_axis_align="center",
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=30),
            # ========== 示例 2：取消任务 ==========
            Text(text="2  取消任务 — 协作式取消 + 实时进度", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="后台任务通过 task.is_cancelled() 检查取消标志，主动退出", color="info", font_size=12),
            SizedBox(height=12),
            Column(
                children=[
                    Row(
                        children=[
                            Text(text="任务状态：", font_size=14),
                            Text(text=status2, font_size=14, strong=True),
                        ],
                        spacing=4,
                        cross_axis_align="center",
                    ),
                    SizedBox(height=8),
                    Row(
                        children=[
                            Text(text="进度：", font_size=14),
                            Text(text=create_memo(lambda: f"{progress2():.0f}%"), font_size=14, strong=True),
                        ],
                        spacing=4,
                        cross_axis_align="center",
                    ),
                    SizedBox(height=4),
                    Progress(percent=progress2, stroke_color=Color.from_hex("#409EFF")),
                    SizedBox(height=12),
                    Row(
                        spacing=12,
                        children=[
                            Spin(
                                child=Button(
                                    text="开始任务（5 秒）",
                                    type="primary",
                                    on_click=on_start,
                                ),
                                spinning=loading2,
                                size=18,
                            ),
                            Button(color='danger', variant='solid', text="取消", on_click=on_cancel),
                        ],
                    ),
                ],
                spacing=0,
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=30),
            # ========== 示例 3：错误处理 ==========
            Text(text="3  错误处理 — on_complete / on_error 分支", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="后台任务抛出的异常通过 on_error 回调安全地回到主线程", color="info", font_size=12),
            SizedBox(height=12),
            Row(
                spacing=12,
                children=[
                    Column(
                        children=[
                            Text(text="当前状态：", font_size=14),
                            SizedBox(height=4),
                            Text(text=status3, font_size=14, strong=True),
                            SizedBox(height=4),
                            Text(text=error3, font_size=12),
                        ],
                        spacing=0,
                    ),
                ],
            ),
            SizedBox(height=10),
            Row(
                spacing=12,
                children=[
                    Spin(
                        child=Button(color='success', variant='solid', text="成功任务", on_click=on_success),
                        spinning=loading3,
                        size=16,
                    ),
                    Spin(
                        child=Button(color='danger', variant='solid', text="失败任务", on_click=on_fail),
                        spinning=loading3,
                        size=16,
                    ),
                    Spin(
                        child=Button(color='warning', variant='solid', text="随机结果", on_click=on_random),
                        spinning=loading3,
                        size=16,
                    ),
                ],
            ),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=30),
            # ========== 示例 4：任务状态查询 ==========
            Text(text="4  任务状态查询 — BackgroundTask 生命周期", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="PENDING → RUNNING → COMPLETED / CANCELLED / FAILED", color="info", font_size=12),
            SizedBox(height=12),
            Row(
                spacing=12,
                children=[
                    Spin(
                        child=Button(
                            text="启动任务（3 秒）",
                            type="primary",
                            on_click=on_start_state,
                        ),
                        spinning=loading4,
                        size=18,
                    ),
                    Button(color='info', variant='solid', text="查询状态", on_click=on_check_state),
                ],
            ),
            SizedBox(height=8),
            Text(text=status4, font_size=14),
            SizedBox(height=30),
            Divider(),
            SizedBox(height=30),
            # ========== 示例 5：CPU 密集型任务与 UI 响应性 ==========
            Text(text="5  CPU 密集型任务：线程 vs 进程", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="纯 Python 计算会争抢 GIL：线程版不做 sleep 让出 GIL，界面会卡住。", color="info", font_size=12),
            Text(text="executor='process' 放到子进程，UI 与计算真正并行。", color="info", font_size=12),
            SizedBox(height=12),
            Row(
                children=[
                    Column(
                        children=[
                            Row(
                                children=[
                                    Text(text="状态：", font_size=14),
                                    Text(text=status5, font_size=14, strong=True),
                                ],
                                spacing=4,
                                cross_axis_align="center",
                            ),
                            SizedBox(height=6),
                            Row(
                                children=[
                                    Text(text="进度：", font_size=14),
                                    Text(text=create_memo(lambda: f"{cpu_progress():.0f}%"), font_size=14, strong=True),
                                ],
                                spacing=4,
                                cross_axis_align="center",
                            ),
                            SizedBox(height=4),
                            Progress(percent=cpu_progress, stroke_color=Color.from_hex("#E6A23C")),
                            SizedBox(height=8),
                            Text(text=cpu_result, font_size=12),
                            SizedBox(height=10),
                            Row(
                                spacing=12,
                                children=[
                                    Spin(
                                        child=Button(
                                            text="子进程计算",
                                            type="primary",
                                            on_click=on_start_cpu_process,
                                        ),
                                        spinning=loading5,
                                        size=18,
                                    ),
                                    Spin(
                                        child=Button(
                                            text="线程计算（对照）",
                                            on_click=on_start_cpu_thread,
                                        ),
                                        spinning=loading5,
                                        size=18,
                                    ),
                                    Button(color='danger', variant='solid', text="停止", on_click=on_cancel_cpu),
                                ],
                            ),
                        ],
                        spacing=0,
                    ),
                    SizedBox(width=20),
                    Column(
                        children=[
                            Text(text="UI 响应性", font_size=12, strong=True),
                            SizedBox(height=4),
                            Text(text="这些加载指示器用于", font_size=12, color="info"),
                            Text(text="验证 UI 不卡顿：", font_size=12, color="info"),
                            SizedBox(height=6),
                            Row(
                                spacing=12,
                                cross_axis_align="center",
                                children=[
                                    Column(
                                        children=[
                                            Text(text="Spin", font_size=10),
                                            SizedBox(height=4),
                                            SizedBox(width=24, height=24, child=Spin(color=Color.from_hex("#409EFF"))),
                                        ],
                                        spacing=0,
                                        cross_axis_align="center",
                                    ),
                                    Column(
                                        children=[
                                            Text(text="Simple", font_size=10),
                                            SizedBox(height=4),
                                            SizedBox(width=24, height=24, child=SimpleLoading(color=Color.from_hex("#67C23A"))),
                                        ],
                                        spacing=0,
                                        cross_axis_align="center",
                                    ),
                                    Column(
                                        children=[
                                            Text(text="Dot", font_size=10),
                                            SizedBox(height=4),
                                            SizedBox(width=48, height=16, child=DotLoading(color=Color.from_hex("#E6A23C"))),
                                        ],
                                        spacing=0,
                                        cross_axis_align="center",
                                    ),
                                ],
                            ),
                            SizedBox(height=8),
                            Text(text="点击上方按钮后", font_size=12, color="info"),
                            Text(text="观察加载动画：", font_size=12, color="info"),
                            Text(text="进程流畅，线程卡顿", font_size=12, color="info"),
                        ],
                        spacing=1,
                        cross_axis_align="center",
                    ),
                ],
                cross_axis_align="start",
            ),
            SizedBox(height=30),
        ],
        spacing=0,
    )

    window = Window(
        title="run_in_background 后台任务完整演示",
        width=780,
        height=900,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    # executor="process" 使用 Windows spawn：必须先 freeze_support()，
    # 且可提交的 fn 必须是模块级函数（本文件已如此定义）。
    multiprocessing.freeze_support()

    print("=" * 70)
    print("run_in_background 后台任务完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 基本用法 — 后台执行，结果回主线程")
    print("  2. 取消任务 — 协作式取消 + 实时进度")
    print("  3. 错误处理 — on_complete / on_error 分支")
    print("  4. 任务状态查询 — BackgroundTask 生命周期")
    print("  5. CPU 密集型任务 — 线程卡 UI vs 进程并行（executor=）")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
