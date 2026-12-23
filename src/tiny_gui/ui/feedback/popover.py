"""
Popover 气泡卡片组件
鼠标点击/悬停时弹出气泡式卡片
"""

from typing import Callable, FrozenSet, Optional, Tuple, Union

from ...core import Font, Rect
from ...core.events import EventType
from ...core.text_utils import estimate_text_width
from ...platform.rendering import IGraphicsContext
from .._metrics import popover_metrics, resolve_component_tokens
from .._single_child import SingleChildPropertyMixin
from .._trigger_modes import TriggerSelection, normalize_trigger_modes
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import PopoverPosition, TriggerMode
from ..overlay.placement import OverlayPlacement, OverlaySide
from ._anchored_bubble import (
    _AnchoredBubbleBase,
    build_bubble_path,
    outward_offset,
    wrap_text,
)
from ._shadow import paint_shadow_group, shadow_group_bounds


class _PopoverBubble(_AnchoredBubbleBase):
    """Popover 锚定气泡（独立浮层条目）。

    尺寸由标题/正文内容测量 + ``OverlayLayer`` 约束决定；位置与翻转/夹取由
    ``OverlayPlacement`` 统一解析。箭头方向取解析后的实际方向。

    显隐动效：antd Popover（以及继承它的 Popconfirm）用 ``zoom-big`` =
    ``motionDurationMid``(0.2s)，不是 Tooltip 的 ``zoom-big-fast``(0.1s)。
    """

    #: antd `initZoomMotion(token, 'zoom-big')`（es/popover/style/index.js:163）
    BUBBLE_MOTION_DURATION = "base"

    def __init__(self, popover: "Popover"):
        super().__init__(popover)
        self._popover = popover

    def _on_overlay_outside_press(self, x: float, y: float):
        self._popover._hide_popover()

    # ==================== 尺寸测量 ====================

    def _sync_content(self) -> None:
        content = self._popover.content
        if isinstance(content, Component):
            if content.parent is not self:
                self.add_child(content)
        else:
            for child in list(self._children):
                if child is not self._popover._child:
                    self.remove_child(child)
        self._popover._content_child = content if isinstance(content, Component) else None

    def _measure(self, max_width: float) -> Tuple[float, float]:
        popover = self._popover
        self._sync_content()
        if not popover.title and not popover.content:
            # 无标题/正文时不占位（旧实现同样不绘制空气泡）
            return (0.0, 0.0)
        tokens = resolve_component_tokens("Popover")
        padding = popover_metrics()
        padding_h = float(padding["padding_h"])
        title_font_size = int(tokens["title_font_size"])
        content_font_size = int(tokens["content_font_size"])
        # antd Popover：默认 width: max-content + maxWidth: 100vw。
        # metrics width = 0 表示内容驱动；组件覆盖 / 实例 width 可固定宽度。
        fixed_width = popover.popover_width
        if fixed_width <= 0.0:
            fixed_width = float(padding["width"])
        if fixed_width > 0.0:
            width = min(fixed_width, max_width)
        else:
            natural = max(
                estimate_text_width(popover.title, title_font_size) if popover.title else 0.0,
                (
                    popover.content.get_preferred_size()[0]
                    if isinstance(popover.content, Component)
                    else estimate_text_width(str(popover.content), content_font_size)
                ),
            )
            width = min(max(1.0, natural + padding_h * 2), max_width)
            if popover.title:
                # antd titleMinWidth 仅作用于内容驱动宽度（max-content），
                # 显式 width 覆盖保持优先
                title_min_width = float(padding["title_min_width"])
                if title_min_width > 0.0:
                    width = min(max(width, title_min_width), max_width)
        title_h = (
            title_font_size + padding["title_gap"] + padding["divider_gap"]
            if popover.title
            else 0
        )
        content_width = max(10.0, width - padding_h * 2)
        if isinstance(popover.content, Component):
            _, content_h = popover.content.layout(
                BoxConstraints(0, content_width, 0, float("inf"))
            )
        else:
            lines = wrap_text(popover.content, content_width, content_font_size)
            content_h = len(lines) * (content_font_size + padding["line_spacing"])
        height = title_h + content_h + padding["padding_v"] * 2
        return (width, height)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self._measure(constraints.max_width)
        self.width, self.height = constraints.constrain(pref_w, pref_h)
        content = self._popover.content
        if isinstance(content, Component):
            padding = popover_metrics()
            tokens = resolve_component_tokens("Popover")
            y = float(padding["padding_v"])
            if self._popover.title:
                y += int(tokens["title_font_size"]) + padding["title_gap"]
            content_width = max(10.0, self.width - padding["padding_h"] * 2)
            content.layout(
                BoxConstraints.tight(content_width, max(0.0, self.height - y - padding["padding_v"]))
            )
            content.set_bounds_internal(
                float(padding["padding_h"]),
                y,
                content_width,
                max(0.0, self.height - y - padding["padding_v"]),
            )
        return (self.width, self.height)

    def _render_content(self, context: IGraphicsContext):
        self._popover._render_bubble(context, self.width, self.height, self._resolved_side)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        left, top, width, height = super().paint_bounds()
        sx, sy, sw, sh = shadow_group_bounds(self.width, self.height)
        right = max(left + width, sx + sw)
        bottom = max(top + height, sy + sh)
        left = min(left, sx)
        top = min(top, sy)
        return (left, top, right - left, bottom - top)


