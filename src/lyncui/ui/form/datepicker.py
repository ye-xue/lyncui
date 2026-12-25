"""
DatePicker 日期选择器组件

- 触发器 + 浮层月历面板（antd 对齐：date / month / year 视图）
- ``show_time=True`` 时并入原 DateTimePicker 能力：左侧月历 + 右侧时间列 + footer
- format 决定显示与解析格式（默认 "YYYY-MM-DD"；show_time 时 "YYYY-MM-DD HH:mm:ss"）
- 默认选中日期即提交；show_time 默认需点“确定”（antd needConfirm）
"""

from datetime import date as dt_date
from datetime import datetime, timedelta
from datetime import time as dt_time
from typing import Callable, Optional, Tuple, Union, cast

from ...core import Rect
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._focus_ring import FOCUS_RING_SPREAD, paint_focus_ring
from .._metrics import date_panel_metrics
from ..core import BoxConstraints, Component
from ..display.icon import Icon
from ..display.icons import Calendar as CalendarIcon
from ..enums import ComponentSize
from ..layouts import Container
from ._calendar_panel import Calendar
from ._picker_panel import PickerFooter, PickerPanel
from ._time_panel import TimePanel
from .timepicker import _TimePickerBase

_DEFAULT_DATE_FORMAT = "YYYY-MM-DD"
_DEFAULT_DATETIME_FORMAT = "YYYY-MM-DD HH:mm:ss"


