"""
选择器组件共享基类

为 DatePicker / TimePicker 提供：
- 触发器（可编辑 Input + 图标）构建与同步，支持键盘 / 输入法直接键入
- 键入提交管线（Enter / 失焦提交、非法回退、Esc 取消）
- 锚定浮层面板的生命周期管理（锚定放置 / 外点关闭 / Esc 关闭）
- size 三档 → 主题 token 映射（动态构建，遵循 §6）
- antd/Java 风格格式 token 与 Python strftime 的双向转换工具
"""

from datetime import date as dt_date
from datetime import datetime
from datetime import time as dt_time
from typing import TYPE_CHECKING, Callable, Optional, Sequence, Tuple, Union

from ...core import Rect
from ...core.animation import AnimationController, CurvedAnimation, Curves, Tween
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._metrics import picker_metrics, resolve_component_tokens, time_panel_metrics
from ..core import BoxConstraints, Component
from ..display.icon import Icon
from ..display.icons import ClockCircle
from ..enums import ComponentSize, ValidateStatus
from ..layouts import Container
from ..motion import motion_duration, resolve_curve
from ..overlay._motion import VISIBLE_POSE, OverlayPose
from ..overlay.anchored_panel import AnchoredPanel
from ._format import format_to_strftime, parse_with_format
from ._trigger import ThemeListenerMixin
from .input import Input

if TYPE_CHECKING:  # pragma: no cover - 仅类型检查（避免运行时循环导入）
    from ..overlay.host import OverlayHost


