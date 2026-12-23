"""
Icon 图标组件
支持文本图标（emoji/unicode）和 SVG 图标（通过 Svg 子组件）
"""

from typing import List, Optional, Tuple, cast

from ...core import Color, Font, Rect
from ...core.events import EventType
from ...core.logger import logger
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._color import ColorLike, coerce_color
from .._focus_ring import FocusableMixin, dispatch_click, focus_ring_bounds
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import icon_metrics, resolve_component_tokens
from ..core import BoxConstraints, Component
from .svg import Svg


class Icon(FocusableMixin, Component):
    """
    图标组件

    特性：
    - 支持文本图标（emoji / unicode 字符）
    - 支持 SVG 图标（通过 Svg 子组件或 svg 参数快捷方式）
    - 支持自定义颜色和大小
    - SVG 渲染委托给 Svg 子组件
    - 可点击图标（``on_click``）可聚焦、绘制统一焦点环，Enter / Space 等价点击；
      hover / 按下切换 ``primary`` / ``primary_hover`` 颜色，命中区外扩到 ≥24×24（视觉不变）；
      ``disabled`` 时不显示手型光标、不响应点击 / 键盘

    用法：
        # 文本图标（默认颜色使用主题 text，对齐 antd colorText）
        Icon(text="🏠", size=24)

        # SVG 图标（快捷方式，自动创建 Svg 子组件）
        Icon(svg='<svg viewBox="64 64 896 896"><path d="M946.5..."/></svg>', size=24)

        # SVG 图标（通过子组件，更灵活）
        Icon(size=24, children=[
            Svg(svg='<svg viewBox="64 64 896 896"><path d="M946.5..."/></svg>')
        ])

        # 通过图标库按类名导入
        from tiny_gui.ui.display.icons import Home
        icon = Home(size=24)
    """

    # ── 属性 ──
    # size 保留手写 property：未显式指定时按主题 icon metrics 派生（§17，显式值优先）
    _size: Optional[float]

    def __init__(
        self,
        text: str = "",
        svg: str = "",
        size: Optional[float] = None,
        color: Optional[ColorLike] = None,
        **kwargs,
    ):
        """
        Args:
            text: 文本图标内容（emoji/unicode 字符，与 svg 二选一）
            svg: SVG 内容字符串（快捷方式，自动创建 Svg 子组件）
            size: 显式图标大小（None = 按主题 font_size_base 派生：默认 16，compact 14；
                未指定可由父组件按自身 token 解析，``Icon(size=0)`` 是有效的 0px 显式尺寸）
            color: 图标颜色（None 时使用主题 text，对齐 antd colorText）
        """
        super().__init__(**kwargs)

        # text/color setter 通过 _get_svg_widget 访问 self._svg_widget；color setter 有相等性守卫，
        # 二者均需在 setter 调用前初始化
        self._svg_widget: Optional[Svg] = None
        self._color = None
        # size setter 相等守卫读私有字段：必须在首次赋值前初始化（None = 跟随 metrics）
        self._size = None
        # 父组件派生的尺寸与用户显式 size 分开保存；size getter 是两者的统一出口
        self._inherited_size: Optional[float] = None

        # 纯内部状态（无 property）：交互态参与绘制（hover / active 颜色），disabled 时不记录
        self._pressed = False
        self._hovered = False

        # property 参数走 setter
        self.text = text
        self.size = size  # type: ignore[assignment]  # None = 跟随 icon metrics
        self.color = color  # type: ignore[assignment]
        # svg 参数快捷方式：自动创建 Svg 子组件
        if svg:
            self._svg_widget = Svg(svg=svg, color=self._color)
            self.add_child(self._svg_widget)
        else:
            self._svg_widget = None

        if self.on_click:
            self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
            self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
            self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
            self.on(EventType.MOUSE_UP, self._handle_mouse_up)

        # 焦点：clickable 图标注册 FocusManager + 焦点态重绘；Enter / Space 等价点击
        self._init_focusable()
        self.on(EventType.KEY_DOWN, self._handle_key_down)

    # ==================== 内部辅助 ====================

    def _get_svg_widget(self) -> Optional[Svg]:
        """获取关联的 Svg 子组件"""
        if self._svg_widget is not None:
            return self._svg_widget
        for child in self._children:
            if isinstance(child, Svg):
                return child
        return None

    # ==================== 可点击态：焦点 / 键盘 / 命中 / 交互色 ====================

    def _is_clickable(self) -> bool:
        """是否绑定点击回调（只有可点击图标参与焦点 / 扩展命中 / 交互色）。"""
        return self.on_click is not None

    def _hit_expanded(self) -> bool:
        """是否启用 ≥24×24 命中外扩（仅可点击且启用的图标）。"""
        return self._is_clickable() and self.enabled

    def _expanded_hit_rect(self) -> Tuple[float, float, float, float]:
        """局部命中矩形：视觉矩形以中心外扩到 ≥24×24（视觉 / 布局不变）。"""
        return expand_hit_rect(0.0, 0.0, self.width, self.height)

    def _register_focus(self) -> None:
        """挂载时注册 FocusManager：装饰性图标不进入 Tab 顺序。"""
        if not self._is_clickable():
            return
        super()._register_focus()

    def _handle_key_down(self, event) -> None:
        """键盘激活：Enter / Space 与鼠标点击等价（禁用 / 不可点击不响应）。"""
        if not self._hit_expanded() or not hasattr(event, "key"):
            return
        key_name = event.key.key_name.lower()
        if key_name in ("enter", "space"):
            dispatch_click(self)
            event.stop_propagation()

    def _interaction_color(self) -> Optional[Color]:
        """交互态覆盖色（None = 不覆盖，跟随基础色）。

        仅可点击且启用的图标：hover 用 ``primary``、按下用 ``primary_hover``
        （GUIDE_design §4.7）；用户显式 ``color=`` 时不做交互覆盖。
        """
        if self._color is not None or not self._hit_expanded():
            return None
        tokens = resolve_component_tokens("Icon")
        if self._pressed:
            return cast(Color, tokens["active"])
        if self._hovered:
            return cast(Color, tokens["hover"])
        return None

    def _render_text_color(self) -> Color:
        """文本图标最终绘制色（交互覆盖优先，否则基础色）。"""
        tint = self._interaction_color()
        return tint if tint is not None else self.effective_color

    def _sync_svg_interaction_color(self) -> None:
        """把交互覆盖色同步给 Svg 子组件（仅状态变化时写，避免逐帧脏标记）。"""
        widget = self._get_svg_widget()
        if widget is None:
            return
        tint = self._interaction_color()
        wanted = tint if tint is not None else self._color
        if widget.color != wanted:
            widget.color = wanted

    # ==================== 事件处理 ====================

    def _handle_mouse_enter(self, event):
        if not self.enabled:
            # disabled：不显示手型光标、不记录悬停态
            self._hovered = False
            self._pressed = False
            self.set_cursor(CursorType.ARROW)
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
        if not self.enabled or not hasattr(event, "mouse") or not event.mouse:
            return
        if self.hit_test(event.mouse.x, event.mouse.y):
            self._pressed = True
            self.request_repaint()

    def _handle_mouse_up(self, event):
        if not self._pressed or not hasattr(event, "mouse") or not event.mouse:
            return
        self._pressed = False
        self.request_repaint()

    # ==================== 属性 ====================

    @property
    def size(self) -> float:
        """实际图标尺寸（显式 ``size`` > 父组件派生尺寸 > 主题默认，§17）。

        派生值来自 ``icon`` metrics：默认主题 ``font_size_base + 2`` = 16，
        compact 主题基准字号 12 → 14；显式 ``size=``（含 ``0``）永远优先。
        父组件协作方通过 ``set_inherited_size()`` 设置派生值，不从 getter
        反推是否显式指定。
        """
        if self._size is not None:
            return float(self._size)
        if self._inherited_size is not None:
            return self._inherited_size
        return float(icon_metrics()["size"])

    @size.setter
    def size(self, value: Optional[float]):
        new_size = None if value is None else float(value)
        if getattr(self, "_size", None) == new_size:
            return
        self._size = new_size
        self.request_layout()

    @property
    def has_explicit_size(self) -> bool:
        """是否由调用方显式指定了 ``size``（``None`` 恢复主题派生，不视作显式）。"""
        return self._size is not None

    def set_inherited_size(self, inherited: Optional[float]) -> None:
        """父组件设置／释放派生尺寸，不改写调用方显式指定的 ``size``。

        ``None`` 释放占用并恢复图标自身默认；非负有限数值作为当前派生尺寸。
        这是供 Button 等消费 ``onlyIconSize`` 一类 token 的公开协作入口，
        读取 ``size`` 始终得到实际用于测量和绘制的值。
        """
        if inherited is not None:
            if isinstance(inherited, bool) or not isinstance(inherited, (int, float)):
                raise TypeError(
                    f"Icon inherited size must be a number or None, got {type(inherited).__name__}"
                )
            if not (inherited >= 0 and inherited != float("inf")):
                raise ValueError(f"Icon inherited size must be finite and >= 0, got {inherited!r}")
            inherited = float(inherited)
        if self._inherited_size == inherited:
            return
        self._inherited_size = inherited
        self.request_layout()

    @property
    def text(self) -> str:
        return str(self._text)

    @text.setter
    def text(self, value):
        if getattr(self, "_text", None) != value:
            self._text = value
            if value and len(value) > 2:
                logger.warning(
                    f"Icon: text='{value}' 包含多个字符，建议使用单字符 emoji 或 SVG 图标。"
                    f"多文字图标会自动缩小字体以适配边界，但显示效果可能不佳。"
                )
            self.request_repaint()

    @property
    def svg(self) -> str:
        w = self._get_svg_widget()
        return w.svg if w else ""
    @svg.setter
    def svg(self, value):
        w = self._get_svg_widget()
        if w:
            w.svg = value
        elif value:
            self._svg_widget = Svg(svg=value, color=self._color)
            self.add_child(self._svg_widget)
        self.request_repaint()

    @property
    def color(self) -> Optional[Color]:
        return self._color

    @color.setter
    def color(self, value: Optional[ColorLike]):
        new_color = coerce_color(value)
        if getattr(self, "_color", None) != new_color:
            self._color = new_color
            w = self._get_svg_widget()
            if w:
                w.color = new_color
            self.request_repaint()

    _color: Optional[Color]

    @property
    def effective_color(self) -> Color:
        """最终生效的颜色（未指定时读组件 token ``color``，默认 ``text``）。"""
        if self._color is not None:
            return self._color
        return cast(Color, resolve_component_tokens("Icon")["color"])

    # ==================== SVG 委托属性 ====================

    @property
    def paths(self) -> List[str]:
        w = self._get_svg_widget()
        return w.paths if w else []

    @property
    def view_box_x(self) -> float:
        w = self._get_svg_widget()
        return w.view_box_x if w else 0.0

    @property
    def view_box_y(self) -> float:
        w = self._get_svg_widget()
        return w.view_box_y if w else 0.0

    @property
    def view_box_size(self) -> float:
        """SVG 视口尺寸（取宽高的最大值，用于等比缩放计算）"""
        w = self._get_svg_widget()
        if w is None:
            return Svg.DEFAULT_VIEW_BOX
        return max(w.view_box_width, w.view_box_height)

    @property
    def _stroke_width(self):
        w = self._get_svg_widget()
        return w._stroke_width if w else None

    @property
    def _stroke_linecap(self):
        w = self._get_svg_widget()
        return w._stroke_linecap if w else "round"

    @property
    def _stroke_linejoin(self):
        w = self._get_svg_widget()
        return w._stroke_linejoin if w else "round"

    # ==================== 布局与渲染 ====================

    def get_preferred_size(self) -> Tuple[float, float]:
        return (self.size, self.size)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        self.width = max(constraints.min_width, min(self.size, constraints.max_width))
        self.height = max(constraints.min_height, min(self.size, constraints.max_height))

        # 布局 Svg 子组件
        for child in self._children:
            if isinstance(child, Svg):
                child_constraints = BoxConstraints(
                    min_width=0,
                    max_width=self.width,
                    min_height=0,
                    max_height=self.height,
                )
                child.layout(child_constraints)
                # ✅ §19 子组件布局完整性：必须用 set_bounds_internal 设置完整
                # 位置和尺寸（含居中偏移），由 update_absolute_position() 计算绝对坐标。
                offset_x = (self.width - child.width) / 2
                offset_y = (self.height - child.height) / 2
                child.set_bounds_internal(offset_x, offset_y, child.width, child.height)

        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        if self._text:
            self._render_text_icon(context, self._render_text_color())
        else:
            # 渲染 Svg 子组件（交互态颜色同步给 Svg；相等时零写入）
            self._sync_svg_interaction_color()
            for child in self._children:
                if isinstance(child, Svg):
                    child.paint(context)

        # focus-visible：统一焦点环（2px 10% 外环 + 1px primary 边框；未聚焦零绘制）
        self.paint_focus_ring(
            context,
            Rect(0, 0, self.width, self.height),
            radius=float(resolve_component_tokens("Icon")["border_radius"]),
            border_width=theme_manager.current_theme.line_width,
        )

    def _render_text_icon(self, context: IGraphicsContext, color: Color):
        font_size = int(round(self.size))
        font = Font(size=font_size, weight=theme_manager.current_theme.font_weight_normal)

        # 测量文本宽度，自动缩小字体以适配图标边界
        text_w, text_h = context.measure_text(self._text, font)
        if text_w > self.width and text_w > 0:
            font_size = max(6, int(font_size * self.width / text_w))
            font = Font(size=font_size, weight=theme_manager.current_theme.font_weight_normal)

        # 垂直居中（局部坐标：原点即组件左上角）
        actual_h = font_size
        y_offset = (self.height - actual_h) / 2
        rect = Rect(0, y_offset, self.width, actual_h)
        context.draw_text(self._text, rect, font, color)

    # ==================== 兼容方法（委托给 Svg）====================

    def _preparse_paths(self) -> List[List[Tuple]]:
        w = self._get_svg_widget()
        return w._preparse_paths() if w else []

    def _cache_id(self) -> tuple:
        w = self._get_svg_widget()
        if w:
            return ("bmp", hash(w.svg), self.size, self.effective_color)
        return ("bmp", 0, self.size, self.effective_color)

    # ==================== 命中测试 ====================

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        """命中：可点击图标的命中区外扩到 ≥24×24（视觉 / 布局不变，AGENTS §18）。"""
        if not self._visible:
            return None
        if not self._hit_expanded():
            return super().find_component_at(x, y)
        if not contains_hit(self._expanded_hit_rect(), x, y):
            return None
        return self

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        if not self._visible:
            return False
        abs_x, abs_y = self.get_absolute_position()
        if self._hit_expanded():
            hx, hy, hw, hh = self._expanded_hit_rect()
            return contains_hit((abs_x + hx, abs_y + hy, hw, hh), window_mouse_x, window_mouse_y)
        return abs_x <= window_mouse_x < abs_x + self.width and abs_y <= window_mouse_y < abs_y + self.height

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环在布局矩形外绘制，保守外扩（AGENTS §18）。"""
        return focus_ring_bounds(self.width, self.height)
