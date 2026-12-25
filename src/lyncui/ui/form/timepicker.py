"""
TimePicker 时间选择器组件

- 触发器 + 浮层时间列面板（时 / 分 / 秒 / AM-PM）
- 支持 format 参数（HH:mm:ss / HH:mm / hh:mm A）决定面板列与显示格式
- 默认点选即提交；need_confirm=True 时点“确定”提交，“此刻”写入草稿
- 点击面板外 / Esc / 失焦关闭
"""

from datetime import date as dt_date
from datetime import datetime
from datetime import time as dt_time
from typing import Callable, Optional, Tuple, Union, cast

from .._metrics import time_panel_metrics
from ..core import Component
from ..enums import ComponentSize
from ._picker_base import _BasePicker
from ._picker_panel import PickerFooter, PickerPanel
from ._time_panel import TimePanel

_TIME_ANCHOR = dt_date(2000, 1, 1)


class _TimePickerBase(_BasePicker):
    """时间部分共享基类：格式列标志 / 步长 / 面板列构建与取值。"""

    # 在 _TimePickerBase.__init__ 中、super() 之后初始化（setter 赋值前）
    _hour_step: int
    _minute_step: int
    _second_step: int

    def __init__(
        self,
        value: str = "",
        placeholder: str = "",
        format: str = "HH:mm:ss",
        on_change: Optional[Callable[[str], None]] = None,
        disabled: bool = False,
        read_only: bool = False,
        allow_clear: bool = True,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        height: Optional[int] = None,
        font_size: Optional[int] = None,
        hour_step: int = 1,
        minute_step: int = 1,
        second_step: int = 1,
        need_confirm: bool = False,
        show_now: bool = True,
        **kwargs,
    ):
        super().__init__(
            size=size,
            height=height,
            font_size=font_size,
            disabled=disabled,
            read_only=read_only,
            allow_clear=allow_clear,
            need_confirm=need_confirm,
            show_now=show_now,
            **kwargs,
        )

        # 步长/格式 setter 有相等性守卫，super 后、第一次 setter 赋值前初始化
        self._format = "HH:mm:ss"
        self._strftime = "%H:%M:%S"
        self._hour_step = 1
        self._minute_step = 1
        self._second_step = 1
        self._on_change = on_change

        # property 参数走 setter
        self.placeholder = placeholder
        self.format = format
        self.hour_step = hour_step
        self.minute_step = minute_step
        self.second_step = second_step
        self.value = value

    # ==================== 格式与步长 ====================
    @property
    def hour_step(self) -> int:
        return self._hour_step

    @hour_step.setter
    def hour_step(self, value: int):
        converted = max(1, int(value))
        if self._hour_step == converted:
            return
        self._hour_step = converted
        if self._panel_visible:
            self._rebuild_panel()

    @property
    def minute_step(self) -> int:
        return self._minute_step

    @minute_step.setter
    def minute_step(self, value: int):
        converted = max(1, int(value))
        if self._minute_step == converted:
            return
        self._minute_step = converted
        if self._panel_visible:
            self._rebuild_panel()

    @property
    def second_step(self) -> int:
        return self._second_step

    @second_step.setter
    def second_step(self, value: int):
        converted = max(1, int(value))
        if self._second_step == converted:
            return
        self._second_step = converted
        if self._panel_visible:
            self._rebuild_panel()

    # ==================== 时间面板共享逻辑 ====================

    def _make_time_panel(
        self,
        base: datetime,
        on_change: Callable[[dt_time], None],
    ) -> TimePanel:
        return TimePanel(
            value=base.time(),
            format=self.format,
            on_change=on_change,
            hour_step=self._hour_step,
            minute_step=self._minute_step,
            second_step=self._second_step,
            size=self.size,
        )


