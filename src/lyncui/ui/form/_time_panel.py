"""
时间列面板（TimePicker / DatePicker(show_time) 共享内部组件）

结构：
TimePanel
└── _TimeColumn (时 / 分 / 秒 / AM-PM 各一列)
    └── ListView (可滚动选项列表)
        ├── Container + Text(选项 0)
        └── ...
"""

from datetime import date as dt_date
from datetime import datetime
from datetime import time as dt_time
from typing import Callable, Dict, List, Optional, Tuple, Union

from ...core.animation import Animation, AnimationController, CurvedAnimation, Curves, Tween
from ...core.events import Event, EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._component_tokens import surface_colors
from .._metrics import time_panel_metrics
from ..core import BoxConstraints, Component
from ..display import Text
from ..enums import ComponentSize, ScrollbarMode
from ..layouts import Container, ListView
from ..motion import animation_manager_of, motion_curve, motion_duration
from ._format import format_to_strftime
from ._trigger import ThemeListenerMixin

_ANCHOR_DATE = dt_date(2000, 1, 1)


class TimeColumnSpec:
    """时间面板列描述：单位、候选值、初始选中值、可选显示标签。"""

    def __init__(
        self,
        unit: str,
        values: List[int],
        selected: int,
        labels: Optional[Dict[int, str]] = None,
    ):
        self.unit = unit
        self.values = values
        self.selected = selected
        self.labels = labels


