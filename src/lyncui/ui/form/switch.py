"""
Switch 开关组件
布尔值切换控件，比 Checkbox 更直观
"""

from typing import Callable, List, Optional, Tuple, Union, cast

from ...core import Color, Curves, Font, Rect
from ...core.events import EventType
from ...core.text_utils import estimate_text_width
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._color import ColorLike
from .._focus_ring import FocusableMixin
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import SWITCH_HANDLE_STRETCH, resolve_component_tokens, switch_metrics
from .._semantic_colors import make_variants
from ..attributes import color_attr, reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ComponentSize
from ..motion import MotionValue, dispose_motion_values, lerp_color, revive_motion_values

# antd v6 Switch 规格常量（seed token）：
# - 轨道 / 滑块过渡 ``transition: all motionDurationMid`` = 0.2s ease-in-out，
#   消费 ``theme.duration_base``（0.2s）+ Curves.ease_in_out；
# - loading 图标尺寸 = fontSizeSM（12），内嵌拇指中，线宽按 12px 图标取 1。
_LOADING_ICON_LINE_WIDTH = 1

#: 拇指投影层数（同心椭圆叠出柔和外扩；antd `handleShadow` 为 `0 2px 4px 0`）
_SHADOW_LAYERS = 4


def _paint_thumb_shadow(
    context: IGraphicsContext, thumb: Rect, color: Optional[Color] = None
) -> None:
    """绘制开关拇指投影（圆形同心椭圆近似，同档成组取 ``light`` 阴影色）。

    antd 的 ``handleShadow`` 是 ``0 2px 4px 0 rgba(0,35,11,.2)``；渲染接口
    ``draw_shadow`` 只支持矩形，圆形手柄用同心椭圆近似，避免引入矩形阴影层
    打乱轨道 / 滑块的绘制顺序（分层渲染仍按组件整体脏区归因）。
    """
    theme = theme_manager.current_theme
    if color is None:
        color = theme.shadow_light_color
    if color.a <= 0:
        return
    blur = max(0.0, float(theme.shadow_light_blur))
    offset_y = float(theme.shadow_light_offset_y)
    # CSS blur 语义：向表面外侧实际外扩 blur / 2
    spread = blur * 0.5
    layer_color = color.with_alpha(max(1, int(round(color.a / _SHADOW_LAYERS))))
    cx = thumb.x + thumb.width / 2
    cy = thumb.y + thumb.height / 2
    for i in range(_SHADOW_LAYERS, 0, -1):
        ratio = i / _SHADOW_LAYERS
        grow = spread * ratio
        radius = thumb.height / 2 + grow
        context.draw_ellipse(
            Rect(cx - radius, cy - radius + offset_y * ratio, radius * 2, radius * 2),
            fill_color=layer_color,
        )


