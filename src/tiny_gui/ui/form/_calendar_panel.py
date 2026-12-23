"""
日历面板（DatePicker / RangePicker / 公开 Calendar 共享）

antd 对齐要点：
- 面板 276 宽（7×36 内容 + 左右 12 内边距），header 40、星期行 30、日期行 30
- 单元格 24×24、4px 圆角方块（选中/今天/hover 同形）
- 14px 字号、周一开头、相邻月日期可见可选
- header 年/月按钮可点：date → month → year 视图切换
"""

from datetime import date, timedelta
from typing import Callable, Dict, List, Optional, Tuple

from ...core.events import Event, EventType
from ...core.logger import logger
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._metrics import date_panel_metrics, resolve_component_tokens
from ..core import BoxConstraints, Component
from ..display import Text
from ..display.icon import Icon
from ..display.icons import DoubleLeft, DoubleRight, Left, Right
from ..layouts import Container, Row
from ._trigger import ThemeListenerMixin

_WEEKDAY_LABELS = ["一", "二", "三", "四", "五", "六", "日"]
_VIEW_MODES = ("date", "month", "year")


class Calendar(ThemeListenerMixin):
    """月历面板：date / month / year 三视图、日期选中、今天标记、区间高亮。"""

    VISIBLE_WEEKS = 6

    def __init__(
        self,
        value: Optional[date] = None,
        *,
        year: Optional[int] = None,
        month: Optional[int] = None,
        on_change: Optional[Callable[[date], None]] = None,
        min_date: Optional[date] = None,
        max_date: Optional[date] = None,
        disabled_date: Optional[Callable[[date], bool]] = None,
        today: Optional[date] = None,
        on_panel_change: Optional[Callable[[date, str], None]] = None,
        on_hover: Optional[Callable[[Optional[date]], None]] = None,
        view_mode_switch: bool = True,
        key=None,
    ):
        """初始化月历面板。

        Args:
            value: 选中日期（None 表示未选）
            year: 初始显示年份（None 从 value / today 推导）
            month: 初始显示月份（None 从 value / today 推导）
            on_change: 选中日期回调 ``fn(date)``
            min_date: 可选最小日期
            max_date: 可选最大日期
            disabled_date: 单日禁用谓词 ``fn(date) -> bool``
            today: “今天”基准（测试可注入）
            on_panel_change: 面板视图变化回调 ``(date, view_mode)``
            on_hover: 悬停日期回调 ``fn(date | None)``
            view_mode_switch: 是否允许点击标题切换年/月视图
            key: 组件标识键
        """
        if min_date is not None and max_date is not None and min_date > max_date:
            raise ValueError("min_date must be <= max_date")
        super().__init__(key=key)
        # 面板几何：构造时读一次，主题切换时重新读并写回子组件（不冻结快照）
        self._read_metrics()

        t = theme_manager.current_theme
        self._font_size = t.font_size_base

        base = value or today or date.today()
        self._view_year = base.year if year is None else year
        self._view_month = base.month if month is None else month
        self._view_mode = "date"
        self._year_start = self._view_year - self._view_year % 10
        self._selected = value
        self._on_change = on_change
        self._on_panel_change = on_panel_change
        self._on_hover = on_hover
        self._min_date = min_date
        self._max_date = max_date
        self._disabled_date = disabled_date
        self._range_start: Optional[date] = None
        self._range_end: Optional[date] = None
        self._hover_range: Optional[Tuple[date, date]] = None
        self._today = today if today is not None else date.today()
        self._view_mode_switch = bool(view_mode_switch)
        self._hovered: Optional[date] = None
        self._hovered_month: Optional[int] = None
        self._hovered_year: Optional[int] = None
        self._cell_dates: List[date] = []
        self._cell_index: Dict[date, int] = {}
        self._year_cells: List[int] = []

        self._title_year_button, self._title_year_label = self._make_title_button(
            "", self._open_year_view
        )
        self._title_month_button, self._title_month_label = self._make_title_button(
            "", self._open_month_view
        )
        self._title_date = Row(
            children=[self._title_year_button, self._title_month_button],
            spacing=self._title_gap,
            padding=0,
            main_axis_size="min",
        )
        self._title_month, self._title_month_label_single = self._make_title_button(
            "", self._open_year_view
        )
        self._title_year = Text(text="", font_size=self._font_size, color=t.text, selectable=False)
        for title in (self._title_date, self._title_month, self._title_year):
            self.add_child(title)

        nav_color = t.text_secondary
        self._nav_super_prev, self._nav_super_prev_icon = self._make_nav_button(
            DoubleLeft, self._super_prev, nav_color
        )
        self._nav_prev, self._nav_prev_icon = self._make_nav_button(Left, self._prev_month, nav_color)
        self._nav_next, self._nav_next_icon = self._make_nav_button(Right, self._next_month, nav_color)
        self._nav_super_next, self._nav_super_next_icon = self._make_nav_button(
            DoubleRight, self._super_next, nav_color
        )
        for button in (self._nav_super_prev, self._nav_prev, self._nav_next, self._nav_super_next):
            self.add_child(button)

        self._header_line = Container(height=1, color=t.border_secondary)
        self.add_child(self._header_line)

        self._weekday_labels: List[Text] = []
        for label in _WEEKDAY_LABELS:
            text = Text(
                text=label,
                font_size=self._font_size,
                color=t.text,
                selectable=False,
            )
            self._weekday_labels.append(text)
            self.add_child(text)

        self._cells: List[Container] = []
        self._cell_texts: List[Text] = []
        for index in range(self.VISIBLE_WEEKS * 7):
            cell_text = Text(text="", font_size=self._font_size, selectable=False)
            cell = Container(
                child=cell_text,
                width=self._cell_size,
                height=self._cell_size,
                alignment="center",
                border_radius=self._cell_radius,
            )
            cell.on(EventType.MOUSE_DOWN, self._make_cell_handler(index, self._handle_cell_click))
            cell.on(EventType.MOUSE_ENTER, self._make_cell_handler(index, self._handle_cell_enter))
            cell.on(EventType.MOUSE_LEAVE, self._make_cell_handler(index, self._handle_cell_leave))
            self._cells.append(cell)
            self._cell_texts.append(cell_text)
            self.add_child(cell)

        self._month_cells: List[Container] = []
        self._month_texts: List[Text] = []
        self._year_cells_ui: List[Container] = []
        self._year_texts: List[Text] = []
        for index in range(12):
            month_text = Text(text="", font_size=self._font_size, selectable=False)
            month_cell = Container(
                child=month_text,
                width=self._mode_cell_w,
                height=self._mode_cell_h,
                alignment="center",
                border_radius=self._cell_radius,
            )
            month_cell.on(EventType.MOUSE_DOWN, self._make_month_handler(index, self._handle_month_click))
            month_cell.on(EventType.MOUSE_ENTER, self._make_month_handler(index, self._handle_month_enter))
            month_cell.on(EventType.MOUSE_LEAVE, self._handle_mode_leave)
            self._month_cells.append(month_cell)
            self._month_texts.append(month_text)
            self.add_child(month_cell)

            year_text = Text(text="", font_size=self._font_size, selectable=False)
            year_cell = Container(
                child=year_text,
                width=self._mode_cell_w,
                height=self._mode_cell_h,
                alignment="center",
                border_radius=self._cell_radius,
            )
            year_cell.on(EventType.MOUSE_DOWN, self._make_year_handler(index, self._handle_year_click))
            year_cell.on(EventType.MOUSE_ENTER, self._make_year_handler(index, self._handle_year_enter))
            year_cell.on(EventType.MOUSE_LEAVE, self._handle_mode_leave)
            self._year_cells_ui.append(year_cell)
            self._year_texts.append(year_text)
            self.add_child(year_cell)

        self._sync_visibility()
        self._refresh()

    # ==================== 度量同步（构造 / 主题切换） ====================

    def _read_metrics(self) -> None:
        """读取面板几何（构造与主题切换共用；禁止构造后冻结主题值）。"""
        metrics = date_panel_metrics()
        self._width = metrics["width"]
        self._pad_x = metrics["pad_x"]
        self._pad_y = metrics["pad_y"]
        self._header_h = metrics["header_height"]
        self._header_pad = metrics["header_pad"]
        self._weekday_h = metrics["weekday_height"]
        self._cell_w = metrics["cell_width"]
        self._cell_h = metrics["cell_height"]
        self._cell_size = metrics["cell_size"]
        self._cell_radius = metrics["cell_radius"]
        self._mode_cell_h = metrics["mode_cell_height"]
        self._nav_size = metrics["nav_size"]
        self._nav_icon_size = metrics["nav_icon_size"]
        self._title_gap = metrics["title_gap"]
        self._title_padding_x = metrics["title_padding_x"]
        self._mode_cell_w = (self._width - 2 * self._pad_x) // 3

    def _sync_geometry(self) -> None:
        """把最新度量写回已创建的子组件（主题 / compact / 组件覆盖切换后生效）。"""
        self._title_date.spacing = self._title_gap
        for button in (self._title_year_button, self._title_month_button, self._title_month):
            button.padding = (self._title_padding_x, 0, self._title_padding_x, 0)
        for cell in self._cells:
            cell.preferred_width = float(self._cell_size)
            cell.preferred_height = float(self._cell_size)
            cell.border_radius = self._cell_radius
        for cell in (*self._month_cells, *self._year_cells_ui):
            cell.preferred_width = float(self._mode_cell_w)
            cell.preferred_height = float(self._mode_cell_h)
            cell.border_radius = self._cell_radius
        for button in (self._nav_super_prev, self._nav_prev, self._nav_next, self._nav_super_next):
            button.preferred_width = float(self._nav_size)
            button.preferred_height = float(self._nav_size)
        for icon in (
            self._nav_super_prev_icon,
            self._nav_prev_icon,
            self._nav_next_icon,
            self._nav_super_next_icon,
        ):
            icon.size = float(self._nav_icon_size)

    # ==================== 标题 / 导航构建 ====================

    def _make_title_button(self, text: str, handler: Callable[[Event], None]) -> Tuple[Container, Text]:
        t = theme_manager.current_theme
        label = Text(text=text, font_size=self._font_size, color=t.text, selectable=False)
        button = Container(
            child=label,
            height=24,
            padding=(self._title_padding_x, 0, self._title_padding_x, 0),
            alignment="center",
            on_click=handler if self._view_mode_switch else None,
        )
        if self._view_mode_switch:
            button.on(EventType.MOUSE_ENTER, self._make_title_hover_handler(label, True))
            button.on(EventType.MOUSE_LEAVE, self._make_title_hover_handler(label, False))
        return button, label

    def _make_title_hover_handler(self, label: Text, hovered: bool) -> Callable[[Event], None]:
        def handler(event: Event) -> None:
            self._set_title_hover(label, hovered)

        return handler

    @staticmethod
    def _set_title_hover(label: Text, hovered: bool):
        t = theme_manager.current_theme
        label.color = t.primary if hovered else t.text

    def _make_nav_button(
        self,
        icon_factory: Callable[..., Icon],
        handler: Callable[[Event], None],
        color,
    ) -> Tuple[Container, Icon]:
        icon = icon_factory(size=self._nav_icon_size, color=color)
        button = Container(
            width=self._nav_size,
            height=self._nav_size,
            alignment="center",
            child=icon,
            on_click=handler,
        )
        button.on(EventType.MOUSE_ENTER, self._make_nav_hover_handler(icon, True))
        button.on(EventType.MOUSE_LEAVE, self._make_nav_hover_handler(icon, False))
        return button, icon

    def _make_nav_hover_handler(self, icon: Icon, hovered: bool) -> Callable[[Event], None]:
        def handler(event: Event) -> None:
            self._set_nav_hover(icon, hovered)

        return handler

    @staticmethod
    def _set_nav_hover(icon: Icon, hovered: bool):
        t = theme_manager.current_theme
        icon.color = t.primary if hovered else t.text_secondary

    @staticmethod
    def _make_cell_handler(index: int, handler: Callable[[int], None]) -> Callable[[Event], None]:
        def wrapper(event: Event) -> None:
            handler(index)

        return wrapper

    @staticmethod
    def _make_month_handler(index: int, handler: Callable[[int], None]) -> Callable[[Event], None]:
        def wrapper(event: Event) -> None:
            handler(index)

        return wrapper

    @staticmethod
    def _make_year_handler(index: int, handler: Callable[[int], None]) -> Callable[[Event], None]:
        def wrapper(event: Event) -> None:
            handler(index)

        return wrapper

    # ==================== 视图与选中 ====================

    @property
    def on_change(self) -> Optional[Callable[[date], None]]:
        """用户选择日期回调（程序 set_selected/value 静默）。"""
        return self._on_change

    @on_change.setter
    def on_change(self, value: Optional[Callable[[date], None]]):
        self._on_change = value

    @property
    def on_panel_change(self) -> Optional[Callable[[date, str], None]]:
        """面板视图切换回调，载荷为 (当月首日, "date" / "month" / "year")。"""
        return self._on_panel_change

    @on_panel_change.setter
    def on_panel_change(self, value: Optional[Callable[[date, str], None]]):
        self._on_panel_change = value

    @property
    def on_hover(self) -> Optional[Callable[[Optional[date]], None]]:
        """日期悬停回调（进入可点格子传日期，离开传 None）。"""
        return self._on_hover

    @on_hover.setter
    def on_hover(self, value: Optional[Callable[[Optional[date]], None]]):
        self._on_hover = value

    @property
    def view_year(self) -> int:
        return self._view_year

    @property
    def view_month(self) -> int:
        return self._view_month

    @property
    def view_mode(self) -> str:
        """当前面板视图：``date`` / ``month`` / ``year``。"""
        return self._view_mode

    @property
    def selected(self) -> Optional[date]:
        return self._selected

    @property
    def value(self) -> Optional[date]:
        return self._selected

    @value.setter
    def value(self, value: Optional[date]):
        self.set_selected(value)
        if value is not None and (value.year, value.month) != (self._view_year, self._view_month):
            self.set_view(value.year, value.month, notify=False)

    @property
    def min_date(self) -> Optional[date]:
        return self._min_date

    @min_date.setter
    def min_date(self, value: Optional[date]):
        if value == self._min_date:
            return
        self._min_date = value
        self._refresh_cell_styles()

    @property
    def max_date(self) -> Optional[date]:
        return self._max_date

    @max_date.setter
    def max_date(self, value: Optional[date]):
        if value == self._max_date:
            return
        self._max_date = value
        self._refresh_cell_styles()

    @property
    def disabled_date(self) -> Optional[Callable[[date], bool]]:
        """额外禁用日期谓词（RangePicker 的 disabledDate）。"""
        return self._disabled_date

    @disabled_date.setter
    def disabled_date(self, value: Optional[Callable[[date], bool]]):
        if value == self._disabled_date:
            return
        self._disabled_date = value
        self._refresh_cell_styles()

    def set_range(self, start: Optional[date], end: Optional[date]) -> None:
        """设置区间高亮端点（start/end 之间用浅色底，端点用主色）。"""
        if (start, end) == (self._range_start, self._range_end):
            return
        self._range_start = start
        self._range_end = end
        self._refresh_cell_styles()

    def set_hover_range(self, start: Optional[date], end: Optional[date]) -> None:
        """设置悬停预览区间（RangePicker 选结束日期时的浮层预览）。"""
        if start is not None and end is not None and start > end:
            start, end = end, start
        hover = (start, end) if start is not None and end is not None else None
        if hover == self._hover_range:
            return
        self._hover_range = hover
        self._refresh_cell_styles()

    def _in_range(self, cell_date: date) -> bool:
        if self._range_start is None or self._range_end is None:
            return False
        return self._range_start < cell_date < self._range_end

    def _in_hover_range(self, cell_date: date) -> bool:
        if self._hover_range is None:
            return False
        return self._hover_range[0] < cell_date < self._hover_range[1]

    def _is_disabled(self, cell_date: date) -> bool:
        if self._disabled_date is not None:
            try:
                if self._disabled_date(cell_date):
                    return True
            except Exception:
                logger.warning("[Calendar] disabled_date 谓词异常", exc_info=True)
        return (self._min_date is not None and cell_date < self._min_date) or (
            self._max_date is not None and cell_date > self._max_date
        )

    def _is_adjacent(self, cell_date: date) -> bool:
        return (cell_date.year, cell_date.month) != (self._view_year, self._view_month)

    def _refresh_cell_styles(self):
        for index in range(self.VISIBLE_WEEKS * 7):
            self._apply_cell_style(index)
        self._refresh_mode_styles()
        self.request_repaint()

    def set_selected(self, value: Optional[date]):
        if value == self._selected:
            return
        old = self._selected
        self._selected = value
        if old is not None and old in self._cell_index:
            self._apply_cell_style(self._cell_index[old])
        if value is not None and value in self._cell_index:
            self._apply_cell_style(self._cell_index[value])
        self._refresh_mode_styles()
        self.request_repaint()

    def set_view(self, year: int, month: int, *, notify: bool = True):
        date(year, month, 1)
        if (year, month) == (self._view_year, self._view_month):
            return
        self._view_year = year
        self._view_month = month
        self._refresh()
        if notify:
            self._notify_panel("month")
        self.request_layout()
        self.request_repaint()

    def set_view_mode(self, mode: str, *, notify: bool = True):
        """切换 date / month / year 视图（antd header 年月按钮）。"""
        if mode not in _VIEW_MODES:
            raise ValueError(f"Unknown calendar view mode {mode!r}")
        if mode == self._view_mode:
            return
        self._view_mode = mode
        if mode == "year":
            self._year_start = self._view_year - self._view_year % 10
        self._hovered = None
        self._hovered_month = None
        self._hovered_year = None
        self._sync_visibility()
        self._refresh()
        if notify:
            self._notify_panel(mode)
        self.request_layout()
        self.request_repaint()

    def _notify_panel(self, mode: str):
        if self._on_panel_change is not None:
            self._on_panel_change(date(self._view_year, self._view_month, 1), mode)

    def _open_month_view(self, event=None):
        if not self._view_mode_switch:
            return
        self.set_view_mode("month")

    def _open_year_view(self, event=None):
        if not self._view_mode_switch:
            return
        self.set_view_mode("year")

    def _prev_year(self, event=None):
        self.set_view(self._view_year - 1, self._view_month)

    def _next_year(self, event=None):
        self.set_view(self._view_year + 1, self._view_month)

    def _super_prev(self, event=None):
        """双箭头：日期视图上一年，年视图上一个十年（对齐 antd super prev）。"""
        if self._view_mode == "year":
            self._prev_decade()
        else:
            self._prev_year()

    def _super_next(self, event=None):
        if self._view_mode == "year":
            self._next_decade()
        else:
            self._next_year()

    def _prev_month(self, event=None):
        if self._view_mode == "month":
            self._prev_year()
            return
        if self._view_month == 1:
            self.set_view(self._view_year - 1, 12)
        else:
            self.set_view(self._view_year, self._view_month - 1)

    def _next_month(self, event=None):
        if self._view_mode == "month":
            self._next_year()
            return
        if self._view_month == 12:
            self.set_view(self._view_year + 1, 1)
        else:
            self.set_view(self._view_year, self._view_month + 1)

    def _prev_decade(self, event=None):
        self._year_start -= 10
        self._refresh()
        self._notify_panel("year")
        self.request_layout()
        self.request_repaint()

    def _next_decade(self, event=None):
        self._year_start += 10
        self._refresh()
        self._notify_panel("year")
        self.request_layout()
        self.request_repaint()

    # ==================== 单元格刷新 ====================

    def _refresh(self):
        first = date(self._view_year, self._view_month, 1)
        start = first - timedelta(days=first.weekday())
        self._cell_dates = [start + timedelta(days=index) for index in range(self.VISIBLE_WEEKS * 7)]
        self._cell_index = {cell_date: index for index, cell_date in enumerate(self._cell_dates)}
        for index, cell_date in enumerate(self._cell_dates):
            self._cell_texts[index].text = str(cell_date.day)
            self._apply_cell_style(index)

        self._title_year_label.text = f"{self._view_year}年"
        self._title_month_label.text = f"{self._view_month}月"
        self._title_month_label_single.text = f"{self._view_year}年"
        self._title_year.text = f"{self._year_start}-{self._year_start + 9}"

        for index in range(12):
            self._month_texts[index].text = f"{index + 1}月"
            self._year_texts[index].text = str(self._year_start + index)
        self._refresh_mode_styles()
        self.request_repaint()

    def _apply_cell_style(self, index: int):
        t = theme_manager.current_theme
        tokens = resolve_component_tokens("Calendar")
        cell = self._cells[index]
        text = self._cell_texts[index]
        cell_date = self._cell_dates[index] if index < len(self._cell_dates) else None
        cell.bg_color = None
        cell.border_color = None
        cell.border_width = 0
        if cell_date is None:
            text.text = ""
            return
        text.text = str(cell_date.day)
        adjacent = self._is_adjacent(cell_date)
        if self._is_disabled(cell_date):
            disabled_bg = tokens["cell_bg_disabled"]
            if disabled_bg.a > 0:
                cell.bg_color = disabled_bg
            text.color = t.text_disabled
            return
        if adjacent:
            # antd 双月面板：溢出到当前月的相邻月格子不显示选中 / 区间 / 今天背景
            text.color = t.text_disabled
            if self._hovered == cell_date:
                cell.bg_color = tokens["cell_hover_bg"]
            return
        is_today = cell_date == self._today
        if is_today:
            # antd 今天描边始终保留，与选中 / 区间 / 悬停背景叠加
            cell.border_color = t.primary
            cell.border_width = theme_manager.current_theme.line_width
        hover_start, hover_end = self._hover_range or (None, None)
        if cell_date in (self._selected, self._range_start, self._range_end) or (
            hover_start is not None and cell_date in (hover_start, hover_end)
        ):
            cell.bg_color = t.primary
            text.color = t.white
        elif self._in_range(cell_date) or self._in_hover_range(cell_date):
            cell.bg_color = (
                tokens["cell_hover_with_range_bg"]
                if self._in_hover_range(cell_date)
                else tokens["cell_active_with_range_bg"]
            )
            text.color = t.text
        elif self._hovered == cell_date:
            cell.bg_color = tokens["cell_hover_bg"]
            text.color = t.text
        elif is_today:
            text.color = t.primary
        else:
            text.color = t.text

    def _apply_month_style(self, index: int):
        t = theme_manager.current_theme
        cell = self._month_cells[index]
        text = self._month_texts[index]
        if self._view_month == index + 1:
            cell.bg_color = t.primary
            text.color = t.white
        elif self._hovered_month == index:
            cell.bg_color = t.fill_tertiary
            text.color = t.text
        else:
            cell.bg_color = None
            text.color = t.text

    def _apply_year_style(self, index: int):
        t = theme_manager.current_theme
        year = self._year_start + index
        cell = self._year_cells_ui[index]
        text = self._year_texts[index]
        if self._view_year == year:
            cell.bg_color = t.primary
            text.color = t.white
        elif self._hovered_year == index:
            cell.bg_color = t.fill_tertiary
            text.color = t.text
        else:
            cell.bg_color = None
            text.color = t.text

    def _refresh_mode_styles(self):
        for index in range(12):
            self._apply_month_style(index)
            self._apply_year_style(index)

    # ==================== 事件 ====================

    def _handle_cell_click(self, index: int):
        cell_date = self._cell_dates[index]
        if self._is_disabled(cell_date):
            return
        self.set_selected(cell_date)
        if self._is_adjacent(cell_date):
            self.set_view(cell_date.year, cell_date.month, notify=False)
        if self._on_change is not None:
            self._on_change(cell_date)

    def _handle_cell_enter(self, index: int):
        cell_date = self._cell_dates[index]
        if cell_date == self._hovered:
            return
        if self._is_disabled(cell_date):
            self.set_cursor(CursorType.ARROW)
            return
        old = self._hovered
        self._hovered = cell_date
        if old is not None and old in self._cell_index:
            self._apply_cell_style(self._cell_index[old])
        self._apply_cell_style(index)
        self.set_cursor(CursorType.HAND)
        if self._on_hover is not None:
            self._on_hover(cell_date)

    def _handle_cell_leave(self, index: int):
        cell_date = self._cell_dates[index]
        if self._hovered == cell_date:
            self._hovered = None
            self._apply_cell_style(index)
            if self._on_hover is not None and not self._is_disabled(cell_date):
                self._on_hover(None)
        self.set_cursor(CursorType.ARROW)

    def _handle_month_click(self, index: int):
        self._view_month = index + 1
        self.set_view_mode("date", notify=False)
        self._notify_panel("date")

    def _handle_month_enter(self, index: int):
        old = self._hovered_month
        self._hovered_month = index
        if old is not None:
            self._apply_month_style(old)
        self._apply_month_style(index)
        self.set_cursor(CursorType.HAND)

    def _handle_year_click(self, index: int):
        self._view_year = self._year_start + index
        self.set_view_mode("date", notify=False)
        self._notify_panel("date")

    def _handle_year_enter(self, index: int):
        old = self._hovered_year
        self._hovered_year = index
        if old is not None:
            self._apply_year_style(old)
        self._apply_year_style(index)
        self.set_cursor(CursorType.HAND)

    def _handle_mode_leave(self, event=None):
        self._hovered_month = None
        self._hovered_year = None
        self._refresh_mode_styles()
        self.set_cursor(CursorType.ARROW)

    # ==================== 主题 / 布局与渲染 ====================

    def _sync_visibility(self):
        date_mode = self._view_mode == "date"
        month_mode = self._view_mode == "month"
        year_mode = self._view_mode == "year"
        self._title_date.visible = date_mode
        self._title_month.visible = month_mode
        self._title_year.visible = year_mode
        self._nav_super_prev.visible = not month_mode
        self._nav_super_next.visible = not month_mode
        self._nav_prev.visible = not year_mode
        self._nav_next.visible = not year_mode
        for label in self._weekday_labels:
            label.visible = date_mode
        for cell in self._cells:
            cell.visible = date_mode
        for cell in self._month_cells:
            cell.visible = month_mode
        for cell in self._year_cells_ui:
            cell.visible = year_mode

    def _on_theme_changed(self, theme_name: str):
        t = theme_manager.current_theme
        # 几何与字号都重读：主题 / compact / 组件覆盖切换后存活实例不得保留首帧快照
        self._read_metrics()
        self._sync_geometry()
        self._font_size = t.font_size_base
        for label in (self._title_year_label, self._title_month_label, self._title_month_label_single):
            label.font_size = self._font_size
            label.color = t.text
        self._title_year.font_size = self._font_size
        self._title_year.color = t.text
        self._header_line.bg_color = t.border_secondary
        for icon in (
            self._nav_super_prev_icon,
            self._nav_prev_icon,
            self._nav_next_icon,
            self._nav_super_next_icon,
        ):
            icon.color = t.text_secondary
        for label in self._weekday_labels:
            label.font_size = self._font_size
            label.color = t.text
        for text in self._cell_texts:
            text.font_size = self._font_size
        for text in self._month_texts:
            text.font_size = self._font_size
        for text in self._year_texts:
            text.font_size = self._font_size
        self._hovered = None
        self._hovered_month = None
        self._hovered_year = None
        self._refresh_cell_styles()
        self.request_layout()

    def get_preferred_size(self) -> Tuple[float, float]:
        if self._view_mode == "date":
            height = self._header_h + 2 * self._pad_y + self._weekday_h + self.VISIBLE_WEEKS * self._cell_h
        else:
            height = self._header_h + 2 * self._pad_y + 4 * self._mode_cell_h
        return (float(self._width), float(height))

    def _layout_header(self):
        title: Component
        if self._view_mode == "date":
            title = self._title_date
        elif self._view_mode == "month":
            title = self._title_month
        else:
            title = self._title_year
        title_w, title_h = title.layout(BoxConstraints.loose(float(self._width), float(self._header_h)))
        title.set_bounds_internal(
            (self._width - title_w) / 2,
            (self._header_h - title_h) / 2,
            title_w,
            title_h,
        )

        nav_y = (self._header_h - self._nav_size) / 2
        nav_gap = date_panel_metrics()["nav_gap"]
        if self._view_mode == "date":
            left = float(self._header_pad)
            for button in (self._nav_super_prev, self._nav_prev):
                button.layout(BoxConstraints.tight(float(self._nav_size), float(self._nav_size)))
                button.set_bounds_internal(left, nav_y, float(self._nav_size), float(self._nav_size))
                left += self._nav_size + nav_gap
            right = self._width - self._header_pad - self._nav_size
            for button in (self._nav_super_next, self._nav_next):
                button.layout(BoxConstraints.tight(float(self._nav_size), float(self._nav_size)))
                button.set_bounds_internal(right, nav_y, float(self._nav_size), float(self._nav_size))
                right -= self._nav_size + nav_gap
        else:
            left_button, right_button = (
                (self._nav_prev, self._nav_next) if self._view_mode == "month" else (self._nav_super_prev, self._nav_super_next)
            )
            left_button.layout(BoxConstraints.tight(float(self._nav_size), float(self._nav_size)))
            left_button.set_bounds_internal(
                float(self._header_pad), nav_y, float(self._nav_size), float(self._nav_size)
            )
            right_button.layout(BoxConstraints.tight(float(self._nav_size), float(self._nav_size)))
            right_button.set_bounds_internal(
                self._width - self._header_pad - self._nav_size,
                nav_y,
                float(self._nav_size),
                float(self._nav_size),
            )

    def _layout_date_grid(self):
        weekday_y = self._header_h + self._pad_y
        for col, label in enumerate(self._weekday_labels):
            label_w, label_h = label.layout(BoxConstraints.loose(float(self._cell_w), float(self._weekday_h)))
            label.set_bounds_internal(
                self._pad_x + col * self._cell_w + (self._cell_w - label_w) / 2,
                weekday_y + (self._weekday_h - label_h) / 2,
                label_w,
                label_h,
            )

        grid_y = weekday_y + self._weekday_h
        for index, cell in enumerate(self._cells):
            cell_w, cell_h = cell.layout(BoxConstraints.tight(float(self._cell_size), float(self._cell_size)))
            cell_x = self._pad_x + (index % 7) * self._cell_w + (self._cell_w - self._cell_size) / 2
            cell_y = grid_y + (index // 7) * self._cell_h + (self._cell_h - self._cell_size) / 2
            cell.set_bounds_internal(cell_x, cell_y, cell_w, cell_h)

    def _layout_mode_grid(self, cells: List[Container]):
        grid_y = self._header_h + self._pad_y
        for index, cell in enumerate(cells):
            cell_w, cell_h = cell.layout(
                BoxConstraints.tight(float(self._mode_cell_w), float(self._mode_cell_h))
            )
            cell_x = self._pad_x + (index % 3) * self._mode_cell_w
            cell_y = grid_y + (index // 3) * self._mode_cell_h
            cell.set_bounds_internal(cell_x, cell_y, cell_w, cell_h)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))
        self._layout_header()
        self._header_line.layout(BoxConstraints.tight(float(self._width), 1.0))
        self._header_line.set_bounds_internal(
            0, float(self._header_h - 1), float(self._width), 1.0
        )
        if self._view_mode == "date":
            self._layout_date_grid()
        elif self._view_mode == "month":
            self._layout_mode_grid(self._month_cells)
        else:
            self._layout_mode_grid(self._year_cells_ui)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        for child in self._children:
            if child.visible:
                child.paint(context)


__all__ = ["Calendar"]
