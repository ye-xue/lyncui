"""点击波纹（antd ``_util/wave`` 等价物；docs/AUDIT_animation_2026-11-29.md §3.7 / §5 批次3）。

antd v5 / v6 的 Wave **不是**「从命中点扩散的实心圆」，而是一层与控件
**同尺寸、同圆角**的透明覆盖层，靠 ``box-shadow`` 的 spread 从 0 扩到
``6px``，同时整体不透明度从 ``0.2`` 淡到 ``0``（源码
``components/_util/wave/style.ts``）::

    boxShadow: 0 0 0 0 currentcolor       → 0 0 0 6px currentcolor
    opacity:   0.2                        → 0
    transition: box-shadow 0.4s easeOutCirc, opacity 2s easeOutCirc

因此视觉是**沿控件边框向外扩张的一圈光晕**（覆盖层背景为
``transparent``，控件矩形内部不着色），而不是圆盘。本模块按该规格实现：

- **扩散**：0 → :data:`WAVE_SPREAD`（6px），时长取 ``duration_slower``
  token（主题默认 0.4s，antd 同值），曲线 ``ease_out_circ``；
- **淡出**：0.2 → 0，时长 :data:`WAVE_FADE_SECONDS`（2s，antd 硬编码，
  组件级例外），曲线同为 ``ease_out_circ``；
- **触发时机**：antd 监听 ``click``（捕获阶段），即按下并释放命中同一控件
  才播放；按下即播放会在「拖出去再松手」时错误出现光晕；
- **颜色**：对齐 antd ``getTargetWaveColor`` —— 依次取
  ``border → background → text`` 中第一个「非纯白、非全透明」的颜色，
  都没有则回退 ``theme.primary``；
- **绘制期属性**：spread / opacity 每帧只影响绘制，绝不 ``request_layout()``
  （AGENTS §8.7）；
- **逐帧失效**：controller listener 每帧 ``owner.request_repaint()``，分层渲染下
  按钮所在视觉组才会重绘（AGENTS §8.5）；
- **绘制范围**：光晕在控件矩形**之外** 最多 :data:`WAVE_SPREAD`，调用方必须
  在 ``paint_bounds()`` 里外扩（AGENTS §18）；
- **降级**：``should_animate()`` 为 False（reduced / off）、时长 0 或无
  ``animation_manager``（未挂载 / 单测）时直接不播放 —— 一次性装饰动画没有
  完成回调语义，跳过即可（不是退场动画，不需要终值落位）；
- **生命周期**：controller 自然结束（含 ``complete_immediately()``）时自动注销；
  组件 ``on_unmount`` 调 ``dispose()`` 兜底清理。

时长 / 曲线只读 motion token（``motion_duration("slower")`` = 0.4s、
``resolve_curve`` 默认 ``ease_out_circ``），禁止在组件里硬编码。
"""

from typing import TYPE_CHECKING, List, Optional, Tuple, Union

from ..core import Color, Curve, Rect
from ..core.animation import AnimationController, Curves
from .motion import animation_manager_of, motion_duration, resolve_curve, should_animate

if TYPE_CHECKING:
    from .core import Component

__all__ = ["WAVE_FADE_SECONDS", "WAVE_MAX_ALPHA", "WAVE_SPREAD", "WaveController", "WavePulse"]

#: 光晕最大外扩半径（逻辑像素；antd v5/v6 ``box-shadow: 0 0 0 6px``）
WAVE_SPREAD = 6.0

#: 覆盖层初始不透明度（antd v5/v6 ``_util/wave/style.ts``：``opacity: 0.2``）
WAVE_MAX_ALPHA = 0.2

#: 不透明度淡出时长（秒）。antd 在 wave 样式里**硬编码** ``opacity 2s``
#: （不走 ``motionDuration*`` token）；此处保留为有来源的组件级例外，
#: 与 ``duration_slower`` 控制的扩散段相互独立。
WAVE_FADE_SECONDS = 2.0


