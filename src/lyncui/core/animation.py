"""
动画系统 — Flutter 风格三层架构

层级：
  AnimationController  — 驱动线性进度 0→1（Animatable，注册到 AnimationManager）
  CurvedAnimation      — 对父级进度应用缓动曲线
  Animation<T>         — 对父级进度应用 Tween 插值，产生类型化动画值

动画组：
  ParallelAnimationGroup   — 所有动画同时播放
  SequentialAnimationGroup — 动画依次播放

用法：
  controller = AnimationController(duration=1.0)
  curved = CurvedAnimation(controller, Curves.ease_out)
  animated_x = Tween(0, 100).animate(curved)
  animated_color = ColorTween("#409eff", "#e6a23c").animate(curved)

  # 在渲染或动画回调中读取
  x = animated_x.value
  color = animated_color.value

  # 反向动画
  controller.reverse()  # 1→0

  # 动画组
  group = ParallelAnimationGroup([ctrl1, ctrl2])
  group.start()
"""

import time
from typing import Any, Callable, Dict, List, Optional

from .logger import logger


class AnimationFrame:
    """动画帧数据"""

    def __init__(self, timestamp: float, delta_time: float):
        self.timestamp = timestamp
        self.delta_time = delta_time


class Animatable:
    """可动画对象接口"""

    def on_animation_frame(self, frame: AnimationFrame):
        """在每一帧被调用，更新动画状态"""
        pass

    def is_animation_active(self) -> bool:
        """检查动画是否活跃"""
        return False

    def is_animation_paused(self) -> bool:
        """检查动画是否应暂停推进（默认 False = 不暂停）。

        暂停语义（可选能力，白名单式实现）：

        - 暂停项**保留在** ``AnimationManager`` 注册表中，不参与推进、不计入
          ``has_active_animations()``（隐藏期间帧循环可空闲）；
        - 暂停解除后从当前进度继续播放，注册关系不丢失；
        - 只有"有效可见性"可安全恢复的循环动画（如 loading 指示器）才实现本协议；
          依赖 ``on_end`` 完成清理的有限时长动画（浮层退场、Message/Notification
          退场）**不得**实现，避免暂停后永远无法完成移除。
        """
        return False


class _ListenerMixin:
    """监听器管理（AnimationController / CurvedAnimation / Animation 共用）。"""

    _listeners: List[Callable[[], None]]

    def _init_listeners(self) -> None:
        self._listeners = []

    def add_listener(self, callback: Callable[[], None]):
        if callback not in self._listeners:
            self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[], None]):
        if callback in self._listeners:
            self._listeners.remove(callback)

    def _notify_listeners(self) -> None:
        for cb in self._listeners:
            try:
                cb()
            except Exception as e:
                logger.error("[%s] Listener error: %s", type(self).__name__, e)


# ==================== 动效策略门禁（UI 层安装） ====================


#: 动效策略门禁：返回 False 时 ``AnimationManager.register`` 拒绝注册新动画。
#: 由 ``ui/motion.py`` 在导入时安装（策略来源 = 程序化 API / 环境变量 / 主题 /
#: 系统 reduced-motion），核心层只做兜底判定，不反向依赖 UI 层。
_motion_gate: Optional[Callable[[], bool]] = None


def set_motion_gate(gate: Optional[Callable[[], bool]]) -> None:
    """安装/清除全局动效门禁（``ui/motion.py`` 导入时调用；测试可临时替换）。"""
    global _motion_gate
    _motion_gate = gate


def motion_gate_open() -> bool:
    """当前是否允许注册新动画（未安装门禁时默认允许）。"""
    return _motion_gate is None or bool(_motion_gate())


