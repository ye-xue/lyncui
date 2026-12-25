"""Tier 2 Windows 端到端帧基准（真实 Direct2D）。

用法（需在 Windows 桌面会话中运行，会打开真实窗口）::

    uv run python -m benchmarks.bench_e2e --scenario all --duration 10
    uv run python -m benchmarks.bench_e2e --scenario e2e_list_10k_scroll --duration 5
    uv run python -m benchmarks.bench_e2e --save-baseline

测量方法：真实窗口 + ``run(enable_perf_stats=True)``。warmup 秒后重置统计，
持续 ``duration`` 秒后快照 PerfStats 摘要（含 P50/P95/P99）并自动关闭窗口。
帧循环由真实动画 / 定时驱动，帧率由显示器刷新率决定。
"""

import argparse
import os
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable, Dict, List, Optional

from lyncui.core.events import EventType, MouseEvent, MouseInputEvent
from lyncui.core.timer_manager import TimerManager
from lyncui.ui import (
    AnimatedProps,
    Column,
    Container,
    ListView,
    Modal,
    Opacity,
    Row,
    Text,
    Window,
)
from lyncui.ui.core import Component

from .metrics import enable_utf8_output, env_info, read_json, write_json

DEFAULT_BASELINE_PATH = os.path.join("benchmarks", "baseline_e2e.json")


def _dispatch_wheel(window: Window, wheel_delta: int = -120) -> None:
    """在窗口中心注入滚轮事件（与平台层同一公开路径：``Window.handle_event``）。"""
    x = int(window.width) // 2
    y = int(window.height) // 2
    mouse = MouseEvent(x=x, y=y, wheel_delta=wheel_delta)
    window.handle_event(MouseInputEvent(EventType.MOUSE_WHEEL, mouse, source=window.hwnd))


class E2EScenario:
    """端到端场景基类：``build`` 构建组件树，``start`` 注册定时驱动。"""

    name: str = "e2e"
    description: str = ""

    def build(self) -> Component:
        raise NotImplementedError

    def start(self, window: Window, timer_manager: TimerManager) -> None:
        """窗口就绪后注册驱动（定时器回调运行在主线程）。"""


class E2EFlatChurn(E2EScenario):
    """常驻呼吸动画保持 60fps 帧循环 + 50ms 定时触发一次全树重布局。"""

    def __init__(self, count: int = 1000):
        self.count = count
        self.name = f"e2e_flat_{count}"
        self.description = f"端到端：{count} 个 Text + 常驻动画，50ms 一次重布局"
        self._texts: List[Text] = []

    def build(self) -> Component:
        self._texts = [Text(text=f"row {i}: 端到端基准文本") for i in range(self.count)]
        keepalive = AnimatedProps(
            opacity=0.2,
            duration=1.0,
            repeat=0,
            auto_reverse=True,
            child=Opacity(opacity=1.0, child=Container(width=10, height=10)),
        )
        return Column(children=[keepalive] + self._texts)

    def start(self, window: Window, timer_manager: TimerManager) -> None:
        state = {"i": 0}

        def _tick() -> None:
            self._texts[state["i"] % len(self._texts)].text = f"churn {state['i']}"
            state["i"] += 1

        timer_manager.set_interval(_tick, 50)


class E2EListScroll(E2EScenario):
    """虚拟化列表滚动：16ms 注入一次滚轮事件。"""

    def __init__(self, count: int = 10000):
        self.count = count
        self.name = f"e2e_list_{count}_scroll"
        self.description = f"端到端：{count} 项虚拟列表，16ms 滚轮滚动"

    def build(self) -> Component:
        items = [Text(text=f"item {i}: 端到端列表滚动") for i in range(self.count)]
        return ListView(children=items, item_extent=32)

    def start(self, window: Window, timer_manager: TimerManager) -> None:
        timer_manager.set_interval(lambda: _dispatch_wheel(window), 16)


class E2EAnim(E2EScenario):
    """纯动画：K 个 AnimatedProps 无限往返（无定时器，帧循环由动画驱动）。"""

    def __init__(self, count: int = 100):
        self.count = count
        self.name = f"e2e_anim_{count}"
        self.description = f"端到端：{count} 个 AnimatedProps 无限往返"

    def build(self) -> Component:
        boxes = [
            AnimatedProps(
                opacity=0.2,
                duration=1.0,
                repeat=0,
                auto_reverse=True,
                child=Opacity(opacity=1.0, child=Container(width=24, height=16, child=Text(text=str(i)))),
            )
            for i in range(self.count)
        ]
        return Column(children=boxes)


