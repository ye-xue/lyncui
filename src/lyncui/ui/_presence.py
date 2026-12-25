"""通用 appear / leave（退出中）机制（docs/AUDIT_animation_2026-11-29.md §3.6 / §7.2）。

审计缺口：display 组件（Tag / Alert / Upload 行 / Table 行 / Tree 节点）、控制流
（``For`` / ``Show`` / 路由切换）都没有「退出中」状态，只有浮层基类各自实现了
``visible`` 代理 + ``animate_close(on_done)``（``_picker_base`` / ``_menu_panel`` /
``_anchored_bubble`` 三份同签名雏形，未下沉）。本模块把该模式下沉为**唯一基元**，
复用 ``ui/overlay/_motion.py`` 的 ``OverlayMotion``（禁止再手写 controller + 进度）：

- **目标可见性**（``present``）与**实际存在性**（``is_present``）分离：离场动画
  期间 ``is_present`` 仍为 True，调用方据此继续挂载 / 布局 / 绘制，动画收尾后才
  真正移除；
- **可中断**：退场途中重新 ``show()`` 从当前 pose 续播回显示态，不跳回起点；
- **完成回调**：``on_exit_done``（构造期）/ ``hide(on_done=...)``（单次）在收尾帧
  触发；无窗口 / 动效关闭时**同步跳终值并立即回调**（终值落位，审计 §9.4）；
- **绘制期 pose**：``pose``（opacity / scale / dx / dy / clip）由 ``OverlayMotion``
  计算，动画帧只 ``request_repaint()``，绝不 ``request_layout()``（AGENTS §8.7）；
- **不实现** ``is_animation_paused()``：退场依赖完成回调清理，暂停会永远无法移除
  （GUIDE_animation §5.1）。

接入方式（调用方只做三件事）：

1. 持有一个 ``Presence``（通常在 ``__init__`` 末尾创建，``initial_present=`` 传
   当前是否可见）；
2. 挂载 / 绘制条件用 ``is_present``，绘制时按 ``pose`` 施加绘制期属性；
3. 目标可见性翻转时调用 ``show()`` / ``hide()``，在 ``hide`` 回调里真正卸载 /
   摘层；``on_unmount`` 调用 ``dispose()`` 清理（幂等，卸载后不再回调）。

各类调用方示例::

    # Show（控制流，退出中保留挂载）
    self._presence = Presence(self, duration="base", initial_present=bool(when))
    # when 变 False：
    if self._presence.is_present:
        self._presence.hide(on_done=self._unmount_child)   # 收尾后才卸载
    # render：
    pose = self._presence.pose
    ... 以 pose.opacity 绘制子树 ...

    # For / 列表项（增删过渡）：
    #   删除时先 hide()，is_present 为 True 的条目继续参与布局与绘制；
    #   on_done 里再从 children / _rows 中真正移除（并 request_layout 一次）。

    # 路由切换（appear / leave 交叉）：
    #   旧页面 hide() + 新页面 show()，旧页面 is_present 期间仍绘制（可叠放淡出）。

    # display 组件（Tag / Alert 关闭）：
    #   on_close → presence.hide(lambda: parent.remove_child(self))；
    #   render 读 pose.opacity；组件不可交互（``find_component_at`` 自行判
    #   ``is_leaving``）。

    # MenuPanel / 浮层条目（本模块的第一处真实调用方）：
    #   close_all() 逐面板 hide()，收尾回调里 overlay_host.dispose(panel)。

线程 / 生命周期：全部在主线程（动画帧）执行；``dispose()`` 会丢弃未完成的退场
回调（owner 正在卸载，清理由卸载路径负责）。
"""

from typing import TYPE_CHECKING, Callable, Optional, Union

from ..core import Curve
from ..core.animation import AnimationController
from ..core.logger import logger
from .overlay._motion import VISIBLE_POSE, OverlayMotion, OverlayPose

if TYPE_CHECKING:  # pragma: no cover - 仅类型检查
    from .core import Component

__all__ = ["Presence"]