class AnimationManager:
    """
    窗口级动画管理器

    由渲染循环驱动：Window._on_paint() 在渲染前调用 _process_frame(delta)。
    AnimationManager 不自行创建 Timer，而是通过 Window.request_repaint() 请求重绘，
    由 Window 的帧调度机制（SetTimer + WM_TIMER 模拟 VSync）驱动后续帧。

    特性：
    - 动画帧与渲染帧同步，零额外线程开销
    - Delta 钳制防止大跳跃（窗口拖拽/挂起恢复）
    - 统一管理窗口内所有类型的动画
    - 自动清理已完成的动画
    - 窗口关闭时自动停止
    """

    # 帧间隔 delta 钳制上限（约 66ms，对应 15 FPS）。
    # 当窗口拖拽、挂起恢复或长任务导致单帧 delta 超过此值时，动画只前进 _MAX_DELTA
    # 而非真实经过时间——即卡顿期间动画"暂停"而非"追上"。
    # 这防止了动画大跳跃（如 1 秒未渲染后动画直接跳到结束），但代价是卡顿后动画会
    # 比预期稍慢完成。如需"追上"策略，可调大此值或移除钳制。
    _MAX_DELTA = 1.0 / 15

    def __init__(self, window=None):
        self._window = window
        self._scheduler = None  # 由 start() 时从 window.scheduler 获取
        self._animatables: List[Animatable] = []
        self._last_frame_time = 0.0
        self._is_running = False
        self._processing = False

    def set_window(self, window):
        self._window = window

    def register(self, animatable: Animatable):
        # 动效策略门禁（兜底）：全局关闭动效时不注册任何动画项 —— 零动画帧。
        # 动画启动点必须自己先判 should_animate() 并落终值（见 ui/motion.py），
        # 本门禁只拦截绕过策略判定的漏网注册。
        if not motion_gate_open():
            logger.debug(
                "[AnimationManager] motion disabled; skip registering %r", animatable
            )
            return
        # 防御双重推进：若 animatable 已属于某个已注册的 AnimationGroup，
        # 由 group 统一推进，跳过单独注册（否则每帧被推进两次，动画速度翻倍）
        owning_group = getattr(animatable, "_owning_group", None)
        if owning_group is not None and owning_group in self._animatables:
            logger.warning(
                "[AnimationManager] %r 已属于已注册的 AnimationGroup，跳过单独注册以避免双重推进",
                animatable,
            )
            return
        if animatable not in self._animatables:
            self._animatables.append(animatable)
            # 若注册的是 AnimationGroup，移除其已被单独注册的子控制器，
            # 避免子控制器同时被 group 和 manager 推进
            if isinstance(animatable, AnimationGroup):
                for child in animatable._animations:
                    if child in self._animatables:
                        self._animatables.remove(child)
                        logger.warning(
                            "[AnimationManager] %r 已由所属 AnimationGroup 接管推进，移除单独注册",
                            child,
                        )
            if self._window and not self._is_running:
                self.start()

    def unregister(self, animatable: Animatable):
        if animatable in self._animatables:
            self._animatables.remove(animatable)
            if not self._animatables and self._is_running:
                self.stop()

    def start(self):
        if self._is_running:
            return
        if not self._window:
            return
        # 延迟获取 scheduler（避免 __init__ 时 window.scheduler 尚未创建）
        self._scheduler = getattr(self._window, "scheduler", None)
        self._is_running = True
        self._last_frame_time = time.perf_counter()
        # 注册 transient callback，由 SchedulerBinding 在 TRANSIENT 阶段调用
        if self._scheduler is not None:
            self._scheduler.add_transient_callback(self._on_transient_tick)
        self._request_frame()

    def _request_frame(self) -> None:
        """请求一帧（帧调度入口），不按组件归因标脏视觉组。

        动画帧的脏区由各 Animatable 逐帧 ``request_repaint()`` 上报；这里若走
        ``Window.request_repaint()`` 会把整个 ``BASE_LAYER`` 组标脏，导致动画首帧
        无谓重绘背景。绘制周期内（``_painting``）只挂起补帧标记，避免紧循环。
        """
        window = self._window
        if window is None:
            return
        if getattr(window, "_painting", False):
            window._pending_repaint = True
            return
        if hasattr(window, "invalidate"):
            window.invalidate()
        elif hasattr(window, "request_repaint"):
            window.request_repaint()

    def _on_transient_tick(self, delta: float):
        """SchedulerBinding transient callback —— 每帧由 Scheduler 在 TRANSIENT 阶段调用。

        对齐 Flutter TickerProvider 模式：动画 ticker 注册为 transient callback，
        由 SchedulerBinding.handle_begin_frame 统一驱动帧阶段。
        transient callback 执行后自动清空，需在回调中重新注册以持续接收帧。

        只要注册表仍有动画项（含全部暂停项）就继续挂接回调：暂停期间帧循环会空闲
        （``has_active_animations()`` 为 False），但下一次因其他原因（如 ``show()``
        触发布局）绘制的帧会再次进入本回调；暂停项解除暂停后即可从当前进度续播，
        无需等待新的 ``register()``。
        """
        self._process_frame(delta)
        if self._is_running and self._animatables and self._scheduler is not None:
            self._scheduler.add_transient_callback(self._on_transient_tick)

    def stop(self):
        self._is_running = False

    def cleanup(self):
        self.stop()
        self._animatables.clear()

    def finish_all(self) -> None:
        """立即收尾所有活跃动画（全局动效关闭 / 运行时切到 ``off`` 时调用）。

        与 :meth:`cleanup` 的区别：本方法先逐个「立即落位」——``AnimationController``
        经 ``complete_immediately()`` 置终值、通知 listener 并触发 ``on_end``，
        保证依赖完成回调清理的退场动画不会停在中间态；随后清空注册表并停帧。
        非 controller 的 ``Animatable``（loading 循环等）只调 ``stop()``。
        """
        animatables = list(self._animatables)
        self._animatables.clear()
        for animatable in animatables:
            complete = getattr(animatable, "complete_immediately", None)
            try:
                if callable(complete):
                    complete()
                    continue
                stop = getattr(animatable, "stop", None)
                if callable(stop):
                    stop()
            except Exception as e:
                logger.error("[AnimationManager] Error finishing animation: %s", e)
        self.stop()

    def _process_frame(self, delta_time: float) -> bool:
        if not self._is_running:
            return False
        if self._processing:
            return self._is_running

        self._processing = True
        try:
            anim_start = time.perf_counter()
            applied_delta = min(delta_time, self._MAX_DELTA)
            frame = AnimationFrame(timestamp=time.perf_counter(), delta_time=applied_delta)
            active = [a for a in self._animatables if a.is_animation_active()]
            for animatable in active:
                # 暂停项：保留注册、不推进（隐藏浮层内的循环动画）
                if self._is_paused(animatable):
                    continue
                try:
                    animatable.on_animation_frame(frame)
                except Exception as e:
                    logger.error("[AnimationManager] Error updating animation: %s", e)
            # 仅剪除"不再活跃"的项；暂停项仍活跃，保留以便解除暂停后续播
            self._animatables = [a for a in self._animatables if a.is_animation_active()]
            anim_time = (time.perf_counter() - anim_start) * 1000
            if self._window and hasattr(self._window, "perf_stats"):
                self._window.perf_stats.record_animation_frame(anim_time, len(active))
            if not self._animatables:
                self.stop()
                return False
            return self.has_active_animations()
        finally:
            self._processing = False

    @staticmethod
    def _is_paused(animatable: Animatable) -> bool:
        """动画项是否处于暂停（``Animatable.is_animation_paused``，缺省不暂停）。"""
        is_paused = getattr(animatable, "is_animation_paused", None)
        return bool(is_paused()) if callable(is_paused) else False

    def get_active_count(self) -> int:
        return len(
            [
                a
                for a in self._animatables
                if a.is_animation_active() and not self._is_paused(a)
            ]
        )

    def has_active_animations(self) -> bool:
        """是否仍有未完成的动画（逻辑状态，与帧调度是否暂停无关）。

        窗口最小化时 ``Window._animations_paused`` 只停止帧调度（不再 SetTimer），
        不改变本方法的返回值——恢复/最大化时窗口据此判断是否重新调度帧循环。
        暂停项（``is_animation_paused()``，如隐藏浮层内的 loading）不计入：
        隐藏期间帧循环应保持空闲。
        """
        return any(
            a.is_animation_active() and not self._is_paused(a) for a in self._animatables
        )