class E2EMixed(E2EScenario):
    """混合负载：20 个动画 + 10000 项虚拟列表滚动 + 500 个 Text 定时重布局。"""

    def __init__(self, anim_count: int = 20, list_count: int = 10000, text_count: int = 500):
        self.anim_count = anim_count
        self.list_count = list_count
        self.text_count = text_count
        self.name = "e2e_mixed"
        self.description = f"端到端混合：{anim_count} 动画 + {list_count} 项列表滚动 + {text_count} 文本重布局"
        self._texts: List[Text] = []

    def build(self) -> Component:
        anims = [
            AnimatedProps(
                opacity=0.2,
                duration=1.0,
                repeat=0,
                auto_reverse=True,
                child=Opacity(opacity=1.0, child=Container(width=20, height=12, child=Text(text=str(i)))),
            )
            for i in range(self.anim_count)
        ]
        items = [Text(text=f"item {i}") for i in range(self.list_count)]
        list_view = Container(height=400, child=ListView(children=items, item_extent=32))
        self._texts = [Text(text=f"row {i}") for i in range(self.text_count)]
        return Column(children=[Row(children=anims), list_view] + self._texts)

    def start(self, window: Window, timer_manager: TimerManager) -> None:
        state = {"i": 0}

        def _churn() -> None:
            self._texts[state["i"] % len(self._texts)].text = f"churn {state['i']}"
            state["i"] += 1

        timer_manager.set_interval(_churn, 50)
        timer_manager.set_interval(lambda: _dispatch_wheel(window), 16)


class E2EOverlayAnim(E2EScenario):
    """浮层隔离：重型静态 base（1000 Text）+ 常驻动画浮层（Modal 内无限呼吸）。

    帧循环由浮层内 ``AnimatedProps`` 驱动，base 无任何变化：
    - 单层渲染（D2D）：每帧整窗重绘（base 可见组件 + 遮罩 + 浮层内容）；
    - 分层渲染（DComp）：base 层保持干净，仅浮层表面按脏区局部更新。

    这是 DComp 分层合成的目标场景（浮层动画不触发 base 层重绘）。
    """

    def __init__(self, base_count: int = 1000):
        self.base_count = base_count
        self.name = f"e2e_overlay_anim_{base_count}"
        self.description = f"端到端：{base_count} 静态 Text + 常驻动画浮层（分层隔离收益）"
        self._modal: Optional[Modal] = None

    def build(self) -> Component:
        texts = [Text(text=f"row {i}: 浮层隔离基准") for i in range(self.base_count)]
        pulse = AnimatedProps(
            opacity=0.2,
            duration=1.0,
            repeat=0,
            auto_reverse=True,
            child=Opacity(opacity=1.0, child=Container(width=120, height=80, child=Text(text="overlay"))),
        )
        self._modal = Modal(child=pulse, close_on_click=False)
        return Column(children=texts)

    def start(self, window: Window, timer_manager: TimerManager) -> None:
        assert self._modal is not None
        window.add_child(self._modal)
        self._modal.show()


def _registry() -> Dict[str, Callable[[], E2EScenario]]:
    return {
        "e2e_flat_1000": lambda: E2EFlatChurn(1000),
        "e2e_list_10k_scroll": lambda: E2EListScroll(10000),
        "e2e_anim_100": lambda: E2EAnim(100),
        "e2e_mixed": lambda: E2EMixed(),
        "e2e_overlay_anim": lambda: E2EOverlayAnim(1000),
    }


SCENARIO_FACTORIES: Dict[str, Callable[[], E2EScenario]] = _registry()


def run_scenario(
    scenario: E2EScenario,
    duration: float,
    warmup: float,
    width: int,
    height: int,
) -> Dict[str, Any]:
    """运行单个端到端场景，返回结果字典。"""
    root = scenario.build()
    holder: Dict[str, Any] = {}

    def _finish(win: Window) -> None:
        # close() 会 reset perf_stats，必须在关闭前快照
        ps = win.perf_stats
        holder["perf_render"] = ps.get_render_summary()
        holder["perf_layout"] = ps.get_layout_summary()
        holder["perf_event"] = ps.get_event_summary()
        holder["perf_animation"] = ps.get_animation_summary()
        win.close()

    def _on_ready(win: Window) -> None:
        scenario.start(win, win.timer_manager)
        if warmup > 0:
            win.timer_manager.set_timer(win.perf_stats.reset, int(warmup * 1000))
        win.timer_manager.set_timer(lambda: _finish(win), int((warmup + duration) * 1000))

    win = Window(title=f"bench {scenario.name}", width=width, height=height, child=root, on_ready=_on_ready)
    renderer_name = type(win.renderer).__name__  # 实际生效渲染器（auto 可能回退，记录用于可比性核对）
    win.run(enable_perf_stats=True)

    return {
        "name": scenario.name,
        "description": scenario.description,
        "renderer": renderer_name,
        "warmup_s": warmup,
        "duration_s": duration,
        "perf_render": holder.get("perf_render", {}),
        "perf_layout": holder.get("perf_layout", {}),
        "perf_event": holder.get("perf_event", {}),
        "perf_animation": holder.get("perf_animation", {}),
    }


