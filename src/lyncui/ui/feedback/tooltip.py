"""
Tooltip 文字提示组件
鼠标悬停时显示提示信息
"""

from typing import FrozenSet, List, Optional, Tuple, Union, cast

from ...core import Color, Font, Rect
from ...core.events import EventType
from ...core.text_utils import estimate_text_width
from ...platform.rendering import IGraphicsContext
from .._color import ColorLike, coerce_color
from .._metrics import resolve_component_tokens, tooltip_metrics
from .._single_child import SingleChildPropertyMixin
from .._trigger_modes import TriggerSelection, normalize_trigger_modes
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import TooltipPosition, TriggerMode
from ..overlay.placement import AnchorRect, OverlayPlacement, OverlaySide
from ._anchored_bubble import (
    _AnchoredBubbleBase,
    build_bubble_path,
    outward_offset,
    wrap_text,
)
from ._shadow import paint_shadow_group, shadow_group_bounds


class _TooltipBubble(_AnchoredBubbleBase):
    """Tooltip 锚定气泡（独立浮层条目）。

    尺寸由内容测量 + ``OverlayLayer`` 约束决定；位置由 ``OverlayPlacement``
    统一解析（翻转 / 夹取 / resize 跟随）。箭头方向取 ``OverlayLayer`` 布局
    后解析出的实际方向（``on_overlay_side_resolved``），翻转后仍指向锚点。
    """

    def __init__(self, tooltip: "Tooltip"):
        super().__init__(tooltip)
        self._tooltip = tooltip

    def _sync_component(self) -> None:
        component = self._tooltip.component
        # 内容切换：摘除全部旧内容组件（否则 A→B 时 A 仍留在气泡子树内）
        for child in list(self._children):
            if child is not component:
                self.remove_child(child)
        if isinstance(component, Component) and component.parent is not self:
            self.add_child(component)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        tooltip = self._tooltip
        self._sync_component()
        if not tooltip.title and tooltip.component is None:
            self.width = 0.0
            self.height = 0.0
            return (0.0, 0.0)
        tooltip._measure_tooltip()
        self.width, self.height = constraints.constrain(
            tooltip._tooltip_width, tooltip._tooltip_height
        )
        component = tooltip.component
        if isinstance(component, Component):
            padding_h = tooltip.effective_padding_h
            padding_v = tooltip.effective_padding_v
            component.layout(
                BoxConstraints.tight(
                    max(0.0, self.width - padding_h * 2), max(0.0, self.height - padding_v * 2)
                )
            )
            component.set_bounds_internal(
                float(padding_h), float(padding_v), max(0.0, self.width - padding_h * 2),
                max(0.0, self.height - padding_v * 2),
            )
        return (self.width, self.height)

    def _render_content(self, context: IGraphicsContext):
        if not self._tooltip.title and self._tooltip.component is None:
            return
        self._tooltip._render_bubble(context, self.width, self.height, self._resolved_side)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：面板 ∪ 箭头外扩 ∪ 次级阴影外扩（AGENTS §18）。"""
        left, top, width, height = super().paint_bounds()
        sx, sy, sw, sh = shadow_group_bounds(self.width, self.height)
        right = max(left + width, sx + sw)
        bottom = max(top + height, sy + sh)
        left = min(left, sx)
        top = min(top, sy)
        return (left, top, right - left, bottom - top)


class Tooltip(SingleChildPropertyMixin, Component):
    """
    文字提示组件

    特性：
    - 鼠标悬停延迟显示
    - 支持四个方向弹出
    - 支持自定义内容
    - 自动翻转/夹取避免溢出（共享锚定浮层放置协议）
    - 支持自定义延迟时间
    - 支持手动 show/hide 模式（用于 Chart 等场景）
    - 支持指定箭头目标位置
    - 支持自动获取最大 z-index

    用法：
        # 自动模式（鼠标悬停显示）
        Tooltip(
            title="这是一段提示文字",
            child=Text(text="悬停查看")
        )

        # 手动模式
        tooltip = Tooltip(title="提示内容")
        tooltip.show(x=100, y=200)

    """

    # 视口边距（防止 tooltip 紧贴窗口边缘）
    VIEWPORT_MARGIN = 8
    # 气泡与箭头目标点的间距
    BUBBLE_GAP = 6
    # 箭头半宽的**历史默认**：实际值读 ``tooltip_metrics()["arrow_size"]``
    # （antd `sizePopupArrow = 16` → 半宽 8），避免与 Popover 出现双源。
    ARROW_SIZE = 8
    # 最小 tooltip 宽度见 ``tooltip_metrics()["min_width"]``（antd 语义：内容区下限）

    _visible_tooltip: bool
    _position: TooltipPosition
    _component: Optional[Component]

    # ── 声明式属性（reactive_attr）──
    mouse_enter_delay = reactive_attr(default=0.1, invalidates=None)

    # 内容 / 外观属性保留手写 property：气泡单独成组，失效必须归因到气泡所在
    # 视觉组，reactive_attr 只会标脏 Tooltip 所在的 base 组（P1：气泡文字冻结）。
    _title_value: str
    _bg_color_value: Optional[Color]
    _text_color_value: Optional[Color]
    _font_size_value: Optional[int]
    _padding_h_value: Optional[int]
    _padding_v_value: Optional[int]

    @property
    def title(self) -> str:
        """提示文字内容（None 等价空字符串）。"""
        return self._title_value

    @title.setter
    def title(self, value: Optional[str]):
        text = "" if value is None else str(value)
        if self._title_value == text:
            return
        self._title_value = text
        self._sync_bubble_layout()

    @property
    def bg_color(self) -> Optional[Color]:
        return self._bg_color_value

    @bg_color.setter
    def bg_color(self, value: Optional[ColorLike]):
        new_color = coerce_color(value)
        if self._bg_color_value == new_color:
            return
        self._bg_color_value = new_color
        self._request_bubble_repaint()

    @property
    def text_color(self) -> Optional[Color]:
        return self._text_color_value

    @text_color.setter
    def text_color(self, value: Optional[ColorLike]):
        new_color = coerce_color(value)
        if self._text_color_value == new_color:
            return
        self._text_color_value = new_color
        self._request_bubble_repaint()

    @property
    def font_size(self) -> Optional[int]:
        return self._font_size_value

    @font_size.setter
    def font_size(self, value: Optional[int]):
        if self._font_size_value == value:
            return
        self._font_size_value = value
        self._sync_bubble_layout()

    @property
    def padding_h(self) -> Optional[int]:
        return self._padding_h_value

    @padding_h.setter
    def padding_h(self, value: Optional[int]):
        if self._padding_h_value == value:
            return
        self._padding_h_value = value
        self._sync_bubble_layout()

    @property
    def padding_v(self) -> Optional[int]:
        return self._padding_v_value

    @padding_v.setter
    def padding_v(self, value: Optional[int]):
        if self._padding_v_value == value:
            return
        self._padding_v_value = value
        self._sync_bubble_layout()

    def __init__(
        self,
        title: str = "",
        child: Optional[Component] = None,
        placement: Union[TooltipPosition, str] = TooltipPosition.TOP,
        mouse_enter_delay: float = 0.1,
        color: Optional[ColorLike] = None,
        text_color: Optional[ColorLike] = None,
        font_size: Optional[int] = None,
        open: bool = False,
        component: Optional[Component] = None,
        trigger: TriggerSelection = TriggerMode.HOVER,
        **kwargs,
    ):
        """
        Args:
            title: 提示文字内容
            child: 触发提示的子组件（None 则为手动模式）
            placement: 提示框位置（top/bottom/left/right）
            mouse_enter_delay: 悬停延迟显示时间（秒，默认 0.1）
            color: 提示框背景色，None 使用默认值
            text_color: 提示文字颜色，None 使用默认值
            font_size: 字体大小
            open: 初始是否显示（构造 open=True 必须保留）
            component: 自定义提示内容组件（优先级高于 title）
            trigger: 触发方式（hover / click / focus，可传序列组合）
        """
        super().__init__(**kwargs)

        # position setter 有相等性守卫（先读字段），super 后、赋值前初始化
        self._position = TooltipPosition.TOP
        # 浮层/测量内部状态（setter 与 render 读取）
        self._overlay: Optional[_TooltipBubble] = None
        self._visible_tooltip = False
        self._tooltip_width: float = 0
        self._tooltip_height: float = 0
        self._tooltip_lines: List[str] = []
        # 最大宽度由视口动态决定（_measure_tooltip 时计算），不再硬编码
        self._max_width = float("inf")
        self._component: Optional[Component] = None
        self._triggers: FrozenSet[TriggerMode] = normalize_trigger_modes(
            trigger,
            allowed=(TriggerMode.HOVER, TriggerMode.CLICK, TriggerMode.FOCUS),
            param_name="Tooltip.trigger",
        )
        self._show_timer_id: Optional[int] = None
        self._arrow_target_x: Optional[float] = None
        self._arrow_target_y: Optional[float] = None
        # 手写 property 的存储字段必须先于首次赋值初始化（setter 相等守卫会读取）
        self._title_value = ""
        self._bg_color_value = None
        self._text_color_value = None
        self._font_size_value = None
        self._padding_h_value = None
        self._padding_v_value = None

        self.title = title
        self.component = component
        self.placement = self.convert_enum(placement, TooltipPosition)
        self.mouse_enter_delay = mouse_enter_delay
        if open:
            self.open = True
        self._child = child
        self.bg_color = color  # type: ignore[assignment]
        self.text_color = text_color  # type: ignore[assignment]
        self.font_size = font_size

        if self._child:
            self._child.parent = self
            self._children.append(self._child)

            self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
            self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
            self.on(EventType.MOUSE_CLICK, self._handle_mouse_click)
            self._child.on(EventType.FOCUS_IN, self._handle_focus_in)
            self._child.on(EventType.FOCUS_OUT, self._handle_focus_out)

    @property
    def component(self) -> Optional[Component]:
        """自定义提示内容组件（优先级高于 title）。"""
        return self._component

    @component.setter
    def component(self, value: Optional[Component]):
        if self._component is value:
            return
        self._component = value
        # 内容尺寸参与气泡测量：必须重排而非只重绘
        self._sync_bubble_layout()

    @property
    def trigger(self) -> FrozenSet[TriggerMode]:
        """触发方式集合（hover / click / focus 的任意组合）。"""
        return self._triggers

    @trigger.setter
    def trigger(self, value: TriggerSelection):
        converted = normalize_trigger_modes(
            value, allowed=(TriggerMode.HOVER, TriggerMode.CLICK, TriggerMode.FOCUS),
            param_name="Tooltip.trigger",
        )
        if self._triggers == converted:
            return
        self._triggers = converted

    @property
    def placement(self) -> TooltipPosition:
        return self._position

    @placement.setter
    def placement(self, value: Union[TooltipPosition, str]):
        position = self.convert_enum(value, TooltipPosition)
        if self._position == position:
            return
        self._position = position
        if self._visible_tooltip and self._overlay is not None:
            self._push_overlay()
        self._request_bubble_repaint()

    @property
    def effective_color(self) -> Color:
        if self.bg_color is not None:
            return self.bg_color
        # antd 语义：Tooltip 背景 = colorBgSpotlight（组件 token ``bg``）
        return cast(Color, resolve_component_tokens("Tooltip")["bg"])

    @property
    def effective_text_color(self) -> Color:
        if self.text_color is not None:
            return self.text_color
        return cast(Color, resolve_component_tokens("Tooltip")["text"])

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值优先于组件 token ``font_size``）。"""
        if self.font_size is not None:
            return self.font_size
        return int(resolve_component_tokens("Tooltip")["font_size"])

    @property
    def effective_padding_h(self) -> int:
        """最终生效的水平内边距（用户值优先于 metrics 默认值）。"""
        if self.padding_h is not None:
            return int(self.padding_h)
        return int(tooltip_metrics()["padding_h"])

    @property
    def effective_padding_v(self) -> int:
        """最终生效的垂直内边距（用户值优先于 metrics 默认值）。"""
        if self.padding_v is not None:
            return int(self.padding_v)
        return int(tooltip_metrics()["padding_v"])

    # ==================== 放置描述 ====================

    def _make_placement(self) -> OverlayPlacement:
        """按当前模式构造放置描述。

        - 自动模式：锚定 Tooltip 组件自身（其矩形 = 触发子组件区域）；
        - 手动模式（show(x, y)）：锚定窗口坐标点（零尺寸锚点矩形）。
        """
        side = self.placement
        offset = outward_offset(side, self.BUBBLE_GAP)
        if self._arrow_target_x is not None and self._arrow_target_y is not None:
            point_x = float(self._arrow_target_x)
            point_y = float(self._arrow_target_y)

            def _point_rect() -> Optional[AnchorRect]:
                return (point_x, point_y, 0.0, 0.0)

            return OverlayPlacement(
                anchor=None,
                anchor_rect_provider=_point_rect,
                preferred_side=side,
                offset=offset,
                margin=float(self.VIEWPORT_MARGIN),
                cross_axis_align="center",
            )
        return OverlayPlacement(
            anchor=self,
            preferred_side=side,
            offset=offset,
            margin=float(self.VIEWPORT_MARGIN),
            cross_axis_align="center",
        )

    def _push_overlay(self):
        """把气泡采用到宿主的 ``"tooltip"`` 层（已存在时刷新放置描述）。"""
        root = self.get_root_window()
        if root is None:
            return
        if self._overlay is None:
            self._overlay = _TooltipBubble(self)
        bubble = self._overlay
        bubble.overlay_placement = self._make_placement()
        root.overlay_host.adopt(
            bubble,
            layer="tooltip",
            owner=self,
            placement=bubble.overlay_placement,
        )
        bubble.request_layout()

    @property
    def open(self) -> bool:
        """声明式开关：True 显示（当前位置）、False 隐藏。"""
        return self._visible_tooltip

    @open.setter
    def open(self, value: bool):
        if bool(value):
            self.show()
        else:
            self.hide()

    def on_mount(self):
        super().on_mount()
        if self._visible_tooltip:
            self._push_overlay()

    # ==================== 显示 / 隐藏 ====================

    def show(self, x: Optional[float] = None, y: Optional[float] = None):
        """手动显示 Tooltip（重复调用时更新位置，不重启动画）

        Args:
            x: 箭头指向的目标 X 坐标（窗口绝对坐标）
            y: 箭头指向的目标 Y 坐标（窗口绝对坐标）
        """
        if x is not None and y is not None:
            self._arrow_target_x = x
            self._arrow_target_y = y
        else:
            self._arrow_target_x = None
            self._arrow_target_y = None
        self._visible_tooltip = True
        self._push_overlay()
        self._request_bubble_repaint()

    def hide(self):
        """手动隐藏 Tooltip（先播 zoom-big-fast 退场，收尾后再出层）"""
        if not self._visible_tooltip:
            return

        self._visible_tooltip = False
        self._arrow_target_x = None
        self._arrow_target_y = None

        overlay = self._overlay
        root = self.get_root_window()
        if overlay is not None and root is not None:
            def _release() -> None:
                root.overlay_host.release(overlay)

            overlay.animate_close(_release)
        elif overlay is not None:
            # 无窗口上下文（未挂载）：无动画环境，直接出层护卫（幂等）
            overlay.animate_close()

        self._request_bubble_repaint()

    def _request_bubble_repaint(self):
        """标脏 tooltip 气泡实际所在视觉组。

        气泡由浮层栈的 ``_TooltipBubble`` 绘制（独立浮层视觉组），
        而 Tooltip 组件本身在宿主组件树内（如 Select / Chart）——直接对 self
        调用 ``request_repaint()`` 会把脏标记归因到宿主所在组（base 层），
        分层渲染下气泡所在组永远干净、内容冻结（症状：长选项间移动时提示
        不切换；首次上屏由浮层结构变化驱动，故只有更新不生效）。
        未挂载/无浮层（内联渲染）时回退自身。
        """
        overlay = self._overlay
        if overlay is not None and getattr(overlay, "_is_mounted", False):
            overlay.request_repaint()
        else:
            self.request_repaint()

    def _sync_bubble_layout(self):
        """内容 / 字号 / 内边距变化：气泡在独立浮层视觉组内重排（P1 归因修复）。"""
        overlay = self._overlay
        if overlay is not None and getattr(overlay, "_is_mounted", False):
            overlay.request_layout()
        else:
            self.request_layout()

    def on_unmount(self):
        if self._overlay is not None:
            root = self.get_root_window()
            if root is not None:
                # 销毁而非仅出栈：浮层是窗口树中的组件，必须从树移除
                root.overlay_host.dispose(self._overlay)
            self._overlay = None
        super().on_unmount()

    # ==================== 悬停触发 ====================

    def _handle_mouse_enter(self, event):
        if TriggerMode.HOVER in self._triggers and not self.disabled:
            self._schedule_show()

    def _handle_mouse_click(self, event):
        if TriggerMode.CLICK in self._triggers and not self.disabled:
            if self._visible_tooltip:
                self.hide()
            else:
                self.show()

    def _handle_focus_in(self, event):
        if TriggerMode.FOCUS in self._triggers and not self.disabled:
            self._schedule_show()

    def _handle_focus_out(self, event):
        if TriggerMode.FOCUS in self._triggers:
            self._cancel_show_timer()
            self.hide()

    def _schedule_show(self):
        if self._visible_tooltip or not (self.title or self.component is not None):
            return

        window = self.get_root_window()
        timer_manager = getattr(window, "timer_manager", None)
        if window is not None and timer_manager is not None:
            delay_ms = int(self.mouse_enter_delay * 1000)
            self._show_timer_id = timer_manager.set_timer(self._on_show_timer, delay_ms)

    def _on_show_timer(self):
        self._show_timer_id = None
        if not self._visible_tooltip:
            self.show()

    def _cancel_show_timer(self):
        if self._show_timer_id is not None:
            window = self.get_root_window()
            timer_manager = getattr(window, "timer_manager", None)
            if window is not None and timer_manager is not None:
                timer_manager.kill_timer(self._show_timer_id)
            self._show_timer_id = None

    def _handle_mouse_leave(self, event):
        if TriggerMode.HOVER not in self._triggers:
            return
        self._cancel_show_timer()
        if self._visible_tooltip:
            self.hide()

    # ==================== 内容测量 ====================

    def _get_viewport_max_width(self) -> float:
        """获取视口允许的最大 tooltip 宽度（antd：``tooltipMaxWidth = 250`` 与视口取小）"""
        metrics = tooltip_metrics()
        min_width = float(metrics["min_width"])
        cap = float(metrics["max_width"])
        root = self.get_root_window()
        if root and root.width > 0:
            # 视口宽度 - 两侧边距，再受 antd max-width 上限约束
            return max(min_width, min(root.width - self.VIEWPORT_MARGIN * 2, cap))
        # 无窗口上下文时回退到 antd 上限
        return max(min_width, cap)

    @staticmethod
    def _line_width(text: str, font: Font, measure) -> float:
        """单行宽度：有渲染器时用真实字体度量，否则回退估算。"""
        if measure is not None:
            return float(measure(text, font)[0])
        return estimate_text_width(text, font.size)

    def _wrap_segment(self, segment: str, max_width: float, font: Font, measure) -> List[str]:
        """按 max_width 换行；无渲染器时回退到字符宽度估算。"""
        if self._line_width(segment, font, measure) <= max_width:
            return [segment]
        if measure is None:
            return wrap_text(segment, max_width, font.size)

        lines: List[str] = []
        current = ""
        for ch in segment:
            candidate = current + ch
            if current and measure(candidate, font)[0] > max_width:
                lines.append(current)
                current = ch
            else:
                current = candidate
        if current:
            lines.append(current)
        return lines or [""]

    def _measure_tooltip(self):
        """测量 tooltip 尺寸（antd 语义：内容驱动宽度 + 视口约束换行）

        策略：
        1. 先按内容自然宽度计算（不换行）
        2. 若自然宽度 + padding 超过视口上限，则按视口上限换行
        3. 宽度 = max(最长行宽度 + 水平padding*2, MIN_WIDTH)

        宽度使用渲染器真实字体度量——估算值（CJK=字号 / 其余=0.6*字号）
        与实际字形宽度有偏差时，单行气泡会出现左 8px、右 30px 的不对称留白。
        """
        padding_h = self.effective_padding_h
        padding_v = self.effective_padding_v
        min_width = float(tooltip_metrics()["min_width"])
        font_size = self.effective_font_size
        # 行高：font-size 12px → line-height 20px（≈1.67）
        line_height = max(font_size * 1.5, font_size + 6)
        font = Font(size=font_size, weight=int(resolve_component_tokens("Tooltip")["font_weight"]))

        # 视口允许的最大内容宽度（不含 padding）
        viewport_max = self._get_viewport_max_width()
        max_content_width = viewport_max - padding_h * 2
        if max_content_width < 10:
            max_content_width = 10

        if self.component is not None:
            self.component.layout(BoxConstraints(0, max_content_width, 0, float("inf")))
            self._tooltip_width = max(self.component.width + padding_h * 2, min_width)
            self._tooltip_height = self.component.height + padding_v * 2
            self._tooltip_lines = []
            return

        raw_segments = self.title.replace("\r\n", "\n").split("\n")
        all_lines: List[str] = []
        max_line_width = 0.0

        with self.measure_context() as ctx:
            measure = ctx.measure_text if ctx is not None else None
            for segment in raw_segments:
                # 内容宽度在视口范围内时保持原样（内容驱动宽度）；
                # 超出视口范围时按视口上限换行
                wrapped = self._wrap_segment(segment, max_content_width, font, measure)
                all_lines.extend(wrapped)
                for line in wrapped:
                    max_line_width = max(max_line_width, self._line_width(line, font, measure))

        self._tooltip_lines = all_lines if all_lines else [""]
        # tooltip 宽度 = 最长行宽度 + 水平 padding
        self._tooltip_width = max(max_line_width + padding_h * 2, min_width)
        # tooltip 高度 = 行数 * 行高 + 垂直 padding
        self._tooltip_height = len(all_lines) * line_height + padding_v * 2

    # ==================== 布局与渲染 ====================

    def get_preferred_size(self) -> Tuple[float, float]:
        if self._child:
            return self._child.get_preferred_size()
        return (0, 0)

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
            self.width = child_w
            self.height = child_h
        else:
            self.width = 0
            self.height = 0
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        if self._child:
            self._child.paint(context)

    def _render_bubble(
        self, context: IGraphicsContext, tw: float, th: float, side: OverlaySide
    ):
        bubble = self._overlay
        if bubble is None or tw <= 0 or th <= 0:
            return

        arrow_x, arrow_y = bubble._arrow_tip_local()
        bg_color = self.effective_color
        text_color = self.effective_text_color
        radius = float(resolve_component_tokens("Tooltip")["border_radius"])

        path = build_bubble_path(
            context,
            width=tw,
            height=th,
            tip_x=arrow_x,
            tip_y=arrow_y,
            side=side,
            arrow_size=float(tooltip_metrics()["arrow_size"]),
            radius=radius,
            clamp_tip=True,
        )
        # 浮层语言 = 次级阴影 + 浮起底色（Tooltip 沿用 sm 圆角小件角色）
        paint_shadow_group(context, Rect(0.0, 0.0, tw, th), radius)
        context.draw_path(path, fill_color=bg_color)
        path.dispose()

        if self.component is not None:
            self.component.paint(context)
            return
        font = Font(
            size=self.effective_font_size,
            weight=int(resolve_component_tokens("Tooltip")["font_weight"]),
        )
        lines = self._tooltip_lines if self._tooltip_lines else [self.title]
        # 行高与 _measure_tooltip 保持一致
        font_size = self.effective_font_size
        line_height = max(font_size * 1.5, font_size + 6)
        for i, line in enumerate(lines):
            # 文本矩形 = 整行行高：draw_text 在矩形内垂直居中，
            # 只给 font_size 高度会让多余行高全部堆在下方（文字偏上）
            text_rect = Rect(
                float(self.effective_padding_h),
                float(self.effective_padding_v) + i * line_height,
                tw - self.effective_padding_h * 2,
                line_height,
            )
            context.draw_text(line, text_rect, font, text_color)