# ==================== 缓动曲线 (Easing Curves) ====================


class Curve:
    """缓动曲线基类"""

    def transform(self, t: float) -> float:
        return t


class LinearCurve(Curve):
    def transform(self, t: float) -> float:
        return t


class EaseInCurve(Curve):
    def transform(self, t: float) -> float:
        return t * t


class EaseOutCurve(Curve):
    def transform(self, t: float) -> float:
        return 1 - (1 - t) * (1 - t)


class EaseInOutCurve(Curve):
    def transform(self, t: float) -> float:
        if t < 0.5:
            return 2 * t * t
        return 1 - (-2 * t + 2) ** 2 / 2


class CubicBezierCurve(Curve):
    """
    三次贝塞尔曲线
    参数格式同 CSS cubic-bezier: (x1, y1, x2, y2)
    """

    def __init__(self, x1: float, y1: float, x2: float, y2: float):
        self._x1 = max(0, min(1, x1))
        self._y1 = y1
        self._x2 = max(0, min(1, x2))
        self._y2 = y2

    def transform(self, t: float) -> float:
        if t <= 0:
            return 0
        if t >= 1:
            return 1
        low, high = 0.0, 1.0
        for _ in range(20):
            mid = (low + high) / 2
            x = self._sample_curve_x(mid)
            if abs(x - t) < 0.00001:
                return self._sample_curve_y(mid)
            if x < t:
                low = mid
            else:
                high = mid
        return self._sample_curve_y((low + high) / 2)

    def _sample_curve_x(self, t: float) -> float:
        return (1 - t) ** 3 * 0 + 3 * (1 - t) ** 2 * t * self._x1 + 3 * (1 - t) * t**2 * self._x2 + t**3 * 1

    def _sample_curve_y(self, t: float) -> float:
        return (1 - t) ** 3 * 0 + 3 * (1 - t) ** 2 * t * self._y1 + 3 * (1 - t) * t**2 * self._y2 + t**3 * 1