class _PickerOverlay(AnchoredPanel):
    """选择器锚定浮层：面板参与正常 layout pass，点击面板外关闭。

    面板尺寸由内容 + 约束决定（不再读取 root 尺寸手工定位）；
    翻转 / 夹取 / resize 跟随由 ``OverlayPlacement`` 统一解析。
    显隐动画 = 透明度 + antd slide 位移段（``translateY(8→0)`` + 缩放 ``0.98→1``，
    0.2s；入场 ``easeOutCirc`` / 退场 ``easeInOutCirc``），**退场结束才从宿主
    release**。pose 只作用于绘制期，命中由 ``AnchoredPanel`` 的逆变换同步
    （AGENTS §18）；生命周期仍由本类手工管理，不迁移到 ``OverlayMotion``。
    """

    #: 兼容常量：实际时长在动画启动期由 ``motion_duration("base")`` 动态读取
    FADE_DURATION = 0.2
    #: slide 位移段起点（逻辑像素；antd slide-up 语义）
    SLIDE_DISTANCE = 8.0
    #: 缩放段起点（antd picker slide-up 的 scaleY 压缩量级）
    MIN_SCALE = 0.98
    #: 入场 / 退场曲线（antd zoom / slide：enter easeOutCirc / leave easeInOutCirc）
    ENTER_CURVE_NAME = "ease_out_circ"
    LEAVE_CURVE_NAME = "ease_in_out_circ"

    def __init__(self, picker: "_BasePicker"):
        super().__init__(
            picker,
            anchor=picker,
            gap=float(picker.GAP),
            margin=float(picker.PANEL_MARGIN),
            dismiss_on_outside_click=True,
        )
        self._picker = picker
        self._closing = False
        self._close_done: Optional[Callable[[], None]] = None

        self._anim_ctrl = AnimationController(duration=self.FADE_DURATION)
        self._anim_curved = CurvedAnimation(self._anim_ctrl, Curves.ease_out_circ)
        self._anim_tween = Tween(0.0, 1.0).animate(self._anim_curved)
        # 初始进度 0（闭合态）：首次 open_panel 从 0 播放入场，不误用已完成态
        self._anim_ctrl._elapsed = 0.0
        self._anim_ctrl._notify_listeners()
        self._anim_ctrl.add_listener(self._on_anim_changed)

    @property
    def is_closing(self) -> bool:
        return self._closing

    def _on_overlay_outside_press(self, x: float, y: float):
        self._picker._handle_outside_press(x, y)

    def open_panel(self) -> None:
        super().open_panel()
        self._animate_open()

    def close(self) -> None:
        """立即隐藏并出层（卸载 / 强制清理路径；正常关闭走 animate_close）。"""
        self._closing = False
        self._close_done = None
        if self._anim_ctrl.is_animation_active():
            self._anim_ctrl.stop()
        super().close()

    def animate_close(self, on_done: Callable[[], None]) -> None:
        """淡出 + slide 收起到进度 0 后回调（回调内通常调用 ``close()`` 出层）。"""
        if self._close_done is not None:
            # 关闭途中再次关闭：保留首个完成回调即可（幂等）
            return
        self._closing = True
        self._close_done = on_done
        if self._anim_tween.value <= 0.0:
            self._finish_close()
            return
        duration = motion_duration("base")
        am = self._animation_manager()
        if duration <= 0.0 or am is None:
            # 降级路径：动效关闭 / 无窗口 → 直接落退场终值并触发现成完成回调
            self._snap_pose(0.0)
            return
        self._set_curve(self.LEAVE_CURVE_NAME)
        self._anim_ctrl.duration = duration
        self._anim_ctrl.reverse()
        am.register(self._anim_ctrl)

    def _animate_open(self) -> None:
        self._closing = False
        self._close_done = None
        duration = motion_duration("base")
        am = self._animation_manager()
        if duration <= 0.0 or am is None:
            # 降级路径：动效关闭 / 无窗口 → 直接落显示终值
            self._snap_pose(1.0)
            return
        self._set_curve(self.ENTER_CURVE_NAME)
        self._anim_ctrl.duration = duration
        # forward() 从当前进度续播：关闭途中重新打开不跳回起点（可中断反向）
        self._anim_ctrl.forward()
        am.register(self._anim_ctrl)

    def _set_curve(self, name: str) -> None:
        """启动期切换入场 / 退场曲线（同一 controller，曲线规格经 motion 层解析）。"""
        self._anim_curved._curve = resolve_curve(name)

    def _snap_pose(self, progress: float) -> None:
        """降级路径：直接落 pose 终值并通知 listener（触发现成完成回调）。"""
        self._anim_ctrl.stop()
        manager = self._animation_manager()
        if manager is not None:
            manager.unregister(self._anim_ctrl)
        target = max(0.0, min(1.0, float(progress)))
        self._anim_ctrl._direction = 1
        self._anim_ctrl._duration = 1.0
        self._anim_ctrl._elapsed = target
        self._anim_ctrl._active = False
        self._anim_ctrl._completed = True
        self._anim_ctrl._notify_listeners()

    def _animation_manager(self):
        window = self.get_root_window()
        return getattr(window, "animation_manager", None) if window is not None else None

    def _on_anim_changed(self):
        self.request_repaint()
        if self._closing and not self._anim_ctrl.is_animation_active():
            self._finish_close()

    def _finish_close(self):
        if not self._closing:
            return
        self._closing = False
        callback = self._close_done
        self._close_done = None
        if callback is not None:
            callback()

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        # 淡出期间面板不可交互（视觉仍在，但点击路由到下层）
        if self._closing:
            return None
        return super().find_component_at(x, y)

    def on_unmount(self):
        self._anim_ctrl.remove_listener(self._on_anim_changed)
        self._anim_ctrl.stop()
        am = self._animation_manager()
        if am is not None:
            am.unregister(self._anim_ctrl)
        self._closing = False
        self._close_done = None
        super().on_unmount()

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        panel = self._picker._panel
        if panel is None:
            self.width = 0.0
            self.height = 0.0
            return (0.0, 0.0)
        child_w, child_h = panel.layout(
            BoxConstraints.loose(constraints.max_width, constraints.max_height)
        )
        self.width, self.height = constraints.constrain(child_w, child_h)
        panel.set_bounds_internal(0, 0, self.width, self.height)
        return (self.width, self.height)

    @property
    def _pose(self) -> OverlayPose:
        """当前绘制期 pose：fade + translateY(8→0) + scale(0.98→1)。

        进度 1 时返回静止 pose（零变换）；pose 只影响绘制，命中由
        ``AnchoredPanel.find_component_at`` 逆变换同步，``paint_bounds`` 亦由
        基类按 pose 保守外扩（AGENTS §18）。
        """
        tween = getattr(self, "_anim_tween", None)
        if tween is None:
            return VISIBLE_POSE
        progress = max(0.0, min(1.0, float(tween.value)))
        if progress >= 1.0:
            return VISIBLE_POSE
        return OverlayPose(
            opacity=progress,
            scale=self.MIN_SCALE + (1.0 - self.MIN_SCALE) * progress,
            dy=(1.0 - progress) * self.SLIDE_DISTANCE,
        )

    def render(self, context: IGraphicsContext):
        # 透明度为 0 的收尾帧不绘制（避免整条静默路径仍走 pose 变换 + 阴影）
        if float(self._anim_tween.value) <= 0.0:
            return
        super().render(context)

    def _render_content(self, context: IGraphicsContext):
        panel = self._picker._panel
        if panel is None:
            return
        t = theme_manager.current_theme
        context.draw_shadow(
            Rect(0, 0, self.width, self.height),
            t.shadow_secondary_color,
            0,
            t.shadow_secondary_offset_y,
            t.shadow_secondary_blur,
        )
        panel.paint(context)


