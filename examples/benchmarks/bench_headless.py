"""Tier 1 无头微基准：纯 Python 布局 + 渲染记录成本（CI 可跑、确定性）。

用法::

    uv run python -m benchmarks.bench_headless                      # 全部场景
    uv run python -m benchmarks.bench_headless --scenarios S1_flat_1000,S5_list_10k_virtual
    uv run python -m benchmarks.bench_headless --save-baseline      # 同时刷新基线

测量方法（两遍，避免插桩污染计时）：

- Pass 1（计时）：warmup 帧 + 测量帧，逐帧 wall-clock 计时；框架内部阶段耗时由
  ``PerfStats``（``Window.enable_perf_stats(True)``）记录。此 pass 不做布局插桩。
- Pass 2（插桩）：计数 ``Window.layout`` 调用（全树布局 pass 数）与
  ``Component.set_bounds_internal`` 调用（参与布局定位的组件数），
  并采集 ``tracemalloc`` 峰值内存。此 pass 不计时。

输出 JSON 含每个场景的 wall/PerfStats 分位数、draw-call 数、布局计数与内存峰值。
"""

import argparse
import os
import time
from typing import Any, Dict, List, Optional

from lyncui.core import set_active_window
from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import Window

from .metrics import (
    count_calls,
    count_component_bounds_sets,
    enable_utf8_output,
    env_info,
    print_results_table,
    stats_summary,
    track_peak_alloc,
    write_json,
)
from .scenarios import Scenario, create_scenario, list_scenario_names

DEFAULT_BASELINE_PATH = os.path.join("benchmarks", "baseline.json")


