"""
Badge 徽标组件
出现在图标或文字右上角的徽标数字
"""

from typing import Callable, Optional, Tuple, Union, cast

from ...core import Color, Font, Rect
from ...core.animation import Animatable, AnimationController, CurvedAnimation, Curves, Tween
from ...core.text_utils import estimate_text_width
from ...platform.rendering import IGraphicsContext
from ...theme import Theme, theme_manager
from .._color import ColorLike
from .._metrics import badge_metrics, resolve_component_tokens
from ..attributes import color_attr, reactive_attr
from ..core import BoxConstraints, Component
from ..enums import BadgeStatus
from ..motion import animation_manager_of, motion_curve, motion_duration

# antd v5 Badge 动效规格（v6 沿用，AUDIT_animation §2.1 / §6.4）：
# - 数字 / 圆点出现、离场 zoom 0.3s（theme.duration_slow）easeOutBack；
#   回弹曲线中段越界（峰值约 1.11），用 ``Tween(clamp=False)`` 保留回弹，
#   paint_bounds 按峰值保守外扩。
# - status=processing 呼吸环：antd 固定 1.2s 无限循环（scale 1→2.4、opacity 0.5→0）。
#   周期按 motion token 派生（F-DA-23：动效时长不写死在组件里）：
#   4 × ``theme.duration_slow``（默认 0.3s × 4 = 1.2s）；动效关闭时
#   ``motion_duration()`` 返回 0 → 不注册循环，只显示静态状态点。
_PROCESSING_RING_SLOW_CYCLES = 4
# antd：`0% { transform: scale(0.8); opacity: 0.5 }` → `100% { transform: scale(2.4); opacity: 0 }`
_PROCESSING_RING_MIN_SCALE = 0.8
_PROCESSING_RING_MAX_SCALE = 2.4
_PROCESSING_RING_MAX_ALPHA = 0.5
_BADGE_ZOOM_MAX_SCALE = 1.12

# status 模式的默认短文案（F-DA-23：颜色不再是唯一通道；可用 show_status_text=False 关闭）
_STATUS_LABELS = {
    BadgeStatus.SUCCESS: "成功",
    BadgeStatus.PROCESSING: "处理中",
    BadgeStatus.DEFAULT: "默认",
    BadgeStatus.ERROR: "错误",
    BadgeStatus.WARNING: "警告",
}


def _union_paint_bounds(
    a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]
) -> Tuple[float, float, float, float]:
    """两个 ``(x, y, w, h)`` 绘制边界的保守外包矩形。"""
    ax0, ay0, aw, ah = a
    bx0, by0, bw, bh = b
    x0 = min(ax0, bx0)
    y0 = min(ay0, by0)
    x1 = max(ax0 + aw, bx0 + bw)
    y1 = max(ay0 + ah, by0 + bh)
    return (x0, y0, x1 - x0, y1 - y0)


def _relative_luminance(color: Color) -> float:
    """WCAG 相对亮度（0..1），用于自定义底色下选择对比文字色。"""

    def _channel(value: float) -> float:
        ratio = value / 255.0
        return ratio / 12.92 if ratio <= 0.04045 else ((ratio + 0.055) / 1.055) ** 2.4

    return 0.2126 * _channel(color.r) + 0.7152 * _channel(color.g) + 0.0722 * _channel(color.b)


def _contrast_text_color(background: Color, theme: Theme) -> Color:
    """自定义底色上的文字色：深底白字、浅底深字（不恒白，F-DA-23）。"""
    return theme.white if _relative_luminance(background) <= 0.179 else theme.text


