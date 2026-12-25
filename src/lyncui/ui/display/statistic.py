"""Statistic 统计数值 + StatisticCountdown 倒计时。

对齐 AntD ``Statistic`` / ``Statistic.Countdown``：数值格式化（precision /
千分位 / 自定义分隔符 / formatter）、标题与前后缀、loading 骨架占位；
倒计时按 ``timer_manager`` 每秒更新，归零停止并回调一次（不占用动画帧循环）。
"""

import re
import time
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Callable, List, Optional, Tuple, Union

from ...core import Color
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._color import ColorLike, coerce_color
from .._metrics import statistic_metrics
from ..core import BoxConstraints, Component
from .text import Text

_TOKEN_PATTERN = re.compile(r"SSS|HH|H|mm|m|ss|s|D")
_NUMERIC_STRIP = re.compile(r"[^\d.\-]")


# ==================== 格式化 ====================


def _group_digits(int_part: str, separator: str) -> str:
    if not separator:
        return int_part
    chunks: List[str] = []
    while len(int_part) > 3:
        chunks.insert(0, int_part[-3:])
        int_part = int_part[:-3]
    chunks.insert(0, int_part)
    return separator.join(chunks)


def format_statistic_value(
    value: Any,
    precision: Optional[int] = 0,
    group_separator: str = ",",
    decimal_separator: str = ".",
) -> str:
    """格式化统计数值（AntD 行为：字符串值先剥离非数字字符）。"""
    try:
        if isinstance(value, str):
            cleaned = _NUMERIC_STRIP.sub("", value)
            if cleaned in ("", "-", ".", "-."):
                return value
            number = Decimal(cleaned)
        elif isinstance(value, bool):
            return str(value)
        else:
            number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return str(value)

    if not number.is_finite():
        return str(value)
    if precision is not None:
        quantum = Decimal(1).scaleb(-precision)
        number = number.quantize(quantum, rounding=ROUND_HALF_UP)
        fraction_digits = precision
    else:
        exponent = number.as_tuple()[2]
        assert isinstance(exponent, int)
        fraction_digits = -exponent if exponent < 0 else 0

    negative = number < 0
    text = format(abs(number), "f")
    if "." in text:
        int_part, frac_part = text.split(".", 1)
    else:
        int_part, frac_part = text, ""
    if precision is None:
        frac_part = frac_part[:fraction_digits]
    int_part = _group_digits(int_part, group_separator)
    result = int_part
    if frac_part:
        result = result + decimal_separator + frac_part
    return ("-" + result) if negative else result