class _TimeColumn(Container):
    """单列时间选项（时 / 分 / 秒 / AM-PM），点击选中，滚轮滚动。

    antd 对齐：内容区预留 8px 滚动条、单元格左右各 4px 内边距 + 4px 圆角、
    选中项平滑滚动到列顶并在末尾补足空白（viewport - 1 行），非首列左侧 1px 分隔线。

    吸附滚动是条目级布局动画（ADR 0008）：时长 / 曲线在**启动期**由 motion token
    解析（原 0.15s 取最近档 ``theme.duration_fast`` 0.1s；曲线取主题
    ``easing_default``），动效关闭（reduced / off）直接跳终值且不注册帧
    （审计 F-PK-04）。
    """

    #: 吸附滚动时长 token（原 0.15s → 最近档 motionDurationFast = 0.1s）
    _SCROLL_DURATION_TOKEN = "fast"
    #: 吸附滚动曲线 token（主题 easing_default）
    _SCROLL_CURVE_TOKEN = "default"

    def __init__(
        self,
        unit: str,
        values: List[int],
        selected: int,
        on_pick: Callable[[str, int], None],
        on_scroll: Optional[Callable[[], None]],
        item_height: int,
        column_width: int,
        viewport_height: float,
        font_size: int,
        labels: Optional[Dict[int, str]] = None,
        show_separator: bool = False,
    ):
        super().__init__(width=column_width, height=int(viewport_height))

        metrics = time_panel_metrics()
        self._cell_margin = int(metrics["cell_margin"])
        self._scrollbar_width = int(metrics["scrollbar_width"])
        self._cell_radius = int(metrics["cell_radius"])

        # 纯内部状态（行构建依赖这些字段，super 后、构建行之前初始化）
        self._unit = unit
        self._values = list(values)
        self._labels = labels or {}
        self._selected = selected
        self._hovered_value: Optional[int] = None
        self._on_pick = on_pick
        self._on_scroll = on_scroll
        self._item_height = item_height
        self._column_width = column_width
        self._viewport_height = viewport_height
        self._font_size = font_size
        self._show_separator = show_separator
        self._row_width = column_width - self._scrollbar_width
        self._highlight_width = self._row_width - 2 * self._cell_margin
        self._rows: Dict[int, Container] = {}
        self._highlights: Dict[int, Container] = {}
        self._texts: Dict[int, Text] = {}

        # 占位 controller（时长 0）/ 中性曲线：真实时长与曲线在吸附启动期
        # 由 motion token 解析（不在构造器快照主题值）。
        self._scroll_ctrl = AnimationController(duration=0.0)
        self._scroll_curved = CurvedAnimation(self._scroll_ctrl, Curves.linear)
        self._scroll_anim: Optional[Animation] = None
        self._scroll_ctrl.add_listener(self._on_scroll_anim)

        rows: List[Component] = [self._make_row(value) for value in self._values]
        # antd ::after  spacer：末尾补 (viewport - 1 行)，让末尾值也能滚到列顶
        spacer_count = max(0, int(viewport_height // item_height) - 1)
        rows.extend(
            Container(width=self._row_width, height=item_height) for _ in range(spacer_count)
        )
        self._list = ListView(
            children=rows,
            spacing=0,
            padding=0,
            scrollbar_mode=ScrollbarMode.THUMB_ONLY,
        )
        if self._list.scrollbar is not None:
            self._list.scrollbar.thumb_color = theme_manager.current_theme.text_tertiary
        self.add_child(self._list)

        self._list.on(EventType.SCROLL, self._on_list_scroll)
        for value in self._values:
            self._apply_style(value)
        self._ensure_visible()

    @property
    def unit(self) -> str:
        return self._unit

    # ==================== 行构建与样式 ====================

    def _label_for(self, value: int) -> str:
        if value in self._labels:
            return self._labels[value]
        return f"{value:02d}"

    def _make_row(self, value: int) -> Container:
        text = Text(text=self._label_for(value), font_size=self._font_size, selectable=False)
        highlight = Container(
            child=text,
            width=self._highlight_width,
            height=self._item_height,
            alignment="center",
            border_radius=self._cell_radius,
        )
        row = Container(
            child=highlight,
            width=self._row_width,
            height=self._item_height,
            padding=(self._cell_margin, 0, self._cell_margin, 0),
            alignment="top_left",
        )
        row.on(EventType.MOUSE_DOWN, self._make_pick_handler(value))
        row.on(EventType.MOUSE_ENTER, self._make_hover_handler(value))
        row.on(EventType.MOUSE_LEAVE, self._make_leave_handler())
        self._rows[value] = row
        self._highlights[value] = highlight
        self._texts[value] = text
        return row

    def _make_pick_handler(self, value: int) -> Callable[[Event], None]:
        def handler(event: Event) -> None:
            self._pick(value)

        return handler

    def _make_hover_handler(self, value: int) -> Callable[[Event], None]:
        def handler(event: Event) -> None:
            self._set_hovered(value)

        return handler

    def _make_leave_handler(self) -> Callable[[Event], None]:
        def handler(event: Event) -> None:
            self._set_hovered(None)

        return handler

    def _apply_style(self, value: int):
        highlight = self._highlights.get(value)
        text = self._texts.get(value)
        if highlight is None or text is None:
            return
        t = theme_manager.current_theme
        if value == self._selected:
            highlight.bg_color = surface_colors(t).bg
            text.color = t.text
        elif value == self._hovered_value:
            highlight.bg_color = t.fill_tertiary
            text.color = t.text
        else:
            highlight.bg_color = None
            text.color = t.text

    def _set_hovered(self, value: Optional[int]):
        if self._hovered_value == value:
            return
        old = self._hovered_value
        self._hovered_value = value
        if old is not None:
            self._apply_style(old)
        if value is not None:
            self._apply_style(value)
        self.set_cursor(CursorType.HAND if value is not None else CursorType.ARROW)

    # ==================== 选中与滚动 ====================

    def _pick(self, value: int):
        self._on_pick(self._unit, value)

    def set_selected(self, value: int, *, scroll: bool = True, animate: bool = True):
        if value not in self._rows or value == self._selected:
            return
        old = self._selected
        self._selected = value
        self._apply_style(old)
        self._apply_style(value)
        if scroll:
            self._ensure_visible(animate=animate)

    def _ensure_visible(self, *, animate: bool = False):
        """antd 对齐：选中项滚到列顶（末尾空白由 spacer 提供）。

        时长 / 曲线在吸附**启动期**由 motion token 解析；动效关闭（reduced /
        off）或无 animation_manager 时直接跳终值，不注册帧。
        """
        if self._selected not in self._rows:
            return
        index = self._values.index(self._selected)
        target = max(0.0, index * float(self._item_height))
        current = self._list.scroll_offset
        if not animate or abs(target - current) < 0.5:
            self._stop_scroll_animation()
            self._set_list_scroll(target)
            return
        duration = motion_duration(self._SCROLL_DURATION_TOKEN)
        manager = animation_manager_of(self)
        if duration <= 0.0 or manager is None:
            # 动效关闭 / 无动画环境：立即落终值（零动画帧）。
            self._stop_scroll_animation()
            self._set_list_scroll(target)
            return
        self._stop_scroll_animation()
        if self._scroll_anim is not None:
            self._scroll_anim.dispose()
        self._scroll_curved._curve = motion_curve(self._SCROLL_CURVE_TOKEN)
        self._scroll_ctrl.duration = duration
        self._scroll_anim = Tween(current, target).animate(self._scroll_curved)
        self._scroll_ctrl.reset()
        self._scroll_ctrl.forward()
        manager.register(self._scroll_ctrl)

    def _set_list_scroll(self, value: float):
        """写滚动偏移并显式失效（``ListView.scroll_offset`` 是普通属性）。

        ``ScrollView.scroll_offset`` setter 会自行 request_layout/repaint，但
        ``ListView.scroll_offset`` 只是布局读取的数据字段，没有自动失效；
        这里统一补齐（布局由条目级布局根承载，ADR 0008）。
        """
        self._list.scroll_offset = value
        self._list.request_layout()
        self._list.request_repaint()

    def _stop_scroll_animation(self):
        if self._scroll_ctrl.is_animation_active():
            self._scroll_ctrl.stop()

    def _on_scroll_anim(self):
        if self._scroll_anim is None:
            return
        # 动画帧写滚动偏移：ListView 需要显式 request_layout（条目级布局根只重排
        # 选择器条目，不触发整窗布局 / mark_all_layers_dirty）。
        self._set_list_scroll(self._scroll_anim.value)

    def on_unmount(self):
        self._scroll_ctrl.remove_listener(self._on_scroll_anim)
        self._scroll_ctrl.stop()
        window = self.get_root_window()
        am = getattr(window, "animation_manager", None) if window is not None else None
        if am is not None:
            am.unregister(self._scroll_ctrl)
        if self._scroll_anim is not None:
            self._scroll_anim.dispose()
            self._scroll_anim = None
        super().on_unmount()

    def _on_list_scroll(self, event):
        if self._on_scroll is not None:
            self._on_scroll()

    # ==================== 渲染 ====================

    def render(self, context: IGraphicsContext):
        t = theme_manager.current_theme
        if self._show_separator:
            margin = float(self._cell_margin)
            context.draw_line(
                0.5,
                margin,
                0.5,
                max(margin, self.height - margin),
                t.border_secondary,
                1,
            )
        super().render(context)
        self._render_scroll_indicators(context)

    def _render_scroll_indicators(self, context: IGraphicsContext):
        """列顶 / 列底三角指示（antd 原生滚动条按钮的视觉等价物）。"""
        if self._list.max_scroll <= 0:
            return
        color = theme_manager.current_theme.text_quaternary
        cx = self._column_width - self._scrollbar_width / 2
        if self._list.scroll_offset > 0.5:
            self._draw_arrow(context, cx, 6.0, up=True, color=color)
        if self._list.scroll_offset < self._list.max_scroll - 0.5:
            self._draw_arrow(context, cx, self.height - 6.0, up=False, color=color)

    @staticmethod
    def _draw_arrow(context: IGraphicsContext, cx: float, cy: float, *, up: bool, color):
        half_w = 2.5
        half_h = 2.0
        if up:
            points = [
                (cx - half_w, cy + half_h),
                (cx + half_w, cy + half_h),
                (cx, cy - half_h),
            ]
        else:
            points = [
                (cx - half_w, cy - half_h),
                (cx + half_w, cy - half_h),
                (cx, cy + half_h),
            ]
        context.draw_polygon(points, fill_color=color)


class _TimeColumnsPanel(Component):
    """低层多列组合面板（公开 TimePanel 的内部实现）。"""

    def __init__(
        self,
        columns: List[TimeColumnSpec],
        on_pick: Callable[[str, int], None],
        item_height: int,
        column_width: int,
        font_size: int,
        viewport_height: float,
        on_scroll: Optional[Callable[[], None]] = None,
    ):
        super().__init__()
        self._column_width = column_width
        self._viewport_height = viewport_height
        self._columns: List[_TimeColumn] = []
        for index, spec in enumerate(columns):
            column = _TimeColumn(
                unit=spec.unit,
                values=spec.values,
                selected=spec.selected,
                labels=spec.labels,
                on_pick=on_pick,
                on_scroll=on_scroll,
                item_height=item_height,
                column_width=column_width,
                viewport_height=viewport_height,
                font_size=font_size,
                show_separator=index > 0,
            )
            self._columns.append(column)
            self.add_child(column)

    @property
    def columns(self) -> List[_TimeColumn]:
        return self._columns

    def set_selection(
        self, selection: Dict[str, int], *, scroll: bool = True, animate: bool = True
    ):
        for column in self._columns:
            if column.unit in selection:
                column.set_selected(selection[column.unit], scroll=scroll, animate=animate)

    def get_preferred_size(self) -> Tuple[float, float]:
        return (float(len(self._columns) * self._column_width), float(self._viewport_height))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        total_w = float(len(self._columns) * self._column_width)
        self.width = max(constraints.min_width, min(total_w, constraints.max_width))
        self.height = max(constraints.min_height, min(float(self._viewport_height), constraints.max_height))
        x = 0.0
        for column in self._columns:
            column.layout(BoxConstraints.tight(float(self._column_width), self.height))
            column.set_bounds_internal(x, 0, float(self._column_width), self.height)
            x += self._column_width
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        for child in self._children:
            if child.visible:
                child.paint(context)


class TimePanel(ThemeListenerMixin):
    """公开时间列面板：``value`` / ``on_change`` / ``format`` 友好 API。

    用法::

        TimePanel(value=time(13, 45), on_change=lambda t: print(t))
        TimePanel(value=time(13, 45, 30), format="HH:mm:ss")
        TimePanel(value=time(1, 45), format="hh:mm A")  # 12 小时制 + AM/PM
    """

    VISIBLE_ITEMS = 8

    def __init__(
        self,
        value: Optional[dt_time] = None,
        *,
        format: str = "HH:mm:ss",
        show_seconds: Optional[bool] = None,
        on_change: Optional[Callable[[dt_time], None]] = None,
        hour_step: int = 1,
        minute_step: int = 1,
        second_step: int = 1,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        viewport_height: Optional[float] = None,
        item_height: Optional[int] = None,
        column_width: Optional[int] = None,
        font_size: Optional[int] = None,
        on_scroll: Optional[Callable[[], None]] = None,
        key=None,
    ):
        super().__init__(key=key)
        self._format = format
        self._strftime = format_to_strftime(format)
        self._show_seconds = "%S" in self._strftime if show_seconds is None else bool(show_seconds)
        self._use_12h = "%I" in self._strftime
        self._show_period = "%p" in self._strftime
        self._hour_step = max(1, int(hour_step))
        self._minute_step = max(1, int(minute_step))
        self._second_step = max(1, int(second_step))
        self._size = self.convert_enum(size, ComponentSize)
        metrics = time_panel_metrics()
        self._item_height = int(item_height if item_height is not None else metrics["item_height"])
        self._column_width = int(
            column_width if column_width is not None else metrics["column_width"]
        )
        self._font_size = int(font_size if font_size is not None else metrics["font_size"])
        # 显式参数在主题切换时不得被 metrics 默认值覆盖（几何同理，不只字号）
        self._item_height_explicit = item_height is not None
        self._column_width_explicit = column_width is not None
        self._font_size_explicit = font_size is not None
        self._viewport_height_explicit = viewport_height is not None
        self._viewport_height = float(
            viewport_height if viewport_height is not None else metrics["column_height"]
        )
        self._on_scroll = on_scroll
        self._value = value
        self._on_change = on_change
        self._inner = self._make_inner()
        self.add_child(self._inner)

    # ==================== 值 ====================

    @property
    def columns(self) -> List[_TimeColumn]:
        return self._inner.columns

    @property
    def on_change(self) -> Optional[Callable[[dt_time], None]]:
        """用户选择时间回调（程序 value 赋值静默；可运行时替换/置 None）。"""
        return self._on_change

    @on_change.setter
    def on_change(self, value: Optional[Callable[[dt_time], None]]):
        self._on_change = value

    @property
    def on_scroll(self) -> Optional[Callable[[], None]]:
        """列滚动回调（无参；可运行时替换/置 None）。"""
        return self._on_scroll

    @on_scroll.setter
    def on_scroll(self, value: Optional[Callable[[], None]]):
        self._on_scroll = value

    @property
    def format(self) -> str:
        """构造期格式配置（只读查询；变更需重建面板）。"""
        return self._format

    @property
    def value(self) -> Optional[dt_time]:
        return self._value

    @value.setter
    def value(self, value: Optional[dt_time]):
        if value == self._value:
            return
        self._value = value
        self._inner.set_selection(self._selection_for(self._base_time()))
        self.request_repaint()

    def _base_time(self) -> dt_time:
        return self._value or datetime.now().time()

    def _selection_for(self, base_time: dt_time) -> Dict[str, int]:
        base = datetime.combine(_ANCHOR_DATE, base_time)
        selection = {"minute": base.minute}
        if self._use_12h:
            selection["hour"] = base.hour % 12 or 12
        else:
            selection["hour"] = base.hour
        if self._show_seconds:
            selection["second"] = base.second
        if self._show_period:
            selection["period"] = 0 if base.hour < 12 else 1
        return selection

    # ==================== 列构建 / 选择 ====================

    def _build_columns(self, base_time: dt_time) -> List[TimeColumnSpec]:
        base = datetime.combine(_ANCHOR_DATE, base_time)
        columns: List[TimeColumnSpec] = []
        if self._use_12h:
            columns.append(
                TimeColumnSpec("hour", list(range(1, 13, self._hour_step)), base.hour % 12 or 12)
            )
        else:
            columns.append(TimeColumnSpec("hour", list(range(0, 24, self._hour_step)), base.hour))
        columns.append(TimeColumnSpec("minute", list(range(0, 60, self._minute_step)), base.minute))
        if self._show_seconds:
            columns.append(TimeColumnSpec("second", list(range(0, 60, self._second_step)), base.second))
        if self._show_period:
            columns.append(
                TimeColumnSpec("period", [0, 1], 0 if base.hour < 12 else 1, labels={0: "AM", 1: "PM"})
            )
        return columns

    def _make_inner(self) -> _TimeColumnsPanel:
        return _TimeColumnsPanel(
            columns=self._build_columns(self._base_time()),
            on_pick=self._handle_pick,
            item_height=self._item_height,
            column_width=self._column_width,
            font_size=self._font_size,
            viewport_height=self._viewport_height,
            on_scroll=self._on_scroll,
        )

    def _handle_pick(self, unit: str, picked: int):
        base = datetime.combine(_ANCHOR_DATE, self._base_time())
        if unit == "hour":
            if self._use_12h:
                period = 1 if base.hour >= 12 else 0
                hour = (picked % 12) + (12 if period else 0)
            else:
                hour = picked
            updated = base.replace(hour=hour)
        elif unit == "minute":
            updated = base.replace(minute=picked)
        elif unit == "second":
            updated = base.replace(second=picked)
        elif unit == "period":
            hour12 = base.hour % 12
            updated = base.replace(hour=hour12 + (12 if picked == 1 else 0))
        else:
            return
        self._value = updated.time()
        # antd：点选后该列平滑滚动，使新选中值停在列顶
        self._inner.set_selection(self._selection_for(self._value))
        if self._on_change is not None:
            self._on_change(self._value)

    # ==================== 主题 / 布局 / 渲染 ====================

    def _on_theme_changed(self, theme_name: str):
        # 几何 / 字号都按 metrics 重读（显式构造参数优先）；随后重建内部列，
        # 避免存活实例沿用构造期快照（主题 / compact / 组件覆盖切换后不生效）。
        metrics = time_panel_metrics()
        if not self._item_height_explicit:
            self._item_height = int(metrics["item_height"])
        if not self._column_width_explicit:
            self._column_width = int(metrics["column_width"])
        if not self._viewport_height_explicit:
            self._viewport_height = float(metrics["column_height"])
        if not self._font_size_explicit:
            self._font_size = int(metrics["font_size"])
        old_inner = self._inner
        self._inner = self._make_inner()
        if old_inner in self._children:
            self.replace_child(old_inner, self._inner)
        else:
            self.add_child(self._inner)
        self.request_layout()
        self.request_repaint()

    def get_preferred_size(self) -> Tuple[float, float]:
        return self._inner.get_preferred_size()

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        width, height = self._inner.layout(constraints)
        self.width, self.height = width, height
        self._inner.set_bounds_internal(0, 0, width, height)
        return (width, height)

    def render(self, context: IGraphicsContext):
        self._inner.paint(context)


__all__ = ["TimePanel"]
