"""通用关闭按钮组件：各带关闭件的组件共用一套视觉、焦点、命中与键盘语义。"""

from typing import Callable, Optional, Tuple

from ...core import Color, Rect
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._color import ColorLike
from .._focus_ring import FocusableMixin, dispatch_click, focus_ring_bounds
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import icon_metrics
from ..attributes import color_attr, reactive_attr
from ..core import BoxConstraints, Component
from .icons import Close


def _optional_float(value):
    return None if value is None else float(value)


class CloseButton(FocusableMixin, Component):
    """通用关闭按钮（Alert / Message / Modal / Drawer / Notification / Fullscreen 等共用）。

    - **视觉**：内置 ``Close`` 图标，图标尺寸 ``size``，按钮盒尺寸 ``box_size``
      （默认与图标相同）。可选常态 / 悬停 / 按下背景与圆角，图标色按
      normal → hover → pressed 切换；所有颜色缺省时实时读取主题中性阶。
    - **命中**：视觉盒 ``size`` 不因热区放大而挤压布局；命中经
      :func:`expand_hit_rect` 以盒中心外扩到 ≥24×24（视觉 / 命中分离，§18）。
    - **焦点 / 键盘**：注册 FocusManager，聚焦且 focus-visible 时在按钮盒外绘制
      统一焦点环；Enter / Space 经 :func:`dispatch_click` 合成原生 ``MOUSE_CLICK``
      复用 ``on_click`` 回调链；``focusable=False`` 时仅保留鼠标交互（宿主自管焦点）。
    - **禁用**：``disabled`` 或所属 ``owner.disabled`` 只禁交互、不覆写语义色；
      传入 ``disabled_color`` 可在禁用时切换中性图标色。

    用法::

        CloseButton(size=14, color=theme.text_tertiary, hover_color=theme.text,
                    owner=alert, on_click=handle_close)
    """

    # ── 声明式属性（reactive_attr）：相等守卫 / 颜色归一 / 失效通知 ──
    size: Optional[float] = reactive_attr(default=None, invalidates="layout", coerce=_optional_float)
    box_size: Optional[float] = reactive_attr(default=None, invalidates="layout", coerce=_optional_float)
    radius: Optional[float] = reactive_attr(default=None, invalidates="repaint", coerce=_optional_float)
    color: Optional[Color] = color_attr(default=None)
    hover_color: Optional[Color] = color_attr(default=None)
    active_color: Optional[Color] = color_attr(default=None)
    disabled_color: Optional[Color] = color_attr(default=None)
    background: Optional[Color] = color_attr(default=None)
    hover_background: Optional[Color] = color_attr(default=None)
    active_background: Optional[Color] = color_attr(default=None)
    owner: Optional[Component] = reactive_attr(default=None, invalidates=None)

    _focusable: bool

    def __init__(
        self,
        *,
        size: Optional[float] = None,
        box_size: Optional[float] = None,
        color: Optional[ColorLike] = None,
        hover_color: Optional[ColorLike] = None,
        active_color: Optional[ColorLike] = None,
        disabled_color: Optional[ColorLike] = None,
        background: Optional[ColorLike] = None,
        hover_background: Optional[ColorLike] = None,
        active_background: Optional[ColorLike] = None,
        radius: Optional[float] = None,
        owner: Optional[Component] = None,
        focusable: bool = True,
        on_click: Optional[Callable] = None,
        **kwargs,
    ):
        """
        Args:
            size: 关闭图标视觉尺寸（None = 主题图标尺寸 ``icon_metrics()["size"]``）。
            box_size: 按钮盒尺寸（None = 与 ``size`` 相同）；背景与焦点环按盒绘制。
            color: 常态图标色（None = 主题 ``text_tertiary``）。
            hover_color: 悬停图标色（None = 主题 ``text_secondary``）。
            active_color: 按下图标色（None = 主题 ``text``）。
            disabled_color: 禁用图标色（None = 保持常态图标色，不覆盖语义色）。
            background: 常态背景色（None = 透明）。
            hover_background: 悬停背景色（None = 沿用 ``background``）。
            active_background: 按下背景色（None = 沿用悬停 / 常态背景）。
            radius: 背景 / 焦点环圆角（None = 主题 ``border_radius_sm``）。
            owner: 所属组件；其 ``disabled`` 同步禁用交互。
            focusable: 是否参与焦点遍历（False = 仅鼠标交互，宿主自行处理键盘）。
            on_click: 点击回调（接收原生 ``Event``；Enter / Space 同样触发）。
        """
        super().__init__(on_click=on_click, **kwargs)

        self._hovered = False
        self._pressed = False
        self._focusable = True

        self.size = size
        self.box_size = box_size
        self.color = color  # type: ignore[assignment]
        self.hover_color = hover_color  # type: ignore[assignment]
        self.active_color = active_color  # type: ignore[assignment]
        self.disabled_color = disabled_color  # type: ignore[assignment]
        self.background = background  # type: ignore[assignment]
        self.hover_background = hover_background  # type: ignore[assignment]
        self.active_background = active_background  # type: ignore[assignment]
        self.radius = radius
        self.owner = owner
        self.focusable = focusable

        self._icon = Close(size=self.effective_size, color=self.effective_color)
        self.add_child(self._icon)

        self._init_focusable()
        self.on(EventType.KEY_DOWN, self._handle_key_down)
        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.MOUSE_UP, self._handle_mouse_up)

    # ── 焦点开关（内联在宿主自管焦点 / 轮转焦点场景时关闭） ──

    @property
    def focusable(self) -> bool:
        return self._focusable

    @focusable.setter
    def focusable(self, value: bool):
        value = bool(value)
        if getattr(self, "_focusable", True) == value:
            return
        self._focusable = value
        if getattr(self, "_is_mounted", False):
            if value:
                self._register_focus()
            else:
                self._unregister_focus()
        self.request_repaint()

    def _register_focus(self) -> None:
        if not self._focusable:
            return
        super()._register_focus()

    # ── 生效样式（未显式指定时实时读取主题，不缓存快照） ──

    @property
    def effective_size(self) -> float:
        if self.size is not None:
            return float(self.size)
        return float(icon_metrics()["size"])

    @property
    def effective_box_size(self) -> float:
        if self.box_size is not None:
            return float(self.box_size)
        return self.effective_size

    @property
    def effective_color(self) -> Color:
        if self.color is not None:
            return self.color
        return theme_manager.current_theme.text_tertiary

    @property
    def effective_hover_color(self) -> Color:
        if self.hover_color is not None:
            return self.hover_color
        return theme_manager.current_theme.text_secondary

    @property
    def effective_active_color(self) -> Color:
        if self.active_color is not None:
            return self.active_color
        return theme_manager.current_theme.text

    @property
    def effective_disabled_color(self) -> Color:
        if self.disabled_color is not None:
            return self.disabled_color
        return self.effective_color

    @property
    def effective_radius(self) -> float:
        if self.radius is not None:
            return float(self.radius)
        return float(theme_manager.current_theme.border_radius_sm)

    # ── 交互状态 ──

    def _is_interaction_blocked(self) -> bool:
        if super()._is_interaction_blocked():
            return True
        return bool(self.owner is not None and getattr(self.owner, "disabled", False))

    def _resolve_visual(self) -> Tuple[Optional[Color], Color]:
        """当前状态的（背景色, 图标色）；禁用时保持常态视觉。"""
        if self._is_interaction_blocked():
            return self.background, self.effective_disabled_color
        if self._pressed:
            icon_color = self.effective_active_color
        elif self._hovered:
            icon_color = self.effective_hover_color
        else:
            icon_color = self.effective_color
        if self._pressed and self.active_background is not None:
            resolved_background: Optional[Color] = self.active_background
        elif self._hovered and self.hover_background is not None:
            resolved_background = self.hover_background
        else:
            resolved_background = self.background
        return resolved_background, icon_color

    def _reset_interaction_state(self) -> None:
        """清除 hover / pressed 残留（宿主隐藏或移除关闭件前调用）。"""
        if self._hovered or self._pressed:
            self._hovered = False
            self._pressed = False
            self.request_repaint()
        self.set_cursor(CursorType.ARROW)

    def _handle_mouse_enter(self, event):
        if self._is_interaction_blocked():
            return
        self._hovered = True
        self.set_cursor(CursorType.HAND)
        self.request_repaint()

    def _handle_mouse_leave(self, event):
        self._hovered = False
        self._pressed = False
        self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    def _handle_mouse_down(self, event):
        if self._is_interaction_blocked():
            return
        self._pressed = True
        self.request_repaint()

    def _handle_mouse_up(self, event):
        if self._pressed:
            self._pressed = False
            self.request_repaint()

    def _handle_key_down(self, event):
        """Enter / Space 与鼠标点击等价（antd Button 语义）。"""
        if not self._focusable or self._is_interaction_blocked() or not hasattr(event, "key"):
            return
        if event.key.key_name.lower() in ("enter", "space"):
            dispatch_click(self)
            event.stop_propagation()

    # ── 命中：视觉矩形不变，命中矩形外扩到 ≥24×24（§18 视觉 / 命中分离）──

    def _hit_rect(self) -> Tuple[float, float, float, float]:
        return expand_hit_rect(0.0, 0.0, float(self.width), float(self.height))

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        if not self.visible or self._is_interaction_blocked():
            return None
        if self.width <= 0 or self.height <= 0:
            return None
        if not contains_hit(self._hit_rect(), x, y):
            return None
        return self

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        abs_x, abs_y = self.get_absolute_position()
        return self.find_component_at(window_mouse_x - abs_x, window_mouse_y - abs_y) is not None

    # ── 布局 / 绘制 ──

    def get_preferred_size(self) -> Tuple[float, float]:
        box = self.effective_box_size
        return (box, box)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        box = self.effective_box_size
        self.width = max(constraints.min_width, min(box, constraints.max_width))
        self.height = max(constraints.min_height, min(box, constraints.max_height))
        icon_size = min(self.effective_size, float(self.width), float(self.height))
        if self._icon.size != icon_size:
            self._icon.size = icon_size
        icon_w, icon_h = self._icon.layout(BoxConstraints.tight(icon_size, icon_size))
        self._icon.set_bounds_internal(
            (self.width - icon_w) / 2.0,
            (self.height - icon_h) / 2.0,
            icon_w,
            icon_h,
        )
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        theme = theme_manager.current_theme
        background, icon_color = self._resolve_visual()
        radius = self.effective_radius
        if background is not None and background.a > 0 and self.width > 0 and self.height > 0:
            context.draw_rectangle(
                Rect(0.0, 0.0, float(self.width), float(self.height)),
                fill_color=background,
                border_color=None,
                border_width=0,
                radius=radius,
            )
        if self._icon.color != icon_color:
            self._icon.color = icon_color
        self._icon.paint(context)
        # focus-visible：统一焦点环（仅聚焦；绘制期属性，不触发布局）
        self.paint_focus_ring(
            context,
            Rect(0.0, 0.0, float(self.width), float(self.height)),
            radius=radius,
            border_width=theme.line_width,
        )

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        return focus_ring_bounds(self.width, self.height)


__all__ = ["CloseButton"]