class WavePulse:
    """一次光晕的绘制期状态（外扩半径 / 淡出进度 / 颜色 / controller）。

    由 ``WaveController.trigger()`` 创建，controller 结束后由控制器移除；
    外部只读（``WaveController.pulses`` 返回只读快照元组）。
    """

    __slots__ = ("color", "controller", "spread", "spread_progress", "fade_progress")

    def __init__(self, color: Color, controller: AnimationController):
        self.color = color
        self.controller = controller
        #: 当前外扩半径（逻辑像素，0 → WAVE_SPREAD）
        self.spread = 0.0
        #: 扩散段线性进度 [0, 1]（0.4s 内走完）
        self.spread_progress = 0.0
        #: 淡出段线性进度 [0, 1]（2s 内走完）
        self.fade_progress = 0.0


class WaveController:
    """组件点击波纹控制器（一个组件实例一个，内部维护多个并发光晕）。

    Args:
        owner: 宿主组件（提供 ``request_repaint`` / ``get_root_window``）
        spread_duration: 扩散段时长 token（默认 ``"slower"`` = 主题 0.4s，对齐 antd wave）
        fade_duration: 淡出段时长（秒，默认 :data:`WAVE_FADE_SECONDS`；``0`` 关闭淡出段）
        curve: 缓动曲线（默认 antd ``ease_out_circ``；接受 ``Curve`` / CSS / 名称）
    """

    __slots__ = ("_owner", "_spread_duration_spec", "_fade_duration", "_curve_spec", "_pulses")

    def __init__(
        self,
        owner: "Component",
        *,
        spread_duration: Union[str, float, int, None] = "slower",
        fade_duration: float = WAVE_FADE_SECONDS,
        curve: Union[Curve, str, None] = None,
    ):
        self._owner = owner
        self._spread_duration_spec = spread_duration
        self._fade_duration = max(0.0, float(fade_duration))
        self._curve_spec = curve
        self._pulses: List[WavePulse] = []

    # ── 状态读取 ──

    @property
    def pulses(self) -> Tuple[WavePulse, ...]:
        """当前活跃光晕快照（render 读取；不暴露可变列表）。"""
        return tuple(self._pulses)

    @property
    def is_animating(self) -> bool:
        """是否有光晕在播放。"""
        return bool(self._pulses)

    # ── 驱动 ──

    def trigger(
        self,
        *,
        color: Color,
        width: float,
        height: float,
    ) -> bool:
        """触发一次光晕；返回是否真的启动（降级时 False）。

        antd 的 wave 覆盖层与控件**同尺寸**，不含命中点信息，因此这里不需要
        坐标参数——扩散方向恒为「由边框向外」。

        Args:
            color: 光晕颜色（antd ``getTargetWaveColor`` 的结果）
            width, height: 控件布局尺寸（为 0 时不播放：无可见边框可扩散）

        Returns:
            是否启动了动画（动效关闭 / 无 ``animation_manager`` / 尺寸为 0 时 False）
        """
        if not should_animate():
            return False
        if width <= 0.0 or height <= 0.0:
            return False
        duration = self._total_duration()
        if duration <= 0.0:
            return False
        manager = animation_manager_of(self._owner)
        if manager is None:
            return False

        pulse: Optional[WavePulse] = None
        controller = AnimationController(duration, on_end=lambda: self._finish(pulse))
        controller.add_listener(self._on_frame)
        pulse = WavePulse(color, controller)
        self._pulses.append(pulse)

        controller.reset()
        controller.forward()
        manager.register(controller)
        self._request_repaint()
        return True

    def paint(
        self,
        context,
        width: float,
        height: float,
        border_radius: float = 0.0,
    ) -> None:
        """绘制全部活跃光晕（render 调用；无光晕时零开销）。

        每帧画一圈**外扩环**：环的内缘贴控件边框、外缘在 ``控件 + spread``，
        等价 ``box-shadow: 0 0 0 spread currentcolor``（antd 的覆盖层背景为
        transparent，控件矩形内部不着色）。描边以路径为中心向两侧各展开
        ``width / 2``，故路径取外扩 ``spread / 2``、描边宽 ``spread``、
        圆角 ``border_radius + spread / 2``——与 ``paint_focus_ring`` 同一口径。

        Args:
            context: 图形上下文
            width, height: 控件布局尺寸
            border_radius: 控件圆角（光晕圆角在此基础上随 spread 外扩）
        """
        pulses = self._pulses
        if not pulses or width <= 0.0 or height <= 0.0:
            return
        for pulse in pulses:
            spread = pulse.spread
            if spread <= 0.0:
                continue
            alpha = int(round(WAVE_MAX_ALPHA * (1.0 - pulse.fade_progress) * 255.0))
            if alpha <= 0:
                continue
            half = spread / 2.0
            context.draw_rectangle(
                Rect(-half, -half, float(width) + spread, float(height) + spread),
                fill_color=None,
                border_color=pulse.color.with_alpha(alpha),
                border_width=spread,
                radius=float(border_radius) + half,
            )

    def dispose(self) -> None:
        """停止全部光晕并注销 controller（``on_unmount`` 调用；幂等）。"""
        for pulse in self._pulses:
            self._release(pulse)
        self._pulses.clear()

    # ── 内部 ──

    def _spread_duration(self) -> float:
        """扩散段时长（秒；主题 token 动态读取）。"""
        return motion_duration(self._spread_duration_spec)

    def _total_duration(self) -> float:
        """整段时长：扩散段与淡出段并行起算，取较长者。"""
        return max(self._spread_duration(), self._fade_duration)

    def _advance(self, pulse: WavePulse) -> None:
        """按 controller 线性进度同步光晕的绘制期状态（扩散 + 淡出两段各自动）。"""
        total = self._total_duration()
        if total <= 0.0:
            pulse.spread_progress = 1.0
            pulse.fade_progress = 1.0
            pulse.spread = 0.0
            return
        # controller 走完即 elapsed == total；两段共用同一时钟、各按自身时长归一
        elapsed = max(0.0, min(1.0, float(pulse.controller.value))) * total
        spread_duration = self._spread_duration()
        spread_linear = 1.0 if spread_duration <= 0.0 else min(1.0, elapsed / spread_duration)
        fade_linear = 1.0 if self._fade_duration <= 0.0 else min(1.0, elapsed / self._fade_duration)
        curve = self._curve()
        pulse.spread_progress = spread_linear
        pulse.fade_progress = fade_linear
        # antd 两段都用 motionEaseOutCirc；曲线作用于段内线性进度
        pulse.spread = WAVE_SPREAD * max(0.0, min(1.0, curve.transform(spread_linear)))

    def _curve(self) -> Curve:
        return resolve_curve(self._curve_spec if self._curve_spec is not None else Curves.ease_out_circ)

    def _on_frame(self) -> None:
        """逐帧同步绘制期状态（AGENTS §8.5：变化区域必须主动 ``request_repaint``）。"""
        for pulse in self._pulses:
            self._advance(pulse)
        self._request_repaint()

    def _finish(self, pulse: Optional[WavePulse]) -> None:
        """controller 自然结束/立即收尾：注销并从活跃表移除（幂等）。"""
        if pulse is None or pulse not in self._pulses:
            return
        self._release(pulse)
        self._pulses.remove(pulse)
        # 收尾帧需重绘清掉最后一次半透明光晕（否则残留在表面上）
        self._request_repaint()

    def _release(self, pulse: WavePulse) -> None:
        controller = pulse.controller
        try:
            controller.stop()
            controller.remove_listener(self._on_frame)
        finally:
            manager = animation_manager_of(self._owner)
            if manager is not None:
                manager.unregister(controller)

    def _request_repaint(self) -> None:
        request = getattr(self._owner, "request_repaint", None)
        if callable(request):
            request()
