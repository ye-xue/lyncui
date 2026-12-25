"""消息与通知的可中断条目过渡，以及 v6 共享的折叠堆叠 / 列表高度过渡基座。

对齐 antd v6 ``Message`` / ``Notification`` 的共享列表架构
（docs/AUDIT_animation_2026-11-29.md §2.3 / §4.4）：

- :class:`NoticeMotion`：单条目 pose（x/y/opacity/scale/clip）过渡，可中断
  ``move_to``；时长在**启动期**读 ``motion_duration("slow")``
  （antd ``motionDurationSlow = 0.3s``），曲线为 antd ``motionEaseInOut``；
  动效关闭 / 无窗口 / 未挂载时同步落终值并触发完成回调（清理依赖 ``on_end``）。
- :func:`stack_fold_pose`：折叠堆叠的单条目 pose 推导（scale / clip / opacity），
  供 Message（v6 新增 stack 形态）与 Notification（既有折叠）共享。
- :class:`NoticeListHeight`：列表容器高度过渡（v6
  ``height calc(motionDurationSlow * 2) motionEaseInOut motionDurationMid``）；
  只在条目**减少**时过渡、增加时立即落值，动画帧只更新绘制期高度并请求重绘，
  **绝不** ``request_layout()``（AGENTS §8.7 / ADR 0008）。
"""

from typing import Callable, NamedTuple, Optional, Union

from ...core.animation import AnimationController, CurvedAnimation, Curves, Tween
from ..core import Component
from ..motion import animation_manager_of, motion_duration

__all__ = [
    "NOTICE_MOTION_OFFSET",
    "NoticeListHeight",
    "NoticeMotion",
    "NoticePose",
    "STACK_CLIP_HALF",
    "STACK_SCALE_MAX_INDEX",
    "STACK_SCALE_STEP",
    "STACK_VISIBLE_COUNT",
    "StackFoldPose",
    "stack_fold_pose",
]


class NoticePose(NamedTuple):
    """条目绘制期 pose（默认值 = 完全可见的静止状态）。"""

    x: float
    y: float
    opacity: float = 1.0
    scale: float = 1.0
    clip: float = 0.0


#: antd v6 ``notificationMotionOffset = 64``
#: （antd@6.7.2 ``es/notification/style/index.js``：``notificationMotionOffset: 64``）。
#: Message 入场/退场沿用该位移；Notification 起点位移改按卡片宽/高（见 notification.py）。
NOTICE_MOTION_OFFSET = 64.0


class StackFoldPose(NamedTuple):
    """单个条目在折叠堆叠中的绘制期 fold 值（由条目在栈内位置推导）。"""

    opacity: float = 1.0
    scale: float = 1.0
    clip: float = 0.0


#: antd v6 notification 折叠堆叠：``--notification-scale:
#: calc(1 - min(var(--notification-index, 0), 2) * 0.06)``
#: （antd@6.7.2 ``es/notification/style/index.js``）。
STACK_SCALE_STEP = 0.06
#: 缩放衰减最多累计到栈内第 2 层（antd ``min(index, 2)``）。
STACK_SCALE_MAX_INDEX = 2
#: 非首条卡片裁掉一半（top 位置保留下半 / bottom 位置保留上半）。
STACK_CLIP_HALF = 0.5
#: 折叠堆叠最多完整显示 3 层（antd v6 ``DEFAULT_COLLAPSED_STACK_VISIBLE_COUNT = 3``）。
STACK_VISIBLE_COUNT = 3


def stack_fold_pose(
    index: int,
    *,
    collapsed: bool,
    visible_count: int = STACK_VISIBLE_COUNT,
    scale_step: float = STACK_SCALE_STEP,
) -> StackFoldPose:
    """按条目在折叠堆叠中的位置（0 = 最前/最新）推导绘制期 fold pose。

    Args:
        index: 栈内位置（0 = 最前，越往后越早/越靠内）。
        collapsed: 是否处于折叠堆叠状态；False 返回完全展开 pose。
        visible_count: 折叠时仍可见的层数（超出部分 opacity=0，仅保留状态）。
        scale_step: 每层缩放衰减（antd notification 0.06；Message 取 0.05）。

    展开态下缩放 / 裁剪 / 透明度全部归位；折叠态下 ``scale`` 最多衰减到
    ``index = 2`` 层，非首条通过 ``clip = 0.5`` 折叠为「露出一半」的堆叠层。
    """
    if not collapsed:
        return StackFoldPose()
    depth = min(max(int(index), 0), STACK_SCALE_MAX_INDEX)
    return StackFoldPose(
        opacity=1.0 if index < visible_count else 0.0,
        scale=1.0 - depth * float(scale_step),
        clip=STACK_CLIP_HALF if index > 0 else 0.0,
    )