def run_scenario(
    scenario: Scenario,
    frames: int,
    warmup: int,
    width: int,
    height: int,
    dpi_scale: float,
    refresh_rate: int,
) -> Dict[str, Any]:
    """运行单个场景，返回结果字典。"""
    root = scenario.build()
    win = Window(title=f"bench {scenario.name}", width=width, height=height, child=root)
    win.enable_perf_stats(True)

    runner = HeadlessRunner(win, width=width, height=height, dpi_scale=dpi_scale, refresh_rate=refresh_rate)
    runner.setup()
    scenario.bind(runner)
    try:
        # 全局递增帧序号：避免 pass 间/预热与测量间重复设置相同值，
        # 导致 setter 提前 return（如 Text.text 值未变则跳过 request_layout）
        idx = 0

        # ---- Pass 1：计时（无布局插桩）----
        for _ in range(warmup):
            scenario.mutate(idx)
            idx += 1
            runner.pump_frame()

        perf = win.perf_stats
        perf.reset()
        wall_times: List[float] = []
        draw_calls: List[float] = []
        for _ in range(frames):
            scenario.mutate(idx)
            idx += 1
            t0 = time.perf_counter()
            ctx = runner.pump_frame()
            wall_times.append((time.perf_counter() - t0) * 1000.0)
            draw_calls.append(float(len(ctx.calls)))

        perf_render = perf.get_render_summary()
        perf_layout = perf.get_layout_summary()

        # ---- Pass 2：插桩计数 + 内存峰值（不计时）----
        layout_passes_per_frame: Optional[float] = None
        bounds_sets_per_frame: Optional[float] = None
        full_layout_bounds: Optional[int] = None
        peak_alloc_mb: Optional[float] = None
        if scenario.track_counts:
            with track_peak_alloc() as alloc:
                with count_calls(win, "layout") as layout_counter:
                    with count_component_bounds_sets() as bounds_counter:
                        for _ in range(warmup + frames):
                            scenario.mutate(idx)
                            idx += 1
                            runner.pump_frame()
                total = max(1, warmup + frames)
                layout_passes_per_frame = layout_counter["count"] / total
                bounds_sets_per_frame = bounds_counter["count"] / total

                # 单帧强制全量布局的组件计数（跨场景可比的"树规模/可见规模"指标）
                win.request_layout()
                with count_component_bounds_sets() as full_counter:
                    runner.pump_frame()
                full_layout_bounds = full_counter["count"]
            peak_alloc_mb = alloc["peak_mb"]

        return {
            "name": scenario.name,
            "description": scenario.description,
            "frames": frames,
            "warmup": warmup,
            "wall_frame_time_ms": stats_summary(wall_times),
            "draw_calls_per_frame": stats_summary(draw_calls),
            "perf_render": perf_render,
            "perf_layout": perf_layout,
            "layout_passes_per_frame": layout_passes_per_frame,
            "component_bounds_sets_per_frame": bounds_sets_per_frame,
            "full_layout_bounds": full_layout_bounds,
            "peak_alloc_mb": peak_alloc_mb,
            "verify": scenario.verify(),
        }
    finally:
        runner.teardown()
        set_active_window(None)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Tier 1 无头性能基准（LyncUI）")
    parser.add_argument("--scenarios", default="all", help="逗号分隔的场景名，或 all（默认）")
    parser.add_argument("--frames", type=int, default=None, help="覆盖测量帧数（默认取场景定义）")
    parser.add_argument("--warmup", type=int, default=None, help="覆盖预热帧数（默认取场景定义）")
    parser.add_argument("--width", type=int, default=1280, help="窗口逻辑宽度（默认 1280）")
    parser.add_argument("--height", type=int, default=800, help="窗口逻辑高度（默认 800）")
    parser.add_argument("--dpi-scale", type=float, default=1.0, help="DPI 缩放（默认 1.0）")
    parser.add_argument("--refresh-rate", type=int, default=60, help="刷新率（默认 60）")
    parser.add_argument("--output", default=None, help="输出 JSON 路径（默认 benchmarks/results/headless_<ts>.json）")
    parser.add_argument("--save-baseline", action="store_true", help=f"同时写入基线 {DEFAULT_BASELINE_PATH}")
    parser.add_argument("--list", action="store_true", help="列出可用场景后退出")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    enable_utf8_output()
    args = parse_args(argv)

    if args.list:
        for name in list_scenario_names():
            scenario = create_scenario(name)
            print(f"{name:<26} {scenario.description}")
        return 0

    names = list_scenario_names() if args.scenarios == "all" else [s.strip() for s in args.scenarios.split(",") if s.strip()]

    results: List[Dict[str, Any]] = []
    for name in names:
        scenario = create_scenario(name)
        frames = args.frames if args.frames is not None else scenario.default_frames
        warmup = args.warmup if args.warmup is not None else scenario.default_warmup
        print(f"[bench] {name}: {scenario.description} (frames={frames}, warmup={warmup})")
        t0 = time.perf_counter()
        result = run_scenario(
            scenario,
            frames=frames,
            warmup=warmup,
            width=args.width,
            height=args.height,
            dpi_scale=args.dpi_scale,
            refresh_rate=args.refresh_rate,
        )
        result["elapsed_s"] = time.perf_counter() - t0
        results.append(result)
        print(f"[bench] {name}: done in {result['elapsed_s']:.1f}s")

    payload: Dict[str, Any] = {
        "tier": 1,
        "backend": "headless",
        "env": env_info("headless"),
        "config": {
            "width": args.width,
            "height": args.height,
            "dpi_scale": args.dpi_scale,
            "refresh_rate": args.refresh_rate,
        },
        "scenarios": results,
    }

    if args.output:
        output = args.output
    else:
        ts = time.strftime("%Y%m%d_%H%M%S")
        output = os.path.join("benchmarks", "results", f"headless_{ts}.json")
    path = write_json(output, payload)

    if args.save_baseline:
        write_json(DEFAULT_BASELINE_PATH, payload)

    print()
    print_results_table(results)
    print()
    print(f"results -> {path}")
    if args.save_baseline:
        print(f"baseline -> {os.path.abspath(DEFAULT_BASELINE_PATH)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