class _BasePicker(ThemeListenerMixin):
    """DatePicker / TimePicker 共享基类。

    提供：触发器 + 浮层面板 + size 档位 + 统一的 format/value 解析管线。
    """

    GAP = 4
    PANEL_MARGIN = 4

    # 组件级覆盖解析名（子类覆盖为 DatePicker / TimePicker）
    _metrics_component = "Picker"

    # 手写 property / 方法依赖的字段（类级注解供 mypy 推断）
    _size: ComponentSize
    _font_size: Optional[int]
    _format: str
    _strftime: str
    _placeholder: str
    _panel_visible: bool
    _panel: Optional[Component]
    _overlay: Optional[_PickerOverlay]
    _trigger_input: Optional[Input]
    _trigger_icon: Optional[Icon]
    _edit_dirty: bool
    _edit_snapshot: object
    _on_change: Optional[Callable[[str], None]]
    _status: Optional[ValidateStatus]
    _allow_clear: bool
    _read_only: bool
    _trigger_hovered: bool
    _clear_hovered: bool
    _need_confirm: bool
    _show_now: bool
    # 面板键盘游标（时间列索引；日期网格游标在 DatePicker 的 _KeyboardCalendar 内）
    _kbd_time_column: int

    # 清空按钮尺寸（与触发器后缀图标同档）
    _CLEAR_SIZE = 12

    #: 面板打开时由本组件在捕获阶段接管的方向键（移动面板键盘焦点）
    _PANEL_NAV_KEYS = frozenset({"ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"})
    #: 面板打开时由本组件在捕获阶段接管的激活键（选中当前键盘焦点并关闭）
    _PANEL_ACTIVATE_KEYS = frozenset({"Enter", "Return"})

    @property
    def need_confirm(self) -> bool:
        """是否需要点击“确定”才提交面板草稿（antd needConfirm）。"""
        return self._need_confirm

    @need_confirm.setter
    def need_confirm(self, value: bool):
        value = bool(value)
        if self._need_confirm == value:
            return
        self._need_confirm = value
        if self._panel_visible:
            self._rebuild_panel()
        self.request_repaint()

    @property
    def show_now(self) -> bool:
        """面板 footer 是否显示“此刻”快捷入口。"""
        return self._show_now

    @show_now.setter
    def show_now(self, value: bool):
        value = bool(value)
        if self._show_now == value:
            return
        self._show_now = value
        if self._panel_visible:
            self._rebuild_panel()
        self.request_repaint()

    @property
    def allow_clear(self) -> bool:
        """有值时 hover / 面板展开是否显示清空按钮（AntD 默认 True）。"""
        return self._allow_clear

    @allow_clear.setter
    def allow_clear(self, value: bool):
        value = bool(value)
        if self._allow_clear == value:
            return
        self._allow_clear = value
        self._sync_clear_button()
        self.request_repaint()

    @property
    def read_only(self) -> bool:
        """触发器只读（禁止键入；仍可通过面板选择）。"""
        return self._read_only

    @read_only.setter
    def read_only(self, value: bool):
        value = bool(value)
        if self._read_only == value:
            return
        self._read_only = value
        self._sync_trigger()
        self.request_repaint()

    @property
    def on_change(self) -> Optional[Callable[[str], None]]:
        """值变化回调（仅用户键入提交/面板选择触发；程序赋值静默）。"""
        return self._on_change

    @on_change.setter
    def on_change(self, value: Optional[Callable[[str], None]]):
        self._on_change = value

    @property
    def size(self) -> ComponentSize:
        return self._size

    @size.setter
    def size(self, value: Union[ComponentSize, str]):
        converted = self.convert_enum(value, ComponentSize)
        if self._size == converted:
            return
        self._size = converted
        self._sync_trigger()

    @property
    def font_size(self) -> Optional[int]:
        return self._font_size

    @font_size.setter
    def font_size(self, value: Optional[int]):
        if self._font_size == value:
            return
        self._font_size = value
        self._sync_trigger()

    @property
    def disabled(self) -> bool:
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        value = bool(value)
        if self._disabled == value:
            return
        self._disabled = value
        self._sync_trigger()

    @property
    def status(self) -> Optional[ValidateStatus]:
        """校验反馈状态（``error`` / ``warning`` 同步到触发器边框）。"""
        return self._status

    @status.setter
    def status(self, value: Optional[Union[ValidateStatus, str]]):
        converted = self.convert_enum(value, ValidateStatus) if value is not None else None
        if self._status == converted:
            return
        self._status = converted
        if self._trigger_input is not None:
            self._trigger_input.status = converted

    @property
    def effective_height(self) -> int:
        """最终生效的触发器高度（用户值优先于 size 档位默认值，§17）。"""
        if self.preferred_height is not None:
            return int(self.preferred_height)
        return picker_metrics(self._size, component=self._metrics_component)["height"]

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值优先于 size 档位默认值）。"""
        if self._font_size is not None:
            return int(self._font_size)
        return picker_metrics(self._size, component=self._metrics_component)["font_size"]

    @property
    def effective_item_height(self) -> int:
        """最终生效的面板行高（antd timeCellHeight）。"""
        return time_panel_metrics()["item_height"]

    @property
    def effective_column_width(self) -> int:
        """最终生效的时间列宽（antd timeColumnWidth）。"""
        return time_panel_metrics()["column_width"]

    @property
    def panel_visible(self) -> bool:
        return self._panel_visible

    @property
    def placeholder(self) -> str:
        return self._placeholder

    @placeholder.setter
    def placeholder(self, value: str):
        if self._placeholder == value:
            return
        self._placeholder = value
        self._sync_trigger()

    @property
    def format(self) -> str:
        return self._format

    @format.setter
    def format(self, value: str):
        self._apply_format(value)

    def _apply_format(self, value: str):
        if self._format == value:
            return
        self._format = value
        self._strftime = format_to_strftime(value)
        self._on_format_changed()
        self._sync_trigger()
        if self._panel_visible:
            self._rebuild_panel()

    @property
    def value(self) -> str:
        return self._format_state()

    @value.setter
    def value(self, val: str):
        previous = self._state_value()
        if not val:
            self._clear_state()
        else:
            parsed = parse_with_format(str(val), self._format, fallbacks=self._value_fallbacks())
            if parsed is not None:
                self._set_parsed(parsed)
        state_changed = previous != self._state_value()
        # 编辑期间受控回写相同值（on_change → value 回环）不打断键入文本
        if self._edit_dirty and not state_changed:
            self._sync_trigger()
            return
        self._sync_trigger(force_text=True)
        if self._panel_visible:
            self._rebuild_panel()

    def __init__(
        self,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        height: Optional[int] = None,
        font_size: Optional[int] = None,
        disabled: bool = False,
        read_only: bool = False,
        allow_clear: bool = True,
        status: Optional[Union[ValidateStatus, str]] = None,
        need_confirm: bool = False,
        show_now: bool = True,
        **kwargs,
    ):
        super().__init__(**kwargs)

        # 手写 property 依赖字段（super 后、第一次 setter 赋值前初始化）：
        # size/font_size setter 有相等性守卫，且 _build_trigger → effective_* 会读取
        self._size = ComponentSize.MEDIUM
        self._font_size = None
        # placeholder setter 有相等性守卫，_build_trigger → _sync_trigger 会读取
        self._placeholder = ""
        # 面板/触发器内部状态（无 property）
        self._panel_visible = False
        self._panel = None
        self._overlay = None
        self._trigger_input = None
        self._trigger_icon = None
        self._edit_dirty = False
        self._edit_snapshot = None
        # allow_clear/read_only setter 有相等性守卫（守卫会先读字段）
        self._allow_clear = True
        self._read_only = False
        self._trigger_hovered = False
        self._clear_hovered = False
        # need_confirm/show_now setter 有相等性守卫（守卫会先读字段）
        self._need_confirm = False
        self._show_now = True
        # 子类构造末尾写入业务回调；键入提交由基类统一触发 on_change
        self._on_change = None
        # status setter 有相等性守卫（守卫会先读字段）
        self._status = None
        # 面板键盘游标：方向键在面板内移动的列索引（日期网格游标在子类面板内）
        self._kbd_time_column = 0

        # property 参数走 setter
        self._build_trigger()
        self.size = self.convert_enum(size, ComponentSize)
        self.font_size = font_size
        self.preferred_height = height
        self.disabled = disabled
        self.read_only = read_only
        self.allow_clear = allow_clear
        self.status = self.convert_enum(status, ValidateStatus) if status is not None else None
        self.need_confirm = need_confirm
        self.show_now = show_now

        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.KEY_DOWN, self._handle_key_down)
        # 面板键盘导航：捕获阶段先于触发器 Input 的目标处理器，Enter 才能“选中并关闭”
        # 而不是触发键入提交（非键入态）；捕获沿 logical_parent，触发器是 Picker 子组件。
        self.on(EventType.KEY_DOWN, self._handle_panel_key_capture, capture=True)
        self.on(EventType.MOUSE_ENTER, self._handle_picker_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_picker_mouse_leave)
        self.on(EventType.MOUSE_MOVE, self._handle_picker_mouse_move)

    # ==================== 值处理（统一解析/格式化管线） ====================

    def _state_value(self) -> Optional[Union[dt_date, dt_time, datetime]]:
        """当前选中状态值（date / time / datetime），未选中返回 None。"""
        raise NotImplementedError

    def _value_fallbacks(self) -> Sequence[str]:
        """format 解析失败后的回退 strftime 格式（子类按值类型提供）。"""
        return ()

    def _set_parsed(self, parsed: datetime):
        """解析成功后的状态写入（值类型转换 + 视图/草稿同步）。"""
        raise NotImplementedError

    def _clear_state(self):
        """清空选中值与草稿。"""
        raise NotImplementedError

    def _on_format_changed(self):
        """format 变化后的子类状态更新（默认无操作）。"""
        pass

    def _format_state(self) -> str:
        state = self._state_value()
        if state is None:
            return ""
        return state.strftime(self._strftime)

    def _has_value(self) -> bool:
        return self._state_value() is not None

    # ==================== 子类钩子 ====================

    def _build_panel(self) -> Component:
        raise NotImplementedError

    def _trigger_width(self) -> float:
        return 180.0

    def _on_panel_closed(self):
        """面板关闭后的子类清理钩子。"""
        pass

    # ==================== 触发器 ====================

    def _build_trigger_icon(self) -> Icon:
        return ClockCircle(size=14, color=theme_manager.current_theme.text_quaternary)

    def _build_trigger(self):
        """触发器即可编辑输入框：直接支持键盘 / 输入法键入日期时间字符串。"""
        self._trigger_icon = self._build_trigger_icon()
        self._trigger_input = Input(
            padding_x=0,
            padding_y=0,
            border_radius=picker_metrics(self._size, component=self._metrics_component)["border_radius"],
            font_size=self.effective_font_size,
            height=self.effective_height,
            suffix=self._trigger_icon,
            on_change=self._on_edit_changed,
            on_press_enter=self._on_edit_submitted,
        )
        # 焦点事件不冒泡（FocusManager 直接分发给目标），需注册在 Input 上
        self._trigger_input.on(EventType.FOCUS_OUT, self._handle_focus_out)
        self.add_child(self._trigger_input)
        self._sync_trigger(force_text=True)

    def _sync_trigger(self, force_text: bool = False):
        """同步触发器样式 / 文本。

        ``force_text=True`` 丢弃未提交的键入草稿并按值状态重写文本；
        普通样式同步（主题 / 尺寸 / 启用态）不覆盖用户正在编辑的内容。
        """
        if self._trigger_input is None:
            return
        if force_text:
            self._edit_dirty = False
            self._edit_snapshot = None
        inp = self._trigger_input
        inp.disabled = self._disabled
        inp.read_only = self._read_only
        inp.status = self._status
        inp.border_radius = picker_metrics(self._size, component=self._metrics_component)["border_radius"]
        inp.preferred_height = self.effective_height
        inp.font_size = self.effective_font_size
        inp.padding_x = picker_metrics(self._size, component=self._metrics_component)["padding_x"]
        inp.placeholder = self._placeholder
        if not self._edit_dirty:
            inp.value = self._format_state() if self._has_value() else ""
        if self._trigger_icon is not None:
            self._trigger_icon.color = theme_manager.current_theme.text_quaternary
        self._sync_clear_button()
        self.request_layout()

    # ==================== 清空按钮 ====================

    def _clear_visible(self) -> bool:
        """清空按钮当前是否可见（有值 + hover / 面板展开 + 未禁用）。"""
        return (
            self._allow_clear
            and not self._disabled
            and not self._read_only
            and self._has_value()
            and (self._trigger_hovered or self._panel_visible)
        )

    def _clear_button_rect(self) -> Tuple[float, float, float]:
        """清空按钮矩形 (x, y, size)，局部坐标。"""
        size = float(self._CLEAR_SIZE)
        padding = float(picker_metrics(self._size, component=self._metrics_component)["padding_x"])
        return (self.width - padding - size, (self.effective_height - size) / 2, size)

    def _hit_clear_button(self, local_x: float, local_y: float) -> bool:
        x, y, size = self._clear_button_rect()
        return x <= local_x <= x + size and y <= local_y <= y + size

    def _sync_clear_button(self):
        """同步后缀图标与清空按钮的互斥显示（有值时 hover/展开替换图标）。"""
        icon = self._trigger_icon
        if icon is None:
            return
        show_clear = self._clear_visible()
        desired_icon_visible = not show_clear
        if icon.visible != desired_icon_visible:
            icon.visible = desired_icon_visible
            if self._trigger_input is not None:
                self._trigger_input.request_layout()
            self.request_repaint()

    def _clear_value(self):
        """清空选中值并写回空字符串（用户动作，触发 on_change）。"""
        had_value = self._has_value()
        self._edit_dirty = False
        self._edit_snapshot = None
        self._clear_state()
        # 丢弃面板草稿快照：清空后面板关闭不得把旧值“取消草稿”复活
        self._discard_panel_draft()
        self._sync_panel_state()
        self._sync_trigger(force_text=True)
        if had_value:
            self._emit_change()
        self.request_repaint()

    def _render_clear_button(self, context: IGraphicsContext):
        if not self._clear_visible():
            return
        t = theme_manager.current_theme
        x, y, size = self._clear_button_rect()
        color = t.text if self._clear_hovered else t.text_tertiary
        cx = x + size / 2
        cy = y + size / 2
        radius = size / 2
        context.draw_rectangle(
            Rect(x, y, size, size),
            fill_color=color,
            radius=radius,
        )
        cross = size / 2 - 4
        cross_color = t.bg_container
        context.draw_line(cx - cross, cy - cross, cx + cross, cy + cross, cross_color, 1.2)
        context.draw_line(cx + cross, cy - cross, cx - cross, cy + cross, cross_color, 1.2)

    # ==================== 键入联动与提交 ====================

    def _on_edit_changed(self, text: str):
        """用户键入 / IME 提交 / 粘贴等编辑动作：合法值实时写回并联动面板。"""
        if not self._edit_dirty:
            self._edit_snapshot = self._capture_state()
        self._edit_dirty = True
        self._sync_state_from_text(text)

    def _on_edit_submitted(self, event):
        """Enter 提交：规范化显示并收起面板。"""
        self._commit_edit()
        if self._panel_visible:
            self._hide_panel()

    def _sync_state_from_text(self, text: str):
        """键入过程中把合法值实时写回状态并同步已打开面板（不重写触发器文本）。"""
        if not text.strip():
            if self._has_value():
                self._clear_state()
                self._sync_panel_state()
                self._emit_change()
            return
        parsed = parse_with_format(text, self._format, fallbacks=self._value_fallbacks())
        if parsed is None:
            return
        if self._apply_parsed(parsed):
            self._sync_panel_state()
            self._emit_change()

    def _apply_parsed(self, parsed: datetime) -> bool:
        """写入解析结果并返回值状态是否发生变化。"""
        previous = self._state_value()
        self._set_parsed(parsed)
        return previous != self._state_value()

    def _commit_edit(self):
        """提交键入文本：合法则规范化显示，非法则回退到上次有效值。"""
        if not self._edit_dirty or self._trigger_input is None:
            return
        self._edit_dirty = False
        self._edit_snapshot = None
        raw = self._trigger_input.value
        if not raw.strip():
            had_value = self._has_value()
            self._clear_state()
            self._discard_panel_draft()
            if had_value:
                self._sync_panel_state()
                self._emit_change()
            self._sync_trigger(force_text=True)
            return
        parsed = parse_with_format(raw, self._format, fallbacks=self._value_fallbacks())
        if parsed is None:
            self._sync_trigger(force_text=True)
            return
        if self._apply_parsed(parsed):
            self._sync_panel_state()
            self._emit_change()
        self._sync_trigger(force_text=True)

    def _cancel_edit(self):
        """Esc：恢复编辑前的值状态与面板显示（如有变化则通知 on_change）。"""
        if not self._edit_dirty:
            return
        current = self._state_value()
        self._edit_dirty = False
        self._restore_state(self._edit_snapshot)
        self._edit_snapshot = None
        self._sync_panel_state()
        self._sync_trigger(force_text=True)
        if current != self._state_value():
            self._emit_change()

    def _capture_state(self) -> object:
        """编辑前的值状态快照（子类覆盖以包含草稿 / 浏览视图）。"""
        raise NotImplementedError

    def _restore_state(self, snapshot: object):
        """恢复编辑前的值状态快照。"""
        raise NotImplementedError

    def _sync_panel_state(self):
        """把当前值状态增量同步到已打开面板（保留滚动与浏览位置）。

        子类按自身面板实现；面板未打开时为空操作。
        """

    def _emit_change(self):
        self._sync_clear_button()
        if self._on_change is not None:
            self._on_change(self.value)

    # ==================== 浮层面板 ====================

    def _ensure_overlay(self) -> _PickerOverlay:
        if self._overlay is None:
            self._overlay = _PickerOverlay(self)
        return self._overlay

    # ==================== 焦点作用域（面板打开期间 Tab 不逃逸） ====================

    def _overlay_host(self) -> "Optional[OverlayHost]":
        """当前窗口的浮层宿主（未挂载 / 无窗口时 None）。"""
        root = self.get_root_window()
        return getattr(root, "overlay_host", None) if root is not None else None

    def _set_panel_focus_scope(self, enabled: bool) -> None:
        """注册 / 清理面板的焦点作用域（非 barrier 浮层的 Tab 限制协议）。

        面板是 ``popover`` 层非 barrier 浮层：不接管真实焦点（焦点仍在触发器
        Input，键入 / ESC 语义不变），但打开期间 Tab / Shift+Tab 必须限制在面板
        子树内，否则 Tab 会下沉到页面并触发触发器 focus-out 误关面板。
        """
        overlay = self._overlay
        host = self._overlay_host()
        if overlay is not None and host is not None:
            host.set_focus_scope(overlay, enabled)

    def _show_panel(self):
        if self._disabled or self._panel_visible:
            return
        self._capture_panel_snapshot()
        self._panel_visible = True
        overlay = self._ensure_overlay()
        self._rebuild_panel()
        # 面板已构建：把键盘游标收敛到新面板（日期网格 / 时间列）
        self._reset_panel_keyboard()
        overlay.open_panel()
        # 面板打开期间 Tab 限制在面板内（不抢真实焦点，只过滤遍历顺序）
        self._set_panel_focus_scope(True)
        self._sync_clear_button()
        root = self.get_root_window()
        if root is not None and self._trigger_input is not None:
            root.focus_manager.request_focus(self._trigger_input)
        self.request_repaint()

    def _hide_panel(self):
        if not self._panel_visible:
            return
        self._panel_visible = False
        # 先释放焦点作用域：面板已不可交互，退场动画期间 Tab 即恢复页面顺序
        self._set_panel_focus_scope(False)
        # 先落值再出层：提交时不再重建即将关闭的面板
        self._commit_edit()
        self._sync_clear_button()
        self.set_cursor(CursorType.ARROW)
        overlay = self._overlay
        if overlay is not None:
            overlay.animate_close(self._on_overlay_closed)
        else:
            self._on_panel_closed()
        self.request_repaint()

    def _on_overlay_closed(self):
        """淡出动画结束：真正从宿主出层并清理面板引用。"""
        overlay = self._overlay
        if overlay is not None:
            overlay.close()
        self._on_panel_closed()
        self.request_repaint()

    def _on_theme_changed(self, theme_name: str):
        self._sync_trigger()
        if self._panel_visible:
            self._rebuild_panel()

    def _sync_trigger_state_colors(self) -> None:
        """宿主 DatePicker 自有 hover/active 底色；不可独立覆盖的 Picker 共用其默认值。"""
        inp = self._trigger_input
        if inp is None:
            return
        owner = "DatePicker" if self._metrics_component in ("DatePicker", "RangePicker") else "TimePicker"
        if self._metrics_component == "TimePicker":
            # TimePicker has no own state-color override; inherit DatePicker's host defaults.
            owner = "DatePicker"
        tokens = resolve_component_tokens(owner, self._size)
        inp.set_state_backgrounds(hover_bg=tokens.get("hover_bg"), active_bg=tokens.get("active_bg"))

    # ==================== 焦点外点清理 ====================

    def on_mount(self):
        super().on_mount()
        host = self._global_mouse_target()
        if host is not None:
            host.on(EventType.MOUSE_DOWN, self._handle_global_mouse_down, capture=True)

    def _global_mouse_target(self) -> Optional[Component]:
        """窗口级鼠标监听的挂载点（OverlayHost）。

        ``Window`` 是事件边界节点，自身 ``on()`` 回调不会被派发；OverlayHost
        是内容区与全部浮层的共同祖先，捕获阶段注册可覆盖窗口内任意点击目标。
        """
        root = self.get_root_window()
        return getattr(root, "overlay_host", None) if root is not None else None

    def _handle_global_mouse_down(self, event):
        """点击触发框 / 面板之外的区域时移除输入焦点（面板打开时由浮层外点路径处理）。"""
        mouse = getattr(event, "mouse", None)
        if mouse is None or not self._is_trigger_focused():
            return
        if self.hit_test(mouse.x, mouse.y) or self._point_in_panel(mouse.x, mouse.y):
            return
        self._clear_trigger_focus()

    def _cancel_panel_draft(self):
        """关闭面板时丢弃未确认的面板草稿（need_confirm 子类覆盖）。"""

    def _discard_panel_draft(self):
        """丢弃草稿快照（清空值 / 程序化写入后调用，关闭时不再恢复旧值）。"""
        if hasattr(self, "_panel_snapshot"):
            self._panel_snapshot = None

    def _capture_panel_snapshot(self):
        """打开面板前记录已提交状态（need_confirm 子类覆盖）。"""

    def _confirm_panel(self):
        """点击“确定”：提交面板草稿（need_confirm 子类覆盖）。"""

    def _footer_now(self, event=None):
        """点击 footer “此刻”（子类覆盖）。"""

    def _footer_today(self, event=None):
        """点击 footer “今天”（子类覆盖）。"""

    def _handle_outside_press(self, x: float, y: float):
        """浮层外点关闭：关闭面板并移除输入焦点（宿主已保证点击在锚点外）。"""
        self._cancel_panel_draft()
        self._hide_panel()
        self._clear_trigger_focus()

    def _is_trigger_focused(self) -> bool:
        root = self.get_root_window()
        focus_manager = getattr(root, "focus_manager", None) if root is not None else None
        return focus_manager is not None and focus_manager.get_focused_component() is self._trigger_input

    def _clear_trigger_focus(self):
        root = self.get_root_window()
        focus_manager = getattr(root, "focus_manager", None) if root is not None else None
        if focus_manager is not None and focus_manager.get_focused_component() is self._trigger_input:
            focus_manager.clear_focus()

    def _point_in_panel(self, x: float, y: float) -> bool:
        panel = self._panel
        if not self._panel_visible or panel is None:
            return False
        return panel.hit_test(x, y)

    def on_unmount(self):
        """卸载时移除窗口级焦点监听并销毁浮层面板（stack-only 浮层需显式移除）。"""
        host = self._global_mouse_target()
        if host is not None:
            host.off(EventType.MOUSE_DOWN, self._handle_global_mouse_down, capture=True)
        overlay = self._overlay
        if overlay is not None:
            # 兜底撤销焦点作用域（宿主 dispose 也会清理标记）
            self._set_panel_focus_scope(False)
            overlay.dispose_panel()
            self._overlay = None
        self._panel_visible = False
        super().on_unmount()

    def _rebuild_panel(self):
        overlay = self._ensure_overlay()
        t = theme_manager.current_theme
        panel = Container(
            child=self._build_panel(),
            color=t.bg_elevated,
            # 浮层抬升只由 secondary 成组阴影表达（antd popup 仅阴影）；表面圆角取表面档 8。
            border_width=0,
            border_radius=t.border_radius_lg,
            alignment="top_left",
        )
        old_panel = self._panel
        self._panel = panel
        if old_panel is not None and old_panel in overlay.children:
            overlay.replace_child(old_panel, panel)
        else:
            overlay.add_child(panel)
        # 面板尺寸由内容 + OverlayLayer 约束决定；下一次 layout pass 落位
        overlay.request_layout()

    # ==================== 事件处理 ====================

    def _handle_picker_mouse_enter(self, event):
        if self._trigger_hovered:
            return
        self._trigger_hovered = True
        if self._trigger_icon is not None:
            self._trigger_icon.color = theme_manager.current_theme.text_tertiary
        self._sync_clear_button()
        self.request_repaint()

    def _handle_picker_mouse_leave(self, event):
        self._trigger_hovered = False
        self._clear_hovered = False
        if self._trigger_icon is not None:
            self._trigger_icon.color = theme_manager.current_theme.text_quaternary
        self._sync_trigger_state_colors()
        self._sync_clear_button()
        self.request_repaint()

    def _handle_picker_mouse_move(self, event):
        hovered = self._clear_visible() and self._hit_clear_button(event.local_x, event.local_y)
        if hovered != self._clear_hovered:
            self._clear_hovered = hovered
            self.request_repaint()
        if hovered:
            self.set_cursor(CursorType.HAND)

    def _handle_mouse_down(self, event):
        if self._disabled:
            return
        if not hasattr(event, "mouse") or not event.mouse:
            return
        if self._clear_visible() and self._hit_clear_button(event.local_x, event.local_y):
            self._clear_value()
            event.stop_propagation()
            return
        if 0 <= event.local_y < self.effective_height:
            # 点击触发框保持面板打开（光标定位由 Input 处理）；关闭走外点 / Esc
            self._show_panel()

    def _handle_key_down(self, event):
        if self._disabled:
            return
        key_data = getattr(event, "key", None)
        if not key_data:
            return
        key = key_data.key_name
        if key in ("Escape", "Esc"):
            acted = False
            if self._edit_dirty:
                self._cancel_edit()
                acted = True
            if self._panel_visible:
                self._cancel_panel_draft()
                self._hide_panel()
                acted = True
            if acted:
                # ESC 关闭面板后焦点回到触发器（面板导航不移动真实焦点，
                # 但外点 / 其它路径可能已清空焦点，这里显式兜底）
                self._restore_trigger_focus()
                event.stop_propagation()
            return
        # 编辑态下 Enter / Space 由 Input 处理（提交 / 输入空格），不再切换面板
        if getattr(event, "target", None) is self._trigger_input:
            return
        if key in ("Enter", "Return", " ") and not self._panel_visible:
            self._show_panel()
            event.stop_propagation()

    # ==================== 面板键盘导航 ====================

    def _reset_panel_keyboard(self) -> None:
        """面板打开 / 重建后复位键盘游标（子类可覆盖以同步面板焦点格）。"""
        self._kbd_time_column = 0

    def _handle_panel_key_capture(self, event):
        """面板打开时在捕获阶段接管方向键 / Enter（真实焦点仍留在触发器 Input）。

        用捕获阶段的原因：Enter 会先到达触发器 Input 的“提交键入”目标处理器，
        面板打开且非键入态时必须让面板导航优先（Enter = 选中并关闭）；键入态
        （``_edit_dirty``）保留既有提交语义，方向键也交回输入框移动光标。
        """
        if not self._panel_visible or self._disabled or self._edit_dirty:
            return
        key_data = getattr(event, "key", None)
        if key_data is None:
            return
        key = key_data.key_name
        if key in self._PANEL_NAV_KEYS:
            if self._panel_keyboard_navigate(key):
                event.stop_propagation()
            return
        if key in self._PANEL_ACTIVATE_KEYS:
            if self._panel_keyboard_activate():
                event.stop_propagation()

    def _panel_keyboard_navigate(self, key: str) -> bool:
        """方向键移动面板键盘焦点；返回是否消费（默认实现 = 时间列面板）。"""
        return self._navigate_time_columns(key)

    def _panel_keyboard_activate(self) -> bool:
        """Enter 激活面板当前键盘焦点；返回是否消费（默认实现 = 时间列确认并关闭）。"""
        return self._activate_time_columns()

    def _restore_trigger_focus(self) -> None:
        """把键盘焦点归还给触发器 Input（面板关闭 / ESC 路径）。"""
        input_field = self._trigger_input
        if input_field is None:
            return
        root = self.get_root_window()
        focus_manager = getattr(root, "focus_manager", None) if root is not None else None
        if focus_manager is not None:
            focus_manager.request_focus(input_field)

    # ---- 时间列面板（TimePicker / DatePicker show_time 共用）----

    def _panel_time_columns(self) -> Sequence[object]:
        """当前时间面板的列（面板未打开 / 非时间面板时为空）。"""
        panel = getattr(self, "_time_panel", None)
        columns = getattr(panel, "columns", None) if panel is not None else None
        return tuple(columns or ())

    def _navigate_time_columns(self, key: str) -> bool:
        """↑↓ 切换当前列取值（与点击行同源），←→ 切换列焦点。"""
        columns = self._panel_time_columns()
        if not columns:
            return False
        count = len(columns)
        column_index = max(0, min(count - 1, int(self._kbd_time_column)))
        if key in ("ArrowLeft", "ArrowRight"):
            step = -1 if key == "ArrowLeft" else 1
            self._kbd_time_column = (column_index + step) % count
            return True
        column = columns[column_index]
        values = list(getattr(column, "_values", ()) or ())
        if not values:
            return True
        selected = getattr(column, "_selected", values[0])
        try:
            value_index = values.index(selected)
        except ValueError:
            value_index = 0
        target_index = max(0, min(len(values) - 1, value_index + (1 if key == "ArrowDown" else -1)))
        if target_index == value_index:
            return True
        pick = getattr(column, "_pick", None)
        if pick is None:
            return False
        # 复用列点击路径（写 TimePanel.value + 触发既有 on_change）
        pick(values[target_index])
        self.request_repaint()
        return True

    def _activate_time_columns(self) -> bool:
        """Enter：提交当前时间草稿并关闭面板（等价 footer“确定”/点选即关闭）。"""
        if not self._panel_time_columns():
            return False
        self._confirm_panel()
        self._hide_panel()
        return True

    def _handle_focus_out(self, event):
        if self._panel_visible:
            self._cancel_panel_draft()
            self._hide_panel()
        else:
            self._commit_edit()

    # ==================== 布局与渲染 ====================

    def get_preferred_size(self) -> Tuple[float, float]:
        return (self._trigger_width(), self.effective_height)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))
        if self._trigger_input is not None:
            trigger_h = self.effective_height
            self._trigger_input.layout(BoxConstraints.tight(self.width, trigger_h))
            self._trigger_input.set_bounds_internal(0, 0, self.width, trigger_h)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        # F-PK-01 去重（决策②焦点 P1）：焦点环不再由 Picker 自绘。触发器本身就是
        # Input，它的 activeShadow（antd 等价：2px 10% 扩散环 + error/warning 语义色）
        # 是唯一绘制点；此前 Picker 再叠一层 25 alpha（error 15）环导致聚焦时实际
        # ≈19% 且状态色不对称。Input 的 paint_bounds 已按环外扩，Picker 自身不再有
        # 环外扩，故无需重写 paint_bounds。
        self._sync_trigger_state_colors()
        if self._trigger_input is not None:
            self._trigger_input.paint(context)
        self._render_clear_button(context)

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        abs_x, abs_y = self.get_absolute_position()
        return (
            abs_x <= window_mouse_x < abs_x + self.width
            and abs_y <= window_mouse_y < abs_y + self.effective_height
        )
