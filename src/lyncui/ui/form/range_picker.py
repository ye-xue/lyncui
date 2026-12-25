"""RangePicker 日期区间选择器。

- 起止日期在同一面板（左右双月历 + 可选 presets 列）
- 首次点击设置开始日期，再次点击设置结束日期（自动交换先后）
- disabled_date 谓词禁用日期；allow_clear 清空；format 控制展示与解析
"""

from datetime import date as dt_date
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

from ...core import Color, Font, Rect
from ...core.animation import Curves
from ...core.events import EventType
from ...core.text_utils import estimate_text_width
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._component_tokens import surface_colors
from .._focus_ring import focus_ring_bounds, paint_focus_ring
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import picker_metrics
from ..core import BoxConstraints, Component
from ..display.button import Button
from ..display.icons import Calendar as CalendarIcon
from ..enums import ComponentSize, CrossAxisAlignment, MainAxisSize, ValidateStatus
from ..layouts import Column, Container, Row
from ..motion import MotionValue
from ..overlay.anchored_panel import AnchoredPanel
from ..overlay.placement import OverlaySide
from ._calendar_panel import Calendar
from ._format import format_to_strftime, parse_with_format
from ._trigger import ThemeListenerMixin

__all__ = ["RangePicker"]


class _RangeOverlay(AnchoredPanel):
    """RangePicker 锚定面板：面板内容由 picker._panel 提供。"""

    def __init__(self, picker: "RangePicker"):
        super().__init__(
            picker,
            anchor=picker,
            preferred_side=OverlaySide.BOTTOM,
            gap=float(picker.GAP),
            margin=float(picker.PANEL_MARGIN),
            dismiss_on_outside_click=True,
        )
        self._picker = picker
        self.panel: Optional[Component] = None

    def _on_overlay_outside_press(self, x: float, y: float):
        self._picker._hide_panel()

    def set_panel(self, panel: Component) -> None:
        old = self.panel
        self.panel = panel
        if old is not None and old.parent is self:
            self.replace_child(old, panel)
        elif panel.parent is not self:
            self.add_child(panel)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        panel = self.panel
        if panel is None:
            self.width = 0.0
            self.height = 0.0
            return (0.0, 0.0)
        child_w, child_h = panel.layout(BoxConstraints.loose(constraints.max_width, constraints.max_height))
        self.width, self.height = constraints.constrain(child_w, child_h)
        panel.set_bounds_internal(0, 0, self.width, self.height)
        return (self.width, self.height)

    def _render_content(self, context: IGraphicsContext):
        if self.panel is not None:
            t = theme_manager.current_theme
            context.draw_shadow(
                Rect(0, 0, self.width, self.height),
                t.shadow_secondary_color,
                0,
                t.shadow_secondary_offset_y,
                t.shadow_secondary_blur,
            )
            self.panel.paint(context)