class NoticeMotion:
    """消息 / 通知单条目 pose 过渡（可中断 + token 时长 + 降级路径）。

    时长在**启动期**读取 ``motion_duration("slow")``（antd
    ``motionDurationSlow``），不在构造器快照主题；动效关闭（``reduced`` /
    ``off``）、无窗口或未挂载时直接落终值并触发完成回调，保证条目仍能移除。
    每帧只 ``request_repaint()``（分层渲染下只更新浮层条目表面）。
    """

    #: 默认 antd Message 条目 ``transition ... motionDurationMid = 0.2s``；
    #: Notification 条目同为 0.2s。启动期经 ``motion_duration`` 解析（不缓存主题值）。
    DURATION_TOKEN = "base"
    #: antd ``motionEaseInOut = cubic-bezier(0.645, 0.045, 0.355, 1)``。
    CURVE = Curves.ease_in_out_cubic
    #: antd v6 ``notificationMotionOffset = 64``（Message 固定位移；保留旧引用）。
    DISTANCE = NOTICE_MOTION_OFFSET

    def __init__(self, owner: Component, initial: NoticePose):
        self.owner = owner
        self.target = initial
        # 时长在 move_to 启动期写入；构造期留 0 以免快照主题 token。
        self.controller = AnimationController(0.0, on_end=self._finish)
        self.curved = CurvedAnimation(self.controller, self.CURVE)
        self._tweens = [Tween(value, value) for value in initial]
        self._on_complete: Optional[Callable[[], None]] = None
        # 条目内移动只影响绘制：请求重绘让分层渲染只更新浮层表面；
        # 请求布局会把整窗（含页面内容）标脏并逐帧全量重绘。
        self.controller.add_listener(owner.request_repaint)

    @property
    def value(self) -> NoticePose:
        progress = self.curved.value
        return NoticePose(*(tween.lerp(progress) for tween in self._tweens))

    @property
    def is_animating(self) -> bool:
        """是否正在推进过渡（降级路径下恒为 False）。"""
        return self.controller.is_animation_active()

    def move_to(
        self,
        target: NoticePose,
        on_complete: Optional[Callable[[], None]] = None,
        *,
        duration: Union[str, float, int, None] = None,
    ) -> None:
        """从当前 pose 中断续播到新目标；``duration`` 覆盖默认时长 token。"""
        if target == self.target:
            if on_complete is not None:
                self._on_complete = on_complete
                if not self.controller.is_running:
                    self._finish()
            return
        current = self.value
        self.target = target
        self._on_complete = on_complete
        manager = animation_manager_of(self.owner)
        resolved = motion_duration(self.DURATION_TOKEN if duration is None else duration)
        if resolved <= 0.0 or manager is None:
            # 降级：动效关闭 / 无窗口 / 未挂载 → 同步落终值并触发完成回调
            # （依赖 on_end 的条目移除必须走这里，不能停在中间态）。
            self._tweens = [Tween(value, value) for value in target]
            self.controller.duration = 0.0
            self.controller.stop()
            self._finish()
            return
        self._tweens = [Tween(start, end) for start, end in zip(current, target)]
        self.controller.duration = resolved
        self.controller.reset()
        self.controller.forward()
        manager.register(self.controller)

    def _finish(self) -> None:
        callback = self._on_complete
        self._on_complete = None
        if callback is not None:
            callback()

    def dispose(self) -> None:
        self._on_complete = None
        self.controller.stop()
        self.controller.remove_listener(self.owner.request_repaint)
        self.curved.dispose()
        manager = animation_manager_of(self.owner)
        if manager is not None:
            manager.unregister(self.controller)