class TimePicker(_TimePickerBase):
    """时间选择器组件。

    特性：
    - 可滚动时间列（时 / 分 / 秒 / AM-PM），点击提交
    - format 决定显示格式与面板列（HH:mm:ss / HH:mm / hh:mm A 等）
    - hour_step / minute_step / second_step 自定义候选步长
    - 默认点选即提交；need_confirm=True 时需点“确定”
    - size 三档、placeholder、enabled

    用法：
        TimePicker(on_change=lambda v: print(v))
        TimePicker(value="13:45:30", format="HH:mm:ss")
        TimePicker(value="01:45 PM", format="hh:mm A")
        TimePicker(need_confirm=True)
    """

    _metrics_component = "TimePicker"

    _selected_time: Optional[dt_time]
    _draft_time: Optional[dt_time]
    _draft_dirty: bool
    _panel_snapshot: object
    _time_panel: Optional[TimePanel]

    def __init__(
        self,
        value: str = "",
        placeholder: str = "请选择时间",
        format: str = "HH:mm:ss",
        on_change: Optional[Callable[[str], None]] = None,
        disabled: bool = False,
        read_only: bool = False,
        allow_clear: bool = True,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        height: Optional[int] = None,
        font_size: Optional[int] = None,
        hour_step: int = 1,
        minute_step: int = 1,
        second_step: int = 1,
        need_confirm: bool = False,
        show_now: bool = True,
        **kwargs,
    ):
        """
        Args:
            value: 时间字符串（默认格式 "HH:mm:ss"，空字符串表示未选择）
            placeholder: 占位提示文本
            format: 显示格式（antd 风格 token：HH/hh/mm/ss/A），决定面板显示哪些列
            on_change: 时间变化回调，参数为格式化后的时间字符串
            disabled: 是否禁用
            read_only: 触发器只读（禁止键入；仍可通过面板选择）
            allow_clear: 有值时 hover / 面板展开显示清空按钮（默认 True）
            size: 组件尺寸（ComponentSize 或 small/default/large）
            height: 触发器高度（None 使用 size 档位默认值）
            font_size: 字体大小（None 使用 size 档位默认值）
            hour_step: 小时列步长（默认 1）
            minute_step: 分钟列步长（默认 1）
            second_step: 秒列步长（默认 1）
            need_confirm: 是否需点“确定”提交（antd 默认 False）
            show_now: 是否显示“此刻”快捷入口（antd 默认 True）
        """
        # 例外：_selected_time/_draft_time 在 super() 期间由基类 _build_trigger → _state_value
        # 与 value setter → _set_parsed/_clear_state 读写（虚拟钩子在基类初始化中被调用），必须前置初始化
        self._selected_time = None
        self._draft_time = None
        self._draft_dirty = False
        self._panel_snapshot = None

        super().__init__(
            value=value,
            placeholder=placeholder,
            format=format,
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
            need_confirm=need_confirm,
            show_now=show_now,
            **kwargs,
        )

        # 面板引用（纯内部状态）
        self._time_panel = None

    # ==================== 值处理钩子 ====================

    def _state_value(self) -> Optional[dt_time]:
        return self._selected_time

    def _display_time(self) -> Optional[dt_time]:
        if self._panel_visible and self._draft_dirty:
            return self._draft_time
        return self._selected_time

    def _format_state(self) -> str:
        state = self._display_time()
        if state is None:
            return ""
        return state.strftime(self._strftime)

    def _has_value(self) -> bool:
        return self._display_time() is not None

    def _value_fallbacks(self) -> Tuple[str, ...]:
        return ("%H:%M:%S", "%H:%M")

    def _set_parsed(self, parsed: datetime):
        self._selected_time = parsed.time()
        self._draft_time = self._selected_time
        self._draft_dirty = False

    def _clear_state(self):
        self._selected_time = None
        self._draft_time = None
        self._draft_dirty = False

    def _capture_state(self) -> object:
        return (self._selected_time, self._draft_time, self._draft_dirty)

    def _restore_state(self, snapshot: object):
        selected, draft, dirty = cast(Tuple[Optional[dt_time], Optional[dt_time], bool], snapshot)
        self._selected_time = selected
        self._draft_time = draft
        self._draft_dirty = dirty

    def _capture_panel_snapshot(self):
        self._panel_snapshot = (self._selected_time, self._draft_time, self._draft_dirty)

    def _cancel_panel_draft(self):
        if not self._need_confirm or self._edit_dirty:
            return
        if self._panel_snapshot is None:
            return
        self._restore_state(self._panel_snapshot)
        self._panel_snapshot = None
        self._sync_trigger(force_text=True)
        self.request_layout()
        self.request_repaint()

    def _confirm_panel(self):
        if not self._need_confirm or not self._draft_dirty:
            self._panel_snapshot = None
            return
        changed = self._selected_time != self._draft_time
        self._selected_time = self._draft_time
        self._draft_dirty = False
        self._panel_snapshot = None
        self._sync_trigger(force_text=True)
        if changed:
            self._emit_change()
        self.request_repaint()

    def _sync_panel_state(self):
        """把键入值实时同步到已打开时间列（选中项 + 滚动到可见）。"""
        if self._time_panel is None:
            return
        self._time_panel.value = self._current_base().time()

    # ==================== 面板钩子 ====================

    def _trigger_width(self) -> float:
        return 180.0

    def _current_base(self) -> datetime:
        base_time = self._draft_time or self._selected_time or datetime.now().time()
        return datetime.combine(_TIME_ANCHOR, base_time)

    def _build_footer(self) -> Optional[PickerFooter]:
        if not self._show_now and not self._need_confirm:
            return None
        return PickerFooter(
            height=time_panel_metrics()["footer_height"],
            now_text="此刻" if self._show_now else None,
            on_now=self._footer_now if self._show_now else None,
            ok_text="确定" if self._need_confirm else None,
            on_ok=self._on_footer_ok if self._need_confirm else None,
        )

    def _build_panel(self) -> Component:
        base = self._current_base()
        if self._draft_time is None:
            self._draft_time = base.time()
        self._time_panel = self._make_time_panel(base, self._on_time_change)
        return PickerPanel(self._time_panel, self._build_footer())

    def _on_panel_closed(self):
        self._time_panel = None
        self._panel_snapshot = None
        if not self._draft_dirty:
            self._draft_time = self._selected_time

    def _on_time_change(self, value: dt_time):
        self._draft_time = value
        if self._need_confirm:
            self._draft_dirty = True
            self._sync_trigger(force_text=True)
            self.request_layout()
            self.request_repaint()
            return
        self._draft_dirty = False
        self._selected_time = value
        # 面板选择覆盖未提交的键入草稿
        self._sync_trigger(force_text=True)
        self.request_layout()
        self.request_repaint()
        if self._on_change is not None:
            self._on_change(self.value)

    def _footer_now(self, event=None):
        now = datetime.now().time()
        self._draft_time = now
        if self._time_panel is not None:
            self._time_panel.value = now
        if self._need_confirm:
            self._draft_dirty = True
            self._sync_trigger(force_text=True)
        else:
            self._draft_dirty = False
            self._selected_time = now
            self._sync_trigger(force_text=True)
            self._emit_change()
        self.request_layout()
        self.request_repaint()

    def _on_footer_ok(self, event=None):
        self._confirm_panel()
        self._hide_panel()
