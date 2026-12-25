"""
性能统计工具 - 收集和分析各阶段的性能数据
"""

import math
from collections import defaultdict, deque
from typing import Any, DefaultDict, Deque, Dict, Optional, Sequence

from .logger import logger


class PerfStats:
    """性能统计数据收集器

    除 avg/min/max 外，还维护固定容量环形缓冲用于分位数（P50/P95/P99）计算，
    便于评估帧时间抖动（avg 无法反映卡顿尖峰）。
    """

    #: 分位数样本缓冲默认容量：容量满后丢弃最旧样本（分位数反映最近窗口）
    DEFAULT_PERCENTILE_BUFFER_SIZE = 4096

    def __init__(self, print_interval: int = 20, percentile_buffer_size: int = DEFAULT_PERCENTILE_BUFFER_SIZE):
        # 分位数样本（环形缓冲，内存有界）
        self._frame_samples: Deque[float] = deque(maxlen=percentile_buffer_size)
        self._layout_samples: Deque[float] = deque(maxlen=percentile_buffer_size)

        # 渲染统计
        self.render_stats: Dict[str, Any] = {
            "frame_count": 0,
            "total_time": 0.0,
            "min_time": float("inf"),
            "max_time": 0.0,
            "stages": defaultdict(lambda: {"total": 0.0, "count": 0, "min": float("inf"), "max": 0.0}),
        }

        # 布局统计
        self.layout_stats: Dict[str, Any] = {
            "layout_count": 0,
            "total_time": 0.0,
            "min_time": float("inf"),
            "max_time": 0.0,
            "components_layouted": 0,
        }

        # 事件处理统计
        self.event_stats: Dict[str, Any] = {
            "event_count": 0,
            "total_time": 0.0,
            "by_type": defaultdict(lambda: {"count": 0, "total_time": 0.0}),
        }

        # 动画统计
        self.animation_stats: Dict[str, Any] = {"frame_count": 0, "total_time": 0.0, "active_animations": 0}

        # 组件渲染统计（按类型）
        self._component_stats: DefaultDict[str, Dict[str, float]] = defaultdict(lambda: {"count": 0, "total": 0.0})

        # 帧统计输出控制
        self._print_interval = print_interval
        self._frame_count = 0

    def record_render_frame(
        self, frame_time: float, stages: Dict[str, float], component_times: Optional[Dict[str, Dict]] = None
    ):
        """记录一帧渲染数据

        ``stages["layout"]`` 大于 0 时同时采样布局耗时（仅实际发生布局的帧，
        重绘帧的 0 值不参与布局分位数，避免稀释"布局发生时的成本"）。
        """
        self.render_stats["frame_count"] += 1
        self.render_stats["total_time"] += frame_time
        self.render_stats["min_time"] = min(self.render_stats["min_time"], frame_time)
        self.render_stats["max_time"] = max(self.render_stats["max_time"], frame_time)
        self._frame_samples.append(frame_time)

        layout_time = stages.get("layout")
        if layout_time is not None and layout_time > 0:
            # 统一汇入布局统计：窗口路径只经 record_render_frame 上报布局 stage
            # （record_layout 为显式入口，二者应二选一，避免重复计数）
            self.layout_stats["layout_count"] += 1
            self.layout_stats["total_time"] += layout_time
            self.layout_stats["min_time"] = min(self.layout_stats["min_time"], layout_time)
            self.layout_stats["max_time"] = max(self.layout_stats["max_time"], layout_time)
            self._layout_samples.append(layout_time)

        for stage_name, stage_time in stages.items():
            stage = self.render_stats["stages"][stage_name]
            stage["total"] += stage_time
            stage["count"] += 1
            stage["min"] = min(stage["min"], stage_time)
            stage["max"] = max(stage["max"], stage_time)

        if component_times:
            for comp_type, stats in component_times.items():
                s = self._component_stats[comp_type]
                s["count"] += stats["count"]
                s["total"] += stats["total"]

    def record_layout(self, layout_time: float, component_count: int = 1):
        """记录布局计算数据"""
        self.layout_stats["layout_count"] += 1
        self.layout_stats["total_time"] += layout_time
        self.layout_stats["min_time"] = min(self.layout_stats["min_time"], layout_time)
        self.layout_stats["max_time"] = max(self.layout_stats["max_time"], layout_time)
        self.layout_stats["components_layouted"] += component_count
        self._layout_samples.append(layout_time)

    @staticmethod
    def _percentile(samples: Sequence[float], q: float) -> float:
        """线性插值分位数（与 numpy.percentile 默认 'linear' 方法一致）。

        Args:
            samples: 样本序列（空序列返回 0.0）
            q: 分位点，0.0 ~ 1.0（如 0.95 表示 P95）
        """
        if not samples:
            return 0.0
        ordered = sorted(samples)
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

    def record_event(self, event_type: str, handle_time: float):
        """记录事件处理数据"""
        self.event_stats["event_count"] += 1
        self.event_stats["total_time"] += handle_time

        event_type_stats = self.event_stats["by_type"][event_type]
        event_type_stats["count"] += 1
        event_type_stats["total_time"] += handle_time

    def record_animation_frame(self, frame_time: float, active_count: int):
        """记录动画更新数据"""
        self.animation_stats["frame_count"] += 1
        self.animation_stats["total_time"] += frame_time
        self.animation_stats["active_animations"] = active_count

    def print_frame_report(self, timings: Dict[str, float], component_times: Optional[Dict[str, Dict]] = None):
        """打印当前帧的性能报告（按 print_interval 频率输出，防止刷屏）

        Args:
            timings: 当前帧各阶段耗时
            component_times: 各组件类型的渲染统计
        """
        self._frame_count += 1
        if self._frame_count % self._print_interval != 0:
            return

        render_count = timings.get("render_count", 0)
        logger.debug("=" * 60)
        logger.debug("Render perf analysis (Frame #%s)", self._frame_count)
        logger.debug("=" * 60)
        logger.debug("  get_window_size:  %7.2fms", timings.get("get_window_size", 0))
        logger.debug("  begin_paint:      %7.2fms", timings.get("begin_paint", 0))
        logger.debug("  clear_background: %7.2fms", timings.get("clear_background", 0))
        logger.debug("  layout:           %7.2fms", timings.get("layout", 0))
        logger.debug("  render_components(%3d): %7.2fms", render_count, timings.get("render_components", 0))
        logger.debug("  end_paint:        %7.2fms", timings.get("end_paint", 0))
        logger.debug("-" * 50)
        logger.debug("  total:            %7.2fms", timings.get("total", 0))
        logger.debug("  theoretical FPS:  %7.1f", 1000 / max(timings.get("total", 1), 0.01))
        logger.debug("=" * 60)

        if component_times:
            logger.debug("\n  📦 组件渲染详情 (%s个组件):", render_count)
            for comp_type, stats in sorted(component_times.items(), key=lambda x: x[1]["total"], reverse=True):
                avg = stats["total"] / stats["count"] if stats["count"] > 0 else 0
                logger.debug(
                    "    %20s: count=%3d, total=%7.2fms, avg=%6.2fms", comp_type, stats["count"], stats["total"], avg
                )

    def get_render_summary(self) -> Dict:
        """获取渲染性能摘要"""
        if self.render_stats["frame_count"] == 0:
            return {}

        avg_time = self.render_stats["total_time"] / self.render_stats["frame_count"]
        fps = 1000.0 / avg_time if avg_time > 0 else 0

        return {
            "frames": self.render_stats["frame_count"],
            "avg_frame_time": avg_time,
            "min_frame_time": self.render_stats["min_time"],
            "max_frame_time": self.render_stats["max_time"],
            "p50_frame_time": self._percentile(self._frame_samples, 0.50),
            "p95_frame_time": self._percentile(self._frame_samples, 0.95),
            "p99_frame_time": self._percentile(self._frame_samples, 0.99),
            "fps": fps,
            "stages": {
                name: {
                    "avg": stats["total"] / stats["count"] if stats["count"] > 0 else 0,
                    "min": stats["min"],
                    "max": stats["max"],
                    "total": stats["total"],
                }
                for name, stats in self.render_stats["stages"].items()
            },
        }

    def get_layout_summary(self) -> Dict:
        """获取布局性能摘要"""
        if self.layout_stats["layout_count"] == 0:
            return {}

        avg_time = self.layout_stats["total_time"] / self.layout_stats["layout_count"]

        return {
            "layout_count": self.layout_stats["layout_count"],
            "avg_layout_time": avg_time,
            "min_layout_time": self.layout_stats["min_time"],
            "max_layout_time": self.layout_stats["max_time"],
            "p50_layout_time": self._percentile(self._layout_samples, 0.50),
            "p95_layout_time": self._percentile(self._layout_samples, 0.95),
            "p99_layout_time": self._percentile(self._layout_samples, 0.99),
            "total_layout_time": self.layout_stats["total_time"],
            "components_layouted": self.layout_stats["components_layouted"],
        }

    def get_event_summary(self) -> Dict:
        """获取事件处理性能摘要"""
        if self.event_stats["event_count"] == 0:
            return {}

        avg_time = self.event_stats["total_time"] / self.event_stats["event_count"]

        return {
            "event_count": self.event_stats["event_count"],
            "avg_event_time": avg_time,
            "total_event_time": self.event_stats["total_time"],
            "by_type": {
                event_type: {
                    "count": stats["count"],
                    "avg_time": stats["total_time"] / stats["count"] if stats["count"] > 0 else 0,
                    "total_time": stats["total_time"],
                }
                for event_type, stats in self.event_stats["by_type"].items()
            },
        }

    def get_animation_summary(self) -> Dict:
        """获取动画性能摘要"""
        if self.animation_stats["frame_count"] == 0:
            return {}

        avg_time = self.animation_stats["total_time"] / self.animation_stats["frame_count"]

        return {
            "animation_frames": self.animation_stats["frame_count"],
            "avg_update_time": avg_time,
            "total_animation_time": self.animation_stats["total_time"],
            "current_active": self.animation_stats["active_animations"],
        }

    def print_full_report(self):
        """打印完整的性能报告"""
        logger.debug("=" * 60)
        logger.debug("Full Performance Report")

        render_summary = self.get_render_summary()
        if render_summary:
            logger.debug("Render Performance:")
            logger.debug("  frames:        %8d", render_summary["frames"])
            logger.debug("  avg frame:     %7.2fms", render_summary["avg_frame_time"])
            logger.debug("  p50 frame:     %7.2fms", render_summary["p50_frame_time"])
            logger.debug("  p95 frame:     %7.2fms", render_summary["p95_frame_time"])
            logger.debug("  p99 frame:     %7.2fms", render_summary["p99_frame_time"])
            logger.debug("  min frame:     %7.2fms", render_summary["min_frame_time"])
            logger.debug("  max frame:     %7.2fms", render_summary["max_frame_time"])
            logger.debug("  avg FPS:       %7.1f", render_summary["fps"])

            if render_summary.get("stages"):
                logger.debug("  Stage breakdown:")
                for stage_name, stage_stats in render_summary["stages"].items():
                    logger.debug(
                        "    %20s: avg=%6.2fms, min=%6.2fms, max=%6.2fms",
                        stage_name,
                        stage_stats["avg"],
                        stage_stats["min"],
                        stage_stats["max"],
                    )

            if self._component_stats:
                logger.debug("  Component render totals:")
                for comp_type, stats in sorted(
                    self._component_stats.items(), key=lambda x: x[1]["total"], reverse=True
                ):
                    avg = stats["total"] / stats["count"] if stats["count"] > 0 else 0
                    logger.debug(
                        "    %20s: count=%5d, total=%8.2fms, avg=%6.2fms",
                        comp_type,
                        stats["count"],
                        stats["total"],
                        avg,
                    )

        layout_summary = self.get_layout_summary()
        if layout_summary:
            logger.debug("Layout Performance:")
            logger.debug("  layout count:  %8d", layout_summary["layout_count"])
            logger.debug("  avg layout:    %7.2fms", layout_summary["avg_layout_time"])
            logger.debug("  p95 layout:    %7.2fms", layout_summary["p95_layout_time"])
            logger.debug("  min layout:    %7.2fms", layout_summary["min_layout_time"])
            logger.debug("  max layout:    %7.2fms", layout_summary["max_layout_time"])
            logger.debug("  total layout:  %7.2fms", layout_summary["total_layout_time"])
            logger.debug("  components:    %8d", layout_summary["components_layouted"])

        event_summary = self.get_event_summary()
        if event_summary:
            logger.debug("Event Performance:")
            logger.debug("  event count:   %8d", event_summary["event_count"])
            logger.debug("  avg event:     %7.2fms", event_summary["avg_event_time"])
            logger.debug("  total event:   %7.2fms", event_summary["total_event_time"])

            if event_summary.get("by_type"):
                logger.debug("  By event type:")
                for event_type, type_stats in sorted(
                    event_summary["by_type"].items(), key=lambda x: x[1]["total_time"], reverse=True
                ):
                    logger.debug(
                        "    %20s: count=%4d, avg=%6.2fms, total=%7.2fms",
                        event_type,
                        type_stats["count"],
                        type_stats["avg_time"],
                        type_stats["total_time"],
                    )

        anim_summary = self.get_animation_summary()
        if anim_summary:
            logger.debug("Animation Performance:")
            logger.debug("  anim frames:   %8d", anim_summary["animation_frames"])
            logger.debug("  avg update:    %7.2fms", anim_summary["avg_update_time"])
            logger.debug("  total anim:    %7.2fms", anim_summary["total_animation_time"])
            logger.debug("  active anims:  %8d", anim_summary["current_active"])

        logger.debug("=" * 60)

    def reset(self):
        """重置所有统计数据"""
        self._component_stats.clear()
        self._frame_samples.clear()
        self._layout_samples.clear()
        self._frame_count = 0
        self.render_stats["stages"].clear()
        self.event_stats["by_type"].clear()
        self.render_stats["frame_count"] = 0
        self.render_stats["total_time"] = 0.0
        self.render_stats["min_time"] = float("inf")
        self.render_stats["max_time"] = 0.0
        self.layout_stats["layout_count"] = 0
        self.layout_stats["total_time"] = 0.0
        self.layout_stats["min_time"] = float("inf")
        self.layout_stats["max_time"] = 0.0
        self.layout_stats["components_layouted"] = 0
        self.event_stats["event_count"] = 0
        self.event_stats["total_time"] = 0.0
        self.animation_stats["frame_count"] = 0
        self.animation_stats["total_time"] = 0.0
        self.animation_stats["active_animations"] = 0


# 注意：不再提供模块级全局单例 get_perf_stats()。
# PerfStats 由 Window 在 enable_perf_stats=True 时实例化（self.perf_stats）。
# 每个窗口拥有独立的统计实例，避免多窗口数据混淆。