class Curves:
    """常用缓动曲线预设（Ant Design v6 motionEase* 与 Flutter 常用曲线）。

    以类属性暴露**实例**（``Curves.ease_out_circ``），便于直接传给
    ``CurvedAnimation`` / ``Tween``。
    """

    linear: Curve = LinearCurve()
    ease_in: Curve = EaseInCurve()
    ease_out: Curve = EaseOutCurve()
    ease_in_out: Curve = EaseInOutCurve()
    ease: Curve = CubicBezierCurve(0.25, 0.1, 0.25, 1.0)
    ease_in_cubic: Curve = CubicBezierCurve(0.55, 0.055, 0.675, 0.19)
    ease_out_cubic: Curve = CubicBezierCurve(0.215, 0.61, 0.355, 1.0)
    ease_in_out_cubic: Curve = CubicBezierCurve(0.645, 0.045, 0.355, 1.0)
    fast_out_slow_in: Curve = CubicBezierCurve(0.4, 0.0, 0.2, 1.0)
    decelerate: Curve = CubicBezierCurve(0.0, 0.0, 0.2, 1.0)
    accelerate: Curve = CubicBezierCurve(0.4, 0.0, 1.0, 1.0)
    # === Ant Design v6 motionEase* 曲线（docs/AUDIT_animation §3.2 / §4.1）===
    # 弹层入场 / 退场（Modal zoom、Drawer slide、Message 位移）
    ease_out_circ: Curve = CubicBezierCurve(0.08, 0.82, 0.17, 1.0)
    ease_in_out_circ: Curve = CubicBezierCurve(0.78, 0.14, 0.15, 0.86)
    # 回弹类（Badge 数字 zoom、Checkbox 勾选）；y 超出 [0, 1] 即回弹语义，
    # 需要 Tween(clamp=False) 才不会被截断成普通缓动。
    ease_out_back: Curve = CubicBezierCurve(0.12, 0.4, 0.29, 1.46)
    ease_in_back: Curve = CubicBezierCurve(0.71, -0.46, 0.88, 0.6)
    # slide-up / slide-down 入场 / 退场（Select / Dropdown / Tooltip）
    ease_out_quint: Curve = CubicBezierCurve(0.23, 1.0, 0.32, 1.0)
    ease_in_quint: Curve = CubicBezierCurve(0.755, 0.05, 0.855, 0.06)

#: CSS 具名缓动关键字 → 等价三次贝塞尔（与浏览器默认一致）
_CSS_NAMED_CURVES = {
    "linear": Curves.linear,
    "ease": Curves.ease,
    "ease-in": CubicBezierCurve(0.42, 0.0, 1.0, 1.0),
    "ease-out": CubicBezierCurve(0.0, 0.0, 0.58, 1.0),
    "ease-in-out": CubicBezierCurve(0.42, 0.0, 0.58, 1.0),
    "step-start": Curves.linear,
    "step-end": Curves.linear,
}

_css_curve_cache: Dict[str, Curve] = {}


