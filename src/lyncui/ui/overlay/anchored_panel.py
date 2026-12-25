"""交互式锚定面板基类（Select / Picker 等下拉浮层）。

与 ``_AnchoredBubbleBase``（Tooltip / Popover 的被动气泡）互补：
- 面板参与命中与焦点，内容由子类构建；
- 统一 open / close / dispose 生命周期（宿主显式管理，不使用默认层）；
- 放置描述（锚点、方向、间距、边缘翻转/夹取、等宽）在此集中构造；
- **显隐动效统一走 ``OverlayMotion``**（审计 §3.4 / §4.2 的 slide-up）：
  入场从 ``hidden_pose``（透明度 0 / 缩放 0.8 / 下移 8px，缩放原点 = 面板
  顶边中点）过渡到静止 pose，退场反向（enter ``easeOutQuint`` / leave
  ``easeInQuint``，``duration_base`` = 0.2s）；
- ``close()`` **先播退场**、``OverlayMotion`` 收尾（settled）后才
  ``host.release``；动效关闭或无窗口时同步跳终值并立即 release；
- 退场期间 ``visible`` 代理保持 True（渲染收尾帧 + 事件拦截），与
  ``OverlayHandle.is_open``「含退出动画帧」的框架语义一致；不实现
  ``is_animation_paused()``（退场依赖 ``on_settled`` 收尾）。

绘制期 pose 与命中同源（AGENTS §18）：
- 对子树施加绘制期缩放 / 平移，因此置 ``_allows_subtree_culling = False``；
- ``paint_bounds()`` 保守外扩；
- ``find_component_at()`` 对命中点做与 ``render`` 严格互逆的逆变换。

子类约定：内容绘制写在 ``_render_content()`` 中（基类 ``render`` 负责施加
pose），内容命中沿用 ``Component.find_component_at`` 的子树遍历。
"""

from typing import Callable, Optional, Tuple, Union

from ...core import Curve
from ...core.animation import Curves
from .._metrics import overlay_metrics
from ..core import Component
from ._motion import VISIBLE_POSE, OverlayMotion, OverlayPose
from .component import OverlayComponent
from .placement import OverlayPlacement, OverlaySide