class Popover(SingleChildPropertyMixin, Component):
    """
    气泡卡片组件

    特性：
    - 支持点击或悬停触发
    - 支持四个方向弹出
    - 支持标题和内容
    - 支持自定义宽度
    - 点击外部关闭
    - 自动翻转/夹取避免溢出（共享锚定浮层放置协议）

    用法：
        Popover(
            title="提示",
            content="这是一段说明文字",
            child=Button(text="点击查看")
        )

    """

    # 气泡与宿主组件边缘的间距
    BUBBLE_GAP = 8
    # 箭头半宽（脏区保守外扩量）
    ARROW_SIZE = 6
    # 视口边距（防止气泡紧贴窗口边缘）
    VIEWPORT_MARGIN = 8

    # ── 声明式属性（reactive_attr）──
    # 可见性由 show/hide 驱动，仅作为浮层绘制开关（气泡不在宿主所在的 base 组）
    popover_visible = reactive_attr(default=False, invalidates=None)

    _triggers: FrozenSet[TriggerMode]
    _title: str
    _content: Union[str, Component]
    _content_child: Optional[Component]
    _position: PopoverPosition

    @property
    def trigger(self) -> FrozenSet[TriggerMode]:
        """触发方式集合（hover / click / focus 的任意组合）。"""
        return self._triggers

    @trigger.setter
    def trigger(self, value: TriggerSelection):
        converted = normalize_trigger_modes(
            value, allowed=(TriggerMode.HOVER, TriggerMode.CLICK, TriggerMode.FOCUS),
            param_name="Popover.trigger",
        )
        if self._triggers == converted:
            return
        self._triggers = converted

    @property
    def title(self) -> str:
        return self._title

    @title.setter
    def title(self, value: str):
        if self._title == value:
            return
        self._title = value
        self._request_bubble_update(layout=True)

    @property
    def content(self) -> Union[str, Component]:
        return self._content

    @content.setter
    def content(self, value: Union[str, Component]):
        if self._content is value or self._content == value:
            return
        self._content = value
        self._request_bubble_update(layout=True)

    @property
    def placement(self) -> PopoverPosition:
        return self._position

    @placement.setter
    def placement(self, value: Union[PopoverPosition, str]):
        position = self.convert_enum(value, PopoverPosition)
        if self._position == position:
            return
        self._position = position
        if self.popover_visible and self._overlay is not None:
            self._push_overlay()
        self._request_bubble_update(layout=True)

    _popover_width: Optional[float]

    @property
    def popover_width(self) -> float:
        """气泡卡片固定宽度（0 = 内容驱动 max-content）。"""
        return float(self._popover_width or 0.0)

    @popover_width.setter
    def popover_width(self, value: float):
        converted = float(value)
        if converted <= 0:
            raise ValueError(f"Popover.popover_width 必须大于 0，收到 {value!r}")
        if getattr(self, "_popover_width", None) == converted:
            return
        self._popover_width = converted
        self._request_bubble_update(layout=True)

    def __init__(
        self,
        title: str = "",
        content: Union[str, Component] = "",
        child: Optional[Component] = None,
        placement: Union[PopoverPosition, str] = PopoverPosition.TOP,
        trigger: TriggerSelection = TriggerMode.HOVER,
        width: Optional[float] = None,
        on_open_change: Optional[Callable[[bool], None]] = None,
        open: bool = False,
        **kwargs,
    ):
        """
        Args:
            title: 卡片标题
            content: 卡片内容文字
            child: 触发气泡的子组件
            placement: 气泡弹出位置（top/bottom/left/right，默认 top）
            trigger: 触发模式（hover/click，默认 hover）
            width: 气泡卡片固定宽度（None = 内容驱动 max-content，受窗口宽度约束）
            on_open_change: 开合变化回调，接收 open 布尔值
            open: 初始是否显示
        """
        super().__init__(**kwargs)

        # 纯内部状态（无 property）
        self._child = child
        self._on_open_change = on_open_change
        self._overlay: Optional[_PopoverBubble] = None

        # title/content/position 的 setter 有相等守卫（先读字段），super 后、赋值前初始化
        self._title = ""
        self._content: Union[str, Component] = ""
        self._content_child = None
        self._position = PopoverPosition.TOP
        self._triggers: FrozenSet[TriggerMode] = normalize_trigger_modes(
            trigger,
            allowed=(TriggerMode.HOVER, TriggerMode.CLICK, TriggerMode.FOCUS),
            param_name="Popover.trigger",
        )

        # property 参数走 setter
        self._popover_width = None
        self.title = title
        self.content = content
        self.placement = self.convert_enum(placement, PopoverPosition)
        if width is not None:
            self.popover_width = width

        if self._child:
            self._child.parent = self
            self._children.append(self._child)

        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        if self._child is not None:
            self._child.on(EventType.FOCUS_IN, self._handle_focus_in)
            self._child.on(EventType.FOCUS_OUT, self._handle_focus_out)
        # 捕获阶段：子组件（如可选文本）可能 stop_propagation，触发器的
        # 开合必须在子组件处理前完成（与锚点“点击即内部”语义配套）。
        self.on(EventType.MOUSE_CLICK, self._handle_mouse_click, capture=True)
        if open:
            self._show_popover()

    def on_mount(self):
        super().on_mount()
        if self.popover_visible:
            self._push_overlay()
            self._request_bubble_update(layout=True)

    # ==================== 放置描述 ====================

    def _make_placement(self) -> OverlayPlacement:
        return OverlayPlacement(
            anchor=self,
            preferred_side=self.placement,
            offset=outward_offset(self.placement, self.BUBBLE_GAP),
            margin=float(self.VIEWPORT_MARGIN),
            cross_axis_align="center",
        )

    def _push_overlay(self):
        root = self.get_root_window()
        if root is None:
            return
        if self._overlay is None:
            self._overlay = _PopoverBubble(self)
        bubble = self._overlay
        bubble.overlay_placement = self._make_placement()
        root.overlay_host.adopt(
            bubble,
            layer="popover",
            owner=self,
            placement=bubble.overlay_placement,
            dismiss_on_outside_click=True,
        )
        bubble.request_layout()

    @property
    def open(self) -> bool:
        """声明式开关：True 显示气泡、False 隐藏（走 adopt/release）。"""
        return self.popover_visible

    @open.setter
    def open(self, value: bool):
        if bool(value):
            self._show_popover()
        else:
            self._hide_popover()

    @property
    def on_open_change(self) -> Optional[Callable[[bool], None]]:
        """开合变化回调（接收 open 布尔值；可运行时替换/置 None）。"""
        return self._on_open_change

    @on_open_change.setter
    def on_open_change(self, value: Optional[Callable[[bool], None]]):
        self._on_open_change = value

    def _request_bubble_update(self, layout: bool = False):
        """标脏气泡所在视觉组（内容/尺寸变化需重布局，颜色变化只需重绘）。

        气泡由浮层栈的 ``_PopoverBubble`` 绘制（独立浮层视觉组），宿主组件在
        base 层；直接对 self 调用只会标脏 base 组，分层渲染下气泡表面永远干净。
        """
        overlay = self._overlay
        if overlay is not None and getattr(overlay, "_is_mounted", False):
            if layout:
                overlay.request_layout()
            else:
                overlay.request_repaint()
        else:
            self.request_repaint()

    # ==================== 触发与显隐 ====================

    def _handle_mouse_enter(self, event):
        if TriggerMode.HOVER in self._triggers and not self.disabled:
            self._show_popover()

    def _handle_mouse_leave(self, event):
        if TriggerMode.HOVER in self._triggers:
            self._hide_popover()

    def _handle_focus_in(self, event):
        if TriggerMode.FOCUS in self._triggers and not self.disabled:
            self._show_popover()

    def _handle_focus_out(self, event):
        if TriggerMode.FOCUS in self._triggers and self.popover_visible:
            self._hide_popover()

    def _handle_mouse_click(self, event):
        if TriggerMode.CLICK not in self._triggers or self.disabled:
            return
        if self.popover_visible:
            self._hide_popover()
        else:
            self._show_popover()

    def _show_popover(self):
        if not self.popover_visible:
            self.popover_visible = True
            self._push_overlay()
            if self._on_open_change is not None:
                self._on_open_change(True)
            self._request_bubble_update(layout=True)

    def _hide_popover(self):
        """隐藏气泡：先播 zoom-big-fast 退场，收尾后再 release / 通知关闭。"""
        if not self.popover_visible:
            return
        self.popover_visible = False
        self._request_bubble_update()
        self._animate_bubble_close()

    def _animate_bubble_close(self):
        bubble = self._overlay
        root = self.get_root_window()
        if bubble is not None and root is not None:
            def _release() -> None:
                root.overlay_host.release(bubble)
                self._notify_open_change(False)

            bubble.animate_close(_release)
        else:
            # 无窗口 / 气泡从未采用：无动画环境，直接落关闭回调
            self._notify_open_change(False)

    def _notify_open_change(self, is_open: bool):
        if self._on_open_change is not None:
            self._on_open_change(is_open)

    def on_unmount(self):
        """卸载时销毁浮层（release 后保留的隐藏层也随 owner 级联销毁）。"""
        overlay = self._overlay
        if overlay is not None:
            root = self.get_root_window()
            if root is not None:
                root.overlay_host.dispose(overlay)
            self._overlay = None
        super().on_unmount()

    # ==================== 布局与渲染 ====================

    def get_preferred_size(self) -> Tuple[float, float]:
        if self._child:
            child_w, child_h = self._child.get_preferred_size()
            return (float(child_w), float(child_h))
        return (0.0, 0.0)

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
        self, context: IGraphicsContext, pw: float, ph: float, side: OverlaySide
    ):
        bubble = self._overlay
        if bubble is None or pw <= 0 or ph <= 0:
            return

        tip_x, tip_y = bubble._arrow_tip_local()

        # ✅ antd 语义：Popover 浮层 = colorBgElevated + boxShadow + 圆角 borderRadiusLG
        tokens = resolve_component_tokens("Popover")
        bg_color = tokens["bg"]
        text_color = tokens["text"]

        radius = float(tokens["border_radius"])

        path = build_bubble_path(
            context,
            width=pw,
            height=ph,
            tip_x=tip_x,
            tip_y=tip_y,
            side=side,
            arrow_size=float(tokens["arrow_size"]),
            radius=radius,
        )

        # 真实软阴影（secondary 档成组）：先于表面绘制，替代旧「实心偏移色块」假阴影
        paint_shadow_group(context, Rect(0.0, 0.0, pw, ph), radius)

        context.draw_path(path, fill_color=bg_color)

        path.dispose()

        padding = popover_metrics()
        padding_h = padding["padding_h"]
        padding_v = padding["padding_v"]
        title_gap = padding["title_gap"]
        line_spacing = padding["line_spacing"]
        title_font_size = int(tokens["title_font_size"])
        content_font_size = int(tokens["content_font_size"])
        y_cursor = float(padding_v)

        if self.title:
            title_font = Font(size=title_font_size, weight=int(tokens["title_weight"]))
            title_rect = Rect(padding_h, y_cursor, pw - padding_h * 2, title_font_size)
            context.draw_text(self.title, title_rect, title_font, text_color)
            y_cursor += title_font_size + title_gap
            # antd 默认 titleBorderBottom = none：不绘制默认分隔线

        if isinstance(self.content, Component):
            self.content.paint(context)
        else:
            content_font = Font(size=content_font_size, weight=int(tokens["content_weight"]))
            lines = wrap_text(self.content, pw - padding_h * 2, content_font_size)
            line_height = content_font_size + line_spacing
            for line in lines:
                line_rect = Rect(padding_h, y_cursor, pw - padding_h * 2, line_height)
                context.draw_text(line, line_rect, content_font, text_color)
                y_cursor += line_height