def curve_from_css(value) -> Curve:
    """把 CSS 缓动声明归一化为 ``Curve`` 实例（主题 ``easing_*`` token 的消费入口）。

    支持 ``curve_from_css("cubic-bezier(0.4, 0, 0.2, 1)")`` 与具名关键字
    （``linear`` / ``ease`` / ``ease-in`` / ``ease-out`` / ``ease-in-out``），
    也接受已是 ``Curve`` 实例的值（原样返回，便于主题覆盖直接传 Curve）。

    Raises:
        ValueError: 未知的缓动声明（错误信息包含原始值）。
    """
    if isinstance(value, Curve):
        return value
    if not isinstance(value, str):
        raise ValueError(f"Unsupported easing declaration: {value!r} (expected str or Curve)")
    raw = value.strip().lower()
    cached = _css_curve_cache.get(raw)
    if cached is not None:
        return cached
    curve: Curve
    alias = raw.replace("_", "-")
    if alias in _CSS_NAMED_CURVES:
        curve = _CSS_NAMED_CURVES[alias]
    elif raw.startswith("cubic-bezier(") and raw.endswith(")"):
        body = raw[len("cubic-bezier(") : -1]
        parts = [part.strip() for part in body.split(",")]
        if len(parts) != 4:
            raise ValueError(f"Invalid cubic-bezier (expected 4 control points): {value!r}")
        try:
            x1, y1, x2, y2 = (float(part) for part in parts)
        except ValueError:
            raise ValueError(f"Invalid cubic-bezier control point: {value!r}") from None
        curve = CubicBezierCurve(x1, y1, x2, y2)
    else:
        raise ValueError(f"Unsupported easing declaration: {value!r}")
    _css_curve_cache[raw] = curve
    return curve


# ==================== 补间动画 (Tween) ====================


class Tween:
    """
    值补间 — 在 begin 和 end 之间按进度 t 插值

    用法：
        tween = Tween(0, 100)
        value = tween.lerp(0.5)  # 50

        # Flutter 风格：绑定到动画源
        animated = tween.animate(controller)
        value = animated.value  # 自动计算

    ``clamp=False`` 保留曲线越界值（回弹缓动 ``ease_out_back`` / ``ease_in_back``
    会短暂越过 begin/end），用于 Badge 数字 zoom、Checkbox 勾选等需要回弹的动画。
    """

    def __init__(self, begin, end, *, clamp: bool = True):
        self.begin = begin
        self.end = end
        self.clamp = clamp

    def lerp(self, t: float):
        if self.clamp:
            t = max(0, min(1, t))
        return self.begin + (self.end - self.begin) * t

    def animate(self, parent: Any) -> "Animation":
        return Animation(self, parent)


class ColorTween(Tween):
    """颜色补间（返回 Color 实例）

    begin/end 接受 Color / str / tuple，构造时一次性归一化为 Color，
    lerp 不再重复解析字符串。

    插值算法委托 :meth:`Color.lerp`（**预乘 alpha**），与组件层的
    ``ui.motion.lerp_color`` 共用同一实现，避免同一语义出现两套结果。
    两端都不透明时与逐分量插值逐位相同；含半透明端时预乘插值不会产生
    比两端更深的中间色（详见 ``Color.lerp`` 文档）。
    """

    def __init__(self, begin, end):
        # 构造时归一化为 Color，避免每帧 lerp 重复 Color.from_hex 解析
        from .graphics import Color

        self._begin_color = Color.from_hex(begin)
        self._end_color = Color.from_hex(end)
        super().__init__(self._begin_color, self._end_color)

    def lerp(self, t: float):
        from .graphics import Color

        return Color.lerp(self._begin_color, self._end_color, t)


# ==================== 动画控制器 (AnimationController) ====================