class Badge(Component, Animatable):
    """
    徽标组件

    特性：
    - 支持数字徽标
    - 支持小红点模式
    - 支持自定义颜色
    - 自动定位在子组件右上角
    - 数字超过阈值显示 "99+"

    用法：
        Badge(count=5, child=Text(text="消息"))
        Badge(dot=True, child=Text(text="通知"))
        Badge(count=100, overflow_count=99, child=Text(text="邮件"))
    """

    # ── 声明式属性（reactive_attr）──
    dot = reactive_attr(default=False, invalidates="repaint")
    hidden = reactive_attr(default=False, invalidates="repaint")
    # status 短文案开关（F-DA-23：状态不能只靠颜色表达；可显式关闭）
    show_status_text = reactive_attr(default=True, invalidates="layout")
    _status: Optional[BadgeStatus]
    _status_text: str

    # count/overflow_count 保留手写 property：count 仅接受数值，overflow_count 为正整数
    _count: int
    _overflow_count: int

    @property
    def status(self) -> Optional[BadgeStatus]:
        """状态点模式（success / processing / default / error / warning）。"""
        return self._status

    @status.setter
    def status(self, value: Optional[Union[BadgeStatus, str]]):
        converted = self.convert_enum(value, BadgeStatus) if value is not None else None
        if self._status == converted:
            return
        self._status = converted
        self._sync_processing_animation()
        self.request_layout()
        self.request_repaint()

    @property
    def count(self) -> int:
        return self._count

    @count.setter
    def count(self, value: int):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"Badge.count 仅支持数值，收到 {type(value).__name__}")
        value = int(value)
        if self._count == value:
            return
        self._count = value
        self.request_repaint()

    @property
    def overflow_count(self) -> int:
        return self._overflow_count

    @overflow_count.setter
    def overflow_count(self, value: int):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"Badge.overflow_count 必须是 >= 0 的整数，收到 {value!r}")
        if self._overflow_count == value:
            return
        self._overflow_count = value
        self.request_repaint()
    color: Optional[Color] = color_attr(default=None)
    font_size: Optional[int] = reactive_attr(default=None, invalidates="repaint")

    def __init__(
        self,
        count: int = 0,
        overflow_count: int = 99,
        dot: bool = False,
        hidden: bool = False,
        child: Optional[Component] = None,
        color: Optional[ColorLike] = None,
        font_size: Optional[int] = None,
        status: Optional[Union[BadgeStatus, str]] = None,
        text: str = "",
        show_status_text: bool = True,
        **kwargs,
    ):
        """
        Args:
            count: 徽标显示的数字
            overflow_count: 溢出阈值，超过时显示 "N+"
            dot: 是否显示为小红点模式
            hidden: 是否隐藏徽标
            child: 子组件
            color: 徽标颜色，None 时使用主题 error（antd colorError）
            font_size: 字体大小（None 时使用主题 font_size_sm）
            status: 状态点模式（success / processing / default / error / warning）
            text: 状态点文本（空串时按 status 显示默认短文案）
            show_status_text: status 模式是否显示文案通道（False = 仅状态点）
        """
        super().__init__(**kwargs)

        self._count = 0
        self._overflow_count = 99
        self._status = None
        # 手写 property 的存储字段必须先于首次赋值初始化（setter 会读取）
        self._child = None
        self._status_text = ""
        # 绘制期动效（批次 2）：数字 / 圆点 zoom（0.3s easeOutBack）+ processing 呼吸环。
        # 降级（未挂载 / 无 animation_manager / 动效关闭）由启动点直接落终值；
        # 动画帧只 request_repaint（AGENTS §8.5 / §8.7）。
        self._zoom_value = 0.0
        self._zoom_from = 0.0
        self._zoom_to = 0.0
        self._zoom_tween: Optional[Tween] = None
        self._zoom_visible: Optional[bool] = None
        self._last_visible_dot = False
        self._last_visible_text = ""
        # 最近一次 render 的文本实测宽度（paint_bounds 无上下文时用它兜底估算）
        self._measured_text_width = 0.0
        self._zoom_ctrl = AnimationController(0.0)
        self._zoom_curved = CurvedAnimation(self._zoom_ctrl, Curves.ease_out_back)
        self._zoom_ctrl.add_listener(self._on_zoom_frame)
        # processing 呼吸环：时长在启动期按 motion token 派生（见 _start_processing_animation）
        self._processing_ctrl = AnimationController(0.0)
        self._processing_ctrl.repeat(times=0, auto_reverse=False)
        self._processing_curved = CurvedAnimation(self._processing_ctrl, Curves.ease_in_out)
        self._processing_active = False
        self.color = color  # type: ignore[assignment]
        self.font_size = font_size
        self.count = count
        self.overflow_count = overflow_count
        self.dot = dot
        self.hidden = hidden
        self.status = self.convert_enum(status, BadgeStatus) if status is not None else None
        self.status_text = text
        self.show_status_text = show_status_text
        self.child = child
        # 首帧直接落位（构造态不播动画）；钩子保证直接改 _hovered 类状态后也能同步
        self._sync_zoom(initial=True)
        self._sync_processing_animation()

    @property
    def child(self) -> Optional[Component]:
        """被包裹的子组件（运行期可替换 / 置 None，走组件树挂载卸载）。"""
        return self._child

    @child.setter
    def child(self, value: Optional[Component]):
        if self._child is value:
            return
        old = self._child
        if old is not None and old in self._children:
            self.remove_child(old)
        self._child = value
        if value is not None and value not in self._children:
            self.add_child(value)
        self.request_layout()

    @property
    def status_text(self) -> str:
        """状态点文本（status 模式下显示）。"""
        return self._status_text

    @status_text.setter
    def status_text(self, value: Optional[str]):
        text = "" if value is None else str(value)
        if self._status_text == text:
            return
        self._status_text = text
        self.request_layout()

    @property
    def effective_color(self) -> Color:
        if self.color is not None:
            return self.color
        return cast(Color, resolve_component_tokens("Badge")["bg"])

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值优先于组件 token ``font_size``）。"""
        if self.font_size is not None:
            return self.font_size
        return int(resolve_component_tokens("Badge")["font_size"])

    def _status_geometry(self) -> Tuple[float, float, float]:
        """状态点几何唯一出口：(直径, 水平圆心, 垂直圆心)，局部坐标。

        status 模式只读 ``status_size``；count / dot 模式不调用本方法。
        垂直居中于实际布局高度，即使父约束压小于首选尺寸，状态点与呼吸环
        仍围绕同一圆心绘制，paint_bounds 也据此计算。
        """
        tokens = resolve_component_tokens("Badge")
        side = float(tokens["status_size"])
        return (side, side / 2.0, float(self.height) / 2.0)

    def _status_ring_extent(self) -> float:
        """processing 呼吸环的最大外接直径（与 _render_processing_ring 同源）。"""
        side, _cx, _cy = self._status_geometry()
        return side * _PROCESSING_RING_MAX_SCALE

    # ── 几何 token（F-DA-24：无 Badge metrics 键，偏移量从主题 spacing token 派生）──

    @property
    def _badge_padding(self) -> int:
        """角标内边距（组件 token ``padding``，默认 ``spacing_xxs``）。"""
        return int(resolve_component_tokens("Badge")["padding"])

    @property
    def _badge_inset(self) -> int:
        """角标中心相对右上角的偏移。

        antd：``top: 0; right: 0; transform: translate(50%, -50%)`` —— 角标**中心正好
        落在锚点右上角**，故内缩为 0（不再用 offset // 2）。
        """
        return 0

    def _effective_status_text(self) -> str:
        """status 模式的有效文案（用户文本优先；无文本时按 status 给默认短文案）。"""
        if not self.show_status_text or self._status is None:
            return ""
        if self._status_text:
            return self._status_text
        return _STATUS_LABELS.get(self._status, "")

    # ==================== 动效：数字 zoom + processing 呼吸环 ====================

    def _badge_content_visible(self) -> bool:
        """数字 / 圆点徽标的有效可见性（status 模式不参与 zoom）。"""
        return not self.hidden and (self.dot or self.count > 0)

    def _remember_badge_content(self) -> None:
        """记录离场前形态，退场动画期间按旧文本 / 旧圆点绘制。"""
        self._last_visible_dot = bool(self.dot)
        self._last_visible_text = self._get_display_text()

    def _sync_zoom(self, *, initial: bool = False) -> None:
        """把有效可见性同步为 zoom 目标（render 首行调用，含首帧落位）。"""
        if self._status is not None:
            return
        visible = self._badge_content_visible()
        if initial or self._zoom_visible is None:
            self._zoom_visible = visible
            self._remember_badge_content()
            self._snap_zoom(1.0 if visible else 0.0)
            return
        if visible:
            self._remember_badge_content()
        if visible != self._zoom_visible:
            self._zoom_visible = visible
            self._start_zoom(1.0 if visible else 0.0)

    def _snap_zoom(self, target: float) -> None:
        self._zoom_from = target
        self._zoom_to = target
        self._zoom_value = target
        self._zoom_tween = None
        self._stop_zoom_animation()

    def _start_zoom(self, target: float) -> None:
        """启动出现 / 离场 zoom（0.3s easeOutBack，clamp=False 保留回弹）。"""
        duration = motion_duration("slow")
        manager = animation_manager_of(self)
        if manager is None or duration <= 0.0 or target == self._zoom_value:
            self._snap_zoom(target)
            return
        self._zoom_from = self._zoom_value
        self._zoom_to = target
        self._zoom_tween = Tween(self._zoom_from, target, clamp=False)
        self._zoom_curved._curve = Curves.ease_out_back
        self._zoom_ctrl.duration = duration
        self._zoom_ctrl.reset()
        self._zoom_ctrl.forward()
        manager.register(self._zoom_ctrl)

    def _stop_zoom_animation(self) -> None:
        """停止并注销 zoom controller（降级 / 卸载）。"""
        self._zoom_ctrl.stop()
        manager = animation_manager_of(self)
        if manager is not None:
            manager.unregister(self._zoom_ctrl)

    def _on_zoom_frame(self) -> None:
        """controller listener：逐帧更新绘制进度并请求重绘（AGENTS §8.5）。"""
        tween = self._zoom_tween
        if tween is None:
            return
        if self._zoom_ctrl.is_animation_active():
            self._zoom_value = float(tween.lerp(self._zoom_curved.value))
        else:
            self._zoom_value = tween.end
            self._zoom_tween = None
        self.request_repaint()

    def _sync_processing_animation(self) -> None:
        """按 status 启停 processing 呼吸环（仅挂载后注册，Animatable 直连）。"""
        if self._status is BadgeStatus.PROCESSING:
            self._start_processing_animation()
        else:
            self._stop_processing_animation()

    def _start_processing_animation(self) -> None:
        if self._processing_active:
            return
        if not getattr(self, "_is_mounted", False):
            # 挂载后由 on_mount → _sync_processing_animation 统一启动
            return
        # 装饰循环时长按 motion token 派生（F-DA-23）：4 × duration_slow，
        # 动效关闭（reduced / off）时 motion_duration 返回 0 → 不注册循环帧。
        duration = motion_duration("slow") * _PROCESSING_RING_SLOW_CYCLES
        if duration <= 0.0:
            # 动效关闭：processing 只显示静态状态点（不注册循环动画帧）
            return
        manager = animation_manager_of(self)
        if manager is None:
            return
        self._processing_curved._curve = motion_curve("default")
        self._processing_ctrl.duration = duration
        self._processing_ctrl.reset()
        self._processing_ctrl.forward()
        self._processing_active = True
        manager.register(self)

    def _stop_processing_animation(self) -> None:
        if not self._processing_active:
            return
        self._processing_active = False
        self._processing_ctrl.stop()
        manager = animation_manager_of(self)
        if manager is not None:
            manager.unregister(self)

    # ── Animatable 接口（processing 循环；逐帧失效义务见 AGENTS §8.5） ──

    def on_animation_frame(self, frame) -> None:
        if not self._processing_active:
            return
        self._processing_ctrl.on_animation_frame(frame)
        self.request_repaint()

    def is_animation_active(self) -> bool:
        # 不得混入 visible：隐藏一帧就被 AnimationManager 剪除后无法再续播；
        # 可见性交给 is_animation_paused（保留注册，恢复后从当前进度续播）。
        return self._processing_active

    def is_animation_paused(self) -> bool:
        """有效可见性为 False 时暂停呼吸环（与 _LoadingBase 同一暂停白名单语义）。"""
        node: Optional[Component] = self
        while node is not None:
            if not getattr(node, "visible", True):
                return True
            node = node.parent
        return False

    def stop(self) -> None:
        """``AnimationManager.finish_all()`` 兜底：运行时切到 reduced/off 时停止循环。

        终值落位 = 回到静态状态点（呼吸环只在 active 时绘制）。
        """
        self._stop_processing_animation()

    def on_mount(self):
        super().on_mount()
        self._sync_processing_animation()

    def on_unmount(self):
        self._stop_processing_animation()
        # 落逻辑终值（出现=1 / 离场=0），保留 controller 实例以便再次挂载复用
        self._snap_zoom(self._zoom_to)
        super().on_unmount()

    def _get_display_text(self) -> str:
        if self.dot:
            return ""
        if self.count > self.overflow_count:
            return f"{self.overflow_count}+"
        return str(self.count)

    def get_preferred_size(self) -> Tuple[float, float]:
        if self._child:
            return cast(Tuple[float, float], self._child.get_preferred_size())
        if self._status is not None:
            theme = theme_manager.current_theme
            font_size = self.effective_font_size
            dot_size = self._status_geometry()[0]
            gap = float(theme.spacing_xs)
            text = self._effective_status_text()
            # 无渲染上下文的降级测量：走共享估算器（CJK 全角 + 其余按 metrics 比例）
            ratio = badge_metrics()["text_width_ratio"] / 100.0
            text_w = estimate_text_width(text, font_size, cjk_ratio=ratio) if text else 0.0
            width = dot_size + (gap + text_w if text else 0.0)
            height = max(float(font_size), dot_size) + self._badge_padding * 2
            return (float(width), float(height))
        side = float(self.effective_font_size + self._badge_padding * 2)
        return (side, side)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if self._child:
            child_constraints = BoxConstraints(
                min_width=constraints.min_width,
                max_width=constraints.max_width,
                min_height=constraints.min_height,
                max_height=constraints.max_height,
            )
            child_w, child_h = self._child.layout(child_constraints)
            self._child.set_bounds_internal(0, 0, child_w, child_h)
            # 包装器尺寸跟随子组件，但出口仍统一受父约束钳制
            self.width, self.height = constraints.constrain(child_w, child_h)
        else:
            if self._status is not None:
                self.width, self.height = self.get_preferred_size()
                self.width, self.height = constraints.constrain(self.width, self.height)
            else:
                side = float(self.effective_font_size + self._badge_padding * 2)
                self.width, self.height = constraints.constrain(side, side)
        return (self.width, self.height)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：布局矩形 ∪ 可见子组件绘制边界 ∪ 角标矩形 ∪ processing 呼吸环。

        角标宽高由文本测量决定；此处无法取得渲染上下文（视口剔除必须零渲染依赖），
        用共享估算器 ``estimate_text_width(cjk_ratio=1.0)`` 取保守上界
        （CJK 全角、其余按字号满宽，不小于常规字形实测宽度），并用最近一次 render
        的实测宽度兜底。zoom 回弹峰值 / 呼吸环放大都按命名常量外扩，避免剔除截断。

        覆盖范围（AGENTS §18；只用于视口剔除 / 分层脏区，不扩大命中，也不解除父容器裁剪）：

        - **数字 / 圆点角标**：按 ``render`` 的 zoom 变换（围绕 ``(width - 宽/2, inset)``
          或圆点中心）取峰值 ``_BADGE_ZOOM_MAX_SCALE``。圆点圆心在布局右上角附近，
          上半部分画到布局矩形之上，旧实现直接返回布局矩形会漏掉这部分。
        - **离场 zoom**：``hidden=True`` / ``count=0`` 后到动画结束前仍按离场前记录的
          旧形态绘制，边界继续按旧形态外扩；动画归零后才收回布局矩形。
        - **包裹子组件**：可见子组件按自身 ``paint_bounds()`` 外溢（Button 点击光晕 /
          焦点环、Transform 位移等）并入本组件并集；status 模式同样适用。
        """
        width = float(self.width)
        height = float(self.height)
        bounds: Tuple[float, float, float, float] = (0.0, 0.0, width, height)
        bounds = _union_paint_bounds(bounds, self._child_paint_bounds())

        if self._status is not None:
            dot_size, cx, cy = self._status_geometry()
            # 状态点即使被父约束压小也照常绘制；先并入实际点矩形。
            bounds = _union_paint_bounds(
                bounds, (cx - dot_size / 2.0, cy - dot_size / 2.0, dot_size, dot_size)
            )
            if self._status is BadgeStatus.PROCESSING:
                # 呼吸环与点同心；用实际绘制范围的最大缩放保守并入外接矩形。
                ring_extent = self._status_ring_extent()
                ring = (
                    cx - ring_extent / 2.0,
                    cy - ring_extent / 2.0,
                    ring_extent,
                    ring_extent,
                )
                bounds = _union_paint_bounds(bounds, ring)
            return bounds

        zoom = max(0.0, self._zoom_value)
        visible_now = self._badge_content_visible()
        if visible_now:
            # 目标可见：当前形态生效（静态、入场 zoom 或已渲染的可见态）。
            dots = bool(self.dot)
            text = self._get_display_text()
            drawn = True
        elif self._zoom_visible or zoom > 0.0:
            # 离场 zoom 期间（含 setter 后尚未 render 的过渡态）：render 仍按
            # _last_visible_* 记录的旧形态绘制，边界必须继续按旧形态外扩。
            dots = bool(self._last_visible_dot)
            text = self._last_visible_text
            drawn = True
        else:
            drawn = False
        if not drawn:
            return bounds

        # zoom 回弹（easeOutBack, clamp=False）峰值；静态也取峰值做保守外扩。
        # 离场 tween 从 1→0（负向过冲被 render 的 max(0, zoom) 钳掉），仍取同一
        # 峰值保证整个离场期间边界不收缩（避免旧帧外溢像素变成脏区盲区）。
        scale = _BADGE_ZOOM_MAX_SCALE
        inset = float(self._badge_inset)
        if dots:
            dot_size = float(badge_metrics()["dot_size"])
            cx = width - dot_size / 2.0
            half = dot_size * scale / 2.0
            badge_bounds = (cx - half, inset - half, half * 2.0, half * 2.0)
        else:
            font_size = self.effective_font_size
            pad = self._badge_padding
            base_h = max(float(font_size + pad * 2), float(badge_metrics()["count_size"]))
            text_w = max(estimate_text_width(text, font_size, cjk_ratio=1.0), self._measured_text_width)
            base_w = float(max(text_w + pad * 2, base_h))
            # 与 ``_render_badge`` 同源：未缩放矩形 [cx, cx + base_w] × [inset - h/2, inset + h/2]，
            # zoom 围绕 (cx, inset) 缩放 → 左= cx，右= cx + base_w*scale（保守取峰值）。
            cx = width - base_w / 2.0
            badge_bounds = (
                cx,
                inset - base_h * scale / 2.0,
                base_w * scale,
                base_h * scale,
            )
        return _union_paint_bounds(bounds, badge_bounds)

    def _child_paint_bounds(self) -> Tuple[float, float, float, float]:
        """可见子组件的绘制边界（换算到本组件局部坐标）；无子组件时为布局矩形占位。

        返回布局矩形而不是空矩形，让调用方并集后至少保留布局范围。
        """
        child = self._child
        if child is None or not child.visible:
            return (0.0, 0.0, float(self.width), float(self.height))
        bx, by, bw, bh = child.paint_bounds()
        return (bx + child.offset_x, by + child.offset_y, bw, bh)

    def render(self, context: IGraphicsContext):
        if self._child:
            self._child.paint(context)

        if self._status is not None:
            self._render_status(context)
            return

        self._sync_zoom()
        self._render_badge(context)

    def _render_status(self, context: IGraphicsContext):
        assert self._status is not None
        t = theme_manager.current_theme
        color = {
            BadgeStatus.SUCCESS: t.success,
            BadgeStatus.PROCESSING: t.primary,
            BadgeStatus.DEFAULT: t.text_quaternary,
            BadgeStatus.ERROR: t.error,
            BadgeStatus.WARNING: t.warning,
        }.get(self._status, t.text_quaternary)
        tokens = resolve_component_tokens("Badge")
        font_size = self.effective_font_size
        dot_size, cx, cy = self._status_geometry()
        gap = float(theme_manager.current_theme.spacing_xs)
        if self._status is BadgeStatus.PROCESSING:
            # antd statusProcessing：以状态点为心扩散并淡出的呼吸环（循环时长见 motion token）
            self._render_processing_ring(context, color, cx, cy)
        context.draw_rectangle(
            Rect(cx - dot_size / 2, cy - dot_size / 2, dot_size, dot_size),
            fill_color=color,
            radius=dot_size / 2,
        )
        status_text = self._effective_status_text()
        if status_text:
            font = Font(size=font_size, weight=int(tokens["font_weight"]))
            _, text_h = context.measure_text(status_text, font)
            context.draw_text(
                status_text,
                Rect(dot_size + gap, (self.height - text_h) / 2, self.width - dot_size - gap, text_h),
                font,
                t.text,
            )

    def _render_processing_ring(
        self, context: IGraphicsContext, color: Color, cx: float, cy: float
    ) -> None:
        """绘制 processing 呼吸环（静止不动时不绘制：动效关闭只显示静态状态点）。"""
        if not self._processing_active:
            return
        dot_size = self._status_geometry()[0]
        progress = max(0.0, min(1.0, self._processing_curved.value))
        # antd 关键帧：0% scale(0.8) / opacity .5 → 100% scale(2.4) / opacity 0
        scale = _PROCESSING_RING_MIN_SCALE + (
            _PROCESSING_RING_MAX_SCALE - _PROCESSING_RING_MIN_SCALE
        ) * progress
        alpha = int(_PROCESSING_RING_MAX_ALPHA * 255 * (1.0 - progress))
        if alpha <= 0:
            return
        ring_size = dot_size * scale
        ring_rect = Rect(
            cx - ring_size / 2.0,
            cy - ring_size / 2.0,
            ring_size,
            ring_size,
        )
        context.draw_arc(ring_rect, 0.0, 360.0, color.with_alpha(alpha), 1.0)

    def _render_badge(self, context: IGraphicsContext):
        """绘制数字 / 圆点徽标（出现 / 离场 zoom 为绘制期 scale + opacity）。"""
        zoom = self._zoom_value
        if not self._zoom_visible and zoom <= 0.0:
            return
        # 离场动画期间 count 已归零：按离场前记录的文本 / 圆点形态绘制
        dots = self.dot if self._zoom_visible else self._last_visible_dot
        text = self._get_display_text() if self._zoom_visible else self._last_visible_text
        scale = max(0.0, zoom)
        alpha = max(0.0, min(1.0, zoom))
        tokens = resolve_component_tokens("Badge")
        badge_color = self.effective_color
        theme = theme_manager.current_theme
        # 描边环（F-DA-24）：角标与内容 / 相邻元素之间留 1px 表面色缝隙
        ring_color = tokens["ring"]

        if dots:
            dot_size = float(badge_metrics()["dot_size"])
            cx = self.width - dot_size / 2
            cy = float(self._badge_inset)
            dot_rect = Rect(cx - dot_size / 2, cy - dot_size / 2, dot_size, dot_size)
            self._paint_zoomed(
                context,
                cx,
                cy,
                scale,
                alpha,
                lambda: context.draw_ellipse(
                    dot_rect,
                    fill_color=badge_color,
                    border_color=ring_color,
                ),
            )
        else:
            font_size = self.effective_font_size
            font = Font(size=font_size, weight=int(tokens["font_weight"]))
            pad = self._badge_padding

            tw, th = (
                context.measure_text(text, font)
                if hasattr(context, "measure_text")
                else (len(text) * 7, font_size)
            )
            # 记录实测宽度：paint_bounds（零渲染上下文）用它兜底，避免剔除截断
            self._measured_text_width = float(tw)
            badge_h = max(th + pad, font_size + pad, float(badge_metrics()["count_size"]))
            badge_w = max(tw + pad * 2, badge_h)

            cx = self.width - badge_w / 2
            cy = float(self._badge_inset)

            badge_rect = Rect(cx, cy - badge_h / 2, badge_w, badge_h)
            # 自定义 color：按对比度选白 / 深色文字（F-DA-23，不恒白）
            text_color = tokens["text"] if self.color is None else _contrast_text_color(badge_color, theme)
            text_rect = Rect(cx + (badge_w - tw) / 2, cy - th / 2, tw, th)

            def _paint() -> None:
                context.draw_ellipse(badge_rect, fill_color=badge_color, border_color=ring_color)
                context.draw_text(text, text_rect, font, text_color)

            self._paint_zoomed(context, cx, cy, scale, alpha, _paint)

    @staticmethod
    def _paint_zoomed(
        context: IGraphicsContext,
        center_x: float,
        center_y: float,
        scale: float,
        alpha: float,
        paint: Callable[[], None],
    ) -> None:
        """按 zoom 进度绘制（scale 围绕角标中心；opacity 随进度淡入/淡出）。"""
        if abs(scale - 1.0) <= 1e-6 and alpha >= 1.0 - 1e-6:
            paint()
            return
        context.save()
        if alpha < 1.0 - 1e-6:
            context.set_opacity(alpha)
        if abs(scale - 1.0) > 1e-6:
            context.translate(center_x, center_y)
            context.scale(scale, scale)
            context.translate(-center_x, -center_y)
        try:
            paint()
        finally:
            context.restore()
