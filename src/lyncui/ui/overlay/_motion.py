"""浮层统一动效 pose 基座（docs/AUDIT_animation_2026-11-29.md §3.4 / §7.2）。

审计发现浮层动效有 **4 套并行实现**（``_AnimatedOverlayBase`` 的 fade、``NoticeMotion``
的 slide+fade+让位、``MenuPanel`` 的 zoom+fade、``_PickerOverlay`` 的 fade），而
Select / Cascader / TreeSelect / Dropdown / RangePicker 共用的 ``AnchoredPanel``
**完全没有**显隐动效。本模块提供唯一 pose 基座：

- **单一 pose**：``opacity`` / ``scale`` / ``dx`` / ``dy`` / ``clip`` 逐分量线性插值；
- **可中断反向**：显示中途隐藏（或反之）从当前 pose 续播，不跳回起点；
- **完成回调**：``on_settled(is_open)`` 在动画收尾帧触发（无动画环境同步触发），
  供调用方在退场后释放浮层；
- **动效策略**：档位/时长/曲线全部经 ``ui/motion.py``（``reduced`` / ``off`` 直接
  跳变终值并触发 settled）；
- **绘制期优先**：每帧只 ``request_repaint()``，动画帧绝不 ``request_layout()``。

用法（浮层组件内）::

    self._motion = OverlayMotion(
        self,
        hidden=OverlayPose(opacity=0.0, scale=0.8),
        duration="fast",
        on_settled=self._on_motion_settled,
    )

    def render(self, ctx):
        pose = self._motion.pose
        ctx.save()
        ... 按 pose.opacity / pose.scale / pose.dx / pose.dy 绘制 ...
        ctx.restore()

    def show(self):
        super().show()
        self._motion.set_open(True)

    def hide(self):
        super().hide()
        self._motion.set_open(False)
"""

from typing import Callable, NamedTuple, Optional, Union

from ...core import Curve
from ...core.animation import AnimationController, CurvedAnimation, Curves
from ..motion import animation_manager_of, motion_duration, resolve_curve

__all__ = ["OverlayPose", "OverlayMotion", "VISIBLE_POSE"]


class OverlayPose(NamedTuple):
    """浮层绘制期 pose（默认值 = 完全可见的静止状态）。

    Attributes:
        opacity: 不透明度（0..1）
        scale: 统一缩放（相对组件中心；1 = 原始尺寸，入场 0.8/0.2 起）
        dx: 绘制期 X 平移（逻辑像素；正 = 右移，退场可为负）
        dy: 绘制期 Y 平移（逻辑像素；正 = 下移）
        clip: 纵向可见比例（0..1，从顶部裁剪；用于折叠/揭示类过渡）
    """

    opacity: float = 1.0
    scale: float = 1.0
    dx: float = 0.0
    dy: float = 0.0
    clip: float = 1.0

    def blend(self, other: "OverlayPose", t: float) -> "OverlayPose":
        """按进度 t（0 = self，1 = other）逐分量插值。"""
        ratio = max(0.0, min(1.0, float(t)))
        return OverlayPose(*(a + (b - a) * ratio for a, b in zip(self, other)))


#: 完全可见的静止 pose
VISIBLE_POSE = OverlayPose()