class AnimationController(_ListenerMixin, Animatable):
    """
    动画控制器 — 驱动线性进度 0→1

    实现了 Animatable 接口，可直接注册到 AnimationManager。
    value 返回原始线性进度（不应用曲线），曲线通过 CurvedAnimation 单独应用。

    状态语义：
        is_running    — 动画正在推进（forward/reverse 后、未结束前为 True）
        is_completed  — 动画不再活跃（自然完成或被 stop() 停止均为 True）
        注意：stop() 不会触发 on_end 回调，on_end 仅在动画自然结束时触发。
        若需区分"自然完成"与"手动停止"，应在 stop() 前自行记录状态，
        或使用 on_end 回调判断（仅自然完成会调用）。

    用法：
        controller = AnimationController(duration=0.3)
        curved = CurvedAnimation(controller, Curves.ease_out)
        controller.forward()

        progress = controller.value  # 0.0 ~ 1.0（线性）
        curved_progress = curved.value  # 0.0 ~ 1.0（缓动后）
    """

    def __init__(
        self,
        duration: float,
        on_start=None,
        on_end=None,
        on_repeat=None,
    ):
        self._duration = duration
        self._elapsed = 0.0
        self._direction = 1
        self._active = False
        self._repeat_count = 0
        self._max_repeats = 0
        self._auto_reverse = False
        self._repeat_enabled = False
        self._completed = False
        self._init_listeners()

        self.on_start = on_start
        self.on_end = on_end
        self.on_repeat = on_repeat

    @property
    def value(self) -> float:
        """当前线性进度 [0, 1]（未应用缓动曲线）

        forward 时 0→1，reverse 时 1→0。
        """
        if self._duration <= 0:
            return 1.0
        linear = max(0, min(1, self._elapsed / self._duration))
        if self._direction == -1:
            return 1.0 - linear
        return linear

    @property
    def is_running(self) -> bool:
        return self._active

    @property
    def is_completed(self) -> bool:
        """动画是否不再活跃（自然完成或被 stop() 停止均为 True）。

        注意：stop() 不会触发 on_end 回调，仅自然完成时触发。
        """
        return self._completed

    @property
    def duration(self) -> float:
        return self._duration

    @duration.setter
    def duration(self, value: float):
        self._duration = max(0, value)

    def forward(self):
        current_value = self.value
        self._direction = 1
        self._elapsed = current_value * self._duration
        self._completed = False
        self._repeat_count = 0
        self._active = True
        self._notify_listeners()
        if self.on_start:
            self.on_start()

    def reverse(self):
        current_value = self.value
        self._direction = -1
        self._elapsed = (1.0 - current_value) * self._duration
        self._completed = False
        self._repeat_count = 0
        self._active = True
        self._notify_listeners()
        if self.on_start:
            self.on_start()

    def repeat(self, times: int = 0, auto_reverse: bool = False):
        self._repeat_enabled = True
        self._max_repeats = times
        self._auto_reverse = auto_reverse

    def stop(self):
        """停止动画。标记为不再活跃（is_completed=True），但不触发 on_end 回调。

        与自然完成的区别：自然结束时 on_end 会被调用；stop() 不会。
        若需在停止时执行清理，调用方应自行处理。
        """
        self._active = False
        self._completed = True

    def reset(self):
        self._elapsed = 0.0
        self._direction = 1
        self._active = False
        self._completed = False
        self._repeat_count = 0

    def complete_immediately(self) -> None:
        """立即跳到当前方向终点并触发完成回调（不推进任何动画帧）。

        供**全局动效关闭**（``reduced`` / ``off`` 档位）与运行时切换时「终值落位」：
        - 置终值（``elapsed = duration``，forward 进度 1 / reverse 进度 0）；
        - ``active=False``、``completed=True``；
        - 通知 listener（按终值刷新缓存的 Tween），并触发 ``on_end``。

        与 ``stop()`` 的区别：``stop()`` 不置终值也不触发 ``on_end``。依赖完成
        回调清理的退场动画（浮层淡出、Message 移除）必须走本方法，否则会停在
        中间态永不清理。
        """
        if not self._active and self._completed:
            return
        self._elapsed = self._duration
        self._active = False
        self._completed = True
        self._notify_listeners()
        if self.on_end:
            self.on_end()

    def is_animation_active(self) -> bool:
        return self._active

    def on_animation_frame(self, frame: AnimationFrame):
        if not self._active:
            return

        self._elapsed += frame.delta_time

        if self._elapsed >= self._duration:
            if self._repeat_enabled and (self._max_repeats == 0 or self._repeat_count < self._max_repeats):
                self._repeat_count += 1
                self._elapsed -= self._duration
                if self._auto_reverse:
                    self._direction *= -1
                if self.on_repeat:
                    self.on_repeat()
            else:
                self._elapsed = self._duration
                self._active = False
                self._completed = True
                if self.on_end:
                    self.on_end()

        self._notify_listeners()


# ==================== CurvedAnimation ====================


