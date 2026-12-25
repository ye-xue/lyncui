"""基准指标采集辅助。

与 ``lyncui.core.perf_stats.PerfStats`` 的分工：

- ``PerfStats``：框架内部阶段耗时（layout / render_components / total）与分位数
- 本模块：基准脚本自身采集的原始样本（wall-clock 帧时间、draw-call 数、
  布局调用计数、内存峰值）与环境信息
"""

import json
import math
import os
import platform
import sys
import time
import tracemalloc
from contextlib import contextmanager
from typing import Any, Dict, Iterator, Sequence


def percentile(values: Sequence[float], q: float) -> float:
    """线性插值分位数（与 numpy.percentile 默认 'linear' 方法一致）。"""
    if not values:
        return 0.0
    ordered = sorted(values)
    n = len(ordered)
    if n == 1:
        return ordered[0]
    rank = (n - 1) * q
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return ordered[lo]
    frac = rank - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def stats_summary(values: Sequence[float]) -> Dict[str, float]:
    """avg / p50 / p95 / p99 / max（空样本返回全 0，保证 JSON 可序列化）。"""
    if not values:
        return {"avg": 0.0, "p50": 0.0, "p95": 0.0, "p99": 0.0, "max": 0.0}
    return {
        "avg": sum(values) / len(values),
        "p50": percentile(values, 0.50),
        "p95": percentile(values, 0.95),
        "p99": percentile(values, 0.99),
        "max": max(values),
    }


def env_info(backend: str) -> Dict[str, Any]:
    """采集环境指纹（跨机器对比时用于判断可比性）。"""
    return {
        "backend": backend,
        "python": sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "processor": platform.processor(),
        "machine": platform.machine(),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


@contextmanager
def count_calls(obj: Any, method_name: str) -> Iterator[Dict[str, int]]:
    """临时统计实例方法调用次数（用于窗口 layout pass 计数）。

    通过实例属性遮蔽实现；退出时恢复原状（原本无实例属性则删除）。
    注意：每次调用多一层 Python 包装，仅用于独立的插桩 pass，不用于计时 pass。
    """
    counter: Dict[str, int] = {"count": 0}
    original = getattr(obj, method_name)
    had_instance_attr = method_name in getattr(obj, "__dict__", {})

    def wrapped(*args: Any, **kwargs: Any) -> Any:
        counter["count"] += 1
        return original(*args, **kwargs)

    setattr(obj, method_name, wrapped)
    try:
        yield counter
    finally:
        if had_instance_attr:
            setattr(obj, method_name, original)
        else:
            try:
                delattr(obj, method_name)
            except AttributeError:
                pass


@contextmanager
def count_component_bounds_sets() -> Iterator[Dict[str, int]]:
    """临时统计 ``Component.set_bounds_internal`` 调用次数。

    每次调用 = 一次子组件布局定位（代理"本帧参与布局的组件数"）。
    会引入每组件一次 Python 包装调用开销，仅用于独立的插桩 pass，不用于计时 pass。
    """
    from lyncui.ui.core import Component

    counter: Dict[str, int] = {"count": 0}
    original = Component.set_bounds_internal

    def wrapped(self: Any, offset_x: float, offset_y: float, width: float, height: float) -> Any:
        counter["count"] += 1
        return original(self, offset_x, offset_y, width, height)

    Component.set_bounds_internal = wrapped  # type: ignore[assignment]
    try:
        yield counter
    finally:
        Component.set_bounds_internal = original  # type: ignore[assignment]


@contextmanager
def track_peak_alloc() -> Iterator[Dict[str, float]]:
    """tracemalloc 峰值内存跟踪（显著拖慢执行，仅用于独立的插桩 pass）。"""
    result: Dict[str, float] = {"peak_mb": 0.0}
    tracemalloc.start()
    try:
        yield result
    finally:
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        result["peak_mb"] = peak / (1024.0 * 1024.0)


def enable_utf8_output() -> None:
    """将 stdout/stderr 切换为 UTF-8（Windows 控制台默认 GBK，emoji/特殊字符会编码失败）。

    失败时静默忽略（管道/重定向场景下由调用方保证可编码字符）。
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        except Exception:
            pass


def write_json(path: str, payload: Dict[str, Any]) -> str:
    """写出 JSON（自动创建父目录），返回绝对路径。"""
    abs_path = os.path.abspath(path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    with open(abs_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return abs_path


def read_json(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)  # type: ignore[no-any-return]


def print_results_table(results: Sequence[Dict[str, Any]]) -> None:
    """打印场景结果简表（stdout 供人工查看）。"""
    header = (
        f"{'scenario':<26} {'wall_p95':>9} {'perf_p95':>9} {'perf_avg':>9} "
        f"{'draw/frame':>10} {'layout/frame':>12} {'bounds/frame':>12} {'full_bounds':>11} {'peak_mb':>8}"
    )
    print(header)
    print("-" * len(header))
    for r in results:
        wall = r.get("wall_frame_time_ms", {})
        perf = r.get("perf_render", {})
        draws = r.get("draw_calls_per_frame", {})
        layout_pf = r.get("layout_passes_per_frame")
        bounds_pf = r.get("component_bounds_sets_per_frame")
        full_bounds = r.get("full_layout_bounds")
        peak = r.get("peak_alloc_mb")
        print(
            f"{r['name']:<26} "
            f"{wall.get('p95', 0):>8.2f}m "
            f"{perf.get('p95_frame_time', 0):>8.2f}m "
            f"{perf.get('avg_frame_time', 0):>8.2f}m "
            f"{draws.get('avg', 0):>10.1f} "
            f"{(layout_pf if layout_pf is not None else 0.0):>12.2f} "
            f"{(bounds_pf if bounds_pf is not None else 0.0):>12.1f} "
            f"{(full_bounds if full_bounds is not None else 0):>11d} "
            f"{(peak if peak is not None else 0.0):>8.2f}"
        )
