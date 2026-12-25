"""Tooltip / Popover 共享锚定气泡基座（B4）

两者触发方式（hover / click）与内容样式不同，但气泡共性完全一致：

- 持有锚点组件，按 owner 的 ``_make_placement()`` 构造放置描述；
- ``on_overlay_side_resolved`` 记录翻转/夹取后的实际方向并重绘；
- 箭头尖端 ``_arrow_tip_local``（指向锚点朝向面板一侧的边中点）；
- ``paint_bounds`` 声明箭头/阴影的绘制溢出；
- 纯展示浮层不参与命中（``find_component_at`` 返回 None）；
- 圆角面板 + 箭头轮廓由 ``build_bubble_path`` 统一构建。

显隐动效（antd ``zoom-big-fast``，审计 §2.3 / §4.2）：基类接入
``OverlayMotion`` —— 起点 ``opacity=0 + scale=0.8``、0.1s（``fast``）、
入场 ``ease_out_circ`` / 退场 ``ease_in_out_circ``。缩放原点 = **箭头尖端**
（变换前局部坐标），动画期间尖端保持贴住锚点。``render`` 负责 pose 包装，
子类把内容绘制实现为 ``_render_content``。退场动画结束后由调用方在
``animate_close(on_done)`` 回调中出层（Tooltip / Popover / Popconfirm）。

红线：动画帧只 ``request_repaint()``，绝不 ``request_layout()``；对子树施加
绘制期变换 → ``_allows_subtree_culling = False``（AGENTS §18 / 审计 §6）。
"""

from typing import TYPE_CHECKING, Callable, List, Optional, Protocol, Tuple, Union

from ...core import Rect
from ...core.animation import Curves
from ...platform.rendering import IGraphicsContext
from ..overlay._motion import VISIBLE_POSE, OverlayMotion, OverlayPose
from ..overlay.component import OverlayComponent
from ..overlay.placement import OverlayPlacement, OverlaySide, anchor_edge_point

if TYPE_CHECKING:  # pragma: no cover - 仅类型检查
    from ...platform.rendering import Path


class _BubbleOwner(Protocol):
    """气泡持有的锚点组件契约（Tooltip / Popover 共同实现）。"""

    ARROW_SIZE: int

    @property
    def placement(self) -> OverlaySide: ...

    def _make_placement(self) -> OverlayPlacement: ...


