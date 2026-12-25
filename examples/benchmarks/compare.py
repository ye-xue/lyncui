"""基线对比：读取当前结果与基线 JSON，对比关键指标，超阈值回归报警。

用法::

    uv run python -m benchmarks.compare --current benchmarks/results/headless_20260920_120000.json
    uv run python -m benchmarks.compare --current <e2e结果>.json --threshold 0.15

退出码：存在任意指标相对基线回归超过阈值时为 1，否则为 0。
注意：不同机器的绝对性能不可比，对比前先核对 env 指纹（会打印）。
"""

import argparse
import os
from typing import Any, Dict, List, Optional, Tuple

from .metrics import enable_utf8_output, read_json

#: 对比指标：路径（点分嵌套） → 说明。缺失指标自动跳过（兼容 Tier 1 / Tier 2 结构差异）
METRICS: List[Tuple[str, str]] = [
    ("perf_render.avg_frame_time", "内部平均帧时间(ms)"),
    ("perf_render.p95_frame_time", "内部 P95 帧时间(ms)"),
    ("perf_render.p99_frame_time", "内部 P99 帧时间(ms)"),
    ("perf_layout.p95_layout_time", "布局 P95 耗时(ms)"),
    ("wall_frame_time_ms.p95", "wall P95 帧时间(ms)"),
    ("draw_calls_per_frame.avg", "每帧绘制调用数"),
    ("layout_passes_per_frame", "每帧全树布局次数"),
    ("component_bounds_sets_per_frame", "每帧布局定位组件数"),
    ("peak_alloc_mb", "峰值内存(MB)"),
]


def _get(payload: Dict[str, Any], path: str) -> Optional[float]:
    node: Any = payload
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    if node is None:
        return None
    try:
        return float(node)
    except (TypeError, ValueError):
        return None


def compare(baseline: Dict[str, Any], current: Dict[str, Any], threshold: float) -> int:
    base_env = baseline.get("env", {})
    cur_env = current.get("env", {})
    print(f"baseline env: backend={base_env.get('backend')}, python={base_env.get('python')}, "
          f"processor={base_env.get('processor')!r}, time={base_env.get('timestamp')}")
    print(f"current  env: backend={cur_env.get('backend')}, python={cur_env.get('python')}, "
          f"processor={cur_env.get('processor')!r}, time={cur_env.get('timestamp')}")
    if base_env.get("processor") != cur_env.get("processor") or base_env.get("python") != cur_env.get("python"):
        print("[WARN] 环境指纹不同（processor/python），绝对数值不可比，仅作参考。")
    print()

    base_scenarios = {s["name"]: s for s in baseline.get("scenarios", [])}
    cur_scenarios = {s["name"]: s for s in current.get("scenarios", [])}

    missing = sorted(set(base_scenarios) - set(cur_scenarios))
    if missing:
        print(f"[WARN] 当前结果缺少基线场景：{', '.join(missing)}")

    header = f"{'scenario':<26} {'metric':<28} {'baseline':>10} {'current':>10} {'delta':>9}  "
    print(header)
    print("-" * (len(header) + 4))

    regressions = 0
    compared = 0
    for name in sorted(set(base_scenarios) & set(cur_scenarios)):
        for path, label in METRICS:
            base_val = _get(base_scenarios[name], path)
            cur_val = _get(cur_scenarios[name], path)
            if base_val is None or cur_val is None:
                continue
            compared += 1
            if base_val > 0:
                delta = (cur_val - base_val) / base_val
                delta_str = f"{delta:+.1%}"
            else:
                delta = 0.0 if cur_val == 0 else float("inf")
                delta_str = "n/a" if cur_val == 0 else "+inf"
            flag = ""
            if base_val > 0 and delta > threshold:
                regressions += 1
                flag = "  [REGRESSION]"
            print(f"{name:<26} {label:<28} {base_val:>10.3f} {cur_val:>10.3f} {delta_str:>9}{flag}")

    print()
    print(f"compared {compared} metrics; regressions (>{threshold:.0%}): {regressions}")
    if regressions:
        print("[FAIL] 存在回归：请检查本次改动或确认基线需要更新。")
        return 1
    print("[OK] 无超阈值回归。")
    return 0


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="基准结果与基线对比（LyncUI）")
    parser.add_argument("--current", required=True, help="当前结果 JSON 路径")
    parser.add_argument("--baseline", default=None, help="基线 JSON 路径（默认按 tier 选择 baseline*.json）")
    parser.add_argument("--threshold", type=float, default=0.2, help="回归阈值（默认 0.2 = 20%%）")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    enable_utf8_output()
    args = parse_args(argv)
    current = read_json(args.current)

    baseline_path = args.baseline
    if baseline_path is None:
        tier = current.get("tier", 1)
        baseline_path = os.path.join("benchmarks", "baseline_e2e.json" if tier == 2 else "baseline.json")

    if not os.path.exists(baseline_path):
        print(f"[WARN] 基线不存在：{baseline_path}（跳过对比；先运行基准并加 --save-baseline 建立基线）")
        return 0

    baseline = read_json(baseline_path)
    print(f"baseline -> {baseline_path}")
    print(f"current  -> {args.current}")
    print()
    return compare(baseline, current, args.threshold)


if __name__ == "__main__":
    raise SystemExit(main())