class Switch(FocusableMixin, Component):
    """
    开关组件

    特性：
    - 滑块式布尔切换
    - 平滑的视觉反馈
    - 支持禁用状态
    - 支持自定义颜色和尺寸
    - 支持活跃/非活跃文字标签

    用法：
        switch = Switch(checked=True, on_change=lambda v: print(v))
        switch = Switch(text="启用通知", checked_children="开", un_checked_children="关")
    """

    # ── 声明式属性（reactive_attr）──
    size = reactive_attr(default=ComponentSize.MEDIUM, invalidates="layout", enum=ComponentSize)
    text = reactive_attr(default="", invalidates="layout")

    # checked / loading 保留手写 property：setter 驱动状态过渡与 loading 指示器
    _checked: bool
    _loading: bool
    _loading_icon: Optional[Component]
    _hovered: bool
    _pressed: bool
    # 绘制期状态过渡进度：thumb 位移 / 轨道色 / hover 色（只重绘，不重排）
    _position: MotionValue
    _hover_progress: MotionValue
    # 按下拉伸进度（antd `switchHandleActiveInset`）
    _press_progress: MotionValue
    _motion_values: List[MotionValue]

    @property
    def checked(self) -> bool:
        """开关是否开启（改变时驱动 thumb 平移与轨道色过渡）。"""
        return self._checked

    @checked.setter
    def checked(self, value: bool):
        value = bool(value)
        if self._checked == value:
            return
        self._checked = value
        # thumb 平移 + 轨道色：antd Switch transition all .2s ease-in-out
        self._position.set_target(1.0 if value else 0.0)
        self.request_repaint()

    @property
    def loading(self) -> bool:
        """加载态：拇指内显示旋转指示器并阻止交互。"""
        return self._loading

    @loading.setter
    def loading(self, value: bool):
        value = bool(value)
        if self._loading == value:
            return
        self._loading = value
        icon = self._ensure_loading_icon() if value else self._loading_icon
        if icon is not None:
            icon.size = self._loading_icon_size  # type: ignore[attr-defined]
            icon.spinning = value  # type: ignore[attr-defined]
        # 指示器显隐影响绘制几何：一次性重排（非动画帧逐帧布局）
        self.request_layout()

    # checked_children / un_checked_children 保留手写 property：仅接受字符串
    _checked_children: str
    _un_checked_children: str

    @property
    def checked_children(self) -> str:
        """开启时内部显示文字（仅字符串）。"""
        return self._checked_children

    @checked_children.setter
    def checked_children(self, value: str):
        if not isinstance(value, str):
            raise TypeError(f"checked_children 仅支持字符串，收到 {type(value).__name__}")
        if self._checked_children == value:
            return
        self._checked_children = value
        self.request_repaint()

    @property
    def un_checked_children(self) -> str:
        """关闭时内部显示文字（仅字符串）。"""
        return self._un_checked_children

    @un_checked_children.setter
    def un_checked_children(self, value: str):
        if not isinstance(value, str):
            raise TypeError(f"un_checked_children 仅支持字符串，收到 {type(value).__name__}")
        if self._un_checked_children == value:
            return
        self._un_checked_children = value
        self.request_repaint()

    @property
    def on_change(self) -> Optional[Callable[[bool], None]]:
        """状态变化回调（仅用户操作触发；可运行时替换/置 None）。"""
        return self._on_change

    @on_change.setter
    def on_change(self, value: Optional[Callable[[bool], None]]):
        self._on_change = value
    active_color: Optional[Color] = color_attr(default=None)
    inactive_color: Optional[Color] = color_attr(default=None)
    thumb_size: Optional[int] = reactive_attr(default=None, invalidates="layout")
    font_size: Optional[int] = reactive_attr(default=None, invalidates="layout")

    @property
    def effective_width(self) -> int:
        """轨道宽度（size 档位；带内部文字时按内容加宽）。"""
        return switch_metrics(self.size)["width"]

    @property
    def effective_height(self) -> int:
        """轨道高度（size 档位）。"""
        return switch_metrics(self.size)["height"]

    @property
    def effective_thumb_size(self) -> int:
        """滑块尺寸（用户值优先于 size 档位默认值）。"""
        if self.thumb_size is not None:
            return int(self.thumb_size)
        return switch_metrics(self.size)["thumb_size"]

    def __init__(
        self,
        checked: bool = False,
        text: str = "",
        checked_children: str = "",
        un_checked_children: str = "",
        on_change: Optional[Callable[[bool], None]] = None,
        disabled: bool = False,
        active_color: Optional[ColorLike] = None,
        inactive_color: Optional[ColorLike] = None,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        thumb_size: Optional[int] = None,
        font_size: Optional[int] = None,
        **kwargs,
    ):
        """
        Args:
            checked: 开关状态
            text: 外侧标签文本
            checked_children: 开启时内部显示文字（仅字符串）
            un_checked_children: 关闭时内部显示文字（仅字符串）
            on_change: 状态变化回调，参数为当前是否开启
            disabled: 是否禁用
            active_color: 开启状态颜色（None 时使用主题 primary）
            inactive_color: 关闭状态颜色（None 时使用主题 text_quaternary，antd colorTextQuaternary）
            size: 组件尺寸（ComponentSize 或字符串 small/default/large），
                决定轨道宽高/滑块尺寸/字号的默认值（来自主题三档 token）
            thumb_size: 滑块尺寸（None 使用 size 档位默认值）
            font_size: 标签字体大小（None 使用 size 档位默认值）
        """
        # 例外（AGENTS §11）：基类 __init__ 的 kwargs 循环会调用同名 setter
        # （loading= 经 **kwargs 透传），依赖字段必须在其之前初始化。
        # 初始 checked 由 super 之后的 setter 落位（未挂载 → MotionValue 直接跳终值）。
        self._checked = False
        self._loading = False
        self._loading_icon = None
        self._hovered = False
        self._pressed = False
        # 绘制期状态过渡进度（只重绘，不重排）：thumb 位置 + hover 轨道色。
        # 降级（无窗口 / 动效关闭 / duration 0）由 MotionValue 直接跳终值。
        self._position = MotionValue(self, initial=0.0, duration="base", curve=Curves.ease_in_out)
        self._hover_progress = MotionValue(self, initial=0.0, duration="base", curve=Curves.ease_in_out)
        # 按下拉伸进度（antd `switchHandleActiveInset`；绘制期属性，只重绘）
        self._press_progress = MotionValue(self, initial=0.0, duration="base", curve=Curves.ease_in_out)
        self._motion_values = [self._position, self._hover_progress, self._press_progress]

        super().__init__(**kwargs)

        # 焦点：注册 FocusManager + 焦点态重绘（FocusableMixin，on_mount 注册）
        self._init_focusable()

        # 纯内部状态（无 property）
        self._on_change = on_change
        self._checked_children = ""
        self._un_checked_children = ""

        # property/descriptor 参数走 setter
        self.disabled = disabled
        self.checked = checked
        self.text = text
        self.checked_children = checked_children
        self.un_checked_children = un_checked_children
        self.active_color = active_color  # type: ignore[assignment]
        self.inactive_color = inactive_color  # type: ignore[assignment]
        self.size = self.convert_enum(size, ComponentSize)
        self.thumb_size = thumb_size
        self.font_size = font_size

        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.MOUSE_UP, self._handle_mouse_up)
        # 键盘激活：Space 切换（antd Switch 语义）
        self.on(EventType.KEY_DOWN, self._handle_key_down)

    @property
    def effective_active_color(self) -> Color:
        """最终生效的开启色（用户值优先于组件 token ``track_checked``）。"""
        if self.active_color is not None:
            return self.active_color
        return cast(Color, resolve_component_tokens("Switch", self.size)["track_checked"])

    @property
    def effective_inactive_color(self) -> Color:
        """最终生效的关闭色（用户值优先于组件 token ``track``）。"""
        if self.inactive_color is not None:
            return self.inactive_color
        return cast(Color, resolve_component_tokens("Switch", self.size)["track"])

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值优先于 size 档位默认值）。"""
        if self.font_size is not None:
            return int(self.font_size)
        return switch_metrics(self.size)["font_size"]

    @property
    def _loading_icon_size(self) -> int:
        """loading 指示器尺寸（antd：fontSizeSM；不得大于拇指内可容纳尺寸）。"""
        available = self.effective_thumb_size - 4
        return max(2, min(int(theme_manager.current_theme.font_size_sm), available))

    def _ensure_loading_icon(self) -> Component:
        """惰性创建拇指内的 Spin（复用既有 loading 组件，不手写旋转几何）。"""
        if self._loading_icon is None:
            from ..feedback.loading import Spin

            icon = Spin(
                color=resolve_component_tokens("Switch", self.size)["loading_icon"],
                size=self._loading_icon_size,
                spinning=False,
                line_width=_LOADING_ICON_LINE_WIDTH,
            )
            self._loading_icon = icon
            self.add_child(icon)
        return self._loading_icon

    def _is_interaction_blocked(self) -> bool:
        return self._disabled or self.loading

    def _handle_mouse_enter(self, event):
        if self.loading:
            self.set_cursor(CursorType.WAIT)
        elif self.enabled:
            self._hovered = True
            self._hover_progress.set_target(1.0)
            self.set_cursor(CursorType.HAND)
            self.request_repaint()
        else:
            self.set_cursor(CursorType.NO)

    def _handle_mouse_leave(self, event):
        self._hovered = False
        self._pressed = False
        self._hover_progress.set_target(0.0)
        self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    def _handle_mouse_down(self, event):
        if self.enabled and not self.loading:
            self.request_focus()
            self._pressed = True
            self._press_progress.set_target(1.0)
            self.request_repaint()

    def _handle_mouse_up(self, event):
        # 释放即回弹（antd `:active` 只在按下期间拉伸）
        self._press_progress.set_target(0.0)
        if self.enabled and not self.loading and self._pressed:
            self._pressed = False
            self._toggle()

    def _toggle(self) -> None:
        """切换开关并触发既有 on_change（鼠标点击与键盘 Space 共用）。"""
        self.checked = not self.checked
        if self._on_change is not None:
            self._on_change(self.checked)
        self.request_repaint()

    def _handle_key_down(self, event):
        """键盘激活：Space 切换（禁用 / loading 不响应；事件不外溢）。"""
        if not self.enabled or self.loading or event.target is not self:
            return
        key = getattr(event, "key", None)
        if key is not None and key.key_name == "Space":
            self._toggle()
            event.stop_propagation()

    def _estimate_text_width(self, text: str, font_size: int) -> float:
        return estimate_text_width(text, font_size)

    def _track_padding(self) -> float:
        return float(resolve_component_tokens("Switch", self.size)["track_padding"])

    def _calculate_inner_text_switch_width(self) -> float:
        if not self.checked_children and not self.un_checked_children:
            return 0

        inner_font_size = max(9, (self.effective_font_size) - 4)
        max_text = max(self.checked_children, self.un_checked_children, key=len)
        text_w = self._estimate_text_width(max_text, inner_font_size)

        thumb = self.effective_thumb_size
        padding = self._track_padding()
        min_sw = padding * 2 + thumb + text_w + 8
        return min_sw

    def _get_effective_switch_width(self) -> float:
        sw: float = self.effective_width
        inner_sw = self._calculate_inner_text_switch_width()
        if inner_sw > sw:
            sw = inner_sw
        return sw

    def get_preferred_size(self) -> Tuple[float, float]:
        sw = self._get_effective_switch_width()
        sh = self.effective_height
        h = max(sh, (self.effective_font_size) + 4)

        w = sw
        if self.text:
            label_gap = switch_metrics(self.size)["label_gap"]
            label_width = self._estimate_text_width(self.text, self.effective_font_size) + label_gap
            w += label_gap + label_width

        return (w, float(h))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))
        self._layout_loading_icon()
        return (self.width, self.height)

    def _layout_loading_icon(self) -> None:
        """layout 阶段定位拇指内 loading 指示器（子组件完整 bounds，§19）。

        位置取目标态（checked）的拇指中心：loading 期间交互被禁，thumb 不滑动；
        运行期程序化改 checked 时由下一次布局纠正。
        """
        icon = self._loading_icon
        if icon is None:
            return
        sw = self._get_effective_switch_width()
        sh = self.effective_height
        thumb = self.effective_thumb_size
        icon_size = self._loading_icon_size
        padding = self._track_padding()
        track_y = (self.height - sh) / 2
        thumb_x = (sw - thumb - padding) if self.checked else padding
        icon.layout(BoxConstraints.tight(icon_size, icon_size))
        icon.set_bounds_internal(
            thumb_x + (thumb - icon_size) / 2,
            track_y + padding + (thumb - icon_size) / 2,
            icon_size,
            icon_size,
        )

    def render(self, context: IGraphicsContext):
        tokens = resolve_component_tokens("Switch", self.size)
        sw = self._get_effective_switch_width()
        sh = self.effective_height
        thumb = self.effective_thumb_size
        # 局部坐标：track 起始 y 居中
        track_y = (self.height - sh) / 2

        # ✅ theme_manager.current_theme.X 已是 Color 实例；effective_*_color 已归一化
        theme = theme_manager.current_theme
        white = tokens["thumb"]
        active_color = self.effective_active_color
        if not self.enabled:
            # AntD 禁用态：整体 65% 不透明度（用 alpha 近似）
            track_color = (
                active_color.with_alpha(166) if self.checked else self.effective_inactive_color.with_alpha(166)
            )
            thumb_fill = white.with_alpha(166)
        else:
            # 绘制期插值：关闭 ↔ 开启色按 thumb 进度过渡（antd transition all .2s），
            # 悬停色再按 hover 进度叠加（关闭态 colorTextQuaternary→Tertiary）。
            position = self._position.value
            hover = self._hover_progress.value
            off_normal = self.effective_inactive_color
            off_hover = tokens["track_hover"] if self.inactive_color is None else off_normal
            on_hover = (
                make_variants(self.active_color, theme=theme).hover
                if self.active_color is not None
                else tokens["track_checked_hover"]
            )
            off_color = lerp_color(off_normal, off_hover, hover)
            on_color = lerp_color(active_color, on_hover, hover)
            track_color = lerp_color(off_color, on_color, position)
            thumb_fill = white

        # 局部坐标：track 原点为 (0, track_y)
        track_rect = Rect(0, track_y, sw, sh)
        context.draw_rectangle(
            track_rect,
            fill_color=track_color,
            border_color=None,
            radius=sh / 2,
        )

        padding = self._track_padding()
        # thumb 平移：绘制期按进度插值（0.2s ease-in-out），动画帧不重排
        thumb_x = padding + (sw - thumb - padding * 2) * self._position.value
        thumb_y = track_y + padding

        # antd `:active` 拉伸（`switchHandleActiveInset: '-30%'`）：按下时拇指沿轴向
        # 加宽 30%，反向侧不收（始终从靠 midline 的一侧生长），退场按同一进度回弹。
        thumb_w = float(thumb)
        if self.enabled and not self.loading and self._press_progress.value > 0.0:
            grow = thumb * SWITCH_HANDLE_STRETCH * self._press_progress.value
            thumb_w = thumb + grow
            if self.checked:
                thumb_x -= grow
        thumb_rect = Rect(thumb_x, thumb_y, thumb_w, thumb)
        # antd `handleShadow`（`0 2px 4px 0` 深绿 20%）：拇指投影按 light 档成组取色，
        # 用同心椭圆近似（圆形手柄不用矩形阴影，避免与轨道/滑块绘制序混淆）。
        _paint_thumb_shadow(context, thumb_rect, tokens["handle_shadow"])
        context.draw_rectangle(
            thumb_rect,
            fill_color=thumb_fill,
            border_color=None,
            radius=thumb / 2,
        )

        # loading：拇指内复用 Spin（非自绘旋转几何）；位置已在 layout 阶段定位
        if self._loading and self._loading_icon is not None:
            # antd：关闭态 rgba(0,0,0,opacityLoading)，开启态 switchColor(primary)
            loading_color = (
                self.effective_active_color
                if self.checked
                else theme.black.with_alpha(int(round(255 * theme.opacity_loading)))
            )
            self._loading_icon.color = loading_color  # type: ignore[attr-defined]
            self._loading_icon.paint(context)

        inner_text = self.checked_children if self.checked else self.un_checked_children
        if inner_text:
            inner_font_size = max(9, self.effective_font_size - 4)
            font = Font(size=inner_font_size, weight=theme_manager.current_theme.font_weight_normal)
            tw: float
            th: float
            tw, th = (
                context.measure_text(inner_text, font)
                if hasattr(context, "measure_text")
                else (len(inner_text) * 6.0, float(inner_font_size))
            )

            available_width = sw - thumb - padding * 2
            if self.checked:
                text_x = padding + (available_width - tw) / 2
            else:
                text_x = padding + thumb + (available_width - tw) / 2
            text_y = track_y + (sh - th) / 2
            text_rect = Rect(text_x, text_y, tw, th)
            context.draw_text(inner_text, text_rect, font, tokens["inner_text"])

        if self.text:
            # 局部坐标：label 起始 x = sw + label_gap
            label_gap = switch_metrics(self.size)["label_gap"]
            label_x = sw + label_gap
            font = Font(size=self.effective_font_size, weight=theme_manager.current_theme.font_weight_normal)

            if not self.enabled:
                text_color = tokens["label_disabled"]
            else:
                # antd 语义：label 文字使用 colorText
                text_color = tokens["label"]

            tw, th = (
                context.measure_text(self.text, font)
                if hasattr(context, "measure_text")
                else (
                    len(self.text) * self.effective_font_size * 0.6,
                    float(self.effective_font_size),
                )
            )
            label_y = (self.height - th) / 2
            label_rect = Rect(label_x, label_y, self.width - sw - label_gap, th)
            context.draw_text(self.text, label_rect, font, text_color)

        # focus-visible：统一焦点环（2px 10% 外环 + 1px primary 边框；未聚焦零绘制）
        self.paint_focus_ring(
            context,
            Rect(0, 0, self.width, self.height),
            radius=float(tokens["border_radius"]),
            border_width=float(tokens["border_width"]),
        )

    def on_mount(self):
        """挂载时接回状态过渡动画（复用同一实例再挂载：Card / Alert 主题重建）。"""
        super().on_mount()
        revive_motion_values(self)

    def on_unmount(self):
        """卸载时停止状态过渡动画（loading 指示器由基类递归卸载并停表）。"""
        dispose_motion_values(self)
        super().on_unmount()

    def find_component_at(self, x: float, y: float):
        """命中：开关整体热区外扩到最小 24×24（loading 指示器不拦截点击）。"""
        if not self.visible:
            return None
        if contains_hit(expand_hit_rect(0.0, 0.0, self.width, self.height), x, y):
            return self
        return None

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        if not self.enabled:
            return False
        abs_x, abs_y = self.get_absolute_position()
        return contains_hit(
            expand_hit_rect(0.0, 0.0, self.width, self.height),
            window_mouse_x - abs_x,
            window_mouse_y - abs_y,
        )