class _AnchoredBubbleBase(OverlayComponent):
    """锚定气泡基类：放置描述 / 解析方向 / 箭头尖端 / 溢出边界 / 命中透明 / 显隐动效。"""

    # 由宿主显式 adopt/release（不使用基类默认层）
    default_layer = None
    overlay_placement: OverlayPlacement

    #: 显隐动效时长 token（antd ``motionDurationFast`` = 0.1s）
    BUBBLE_MOTION_DURATION = "fast"
    #: zoom-big-fast 起始 / 结束缩放（antd ``scale(0.8)`` + fade）
    BUBBLE_HIDDEN_SCALE = 0.8

    def __init__(self, owner: _BubbleOwner):
        super().__init__()
        self._owner = owner
        self._resolved_side = owner.placement
        self.overlay_placement = owner._make_placement()
        # 浮层显隐由 show() 驱动：Component 默认 visible=True 会让首次 adopt
        # 跳过入场动画（详见 OverlayComponent.show() 的幂等守卫）。
        self._visible = False
        # 退场动画状态：_closing 期间仍逻辑可见（保证收尾帧渲染与条目仍在栈内），
        # settled 后置为不可见并回调调用方出层。
        self._closing = False
        self._close_done: Optional[Callable[[], None]] = None
        self._motion = OverlayMotion(
            self,
            hidden=OverlayPose(opacity=0.0, scale=self.BUBBLE_HIDDEN_SCALE),
            shown=VISIBLE_POSE,
            duration=self.BUBBLE_MOTION_DURATION,
            enter_curve=Curves.ease_out_circ,
            leave_curve=Curves.ease_in_out_circ,
            on_settled=self._on_motion_settled,
            initial_open=False,
        )
        # 绘制期对整棵子树施加缩放（原点 = 箭头尖端）：布局坐标不代表实际
        # 绘制位置，禁止框架按布局矩形剔除子树（AGENTS §18 / 审计 §6 红线 4）。
        self._allows_subtree_culling = False

    def on_overlay_side_resolved(self, side: OverlaySide):
        if side != self._resolved_side:
            self._resolved_side = side
            self.request_repaint()

    def _arrow_tip_local(self) -> Tuple[float, float]:
        """箭头尖端在气泡局部坐标中的位置（指向锚点最近边的中点）。

        返回值是**应用 pose 变换前**的坐标；``render`` 以该点为缩放原点
        （动画期间尖端保持贴住锚点）。
        """
        rect = self.overlay_placement.anchor_rect()
        if rect is None:
            return (self.width / 2.0, self.height / 2.0)
        bx, by = self.get_absolute_position()
        tip_x, tip_y = anchor_edge_point(rect, self._resolved_side)
        return (tip_x - bx, tip_y - by)

    # ==================== 显隐动效（zoom-big-fast） ====================

    @property
    def is_closing(self) -> bool:
        """是否正在播放退场动画（期间保留收尾帧渲染，不再参与交互）。"""
        return self._closing

    def show(self):
        """显示气泡并播放入场动画（已显示时幂等，不重启动画）。"""
        if self._visible:
            if not self._closing:
                return
            # 退场途中重新显示：从当前 pose 续播回入场（可中断，不跳回起点）
            self._closing = False
            self._close_done = None
            self._motion.set_open(True)
            return
        super().show()
        self._motion.set_open(True)

    def hide(self):
        """隐藏气泡并播放退场动画（只重绘，不触发布局）。"""
        if not self._visible:
            return
        self.animate_close()

    def animate_close(self, on_done: Optional[Callable[[], None]] = None) -> None:
        """播放退场动画，结束后回调 ``on_done``（无动画环境同步回调）。

        调用方在回调里把气泡从宿主 release 出层；重复调用幂等（保留首个
        完成回调）。退场期间组件仍为逻辑可见（``visible=True``），保证
        收尾帧正常绘制，避免表面残影。
        """
        if not self._visible:
            # 尚未显示 / 已收尾：直接回调，保证调用方清理路径不被跳过
            if on_done is not None:
                on_done()
            return
        if self._closing:
            return
        self._closing = True
        self._close_done = on_done
        # 时长 / 曲线在启动期解析（token 动态读取；motion=off / 无窗口时
        # OverlayMotion 直接跳终值并同步触发 settled → 下方回调同步执行）。
        self._motion.set_open(False)

    def _on_motion_settled(self, is_open: bool):
        if is_open:
            return
        self._finalize_close()

    def _finalize_close(self):
        self._closing = False
        callback = self._close_done
        self._close_done = None
        if self._visible:
            # 退出终值：先置逻辑不可见（不再参与绘制 / 命中），再通知出层
            super().hide()
        if callback is not None:
            callback()

    # ==================== 绘制 ====================

    def render(self, context: IGraphicsContext):
        """pose 包装：以箭头尖端为原点做 zoom + fade（antd zoom-big-fast）。

        子类实现 ``_render_content``。pose 为可见静止态时零开销直通；
        动画帧只重绘（``request_repaint``），不触发布局（AGENTS §8.7）。
        """
        pose = self._motion.pose
        transform = pose.scale != 1.0 or pose.dx != 0.0 or pose.dy != 0.0
        if not transform and pose.opacity >= 1.0:
            self._render_content(context)
            return
        # 原点必须在应用变换前的坐标系求值（tip 贴锚点，缩放时保持不动）
        tip_x, tip_y = self._arrow_tip_local()
        context.save()
        try:
            if transform:
                context.translate(tip_x + pose.dx, tip_y + pose.dy)
                if pose.scale != 1.0:
                    context.scale(pose.scale, pose.scale)
                context.translate(-tip_x, -tip_y)
            if pose.opacity < 1.0:
                context.set_opacity(pose.opacity)
            self._render_content(context)
        finally:
            context.restore()

    def _render_content(self, context: IGraphicsContext):
        """子类实现的实际内容绘制（局部坐标 (0, 0)，不含 pose 变换）。"""
        pass

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """保守绘制边界：面板 ∪ 箭头外扩。

        zoom-big-fast 的 scale 恒 ≤ 1（0.8→1）且缩放原点为箭头尖端，
        绘制内容只会向尖端收缩，不会超出原有「面板 ∪ 箭头」边界，
        因此保留箭头外扩即足够（dx/dy 当前恒为 0）。
        """
        tip_x, tip_y = self._arrow_tip_local()
        arrow = float(self._owner.ARROW_SIZE)
        left = min(0.0, tip_x - arrow)
        top = min(0.0, tip_y - arrow)
        right = max(self.width, tip_x + arrow)
        bottom = max(self.height, tip_y + arrow)
        return (left, top, right - left, bottom - top)

    def find_component_at(self, x: float, y: float):
        # 纯展示浮层不参与命中（触发组件的动作由 Tooltip / Popover 自身处理）
        return None

    def on_mount(self):
        """挂载时接回显隐动效（复用同一实例再挂载：宿主重建子树）。"""
        self._motion.revive()
        super().on_mount()

    def on_unmount(self):
        # 退场动画可能仍在播放：停止 controller / 注销并丢弃回调，避免 owner
        # 卸载后回调仍访问旧宿主。
        self._closing = False
        self._close_done = None
        self._motion.dispose()
        super().on_unmount()


def outward_offset(side: Union[OverlaySide, str], gap: float) -> Tuple[float, float]:
    """主轴外扩 ``gap``、交叉轴不动的放置 offset。

    ``OverlayPlacement.offset`` 的 ``(dx, dy)`` 语义随方向变化：上下方向的
    主轴是 dy，左右方向的主轴是 dx。气泡类浮层只有「离锚点多远」一个意图，
    交叉轴由 ``cross_axis_align="center"`` 负责，故统一由此函数折算。
    """
    if OverlaySide.coerce(side) in (OverlaySide.LEFT, OverlaySide.RIGHT):
        return (float(gap), 0.0)
    return (0.0, float(gap))


