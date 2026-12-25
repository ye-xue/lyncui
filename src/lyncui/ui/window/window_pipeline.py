"""Window 渲染管线（T4.1 拆分）

承载帧绘制主流程：分层视觉组声明（视觉组 = 内容区 + 每个活动浮层条目）、
组件→视觉组脏区归因、单层/分层绘制循环、帧循环挂起/恢复。层的表面生命周期、
脏状态合并与重绘调度仍由渲染器（平台层）统一管理；本类只按渲染器协议驱动。

``Window`` 保留 ``_on_paint`` / ``request_repaint_from`` /
``request_layout_from`` / ``_layer_dirty_reports`` 等入口（薄委托），
帧调度标志与脏标记仍存放在窗口上（组件通过 ``Window`` 读写）。
"""

import time
from typing import TYPE_CHECKING, Any, List, Optional

from ...core import Color, Rect
from ...core.logger import logger
from ...platform import BASE_LAYER
from ..core import BoxConstraints, Component
from ..overlay import BaseLayer, OverlayHost, OverlayLayer

if TYPE_CHECKING:
    from .window import Window


class WindowRenderPipeline:
    """帧绘制与脏区归因（持有窗口引用；不拥有渲染器生命周期）"""

    def __init__(self, window: "Window"):
        self._window = window

    # ==================== 视觉组脏区归因 ====================

    def renderer_supports_layers(self) -> bool:
        """渲染器是否支持分层合成（可选能力，默认 False）"""
        return bool(getattr(self._window.renderer, "supports_layers", False))

    def _attribute_visual_group(
        self, component: Component
    ) -> tuple:
        """归因组件所属视觉组（内部助手：重绘脏区与布局脏 token 共用）。

        归因规则（ADR 0005：视觉组 = 条目）：

        - 组件归属其**根宿主**上的浮层条目根（父节点是根宿主 ``OverlayLayer``
          的祖先）→ token 即条目根组件；
        - **嵌套宿主**（``OverlayHost`` 位于浮层条目内或根内容区内）不是独立视觉组：
          其内容与条目都随外层内容绘制。嵌套 ``BaseLayer`` 不参与截断（它是命中/
          遮挡语义的边界，不是绘制归因边界）；继续上溯到外层条目根，若外层是根
          内容区则归 ``BASE_LAYER``；
        - 没有浮层祖先 → ``BASE_LAYER``；``Window`` 自身 → ``BASE_LAYER``。

        Returns:
            ``(token, origin_x, origin_y, reliable)``：

            - ``token``：``BASE_LAYER`` 或条目根组件；
            - ``origin_x/origin_y``：组件到条目根（或内容根）的 offset 链累加
              （逻辑像素，用于脏区提示）；
            - ``reliable``：路径上是否存在绘制期变换
              （``_allows_subtree_culling=False``，如 ``Transform``）——此时脏区
              坐标链不可靠，调用方回退整组 / 全量布局。
        """
        window = self._window
        host = window.overlay_host
        root_layers = set(host.layers)
        root_base_layer = host.base_layer

        token: Any = BASE_LAYER
        reliable = True
        origin_x = 0.0
        origin_y = 0.0
        node: Optional[Component] = component
        while node is not None and node is not window:
            if not getattr(node, "_allows_subtree_culling", True):
                reliable = False
            # 条目绘制链：entry.paint 平移 entry.offset，其后逐级累加子组件 offset
            origin_x += node.offset_x
            origin_y += node.offset_y
            parent = getattr(node, "parent", None)
            if isinstance(parent, OverlayLayer) and parent in root_layers:
                token = node  # 根宿主条目根
                break
            if node is root_base_layer:
                token = BASE_LAYER  # 根内容区（嵌套 BaseLayer 继续上溯）
                break
            node = parent
        return (token, origin_x, origin_y, reliable)

    def layer_dirty_reports(self, component: Component) -> List[tuple]:
        """归因组件所属视觉组并给出保守脏区提示

        归因规则见 :meth:`_attribute_visual_group`：组件归属其**根宿主**上的
        浮层条目根；嵌套宿主的内容与条目都随外层内容绘制（嵌套 ``BaseLayer``
        不截断归因）；没有浮层祖先 → ``BASE_LAYER``；``Window`` 自身 →
        ``BASE_LAYER``。条目隐藏（组件级 hide / release 保留实例）时该条目不在
        本帧视觉组集合中，返回空列表（无组可标脏）。

        脏区 = 组件在所属条目表面内的绘制范围（组件到条目根的 offset 链 +
        ``paint_bounds()``，逻辑像素）。**仅为提示**：合并、裁剪、部分更新
        （表面 updateRect）与整组退化判定全部由渲染器统一处理。以下情况
        无法可靠计算，提示为 None（整组）：
        - 路径上存在绘制期变换（``_allows_subtree_culling=False``，如 Transform）
        - 绘制范围为空（尚未布局等）

        契约：提示范围必须是**保守**的——重绘方的绘制必须覆盖本次变化影响
        的全部区域；无法保证时由容器层回退整组。
        """
        window = self._window
        manager = window.overlay_host
        token, origin_x, origin_y, reliable = self._attribute_visual_group(component)

        if token is not BASE_LAYER and not (manager.contains(token) and token.visible):
            return []

        rect: Optional[Rect] = None
        if reliable:
            try:
                bx, by, bw, bh = component.paint_bounds()
            except Exception:
                bw = bh = 0.0
            if bw > 0 and bh > 0:
                rect = Rect(origin_x + bx, origin_y + by, bw, bh)
        return [(token, rect)]

    # ==================== 失效入口 ====================

    def request_repaint_from(self, component: Component) -> None:
        """组件级重绘请求入口（Component.request_repaint 的统一落点）

        分层渲染器启用时，先把脏标记归因到组件所属视觉组并上报渲染器，
        再触发窗口异步重绘；单层渲染器仅做后者（与原行为完全一致）。

        绘制周期内调用（_painting=True）时挂起到 _pending_repaint，
        避免重复 invalidate 导致紧循环（WM_PAINT 不断产生）；
        脏标记已上报渲染器，由 finally 补帧机制接力绘制。
        """
        window = self._window
        if self.renderer_supports_layers():
            renderer = window.renderer
            hwnd = window.hwnd
            for token, rect in self.layer_dirty_reports(component):
                renderer.mark_layer_dirty(hwnd, token, rect)
        if window._painting:
            window._pending_repaint = True
            return
        # 仅请求重绘，不设置 _needs_layout，避免不必要的布局计算
        window.invalidate()

    def request_layout_from(self, component: Component) -> None:
        """组件级重布局请求入口（Component.request_layout 的统一落点）

        分层渲染器（``supports_layers``）下，布局请求按视觉组归因落到**条目级
        布局根**（``window._layout_dirty_tokens``）：条目内失效只重排该条目、
        只标脏该条目层；base 内容失效只重排 base。归因不可靠时回退整窗布局
        （``window._needs_layout``），回退条件见 :meth:`_supports_partial_layout`。

        单层渲染器保持原行为：整窗布局 + 整窗重绘。布局帧的脏区提示恒为整组
        （``rect=None``），因为布局可能移动该组内任意内容。
        """
        window = self._window
        token, _ox, _oy, reliable = self._attribute_visual_group(component)
        partial = self._supports_partial_layout(component, token, reliable)
        host = window.overlay_host

        if self.renderer_supports_layers():
            # 布局可能移动该组内任意内容：脏区提示为整组（rect=None）。
            # 归因 token 已算出，无需再次遍历父链；隐藏/已出栈条目无组可标脏。
            if token is BASE_LAYER or (host.contains(token) and token.visible):
                window.renderer.mark_layer_dirty(window.hwnd, token, None)

        if window._painting:
            window._pending_repaint = True
            if partial:
                window._pending_layout_tokens.add(token)
            else:
                window._pending_needs_layout = True
            return
        if partial:
            window._layout_dirty_tokens.add(token)
        else:
            window._needs_layout = True
        window.invalidate()

    # ==================== 条目级布局根（§1） ====================

    def _supports_partial_layout(self, component: Component, token: Any, reliable: bool) -> bool:
        """该布局请求能否落到条目级布局根（否则回退整窗布局）。

        回退条件（保守）：

        - 渲染器不支持分层（单层路径行为不变）；
        - 归因路径含绘制期变换（``reliable=False``）——布局坐标链不可信；
        - 组件是宿主/层/窗口自身（结构性变化：新建层、内容增删、resize）；
        - 根宿主不在窗口根下（自定义根）或相邻几何陈旧；
        - token 既不是 ``BASE_LAYER`` 也不是仍被宿主采用的条目根。
        """
        window = self._window
        if not self.renderer_supports_layers():
            return False
        if not reliable:
            return False
        if component is window:
            return False
        if isinstance(component, (OverlayHost, OverlayLayer, BaseLayer)):
            # 宿主内部结构变化（建层 / 内容区整体操作）：必须整窗布局
            return False
        host = window.overlay_host
        if getattr(host, "parent", None) is not window:
            return False
        if token is BASE_LAYER:
            return True
        return bool(host.contains(token))

    def _can_layout_partially(self, tokens: set) -> bool:
        """当前树几何是否允许部分布局（窗口 resize 后必须整窗布局）。

        宿主 / 内容层 / 目标条目所在层的几何必须与窗口一致；陈旧说明 resize 后
        尚未整窗布局，条目级布局会基于错误容器尺寸解析放置。
        """
        window = self._window
        host = window.overlay_host
        if getattr(host, "parent", None) is not window:
            return False
        if float(host.width) != float(window.width) or float(host.height) != float(window.height):
            return False
        base = host.base_layer
        if float(base.width) != float(host.width) or float(base.height) != float(host.height):
            return False
        for token in tokens:
            if token is BASE_LAYER:
                continue
            layer = host.layer_for(token)
            if layer is None:
                return False
            if float(layer.width) != float(host.width) or float(layer.height) != float(host.height):
                return False
        return True

    def _run_partial_layout(self, tokens: set) -> List[Any]:
        """处理 token 级布局脏组，返回本帧实际布局（需重绘）的 token 列表。

        - ``BASE_LAYER``：只重排内容区；
        - 可见条目：只重排该条目；
        - 隐藏条目：**保留**在 ``_layout_dirty_tokens`` 中，待再次可见时重排
          （重绘语义下隐藏条目无组可标脏，但布局请求不能丢）；
        - 已出栈/销毁的条目：丢弃；
        - 最后按最新锚点几何重定位全部 anchored 条目（锚点可能在 base 或别条目内）。
        """
        window = self._window
        host = window.overlay_host
        laid_out: List[Any] = []
        pending: set = set()

        base_dirty = BASE_LAYER in tokens
        if base_dirty:
            tokens.discard(BASE_LAYER)
            host.layout_base()
            laid_out.append(BASE_LAYER)

        measured_entries: List[Component] = []
        for token in list(tokens):
            if not host.contains(token):
                # 条目已 release/dispose：布局请求没有宿主可承载
                continue
            if not token.visible:
                pending.add(token)  # 隐藏条目：保留脏组，待可见时重排
                continue
            host.layout_entry(token, relayout=True)
            # 已测量：后续 anchored 重定位不得再次 layout()（单次布局约束）
            measured_entries.append(token)
            laid_out.append(token)

        # 锚点可能位于 base 内容或另一个条目：所有布局完成后统一重定位
        if laid_out:
            for component in host.relayout_anchored_entries(already_laid_out=measured_entries):
                if component not in laid_out:
                    laid_out.append(component)

        # 部分布局后同步受影响子树的绝对坐标（其余子树保持惰性重算）
        for token in laid_out:
            root = host.base_layer if token is BASE_LAYER else token
            root.update_absolute_position(force=True)

        window._layout_dirty_tokens = pending
        return laid_out

    # ==================== 帧循环挂起/恢复 ====================

    def suspend_frame_loop(self) -> None:
        """挂起帧循环（最小化时调用）：停止动画帧定时器，不再调度新帧

        动画状态保留在 AnimationManager 中；恢复（``resume_frame_loop``）时
        若仍有活跃动画，帧循环重新调度。
        """
        window = self._window
        window._animations_paused = True
        window._frame_scheduled = False
        if window._platform_window is not None:
            window._platform_window.stop_animation_timer()

    def resume_frame_loop(self) -> None:
        """恢复帧循环（最小化恢复/最大化时调用）：有活跃动画且无在途帧时重新调度"""
        window = self._window
        was_paused = window._animations_paused
        window._animations_paused = False
        if not was_paused:
            return
        if (
            window._platform_window is not None
            and window.animation_manager.has_active_animations()
            and not window._frame_scheduled
        ):
            window._frame_scheduled = True
            window._platform_window.schedule_repaint()

    # ==================== 帧绘制 ====================

    def on_paint(self, hwnd) -> None:
        """绘制事件 - Flutter 风格帧调度 + 布局系统

        帧阶段（参考 Flutter SchedulerBinding）：
        1. TRANSIENT  — 动画 ticker 更新（pre-frame）
        2. PERSISTENT — 布局 + 绘制（build/layout/paint）
        3. POST_FRAME — 帧后回调（测量、清理）

        性能说明：time.perf_counter 与 timings/render_times 收集仅在
        _enable_perf_stats=True 时进行，避免每帧 8+ 次 perf_counter 调用
        和字典操作的热点开销。
        """
        window = self._window
        if window._painting:
            return
        window._painting = True

        # 显式统计（enable_perf_stats）或实时观测者（性能浮层）任一开启即分阶段计时
        enable_perf = window._enable_perf_stats or window._frame_probe_enabled
        # 帧节奏采样按需开启：手动开关 / 性能浮层 / 显式统计任一；否则本帧零采样
        frame_metrics_on = window._frame_metrics_recording
        frame_start = time.perf_counter() if enable_perf else 0.0
        timings: dict = {} if enable_perf else None  # type: ignore[assignment]
        render_times: dict = {} if enable_perf else None  # type: ignore[assignment]
        render_count = 0

        try:
            # ── TRANSIENT 阶段：动画 ticker 更新 ──────────────
            # 注意：这里的 perf_counter 用于动画 delta 计算，不能用 perf_stats 开关门控
            now = time.perf_counter()
            last = window.animation_manager._last_frame_time
            delta = now - last if last > 0 else 0.016
            window.animation_manager._last_frame_time = now

            # TRANSIENT 阶段：执行 transient 回调。
            # AnimationManager 已注册为 transient callback（对齐 Flutter TickerProvider），
            # 其 _process_frame 由 handle_begin_frame → _on_transient_tick 间接调用，
            # 不再在此直接调用 animation_manager._process_frame。
            window.scheduler.handle_begin_frame(delta)
            has_active_animations = (
                hasattr(window, "animation_manager")
                and window.animation_manager.has_active_animations()
            )

            # ── PERSISTENT 阶段：布局 + 绘制 ──────────────────
            window.scheduler.set_persistent_phase()

            # ✅ DPI/主题/缩放变化：清理文本测量缓存（下一帧布局基于新尺寸重测）
            if window._force_remeasure:
                window._force_remeasure = False
                window._clear_measure_caches()

            if enable_perf:
                t0 = time.perf_counter()
            client_rect = window.renderer.get_client_rect(hwnd)
            dpi_scale = window._platform_window.get_dpi_scale() if window._platform_window is not None else 1.0
            current_scale = window._scale_factor
            total_scale = dpi_scale * current_scale

            logical_width = int(client_rect.width / total_scale)
            logical_height = int(client_rect.height / total_scale)

            size_changed = window.width != logical_width or window.height != logical_height
            old_width, old_height = window.width, window.height

            if size_changed:
                window._skip_window_resize = True
                window.width = logical_width
                window.height = logical_height
                window._skip_window_resize = False

                # ✅ 窗口尺寸变化，需要重新布局
                window._needs_layout = True

                # ✅ 通知组件层窗口尺寸变化
                window._notify_resize(int(old_width), int(old_height), int(logical_width), int(logical_height))

            if enable_perf:
                timings["get_window_size"] = (time.perf_counter() - t0) * 1000
                t0 = time.perf_counter()
            if self.renderer_supports_layers():
                # ✅ 分层渲染：仅重绘脏层，干净层保留表面内容由合成器复用
                render_count = self.paint_layers(hwnd, enable_perf, timings, render_times)
            else:
                # 单层渲染：整窗绘制到单一渲染目标（原行为）
                render_count = self.paint_single_layer(hwnd, enable_perf, timings, render_times)

            if has_active_animations and not window._animations_paused:
                if not window._frame_scheduled:
                    window._frame_scheduled = True
                    if window._platform_window is not None:
                        window._platform_window.schedule_repaint()
            else:
                window._frame_scheduled = False
                if window._platform_window is not None:
                    window._platform_window.stop_animation_timer()

            if enable_perf:
                frame_total = (time.perf_counter() - frame_start) * 1000
                timings["total"] = frame_total

                perf_stats = getattr(window, "perf_stats", None)
                if perf_stats is not None:
                    perf_stats.record_render_frame(
                        frame_total, timings, render_times if render_count > 0 else None
                    )
                    perf_stats.print_frame_report(timings, render_times if render_count > 0 else None)

            # ── POST_FRAME 阶段：帧后回调 ────────────────────
            window.scheduler.handle_end_frame()
        finally:
            window._painting = False
            # 帧节奏采样：唯一记录点，仅在按需模式开启时执行（未开启时零开销）。
            # 分阶段耗时只在 enable_perf 时存在（性能浮层 / enable_perf_stats）。
            if frame_metrics_on:
                layout_ms = 0.0
                render_ms = 0.0
                if timings:
                    layout_ms = float(timings.get("layout", 0.0))
                    render_ms = sum(
                        float(timings.get(key, 0.0))
                        for key in ("begin_paint", "clear_background", "render_components", "end_paint")
                    )
                window.frame_metrics.record_frame(
                    duration_ms=(time.perf_counter() - now) * 1000.0,
                    timestamp=now,
                    layout_ms=layout_ms,
                    render_ms=render_ms,
                )
            window._paint_clip_size = None
            if window._pending_needs_layout:
                window._needs_layout = True
                window._pending_needs_layout = False
            if window._pending_layout_tokens:
                if window._needs_layout:
                    # 已有整窗布局请求：token 级脏组被其覆盖
                    window._pending_layout_tokens.clear()
                else:
                    window._layout_dirty_tokens.update(window._pending_layout_tokens)
                    window._pending_layout_tokens.clear()
            if window._pending_repaint:
                window._pending_repaint = False
                # 动画帧循环中（_frame_scheduled=True）：下一帧已由 schedule_repaint 的
                # WM_TIMER 排定，此处再立即 invalidate 会形成"渲染完立即下一帧"的
                # 双通道自激循环——帧间隔坍缩为渲染耗时，导致 CPU 100% 与界面卡顿。
                # 动画结束帧（stop_animation_timer 后 _frame_scheduled=False）与
                # 非动画场景照常 invalidate，保证终值/交互变更能渲染。
                if not window._frame_scheduled and window._platform_window is not None:
                    window._platform_window.invalidate_rect()

    def _ensure_layout(self, timings, enable_perf: bool) -> tuple:
        """需要时执行布局；返回 ``(did_layout, dirty_tokens)``。

        - ``dirty_tokens is None`` 且 ``did_layout=True``：整窗布局（调用方需把全部
          视觉组标脏）；
        - ``dirty_tokens`` 为 token 列表：条目级部分布局，调用方只标脏这些组；
        - ``did_layout=False``：本帧没有执行布局（含"脏组全部隐藏"的情况）。

        整窗布局后强制遍历整棵树同步绝对坐标（``set_bounds_internal`` 的 dirty
        标记无法覆盖"子组件 offset 未变但父组件位置变化"等场景）；部分布局只同步
        受影响的子树根。计时口径：遍历不计入 layout stage。
        """
        window = self._window
        full = bool(window._needs_layout)
        tokens = set(window._layout_dirty_tokens)
        if not full and not tokens:
            if enable_perf:
                timings["layout"] = 0.0
            return (False, None)

        if not full:
            # 已出栈/销毁的条目标记不再有宿主可承载：直接丢弃，不触发回退
            host = window.overlay_host
            tokens = {
                token
                for token in tokens
                if token is BASE_LAYER or host.contains(token)
            }
            window._layout_dirty_tokens = tokens

        if full or not self._can_layout_partially(tokens):
            # 整窗布局（结构性变化 / 归因不可靠 / 层几何陈旧）
            if enable_perf:
                t0 = time.perf_counter()
            window_constraints = BoxConstraints.tight(window.width, window.height)
            window.layout(window_constraints)
            window._needs_layout = False
            window._layout_dirty_tokens.clear()
            if enable_perf:
                timings["layout"] = (time.perf_counter() - t0) * 1000
            window.update_absolute_position(force=True)
            return (True, None)

        if enable_perf:
            t0 = time.perf_counter()
        laid_out = self._run_partial_layout(tokens)
        if enable_perf:
            timings["layout"] = (time.perf_counter() - t0) * 1000
        return (bool(laid_out), laid_out if laid_out else None)

    def paint_single_layer(self, hwnd, enable_perf: bool, timings, render_times) -> int:
        """单层渲染路径（renderer.supports_layers=False）

        内容区（BaseLayer）+ 全部浮层层按栈序绘制到单一渲染目标，整窗重绘。
        返回绘制的一级组件数量（perf 统计用）。
        """
        window = self._window
        render_count = 0
        if enable_perf:
            t0 = time.perf_counter()
        context = window.renderer.begin_paint(hwnd)
        if enable_perf:
            timings["begin_paint"] = (time.perf_counter() - t0) * 1000

        try:
            if enable_perf:
                t0 = time.perf_counter()
            # 背景色：直接取主题 token（已是 Color 实例）
            context.clear(window._get_bg_color())
            if enable_perf:
                timings["clear_background"] = (time.perf_counter() - t0) * 1000

            # ✅ 仅在布局脏标记为 True 时执行布局计算
            # request_layout() 会设置 _needs_layout=True（单层渲染器恒整窗布局）
            # request_repaint() 仅触发重绘，不设置此标记
            self._ensure_layout(timings, enable_perf)

            if enable_perf:
                t0 = time.perf_counter()
            # 视口剔除：声明窗口可见区（逻辑像素），paint 中跳过完全在区外的组件
            window._paint_clip_size = (window.width, window.height)

            # OverlayHost 自己按「BaseLayer → 条目插入序」绘制
            for child in window._children:
                if not child.visible:
                    continue
                if enable_perf:
                    comp_type = type(child).__name__
                    comp_start = time.perf_counter()
                child.paint(context)
                if enable_perf:
                    comp_time = (time.perf_counter() - comp_start) * 1000
                    if comp_type not in render_times:
                        render_times[comp_type] = {"count": 0, "total": 0.0}
                    render_times[comp_type]["count"] += 1
                    render_times[comp_type]["total"] += comp_time

                render_count += 1

            if enable_perf:
                timings["render_components"] = (time.perf_counter() - t0) * 1000
                timings["render_count"] = render_count
        except Exception as e:
            logger.error("Render exception: %s", e, exc_info=True)
            try:
                context.clear(window._get_bg_color())
            except Exception:
                logger.error("[Window] 渲染异常后恢复背景失败", exc_info=True)
        finally:
            if enable_perf:
                t0 = time.perf_counter()
            window.renderer.end_paint(hwnd, context)
            if enable_perf:
                timings["end_paint"] = (time.perf_counter() - t0) * 1000
        return render_count

    def paint_layers(self, hwnd, enable_perf: bool, timings, render_times) -> int:
        """分层渲染路径（renderer.supports_layers=True 时启用）

        窗口层职责：布局（整窗或条目级布局根）、视觉组列表声明（BASE_LAYER +
        条目插入序）、逐组绘制循环、清屏色选择。视觉组的表面生命周期 / 脏状态 /
        重绘调度全部由渲染器（平台层）内部管理——本方法只按渲染器的 should_paint
        判定跳过干净组。返回实际绘制的组件数量（perf 统计用）。
        """
        window = self._window
        renderer = window.renderer

        # ✅ 布局：整窗（结构性变化）或条目级（归因到视觉组的部分布局）
        layout_ran, layout_tokens = self._ensure_layout(timings, enable_perf)

        if layout_ran:
            if layout_tokens is None:
                # 整窗布局可能移动任意视觉组的内容 → 全量重绘（渲染器统一标记）
                renderer.mark_all_layers_dirty(hwnd)
            else:
                # 条目级布局只影响被重排的组（base / 条目）：逐组整组失效
                for token in layout_tokens:
                    renderer.mark_layer_dirty(hwnd, token, None)

        # BASE_LAYER + 可见条目（插入序，自底向上）；隐藏条目 / release 保留实例
        # 不声明，其表面由渲染器回收（条目再次显示时按当前视觉组重建）
        visual_layers = window.overlay_host._visual_layers()

        # 声明本帧视觉组：渲染器内部 diff 组集合/顺序并快照脏状态
        renderer.begin_layered_frame(hwnd, [token for token, _layer in visual_layers])

        # 视口剔除：声明窗口可见区（逻辑像素），paint 中跳过完全在区外的组件
        window._paint_clip_size = (window.width, window.height)
        bg_color = window._get_bg_color()
        painted = 0
        if enable_perf:
            t0 = time.perf_counter()
            timings["begin_paint"] = 0.0
            timings["clear_background"] = 0.0

        # base 组：窗口背景色
        base_layer = visual_layers[0][1]
        painted += self._paint_one_layer(
            hwnd, BASE_LAYER, [base_layer], bg_color, enable_perf, render_times
        )
        for token, component in visual_layers[1:]:
            # 条目表面：透明底（alpha 合成依赖预乘透明，渲染器负责格式匹配）。
            # 退出动画收尾帧后条目不再声明，表面由渲染器 _reconcile_layers 销毁，
            # 无需绘制"清空帧"。
            painted += self._paint_one_layer(
                hwnd, token, [component], Color(0, 0, 0, 0), enable_perf, render_times
            )

        if enable_perf:
            timings["render_components"] = (time.perf_counter() - t0) * 1000
            timings["render_count"] = painted
            t0 = time.perf_counter()
        try:
            renderer.end_layered_frame(hwnd)
        finally:
            if enable_perf:
                timings["end_paint"] = (time.perf_counter() - t0) * 1000
        return painted

    def _paint_one_layer(
        self, hwnd, layer_token, children, clear_color, enable_perf, render_times
    ) -> int:
        """绘制单个视觉组（渲染器判定为干净时跳过）。

        异常隔离在本组内：单组失败不影响其他组；end_paint_layer 兜底回收。
        返回该组绘制的组件数量。
        """
        renderer = self._window.renderer
        if not renderer.should_paint_layer(hwnd, layer_token):
            return 0

        painted = 0
        context = None
        try:
            context = renderer.begin_paint_layer(hwnd, layer_token)
            context.clear(clear_color)
            for child in children:
                if enable_perf:
                    comp_type = type(child).__name__
                    comp_start = time.perf_counter()
                child.paint(context)
                if enable_perf:
                    comp_time = (time.perf_counter() - comp_start) * 1000
                    if comp_type not in render_times:
                        render_times[comp_type] = {"count": 0, "total": 0.0}
                    render_times[comp_type]["count"] += 1
                    render_times[comp_type]["total"] += comp_time
                painted += 1
        except Exception as e:
            logger.error("Render exception (layer %s): %s", layer_token, e, exc_info=True)
            if context is not None:
                try:
                    context.clear(clear_color)
                except Exception:
                    logger.error("[Window] 渲染异常后恢复层背景失败", exc_info=True)
        finally:
            if context is not None:
                try:
                    renderer.end_paint_layer(hwnd, layer_token, context)
                except Exception as e:
                    logger.error(
                        "[Window] end_paint_layer failed (layer %s): %s", layer_token, e, exc_info=True
                    )
        return painted


__all__ = ["WindowRenderPipeline"]