class OverlayMotion:
    """浮层显隐 pose 动画（可中断 + settled 回调 + 动态 token + 降级）。

    Args:
        owner: 浮层组件（提供 ``request_repaint`` / ``get_root_window``）
        hidden: 隐藏态 pose（入场起点 / 退场终点）
        shown: 显示态 pose（默认 ``VISIBLE_POSE``）
        duration: 时长 token（``"fast"`` / ``"base"`` ...）或显式秒数
        enter_curve: 入场曲线（默认 antd ``easeOutCirc``；接受 Curve / CSS / 名称）
        leave_curve: 退场曲线（默认 antd ``easeInOutCirc``）
        on_settled: 收尾回调 ``(is_open: bool)``；无动画环境同步触发
        initial_open: 初始是否处于显示态（默认 False；已显示组件传 True）
    """

    __slots__ = (
        "_owner",
        "_hidden",
        "_shown",
        "_duration_spec",
        "_enter_curve_spec",
        "_leave_curve_spec",
        "_on_settled",
        "_settled_spec",
        "_ctrl",
        "_curved",
        "_progress",
        "_from_progress",
        "_target_open",
    )

    def __init__(
        self,
        owner,
        *,
        hidden: OverlayPose,
        shown: OverlayPose = VISIBLE_POSE,
        duration: Union[str, float, int, None] = "base",
        enter_curve: Union[Curve, str, None] = None,
        leave_curve: Union[Curve, str, None] = None,
        on_settled: Optional[Callable[[bool], None]] = None,
        initial_open: bool = False,
    ):
        self._owner = owner
        self._hidden = hidden
        self._shown = shown
        self._duration_spec = duration
        self._enter_curve_spec = enter_curve if enter_curve is not None else Curves.ease_out_circ
        self._leave_curve_spec = leave_curve if leave_curve is not None else Curves.ease_in_out_circ
        self._on_settled = on_settled
        # 构造期回调快照：dispose 会摘掉 _on_settled（卸载后不得再回调），
        # revive 用它恢复，保证复挂载后收尾语义（退场完成再隐藏）继续生效。
        self._settled_spec = on_settled
        self._ctrl = AnimationController(0.0)
        self._ctrl.add_listener(self._on_frame)
        self._curved: Optional[CurvedAnimation] = None
        self._progress = 1.0 if initial_open else 0.0
        self._from_progress = self._progress
        self._target_open = bool(initial_open)

    # ── 状态读取 ──

    @property
    def progress(self) -> float:
        """当前过渡进度（0 = 隐藏态，1 = 显示态）。"""
        return self._progress

    @property
    def pose(self) -> OverlayPose:
        """当前绘制期 pose（render 读取）。"""
        return self._hidden.blend(self._shown, self._progress)

    @property
    def is_open(self) -> bool:
        """目标状态（True = 正在显示 / 已显示）。"""
        return self._target_open

    @property
    def is_animating(self) -> bool:
        """是否正在播放过渡。"""
        return self._ctrl.is_animation_active()

    @property
    def visible(self) -> bool:
        """动画可见性代理：退场动画期间仍为 True（保证收尾帧渲染与事件拦截）。"""
        return self._target_open or self.is_animating

    # ── 驱动 ──

    def set_open(self, is_open: bool) -> bool:
        """动画到显示 / 隐藏态；返回是否真的启动了动画（降级时 False）。"""
        is_open = bool(is_open)
        if is_open == self._target_open and not self.is_animating:
            return False
        self._target_open = is_open
        target_progress = 1.0 if is_open else 0.0
        duration = motion_duration(self._duration_spec)
        manager = animation_manager_of(self._owner)
        if duration <= 0.0 or manager is None:
            # 降级路径：动效关闭 / 无窗口 → 直接跳终值并同步通知收尾
            self._progress = target_progress
            self._from_progress = target_progress
            self._finish_controller()
            self._notify_settled(is_open)
            return False
        self._from_progress = self._progress
        self._ctrl.duration = duration
        curve = resolve_curve(self._enter_curve_spec if is_open else self._leave_curve_spec)
        if self._curved is None:
            self._curved = CurvedAnimation(self._ctrl, curve)
        else:
            self._curved._curve = curve
        self._ctrl.reset()
        self._ctrl.forward()
        manager.register(self._ctrl)
        self._request_repaint()
        return True

    def show(self) -> bool:
        """动画到显示态。"""
        return self.set_open(True)

    def hide(self) -> bool:
        """动画到隐藏态。"""
        return self.set_open(False)

    def snap(self, is_open: bool) -> None:
        """直接跳到显示 / 隐藏态（不播动画；初始化 / 强制落位用）。"""
        self._target_open = bool(is_open)
        self._progress = 1.0 if is_open else 0.0
        self._from_progress = self._progress
        self._finish_controller()

    # ── 内部 ──

    def _on_frame(self) -> None:
        curve = self._curved
        eased = curve.value if curve is not None else self._ctrl.value
        target = 1.0 if self._target_open else 0.0
        self._progress = self._from_progress + (target - self._from_progress) * eased
        active = self._ctrl.is_animation_active()
        if not active:
            self._progress = target
            self._notify_settled(self._target_open)
        self._request_repaint()

    def _request_repaint(self) -> None:
        request = getattr(self._owner, "request_repaint", None)
        if callable(request):
            request()

    def _finish_controller(self) -> None:
        self._ctrl.stop()
        manager = animation_manager_of(self._owner)
        if manager is not None:
            manager.unregister(self._ctrl)
        self._request_repaint()

    def _notify_settled(self, is_open: bool) -> None:
        callback = self._on_settled
        if callback is not None:
            callback(bool(is_open))

    def dispose(self) -> None:
        """停止动画并注销（组件 ``on_unmount`` 调用；幂等）。

        **保留** ``_on_frame`` listener 与 ``CurvedAnimation``：owner 卸载后可能
        被复用（Tag / Alert 在主题切换重建子树时复用同一实例），再次挂载由
        :meth:`revive` 接回。任一处 ``CurvedAnimation.dispose()`` 会摘掉它在
        controller 上的 listener——controller 仍逐帧推进但 pose 冻结，
        退场动画永不收尾（owner 停在半透明态或 ``visible`` 永不转 False）。
        """
        self._on_settled = None
        self._ctrl.stop()
        manager = animation_manager_of(self._owner)
        if manager is not None:
            manager.unregister(self._ctrl)

    def revive(self) -> None:
        """重新挂载后接回 pose 过渡（owner ``on_mount`` 调用；幂等）。

        与 :meth:`dispose` 对称：确认 ``_on_frame`` 与 ``CurvedAnimation`` 的
        listener 仍在 controller 上，恢复构造期的收尾回调，并把进度对齐到当前
        目标态（unmount 打断的过渡在重建后没有调用方会再次 ``set_open``，
        必须由此落位）。
        """
        self._ctrl.add_listener(self._on_frame)
        curved = self._curved
        if curved is not None:
            curved._parent = self._ctrl
            self._ctrl.add_listener(curved._on_parent_changed)
        self._on_settled = self._settled_spec
        self._progress = 1.0 if self._target_open else 0.0
        self._from_progress = self._progress
        self._finish_controller()