def format_countdown(remaining_seconds: float, fmt: str = "HH:mm:ss") -> str:
    """按 AntD 模板格式化剩余时间：``D`` / ``H`` / ``HH`` / ``m`` / ``mm`` / ``s`` / ``ss`` / ``SSS``。"""
    total_ms = int(max(0.0, remaining_seconds) * 1000)
    days = total_ms // 86_400_000
    hours = (total_ms // 3_600_000) % 24
    minutes = (total_ms // 60_000) % 60
    seconds = (total_ms // 1_000) % 60
    millis = total_ms % 1_000

    values = {
        "SSS": f"{millis:03d}",
        "HH": f"{hours:02d}",
        "H": str(hours),
        "mm": f"{minutes:02d}",
        "m": str(minutes),
        "ss": f"{seconds:02d}",
        "s": str(seconds),
        "D": str(days),
    }
    return _TOKEN_PATTERN.sub(lambda match: values[match.group(0)], fmt)


def _coerce_value_color(value: Optional[ColorLike]) -> Optional[Color]:
    return coerce_color(value)


def _normalize_deadline(deadline: Union[float, int, datetime]) -> float:
    if isinstance(deadline, datetime):
        return deadline.timestamp()
    if isinstance(deadline, bool) or not isinstance(deadline, (int, float)):
        raise ValueError(f"StatisticCountdown.deadline 必须是 float 或 datetime，收到 {deadline!r}")
    return float(deadline)


# ==================== Statistic ====================


class Statistic(Component):
    """统计数值展示。

    用法::

        Statistic(title="总销售额", value=126560, prefix="¥", precision=2)
        Statistic(title="完成率", value="89.5%")          # 字符串剥离非数字后格式化
        Statistic(title="加载中", value=0, loading=True)
    """

    def __init__(
        self,
        title: Union[str, Component] = "",
        value: Union[int, float, str] = 0,
        precision: Optional[int] = 0,
        prefix: Optional[Union[str, Component]] = None,
        suffix: Optional[Union[str, Component]] = None,
        formatter: Optional[Callable[[Any], str]] = None,
        group_separator: str = ",",
        decimal_separator: str = ".",
        value_color: Optional[ColorLike] = None,
        value_font_size: Optional[float] = None,
        loading: bool = False,
        **kwargs,
    ):
        """
        Args:
            title: 标题（字符串或组件）
            value: 数值（int / float / str）
            precision: 小数位（None 保留原精度）
            prefix: 前缀（字符串或组件）
            suffix: 后缀（字符串或组件）
            formatter: 完全自定义数值文本
            group_separator: 千分位分隔符（空串关闭分组）
            decimal_separator: 小数点字符
            value_color: 值颜色覆盖（None 用主题 text）
            value_font_size: 值字号覆盖（None 用 metrics）
            loading: 使用 Skeleton 占位（保留占位高度）
        """
        super().__init__(**kwargs)

        if precision is not None and (
            isinstance(precision, bool) or not isinstance(precision, int) or precision < 0
        ):
            raise ValueError(f"Statistic.precision 必须是 >= 0 的整数或 None，收到 {precision!r}")

        self._title: Union[str, Component] = ""
        self._value: Union[int, float, str] = 0
        self._precision: Optional[int] = 0
        self._formatter: Optional[Callable[[Any], str]] = None
        self._group_separator = ","
        self._decimal_separator = "."
        self._value_color: Optional[Color] = None
        self._value_font_size: Optional[float] = None
        self._loading = False
        self._prefix_value: Optional[Union[str, Component]] = None
        self._suffix_value: Optional[Union[str, Component]] = None

        self._managed: List[Component] = []
        self._title_widget: Optional[Component] = None
        self._value_widget: Optional[Component] = None
        self._prefix_widget: Optional[Component] = None
        self._suffix_widget: Optional[Component] = None
        self._skeleton: Optional[Component] = None

        self.precision = precision
        self.formatter = formatter
        self.group_separator = group_separator
        self.decimal_separator = decimal_separator
        self.value_color = value_color  # type: ignore[assignment]
        self.value_font_size = value_font_size
        self.title = title
        self.prefix = prefix
        self.suffix = suffix
        self.value = value
        self.loading = loading
        # 全默认值时各 setter 的相等守卫会跳过重建；此处保证初始子组件就绪
        self._rebuild()

    # ==================== 属性 ====================

    @property
    def title(self) -> Union[str, Component]:
        return self._title

    @title.setter
    def title(self, value: Union[str, Component]):
        if self._title is value or self._title == value:
            return
        self._title = value
        self._rebuild()

    @property
    def value(self) -> Union[int, float, str]:
        return self._value

    @value.setter
    def value(self, new_value: Union[int, float, str]):
        if self._value == new_value and type(self._value) is type(new_value):
            return
        self._value = new_value
        self._refresh_value_text()
        self.request_layout()

    @property
    def precision(self) -> Optional[int]:
        return self._precision

    @precision.setter
    def precision(self, new_precision: Optional[int]):
        if new_precision is not None and (
            isinstance(new_precision, bool)
            or not isinstance(new_precision, int)
            or new_precision < 0
        ):
            raise ValueError(f"Statistic.precision 必须是 >= 0 的整数或 None，收到 {new_precision!r}")
        if self._precision == new_precision:
            return
        self._precision = new_precision
        self._refresh_value_text()
        self.request_layout()

    @property
    def formatter(self) -> Optional[Callable[[Any], str]]:
        return self._formatter

    @formatter.setter
    def formatter(self, value: Optional[Callable[[Any], str]]):
        self._formatter = value
        self._refresh_value_text()
        self.request_layout()

    @property
    def group_separator(self) -> str:
        return self._group_separator

    @group_separator.setter
    def group_separator(self, value: str):
        value = str(value)
        if self._group_separator == value:
            return
        self._group_separator = value
        self._refresh_value_text()
        self.request_layout()

    @property
    def decimal_separator(self) -> str:
        return self._decimal_separator

    @decimal_separator.setter
    def decimal_separator(self, value: str):
        value = str(value)
        if self._decimal_separator == value:
            return
        self._decimal_separator = value
        self._refresh_value_text()
        self.request_layout()

    @property
    def value_color(self) -> Optional[Color]:
        return self._value_color

    @value_color.setter
    def value_color(self, value: Optional[ColorLike]):
        coerced = _coerce_value_color(value)
        if self._value_color == coerced:
            return
        self._value_color = coerced
        if isinstance(self._value_widget, Text):
            self._value_widget.color = coerced
        self.request_repaint()

    @property
    def value_font_size(self) -> Optional[float]:
        return self._value_font_size

    @value_font_size.setter
    def value_font_size(self, value: Optional[float]):
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0
        ):
            raise ValueError(f"Statistic.value_font_size 必须 > 0，收到 {value!r}")
        value = float(value) if value is not None else None
        if self._value_font_size == value:
            return
        self._value_font_size = value
        if isinstance(self._value_widget, Text):
            self._value_widget.font_size = self._effective_value_font_size()
        self._refresh_affix_font_sizes()
        self.request_layout()

    @property
    def prefix(self) -> Optional[Union[str, Component]]:
        return self._prefix_value

    @prefix.setter
    def prefix(self, value: Optional[Union[str, Component]]):
        if self._prefix_value is value or self._prefix_value == value:
            return
        self._prefix_value = value
        self._rebuild()

    @property
    def suffix(self) -> Optional[Union[str, Component]]:
        return self._suffix_value

    @suffix.setter
    def suffix(self, value: Optional[Union[str, Component]]):
        if self._suffix_value is value or self._suffix_value == value:
            return
        self._suffix_value = value
        self._rebuild()

    @property
    def loading(self) -> bool:
        return self._loading

    @loading.setter
    def loading(self, value: bool):
        value = bool(value)
        if self._loading == value:
            return
        self._loading = value
        self._rebuild()

    # ==================== 内部构建 ====================

    def _effective_value_font_size(self) -> int:
        if self._value_font_size is not None:
            return int(round(self._value_font_size))
        return int(statistic_metrics()["value_font_size"])

    def _display_value(self) -> str:
        if self._formatter is not None:
            return str(self._formatter(self._value))
        return format_statistic_value(
            self._value,
            self._precision,
            self._group_separator,
            self._decimal_separator,
        )

    def _refresh_value_text(self) -> None:
        if isinstance(self._value_widget, Text):
            self._value_widget.text = self._display_value()

    def _refresh_affix_font_sizes(self) -> None:
        """自动创建的前后缀跟随数值字号（用户传入的组件保留自身样式）。"""
        size = self._effective_value_font_size()
        for source, widget in (
            (self._prefix_value, self._prefix_widget),
            (self._suffix_value, self._suffix_widget),
        ):
            if widget is not None and not isinstance(source, Component) and isinstance(widget, Text):
                widget.font_size = size

    def _detach_managed(self) -> None:
        for widget in self._managed:
            if widget.parent is self:
                self.remove_child(widget)
        self._managed = []
        self._title_widget = None
        self._value_widget = None
        self._prefix_widget = None
        self._suffix_widget = None
        self._skeleton = None

    def _make_affix(self, value: Union[str, Component]) -> Component:
        if isinstance(value, Component):
            return value
        # AntD 的 content-prefix/-suffix 继承 content 字号与颜色：与数值同尺寸
        return Text(text=str(value), font_size=self._effective_value_font_size())

    def _rebuild(self) -> None:
        self._detach_managed()
        metrics = statistic_metrics()

        if self._loading:
            # display → feedback 的延迟导入：避免 display/__init__ 期间的包循环
            from ..feedback.skeleton import Skeleton

            t = theme_manager.current_theme
            self._skeleton = Skeleton(
                title={"height": t.line_height_sm, "width": 0.25},
                paragraph={
                    "rows": 1,
                    "row_height": t.line_height_xxl,
                    "row_gap": metrics["gap"],
                    # 标题 → 值占位的间距同样用 statistic 自己的 gap，避免沿用
                    # Skeleton 默认 title_gap（controlHeightSM）把占位整体拉高。
                    "title_gap": metrics["gap"],
                    "last_row_width": 0.4,
                },
            )
            self._managed.append(self._skeleton)
            self.add_child(self._skeleton)
            self.request_layout()
            return

        title = self._title
        if isinstance(title, Component):
            self._title_widget = title
        elif title:
            # antd：title color = colorTextDescription（= 三级文本）
            self._title_widget = Text(
                text=str(title), font_size=metrics["title_font_size"], type="tertiary"
            )
        if self._title_widget is not None:
            self._managed.append(self._title_widget)

        if self._prefix_value is not None:
            self._prefix_widget = self._make_affix(self._prefix_value)
            self._managed.append(self._prefix_widget)

        self._value_widget = Text(
            text=self._display_value(),
            font_size=self._effective_value_font_size(),
            color=self._value_color,
        )
        self._managed.append(self._value_widget)

        if self._suffix_value is not None:
            self._suffix_widget = self._make_affix(self._suffix_value)
            self._managed.append(self._suffix_widget)

        for widget in self._managed:
            self.add_child(widget)
        self.request_layout()

    # ==================== 主题 ====================

    def _apply_theme(self) -> None:
        metrics = statistic_metrics()
        if self._skeleton is not None:
            # 骨架屏的尺寸/行距在构造期取自主题（B3-11）：切主题必须重建
            self._rebuild()
            return
        if isinstance(self._title_widget, Text):
            self._title_widget.font_size = metrics["title_font_size"]
        if isinstance(self._value_widget, Text):
            self._value_widget.font_size = self._effective_value_font_size()
            self._value_widget.color = self._value_color
        self._refresh_affix_font_sizes()
        self.request_layout()
        self.request_repaint()

    def _on_theme_changed(self, theme_name: str):
        self._apply_theme()

    def on_mount(self):
        super().on_mount()
        theme_manager.add_listener(self._on_theme_changed)

    def on_unmount(self):
        theme_manager.remove_listener(self._on_theme_changed)
        super().on_unmount()

    # ==================== 布局 ====================

    def get_preferred_size(self) -> Tuple[float, float]:
        metrics = statistic_metrics()
        title_w, title_h = (0.0, 0.0)
        if self._title_widget is not None:
            title_w, title_h = self._title_widget.get_preferred_size()
        row_w = 0.0
        row_h = 0.0
        for widget in (self._prefix_widget, self._value_widget, self._suffix_widget):
            if widget is not None:
                w, h = widget.get_preferred_size()
                row_w += w
                row_h = max(row_h, h)
        gap = float(metrics["gap"])
        count = sum(
            1 for w in (self._prefix_widget, self._value_widget, self._suffix_widget) if w is not None
        )
        row_w += gap * max(0, count - 1)
        height = title_h + (gap if (self._title_widget is not None and row_h > 0) else 0.0) + row_h
        return (max(title_w, row_w), height)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if self._loading and self._skeleton is not None:
            w, h = self._skeleton.layout(constraints)
            self._skeleton.set_bounds_internal(0, 0, w, h)
            self.width, self.height = constraints.constrain(w, h)
            return (self.width, self.height)

        gap = float(statistic_metrics()["gap"])
        avail = constraints.max_width
        y = 0.0
        max_w = 0.0

        if self._title_widget is not None:
            title_w, title_h = self._title_widget.layout(BoxConstraints(0, avail, 0, float("inf")))
            self._title_widget.set_bounds_internal(0, 0, title_w, title_h)
            y = title_h
            max_w = max(max_w, title_w)

        row_widgets = [
            w for w in (self._prefix_widget, self._value_widget, self._suffix_widget) if w is not None
        ]
        if row_widgets:
            if self._title_widget is not None:
                y += gap
            fixed_w = 0.0
            for widget in row_widgets:
                if widget is not self._value_widget:
                    w, _ = widget.layout(BoxConstraints(0, avail, 0, float("inf")))
                    fixed_w += w
            total_gap = gap * max(0, len(row_widgets) - 1)
            value_avail = avail
            if avail != float("inf"):
                value_avail = max(1.0, avail - fixed_w - total_gap)
            row_h = 0.0
            measured = []
            for widget in row_widgets:
                if widget is self._value_widget:
                    w, h = widget.layout(BoxConstraints(0, value_avail, 0, float("inf")))
                else:
                    w, h = widget.width, widget.height
                measured.append((widget, w, h))
                row_h = max(row_h, h)
            x = 0.0
            for widget, w, h in measured:
                widget.set_bounds_internal(x, y + (row_h - h), w, h)
                x += w + gap
            max_w = max(max_w, x - gap)
            y += row_h

        self.width, self.height = constraints.constrain(max_w, y)
        return (self.width, self.height)

    # ==================== 渲染 ====================

    def render(self, context: IGraphicsContext):
        for widget in self._managed:
            widget.paint(context)


__all__ = [
    "Statistic",
    "format_statistic_value",
    "format_countdown",
    "StatisticCountdown",
]


# ==================== StatisticCountdown ====================


class StatisticCountdown(Statistic):
    """倒计时统计值。

    用法::

        StatisticCountdown(title="距离结束", deadline=deadline, format="HH:mm:ss", on_finish=fn)
    """

    def __init__(
        self,
        deadline: Union[float, datetime],
        format: str = "HH:mm:ss",
        on_finish: Optional[Callable[[], None]] = None,
        title: Union[str, Component] = "",
        prefix: Optional[Union[str, Component]] = None,
        suffix: Optional[Union[str, Component]] = None,
        **kwargs,
    ):
        """
        Args:
            deadline: 截止时间（Unix 秒 float 或 datetime）
            format: 模板（D / H / HH / m / mm / s / ss / SSS）
            on_finish: 倒计时结束回调（只触发一次）
            title: 标题
            prefix: 前缀
            suffix: 后缀
        """
        # Statistic.__init__ 的 _rebuild 会调用 _display_value（虚拟钩子），
        # 依赖 deadline/format 字段，故 super 前置初始化（AGENTS §11 唯一例外）
        self._deadline = _normalize_deadline(deadline)
        self._format = str(format)
        self._on_finish = on_finish
        self._remaining = max(0.0, self._deadline - time.time())
        self._finished = self._remaining <= 0
        self._finish_notified = False
        self._interval_id: Optional[int] = None

        super().__init__(title=title, value=0, prefix=prefix, suffix=suffix, **kwargs)

    # ==================== 属性 ====================

    @property
    def deadline(self) -> float:
        return self._deadline

    @deadline.setter
    def deadline(self, value: Union[float, datetime]):
        normalized = _normalize_deadline(value)
        if self._deadline == normalized:
            return
        self._deadline = normalized
        self._restart()

    @property
    def format(self) -> str:
        return self._format

    @format.setter
    def format(self, value: str):
        value = str(value)
        if self._format == value:
            return
        self._format = value
        self._refresh_value_text()
        self.request_layout()

    @property
    def on_finish(self) -> Optional[Callable[[], None]]:
        return self._on_finish

    @on_finish.setter
    def on_finish(self, value: Optional[Callable[[], None]]):
        self._on_finish = value

    @property
    def remaining(self) -> float:
        return self._remaining

    # ==================== 倒计时 ====================

    def _display_value(self) -> str:
        return format_countdown(self._remaining, self._format)

    def _restart(self) -> None:
        self._stop_timer()
        self._remaining = max(0.0, self._deadline - time.time())
        self._finished = self._remaining <= 0
        self._finish_notified = False
        self._refresh_value_text()
        self.request_layout()
        if not self._finished:
            self._start_timer()

    def _start_timer(self) -> None:
        if self._finished:
            return
        window = self.get_root_window()
        timer_manager = getattr(window, "timer_manager", None) if window else None
        if timer_manager is None:
            return
        self._interval_id = timer_manager.set_interval(self._tick, 1000)

    def _stop_timer(self) -> None:
        if self._interval_id is None:
            return
        window = self.get_root_window()
        timer_manager = getattr(window, "timer_manager", None) if window else None
        if timer_manager is not None:
            timer_manager.kill_timer(self._interval_id)
        self._interval_id = None

    def _notify_finish(self) -> None:
        if self._finish_notified:
            return
        self._finish_notified = True
        if self._on_finish is not None:
            self._on_finish()

    def _tick(self) -> None:
        self._remaining = max(0.0, self._deadline - time.time())
        self._refresh_value_text()
        self.request_repaint()
        if self._remaining <= 0:
            self._stop_timer()
            self._finished = True
            self._notify_finish()

    def on_mount(self):
        super().on_mount()
        if self._finished:
            self._notify_finish()
            return
        self._start_timer()

    def on_unmount(self):
        self._stop_timer()
        super().on_unmount()