class _RangeTrigger(Component):
    """区间触发器：左右两段日期 + `~` 分隔 + 日历图标 + 清空按钮（绘制层）。"""

    def __init__(self, picker: "RangePicker"):
        super().__init__()
        self._picker = picker
        self._icon = CalendarIcon(
            size=float(picker.effective_picker_metrics["icon_size"]),
            color=theme_manager.current_theme.text_quaternary,
        )
        self.add_child(self._icon)
        self._left_text = ""
        self._right_text = ""
        self._left_width = 0.0
        self._right_width = 0.0
        self._layout_key: Any = None
        # antd RangePicker focus underline：2px primary，0.3s ease-out 自左向右展开
        self._focus_underline = MotionValue(
            self, initial=0.0, duration="slow", curve=Curves.ease_out
        )

    def _metrics(self) -> Dict[str, int]:
        """触发器几何（layout/render 时读取，不缓存）。"""
        return self._picker.effective_picker_metrics

    def _measure(self, text: str, font: Font) -> float:
        with self.measure_context() as ctx:
            if ctx is not None:
                try:
                    width, _ = ctx.measure_text(text, font)
                    return float(width)
                except Exception:
                    pass
        return estimate_text_width(text, font.size)

    def _truncate(self, text: str, max_width: float, font: Font) -> str:
        if max_width <= 0:
            return ""
        if self._measure(text, font) <= max_width:
            return text
        result = text
        while result and self._measure(result + "…", font) > max_width:
            result = result[:-1]
        return result + "…" if result else ""

    def _text_areas(self) -> Tuple[float, float, float, float]:
        picker = self._picker
        metrics = self._metrics()
        padding = picker.effective_padding_x
        icon_size = float(metrics["icon_size"])
        # 日历图标左侧固定 6px 内缩（豁免几何：无 picker metrics key）
        right = self.width - padding - icon_size - 6
        if picker.allow_clear:
            right -= metrics["clear_slot"]
        middle = float(metrics["sep_width"])
        half = max(0.0, (right - padding - middle) / 2)
        return (padding, padding + half + middle, half, half)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        picker = self._picker
        metrics = self._metrics()
        icon_size = float(metrics["icon_size"])
        self.width = constraints.max_width if constraints.max_width != float("inf") else constraints.min_width
        self.height = min(
            constraints.max_height if constraints.max_height != float("inf") else picker.effective_height,
            float(picker.effective_height),
        )
        font = Font(size=picker.effective_font_size, weight=theme_manager.current_theme.font_weight_normal)
        left_x, right_x, left_w, right_w = self._text_areas()
        start_text = picker._start_text()
        end_text = picker._end_text()
        left_display = self._truncate(start_text, left_w, font)
        right_display = self._truncate(end_text, right_w, font)
        key = (
            left_display,
            right_display,
            self.width,
            picker.effective_font_size,
            picker.allow_clear,
            picker.enabled,
            picker.status,
        )
        if key != self._layout_key:
            self._layout_key = key
            self._left_text = left_display
            self._right_text = right_display
            self._left_width = self._measure(left_display, font)
            self._right_width = self._measure(right_display, font)
        icon = self._icon
        if icon.size != icon_size:
            icon.size = icon_size
        icon_x = self.width - picker.effective_padding_x - icon_size
        icon.layout(BoxConstraints.tight(icon_size, icon_size))
        icon.set_bounds_internal(icon_x, (self.height - icon_size) / 2, icon_size, icon_size)
        return (self.width, self.height)

    def _colors(self):
        t = theme_manager.current_theme
        picker = self._picker
        if not picker.enabled:
            return t.fill_quaternary, t.border_disabled
        if picker.status == ValidateStatus.ERROR:
            return t.bg_container, t.error
        if picker.status == ValidateStatus.WARNING:
            return t.bg_container, t.warning
        if picker._panel_visible:
            return t.bg_container, t.primary
        if picker._hovered:
            return t.bg_container, surface_colors(t).border_hover
        return t.bg_container, t.border

    def clear_rect(self) -> Tuple[float, float, float]:
        picker = self._picker
        metrics = self._metrics()
        slot = float(metrics["clear_slot"])
        size = float(metrics["icon_size"])
        slot_left = self.width - picker.effective_padding_x - size - 6 - slot
        return (slot_left + (slot - size) / 2, (self.height - size) / 2, size)

    def clear_visible(self) -> bool:
        picker = self._picker
        return (
            picker.allow_clear
            and picker.enabled
            and picker.has_value()
            and (picker._hovered or picker._panel_visible or picker._clear_hovered)
        )

    def render(self, context: IGraphicsContext):
        picker = self._picker
        t = theme_manager.current_theme
        bg, border = self._colors()
        metrics = self._metrics()
        focused = picker._focus_visible()
        self._focus_underline.set_target(1.0 if focused else 0.0)
        radius = int(metrics["border_radius"])
        context.draw_rectangle(
            Rect(0, 0, self.width, self.height),
            fill_color=bg,
            border_color=border,
            border_width=theme_manager.current_theme.line_width,
            radius=radius,
        )
        # antd RangePicker 聚焦下划条：2px primary，0.3s ease-out 展开
        underline = max(0.0, min(1.0, self._focus_underline.value))
        if underline > 0.0:
            context.draw_rectangle(
                Rect(0.0, self.height - 2.0, self.width * underline, 2.0),
                fill_color=t.primary,
                border_color=None,
                border_width=0,
                radius=1.0,
            )
        font = Font(size=picker.effective_font_size, weight=theme_manager.current_theme.font_weight_normal)
        left_x, right_x, left_w, right_w = self._text_areas()
        left_color = t.text if picker._start_date is not None else t.text_placeholder
        right_color = t.text if picker._end_date is not None else t.text_placeholder
        if not picker.enabled:
            left_color = right_color = t.text_disabled
        _, text_h = context.measure_text("A", font)
        y = (self.height - text_h) / 2
        if self._left_text:
            context.draw_text(self._left_text, Rect(left_x, y, left_w, text_h), font, left_color)
        if self._right_text:
            context.draw_text(self._right_text, Rect(right_x, y, right_w, text_h), font, right_color)
        sep = "~"
        sep_w = self._measure(sep, font)
        sep_width = float(self._metrics()["sep_width"])
        sep_x = left_x + left_w + (sep_width - sep_w) / 2
        context.draw_text(sep, Rect(sep_x, y, sep_w, text_h), font, t.text_tertiary)

        self._icon.color = t.text_quaternary
        self._icon.paint(context)

        if self.clear_visible():
            x, cy, size = self.clear_rect()
            if picker._clear_hovered:
                context.draw_rectangle(
                    Rect(x - 2, cy - 2, size + 4, size + 4),
                    fill_color=t.fill_tertiary,
                    radius=int(size // 2 + 2),
                )
            cx, cyc = x + size / 2, cy + size / 2
            half = size / 2 - 3
            context.draw_line(cx - half, cyc - half, cx + half, cyc + half, t.text_tertiary, 1.5)
            context.draw_line(cx + half, cyc - half, cx - half, cyc + half, t.text_tertiary, 1.5)

    def on_unmount(self):
        self._focus_underline.dispose()
        super().on_unmount()


class RangePicker(ThemeListenerMixin):
    """日期区间选择器。

    用法::

        RangePicker(
            value=("2024-06-01", "2024-06-15"),
            disabled_date=lambda d: d.weekday() >= 5,
            presets=[{"label": "最近 7 天", "value": ("2024-06-08", "2024-06-15")}],
            on_change=lambda start, end: print(start, end),
        )
    """

    GAP = 4
    PANEL_MARGIN = 4
    _metrics_component = "DatePicker"

    def __init__(
        self,
        value: Optional[Union[Tuple[Any, Any], List[Any]]] = None,
        placeholder: Tuple[str, str] = ("开始日期", "结束日期"),
        format: str = "YYYY-MM-DD",
        on_change: Optional[Callable[[str, str], None]] = None,
        on_clear: Optional[Callable[[], None]] = None,
        disabled_date: Optional[Callable[[dt_date], bool]] = None,
        presets: Optional[Sequence[dict]] = None,
        allow_clear: bool = True,
        disabled: bool = False,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        height: Optional[int] = None,
        font_size: Optional[int] = None,
        status: Optional[Union[ValidateStatus, str]] = None,
        **kwargs,
    ):
        super().__init__(**kwargs)

        self._size = ComponentSize.MEDIUM
        self._font_size: Optional[int] = None
        self._format = "YYYY-MM-DD"
        self._strftime = "%Y-%m-%d"
        self._placeholder = (str(placeholder[0]), str(placeholder[1]))
        self._on_change = on_change
        self._on_clear = on_clear
        self._disabled_date = disabled_date
        self._presets = self._normalize_presets(presets)
        self._allow_clear = bool(allow_clear)
        self._status: Optional[ValidateStatus] = None
        self._start_date: Optional[dt_date] = None
        self._end_date: Optional[dt_date] = None
        self._panel_visible = False
        self._panel: Optional[Component] = None
        self._overlay: Optional[_RangeOverlay] = None
        self._calendars: List[Calendar] = []
        self._hover_range: Optional[Tuple[dt_date, dt_date]] = None
        self._view_left: Tuple[int, int] = (dt_date.today().year, dt_date.today().month)
        self._view_right: Tuple[int, int] = self._next_month(*self._view_left)
        self._hovered = False
        self._clear_hovered = False

        self._trigger = _RangeTrigger(self)
        self.add_child(self._trigger)

        self.font_size = font_size
        self.size = self.convert_enum(size, ComponentSize)
        self.preferred_height = height
        self._disabled = False
        self.disabled = disabled
        self.format = format
        self.status = self.convert_enum(status, ValidateStatus) if status is not None else None
        if value is not None:
            initial_value: Any = tuple(value) if isinstance(value, list) else value
            self.value = initial_value

        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.KEY_DOWN, self._handle_key_down)
        self.on(EventType.FOCUS_OUT, lambda e: self._hide_panel())
        # 焦点变化：只重绘焦点环（绘制期属性，不触发布局；P1-7）
        self.on(EventType.FOCUS_IN, self._on_focus_repaint)
        self.on(EventType.FOCUS_OUT, self._on_focus_repaint)

    # ==================== 尺寸 / 样式 ====================

    @property
    def effective_height(self) -> int:
        if self.preferred_height is not None:
            return int(self.preferred_height)
        return picker_metrics(self._size, component=self._metrics_component)["height"]

    @property
    def effective_font_size(self) -> int:
        if self._font_size is not None:
            return int(self._font_size)
        return picker_metrics(self._size, component=self._metrics_component)["font_size"]

    @property
    def effective_padding_x(self) -> int:
        return picker_metrics(self._size, component=self._metrics_component)["padding_x"]

    @property
    def effective_picker_metrics(self) -> Dict[str, int]:
        """触发器 / 面板共用的 picker metrics（layout / render 时读取，不缓存）。"""
        return picker_metrics(self._size, component=self._metrics_component)

    @property
    def font_size(self) -> Optional[int]:
        return self._font_size

    @font_size.setter
    def font_size(self, value: Optional[int]):
        if self._font_size == value:
            return
        self._font_size = value
        self.request_layout()

    @property
    def disabled(self) -> bool:
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        value = bool(value)
        if self._disabled == value:
            return
        self._disabled = value
        self.request_repaint()

    @property
    def status(self) -> Optional[ValidateStatus]:
        return self._status

    @status.setter
    def status(self, value: Optional[Union[ValidateStatus, str]]):
        converted = self.convert_enum(value, ValidateStatus) if value is not None else None
        if self._status == converted:
            return
        self._status = converted
        self.request_repaint()

    @property
    def allow_clear(self) -> bool:
        return self._allow_clear

    @allow_clear.setter
    def allow_clear(self, value: bool):
        value = bool(value)
        if self._allow_clear == value:
            return
        self._allow_clear = value
        self.request_layout()

    @property
    def panel_visible(self) -> bool:
        return self._panel_visible

    @property
    def on_change(self) -> Optional[Callable[[str, str], None]]:
        return self._on_change

    @on_change.setter
    def on_change(self, value: Optional[Callable[[str, str], None]]):
        self._on_change = value

    @property
    def on_clear(self) -> Optional[Callable[[], None]]:
        """清空回调（无参；可运行时替换 / 置 None）。"""
        return self._on_clear

    @on_clear.setter
    def on_clear(self, value: Optional[Callable[[], None]]):
        self._on_clear = value

    @property
    def size(self) -> ComponentSize:
        return self._size

    @size.setter
    def size(self, value: Union[ComponentSize, str]):
        converted = self.convert_enum(value, ComponentSize)
        if self._size == converted:
            return
        self._size = converted
        # 高度 / 字号档位参与布局与触发器几何
        self.request_layout()

    @property
    def format(self) -> str:
        return self._format

    @format.setter
    def format(self, value: str):
        if self._format == value:
            return
        self._format = value
        self._strftime = format_to_strftime(value)
        self.request_layout()
        self.request_repaint()

    @property
    def placeholder(self) -> Tuple[str, str]:
        return self._placeholder

    @placeholder.setter
    def placeholder(self, value: Tuple[str, str]):
        normalized = (str(value[0]), str(value[1]))
        if normalized == self._placeholder:
            return
        self._placeholder = normalized
        self.request_layout()

    @property
    def presets(self) -> List[dict]:
        return list(self._presets)

    @presets.setter
    def presets(self, value: Optional[Sequence[dict]]):
        self._presets = self._normalize_presets(value)

    @property
    def disabled_date(self) -> Optional[Callable[[dt_date], bool]]:
        return self._disabled_date

    @disabled_date.setter
    def disabled_date(self, value: Optional[Callable[[dt_date], bool]]):
        if self._disabled_date == value:
            return
        self._disabled_date = value
        for calendar in self._calendars:
            calendar.disabled_date = value

    # ==================== 值 ====================

    @property
    def start_date(self) -> Optional[dt_date]:
        return self._start_date

    @property
    def end_date(self) -> Optional[dt_date]:
        return self._end_date

    @property
    def value(self) -> Tuple[str, str]:
        return (self._format_date(self._start_date), self._format_date(self._end_date))

    @value.setter
    def value(self, val: Optional[Union[Tuple[Any, Any], List[Any], str]]):
        if val is None or val == "":
            start_raw = end_raw = None
        elif isinstance(val, str):
            parts = val.split("~")
            start_raw = parts[0].strip() if parts else None
            end_raw = parts[1].strip() if len(parts) > 1 else None
        elif isinstance(val, (tuple, list)) and len(val) == 2:
            start_raw, end_raw = val[0], val[1]
        else:
            raise ValueError("RangePicker value 必须是 (start, end) 或 'start ~ end' 字符串")
        self._start_date = self._parse(start_raw)
        self._end_date = self._parse(end_raw)
        if self._start_date is not None and self._end_date is not None and self._start_date > self._end_date:
            self._start_date, self._end_date = self._end_date, self._start_date
        self._sync_views_from_value()
        self.request_layout()
        if self._panel_visible:
            self._sync_calendars()

    def has_value(self) -> bool:
        return self._start_date is not None or self._end_date is not None

    def _parse(self, raw: Any) -> Optional[dt_date]:
        if raw is None:
            return None
        if isinstance(raw, datetime):
            return raw.date()
        if isinstance(raw, dt_date):
            return raw
        text = str(raw).strip()
        if not text:
            return None
        parsed = parse_with_format(text, self._format)
        if parsed is None:
            return None
        return parsed.date()

    def _format_date(self, value: Optional[dt_date]) -> str:
        return "" if value is None else value.strftime(self._strftime)

    def _start_text(self) -> str:
        return self._format_date(self._start_date) or self._placeholder[0]

    def _end_text(self) -> str:
        return self._format_date(self._end_date) or self._placeholder[1]

    def _emit_change(self) -> None:
        if self._on_change is not None:
            self._on_change(self._start_text() if self._start_date else "", self._end_text() if self._end_date else "")

    @staticmethod
    def _next_month(year: int, month: int) -> Tuple[int, int]:
        return (year + 1, 1) if month == 12 else (year, month + 1)

    def _sync_views_from_value(self, *, anchor: str = "start") -> None:
        """按 antd 规则重算双月视图：两面板永远相邻。

        - ``anchor="start"``：左面板取开始日期所在月；
        - ``anchor="end"``：结束日期能落在开始月 / 次月时仍以开始月为左面板，
          否则左面板取结束日期的前一月（让右面板显示结束月）。
        """
        start, end = self._start_date, self._end_date
        if anchor == "end" and end is not None and start is not None:
            start_key = (start.year, start.month)
            if (end.year, end.month) in (start_key, self._next_month(*start_key)):
                base = start
            elif end.month == 1:
                base = dt_date(end.year - 1, 12, 1)
            else:
                base = dt_date(end.year, end.month - 1, 1)
        else:
            base = start or end or dt_date.today()
        self._view_left = (base.year, base.month)
        self._view_right = self._next_month(base.year, base.month)

    def set_range(self, start: Optional[dt_date], end: Optional[dt_date], *, emit: bool = True) -> None:
        """程序化设置区间（emit=True 时触发 on_change）。"""
        if start is not None and end is not None and start > end:
            start, end = end, start
        if (start, end) == (self._start_date, self._end_date):
            return
        self._start_date, self._end_date = start, end
        self._sync_views_from_value()
        self.request_layout()
        if self._panel_visible:
            self._sync_calendars()
        if emit:
            self._emit_change()

    def clear(self) -> None:
        """清空区间（触发 on_change("", "") 与 on_clear）。"""
        if not self.has_value():
            return
        self._start_date = None
        self._end_date = None
        self.request_layout()
        self.request_repaint()
        if self._panel_visible:
            self._sync_calendars()
        self._emit_change()
        if self._on_clear is not None:
            self._on_clear()

    # ==================== 触发器交互 ====================

    def _clear_rect(self) -> Tuple[float, float, float]:
        return self._trigger.clear_rect()

    def _hit_clear(self, lx: float, ly: float) -> bool:
        """清空按钮命中：视觉 14 以中心外扩到 ≥24×24（视觉 / 布局不变）。

        审计 F-PK-03：视觉清空件 14（large 18）不足最小命中 24；绘制仍用
        ``_RangeTrigger.clear_rect``，命中经 :func:`expand_hit_rect` 外扩。
        ``clear_visible`` 已包含 ``enabled`` 闸门（disabled 时 hover / 清空
        均不响应，F-PK-12 邻近项）；浮点比较不做 ``int()`` 截断。
        """
        if not self._trigger.clear_visible():
            return False
        x, y, size = self._clear_rect()
        return contains_hit(expand_hit_rect(x, y, size, size), lx, ly)

    def _handle_mouse_enter(self, event):
        self._hovered = True
        self.set_cursor(CursorType.HAND if self.enabled else CursorType.NO)
        self.request_repaint()

    def _handle_mouse_leave(self, event):
        self._hovered = False
        self._clear_hovered = False
        self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    def _handle_mouse_move(self, event):
        hovered = self._hit_clear(event.local_x, event.local_y)
        if hovered != self._clear_hovered:
            self._clear_hovered = hovered
            self.request_repaint()

    def _handle_mouse_down(self, event):
        if not self.enabled or not hasattr(event, "mouse") or not event.mouse:
            return
        # 浮层内容沿 logical_parent 冒泡回本组件：只有落在触发器矩形内才算触发器点击
        if not (0 <= event.local_x < self.width and 0 <= event.local_y < self.effective_height):
            return
        if self._hit_clear(event.local_x, event.local_y):
            self.clear()
            self._hide_panel()
            event.stop_propagation()
            return
        # antd：点击输入框始终保持面板打开（关闭走外点 / Esc / 选完区间）
        self.request_focus()
        self._open_panel()
        self.request_repaint()

    def _handle_key_down(self, event):
        if not self.enabled:
            return
        if not hasattr(event, "key") or not event.key:
            return
        key_name = event.key.key_name
        if key_name in ("Escape", "Esc"):
            if self._panel_visible:
                self._hide_panel()
                event.stop_propagation()
            return
        # 面板已打开时不重复打开（Tab / 方向键留给面板内部控件）
        if self._panel_visible:
            return
        if key_name in ("Enter", "Return", "Space", " ", "ArrowDown", "ArrowUp"):
            self._open_panel()
            event.stop_propagation()

    # ==================== 面板 ====================

    def _ensure_overlay(self) -> _RangeOverlay:
        if self._overlay is None:
            self._overlay = _RangeOverlay(self)
        return self._overlay

    def _build_panel(self) -> Component:
        t = theme_manager.current_theme
        self._calendars = []
        self._hover_range = None
        left = Calendar(
            year=self._view_left[0],
            month=self._view_left[1],
            on_change=self._on_calendar_pick,
            on_hover=self._on_calendar_hover,
            disabled_date=self._disabled_date,
            view_mode_switch=False,
        )
        right = Calendar(
            year=self._view_right[0],
            month=self._view_right[1],
            on_change=self._on_calendar_pick,
            on_hover=self._on_calendar_hover,
            disabled_date=self._disabled_date,
            view_mode_switch=False,
        )
        self._calendars = [left, right]
        picker_metrics_ = self.effective_picker_metrics
        panel_children: List[Component] = []
        if self._presets:
            preset_buttons: List[Component] = []
            for preset in self._presets:
                preset_buttons.append(
                    Button(
                        text=preset["label"],
                        variant="text",
                        size="small",
                        on_click=lambda e, _preset=preset: self._apply_preset(_preset),
                        on_hover_enter=lambda e, _preset=preset: self._preview_preset(_preset),
                        on_hover_leave=lambda e: self._set_hover_range(None),
                    )
                )
            panel_children.append(
                Container(
                    width=picker_metrics_["preset_width"],
                    child=Column(
                        children=preset_buttons,
                        spacing=picker_metrics_["preset_gap"],
                        main_axis_size=MainAxisSize.MIN,
                        cross_axis_align=CrossAxisAlignment.STRETCH,
                    ),
                )
            )
        panel_children.extend([left, right])
        panel = Container(
            child=Row(
                children=panel_children,
                spacing=picker_metrics_["panel_gap"],
                main_axis_size=MainAxisSize.MIN,
                cross_axis_align=CrossAxisAlignment.START,
            ),
            padding=picker_metrics_["panel_padding"],
            color=t.bg_elevated,
            border_color=t.border_secondary,
            border_width=theme_manager.current_theme.line_width,
            border_radius=t.border_radius_lg,
            alignment="top_left",
        )
        self._sync_calendars()
        return panel

    def _sync_calendars(self) -> None:
        if len(self._calendars) < 2:
            return
        left, right = self._calendars
        left.set_view(self._view_left[0], self._view_left[1], notify=False)
        right.set_view(self._view_right[0], self._view_right[1], notify=False)
        for calendar in self._calendars:
            calendar.set_range(self._start_date, self._end_date)

    def _open_panel(self):
        if self._disabled or self._panel_visible:
            return
        # antd：每次打开按当前值重算双月视图（两面板相邻）
        self._sync_views_from_value()
        self._panel_visible = True
        overlay = self._ensure_overlay()
        self._panel = self._build_panel()
        overlay.set_panel(self._panel)
        overlay.open_panel()
        root = self.get_root_window()
        if root is not None:
            root.focus_manager.request_focus(self)
        self.request_repaint()

    def _hide_panel(self):
        if not self._panel_visible:
            return
        self._panel_visible = False
        self._clear_hover_preview()
        if self._overlay is not None:
            self._overlay.close()
        self.request_repaint()

    def _on_calendar_hover(self, day: Optional[dt_date]) -> None:
        """悬停预览：已选开始日期且待选结束日期时，预览 [start, hovered] 区间。"""
        if self._start_date is None or self._end_date is not None or day is None:
            self._set_hover_range(None)
            return
        start = self._start_date
        self._set_hover_range((min(start, day), max(start, day)))

    def _set_hover_range(self, hover: Optional[Tuple[dt_date, dt_date]]) -> None:
        if hover == self._hover_range:
            return
        self._hover_range = hover
        for calendar in self._calendars:
            calendar.set_hover_range(*(hover or (None, None)))

    def _clear_hover_preview(self) -> None:
        self._set_hover_range(None)

    def _preview_preset(self, preset: dict) -> None:
        if self._panel_visible and len(self._calendars) == 2:
            self._set_hover_range((preset["start"], preset["end"]))

    def _on_calendar_pick(self, day: dt_date):
        if self._start_date is None or (self._start_date is not None and self._end_date is not None):
            self._start_date = day
            self._end_date = None
            self._view_left = (day.year, day.month)
            self._view_right = self._next_month(day.year, day.month)
            self._clear_hover_preview()
            self._sync_calendars()
            self.request_layout()
            self.request_repaint()
            return
        start = self._start_date
        if day < start:
            self._start_date, self._end_date = day, start
        else:
            self._end_date = day
        # antd：结束日期落定后把右面板对齐到结束月（能落在开始月/次月时保持开始月为左面板）
        self._sync_views_from_value(anchor="end")
        self.request_layout()
        self._sync_calendars()
        self.request_repaint()
        self._emit_change()
        self._hide_panel()

    def _apply_preset(self, preset: dict) -> None:
        start, end = preset["start"], preset["end"]
        self._start_date, self._end_date = start, end
        self._sync_views_from_value(anchor="end")
        if self._panel_visible:
            left, right = self._calendars
            left.set_view(self._view_left[0], self._view_left[1], notify=False)
            right.set_view(self._view_right[0], self._view_right[1], notify=False)
            self._sync_calendars()
        self.request_layout()
        self.request_repaint()
        self._emit_change()
        self._hide_panel()

    def _normalize_presets(self, presets: Optional[Sequence[dict]]) -> List[dict]:
        normalized: List[dict] = []
        for preset in presets or []:
            if not isinstance(preset, dict) or "label" not in preset or "value" not in preset:
                raise ValueError("presets 每项必须是 {'label': str, 'value': (start, end)}")
            raw = preset["value"]
            if isinstance(raw, dict):
                raw = (raw.get("start"), raw.get("end"))
            if not isinstance(raw, (tuple, list)) or len(raw) != 2:
                raise ValueError("presets.value 必须是 (start, end)")
            start = self._coerce_preset_date(raw[0])
            end = self._coerce_preset_date(raw[1])
            if start is None or end is None:
                raise ValueError("presets.value 的 start/end 必须可解析为日期")
            if start > end:
                start, end = end, start
            normalized.append({"label": str(preset["label"]), "start": start, "end": end})
        return normalized

    def _coerce_preset_date(self, raw: Any) -> Optional[dt_date]:
        if isinstance(raw, datetime):
            return raw.date()
        if isinstance(raw, dt_date):
            return raw
        if isinstance(raw, str):
            parsed = parse_with_format(raw, self._format)
            return parsed.date() if parsed is not None else None
        return None

    # ==================== 主题 / 布局 / 命中 ====================

    def on_mount(self):
        super().on_mount()
        window = self.get_root_window()
        if window is not None:
            window.focus_manager.register(self)

    def _on_theme_changed(self, theme_name: str):
        if self._panel_visible and self._overlay is not None:
            self._panel = self._build_panel()
            self._overlay.set_panel(self._panel)
        self.request_layout()
        self.request_repaint()

    def on_unmount(self):
        if self._overlay is not None:
            self._overlay.dispose_panel()
            self._overlay = None
        self._panel_visible = False
        window = self.get_root_window()
        if window is not None:
            window.focus_manager.unregister(self)
        super().on_unmount()

    def get_preferred_size(self) -> Tuple[float, float]:
        return (280.0, float(self.effective_height))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))
        self._trigger.layout(BoxConstraints.tight(self.width, self.effective_height))
        self._trigger.set_bounds_internal(0, 0, self.width, self.effective_height)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        self._trigger.paint(context)
        # focus-visible：统一焦点环（1px 语义色边框 + 2px 10% 外环，绘制期属性）。
        # 触发器之后绘制；颜色保留 error / warning 语义（P1-7）。
        if self._focus_visible():
            t = theme_manager.current_theme
            paint_focus_ring(
                context,
                Rect(0, 0, self.width, self.effective_height),
                radius=float(self.effective_picker_metrics["border_radius"]),
                color=self._focus_ring_color(),
                border_width=t.line_width,
            )

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环在布局矩形外绘制，保守外扩（视觉外扩不扩大命中，AGENTS §18）。"""
        return focus_ring_bounds(self.width, self.height)

    # ==================== 焦点（FocusManager / focus-visible） ====================

    def _on_focus_repaint(self, event) -> None:
        """焦点变化：只重绘（焦点环是绘制期属性，不触发布局）。"""
        self.request_repaint()

    def _focus_visible(self) -> bool:
        """聚焦且 focus-visible 时返回 True；无 FocusManager 时安全返回 False。"""
        window = self.get_root_window()
        manager = getattr(window, "focus_manager", None) if window is not None else None
        if manager is None:
            return False
        return bool(manager.has_focus(self) and manager.is_focus_visible())

    def _focus_ring_color(self) -> Color:
        """焦点环颜色：error / warning 保留语义色，其余用 primary。"""
        t = theme_manager.current_theme
        if self._status == ValidateStatus.ERROR:
            return t.error
        if self._status == ValidateStatus.WARNING:
            return t.warning
        return t.primary

    def find_component_at(self, x: float, y: float):
        if not self.visible or not self.contains_point(x, y):
            return None
        return self

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        abs_x, abs_y = self.get_absolute_position()
        return abs_x <= window_mouse_x < abs_x + self.width and abs_y <= window_mouse_y < abs_y + self.effective_height
