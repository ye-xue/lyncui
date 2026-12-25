"""PerformanceOverlay —— 窗口实时性能浮层（FPS 波动图 + 帧耗时）。

数据源是 ``Window.frame_metrics``（按需开启的轻量帧节奏采样；浮层显示期间
通过 ``_perf_probe_count`` 自动开启，隐藏后关闭），本组件只负责：

- 可见时驱动连续帧（``Animatable`` + 每帧 ``request_repaint``），这样测到的
  FPS 是"窗口真实能达到的帧率"，而不是浮层自身 10Hz 刷新抽样的假值；
- 每 100ms 取一次 ``FrameSnapshot`` 并写入 5 秒环形历史（帧率波动图）；
- 绘制 FPS / FRAME / CPU / P95 / JANK 与右上角关闭按钮。

使用 ``window.perf_overlay.show()``（推荐）或直接声明组件：

    overlay = PerformanceOverlay(corner="topRight")
    window.show_overlay(overlay, layer="tooltip")

分层渲染（DComp）下，浮层是独立视觉组：连续帧只重绘浮层自身，不会整窗重绘；
单层后端（D2D）仍会整窗重绘——这是实时 FPS 观测的固有成本，仅在浮层显示期间发生。
"""

import time
from collections import deque
from typing import Callable, Deque, Optional, Tuple, Union

from ...core import Font, Rect
from ...core.animation import Animatable, AnimationFrame
from ...core.frame_metrics import FrameMetrics, FrameSnapshot
from ...core.logger import logger
from ...theme import theme_manager
from .._metrics import perf_overlay_metrics
from ..attributes import reactive_attr
from ..core import BoxConstraints
from ..display.close_button import CloseButton
from ..enums import PerfOverlayCorner
from ..overlay.component import OverlayComponent
from ..overlay.placement import OverlayPlacement, OverlaySide
from ._shadow import paint_shadow_group, shadow_group_bounds


