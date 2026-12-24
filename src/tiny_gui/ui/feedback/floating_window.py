"""FloatingWindow：窗口客户区内的非模态浮窗（移动 / 缩放 / 任意内容）。"""

from typing import Any, Callable, List, Optional, Tuple

from ...core import Font, Rect
from ...core.events import EventType, MouseEvent, MouseInputEvent
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import floating_window_metrics, resolve_component_tokens
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..display.close_button import CloseButton
from ..display.icons import Block, Border
from ..overlay._motion import OverlayMotion, OverlayPose
from ..overlay.component import OverlayComponent
from ..overlay.placement import OverlayPlacement
from ._floating_geometry import RESIZE_EDGES, FloatingRect, fit_bounds, maximized_rect, resize_rect
from ._shadow import paint_shadow_group, shadow_group_bounds

_MISSING: Any = object()
_RESIZE = "resize"
_Bounds = Tuple[Optional[float], Optional[float], Optional[float], Optional[float]]


def _in_rect(x: float, y: float, rect: Tuple[float, float, float, float]) -> bool:
    rx, ry, rw, rh = rect
    return rx <= x <= rx + rw and ry <= y <= ry + rh


class FloatingWindow(OverlayComponent):
    """窗口内非模态浮窗：不创建 OS 窗口，不遮罩、不阻断下层、不安装焦点陷阱。

    声明式用法：``FloatingWindow(child=..., title=..., open=signal)``；首次显示时
    惰性采用到最近 ``OverlayHost``，默认位于 ``popover`` 层。命令式用法：
    ``window.show_overlay(floating, layer="popover", owner=page)``。两者复用同一实例
    与生命周期。关闭按钮 / ESC / ``hide()`` 只隐藏，保留内容状态及用户几何；
    ``OverlayHandle.close()`` 出层保留实例；``OverlayHandle.dispose()`` 终态。

    拖标题栏移动、拖四边/四角缩放。手势期间使用 ``FocusManager`` 捕获；隐藏、
    禁用、卸载、释放捕获会终止手势并恢复光标。鼠标左键拖动不移动原生窗口。
    窗体内几何全部为逻辑像素，相对最近浮层宿主客户区；实际可见矩形用 ``geometry``，
    用户几何意图用 ``bounds``。宿主缩小时内容收敛，恢复后按用户意图重新收敛。

    最大化 / 还原只改变本浮窗在宿主客户区内的几何，不改变底层原生窗口状态。
    最大化时占满宿主四周保留 ``margin`` 的可用区域，忽略 ``min_*`` / ``max_*`` 尺寸
    限制并禁用拖动与边缘缩放；``bounds`` 保留用户意图，``restore()`` 回到最大化前的
    用户几何（宿主变小则按宿主约束收敛）。``maximizable`` 控制是否可最大化及
    是否显示控制栏按钮，``double_click_maximize`` 控制是否允许双击空白标题栏；
    两个开关都默认开启，关闭双击不影响按钮与程序调用。程序可调用 ``maximize()`` /
    ``restore()`` / ``toggle_maximize()`` 并读取只读的 ``maximized``。隐藏再显示保留
    最大化状态；显式修改 ``bounds`` 会退出最大化并应用新意图。还原后的用户几何
    在宿主过小时按当前约束收敛，宿主恢复后重新按保存的意图适配。

    Args:
        child: 任意内容组件，承载于内容视口并裁剪；保留其状态。
        title: 标题栏文字（空串仍保留可拖动标题栏）。
        extra: 标题栏右侧附加组件，位于关闭按钮左侧。
        footer: 可选页脚组件，位于内容下方并随窗口宽度布局。
        open: 初始是否显示；支持响应式 Signal getter。
        layer: 仅支持默认的 ``popover`` 非模态层；不提供 Modal 或内联模式。
        closable: 是否显示可键盘操作的关闭按钮，默认 True。
        movable: 是否允许拖动标题栏，默认 True；最大化期间禁用。
        resizable: 是否允许四边/四角缩放，默认 True；最大化期间禁用。
        maximizable: 是否允许最大化 / 还原并显示控制栏按钮，默认 True；False 时隐藏
            按钮，双击与程序化切换也不可用。运行期关闭若已最大化会先还原。
        double_click_maximize: 是否允许双击空白标题栏切换最大化 / 还原，默认 True；
            与 ``maximizable`` 独立配置，关闭后按钮与程序调用仍可切换。
        keyboard: 焦点在窗内时是否允许 ESC 请求关闭，默认 True。
        bounds: 初始 ``(x, y, width, height)``，x/y 为 None 时居中，w/h 为 None 取
            主题偏好；单位逻辑像素。用户拖动/缩放后更新该意图。
        min_width / min_height: 最小可见宽高；None 走主题令牌，须不超过有限最大值。
        max_width / max_height: 最大可见宽高；None 仅受客户区限制。
        margin: 可见窗体距宿主边缘的最小间距；None 走主题令牌。
        on_close: 关闭按钮 / ESC 的请求回调，接收原生 Event；``prevent_default()``
            或置 ``is_handled`` 可阻止自动隐藏。回调运行期可替换。
        on_geometry_change: 用户移动/缩放、最大化/还原改变几何时通知
            ``(x, y, width, height)`` 浮点值；纯宿主 resize 收敛不回调。
            运行期可替换/置 None。
        padding: 内容区内边距；None 走主题令牌。
        header_height: 标题栏高度（必须为正）；None 走主题令牌。
        border_radius: 面板圆角；None 走主题令牌。
    """

    default_layer = "popover"

    title = reactive_attr(default="", invalidates="repaint")

    def __init__(
        self,
        *,
        child: Optional[Component] = None,
        title: str = "",
        extra: Optional[Component] = None,
        footer: Optional[Component] = None,
        open: bool = False,
        layer: Any = _MISSING,
        closable: bool = True,
        movable: bool = True,
        resizable: bool = True,
        maximizable: bool = True,
        double_click_maximize: bool = True,
        keyboard: bool = True,
        bounds: Optional[_Bounds] = None,
        min_width: Optional[float] = None,
        min_height: Optional[float] = None,
        max_width: Optional[float] = None,
        max_height: Optional[float] = None,
        margin: Optional[float] = None,
        on_close: Optional[Callable] = None,
        on_geometry_change: Optional[Callable[[float, float, float, float], None]] = None,
        padding: Optional[float] = None,
        header_height: Optional[float] = None,
        border_radius: Optional[float] = None,
        **kwargs: Any,
    ):
        # 例外（§11）：base kwargs 循环可能先写 open / 样式属性，处理器尚未就绪。
        self._ready = False
        self._closable = True
        self._movable = True
        self._resizable = True
        self._maximizable = True
        self._double_click_maximize = True
        self._maximized = False
        self._keyboard = True
        self._child: Optional[Component] = None
        self._extra: Optional[Component] = None
        self._footer: Optional[Component] = None
        self._button: Optional[CloseButton] = None
        self._maximize_button: Optional[CloseButton] = None
        self._bounds: _Bounds = (None, None, None, None)
        self._saved: Optional[FloatingRect] = None
        self._restore_bounds: Optional[_Bounds] = None
        self._min_width: Optional[float] = None
        self._min_height: Optional[float] = None
        self._max_width: Optional[float] = None
        self._max_height: Optional[float] = None
        self._margin: Optional[float] = None
        self._padding: Optional[float] = None
        self._header_height: Optional[float] = None
        self._border_radius: Optional[float] = None
        self._on_close = on_close
        self._on_geometry_change = on_geometry_change
        self._geometry = FloatingRect(0.0, 0.0, 0.0, 0.0)
        self._gesture: Optional[str] = None
        self._gesture_owner: Any = None
        self._gesture_edge: Optional[str] = None
        self._gesture_origin = (0.0, 0.0)
        self._gesture_rect = FloatingRect(0.0, 0.0, 0.0, 0.0)
        self._hover_cursor: Optional[CursorType] = None
        self._motion = OverlayMotion(
            self,
            hidden=OverlayPose(opacity=0.0, scale=1.0),
            duration="fast",
            on_settled=self._on_motion_settled,
        )
        # 绘制期缩放施加给整棵子树，禁用按布局坐标的视口剔除。
        self._allows_subtree_culling = False
        super().__init__(**kwargs)
        self._visible = False
        self.title = str(title)
        self.closable = closable
        self.movable = movable
        self.resizable = resizable
        self.maximizable = maximizable
        self.double_click_maximize = double_click_maximize
        self.keyboard = keyboard
        self._ready = True
        self.padding = padding
        self.header_height = header_height
        self.border_radius = border_radius
        self.min_width = min_width
        self.min_height = min_height
        self.max_width = max_width
        self.max_height = max_height
        self.margin = margin
        self.bounds = self._normalize_bounds(bounds)
        if layer is not _MISSING and layer != "popover":
            raise ValueError("FloatingWindow only supports the non-modal 'popover' layer")
        self.overlay_placement = OverlayPlacement(anchor=None, fixed=True)
        self.overlay_dismiss_on_outside_click = False
        self.overlay_consume_outside_press = False
        if extra is not None:
            self._add_optional_child("_extra", extra)
        if child is not None:
            self._child = child
            self.add_child(child)
        if footer is not None:
            self._add_optional_child("_footer", footer)
        self._rebuild_close_button()
        self._rebuild_maximize_button()
        self.on(EventType.MOUSE_DOWN, self._on_pointer_down)
        self.on(EventType.MOUSE_MOVE, self._on_pointer_move_capture, capture=True)
        self.on(EventType.MOUSE_MOVE, self._on_pointer_move)
        self.on(EventType.MOUSE_UP, self._on_pointer_up)
        self.on(EventType.MOUSE_DOUBLE_CLICK, self._on_title_double_click, capture=True)
        self.on(EventType.MOUSE_LEAVE, self._on_pointer_leave)
        self.on(EventType.KEY_DOWN, self._on_key_down)
        self.on(EventType.FOCUS_IN, self._on_descendant_focus_in)
        self._ready = True
        self.open = open

    # ==================== 属性与校验 ====================

    @staticmethod
    def _validate_length(value: Optional[float], name: str, *, allow_zero: bool = True) -> Optional[float]:
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} must be a finite number, got {value!r}")
        result = float(value)
        if result != result or result in (float("inf"), float("-inf")):
            raise ValueError(f"{name} must be finite")
        if result < 0.0 or (result == 0.0 and not allow_zero):
            raise ValueError(f"{name} must be {'non-negative' if allow_zero else 'positive'}")
        return result

    @staticmethod
    def _validate_coordinate(value: Optional[float], name: str) -> Optional[float]:
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} must be a finite number, got {value!r}")
        result = float(value)
        if result != result or result in (float("inf"), float("-inf")):
            raise ValueError(f"{name} must be finite")
        return result

    @classmethod
    def _normalize_bounds(cls, bounds: Optional[_Bounds]) -> _Bounds:
        if bounds is None:
            return (None, None, None, None)
        if len(bounds) != 4:
            raise ValueError("bounds must be (x, y, width, height)")
        x, y, w, h = bounds
        ox = cls._validate_coordinate(x, "x")
        oy = cls._validate_coordinate(y, "y")
        ow = cls._validate_length(w, "width")
        oh = cls._validate_length(h, "height")
        if (ox is None) != (oy is None):
            raise ValueError("bounds x and y must both be set or both be None")
        return (ox, oy, ow, oh)

    def _check_size_limits(self) -> None:
        if self._max_width is not None and self._max_width < self.effective_min_width:
            raise ValueError("max_width must be >= min_width")
        if self._max_height is not None and self._max_height < self.effective_min_height:
            raise ValueError("max_height must be >= min_height")

    def _set_length(self, name: str, value: Optional[float], *, allow_zero: bool = True) -> None:
        validated = self._validate_length(value, name, allow_zero=allow_zero)
        if getattr(self, f"_{name}") == validated:
            return
        old = getattr(self, f"_{name}")
        setattr(self, f"_{name}", validated)
        try:
            if name in ("min_width", "max_width", "min_height", "max_height"):
                self._check_size_limits()
        except ValueError:
            setattr(self, f"_{name}", old)
            raise
        if self._ready:
            self.request_layout()

    @property
    def closable(self) -> bool:
        return self._closable

    @closable.setter
    def closable(self, value: bool) -> None:
        value = bool(value)
        if not hasattr(self, "_closable") or self._closable == value:
            return
        self._closable = value
        if self._ready:
            self._rebuild_close_button()
            if self._maximizable and self._maximize_button is None:
                self._rebuild_maximize_button()
            self.request_layout()

    @property
    def maximizable(self) -> bool:
        """是否显示最大化 / 还原按钮；与 ``double_click_maximize`` 独立配置。"""
        return self._maximizable

    @maximizable.setter
    def maximizable(self, value: bool) -> None:
        value = bool(value)
        if not hasattr(self, "_maximizable") or self._maximizable == value:
            return
        self._maximizable = value
        if not value and self._maximized:
            self.restore()
        if self._ready:
            self._rebuild_maximize_button()
            self.request_layout()

    @property
    def double_click_maximize(self) -> bool:
        """双击空白标题栏是否切换最大化 / 还原（独立于 ``maximizable``）。"""
        return self._double_click_maximize

    @double_click_maximize.setter
    def double_click_maximize(self, value: bool) -> None:
        self._double_click_maximize = bool(value)

    @property
    def maximized(self) -> bool:
        """当前是否处于最大化状态（只读；用 maximize / restore 修改）。"""
        return self._maximized

    @property
    def movable(self) -> bool:
        return self._movable

    @movable.setter
    def movable(self, value: bool) -> None:
        value = bool(value)
        if not hasattr(self, "_movable") or self._movable == value:
            return
        self._movable = value
        if not value and self._gesture == "move":
            self._finish_gesture()

    @property
    def resizable(self) -> bool:
        return self._resizable

    @resizable.setter
    def resizable(self, value: bool) -> None:
        value = bool(value)
        if not hasattr(self, "_resizable") or self._resizable == value:
            return
        self._resizable = value
        if self._ready and not value and self._gesture == _RESIZE:
            self._finish_gesture()

    @property
    def keyboard(self) -> bool:
        return self._keyboard

    @keyboard.setter
    def keyboard(self, value: bool) -> None:
        self._keyboard = bool(value)

    @property
    def child(self) -> Optional[Component]:
        return self._child

    @child.setter
    def child(self, value: Optional[Component]) -> None:
        if value is self._child:
            return
        if self._child is not None:
            self.remove_child(self._child)
        self._child = value
        if value is not None:
            self.add_child(value)
        if self._ready:
            self.request_layout()

    @property
    def extra(self) -> Optional[Component]:
        return self._extra

    @extra.setter
    def extra(self, value: Optional[Component]) -> None:
        if value is self._extra:
            return
        self._replace_optional_child("_extra", value)
        self.request_layout()

    @property
    def footer(self) -> Optional[Component]:
        return self._footer

    @footer.setter
    def footer(self, value: Optional[Component]) -> None:
        if value is self._footer:
            return
        self._replace_optional_child("_footer", value)
        self.request_layout()

    def _replace_optional_child(self, name: str, value: Optional[Component]) -> None:
        old = getattr(self, name)
        if old is not None:
            self.remove_child(old)
        setattr(self, name, value)
        if value is not None:
            self.add_child(value)

    def _add_optional_child(self, name: str, value: Component) -> None:
        setattr(self, name, value)
        self.add_child(value)

    @property
    def on_close(self) -> Optional[Callable]:
        return self._on_close

    @on_close.setter
    def on_close(self, value: Optional[Callable]) -> None:
        self._on_close = value

    @property
    def on_geometry_change(self) -> Optional[Callable[[float, float, float, float], None]]:
        return self._on_geometry_change

    @on_geometry_change.setter
    def on_geometry_change(self, value: Optional[Callable[[float, float, float, float], None]]) -> None:
        self._on_geometry_change = value

    @property
    def bounds(self) -> _Bounds:
        """用户几何意图；拖动 / 缩放后提交新值，宿主缩小时不丢弃。"""
        return self._bounds

    @bounds.setter
    def bounds(self, value: Optional[_Bounds]) -> None:
        normalized = self._normalize_bounds(value)
        was_maximized = self._maximized
        if normalized == self._bounds and not was_maximized:
            return
        self._bounds = normalized
        self._saved = None
        self._maximized = False
        self._restore_bounds = None
        self._finish_gesture()
        self._sync_maximize_button()
        if self._ready:
            if was_maximized:
                self._refresh_after_geometry_change()
            else:
                self.request_layout()

    @property
    def geometry(self) -> Tuple[float, float, float, float]:
        """当前实际可见几何 ``(x, y, width, height)``，相对最近浮层宿主（逻辑像素）。"""
        g = self._geometry
        return (g.x, g.y, g.width, g.height)

    @property
    def min_width(self) -> Optional[float]:
        return self._min_width

    @min_width.setter
    def min_width(self, value: Optional[float]) -> None:
        self._set_length("min_width", value)

    @property
    def min_height(self) -> Optional[float]:
        return self._min_height

    @min_height.setter
    def min_height(self, value: Optional[float]) -> None:
        self._set_length("min_height", value)

    @property
    def max_width(self) -> Optional[float]:
        return self._max_width

    @max_width.setter
    def max_width(self, value: Optional[float]) -> None:
        self._set_length("max_width", value)

    @property
    def max_height(self) -> Optional[float]:
        return self._max_height

    @max_height.setter
    def max_height(self, value: Optional[float]) -> None:
        self._set_length("max_height", value)

    @property
    def margin(self) -> Optional[float]:
        return self._margin

    @margin.setter
    def margin(self, value: Optional[float]) -> None:
        self._set_length("margin", value)

    @property
    def padding(self) -> Optional[float]:
        return self._padding

    @padding.setter
    def padding(self, value: Optional[float]) -> None:
        self._set_length("padding", value)

    @property
    def header_height(self) -> Optional[float]:
        return self._header_height

    @header_height.setter
    def header_height(self, value: Optional[float]) -> None:
        self._set_length("header_height", value, allow_zero=False)

    @property
    def border_radius(self) -> Optional[float]:
        return self._border_radius

    @border_radius.setter
    def border_radius(self, value: Optional[float]) -> None:
        self._set_length("border_radius", value)

    @property
    def effective_min_width(self) -> float:
        return float(floating_window_metrics()["min_width"]) if self._min_width is None else self._min_width

    @property
    def effective_min_height(self) -> float:
        return float(floating_window_metrics()["min_height"]) if self._min_height is None else self._min_height

    @property
    def effective_max_width(self) -> float:
        return float("inf") if self._max_width is None else self._max_width

    @property
    def effective_max_height(self) -> float:
        return float("inf") if self._max_height is None else self._max_height

    @property
    def effective_margin(self) -> float:
        return float(floating_window_metrics()["margin"]) if self._margin is None else self._margin

    @property
    def effective_padding(self) -> float:
        return float(floating_window_metrics()["padding_x"]) if self._padding is None else self._padding

    @property
    def effective_header_height(self) -> float:
        return float(floating_window_metrics()["header_height"]) if self._header_height is None else self._header_height

    @property
    def effective_border_radius(self) -> float:
        return float(resolve_component_tokens("FloatingWindow")["border_radius"]) if self._border_radius is None else self._border_radius

    def _size_limits(self) -> Tuple[float, float, float, float]:
        return (
            self.effective_min_width, self.effective_min_height,
            self.effective_max_width, self.effective_max_height,
        )

    @property
    def is_moving(self) -> bool:
        """是否正在拖动标题栏（鼠标捕获期间）。"""
        return self._gesture == "move"

    @property
    def is_resizing(self) -> bool:
        """是否正在缩放四边/四角（鼠标捕获期间）。"""
        return self._gesture == _RESIZE

    @property
    def disabled(self) -> bool:
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool) -> None:
        value = bool(value)
        if getattr(self, "_disabled", False) == value:
            return
        self._disabled = value
        if value:
            self._finish_gesture()
            self._hover_cursor = None
            self._reset_control_states()
            self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    def _release_control_hover(self, *controls: Optional[Component]) -> None:
        """释放位于即将移除 / 已迁移控制按钮上的旧悬停路径。

        窗口的悬停追踪按目标对象身份去重：按钮随最大化迁移后若仍是同一对象，
        真实指针移到新位置不会再次合成 ENTER；先走既有 LEAVE 收敛，下一次真实
        指针移动会按新布局正常 ENTER / 设置手型。只处理本浮窗的控制按钮，
        键盘激活时若旧悬停在正文 / 页脚则不打扰其他控件。
        """
        window = self.get_root_window()
        if window is None:
            return
        dispatcher = getattr(window, "_dispatcher", None)
        tracked = [control for control in controls if control is not None]
        last = dispatcher.last_component if dispatcher is not None else None
        if dispatcher is None or last not in tracked:
            return
        # 不调用 Window.handle_mouse_leave：平台生命周期入口还会重置浮层悬停等状态；
        # 这里只对目标阶段调用 LEAVE（叶子优先、不冒泡），并同步清掉追踪中的旧按钮。
        leave = getattr(dispatcher, "_dispatch_enter_leave", None)
        if not callable(leave):
            return
        for component in reversed(dispatcher.ancestor_path(last)):
            leave(EventType.MOUSE_LEAVE, component, MouseEvent(x=-1, y=-1))
            if component is last:
                break
        if dispatcher.last_component is last:
            dispatcher.reset()

    def _rebuild_close_button(self) -> None:
        old = self._button
        if old is not None:
            self._release_control_hover(old)
            self.remove_child(old)
            self._button = None
        if not self._closable:
            return
        button = CloseButton(
            size=float(floating_window_metrics()["close_size"]),
            box_size=float(floating_window_metrics()["close_box_size"]), owner=self,
            on_click=lambda event: self._request_close(event),
        )
        self._button = button
        maximize = self._maximize_button
        if maximize is not None and maximize in self._children:
            self.insert_child(self._children.index(maximize), button)
        else:
            self.add_child(button)
        self._apply_button_style()

    def _rebuild_maximize_button(self) -> None:
        old = self._maximize_button
        if old is not None:
            self._release_control_hover(old)
            self.remove_child(old)
            self._maximize_button = None
        if not self._maximizable:
            return
        button = CloseButton(
            size=float(floating_window_metrics()["close_size"]),
            box_size=float(floating_window_metrics()["close_box_size"]), owner=self,
            on_click=self._on_maximize_click,
        )
        self._maximize_button = button
        # 子项 / 焦点遍历保持先关闭后最大化；最左控制按钮由 layout 按槽位定位。
        self.add_child(button)
        self._apply_maximize_button_style()
        self._sync_maximize_button()

    def _sync_maximize_button(self) -> None:
        button = self._maximize_button
        if button is None:
            return
        # 与 DragArea / 综合演示同源的内置图标：常规单框 Border，最大化叠框 Block。
        icon = button._icon
        svg = (Block if self._maximized else Border)(size=float(floating_window_metrics()["close_size"])).svg
        if icon.svg != svg:
            icon.svg = svg

    def _reset_click_sequence(self) -> None:
        """结束本轮多击计数；控制栏位置随切换迁移，下一组快速双击仍是独立手势。

        ClickSynthesizer 的三击语义保留给文本控件；这里只结束浮窗已经消费的手势，
        否则紧接的第二次双击会被合成为三击而不再派发 MOUSE_DOUBLE_CLICK。
        """
        window = self.get_root_window()
        synthesizer = getattr(window, "_click_synthesizer", None) if window is not None else None
        if synthesizer is not None:
            synthesizer.reset()

    def _on_maximize_click(self, event: Any) -> None:
        if not self._maximizable or self.disabled or not self._visible:
            return
        self.toggle_maximize()
        self._reset_click_sequence()

    def maximize(self) -> None:
        """最大化到宿主可用区域；``maximizable=False`` 或已最大化时为空操作。"""
        self._set_maximized(True)

    def restore(self) -> None:
        """还原最大化前的用户几何（宿主过小则收敛）；未最大化时为空操作。"""
        self._set_maximized(False)

    def toggle_maximize(self) -> None:
        """在最大化 / 还原之间切换；``maximizable=False`` 或功能已关闭时为空操作。"""
        if self._maximized:
            self._set_maximized(False)
        else:
            self._set_maximized(True)

    def _set_maximized(self, value: bool) -> None:
        if value == self._maximized:
            return
        if value and not self._maximizable:
            return
        self._finish_gesture()
        self._reset_control_states()
        saved_intent = self._bounds if not value else self._restore_bounds
        self._maximized = value
        if value:
            self._restore_bounds = self._bounds
        else:
            if saved_intent is not None:
                self._bounds = saved_intent
            self._restore_bounds = None
        self._saved = None
        self._sync_maximize_button()
        self._refresh_after_geometry_change()
        self._release_control_hover(self._button, self._maximize_button)

    def _refresh_after_geometry_change(self) -> None:
        """最大化/还原后立即提交可见几何；下一帧重排内容。"""
        if not self._ready:
            return
        host = self._host_from_parent_chain()
        if not self._visible or host is None or host.width <= 0.0 or host.height <= 0.0:
            self.request_layout()
            return
        rect = self._resolve_rect(BoxConstraints.loose(float(host.width), float(host.height)))
        previous = self._geometry
        self._flush_geometry(rect)
        if rect != previous and self._on_geometry_change is not None:
            self._on_geometry_change(rect.x, rect.y, rect.width, rect.height)

    def _flush_geometry(self, rect: FloatingRect) -> None:
        """同步当前实际几何到父层并立即刷新命中与绘制位置。"""
        self._geometry = rect
        layer = self.parent
        if layer is not None and hasattr(layer, "_positioned"):
            layer._positioned[self] = (rect.x, rect.y, rect.width, rect.height)
        self.set_bounds_internal(rect.x, rect.y, rect.width, rect.height)
        self.update_absolute_position(force=True)
        self.request_layout()

    # ==================== 显隐与生命周期 ====================

    def on_mount(self) -> None:
        self._motion.revive()
        super().on_mount()
        if self._visible:
            self._motion.snap(True)

    def on_unmount(self) -> None:
        self._finish_gesture(restore_cursor=False)
        self._hover_cursor = None
        self._motion.snap(False)
        self._motion.dispose()
        super().on_unmount()

    @property
    def visible(self) -> bool:
        return self._visible or self._motion.visible

    @visible.setter
    def visible(self, value: bool) -> None:
        if self._visible == bool(value):
            return
        self._visible = bool(value)
        self.request_layout()

    def show(self) -> None:
        """显示并置顶；幂等；再次显示保留内容与几何。"""
        if self._visible:
            self._bring_to_front()
            return
        host = self._ensure_adopted()
        if host is not None:
            host.move_to_front(self)
        self._visible = True
        self.request_layout()
        self._motion.set_open(True)
        self._refresh_window_interaction()

    def hide(self) -> None:
        """隐藏（保留实例 / 内容 / 几何，含最大化状态；不改 z 序）。"""
        if not self._visible:
            return
        self._finish_gesture()
        self._release_focus_if_inside()
        self._visible = False
        self.request_layout()
        self._reset_control_states()
        self._hover_cursor = None
        self._motion.set_open(False)
        self._refresh_window_interaction()

    def _on_motion_settled(self, is_open: bool) -> None:
        if not is_open:
            self._motion.snap(False)

    def _release_focus_if_inside(self) -> None:
        """隐藏时仅清理落在本窗内的焦点；不改变窗外当前焦点，不抢焦点。"""
        window = self.get_root_window()
        manager = getattr(window, "focus_manager", None) if window is not None else None
        current = manager.get_focused() if manager is not None else None
        node: Optional[Component] = current
        while node is not None:
            if node is self:
                if manager is not None:
                    manager.clear_focus()
                return
            node = getattr(node, "logical_parent", None)

    def _request_close(self, event: Any) -> None:
        if self.disabled or not self._visible:
            return
        if self._on_close is not None:
            self._on_close(event)
            if getattr(event, "is_handled", False):
                return
        self.hide()

    def _on_key_down(self, event: Any) -> None:
        from ...core.events import KeyInputEvent

        if not isinstance(event, KeyInputEvent):
            return
        key = event.key
        if not self._keyboard or self.disabled:
            return
        if key.key_name == "Escape" and self._focus_is_inside():
            self._request_close(event)
            if not self.visible:
                event.stop_propagation()

    def _focus_is_inside(self) -> bool:
        window = self.get_root_window()
        manager = getattr(window, "focus_manager", None) if window is not None else None
        node = manager.get_focused() if manager is not None else None
        while node is not None:
            if node is self:
                return True
            node = getattr(node, "logical_parent", None)
        return False

    # ==================== 几何与布局 ====================

    def _apply_button_style(self) -> None:
        button = self._button
        if button is None:
            return
        theme = theme_manager.current_theme
        tokens = resolve_component_tokens("FloatingWindow")
        metrics = floating_window_metrics()
        button.size = float(metrics["close_size"])
        button.box_size = float(metrics["close_box_size"])
        button.radius = float(theme.border_radius_sm)
        button.color = tokens["close"]
        button.hover_color = tokens["close_hover"]
        button.active_color = tokens["close_hover"]
        button.hover_background = tokens["close_bg"]
        button.active_background = tokens["close_bg_active"]

    def _apply_maximize_button_style(self) -> None:
        button = self._maximize_button
        if button is None:
            return
        theme = theme_manager.current_theme
        tokens = resolve_component_tokens("FloatingWindow")
        metrics = floating_window_metrics()
        button.size = float(metrics["close_size"])
        button.box_size = float(metrics["close_box_size"])
        button.radius = float(theme.border_radius_sm)
        button.color = tokens["control"]
        button.hover_color = tokens["control_hover"]
        button.active_color = tokens["control_hover"]
        button.hover_background = tokens["control_bg"]
        button.active_background = tokens["control_bg_active"]

    def _reset_control_states(self) -> None:
        for button in (self._button, self._maximize_button):
            if button is not None:
                button._reset_interaction_state()

    def _content_rect(self) -> Tuple[float, float, float, float]:
        g = self._geometry
        header = min(self.effective_header_height, g.height)
        footer_top = self._footer_rect()[1] if self._footer is not None and self._footer.visible else g.height
        pad = self.effective_padding
        top = header
        bottom = max(top, footer_top - pad)
        return (pad, top, max(0.0, g.width - 2.0 * pad), max(0.0, bottom - top))

    def _footer_rect(self) -> Tuple[float, float, float, float]:
        g = self._geometry
        footer = self._footer
        if footer is None or not footer.visible:
            return (0.0, g.height, g.width, 0.0)
        metrics = floating_window_metrics()
        pad_y = float(metrics["footer_padding_y"])
        available = max(0.0, g.height - min(self.effective_header_height, g.height))
        height = min(available, max(0.0, float(footer.height)) + 2.0 * pad_y)
        return (0.0, g.height - height, g.width, height)

    def _button_slot_rect(self, slot: int, width: Optional[float] = None) -> Tuple[float, float, float]:
        """控制栏按钮盒：槽位 0 = 关闭（最右），槽位 1 = 最大化 / 还原（紧邻其左）。"""
        metrics = floating_window_metrics()
        size = float(metrics["close_box_size"])
        gap = float(metrics["close_gap"])
        header = min(self.effective_header_height, self._geometry.height)
        total_w = self._geometry.width if width is None else float(width)
        return (total_w - gap - size - slot * (size + gap), (header - size) / 2.0, size)

    def _close_button_rect(self) -> Tuple[float, float, float]:
        return self._button_slot_rect(0)

    def _maximize_button_rect(self) -> Tuple[float, float, float]:
        close_visible = self._button is not None and self._closable
        return self._button_slot_rect(1 if close_visible else 0)

    def _visible_control_buttons(self) -> Tuple[Tuple[Component, int], ...]:
        """可见控制按钮及槽位（从右向左；extra 紧贴真实最左按钮）。"""
        controls: List[Tuple[Component, int]] = []
        if self._button is not None and self._closable:
            controls.append((self._button, 0))
        if self._maximize_button is not None and self._maximizable:
            controls.append((self._maximize_button, 1 if self._closable else 0))
        return tuple(controls)

    def _layout_children(self, g: FloatingRect) -> None:
        metrics = floating_window_metrics()
        header = min(self.effective_header_height, g.height)
        right = g.width - self.effective_padding
        footer = self._footer
        footer_top = g.height
        if footer is not None and footer.visible:
            fpx, fpy = float(metrics["footer_padding_x"]), float(metrics["footer_padding_y"])
            fw = max(0.0, g.width - 2.0 * fpx)
            available = max(0.0, g.height - header)
            fcw, fch = footer.layout(BoxConstraints(0.0, fw, 0.0, max(0.0, available - 2.0 * fpy)))
            fh = min(available, fch + 2.0 * fpy)
            footer_top = g.height - fh
            footer.set_bounds_internal(fpx, footer_top + fpy, fcw, min(fch, max(0.0, fh - 2.0 * fpy)))
        for button, slot in self._visible_control_buttons():
            bx, by, bs = self._button_slot_rect(slot, g.width)
            if button is self._maximize_button:
                self._apply_maximize_button_style()
                self._sync_maximize_button()
            else:
                self._apply_button_style()
            bw, bh = button.layout(BoxConstraints.tight(bs, bs))
            button.set_bounds_internal(bx, by, bw, bh)
        close_visible = self._button is not None and self._closable
        max_visible = self._maximize_button is not None and self._maximizable
        if max_visible:
            # 额外操作件位于最左控制按钮左侧，与标题一样保留统一头间距。
            right = self._maximize_button_rect()[0] - float(metrics["header_gap"])
        elif close_visible:
            # 保持仅有关闭件时的原有几何：右侧留 padding 再放额外操作件。
            right -= float(metrics["close_box_size"]) + float(metrics["close_gap"])
        extra = self._extra
        if extra is not None and extra.visible:
            avail = max(0.0, right - self.effective_padding)
            ew, eh = extra.layout(BoxConstraints(0.0, avail, 0.0, header))
            extra.set_bounds_internal(
                right - ew, max(0.0, (header - eh) / 2.0), min(ew, avail), min(eh, header)
            )
        child = self._child
        if child is not None and child.visible:
            cx = self.effective_padding
            cw = max(0.0, g.width - 2.0 * cx)
            cy = header
            ch = max(0.0, footer_top - self.effective_padding - cy)
            child_w, child_h = child.layout(BoxConstraints(0.0, cw, 0.0, ch))
            child.set_bounds_internal(cx, cy, child_w, child_h)

    def _available_for_layout(self, constraints: BoxConstraints) -> BoxConstraints:
        host = self._host_from_parent_chain()
        if host is not None:
            return BoxConstraints.loose(float(host.width), float(host.height))
        if constraints.max_width != float("inf") and constraints.max_height != float("inf"):
            return constraints
        return constraints

    def _desired_rect(self, available: BoxConstraints) -> FloatingRect:
        metrics = floating_window_metrics()
        pref_w, pref_h = float(metrics["width"]), float(metrics["height"])
        if self._saved is not None:
            return self._saved
        b = self._bounds
        w = pref_w if b[2] is None else b[2]
        h = pref_h if b[3] is None else b[3]
        if b[0] is None:
            vw = available.max_width if available.max_width != float("inf") else w
            vh = available.max_height if available.max_height != float("inf") else h
            return FloatingRect((vw - w) / 2.0, (vh - h) / 2.0, w, h)
        return FloatingRect(b[0], b[1] or 0.0, w, h)

    def _resolve_rect(self, available: BoxConstraints) -> FloatingRect:
        view_w, view_h = available.max_width, available.max_height
        desired = self._desired_rect(available)
        if view_w == float("inf"):
            view_w = desired.width + 2.0 * self.effective_margin
        if view_h == float("inf"):
            view_h = desired.height + 2.0 * self.effective_margin
        if self._maximized:
            return maximized_rect(view_w, view_h, self.effective_margin)
        return fit_bounds(
            desired.x, desired.y, desired.width, desired.height,
            preferred_width=desired.width, preferred_height=desired.height,
            min_width=self.effective_min_width, min_height=self.effective_min_height,
            max_width=self.effective_max_width, max_height=self.effective_max_height,
            container_width=view_w, container_height=view_h, margin=self.effective_margin,
        )

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if not self.visible and not self._motion.visible:
            self.width, self.height = 0.0, 0.0
            return (0.0, 0.0)
        rect = self._resolve_rect(self._available_for_layout(constraints))
        self._geometry = rect
        self._layout_children(rect)
        self.set_bounds_internal(rect.x, rect.y, rect.width, rect.height)
        layer = self.parent
        if layer is not None and hasattr(layer, "_positioned"):
            layer._positioned[self] = (rect.x, rect.y, rect.width, rect.height)
        return (rect.width, rect.height)

    def _clamp_rect(self, rect: FloatingRect) -> FloatingRect:
        """在事件处理期按当前宿主边界约束手势结果。"""
        available = self._available_for_layout(BoxConstraints.loose(float("inf"), float("inf")))
        view_w, view_h = available.max_width, available.max_height
        if view_w == float("inf") or view_h == float("inf"):
            return rect
        return fit_bounds(
            rect.x, rect.y, rect.width, rect.height,
            preferred_width=rect.width, preferred_height=rect.height,
            min_width=self.effective_min_width, min_height=self.effective_min_height,
            max_width=self.effective_max_width, max_height=self.effective_max_height,
            container_width=view_w, container_height=view_h, margin=self.effective_margin,
        )

    # ==================== 指针：命中、光标、拖动、缩放 ====================

    def _point_on_surface(self, x: float, y: float) -> bool:
        g = self._geometry
        return 0.0 <= x <= g.width and 0.0 <= y <= g.height

    def _window_manager(self) -> Optional[Any]:
        window = self.get_root_window()
        return getattr(window, "focus_manager", None) if window is not None else None

    def _edge_at(self, x: float, y: float) -> Optional[str]:
        if not self._resizable or self.disabled or self._maximized:
            return None
        g = self._geometry
        h = min(float(floating_window_metrics()["resize_handle"]), g.width / 2.0, g.height / 2.0)
        if h <= 0.0:
            return None
        corners = (
            ("top_left", 0.0, 0.0), ("top_right", g.width - h, 0.0),
            ("bottom_left", 0.0, g.height - h), ("bottom_right", g.width - h, g.height - h),
        )
        # 角优先，其次按视觉顺序检查四边；这些热区只在窗口实际可见矩形内。
        for name, rx, ry in corners:
            if _in_rect(x, y, (rx, ry, h, h)):
                return name
        if _in_rect(x, y, (h, 0.0, max(0.0, g.width - 2.0 * h), h)):
            return "top"
        if _in_rect(x, y, (h, g.height - h, max(0.0, g.width - 2.0 * h), h)):
            return "bottom"
        if _in_rect(x, y, (0.0, h, h, max(0.0, g.height - 2.0 * h))):
            return "left"
        if _in_rect(x, y, (g.width - h, h, h, max(0.0, g.height - 2.0 * h))):
            return "right"
        return None

    @staticmethod
    def _cursor_for_edge(edge: Optional[str]) -> Optional[CursorType]:
        if edge is None:
            return None
        if edge in ("top", "bottom"):
            return CursorType.SIZE_NS
        if edge in ("left", "right"):
            return CursorType.SIZE_WE
        if edge in ("top_left", "bottom_right"):
            return CursorType.SIZE_NWSE
        return CursorType.SIZE_NESW

    def _header_drag_cursor(self, x: float, y: float) -> Optional[CursorType]:
        # 可缩放时边缘缩放热区优先；最大化时 _edge_at 被禁用且下面的状态守卫也返回 None。
        if self._edge_at(x, y) is not None:
            return None
        if not self._movable or self.disabled or self._maximized:
            return None
        header = min(self.effective_header_height, self._geometry.height)
        if not (0.0 <= y <= header and 0.0 <= x <= self._geometry.width):
            return None
        # 控制按钮（含外扩命中盒）与 extra 的点击 / 悬停由子控件接管。
        if self._inside_control_button(x, y):
            return None
        extra = self._extra
        if extra is not None and extra.visible and _in_rect(x, y, (extra.offset_x, 0.0, extra.width, header)):
            return None
        return CursorType.MOVE

    def _on_title_double_click(self, event: Any) -> None:
        """双击空白控制栏切换最大化 / 还原；按钮 / extra / 内容上的双击不触发。"""
        if not isinstance(event, MouseInputEvent) or event.type != EventType.MOUSE_DOUBLE_CLICK:
            return
        if not event.mouse.is_left_button or event.target is not self:
            return
        # 完整双击（包括被禁用 / 配置拒绝的）已由浮窗消费，结束本轮多击序列；
        # 否则紧接的下一组快速双击会被合成为三击而不再派发双击。
        self._reset_click_sequence()
        if not self._visible or self.disabled or not self._double_click_maximize or not self._maximizable:
            return
        x, y = float(event.local_x), float(event.local_y)
        if not self._point_on_surface(x, y):
            return
        if self._is_title_zone(x, y):
            event.stop_propagation()
            self.toggle_maximize()

    def _is_title_zone(self, x: float, y: float) -> bool:
        """当前几何下局部坐标是否在可双击的空白控制栏内（不含按钮热区 / extra / 内容）。"""
        header = min(self.effective_header_height, self._geometry.height)
        if not (0.0 <= y <= header and 0.0 <= x <= self._geometry.width):
            return False
        if self._inside_control_button(x, y):
            return False
        extra = self._extra
        return not (
            extra is not None and extra.visible
            and _in_rect(x, y, (extra.offset_x, 0.0, extra.width, header))
        )

    def _bring_to_front(self) -> None:
        host = self._host_from_parent_chain()
        if host is not None and host.is_overlay_component(self) and host.contains(self):
            host.move_to_front(self)

    def _on_pointer_down(self, event: Any) -> None:
        if not isinstance(event, MouseInputEvent):
            return
        if not self._visible or self.disabled:
            return
        if event.target is not self:
            if self._gesture is not None:
                # 拖/缩过程中鼠标越到窗内子控件：事件仍属于本窗的手势，不触发子控件。
                event.stop_propagation()
                return
            self._bring_to_front()
            return
        if self._gesture is not None:
            return
        if not event.mouse.is_left_button:
            return
        x, y = float(event.local_x), float(event.local_y)
        if not self._point_on_surface(x, y):
            return
        self._bring_to_front()
        if self._inside_control_button(x, y):
            # CloseButton 的命中热区也是 ≥24×24；点击它时不能开始拖拽或缩放。
            return
        edge = self._edge_at(x, y)
        if edge is not None:
            self._begin_gesture(_RESIZE, event, edge)
        else:
            cursor = self._header_drag_cursor(x, y)
            if cursor is CursorType.MOVE:
                self._begin_gesture("move", event, None)
        event.stop_propagation()

    def _inside_control_button(self, x: float, y: float) -> bool:
        """局部坐标是否落在任一可见控制按钮的外扩命中盒内。"""
        for _button, slot in self._visible_control_buttons():
            bx, by, bs = self._button_slot_rect(slot)
            if contains_hit(expand_hit_rect(bx, by, bs, bs), x, y):
                return True
        return False

    def _begin_gesture(self, gesture: str, event: Any, edge: Optional[str]) -> None:
        window = self.get_root_window()
        manager = self._window_manager()
        if manager is None or window is None:
            return
        self._gesture = gesture
        self._gesture_owner = manager
        self._gesture_edge = edge
        self._gesture_origin = (float(event.mouse.x), float(event.mouse.y))
        self._gesture_rect = self._geometry
        self._hover_cursor = CursorType.MOVE if gesture == "move" else self._cursor_for_edge(edge)
        previous = manager.get_mouse_capture()
        if previous is not None and previous is not self:
            self._gesture = None
            self._gesture_owner = None
            self._gesture_edge = None
            self._hover_cursor = None
            return
        # FocusManager 只存一个捕获者；用窗口回调同步平台丢失事件，不依赖具体后端。
        manager.request_mouse_capture(self)
        if not manager.has_mouse_capture(self):
            self._gesture = None
            self._gesture_owner = None
            self._gesture_edge = None
            self._hover_cursor = None
            return
        if self._hover_cursor is not None:
            self.set_cursor(self._hover_cursor)
        # 缩放立即消费本次按压；移动在真正产生位移时才消费，未移动的按下 / 抬起
        # 仍交给 ClickSynthesizer 合成 CLICK / MOUSE_DOUBLE_CLICK（控制栏双击切换）。
        if gesture != "move":
            clear_down = getattr(window, "clear_click_down", None)
            if callable(clear_down):
                clear_down()

    def _on_pointer_move_capture(self, event: Any) -> None:
        """目标进入子控件前清理外壳的 MOVE/缩放光标，由子控件接管光标。"""
        if not isinstance(event, MouseInputEvent) or self._gesture is not None:
            return
        if event.target is not self and self._hover_cursor is not None:
            self._hover_cursor = None
            if self._visible and not self._child_owns_cursor(event.target):
                # 普通展示内容不设置光标，离开拖动手柄进入内容时恢复箭头；
                # 可交互子控件自己设置的 HAND / IBEAM / NO 等不能被外壳覆盖。
                self.set_cursor(CursorType.ARROW)

    @staticmethod
    def _child_owns_cursor(target: Any) -> bool:
        """子控件是否自行维护悬停光标（已悬停 / 可聚焦 / 注册了 ENTER 处理器）。"""
        if getattr(target, "_focus_ring_enabled", False) or getattr(target, "_hovered", False):
            return True
        callbacks = (getattr(target, "_event_callbacks", None) or {}).get(EventType.MOUSE_ENTER, ())
        return any(not getattr(callback, "_is_convenience_handler", False) for callback in callbacks)

    def _on_pointer_move(self, event: Any) -> None:
        if not isinstance(event, MouseInputEvent) or not isinstance(event.mouse, MouseEvent):
            return
        if self._gesture is not None:
            if not self._visible or self.disabled:
                self.cancel_gesture()
                return
            manager = self._window_manager()
            if manager is None or self._gesture_owner is not manager or not manager.has_mouse_capture(self):
                self._finish_gesture(restore_cursor=False)
                return
            dx = float(event.mouse.x) - self._gesture_origin[0]
            dy = float(event.mouse.y) - self._gesture_origin[1]
            if dx == 0.0 and dy == 0.0:
                event.stop_propagation()
                return
            if self._gesture == "move":
                rect = self._clamp_rect(
                    FloatingRect(
                        self._gesture_rect.x + dx, self._gesture_rect.y + dy,
                        self._gesture_rect.width, self._gesture_rect.height,
                    )
                )
            else:
                available = self._available_for_layout(BoxConstraints.loose(float("inf"), float("inf")))
                view_w, view_h = available.max_width, available.max_height
                if view_w == float("inf") or view_h == float("inf"):
                    return
                rect = resize_rect(
                    self._gesture_rect, RESIZE_EDGES[self._gesture_edge or "bottom_right"],
                    dx=dx, dy=dy, bounds=self._size_limits(),
                    container_width=view_w, container_height=view_h, margin=self.effective_margin,
                )
            if rect != self._geometry:
                if self._gesture == "move":
                    # 实际拖动才吞掉点击合成；纯按下 / 抬起仍属于控制栏单击 / 双击。
                    window = self.get_root_window()
                    clear_down = getattr(window, "clear_click_down", None)
                    if callable(clear_down):
                        clear_down()
                self._apply_gesture_geometry(rect)
            event.stop_propagation()
            return
        if event.target is not self:
            # 子控件自己管理悬停光标（HAND / IBEAM / NO 等）；外壳只清掉上一次的拖动 /
            # 缩放光标，不能覆盖子控件刚刚设置的光标。
            self._hover_cursor = None
            return
        x, y = float(event.local_x), float(event.local_y)
        if not self._point_on_surface(x, y):
            self._clear_hover()
            return
        cursor = self._cursor_for_edge(self._edge_at(x, y)) or self._header_drag_cursor(x, y)
        if cursor is not None:
            self._hover_cursor = cursor
            self.set_cursor(cursor)
        else:
            self._clear_hover()

    def _apply_gesture_geometry(self, rect: FloatingRect) -> None:
        previous = self._geometry
        self._geometry = rect
        self._saved = rect
        self._bounds = (rect.x, rect.y, rect.width, rect.height)
        layer = self.parent
        if layer is not None and hasattr(layer, "_positioned"):
            layer._positioned[self] = (rect.x, rect.y, rect.width, rect.height)
        # 位置立即提交，供捕获路由的局部坐标读取；内容重排由下一帧条目级布局完成。
        self.set_bounds_internal(rect.x, rect.y, rect.width, rect.height)
        self.update_absolute_position(force=True)
        # 拖动只移动视觉位置；缩放才需要重排内容。
        if rect.width != previous.width or rect.height != previous.height:
            self.request_layout()
        else:
            self.request_repaint()
        if rect != previous and self._on_geometry_change is not None:
            self._on_geometry_change(rect.x, rect.y, rect.width, rect.height)

    def _on_pointer_up(self, event: Any) -> None:
        if not isinstance(event, MouseInputEvent) or not isinstance(event.mouse, MouseEvent):
            return
        if self._gesture is not None and event.mouse.is_left_button:
            moved = self._geometry != self._gesture_rect
            self._finish_gesture()
            if moved:
                window = self.get_root_window()
                if window is not None:
                    clear_down = getattr(window, "clear_click_down", None)
                    if callable(clear_down):
                        clear_down()
            event.stop_propagation()

    def _on_pointer_leave(self, event: Any) -> None:
        if self._gesture is None:
            self._clear_hover()

    def _clear_hover(self) -> None:
        self._hover_cursor = None
        if self._gesture is None and self._visible:
            self.set_cursor(CursorType.ARROW)

    def _finish_gesture(self, *, restore_cursor: bool = True, release_capture: bool = True) -> None:
        was = self._gesture is not None
        manager = self._gesture_owner
        self._gesture = None
        self._gesture_owner = None
        self._gesture_edge = None
        self._hover_cursor = None
        if was and release_capture and manager is not None:
            manager.release_mouse_capture(self)
        if restore_cursor and self._visible:
            self.set_cursor(CursorType.ARROW)

    def cancel_gesture(self) -> None:
        """终止进行中的移动/缩放，保留已经生效的几何，不恢复手势起点。"""
        self._finish_gesture()

    def _on_descendant_focus_in(self, event: Any) -> None:
        """指针激活子控件也算激活浮窗；仅指针模态置顶，不安装焦点陷阱。"""
        if event.target is self or not self._visible:
            return
        window = self.get_root_window()
        manager = getattr(window, "focus_manager", None) if window is not None else None
        if manager is not None and manager._input_modality == manager.MODALITY_POINTER:
            self._bring_to_front()

    def _on_mouse_capture_lost(self) -> None:
        """FocusManager 释放捕获时同步收尾；不递归释放底层捕获。"""
        self._gesture = None
        self._gesture_owner = None
        self._gesture_edge = None
        self._hover_cursor = None
        if self._visible:
            self.set_cursor(CursorType.ARROW)

    # ==================== 命中 / 绘制 ====================

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        if not self._visible or not self._point_on_surface(x, y):
            return None
        child = self._child
        if child is not None and child.visible and _in_rect(x, y, self._content_rect()):
            result = child.find_component_at(x - child.offset_x, y - child.offset_y)
            if result is not None:
                return result
        button = self._button
        if button is not None and self._closable:
            result = button.find_component_at(x - button.offset_x, y - button.offset_y)
            if result is not None:
                return result
        maximize_button = self._maximize_button
        if maximize_button is not None and self._maximizable:
            result = maximize_button.find_component_at(x - maximize_button.offset_x, y - maximize_button.offset_y)
            if result is not None:
                return result
        extra = self._extra
        if extra is not None and extra.visible:
            header = min(self.effective_header_height, self._geometry.height)
            if _in_rect(x, y, (extra.offset_x, 0.0, extra.width, header)):
                result = extra.find_component_at(x - extra.offset_x, y - extra.offset_y)
                if result is not None:
                    return result
        footer = self._footer
        if footer is not None and footer.visible and _in_rect(x, y, self._footer_rect()):
            result = footer.find_component_at(x - footer.offset_x, y - footer.offset_y)
            if result is not None:
                return result
        return self

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        # 除阴影外，pose 缩小/淡入只向内不超出静止表面。
        return shadow_group_bounds(self.width, self.height, group="secondary")

    def _fit_title(self, context: IGraphicsContext, text: str, font: Font, max_width: float) -> str:
        if max_width <= 0.0:
            return ""
        if context.measure_text(text, font)[0] <= max_width:
            return text
        ellipsis = "..."
        if context.measure_text(ellipsis, font)[0] > max_width:
            return ""
        lo, hi = 0, len(text)
        # 仅用绘制上下文测量，按逻辑宽度截字；二分减少每帧测量次数。
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if context.measure_text(text[:mid] + ellipsis, font)[0] <= max_width:
                lo = mid
            else:
                hi = mid - 1
        return text[:lo].rstrip() + ellipsis

    def render(self, context: IGraphicsContext) -> None:
        if not self._visible and not self._motion.visible:
            return
        pose = self._motion.pose
        if pose.opacity <= 0.0:
            return
        g = self._geometry
        if g.width <= 0.0 or g.height <= 0.0:
            return
        tokens = resolve_component_tokens("FloatingWindow")
        metrics = floating_window_metrics()
        radius = self.effective_border_radius
        border_w = float(tokens["border_width"])
        surface = Rect(0.0, 0.0, g.width, g.height)
        context.save()
        try:
            if pose.opacity < 1.0:
                context.set_opacity(pose.opacity)
            if pose.scale != 1.0:
                cx, cy = g.width / 2.0, g.height / 2.0
                context.translate(cx, cy)
                context.scale(pose.scale, pose.scale)
                context.translate(-cx, -cy)
            paint_shadow_group(context, surface, radius, group="secondary")
            context.draw_rectangle(surface, fill_color=tokens["bg"], radius=radius)
            header_h = min(self.effective_header_height, g.height)
            button = self._button
            right = g.width - self.effective_padding
            if button is not None and self._closable:
                right = self._close_button_rect()[0] - float(metrics["close_gap"])
            maximize_button = self._maximize_button
            if maximize_button is not None and self._maximizable:
                # 最大化按钮左侧统一留 header_gap，标题区随之收缩（extra 实际布局同源）。
                right = self._maximize_button_rect()[0]
            if self._extra is not None and self._extra.visible:
                right -= float(self._extra.width) + float(metrics["header_gap"])
            title_w = max(0.0, right - self.effective_padding)
            if self.title and title_w > 0.0 and header_h > 0.0:
                font = Font(size=int(tokens["title_font_size"]), weight=int(tokens["title_weight"]))
                text = self._fit_title(context, self.title, font, title_w)
                if text:
                    th = float(font.size)
                    ty = max(0.0, (header_h - th) / 2.0)
                    context.save_clip()
                    try:
                        context.clip_rect(self.effective_padding, 0.0, title_w, header_h)
                        context.draw_text(text, Rect(self.effective_padding, ty, title_w, th), font, tokens["title"])
                    finally:
                        context.restore_clip()
            extra = self._extra
            if extra is not None and extra.visible:
                # extra 的布局宽度已受右边可用区约束，绘制时随父局部坐标定位。
                context.save_clip()
                try:
                    context.clip_rect(extra.offset_x, 0.0, extra.width, header_h)
                    extra.paint(context)
                finally:
                    context.restore_clip()
            child = self._child
            if child is not None and child.visible:
                cx, cy, cw, ch = self._content_rect()
                context.save_clip()
                try:
                    context.clip_rect(cx, cy, cw, ch)
                    child.paint(context)
                finally:
                    context.restore_clip()
            footer = self._footer
            if footer is not None and footer.visible:
                fx, fy, fw, fh = self._footer_rect()
                context.draw_line(fx, fy, fx + fw, fy, tokens["border"], border_w)
                context.save_clip()
                try:
                    context.clip_rect(fx, fy, fw, fh)
                    footer.paint(context)
                finally:
                    context.restore_clip()
            if button is not None and self._closable:
                button.paint(context)
            if maximize_button is not None and self._maximizable:
                maximize_button.paint(context)
            context.draw_rectangle(
                surface, fill_color=None, border_color=tokens["border"],
                border_width=border_w, radius=radius,
            )
        finally:
            context.restore()


__all__ = ["FloatingWindow"]