class _KeyboardCalendar(Calendar):
    """带键盘焦点游标的月历（DatePicker 面板专用）。

    ``Calendar`` 属于公共月历面板（``_calendar_panel.py``，RangePicker / Calendar 共用）：
    本批次只允许改 Picker 基类与 DatePicker，故键盘游标（↑↓←→ 移动的焦点格）与
    焦点环绘制由本子类承载，不改变公共面板行为；焦点环复用 ``ui/_focus_ring.py``
    的统一规格（2px 10% primary 扩散环 + 1px primary 边框，绘制期属性、不参与布局）。

    游标语义（对齐 antd DatePicker 键盘导航）：
    - date 视图：←→ 前后一天，↑↓ 前后一周；跨月自动切换显示月份；
    - month / year 视图：←→ 前后一项，↑↓ 上下三行（月历 3 列布局）；
    - Enter：date 视图选中焦点日期（走既有 ``_handle_cell_click`` 点击路径），
      月 / 年视图切换回日期视图（由激活回调返回 ``"view"`` 由 DatePicker 决定保留面板）。
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # 键盘游标（纯内部状态）：日期视图 = 焦点日期；月/年视图 = 模式格索引
        self._kbd_focus_date: Optional[dt_date] = None
        self._kbd_mode_index = 0
        self.sync_keyboard_focus()

    # ==================== 游标状态 ====================

    @property
    def keyboard_focus_date(self) -> Optional[dt_date]:
        """date 视图的键盘焦点日期（月 / 年视图返回 None）。"""
        return self._kbd_focus_date if self._view_mode == "date" else None

    @property
    def keyboard_focus_index(self) -> int:
        """月 / 年视图的键盘焦点格索引（date 视图返回 -1）。"""
        return -1 if self._view_mode == "date" else self._kbd_mode_index

    def sync_keyboard_focus(self, target: Optional[dt_date] = None) -> None:
        """把键盘游标收敛到当前视图内（选中值 → 指定目标 → 今天 → 当月 1 日）。"""
        if self._view_mode == "date":
            focus: Optional[dt_date] = None
            for candidate in (target, self._selected, dt_date.today()):
                if candidate is not None and candidate in self._cell_index:
                    focus = candidate
                    break
            self._kbd_focus_date = focus or dt_date(self._view_year, self._view_month, 1)
        elif self._view_mode == "month":
            self._kbd_mode_index = max(0, min(11, self._view_month - 1))
        else:
            self._kbd_mode_index = max(0, min(11, self._view_year - self._year_start))
        self.request_repaint()

    # ==================== 导航 / 激活 ====================

    def navigate_keyboard(self, key: str) -> bool:
        """方向键移动键盘焦点（跨月切视图）；返回是否消费。"""
        if self._view_mode == "date":
            base = self._kbd_focus_date or self._selected or dt_date.today()
            if key == "ArrowLeft":
                target = base - timedelta(days=1)
            elif key == "ArrowRight":
                target = base + timedelta(days=1)
            elif key == "ArrowUp":
                target = base - timedelta(days=7)
            else:
                target = base + timedelta(days=7)
            if (target.year, target.month) != (self._view_year, self._view_month):
                self.set_view(target.year, target.month)
            self._kbd_focus_date = target
            self.request_repaint()
            return True
        step = -1 if key in ("ArrowLeft", "ArrowUp") else 1
        # 月 / 年视图是 3 列网格：上下移动 3 项
        self._kbd_mode_index = max(0, min(11, self._kbd_mode_index + step * (3 if key in ("ArrowUp", "ArrowDown") else 1)))
        self.request_repaint()
        return True

    def activate_keyboard(self) -> str:
        """Enter 激活当前键盘焦点。

        Returns:
            ``"date"``：选中了日期（调用方决定提交 / 关闭）；
            ``"view"``：月 / 年视图切换回日期视图（面板保持打开）；
            ``""``：不可激活。
        """
        if self._view_mode == "date":
            target = self._kbd_focus_date
            if target is None:
                return ""
            index = self._cell_index.get(target)
            if index is None:
                return ""
            # 复用单元格点击路径：set_selected + 相邻月切视图 + on_change
            self._handle_cell_click(index)
            return "date"
        index = max(0, min(11, self._kbd_mode_index))
        if self._view_mode == "month":
            self._handle_month_click(index)
        else:
            self._handle_year_click(index)
        return "view"

    # ==================== 视图切换后收敛游标 ====================

    def set_view(self, year: int, month: int, *, notify: bool = True):
        super().set_view(year, month, notify=notify)
        self.sync_keyboard_focus()

    def set_view_mode(self, mode: str, *, notify: bool = True):
        super().set_view_mode(mode, notify=notify)
        self.sync_keyboard_focus()

    # ==================== 焦点环绘制 ====================

    def _keyboard_cell(self) -> Optional[Container]:
        """当前键盘焦点对应的可绘制单元格（布局后读取 bounds）。"""
        if self._view_mode == "date":
            focus = self._kbd_focus_date
            if focus is None:
                return None
            index = self._cell_index.get(focus)
            return self._cells[index] if index is not None else None
        index = max(0, min(11, self._kbd_mode_index))
        if self._view_mode == "month":
            return self._month_cells[index]
        return self._year_cells_ui[index]

    def paint_keyboard_focus_ring(self, context: IGraphicsContext) -> None:
        """绘制键盘焦点环（绘制期属性；未布局 / 不可见时零绘制）。

        环画在格子内缘（内缩 spread）：日期网格相邻单元格紧贴，外扩会压到
        相邻日期 / 面板边缘；内缩后外侧描边落在格子最外 2px。
        """
        cell = self._keyboard_cell()
        if cell is None or cell.width <= 0 or cell.height <= 0:
            return
        spread = float(FOCUS_RING_SPREAD)
        if cell.width <= spread * 2.0 or cell.height <= spread * 2.0:
            return
        paint_focus_ring(
            context,
            Rect(
                cell.offset_x + spread,
                cell.offset_y + spread,
                cell.width - spread * 2.0,
                cell.height - spread * 2.0,
            ),
            float(self._cell_radius),
            border_width=theme_manager.current_theme.line_width,
        )

    def render(self, context: IGraphicsContext):
        super().render(context)
        self.paint_keyboard_focus_ring(context)


class _DateTimeBody(Component):
    """show_time 面板主体：月历 + 1px 分隔线 + 时间列（month/year 视图隐藏时间列）。"""

    def __init__(self, calendar: Calendar, time_panel: TimePanel):
        super().__init__()
        self._calendar = calendar
        self._time_panel = time_panel
        t = theme_manager.current_theme
        self._divider = Container(width=1, color=t.border_secondary)
        self.add_child(calendar)
        self.add_child(self._divider)
        self.add_child(time_panel)

    def _shows_time(self) -> bool:
        return self._calendar.view_mode == "date"

    def _sync_time_visibility(self):
        show = self._shows_time()
        self._time_panel.visible = show
        self._divider.visible = show

    def get_preferred_size(self) -> Tuple[float, float]:
        cal_w, cal_h = self._calendar.get_preferred_size()
        if self._shows_time():
            w, h = self._time_panel.get_preferred_size()
            return (cal_w + 1 + w, cal_h)
        return (cal_w, cal_h)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        self._sync_time_visibility()
        cal_w, cal_h = self._calendar.layout(
            BoxConstraints.loose(constraints.max_width, constraints.max_height)
        )
        self._calendar.set_bounds_internal(0, 0, cal_w, cal_h)
        width = cal_w
        if self._shows_time():
            time_w, time_h = self._time_panel.get_preferred_size()
            self._time_panel.layout(BoxConstraints.tight(time_w, time_h))
            header_h = date_panel_metrics()["header_height"]
            x = cal_w + 1
            self._divider.layout(BoxConstraints.tight(1.0, max(0.0, cal_h - header_h)))
            self._divider.set_bounds_internal(x - 1, header_h, 1.0, max(0.0, cal_h - header_h))
            self._time_panel.set_bounds_internal(x, header_h, time_w, time_h)
            width = x + time_w
        self.width, self.height = constraints.constrain(width, cal_h)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        for child in self._children:
            if child.visible:
                child.paint(context)


class DatePicker(_TimePickerBase):
    """日期选择器组件。

    特性：
    - 月历面板（date / month / year 视图、选中高亮、今天标记、hover 反馈）
    - ``show_time=True`` 时并入时间列与“此刻 / 确定”footer（antd showTime）
    - format 决定显示与解析格式；未指定时按 show_time 选择默认格式
    - size 三档、height / font_size 覆盖、placeholder、disabled
    - show_time=False 时选中日期即时提交并关闭；show_time=True 默认需确认

    用法：
        DatePicker(on_change=lambda d: print(d))
        DatePicker(value="2024-06-15", on_change=lambda d: print(d))
        DatePicker(show_time=True, value="2024-06-15 13:45:30")
    """

    _metrics_component = "DatePicker"

    _selected_date: Optional[dt_date]
    _selected_time: Optional[dt_time]
    _draft_dirty: bool
    _panel_snapshot: object
    _calendar_panel: Optional[Calendar]
    _time_panel: Optional[TimePanel]
    _view_year: int
    _view_month: int

    def __init__(
        self,
        value: str = "",
        placeholder: str = "请选择日期",
        format: Optional[str] = None,
        on_change: Optional[Callable[[str], None]] = None,
        disabled: bool = False,
        read_only: bool = False,
        allow_clear: bool = True,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        height: Optional[int] = None,
        font_size: Optional[int] = None,
        disabled_date: Optional[Callable[[dt_date], bool]] = None,
        show_time: bool = False,
        show_today: bool = True,
        show_now: bool = True,
        need_confirm: Optional[bool] = None,
        hour_step: int = 1,
        minute_step: int = 1,
        second_step: int = 1,
        **kwargs,
    ):
        """
        Args:
            value: 日期（时间）字符串，空字符串表示未选择
            placeholder: 占位提示文本
            format: 显示格式（antd 风格 token）；None 时 show_time 决定默认值
            on_change: 值变化回调，参数为格式化后的字符串
            disabled: 是否禁用
            read_only: 触发器只读（禁止键入；仍可通过面板选择）
            allow_clear: 有值时 hover / 面板展开显示清空按钮（默认 True）
            size: 组件尺寸（ComponentSize 或 small/default/large）
            height: 触发器高度（None 使用 size 档位默认值）
            font_size: 字体大小（None 使用 size 档位默认值）
            disabled_date: 禁用日期谓词 ``fn(date) -> bool``（None 不禁用）
            show_time: 是否显示时间列与时间输入（antd showTime）
            show_today: 无时间面板 footer 是否显示“今天”（antd showToday）
            show_now: 时间面板 footer 是否显示“此刻”
            need_confirm: 是否需点“确定”；None 时 show_time=True 默认需确认
            hour_step / minute_step / second_step: 时间列步长
        """
        # 例外：_selected_date/_selected_time/_view_year/_view_month/_show_time 在 super() 期间由基类
        # _build_trigger → _state_value / _format_state 与 value setter → _set_parsed 读写，必须前置初始化
        today = dt_date.today()
        self._selected_date = None
        self._selected_time = None
        self._draft_dirty = False
        self._panel_snapshot = None
        self._view_year = today.year
        self._view_month = today.month
        self._show_time = bool(show_time)
        self._show_today = bool(show_today)
        self._init_done = False
        self._format_explicit = format is not None
        self._need_confirm_explicit = need_confirm is not None

        effective_need_confirm = bool(show_time) if need_confirm is None else bool(need_confirm)
        effective_format = format if format is not None else (
            _DEFAULT_DATETIME_FORMAT if show_time else _DEFAULT_DATE_FORMAT
        )

        super().__init__(
            value=value,
            placeholder=placeholder,
            format=effective_format,
            on_change=on_change,
            disabled=disabled,
            read_only=read_only,
            allow_clear=allow_clear,
            size=size,
            height=height,
            font_size=font_size,
            hour_step=hour_step,
            minute_step=minute_step,
            second_step=second_step,
            need_confirm=effective_need_confirm,
            show_now=show_now,
            **kwargs,
        )

        self._calendar_panel = None
        self._time_panel = None
        self._disabled_date = disabled_date
        self._init_done = True

    # ==================== show_time / format ====================

    @property
    def format(self) -> str:
        return self._format

    @format.setter
    def format(self, value: str):
        if getattr(self, "_init_done", False):
            self._format_explicit = True
        self._apply_format(value)

    @property
    def need_confirm(self) -> bool:
        return self._need_confirm

    @need_confirm.setter
    def need_confirm(self, value: bool):
        if getattr(self, "_init_done", False):
            self._need_confirm_explicit = True
        value = bool(value)
        if self._need_confirm == value:
            return
        self._need_confirm = value
        if self._panel_visible:
            self._rebuild_panel()
        self.request_repaint()

    @property
    def show_time(self) -> bool:
        """是否显示时间列与时间输入（antd showTime）。"""
        return self._show_time

    @show_time.setter
    def show_time(self, value: bool):
        value = bool(value)
        if self._show_time == value:
            return
        self._show_time = value
        if not self._format_explicit:
            self._apply_format(_DEFAULT_DATETIME_FORMAT if value else _DEFAULT_DATE_FORMAT)
        if value and not self._need_confirm_explicit:
            self.need_confirm = True
        self._sync_trigger(force_text=True)
        if self._panel_visible:
            self._rebuild_panel()
        self.request_layout()
        self.request_repaint()

    @property
    def show_today(self) -> bool:
        """无时间面板 footer 是否显示“今天”。"""
        return self._show_today

    @show_today.setter
    def show_today(self, value: bool):
        value = bool(value)
        if self._show_today == value:
            return
        self._show_today = value
        if self._panel_visible:
            self._rebuild_panel()
        self.request_repaint()

    # ==================== 值处理钩子 ====================

    def _state_value(self) -> Optional[Union[dt_date, datetime]]:
        if self._selected_date is None:
            return None
        if self._show_time:
            return datetime.combine(self._selected_date, self._selected_time or dt_time(0))
        return self._selected_date

    def _value_fallbacks(self) -> Tuple[str, ...]:
        if self._show_time:
            return ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d")
        return ("%Y-%m-%d",)

    def _set_parsed(self, parsed: datetime):
        self._selected_date = parsed.date()
        self._selected_time = parsed.time() if self._show_time else None
        self._view_year = parsed.year
        self._view_month = parsed.month
        self._draft_dirty = False

    def _clear_state(self):
        self._selected_date = None
        self._selected_time = None
        self._draft_dirty = False

    def _capture_state(self) -> object:
        return (
            self._selected_date,
            self._selected_time,
            self._view_year,
            self._view_month,
            self._draft_dirty,
        )

    def _restore_state(self, snapshot: object):
        selected_date, selected_time, view_year, view_month, dirty = cast(
            Tuple[Optional[dt_date], Optional[dt_time], int, int, bool], snapshot
        )
        self._selected_date = selected_date
        self._selected_time = selected_time
        self._view_year = view_year
        self._view_month = view_month
        self._draft_dirty = dirty

    def _capture_panel_snapshot(self):
        self._panel_snapshot = (
            self._selected_date,
            self._selected_time,
            self._draft_dirty,
        )

    def _cancel_panel_draft(self):
        if not self.need_confirm or not self._show_time or self._edit_dirty:
            return
        if self._panel_snapshot is None:
            return
        selected_date, selected_time, dirty = cast(
            Tuple[Optional[dt_date], Optional[dt_time], bool], self._panel_snapshot
        )
        self._selected_date = selected_date
        self._selected_time = selected_time
        self._draft_dirty = dirty
        self._panel_snapshot = None
        self._sync_trigger(force_text=True)
        self.request_layout()
        self.request_repaint()

    def _confirm_panel(self):
        if not self.need_confirm or not self._show_time or not self._draft_dirty:
            self._panel_snapshot = None
            self._draft_dirty = False
            return
        snapshot = self._panel_snapshot
        self._draft_dirty = False
        self._panel_snapshot = None
        self._sync_trigger(force_text=True)
        if snapshot is not None:
            previous = self._state_from_snapshot(snapshot)
            if previous != self._state_value():
                self._emit_change()
        self.request_repaint()

    @staticmethod
    def _state_from_snapshot(snapshot: object) -> Optional[datetime]:
        selected_date, selected_time, _dirty = cast(
            Tuple[Optional[dt_date], Optional[dt_time], bool], snapshot
        )
        if selected_date is None:
            return None
        return datetime.combine(selected_date, selected_time or dt_time(0))

    def _sync_panel_state(self):
        """把键入值实时同步到已打开月历与时间列。"""
        panel = self._calendar_panel
        if panel is not None:
            if self._selected_date is not None:
                panel.set_view(self._view_year, self._view_month)
            panel.set_selected(self._selected_date)
        if self._time_panel is not None and self._show_time:
            self._time_panel.value = self._current_time()

    # ==================== 面板钩子 ====================

    def _trigger_width(self) -> float:
        return 240.0

    def _build_trigger_icon(self) -> Icon:
        return CalendarIcon(size=14, color=theme_manager.current_theme.text_quaternary)

    def _current_time(self) -> dt_time:
        return self._selected_time or datetime.now().time()

    def _build_footer(self) -> Optional[PickerFooter]:
        height = date_panel_metrics()["footer_height"]
        if self._show_time:
            now_text = "此刻" if self._show_now else None
            ok_text = "确定" if self.need_confirm else None
            if now_text is None and ok_text is None:
                return None
            return PickerFooter(
                height=height,
                now_text=now_text,
                on_now=self._footer_now if now_text is not None else None,
                ok_text=ok_text,
                on_ok=self._on_footer_ok if ok_text is not None else None,
            )
        if not self._show_today:
            return None
        return PickerFooter(
            height=height,
            today_text="今天",
            on_today=self._footer_today,
        )

    def _build_panel(self) -> Component:
        self._calendar_panel = _KeyboardCalendar(
            value=self._selected_date,
            year=self._view_year,
            month=self._view_month,
            on_change=self._on_date_pick,
            on_panel_change=self._on_panel_change,
            disabled_date=self._disabled_date,
        )
        body: Component = self._calendar_panel
        if self._show_time:
            base = datetime.combine(self._selected_date or dt_date.today(), self._current_time())
            self._time_panel = self._make_time_panel(base, self._on_time_change)
            body = _DateTimeBody(self._calendar_panel, self._time_panel)
        footer = self._build_footer()
        return PickerPanel(body, footer)

    # ==================== 面板键盘导航（F-PK-02） ====================

    def _reset_panel_keyboard(self) -> None:
        super()._reset_panel_keyboard()
        calendar = self._calendar_panel
        if isinstance(calendar, _KeyboardCalendar):
            calendar.sync_keyboard_focus()

    def _panel_keyboard_navigate(self, key: str) -> bool:
        """方向键导航月历网格（show_time 时仍以月历为主面板，时间列留给鼠标/确定）。"""
        calendar = self._calendar_panel
        if isinstance(calendar, _KeyboardCalendar):
            return calendar.navigate_keyboard(key)
        return super()._panel_keyboard_navigate(key)

    def _panel_keyboard_activate(self) -> bool:
        """Enter：选中焦点日期并关闭；月 / 年视图切换回日期视图（面板保持打开）。"""
        calendar = self._calendar_panel
        if not isinstance(calendar, _KeyboardCalendar):
            return super()._panel_keyboard_activate()
        result = calendar.activate_keyboard()
        if result == "date":
            if self._panel_visible:
                # show_time / need_confirm：键盘 Enter 等价 footer“确定”（提交草稿并关闭）
                if self.need_confirm:
                    self._confirm_panel()
                self._hide_panel()
            return True
        return result == "view"

    def _on_panel_closed(self):
        self._calendar_panel = None
        self._time_panel = None
        self._panel_snapshot = None
        self._draft_dirty = False

    def _on_panel_change(self, view_date, mode: str):
        """记忆面板浏览的年月（关闭再打开时保持，与旧版行为一致）。"""
        self._view_year = view_date.year
        self._view_month = view_date.month

    def _on_date_pick(self, day: dt_date):
        if not self._show_time:
            self._selected_date = day
            self._view_year = day.year
            self._view_month = day.month
            # 面板选择覆盖未提交的键入草稿
            self._sync_trigger(force_text=True)
            self._hide_panel()
            self.request_repaint()
            if self._on_change is not None:
                self._on_change(self.value)
            return

        self._selected_date = day
        if self._selected_time is None:
            self._selected_time = datetime.now().time()
        self._view_year = day.year
        self._view_month = day.month
        if self._calendar_panel is not None:
            self._calendar_panel.set_selected(day)
        if self.need_confirm:
            self._draft_dirty = True
            self._sync_trigger(force_text=True)
        else:
            self._draft_dirty = False
            self._sync_trigger(force_text=True)
            self._emit_change()
        self.request_layout()
        self.request_repaint()

    def _on_time_change(self, value: dt_time):
        self._selected_date = self._selected_date or dt_date.today()
        self._selected_time = value
        if self.need_confirm:
            self._draft_dirty = True
            self._sync_trigger(force_text=True)
        else:
            self._draft_dirty = False
            self._sync_trigger(force_text=True)
            self._emit_change()
        self.request_layout()
        self.request_repaint()

    def _footer_now(self, event=None):
        now = datetime.now()
        self._selected_date = now.date()
        self._selected_time = now.time()
        self._view_year = now.year
        self._view_month = now.month
        if self._calendar_panel is not None:
            if self._calendar_panel.view_mode != "date":
                self._calendar_panel.set_view_mode("date", notify=False)
            self._calendar_panel.set_view(now.year, now.month, notify=False)
            self._calendar_panel.set_selected(now.date())
        if self._time_panel is not None:
            self._time_panel.value = now.time()
        if self.need_confirm:
            self._draft_dirty = True
            self._sync_trigger(force_text=True)
        else:
            self._draft_dirty = False
            self._sync_trigger(force_text=True)
            self._emit_change()
        self.request_layout()
        self.request_repaint()

    def _footer_today(self, event=None):
        self._on_date_pick(dt_date.today())

    def _on_footer_ok(self, event=None):
        self._confirm_panel()
        self._hide_panel()

    # ==================== 禁用日期 ====================

    @property
    def disabled_date(self) -> Optional[Callable[[dt_date], bool]]:
        """禁用日期谓词（None 不禁用）。"""
        return self._disabled_date

    @disabled_date.setter
    def disabled_date(self, value: Optional[Callable[[dt_date], bool]]):
        if self._disabled_date == value:
            return
        self._disabled_date = value
        if self._calendar_panel is not None:
            self._calendar_panel.disabled_date = value