class PerformanceOverlay(OverlayComponent, Animatable):
    """实时性能浮层（FPS 波动图 + 帧耗时明细）。

    Args:
        corner: 停靠角（``PerfOverlayCorner`` 或字符串；默认 ``topRight``）。
        target_fps: 目标帧率（None = 自动读取窗口刷新率，失败回退 60）。
        on_close: 点击关闭按钮后的回调（无参数）。

    属性均可运行期赋值：``corner`` / ``target_fps`` / ``on_close``。

    关闭件：通用 CloseButton（命中 ≥24×24、hover / 按下反馈、可聚焦 + 统一焦点环、
    Enter / Space 关闭，F-PERF-01）。
    """

    #: 放置层（tooltip 无 barrier / focus trap，不阻断内容交互）
    default_layer = "tooltip"

    #: 历史采样间隔（秒）与点数（100ms × 50 = 5 秒波动图）
    SAMPLE_INTERVAL_SECONDS = 0.1
    HISTORY_POINTS = 50
    #: 明细行数（每行两列）
    DETAIL_ROWS = 6

    #: 关闭回调（无渲染影响）
    on_close: Optional[Callable] = reactive_attr(default=None, invalidates=None)

    def __init__(
        self,
        corner: Union[PerfOverlayCorner, str] = PerfOverlayCorner.TOP_RIGHT,
        target_fps: Optional[int] = None,
        on_close: Optional[Callable] = None,
        **kwargs,
    ):
        super().__init__(**kwargs)

        # 帧采样状态 / 放置状态
        self._corner = PerfOverlayCorner.TOP_RIGHT
        self._target_fps: Optional[int] = None
        self.overlay_placement: Optional[OverlayPlacement] = None
        self._snapshot = FrameSnapshot.empty(60)
        self._history: Deque[Optional[float]] = deque(
            [None] * self.HISTORY_POINTS, maxlen=self.HISTORY_POINTS
        )
        self._last_sample_at: Optional[float] = None
        self._sampled_once = False
        self._animation_registered = False
        self._probe_acquired = False
        self._close_button: Optional[CloseButton] = None

        # 运行期指标（每 100ms 随快照采样一次）
        self._active_animations = 0
        self._layers = 1
        self._queue_size = 0

        # 注入取样时钟（测试可替换）；生产路径只用生产时钟
        self._clock = time.perf_counter

        self.corner = self.convert_enum(corner, PerfOverlayCorner)
        if self.overlay_placement is None:
            self.overlay_placement = self._build_placement()
        self.target_fps = target_fps
        self.on_close = on_close

        # 关闭件：通用 CloseButton（命中 / 焦点 / hover / 按下 / Enter-Space 自管）
        close_button = CloseButton(
            size=float(perf_overlay_metrics()["close_size"]),
            box_size=float(perf_overlay_metrics()["close_size"]),
            owner=self,
            on_click=lambda event: self._close(),
        )
        self._close_button = close_button
        self.add_child(close_button)

    # ==================== 属性 ====================

    @property
    def corner(self) -> PerfOverlayCorner:
        """停靠角（窗口 resize / 目标变化后自动重新解析位置）。"""
        return self._corner

    @corner.setter
    def corner(self, value: Union[PerfOverlayCorner, str]):
        corner = self.convert_enum(value, PerfOverlayCorner)
        if getattr(self, "_corner", None) == corner:
            return
        self._corner = corner
        self.overlay_placement = self._build_placement()
        if getattr(self, "_is_mounted", False):
            from ..overlay.host import OverlayHost

            host = OverlayHost.of(self) or self._host_from_parent_chain()
            if host is not None and host.is_overlay_component(self):
                # 重入 adopt 只同步条目元数据（placement）并重排该条目
                host.adopt(
                    self,
                    layer=self.effective_layer,
                    placement=self.overlay_placement,
                    show=self.visible,
                )
        self.request_layout()

    @property
    def target_fps(self) -> Optional[int]:
        """目标帧率覆盖（None = 自动读取显示器刷新率）。"""
        return self._target_fps

    @target_fps.setter
    def target_fps(self, value: Optional[int]):
        if value is not None:
            value = int(value)
            if value <= 0 or value > 1000:
                raise ValueError("target_fps must be in 1..1000")
        if self._target_fps == value:
            return
        self._target_fps = value
        self._sync_target_fps()
        self._snapshot = FrameSnapshot.empty(self._current_target_fps())
        self.request_repaint()

    # ==================== 放置（窗口四角） ====================

    def _build_placement(self) -> OverlayPlacement:
        side = self._corner_side(self._corner)
        # 顶边角用 LEFT/RIGHT 只做水平展开，垂直对齐 start；
        # 底边角用 TOP 向上展开，右侧角把交叉轴对齐到 end（面板右边贴角）。
        align = "end" if self._corner is PerfOverlayCorner.BOTTOM_RIGHT else "start"
        return OverlayPlacement(
            anchor=None,
            preferred_side=side,
            margin=0.0,
            cross_axis_align=align,
            anchor_rect_provider=self._corner_anchor_rect,
        )

    @staticmethod
    def _corner_side(corner: PerfOverlayCorner) -> OverlaySide:
        """锚点放在角内侧，面板朝窗口内部展开。"""
        if corner is PerfOverlayCorner.TOP_RIGHT:
            return OverlaySide.LEFT
        if corner is PerfOverlayCorner.TOP_LEFT:
            return OverlaySide.RIGHT
        # 底边两个角都用 TOP 向上展开，避免依赖 clamp 夹取导致底边距为 0
        return OverlaySide.TOP

    def _corner_anchor_rect(self) -> Optional[Tuple[float, float, float, float]]:
        """返回停靠角的零尺寸锚点（窗口坐标；未挂载时返回 None）。"""
        window = self.get_root_window()
        if window is None:
            return None
        margin = float(perf_overlay_metrics()["corner_margin"])
        width = float(window.width)
        height = float(window.height)
        if self._corner in (PerfOverlayCorner.TOP_LEFT, PerfOverlayCorner.TOP_RIGHT):
            y = margin
        else:
            y = height - margin
        if self._corner in (PerfOverlayCorner.TOP_LEFT, PerfOverlayCorner.BOTTOM_LEFT):
            x = margin
        else:
            x = width - margin
        return (x, y, 0.0, 0.0)

    # ==================== 数据采样 ====================

    @property
    def snapshot(self) -> FrameSnapshot:
        """最近一次采样的帧统计快照（只读；首帧前为空快照）。"""
        return self._snapshot

    def _frame_metrics(self) -> Optional[FrameMetrics]:
        window = self.get_root_window()
        metrics = getattr(window, "frame_metrics", None)
        return metrics if isinstance(metrics, FrameMetrics) else None

    def _current_target_fps(self) -> int:
        if self._target_fps is not None:
            return self._target_fps
        metrics = self._frame_metrics()
        if metrics is not None:
            return int(metrics.target_fps)
        return 60

    def _sync_target_fps(self) -> None:
        """把窗口刷新率（或显式覆盖）同步给 FrameMetrics。"""
        target = self._target_fps
        if target is None:
            window = self.get_root_window()
            rate = 0
            if window is not None:
                try:
                    rate = int(window.get_refresh_rate())
                except Exception:  # pragma: no cover - 平台查询失败仅影响目标值
                    logger.debug("PerformanceOverlay: get_refresh_rate failed", exc_info=True)
                    rate = 0
            target = rate if 1 < rate <= 500 else 60
        metrics = self._frame_metrics()
        if metrics is not None:
            metrics.set_target_fps(target)

    def _acquire_probe(self) -> None:
        """显示期间开启分阶段计时（布局 / 绘制 / 事件）；引用计数由 Window 管理。"""
        if self._probe_acquired:
            return
        window = self.get_root_window()
        begin = getattr(window, "_begin_perf_probe", None)
        if begin is not None:
            begin()
            self._probe_acquired = True

    def _release_probe(self) -> None:
        if not self._probe_acquired:
            return
        self._probe_acquired = False
        window = self.get_root_window()
        end = getattr(window, "_end_perf_probe", None)
        if end is not None:
            end()

    def _sample_runtime_metrics(self) -> None:
        """采样动画数 / 视觉层数 / 事件队列长度（10Hz，成本可忽略）。"""
        window = self.get_root_window()
        if window is None:
            return
        manager = getattr(window, "animation_manager", None)
        if manager is not None:
            self._active_animations = int(manager.get_active_count())
        self._layers = 1 + len(getattr(window, "overlays", ()))
        event_loop = getattr(window, "event_loop", None)
        if event_loop is not None:
            try:
                self._queue_size = int(event_loop.get_stats().get("queue_size", 0))
            except Exception:  # pragma: no cover - 自定义 EventLoop 可能不提供统计
                logger.debug("PerformanceOverlay: event_loop.get_stats failed", exc_info=True)
                self._queue_size = 0

    def restart_sampling(self) -> None:
        """清空历史并从当前时刻重新采样（每次显示时调用）。"""
        metrics = self._frame_metrics()
        if metrics is not None:
            metrics.reset()
        self._sync_target_fps()
        self._snapshot = FrameSnapshot.empty(self._current_target_fps())
        self._history.clear()
        self._history.extend([None] * self.HISTORY_POINTS)
        self._last_sample_at = None
        self._sampled_once = False
        self._active_animations = 0
        self._layers = 1
        self._queue_size = 0
        self.request_repaint()

    def on_animation_frame(self, frame: AnimationFrame):
        if not self.visible:
            return
        # 性能浮层属于性能统计场景，允许直接使用 perf_counter（AGENTS §8.4）。
        now = self._clock()
        last = self._last_sample_at
        if last is None or (now - last) >= self.SAMPLE_INTERVAL_SECONDS:
            self._last_sample_at = now
            metrics = self._frame_metrics()
            if metrics is not None:
                # 可见期间本就应持续出帧：长间隔按卡顿处理（而不是空闲留白），
                # 这样 UI 线程冻结后波动图会画出一次 0 FPS 下探。
                self._snapshot = metrics.snapshot(now=now, idle_as_stall=self._sampled_once)
                self._history.append(None if self._snapshot.idle else self._snapshot.fps)
                if not self._snapshot.idle:
                    self._sampled_once = True
                self._sample_runtime_metrics()
        # 逐帧声明失效：驱动连续帧测量并保证分层渲染下浮层视觉组保持脏。
        self.request_repaint()

    def is_animation_active(self) -> bool:
        return self._animation_registered

    def is_animation_paused(self) -> bool:
        """隐藏时暂停推进（注册关系保留，再次 show 后自动续跑）。"""
        return not self.visible

    def _register_animation(self) -> None:
        if self._animation_registered:
            return
        window = self.get_root_window()
        manager = getattr(window, "animation_manager", None)
        if manager is None:
            return
        self._animation_registered = True
        manager.register(self)

    def _unregister_animation(self) -> None:
        if not self._animation_registered:
            return
        self._animation_registered = False
        window = self.get_root_window()
        manager = getattr(window, "animation_manager", None)
        if manager is not None:
            manager.unregister(self)

    # ==================== 生命周期 ====================

    def on_mount(self):
        super().on_mount()
        if self.visible:
            self._acquire_probe()
        self.restart_sampling()
        self._register_animation()

    def on_unmount(self):
        self._release_probe()
        self._unregister_animation()
        super().on_unmount()

    def _on_show(self):
        self._acquire_probe()
        self.restart_sampling()

    def _on_hide(self):
        self._release_probe()
        if self._close_button is not None:
            self._close_button._reset_interaction_state()

    # ==================== 布局 ====================

    def get_preferred_size(self) -> Tuple[float, float]:
        metrics = perf_overlay_metrics()
        return (float(metrics["width"]), self._content_height())

    def _content_height(self) -> float:
        metrics = perf_overlay_metrics()
        padding = float(metrics["padding"])
        return (
            padding * 2
            + float(metrics["header_height"])
            + float(metrics["content_gap"]) * 3
            + float(metrics["fps_row_height"])
            + float(metrics["chart_height"])
            + float(metrics["row_height"]) * self.DETAIL_ROWS
            + float(metrics["row_gap"]) * (self.DETAIL_ROWS - 1)
        )

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        width, height = self.get_preferred_size()
        width, height = constraints.constrain(width, height)
        self.set_bounds_internal(self.offset_x, self.offset_y, width, height)
        button = self._close_button
        if button is not None:
            self._sync_close_button_style()
            visual = self._close_visual_rect()
            btn_w, btn_h = button.layout(BoxConstraints.tight(visual.width, visual.height))
            button.set_bounds_internal(visual.x, visual.y, btn_w, btn_h)
        return (width, height)

    # ==================== 关闭件几何 / 命中 ====================

    def _close_visual_rect(self) -> Rect:
        metrics = perf_overlay_metrics()
        size = float(metrics["close_size"])
        padding = float(metrics["padding"])
        header_height = float(metrics["header_height"])
        return Rect(
            self.width - padding - size,
            padding + (header_height - size) / 2.0,
            size,
            size,
        )

    def _close_hit_rect(self) -> Rect:
        """关闭件命中矩形：视觉矩形外扩到 ≥24×24（视觉 / 布局不变，AGENTS §18）。"""
        button = self._close_button
        if button is not None and button.width > 0:
            hx, hy, hw, hh = button._hit_rect()
            return Rect(button.offset_x + hx, button.offset_y + hy, hw, hh)
        visual = self._close_visual_rect()
        return Rect(visual.x, visual.y, visual.width, visual.height)

    def _sync_close_button_style(self) -> None:
        """关闭件按当前主题同步尺寸 / 中性阶状态色（不缓存主题快照）。"""
        button = self._close_button
        if button is None:
            return
        theme = theme_manager.current_theme
        close_size = float(perf_overlay_metrics()["close_size"])
        button.size = close_size
        button.box_size = close_size
        button.color = theme.text_tertiary
        button.hover_color = theme.text_secondary
        button.active_color = theme.text
        button.disabled_color = theme.text_disabled

    def find_component_at(self, x: float, y: float):
        if not self.visible or not self.contains_point(x, y):
            return None
        button = self._close_button
        if button is not None:
            hit = button.find_component_at(x - button.offset_x, y - button.offset_y)
            if hit is not None and hit is button:
                return hit
        return self

    def _close(self) -> None:
        if self.disabled:
            return
        self.hide()
        callback = self.on_close
        if callback is not None:
            callback()

    # ==================== 绘制 ====================

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """阴影绘制在布局矩形之外，返回包含阴影的保守边界（AGENTS §18）。"""
        return shadow_group_bounds(self.width, self.height)

    def _fps_color(self, fps: float, target_fps: int):
        theme = theme_manager.current_theme
        ratio = fps / target_fps if target_fps > 0 else 0.0
        if ratio >= 0.9:
            return theme.success
        if ratio >= 0.6:
            return theme.warning
        return theme.error

    def _draw_text(self, context, text: str, x: float, y: float, font: Font, color):
        _, text_height = context.measure_text(text, font)
        # +1px 抵消平台层 int(宽度) 截断（避免浮点测量值把最后一列字形裁掉）
        context.draw_text(text, Rect(x, y, max(0.0, self.width - x) + 1.0, text_height), font, color)

    def _draw_text_centered(self, context, text: str, x: float, row_y: float, row_h: float, font: Font, color):
        _, text_height = context.measure_text(text, font)
        self._draw_text(context, text, x, row_y + (row_h - text_height) / 2.0, font, color)

    def _draw_text_right(self, context, text: str, right_x: float, row_y: float, row_h: float, font: Font, color):
        text_width, text_height = context.measure_text(text, font)
        context.draw_text(
            text,
            Rect(right_x - text_width, row_y + (row_h - text_height) / 2.0, text_width + 1.0, text_height),
            font,
            color,
        )

    def _draw_label_value(
        self,
        context,
        x: float,
        y: float,
        width: float,
        height: float,
        label: str,
        value: str,
        label_font: Font,
        value_font: Font,
        value_color,
    ) -> None:
        self._draw_text_centered(context, label, x, y, height, label_font, theme_manager.current_theme.text_tertiary)
        self._draw_text_right(context, value, x + width, y, height, value_font, value_color)

    def render(self, context):
        theme = theme_manager.current_theme
        metrics = perf_overlay_metrics()
        snapshot = self._snapshot

        padding = float(metrics["padding"])
        header_height = float(metrics["header_height"])
        content_gap = float(metrics["content_gap"])
        close_size = float(metrics["close_size"])
        body_width = max(0.0, self.width - padding * 2)
        radius = float(theme.border_radius_lg)

        # ── 面板与阴影 ──
        # 表面语言 = bg_elevated + 次级阴影 + 表面圆角（offset/blur 取主题同档令牌）
        paint_shadow_group(context, Rect(0.0, 0.0, self.width, self.height), radius)
        context.draw_rectangle(
            Rect(0.0, 0.0, self.width, self.height),
            fill_color=theme.bg_elevated,
            border_color=None,
            radius=radius,
        )

        title_font = Font(size=theme.font_size_sm, weight=theme_manager.current_theme.font_weight_strong)
        # 指标标签 / 值 12（§4.3：标签 12/400）、10 仅保留给 HUD 次级信息（目标 Hz / FPS 后缀）
        micro_font = Font(size=theme.font_size_xs, weight=theme_manager.current_theme.font_weight_normal)
        label_font = Font(size=theme.font_size_sm, weight=theme_manager.current_theme.font_weight_normal)
        value_font = Font(
            size=theme.font_size_sm,
            weight=theme_manager.current_theme.font_weight_strong,
            tabular=True,
        )

        # ── header：标题 / 目标刷新率 / 关闭按钮 ──
        self._draw_text_centered(context, "PERF", padding, padding, header_height, title_font, theme.text_secondary)
        target_text = "%d Hz" % snapshot.target_fps
        target_right = self.width - padding - close_size - float(theme.spacing_xxs)
        self._draw_text_right(
            context, target_text, target_right, padding, header_height, micro_font, theme.text_tertiary
        )
        # 关闭件：统一 CloseButton（绘制其背景 / 图标 / 焦点环）
        button = self._close_button
        if button is not None:
            button.paint(context)

        # ── FPS 主数值 ──
        fps_y = padding + header_height + content_gap
        fps_row_height = float(metrics["fps_row_height"])
        fps_font = Font(
            size=theme.font_size_xxl,
            weight=theme_manager.current_theme.font_weight_strong,
            tabular=True,
        )
        fps_value = "--" if snapshot.samples == 0 else "%.1f" % snapshot.fps
        if snapshot.idle:
            fps_color = theme.text_tertiary
        else:
            fps_color = self._fps_color(snapshot.fps, snapshot.target_fps)
        fps_width, fps_height = context.measure_text(fps_value, fps_font)
        # 固定数字槽宽（"000.0"）：FPS 位数变化时单位标签不左右跳动
        fps_slot_width, _ = context.measure_text("000.0", fps_font)
        context.draw_text(
            fps_value,
            Rect(padding, fps_y + (fps_row_height - fps_height) / 2.0, max(fps_width, fps_slot_width) + 1.0, fps_height),
            fps_font,
            fps_color,
        )
        self._draw_text_centered(
            context,
            "FPS",
            padding + max(fps_width, fps_slot_width) + float(theme.spacing_xxs),
            fps_y,
            fps_row_height,
            micro_font,
            theme.text_tertiary,
        )
        self._draw_text_right(
            context,
            "/%d" % snapshot.target_fps,
            self.width - padding,
            fps_y,
            fps_row_height,
            micro_font,
            theme.text_tertiary,
        )

        # ── 帧率波动图 ──
        chart_y = fps_y + fps_row_height + content_gap
        chart_height = float(metrics["chart_height"])
        context.draw_rectangle(
            Rect(padding, chart_y, body_width, chart_height),
            fill_color=theme.bg_layout,
            radius=float(theme.border_radius_sm),
        )
        self._draw_fps_bars(context, padding, chart_y, body_width, chart_height, snapshot)

        # 目标线 / 半程参考线绘制在柱形之上，保证可读
        context.draw_line(
            padding,
            chart_y + 0.5,
            padding + body_width,
            chart_y + 0.5,
            theme.border,
            1.0,
        )
        context.draw_line(
            padding,
            chart_y + chart_height / 2.0,
            padding + body_width,
            chart_y + chart_height / 2.0,
            theme.border_secondary,
            1.0,
        )

        # ── 明细（两列两行） ──
        detail_y = chart_y + chart_height + content_gap
        row_height = float(metrics["row_height"])
        row_gap = float(metrics["row_gap"])
        column_width = max(0.0, (body_width - content_gap) / 2.0)
        right_x = padding + column_width + content_gap
        jank_color = theme.warning if snapshot.jank_count > 0 else theme.text_tertiary
        drop_color = theme.warning if snapshot.dropped_frames > 0 else theme.text_tertiary
        text_color = theme.text
        # 无样本时 FPS 已显示「--」，明细同样不得显示 0.0 ms（会误导为真实测量值）
        has_samples = snapshot.samples > 0

        def _ms(value: float) -> str:
            return "%.1f ms" % value if has_samples else "--"

        def _count(value: object) -> str:
            return str(value) if has_samples else "--"

        rows = [
            (
                ("FRAME", _ms(snapshot.frame_time_ms), text_color),
                ("CPU", _ms(snapshot.p50_ms), text_color),
            ),
            (
                ("LAYOUT", _ms(snapshot.layout_p50_ms), text_color),
                ("DRAW", _ms(snapshot.render_p50_ms), text_color),
            ),
            (
                ("EVENT", _ms(snapshot.event_p50_ms), text_color),
                ("EVT/s", ("%d/s" % int(round(snapshot.event_rate))) if has_samples else "--", text_color),
            ),
            (
                ("ANIM", str(self._active_animations), text_color),
                ("LAYERS", str(self._layers), text_color),
            ),
            (
                ("P95", _ms(snapshot.p95_ms), text_color),
                ("JANK", _count(snapshot.jank_count), jank_color),
            ),
            (
                ("DROP", _count(snapshot.dropped_frames), drop_color),
                ("QUEUE", str(self._queue_size), text_color),
            ),
        ]
        for row_index, (left, right) in enumerate(rows):
            row_y = detail_y + row_index * (row_height + row_gap)
            self._draw_label_value(
                context,
                padding,
                row_y,
                column_width,
                row_height,
                left[0],
                left[1],
                label_font,
                value_font,
                left[2],
            )
            self._draw_label_value(
                context,
                right_x,
                row_y,
                column_width,
                row_height,
                right[0],
                right[1],
                label_font,
                value_font,
                right[2],
            )

    def _draw_fps_bars(self, context, x: float, y: float, width: float, height: float, snapshot: FrameSnapshot) -> None:
        """把最近 5 秒的 FPS 历史画成等宽柱状波动图。"""
        metrics = perf_overlay_metrics()
        gap = float(metrics["chart_bar_gap"])
        slot = width / float(self.HISTORY_POINTS)
        bar_width = max(1.0, slot - gap)
        target = max(1, snapshot.target_fps)
        radius = float(theme_manager.current_theme.border_radius_xs)
        for index, fps in enumerate(self._history):
            if fps is None:
                continue
            ratio = max(0.0, min(1.0, fps / float(target)))
            bar_height = max(1.0, height * ratio)
            color = self._fps_color(fps, target)
            context.draw_rectangle(
                Rect(
                    x + index * slot + gap / 2.0,
                    y + height - bar_height,
                    bar_width,
                    bar_height,
                ),
                fill_color=color.with_alpha(190),
                radius=min(radius, bar_width / 2.0),
            )


__all__ = ["PerformanceOverlay"]