class NoticeListHeight:
    """列表容器高度过渡（绘制期；antd v6 共享列表 ``-decrease`` 过渡）。

    v6 ``.ant-notification-list-content``：``will-change: height, transform``、
    ``&-decrease { transition: height calc(motionDurationSlow * 2)
    motionEaseInOut motionDurationMid }``——即**条目减少**时高度用时
    ``2 × slow``（0.6s）、延迟 ``base``（0.2s）过渡；增加时立即落值。

    本实现只把高度当作**绘制期值**：状态变化点由调用方完成一次布局并
    ``sync()``，动画帧只更新 ``value`` 并请求重绘，绝不 ``request_layout()``。
    动效关闭 / 无窗口时同步落值（无动画降级）。
    """

    #: antd ``motionDurationSlow`` ×2 = 0.6s。
    DURATION_TOKEN = "slow"
    SHRINK_FACTOR = 2.0
    #: antd ``motionDurationMid`` = 0.2s（CSS transition delay）。
    DELAY_TOKEN = "base"
    #: antd ``motionEaseInOut``。
    CURVE = Curves.ease_in_out_cubic

    def __init__(self, owner: Component, *, initial: float = 0.0):
        self.owner = owner
        self._value = max(0.0, float(initial))
        self._target = self._value
        self._from = self._value
        self._delay = 0.0
        self._span = 0.0
        self.controller = AnimationController(0.0)
        self.controller.add_listener(self._on_frame)

    # ── 状态读取 ──

    @property
    def value(self) -> float:
        """当前绘制期高度（render / 命中读取）。"""
        return self._value

    @property
    def target(self) -> float:
        """目标高度（布局落值）。"""
        return self._target

    @property
    def is_animating(self) -> bool:
        """是否正在推进高度过渡。"""
        return self.controller.is_animation_active()

    # ── 驱动 ──

    def sync(self, target: float) -> float:
        """同步目标高度并返回当前绘制期高度（布局期调用）。

        增长立即落值（v6 只在 ``-decrease`` 过渡）；收缩从当前值过渡到目标，
        时长 / 延迟 / 曲线在启动期读取 token。
        """
        target = max(0.0, float(target))
        if target == self._target:
            return self._value
        self._target = target
        if target > self._value:
            self._snap(target)
            return self._value
        duration = motion_duration(self.DURATION_TOKEN)
        delay = motion_duration(self.DELAY_TOKEN)
        manager = animation_manager_of(self.owner)
        if duration <= 0.0 or manager is None:
            # 降级：动效关闭 / 无窗口 → 直接落值，不注册动画帧
            self._snap(target)
            return self._value
        self._from = self._value
        self._delay = delay
        self._span = duration * self.SHRINK_FACTOR
        self.controller.duration = self._delay + self._span
        self.controller.reset()
        self.controller.forward()
        manager.register(self.controller)
        self._request_repaint()
        return self._value

    def snap(self, height: float) -> None:
        """立即落值（初始化 / 强制收尾用，不播动画）。"""
        self._snap(max(0.0, float(height)))

    def _snap(self, target: float) -> None:
        self._target = target
        self._from = target
        self._value = target
        self.controller.stop()
        self.controller.duration = 0.0
        manager = animation_manager_of(self.owner)
        if manager is not None:
            manager.unregister(self.controller)

    def _on_frame(self) -> None:
        controller = self.controller
        if not controller.is_animation_active() or self._span <= 0.0:
            self._value = self._target
        else:
            elapsed = controller.value * controller.duration
            if elapsed <= self._delay:
                progress = 0.0
            else:
                progress = self.CURVE.transform((elapsed - self._delay) / self._span)
            self._value = self._from + (self._target - self._from) * progress
        self._request_repaint()

    def _request_repaint(self) -> None:
        request = getattr(self.owner, "request_repaint", None)
        if callable(request):
            request()

    def dispose(self) -> None:
        """停止过渡并注销（``on_unmount`` 调用；幂等）。"""
        self.controller.stop()
        self.controller.remove_listener(self._on_frame)
        manager = animation_manager_of(self.owner)
        if manager is not None:
            manager.unregister(self.controller)