class Presence:
    """可中断的 appear / leave 基元（退出中仍存在，收尾后回调移除）。

    与 ``OverlayMotion`` 的分工：``OverlayMotion`` 只负责 pose 插值与 settled 通知
    （浮层显隐语义）；``Presence`` 在其上增加**存在性状态机**（present / leaving /
    present-and-animating）与「收尾后才真正移除」的完成回调，供 display / 控制流 /
    路由 / 列表项等非浮层组件复用。

    Args:
        owner: 宿主组件（提供 ``request_repaint`` / ``get_root_window``；用于
            解析 ``animation_manager`` 与逐帧失效）。
        hidden: 隐藏态 pose（入场起点 / 退场终点；默认 ``opacity=0`` 纯淡入淡出）。
        shown: 显示态 pose（默认完全可见）。
        duration: 时长 token（``"fast"`` / ``"base"`` / ``"slow"`` / ``"slower"``）
            或显式秒数；**启动期**解析（主题切换即时生效，动效关闭返回 0）。
        enter_curve: 入场曲线（默认主题 ``easing_enter`` token；接受 ``Curve`` /
            CSS 声明 / 主题 token 名 / antd 曲线名，见 ``resolve_curve``）。
        leave_curve: 退场曲线（默认主题 ``easing_leave`` token）。
        initial_present: 初始是否处于显示态（默认 False = 以隐藏 pose 起步）。
        on_exit_done: 构造期退场完成回调（每次退场收尾都会调用；可与
            ``hide(on_done=...)`` 叠加，构造期回调先执行）。

    状态读取（render 期）：

    - ``pose``：当前绘制期 pose；``present`` / ``is_present``：目标 / 实际存在性；
    - ``is_leaving``：是否正在播放退场（调用方据此禁用命中 / 交互）；
    - ``progress``：0（隐藏）→ 1（显示）的过渡进度。
    """

    __slots__ = (
        "_owner",
        "_motion",
        "_present",
        "_leaving",
        "_disposed",
        "_exit_done",
        "_on_exit_done",
    )

    def __init__(
        self,
        owner: "Component",
        *,
        hidden: Optional[OverlayPose] = None,
        shown: OverlayPose = VISIBLE_POSE,
        duration: Union[str, float, int, None] = "base",
        enter_curve: Union[Curve, str, None] = "enter",
        leave_curve: Union[Curve, str, None] = "leave",
        initial_present: bool = False,
        on_exit_done: Optional[Callable[[], None]] = None,
    ):
        self._owner = owner
        self._present = bool(initial_present)
        self._leaving = False
        self._disposed = False
        self._exit_done: Optional[Callable[[], None]] = None
        self._on_exit_done = on_exit_done
        # 时长 / 曲线只存 spec，由 OverlayMotion 在每次启动期解析 token
        # （禁止构造器快照主题值；动效关闭时 OverlayMotion 内部走同步降级路径）。
        self._motion = OverlayMotion(
            owner,
            hidden=hidden if hidden is not None else OverlayPose(opacity=0.0),
            shown=shown,
            duration=duration,
            enter_curve=enter_curve,
            leave_curve=leave_curve,
            on_settled=self._on_motion_settled,
            initial_open=bool(initial_present),
        )

    # ==================== 状态读取 ====================

    @property
    def present(self) -> bool:
        """目标可见性（``show()`` 后 True，``hide()`` 开始即 False）。"""
        return self._present

    @property
    def is_present(self) -> bool:
        """实际存在性（离场动画期间仍为 True；收尾后转 False）。"""
        return self._present or self._motion.is_animating

    @property
    def is_leaving(self) -> bool:
        """是否正在播放退场动画（期间应禁用交互 / 继续绘制）。"""
        return self._leaving

    @property
    def is_animating(self) -> bool:
        """是否正在推进过渡（入场或退场，含降级路径上的零帧收尾）。"""
        return self._motion.is_animating

    @property
    def progress(self) -> float:
        """当前过渡进度（0 = 隐藏态，1 = 显示态）。"""
        return self._motion.progress

    @property
    def pose(self) -> OverlayPose:
        """当前绘制期 pose（render 读取；透明度 / 缩放 / 位移 / 裁剪）。"""
        return self._motion.pose

    @property
    def animation_controller(self) -> AnimationController:
        """底层 ``AnimationController``（测试 / 排障读取；勿外部驱动）。"""
        return self._motion._ctrl

    # ==================== 驱动 ====================

    def show(self) -> bool:
        """动画到显示态（退场途中调用会中断退场并从当前 pose 续播）。

        Returns:
            True 表示启动了入场动画；False 表示已处于显示态或走了同步降级路径。
        """
        if self._disposed:
            return False
        if self._present and not self._leaving:
            return False
        # 中断退场：丢弃未完成回调（不能对「已重新出现」的组件执行移除清理）
        self._leaving = False
        self._exit_done = None
        self._present = True
        return self._motion.set_open(True)

    def hide(self, on_done: Optional[Callable[[], None]] = None) -> bool:
        """动画到隐藏态，收尾时回调 ``on_done``（无动画环境同步回调）。

        幂等：退场途中重复调用不重启动画，首个完成回调保留（若首个为 None 则
        采用后传入的回调）；``show()`` 会取消未触发的完成回调。

        Returns:
            True 表示已进入异步退场（回调稍后触发）；False 表示同步收尾
            （回调已在本次调用内触发）。
        """
        if self._disposed:
            if on_done is not None:
                on_done()
            return False
        if self._exit_done is None and on_done is not None:
            self._exit_done = on_done
        if self._leaving:
            return True
        if not self._present and not self._motion.is_animating:
            # 从未显示 / 已收尾：立即回调，保证调用方清理路径不被跳过
            self._leaving = True
            self._finish_leave()
            return False
        self._leaving = True
        self._present = False
        return self._motion.set_open(False)

    def snap_present(self, present: bool) -> None:
        """直接跳到显示 / 隐藏态（不播动画；初始化 / 强制落位用，不触发回调）。"""
        if self._disposed:
            return
        self._leaving = False
        self._exit_done = None
        self._present = bool(present)
        self._motion.snap(bool(present))

    # ==================== 内部 ====================

    def _on_motion_settled(self, is_open: bool) -> None:
        if is_open or not self._leaving:
            return
        self._finish_leave()

    def _finish_leave(self) -> None:
        self._leaving = False
        self._present = False
        callbacks = []
        if self._on_exit_done is not None:
            callbacks.append(self._on_exit_done)
        if self._exit_done is not None:
            callbacks.append(self._exit_done)
        # 先清空再回调：回调内重复 hide() / dispose() / 卸载全部幂等
        self._exit_done = None
        for callback in callbacks:
            try:
                callback()
            except Exception:
                logger.exception("[Presence] exit-done callback failed")

    def dispose(self) -> None:
        """停止过渡并注销 controller（owner ``on_unmount`` 调用；幂等）。

        丢弃未完成的退场回调：owner 正在卸载，清理由卸载路径负责（避免回调
        在已卸载组件上执行 dispose / 摘层导致二次卸载或幽灵引用）。

        ``_disposed`` 期间所有驱动调用都是 no-op；owner 被复用（``Show`` 等
        控制流组件 unmount → mount）时必须调用 :meth:`revive` 解除，否则
        过渡静默退化为瞬时跳变（in / out 都不再有动画帧）。
        """
        if self._disposed:
            return
        self._disposed = True
        self._present = False
        self._leaving = False
        self._exit_done = None
        self._on_exit_done = None
        self._motion.dispose()

    def revive(self) -> None:
        """重新挂载后接回过渡（owner ``on_mount`` 调用；幂等）。

        与 :meth:`dispose` 对称：解除 ``_disposed`` 冻结，并让 ``OverlayMotion``
        重新接回 controller listener。``_on_exit_done`` 是构造期回调、不随
        dispose 丢弃，此处无需恢复。
        """
        if not self._disposed:
            self._motion.revive()
            return
        self._disposed = False
        self._leaving = False
        self._motion.revive()