def _spawn_scenario(name: str, args: argparse.Namespace) -> Dict[str, Any]:
    """在独立子进程中运行单个场景（框架为单窗口架构，同进程二次 run() 不渲染）。"""
    fd, tmp_path = tempfile.mkstemp(prefix="lyncui_e2e_", suffix=".json")
    os.close(fd)
    cmd = [
        sys.executable,
        "-m",
        "benchmarks.bench_e2e",
        "--scenario",
        name,
        "--duration",
        str(args.duration),
        "--warmup",
        str(args.warmup),
        "--width",
        str(args.width),
        "--height",
        str(args.height),
        "--output",
        tmp_path,
    ]
    try:
        subprocess.run(cmd, check=True)
        payload = read_json(tmp_path)
        return payload["scenarios"][0]
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


def _print_scenario_result(result: Dict[str, Any]) -> None:
    render = result.get("perf_render", {})
    print(
        f"[e2e] {result['name']} ({result.get('renderer', '?')}): frames={render.get('frames', 0)}, "
        f"avg={render.get('avg_frame_time', 0):.2f}ms, "
        f"p95={render.get('p95_frame_time', 0):.2f}ms, "
        f"fps={render.get('fps', 0):.1f}"
    )


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Tier 2 Windows 端到端帧基准（LyncUI）")
    parser.add_argument("--scenario", default="all", help="场景名，或 all（默认）")
    parser.add_argument("--duration", type=float, default=10.0, help="测量时长秒数（默认 10）")
    parser.add_argument("--warmup", type=float, default=1.0, help="预热秒数（默认 1，预热后重置统计）")
    parser.add_argument("--width", type=int, default=1280, help="窗口逻辑宽度（默认 1280）")
    parser.add_argument("--height", type=int, default=800, help="窗口逻辑高度（默认 800）")
    parser.add_argument("--output", default=None, help="输出 JSON 路径（默认 benchmarks/results/e2e_<ts>.json）")
    parser.add_argument("--save-baseline", action="store_true", help=f"同时写入基线 {DEFAULT_BASELINE_PATH}")
    parser.add_argument("--list", action="store_true", help="列出可用场景后退出")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    enable_utf8_output()
    args = parse_args(argv)

    if args.list:
        for name, factory in SCENARIO_FACTORIES.items():
            print(f"{name:<24} {factory().description}")
        return 0

    names = list(SCENARIO_FACTORIES.keys()) if args.scenario == "all" else [s.strip() for s in args.scenario.split(",")]
    for name in names:
        if name not in SCENARIO_FACTORIES:
            raise KeyError(f"未知场景 '{name}'；可用：{', '.join(SCENARIO_FACTORIES.keys())}")

    results: List[Dict[str, Any]] = []
    if len(names) == 1:
        scenario = SCENARIO_FACTORIES[names[0]]()
        print(f"[e2e] {scenario.name}: {scenario.description} (duration={args.duration}s, warmup={args.warmup}s)")
        results.append(
            run_scenario(scenario, duration=args.duration, warmup=args.warmup, width=args.width, height=args.height)
        )
    else:
        # 单窗口架构：每个场景独立子进程，避免同进程二次 run() 不渲染
        for name in names:
            scenario = SCENARIO_FACTORIES[name]()
            print(f"[e2e] {scenario.name}: {scenario.description} (duration={args.duration}s, warmup={args.warmup}s)")
            results.append(_spawn_scenario(name, args))

    for result in results:
        _print_scenario_result(result)

    payload: Dict[str, Any] = {
        "tier": 2,
        "backend": "windows",
        "env": env_info("windows"),
        "config": {
            "width": args.width,
            "height": args.height,
            "duration_s": args.duration,
            "warmup_s": args.warmup,
        },
        "scenarios": results,
    }

    if args.output:
        output = args.output
    else:
        ts = time.strftime("%Y%m%d_%H%M%S")
        output = os.path.join("benchmarks", "results", f"e2e_{ts}.json")
    path = write_json(output, payload)

    if args.save_baseline:
        write_json(DEFAULT_BASELINE_PATH, payload)

    print()
    print(f"results -> {path}")
    if args.save_baseline:
        print(f"baseline -> {os.path.abspath(DEFAULT_BASELINE_PATH)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