class CurvedAnimation(_ListenerMixin):
    """
    对父级动画进度应用缓动曲线

    父级可以是 AnimationController 或另一个 CurvedAnimation。

    用法：
        controller = AnimationController(duration=1.0)
        curved = CurvedAnimation(controller, Curves.ease_out)
        print(curved.value)  # 缓动后的进度
    """

    def __init__(self, parent: AnimationController, curve: Curve):
        self._parent = parent
        self._curve = curve
        self._init_listeners()
        self._cached_parent_value = parent.value
        parent.add_listener(self._on_parent_changed)

    @property
    def value(self) -> float:
        return self._curve.transform(self._parent.value)

    @property
    def is_completed(self) -> bool:
        return self._parent.is_completed

    def _on_parent_changed(self):
        new_value = self._parent.value
        if new_value != self._cached_parent_value:
            self._cached_parent_value = new_value
            self._notify_listeners()

    def dispose(self):
        self._parent.remove_listener(self._on_parent_changed)
        self._listeners.clear()


# ==================== Animation<T> ====================


class Animation(_ListenerMixin):
    """
    类型化动画值 — Tween + 动画源 → 自动插值

    父级可以是 AnimationController 或 CurvedAnimation。
    每次父级值变化时自动重新计算 tween.lerp(parent.value)。

    用法：
        controller = AnimationController(duration=1.0)
        curved = CurvedAnimation(controller, Curves.ease_out)
        animated_x = Tween(0, 100).animate(curved)
        print(animated_x.value)  # 自动插值后的值
    """

    def __init__(self, tween: Any, parent: Any):
        self._tween = tween
        self._parent = parent
        self._init_listeners()
        self._cached_value = self._compute()
        parent.add_listener(self._on_parent_changed)

    @property
    def value(self):
        return self._cached_value

    @property
    def is_completed(self) -> bool:
        if hasattr(self._parent, "is_completed"):
            return bool(self._parent.is_completed)
        return False

    def _compute(self):
        return self._tween.lerp(self._parent.value)

    def _on_parent_changed(self):
        new_value = self._compute()
        if new_value != self._cached_value:
            self._cached_value = new_value
            self._notify_listeners()

    def dispose(self):
        self._parent.remove_listener(self._on_parent_changed)
        self._listeners.clear()


# ==================== 动画组 (Animation Group) ====================


class AnimationGroup(Animatable):
    """动画组基类"""

    def __init__(self, animations=None):
        self._animations = list(animations) if animations else []
        self._active = False
        self._completed = False
        for a in self._animations:
            self._mark_owned(a)

    def add(self, animatable: Animatable):
        self._animations.append(animatable)
        self._mark_owned(animatable)

    def remove(self, animatable: Animatable):
        if animatable in self._animations:
            self._animations.remove(animatable)
            self._unmark_owned(animatable)

    def _mark_owned(self, animatable: Animatable):
        """标记子动画由本组管理，防止被 AnimationManager 单独注册导致双重推进"""
        if hasattr(animatable, "__dict__"):
            setattr(animatable, "_owning_group", self)

    def _unmark_owned(self, animatable: Animatable):
        if hasattr(animatable, "__dict__") and getattr(animatable, "_owning_group", None) is self:
            setattr(animatable, "_owning_group", None)

    @property
    def animations(self):
        return list(self._animations)

    def is_animation_active(self) -> bool:
        return self._active

    @property
    def is_completed(self) -> bool:
        return self._completed

    def stop(self):
        self._active = False
        self._completed = True
        for a in self._animations:
            if hasattr(a, "stop"):
                a.stop()

    def reset(self):
        self._active = False
        self._completed = False
        for a in self._animations:
            if hasattr(a, "reset"):
                a.reset()


class ParallelAnimationGroup(AnimationGroup):
    """
    并行动画组 — 所有动画同时播放

    用法：
        group = ParallelAnimationGroup([controller1, controller2])
        group.start()
    """

    def start(self):
        self._active = True
        self._completed = False
        for a in self._animations:
            if hasattr(a, "forward"):
                a.forward()
            elif hasattr(a, "start"):
                a.start()

    def on_animation_frame(self, frame: AnimationFrame):
        if not self._active:
            return
        all_done = True
        for a in self._animations:
            if a.is_animation_active():
                a.on_animation_frame(frame)
                if a.is_animation_active():
                    all_done = False
        if all_done:
            self._active = False
            self._completed = True