class AnchoredPanel(OverlayComponent):
    """锚定在触发组件上的交互面板基类。"""

    # 由宿主显式 adopt/release，不使用默认层
    default_layer = None

    #: 对子树施加绘制期 pose：子组件布局坐标不代表实际绘制位置，禁用子树视口剔除
    #: （AGENTS §18 / 审计 §6 红线 4；与 ``Transform`` 同一约定）。
    _allows_subtree_culling = False

    #: 入场起点 / 退场终点 pose（antd slide-up：scaleY 0.8 + fade + 下移 8px）。
    #: 缩放原点由基类 ``render`` 施加在面板顶边中点（slide-up 语义）。
    #: 几何读 ``overlay_metrics()``（F-INFRA-10；默认值与迁移前一致）；
    #: 子类可用类属性覆盖本 property。
    @property
    def hidden_pose(self) -> OverlayPose:
        """隐藏态 pose：动效几何从 ``ui/_metrics.py`` 读取（默认 0.8 / 8px）。"""
        metrics = overlay_metrics()
        return OverlayPose(
            opacity=0.0,
            scale=float(metrics["hidden_scale_ratio"]) / 100.0,
            dy=float(metrics["hidden_offset_y"]),
        )

    #: 动效时长 token（``"base"`` = 0.2s；审计 §4.2）。
    motion_duration_token: Union[str, float, int] = "base"
    #: 入场曲线（antd slide enter = easeOutQuint）。
    motion_enter_curve: Curve = Curves.ease_out_quint
    #: 退场曲线（antd slide leave = easeInQuint）。
    motion_leave_curve: Curve = Curves.ease_in_quint

    def __init__(
        self,
        owner: Component,
        *,
        anchor: Optional[Component] = None,
        anchor_rect_provider: Optional[Callable[[], Optional[Tuple[float, float, float, float]]]] = None,
        preferred_side: Union[OverlaySide, str] = OverlaySide.BOTTOM,
        gap: Optional[float] = None,
        margin: Optional[float] = None,
        match_anchor_width: bool = False,
        cross_axis_align: str = "start",
        dismiss_on_outside_click: bool = True,
        consume_outside_press: bool = False,
        **kwargs,
    ):
        """构造锚定面板。

        Args:
            owner: 声明所有者（生命周期归属与 release 目标）。
            anchor / anchor_rect_provider: 锚点组件或窗口坐标提供者（二选一）。
            preferred_side: 首选方向（空间不足时按 flip 规则翻转）。
            gap: 沿放置方向与锚点的间距（逻辑像素）；None（默认）读
                ``overlay_metrics()["gap"]``（4px 网格 spacing，默认 4）。
            margin: 与窗口边缘的最小距离；None（默认）读
                ``overlay_metrics()["margin"]``（默认 4）。
            match_anchor_width: 面板是否与锚点等宽。
            cross_axis_align: 交叉轴对齐（``start`` / ``center`` / ``end``）。
            dismiss_on_outside_click: 点击面板外是否关闭。
            consume_outside_press: 外点关闭后是否消费该次按压。
        """
        if anchor is None and anchor_rect_provider is None:
            raise ValueError("AnchoredPanel requires anchor or anchor_rect_provider")
        # 显隐动效设施必须先于 super().__init__：基类 kwargs 循环可能经
        # ``open`` / ``visible`` setter 触发本类重写逻辑（P3 AttributeError 前车之鉴）。
        # 手工管理自身显隐动画的历史子类（如 DatePicker/TimePicker 的 ``_PickerOverlay``
        # 仍自带 fade）重写了 ``open_panel`` / ``close``：沿用其原生命周期，不叠加 pose。
        self._motion_managed = (
            type(self).open_panel is AnchoredPanel.open_panel
            and type(self).close is AnchoredPanel.close
        )
        self._motion: Optional[OverlayMotion] = (
            self._create_motion() if self._motion_managed else None
        )
        self._release_pending = False
        super().__init__(**kwargs)
        self._owner = owner
        # 放置间距：实例参数优先，None 时读 overlay metrics（F-INFRA-09；
        # 默认值 4 与迁移前的构造器字面量一致，显式传值行为不变）。
        self._gap_override: Optional[float] = None if gap is None else float(gap)
        self._margin_override: Optional[float] = None if margin is None else float(margin)
        metrics = overlay_metrics()
        self._effective_gap = (
            float(metrics["gap"]) if self._gap_override is None else self._gap_override
        )
        self._effective_margin = (
            float(metrics["margin"]) if self._margin_override is None else self._margin_override
        )
        side = OverlaySide.coerce(preferred_side)
        offset = (
            (self._effective_gap, 0.0)
            if side in (OverlaySide.LEFT, OverlaySide.RIGHT)
            else (0.0, self._effective_gap)
        )
        self.overlay_placement = OverlayPlacement(
            anchor=anchor,
            anchor_rect_provider=anchor_rect_provider,
            preferred_side=side,
            offset=offset,
            margin=self._effective_margin,
            match_anchor_width=match_anchor_width,
            cross_axis_align=cross_axis_align,
        )
        self.overlay_dismiss_on_outside_click = dismiss_on_outside_click
        self.overlay_consume_outside_press = consume_outside_press

    # ==================== 放置间距 ====================

    @property
    def gap(self) -> float:
        """生效的锚定间距（显式 ``gap=`` 优先，否则读 ``overlay_metrics()["gap"]``）。"""
        return self._effective_gap

    @property
    def margin(self) -> float:
        """生效的窗口边缘最小距离（显式 ``margin=`` 优先，否则读 overlay metrics）。"""
        return self._effective_margin

    # ==================== 动效设施 ====================

    def _create_motion(self) -> OverlayMotion:
        """创建显隐动效（时长 / 曲线在启动期由 ``OverlayMotion`` 动态解析）。"""
        return OverlayMotion(
            self,
            hidden=self.hidden_pose,
            duration=self.motion_duration_token,
            enter_curve=self.motion_enter_curve,
            leave_curve=self.motion_leave_curve,
            on_settled=self._on_motion_settled,
        )

    def _on_motion_settled(self, is_open: bool) -> None:
        """显隐动效收尾：退场结束才真正从宿主出层（release 语义不变）。"""
        if is_open:
            return
        self._finish_close()

    def _finish_close(self) -> None:
        """退场收尾后执行挂起中的 release（幂等）。"""
        if not self._release_pending:
            return
        self._release_pending = False
        root = self._owner.get_root_window()
        if root is None:
            return
        root.overlay_host.release(self)

    # ==================== 显隐语义 ====================

    @property
    def visible(self) -> bool:
        """退场动画期间仍视为可见（保证收尾帧渲染与事件拦截）。"""
        if self._visible:
            return True
        motion = self._motion
        return motion is not None and motion.visible

    @visible.setter
    def visible(self, value: bool):
        if self._visible == value:
            return
        self._visible = value
        motion = self._motion
        if motion is not None and not value:
            # 直接隐藏（宿主 release / 外部 hide）不播退场：同步落终值
            motion.snap(False)
        self.request_layout()

    @property
    def is_open(self) -> bool:
        return self.visible

    @property
    def is_animating(self) -> bool:
        """是否正在播放显隐过渡（供测试 / 调试断言）。"""
        motion = self._motion
        return motion is not None and motion.is_animating

    def open_panel(self) -> None:
        """采用到所有者窗口的 ``popover`` 层（幂等，显示即置顶）。"""
        root = self._owner.get_root_window()
        if root is None:
            # 无窗口降级：不 adopt；动效同步跳显示终值（settled 回调不触发 release）
            if self._motion_managed:
                self._release_pending = False
                self._motion_open(True)
            return
        self._release_pending = False
        root.overlay_host.adopt(
            self,
            layer="popover",
            owner=self._owner,
            placement=self.overlay_placement,
            dismiss_on_outside_click=self.overlay_dismiss_on_outside_click,
            consume_outside_press=self.overlay_consume_outside_press,
        )
        if self._motion_managed:
            self._motion_open(True)

    def close(self) -> None:
        """先播退场，settled 后隐藏并出层（保留实例，可再次 open）。

        动效关闭 / 无窗口 / 已处于关闭态时同步跳终值并立即 release。
        """
        motion = self._motion
        if motion is None:
            # 手工管理动画的子类（历史实现）保持立即出层语义
            self._release_now()
            return
        if self._release_pending:
            # 退场进行中：保持首个 release，不重复启动
            return
        self._release_pending = True
        motion.set_open(False)
        # 降级路径（无窗口 / 动效关闭）``set_open`` 已同步触发 settled → release；
        # 已处于关闭态时不触发 settled，这里兜底同步 release。
        if not motion.is_animating:
            self._finish_close()

    def dispose_panel(self) -> None:
        """销毁面板（卸载并进入终态）。"""
        self._release_pending = False
        self._dispose_motion()
        root = self._owner.get_root_window()
        if root is None:
            return
        root.overlay_host.dispose(self)

    def _release_now(self) -> None:
        """立即出层（不播退场；历史子类 / 无动效路径）。"""
        self._release_pending = False
        root = self._owner.get_root_window()
        if root is None:
            return
        root.overlay_host.release(self)

    def _motion_open(self, is_open: bool) -> None:
        motion = self._motion
        if motion is not None:
            motion.set_open(is_open)

    def _dispose_motion(self) -> None:
        motion = self._motion
        if motion is not None:
            motion.dispose()

    # ==================== 生命周期 ====================

    def on_mount(self):
        if self._motion_managed and self._motion is None:
            # unmount 时 dispose 过动效（再挂载场景）：重建控制器
            self._motion = self._create_motion()
        super().on_mount()

    def on_unmount(self):
        self._release_pending = False
        self._dispose_motion()
        if self._motion_managed:
            self._motion = None
        super().on_unmount()

    # ==================== 绘制期 pose ====================

    @property
    def _pose(self) -> OverlayPose:
        """当前绘制期 pose（无动效子类恒为静止 pose）。"""
        motion = self._motion
        return motion.pose if motion is not None else VISIBLE_POSE

    def render(self, context):
        """应用显隐 pose 后绘制内容（子类实现 ``_render_content``）。

        pose 变换序列：``translate(dx, dy) → 以顶边中点缩放 scale``；
        缩放原点 = 面板顶边中点（antd slide-up 语义）。
        """
        pose = self._pose
        if pose.opacity <= 0.0 and pose.scale <= 0.0:
            return
        context.save()
        try:
            if pose.opacity < 1.0:
                context.set_opacity(pose.opacity)
            if pose.dx != 0.0 or pose.dy != 0.0:
                context.translate(pose.dx, pose.dy)
            if pose.scale != 1.0:
                center_x = self.width / 2.0
                context.translate(center_x, 0.0)
                context.scale(pose.scale, pose.scale)
                context.translate(-center_x, 0.0)
            self._render_content(context)
        finally:
            context.restore()

    def _render_content(self, context):
        """子类内容绘制入口（已处于 pose 变换后的局部坐标系）。"""
        for child in self._children:
            child.paint(context)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：保守包含 pose 平移 / 缩放后的绘制区域（AGENTS §18）。"""
        pose = self._pose
        width, height = self.width, self.height
        scale = pose.scale
        center_x = width / 2.0
        left = min(0.0, center_x * (1.0 - scale) + pose.dx)
        right = max(width, center_x * (1.0 - scale) + width * scale + pose.dx)
        top = min(0.0, pose.dy)
        bottom = max(height, height * scale + pose.dy)
        return (left, top, right - left, bottom - top)

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        """命中测试考虑绘制期 pose：把命中点逆变换回布局坐标再递归。

        ``render`` 的变换序列为 ``p' = S(T(p))``（先平移、再以顶边中点缩放），
        此处严格按逆序还原：先逆缩放、再逆平移，保证视觉位置与可点击区域一致
        （AGENTS §18）。两者顺序不可交换——先减平移会让缩放引入固定的位置偏差。
        """
        if not self.visible:
            return None
        pose = self._pose
        local_x, local_y = x, y
        scale = pose.scale
        if scale != 1.0:
            if scale <= 0.0:
                return None
            center_x = self.width / 2.0
            local_x = center_x + (local_x - center_x) / scale
            local_y = local_y / scale
        if pose.dx != 0.0 or pose.dy != 0.0:
            local_x -= pose.dx
            local_y -= pose.dy
        if not self.contains_point(local_x, local_y):
            return None
        virtual = self.virtual_children
        children = self._children + virtual if virtual else self._children
        for child in reversed(children):
            result = child.find_component_at(local_x - child.offset_x, local_y - child.offset_y)
            if result:
                return result
        return self


__all__ = ["AnchoredPanel"]