def wrap_text(text: str, max_width: float, font_size: float) -> List[str]:
    """按最大宽度逐字符换行（中文 = font_size，其余 = font_size * 0.6）。"""
    lines = []
    current_line = ""
    current_width = 0.0

    for ch in text:
        is_chinese = "\u4e00" <= ch <= "\u9fff"
        char_width = font_size if is_chinese else font_size * 0.6

        if current_width + char_width > max_width and current_line:
            lines.append(current_line)
            current_line = ch
            current_width = char_width
        else:
            current_line += ch
            current_width += char_width

    if current_line:
        lines.append(current_line)
    return lines if lines else [""]


def build_bubble_path(
    context: IGraphicsContext,
    *,
    width: float,
    height: float,
    tip_x: float,
    tip_y: float,
    side: OverlaySide,
    arrow_size: float,
    radius: float,
    clamp_tip: bool = False,
) -> "Path":
    """构建「圆角面板 + 单侧箭头」轮廓（局部坐标，原点 (0, 0)）。

    ``clamp_tip=True`` 时把箭头基座夹在面板边内（Tooltip）；
    ``False`` 时保留原始尖端坐标（Popover）。
    """
    if clamp_tip:
        if side in (OverlaySide.TOP, OverlaySide.BOTTOM):
            tip_x = max(arrow_size, min(tip_x, width - arrow_size))
        else:
            tip_y = max(arrow_size, min(tip_y, height - arrow_size))

    doubled = radius * 2
    path = context.create_path()

    if side == OverlaySide.TOP:
        path.move_to(tip_x - arrow_size, height)
        path.line_to(tip_x, tip_y)
        path.line_to(tip_x + arrow_size, height)
        path.line_to(width - radius, height)
        path.arc_to(Rect(width - doubled, height - doubled, doubled, doubled), 90, -90)
        path.line_to(width, radius)
        path.arc_to(Rect(width - doubled, 0, doubled, doubled), 0, -90)
        path.line_to(radius, 0)
        path.arc_to(Rect(0, 0, doubled, doubled), 270, -90)
        path.line_to(0, height - radius)
        path.arc_to(Rect(0, height - doubled, doubled, doubled), 180, -90)
        path.line_to(tip_x - arrow_size, height)
    elif side == OverlaySide.BOTTOM:
        path.move_to(tip_x - arrow_size, 0)
        path.line_to(tip_x, tip_y)
        path.line_to(tip_x + arrow_size, 0)
        path.line_to(width - radius, 0)
        path.arc_to(Rect(width - doubled, 0, doubled, doubled), 270, 90)
        path.line_to(width, height - radius)
        path.arc_to(Rect(width - doubled, height - doubled, doubled, doubled), 0, 90)
        path.line_to(radius, height)
        path.arc_to(Rect(0, height - doubled, doubled, doubled), 90, 90)
        path.line_to(0, radius)
        path.arc_to(Rect(0, 0, doubled, doubled), 180, 90)
        path.line_to(tip_x - arrow_size, 0)
    elif side == OverlaySide.LEFT:
        path.move_to(width, tip_y - arrow_size)
        path.line_to(tip_x, tip_y)
        path.line_to(width, tip_y + arrow_size)
        path.line_to(width, height - radius)
        path.arc_to(Rect(width - doubled, height - doubled, doubled, doubled), 0, 90)
        path.line_to(radius, height)
        path.arc_to(Rect(0, height - doubled, doubled, doubled), 90, 90)
        path.line_to(0, radius)
        path.arc_to(Rect(0, 0, doubled, doubled), 180, 90)
        path.line_to(width - radius, 0)
        path.arc_to(Rect(width - doubled, 0, doubled, doubled), 270, 90)
        path.line_to(width, tip_y - arrow_size)
    else:  # RIGHT
        path.move_to(0, tip_y - arrow_size)
        path.line_to(tip_x, tip_y)
        path.line_to(0, tip_y + arrow_size)
        path.line_to(0, height - radius)
        path.arc_to(Rect(0, height - doubled, doubled, doubled), 180, -90)
        path.line_to(width - radius, height)
        path.arc_to(Rect(width - doubled, height - doubled, doubled, doubled), 90, -90)
        path.line_to(width, radius)
        path.arc_to(Rect(width - doubled, 0, doubled, doubled), 0, -90)
        path.line_to(radius, 0)
        path.arc_to(Rect(0, 0, doubled, doubled), 270, -90)
        path.line_to(0, tip_y - arrow_size)

    path.close()
    return path


__all__ = [
    "build_bubble_path",
    "outward_offset",
    "wrap_text",
    "_AnchoredBubbleBase",
    "_BubbleOwner",
]