class SequentialAnimationGroup(AnimationGroup):
    """
    顺序动画组 — 动画依次播放

    用法：
        group = SequentialAnimationGroup([controller1, controller2])
        group.start()
    """

    def __init__(self, animations=None):
        super().__init__(animations)
        self._current_index = 0

    def start(self):
        self._current_index = 0
        self._active = True
        self._completed = False
        self._start_current()

    def _start_current(self):
        if self._current_index < len(self._animations):
            a = self._animations[self._current_index]
            if hasattr(a, "forward"):
                a.forward()
            elif hasattr(a, "start"):
                a.start()

    def on_animation_frame(self, frame: AnimationFrame):
        if not self._active:
            return
        if self._current_index >= len(self._animations):
            self._active = False
            self._completed = True
            return
        current = self._animations[self._current_index]
        if current.is_animation_active():
            current.on_animation_frame(frame)
            if not current.is_animation_active():
                self._current_index += 1
                if self._current_index >= len(self._animations):
                    self._active = False
                    self._completed = True
                else:
                    self._start_current()
        else:
            self._current_index += 1
            if self._current_index >= len(self._animations):
                self._active = False
                self._completed = True
            else:
                self._start_current()

    def reset(self):
        super().reset()
        self._current_index = 0


# ==================== TweenSequence (多段补间) ====================


class TweenSequence:
    """
    多段 Tween 串联 — 对应 Flutter TweenSequence

    将多个 Tween 按权重串联，整体进度 0→1 时依次经过各段。
    每段 Tween 的权重决定其在总时长中的占比。

    用法：
        seq = TweenSequence([
            (Tween(0, 100), 0.5),    # 前 50% 时间：0→100
            (Tween(100, 50), 0.5),   # 后 50% 时间：100→50
        ])
        animated = seq.animate(controller)
        print(animated.value)  # 随 controller.value 变化自动插值

    也可以直接使用 lerp：
        seq = TweenSequence([
            (Tween(0, 100), 0.3),
            (Tween(100, 200), 0.7),
        ])
        seq.lerp(0.15)  # 50.0（第一段中间）
        seq.lerp(0.65)  # 150.0（第二段中间）
    """

    def __init__(self, items: list):
        """
        Args:
            items: 列表，每项为 (Tween, weight) 元组。
                   weight 为正数，表示该段在总时长中的占比。
                   所有 weight 之和不需要等于 1，会自动归一化。
        """
        if not items:
            raise ValueError("TweenSequence requires at least one item")
        self._items = items
        self._total_weight = sum(w for _, w in items)
        if self._total_weight <= 0:
            raise ValueError("Total weight must be positive")

    def lerp(self, t: float):
        """
        按整体进度 t 插值

        Args:
            t: 整体进度 [0, 1]

        Returns:
            当前插值结果
        """
        t = max(0.0, min(1.0, t))

        if t >= 1.0:
            return self._items[-1][0].end

        accumulated = 0.0
        for tween, weight in self._items:
            segment = weight / self._total_weight
            if t <= accumulated + segment:
                # t 落在本段内
                local_t = (t - accumulated) / segment if segment > 0 else 0.0
                return tween.lerp(local_t)
            accumulated += segment

        # 浮点精度兜底
        return self._items[-1][0].end

    def animate(self, parent) -> "Animation":
        """绑定到动画源，返回 Animation 实例"""
        return Animation(self, parent)


class FlippedTweenSequence:
    """
    反向 TweenSequence — 对应 Flutter FlippedTweenSequence

    与 TweenSequence 共享 items，但进度反转（1→0）。
    用于需要反向播放同一段动画的场景。

    用法：
        seq = TweenSequence([
            (Tween(0, 100), 0.5),
            (Tween(100, 50), 0.5),
        ])
        flipped = FlippedTweenSequence(seq.items)
        flipped.lerp(0.0)  # 等同于 seq.lerp(1.0) = 50
        flipped.lerp(1.0)  # 等同于 seq.lerp(0.0) = 0
    """

    def __init__(self, items: list):
        # 校验与权重归一化由 TweenSequence 统一负责
        self._seq = TweenSequence(items)

    def lerp(self, t: float):
        return self._seq.lerp(1.0 - t)

    def animate(self, parent) -> "Animation":
        return Animation(self, parent)
