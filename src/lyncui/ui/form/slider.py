"""
Slider 滑块组件
数值范围选择，支持拖拽和点击
"""

import math
from typing import Any, Callable, Dict, List, Optional, Tuple, Union, cast

from ...core import Color, Font, Rect
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._color import ColorLike
from .._focus_ring import FOCUS_RING_SPREAD, FocusableMixin
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import resolve_component_tokens, slider_metrics
from ..attributes import color_attr, reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ComponentSize
from ..motion import MotionValue, dispose_motion_values, lerp_color, revive_motion_values

#: 悬停 / 拖拽光圈最大外扩（逻辑像素；antd ``sliderHandleLineWidthHover`` 量级）
_RING_SPREAD = 4.0
#: 光圈不透明度（0-255）：antd `outline: 6px solid colorPrimary@0.2`
_RING_ALPHA = 51


class Slider(FocusableMixin, Component):
    """
    滑块组件

    特性：
    - 支持拖拽和点击调整数值
    - 支持设置最小值/最大值/步长
    - 支持显示当前值
    - 支持禁用状态
    - 支持自定义颜色

    用法：
        slider = Slider(min=0, max=100, value=50, on_change=lambda v: print(v))
        slider = Slider(min=0, max=1, step=0.1, value=0.5)
    """

    # ── 声明式属性（reactive_attr）──
    size = reactive_attr(default=ComponentSize.MEDIUM, invalidates="layout", enum=ComponentSize)
    show_value = reactive_attr(default=False, invalidates="layout")
    color: Optional[Color] = color_attr(default=None)
    thumb_size: Optional[int] = reactive_attr(default=None, invalidates="layout")
    font_size: Optional[int] = reactive_attr(default=None, invalidates="layout")
    track_height: Optional[int] = reactive_attr(default=None, invalidates="layout")

    # value/min/max/step 保留手写 property：setter 含 _clamp_value 钳制与联动
    _value: Union[float, Tuple[float, float]]
    _min: float
    _max: float
    _step: float
    _range: bool
    _active_thumb: int
    _marks: Dict[float, str]
    # hover / drag 光圈进度（绘制期属性；只 request_repaint，绝不 request_layout）
    _hover_progress: MotionValue
    _motion_values: List[MotionValue]

    @property
    def effective_thumb_size(self) -> int:
        """滑块尺寸（用户值优先于 size 档位默认值）。"""
        if self.thumb_size is not None:
            return int(self.thumb_size)
        return slider_metrics(self.size)["thumb_size"]

    @property
    def effective_track_height(self) -> int:
        """轨道高度（用户值优先于 size 档位默认值）。"""
        if self.track_height is not None:
            return int(self.track_height)
        return slider_metrics(self.size)["track_height"]

    @property
    def value(self) -> Union[float, Tuple[float, float]]:
        return self._value

    @value.setter
    def value(self, val):
        if self._range:
            self._value = self._clamp_pair(val)
        else:
            self._value = self._clamp_value(float(val))
        self.request_repaint()

    @property
    def range(self) -> bool:
        """是否双滑块区间模式。"""
        return self._range

    @range.setter
    def range(self, value: bool):
        value = bool(value)
        if self._range == value:
            return
        self._range = value
        if value:
            if not isinstance(self._value, tuple):
                current = self._single()
                self._value = self._clamp_pair((current, current))
        else:
            if isinstance(self._value, tuple):
                self._value = self._value[0]
        self.request_layout()
        self.request_repaint()

    @property
    def marks(self) -> Dict[float, str]:
        return dict(self._marks)

    @marks.setter
    def marks(self, value: Optional[Dict[float, str]]):
        self._marks = dict(value or {})
        self.request_layout()
        self.request_repaint()

    @property
    def min(self) -> float:
        return self._min

    @min.setter
    def min(self, val: float):
        val = float(val)
        if not math.isfinite(val):
            raise ValueError(f"min 必须是有限数值，收到 {val!r}")
        if val > self._max:
            raise ValueError(f"min ({val}) 不能大于 max ({self._max})")
        self._min = val
        self._value = self._clamp_pair(self._value) if self._range else self._clamp_value(self._single())
        self.request_layout()

    @property
    def max(self) -> float:
        return self._max

    @max.setter
    def max(self, val: float):
        val = float(val)
        if not math.isfinite(val):
            raise ValueError(f"max 必须是有限数值，收到 {val!r}")
        if val < self._min:
            raise ValueError(f"max ({val}) 不能小于 min ({self._min})")
        self._max = val
        self._value = self._clamp_pair(self._value) if self._range else self._clamp_value(self._single())
        self.request_layout()

    @property
    def step(self) -> float:
        return self._step

    @step.setter
    def step(self, val: float):
        val = float(val)
        if not math.isfinite(val) or val <= 0:
            raise ValueError(f"step 必须是正有限数值，收到 {val!r}")
        self._step = val
        self._value = self._clamp_pair(self._value) if self._range else self._clamp_value(self._single())
        self.request_repaint()

    @property
    def on_change(self) -> Optional[Callable[[Any], None]]:
        """值变化回调（仅用户操作触发；range 模式载荷为 (start, end)）。"""
        return self._on_change

    @on_change.setter
    def on_change(self, value: Optional[Callable[[Any], None]]):
        self._on_change = value

    def __init__(
        self,
        value: float = 0,
        min: float = 0,
        max: float = 100,
        step: float = 1,
        on_change: Optional[Callable[[float], None]] = None,
        show_value: bool = False,
        disabled: bool = False,
        color: Optional[ColorLike] = None,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        track_height: Optional[int] = None,
        thumb_size: Optional[int] = None,
        font_size: Optional[int] = None,
        range: bool = False,
        marks: Optional[Dict[float, str]] = None,
        **kwargs,
    ):
        """
        Args:
            value: 当前值
            min: 最小值
            max: 最大值
            step: 步长（必须为正有限数值）
            on_change: 值变化回调，参数为当前值
            show_value: 是否显示当前值文字
            disabled: 是否禁用
            color: 主色（None 时使用主题 primary）
            size: 组件尺寸（ComponentSize 或字符串 small/default/large），决定轨道/滑块默认尺寸
            track_height: 轨道高度（None 使用 size 档位默认值）
            thumb_size: 滑块尺寸（None 使用 size 档位默认值）
            font_size: 值显示字体大小（None 使用 size 档位默认值）
            range: 是否双滑块区间模式（value 使用 (start, end)）
            marks: 刻度标记 {数值: 标签}
        """
        super().__init__(**kwargs)

        # 焦点：注册 FocusManager + 焦点态重绘（FocusableMixin，on_mount 注册）
        self._init_focusable()

        # 纯内部状态（无 property）
        self._dragging = False
        self._hovered = False
        self._on_change = on_change
        # value/min_val/max_val/step 保留手写 property：_clamp_value 依赖这四个字段，
        # 必须在首次 setter 赋值前初始化
        self._range = False
        self._active_thumb = 0
        self._marks = {}
        self._value = 0
        self._min = 0.0
        self._max = 100.0
        self._step = 1.0

        # 状态过渡进度（绘制期）：hover / drag 光圈 + handle 颜色插值 0→1。
        # 只 request_repaint()，动画帧绝不 request_layout()（AGENTS §8.7）；
        # 无窗口 / 动效关闭 / duration=0 时 MotionValue 直接跳终值。
        self._hover_progress = MotionValue(self, initial=0.0, duration="base")
        self._motion_values = [self._hover_progress]

        # property/descriptor 参数走 setter
        self.disabled = disabled
        self.min = min
        self.max = max
        self.step = step
        self.show_value = show_value
        self._range = False
        self.range = range
        if marks is not None:
            self.marks = marks
        self.value = value
        self.color = color  # type: ignore[assignment]
        self.size = self.convert_enum(size, ComponentSize)
        self.thumb_size = thumb_size
        self.font_size = font_size
        self.track_height = track_height

        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_UP, self._handle_mouse_up)
        # 键盘激活：←/→ 按 step 调整值（antd Slider 语义）
        self.on(EventType.KEY_DOWN, self._handle_key_down)

    def _clamp_value(self, val: float) -> float:
        """按 min 起点量化到 step，并在出口钳制到 [min, max]。

        量化用 floor + 极小 epsilon：键盘按步长累加（如 0.5 + 0.1）时浮点
        表示会略小于网格点（0.5999…），纯 floor 会原地不动（0.1 步长回归）。
        """
        value = max(self._min, min(self._max, float(val)))
        steps = math.floor((value - self._min) / self._step + 1e-9)
        return max(self._min, min(self._max, self._min + steps * self._step))

    def _clamp_pair(self, pair) -> Tuple[float, float]:
        try:
            first, second = float(pair[0]), float(pair[1])
        except (TypeError, ValueError, IndexError):
            first = second = float(self._min)
        low = self._clamp_value(first)
        high = self._clamp_value(second)
        return (low, high) if low <= high else (high, low)

    @property
    def effective_color(self) -> Color:
        """最终生效的主色（用户值优先于组件 token ``accent``）。

        antd：轨道填充是 ``colorPrimaryBorder``，而 handle 激活色 / 光圈是
        ``colorPrimary`` —— 两者不是同一个 token，故突出色单列 ``accent``。
        """
        if self.color is not None:
            return self.color
        return cast(Color, resolve_component_tokens("Slider", self.size)["accent"])

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值优先于组件 token ``font_size``）。"""
        if self.font_size is not None:
            return int(self.font_size)
        return int(resolve_component_tokens("Slider", self.size)["font_size"])

    def _ring_progress(self) -> float:
        """光圈 / handle 颜色过渡进度（0-1，绘制期读取；禁用时恒为 0）。"""
        if not self.enabled:
            return 0.0
        return float(self._hover_progress.value)

    def _ring_spread(self) -> float:
        """当前光圈外扩量（逻辑像素；0 = 无外扩，用于 paint_bounds 保守边界）。

        antd 的 hover 视觉最大外扩是 ``outline 6px``（``_RING_SPREAD × 2``，
        淡色外带），如实心环 ``0 0 0 3px`` 更窄。
        """
        return _RING_SPREAD * 2.0 * self._ring_progress()

    def _marks_height(self) -> float:
        """刻度区高度：antd 刻度点 8px + 2px 间距 + 刻度文字字号。"""
        if not self._marks:
            return 0.0
        tokens = resolve_component_tokens("Slider", self.size)
        return float(tokens["dot_size"]) + 2.0 + float(tokens["mark_font_size"])

    def _content_height(self) -> float:
        return max(1.0, self.height - self._marks_height())

    def _get_value_text_rect(self) -> Rect:
        font_size = self.effective_font_size
        value_metrics = slider_metrics(self.size)
        return Rect(
            self.width + value_metrics["value_gap"],
            (self._content_height() - font_size) / 2,
            value_metrics["value_text_width"],
            font_size,
        )

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：值文本 + hover/drag 光圈 + 焦点环均在布局矩形外绘制。

        分层渲染按该边界归因脏区：漏掉值文本会导致拖动时文本不重绘；漏掉光圈 /
        焦点环会在悬停 / 聚焦首末帧留下残影。外扩只影响绘制，不扩大命中区域
        （``hit_test`` / ``find_component_at`` 仍按外扩命中矩形守卫，AGENTS §18）。
        """
        grow = max(self._ring_spread(), float(FOCUS_RING_SPREAD))
        if self.show_value:
            rect = self._get_value_text_rect()
            width = max(self.width, rect.x + rect.width)
            height = max(self.height, rect.y + rect.height)
        else:
            width, height = self.width, self.height
        return (-grow, -grow, width + 2.0 * grow, height + 2.0 * grow)

    def _get_track_rect(self) -> Rect:
        # 局部坐标：原点 (0,0) 已由 render() 的 translate 应用
        thumb_size = self.effective_thumb_size
        track_height = self.effective_track_height
        padding = thumb_size / 2
        track_y = (self._content_height() - track_height) / 2
        return Rect(padding, track_y, self.width - thumb_size, track_height)

    def _thumb_x_for(self, value: float) -> float:
        if self._max == self._min:
            ratio = 0.0
        else:
            ratio = (value - self._min) / (self._max - self._min)
        thumb_size = self.effective_thumb_size
        padding = thumb_size / 2
        return padding + ratio * (self.width - thumb_size)

    def _get_thumb_x(self) -> float:
        return self._thumb_x_for(self._single())

    def _value_from_x(self, mouse_x: float) -> float:
        thumb_size = self.effective_thumb_size
        padding = thumb_size / 2
        track_width = self.width - thumb_size
        if track_width <= 0:
            return self._min
        ratio = (mouse_x - padding) / track_width
        ratio = max(0.0, min(1.0, ratio))
        return self._min + ratio * (self._max - self._min)

    def _handle_mouse_enter(self, event):
        if self.enabled:
            self._hovered = True
            self._hover_progress.set_target(1.0)
            self.set_cursor(CursorType.HAND)
            self.request_repaint()
        else:
            self.set_cursor(CursorType.NO)

    def _handle_mouse_leave(self, event):
        self._hovered = False
        if not self._dragging:
            # 拖拽中移出仍保持光圈（逻辑鼠标捕获在 Slider 上）
            self.set_cursor(CursorType.ARROW)
            self._hover_progress.set_target(0.0)
        self.request_repaint()

    def _handle_mouse_down(self, event):
        if not self.enabled or not hasattr(event, "mouse") or not event.mouse:
            return
        self.request_focus()

        local_x = event.local_x

        new_val = self._clamp_value(self._value_from_x(local_x))

        if self._range:
            low, high = self._value if isinstance(self._value, tuple) else (self._single(), self._single())
            self._active_thumb = 0 if abs(new_val - low) <= abs(new_val - high) else 1
            if self._active_thumb == 0:
                low = min(new_val, high)
            else:
                high = max(new_val, low)
            new_value: Union[float, Tuple[float, float]] = (low, high)
        else:
            new_value = new_val

        if new_value != self._value:
            self._value = new_value
            if self._on_change is not None:
                self._on_change(self._value)

        self._dragging = True
        self._hover_progress.set_target(1.0)
        window = self.get_root_window()
        if window is not None:
            window.focus_manager.request_mouse_capture(self)
        self.request_repaint()

    def _handle_mouse_move(self, event):
        if not self._dragging or not self.enabled:
            return
        if not hasattr(event, "mouse") or not event.mouse:
            return

        local_x = event.local_x

        new_val = self._clamp_value(self._value_from_x(local_x))
        if self._range and isinstance(self._value, tuple):
            low, high = self._value
            if self._active_thumb == 0:
                low = min(new_val, high)
            else:
                high = max(new_val, low)
            new_value: Union[float, Tuple[float, float]] = (low, high)
        else:
            new_value = new_val

        if new_value != self._value:
            self._value = new_value
            if self._on_change is not None:
                self._on_change(self._value)
            self.request_repaint()

    def _handle_mouse_up(self, event):
        if self._dragging:
            self._dragging = False
            self._hover_progress.set_target(1.0 if self._hovered else 0.0)
            window = self.get_root_window()
            if window is not None:
                window.focus_manager.release_mouse_capture(self)
            self.request_repaint()

    def _handle_key_down(self, event):
        """键盘激活：←/→ 按 step 调整值（禁用不响应；事件不外溢）。"""
        if not self.enabled or event.target is not self:
            return
        key = getattr(event, "key", None)
        name = key.key_name if key is not None else ""
        if name == "ArrowLeft":
            self._step_value(-self._step)
            event.stop_propagation()
        elif name == "ArrowRight":
            self._step_value(self._step)
            event.stop_propagation()

    def _step_value(self, delta: float) -> None:
        """按步长调整值并触发 on_change（range 模式调整活动滑块，保持 low ≤ high）。"""
        if self._range and isinstance(self._value, tuple):
            low, high = self._value
            if self._active_thumb == 0:
                new_low = min(self._clamp_value(low + delta), high)
                new_value: Union[float, Tuple[float, float]] = (new_low, high)
            else:
                new_high = max(self._clamp_value(high + delta), low)
                new_value = (low, new_high)
        else:
            new_value = self._clamp_value(self._single() + delta)
        if new_value == self._value:
            return
        self._value = new_value
        if self._on_change is not None:
            self._on_change(self._value)
        self.request_repaint()

    def get_preferred_size(self) -> Tuple[float, float]:
        h = self.effective_thumb_size + 10 + self._marks_height()
        w = 200
        if self.show_value:
            w += 40
        return (w, h)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        tokens = resolve_component_tokens("Slider", self.size)
        track_rect = self._get_track_rect()
        thumb_idle = float(self.effective_thumb_size)
        track_height = self.effective_track_height
        font_size = self.effective_font_size
        thumb_y = self._content_height() / 2

        theme = theme_manager.current_theme
        theme_color = self.effective_color
        progress = self._ring_progress()
        thumb_border: Optional[Color] = None
        if not self.enabled:
            track_bg_color = tokens["disabled_rail"]
            track_fill_color = tokens["disabled_track"]
            thumb_fill = tokens["disabled_thumb"]
            thumb = thumb_idle
        else:
            # antd：悬停时轨道底 / 已选轨道分别过渡到 railHoverBg / trackHoverBg
            track_bg_color = lerp_color(tokens["rail"], tokens["rail_hover"], progress)
            # antd：已选轨道 = colorPrimaryBorder；实例 color 是用户显式覆盖，直接用于轨道
            base_track = tokens["track"]
            track_fill_color = (
                theme_color
                if self.color is not None
                else lerp_color(base_track, tokens["track_hover"], progress)
            )
            # antd：handle 恒为「浅底 + 主色系描边」，hover / drag 时**放大**而非换色
            hover_size = float(tokens["thumb_size_hover"])
            thumb = thumb_idle + (hover_size - thumb_idle) * progress
            thumb_fill = tokens["thumb_bg"]
            idle_border = (
                theme_color if self.color is not None else tokens["thumb_border"]
            )
            hover_border = (
                theme_color
                if self.color is not None
                else tokens["thumb_border_hover"]
            )
            thumb_border = lerp_color(idle_border, hover_border, progress)

        track_radius = track_height / 2
        bg_track = Rect(track_rect.x, track_rect.y, track_rect.width, track_rect.height)
        context.draw_rectangle(bg_track, fill_color=track_bg_color, border_color=None, radius=track_radius)

        if self._max > self._min:
            if self._range and isinstance(self._value, tuple):
                low = self._thumb_x_for(self._value[0])
                high = self._thumb_x_for(self._value[1])
            else:
                low = track_rect.x
                high = self._thumb_x_for(self._single())
            fill_width = max(0.0, high - low)
            if fill_width > 0:
                context.save_clip()
                try:
                    context.clip_rect(low, track_rect.y - 1, fill_width, track_rect.height + 2)
                    context.draw_rectangle(bg_track, fill_color=track_fill_color, border_color=None, radius=track_radius)
                finally:
                    context.restore_clip()

        # 刻度标记
        if self._marks:
            mark_font = Font(
                size=int(tokens["mark_font_size"]),
                weight=theme_manager.current_theme.font_weight_normal,
            )
            mark_y = self._content_height() + 2
            for value, label in sorted(self._marks.items()):
                if not (self._min <= float(value) <= self._max):
                    continue
                x = self._thumb_x_for(float(value))
                # antd：刻度点是 8×8 圆形（colorBgElevated 底 + `handleLineWidth` 描边），
                # 描边宽度与 handle 的 box-shadow 环同源（lineWidth + 1）
                dot = float(tokens["dot_size"])
                line_w = float(tokens["thumb_border_width"])
                dot_border = (
                    tokens["dot_active_border"]
                    if float(value) <= self._single()
                    else tokens["mark_dot_border"]
                )
                # draw_ellipse 只支持「填充 + 描边同色」，用两层椭圆等效 1px 描边
                context.draw_ellipse(
                    Rect(x - dot / 2, mark_y, dot, dot),
                    fill_color=dot_border,
                )
                context.draw_ellipse(
                    Rect(
                        x - dot / 2 + line_w,
                        mark_y + line_w,
                        dot - line_w * 2,
                        dot - line_w * 2,
                    ),
                    fill_color=tokens["mark_dot"],
                )
                text = str(label)
                tw, th = context.measure_text(text, mark_font)
                context.draw_text(
                    text,
                    Rect(x - tw / 2, mark_y + dot + 2, tw, th),
                    mark_font,
                    tokens["mark_label"],
                )

        values: List[float] = (
            list(self._value) if self._range and isinstance(self._value, tuple) else [self._single()]
        )
        # antd：hover / drag 时 handle 外是 `0 0 0 3px colorPrimary` 实心环 +
        # `outline 6px colorPrimary@0.2` 淡色外带。两者都按进度外扩，先画淡带再画实环，
        # 最后由 handle 覆盖内部形成环（绘制期属性，不触发重排）。
        if self.enabled and progress > 0.0:
            outline_color = tokens["thumb_outline"]
            for value in values:
                cx = self._thumb_x_for(value)
                # 淡色外带（antd handleActiveOutlineColor，默认 primary @ 20%）
                outer_radius = thumb / 2 + _RING_SPREAD * 2.0 * progress
                context.draw_ellipse(
                    Rect(
                        cx - outer_radius,
                        thumb_y - outer_radius,
                        outer_radius * 2,
                        outer_radius * 2,
                    ),
                    fill_color=outline_color.with_alpha(
                        int(round(outline_color.a * progress))
                    ),
                )
                # 实心环（box-shadow 0 0 0 3px colorPrimary）
                ring_radius = thumb / 2 + _RING_SPREAD * 0.5 * progress
                context.draw_ellipse(
                    Rect(
                        cx - ring_radius,
                        thumb_y - ring_radius,
                        ring_radius * 2,
                        ring_radius * 2,
                    ),
                    fill_color=theme_color.with_alpha(int(round(255 * progress))),
                )

        border_width_idle = float(tokens["thumb_border_width"])
        border_width_hover = float(tokens["thumb_border_width_hover"])
        thumb_border_width = border_width_idle + (border_width_hover - border_width_idle) * progress
        for value in values:
            thumb_x = self._thumb_x_for(value)
            thumb_rect = Rect(thumb_x - thumb / 2, thumb_y - thumb / 2, thumb, thumb)
            context.draw_rectangle(
                thumb_rect,
                fill_color=thumb_fill,
                border_color=thumb_border,
                border_width=thumb_border_width if thumb_border is not None else 0,
                radius=thumb / 2,
            )

        if self.show_value:
            if self._range and isinstance(self._value, tuple):
                val_text = self._format_value(self._value[0]) + " - " + self._format_value(self._value[1])
            else:
                val_text = self._format_value(self._single())
            font = Font(size=font_size, weight=theme_manager.current_theme.font_weight_normal)
            context.draw_text(val_text, self._get_value_text_rect(), font, tokens["value_text"])

        # focus-visible：统一焦点环（2px 10% 外环 + 1px primary 边框；未聚焦零绘制）
        self.paint_focus_ring(
            context,
            Rect(0, 0, self.width, self.height),
            radius=theme.border_radius_sm,
            border_width=theme_manager.current_theme.line_width,
        )

    def on_mount(self):
        """挂载时接回 hover 过渡动画（复用同一实例再挂载：Card / Alert 主题重建）。"""
        super().on_mount()
        revive_motion_values(self)

    def on_unmount(self):
        dispose_motion_values(self)
        super().on_unmount()

    def find_component_at(self, x: float, y: float):
        """命中：热区外扩到最小 24×24（视觉 / 布局不变，AGENTS §18）。"""
        if not self.visible:
            return None
        if contains_hit(expand_hit_rect(0.0, 0.0, self.width, self.height), x, y):
            return self
        return None

    def _single(self) -> float:
        value = self._value
        return float(value[0]) if isinstance(value, tuple) else float(value)

    def _format_value(self, value: float) -> str:
        return f"{value:.0f}" if self._step >= 1 else f"{value:.1f}"

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        if not self.enabled and not self._dragging:
            return False
        abs_x, abs_y = self.get_absolute_position()
        return contains_hit(
            expand_hit_rect(0.0, 0.0, self.width, self.height),
            window_mouse_x - abs_x,
            window_mouse_y - abs_y,
        )
