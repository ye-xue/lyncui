"""InputNumber 数字输入框（步进器 + min/max/step/precision + formatter/parser）。

组合式实现：内部复用 Input（文本编辑 / IME / 前缀后缀 / size / variant），
InputNumber 在其右侧绘制步进按钮并在捕获阶段拦截按钮点击。
步进按钮对齐 antd：默认隐藏，悬停或聚焦时贴右边框显示；槽位**固定保留**，
显隐只走绘制期 opacity 淡入淡出（不再逐次改槽宽，消除布局跳动）。
"""

from typing import Any, Callable, Optional, Tuple, Union

from ...core import Rect
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import input_number_metrics, resolve_component_tokens
from ..core import BoxConstraints, Component
from ..enums import ComponentSize, InputVariant, ValidateStatus
from ..layouts import Row, SizedBox
from ..motion import MotionValue, dispose_motion_values, revive_motion_values
from .input import Input

__all__ = ["InputNumber"]


class InputNumber(Component):
    """数字输入框。

    用法::

        InputNumber(value=3, min=0, max=10, step=1, precision=0)
        InputNumber(value=1234.5, formatter=lambda s: f"{float(s):,.2f}", parser=lambda s: s.replace(",", ""))
    """

    #: 步进按钮淡入淡出进度（绘制期 opacity；只 request_repaint，不改槽宽）
    _stepper_fade: MotionValue

    def __init__(
        self,
        value: Optional[float] = None,
        min: Optional[float] = None,
        max: Optional[float] = None,
        step: float = 1,
        precision: Optional[int] = None,
        formatter: Optional[Callable[[str], str]] = None,
        parser: Optional[Callable[[str], Any]] = None,
        placeholder: str = "",
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        variant: Union[InputVariant, str] = InputVariant.OUTLINED,
        height: Optional[int] = None,
        font_size: Optional[int] = None,
        status: Optional[Union[ValidateStatus, str]] = None,
        disabled: bool = False,
        read_only: bool = False,
        controls: bool = True,
        prefix: Optional[Component] = None,
        suffix: Optional[Component] = None,
        on_change: Optional[Callable[[Optional[float]], None]] = None,
        **kwargs,
    ):
        """
        Args:
            value: 当前数值（None 表示空）
            min: 最小值（None 不限制）
            max: 最大值（None 不限制）
            step: 步进（> 0）
            precision: 小数位数（None 保留输入精度）
            formatter: 显示格式化 ``fn(numeric_str) -> display_str``（如千分位/金额）
            parser: 输入解析 ``fn(input_str) -> numeric_str``（与 formatter 配对）
            placeholder: 占位文本
            size: 尺寸档位（与 Input 一致）
            variant: 外观变体（与 Input 一致）
            height: 高度（None 使用 size 档位）
            font_size: 字号（None 使用 size 档位）
            status: 校验反馈状态（error / warning）
            disabled: 是否禁用
            read_only: 是否只读
            controls: 是否启用步进按钮（默认悬停/聚焦时显示，禁用与只读时不显示）
            prefix: 前缀组件（与 Input 一致）
            suffix: 后缀组件（显示在步进按钮左侧）
            on_change: 数值变化回调（用户输入/步进触发）
        """
        super().__init__(**kwargs)

        if step <= 0:
            raise ValueError("InputNumber.step 必须大于 0")
        if min is not None and max is not None and min > max:
            raise ValueError("InputNumber.min 不能大于 max")
        if precision is not None and precision < 0:
            raise ValueError("InputNumber.precision 不能小于 0")

        self._min = min
        self._max = max
        self._step = float(step)
        self._precision = precision
        self._formatter = formatter
        self._parser = parser
        self._controls = bool(controls)
        self._value: Optional[float] = self._normalize(value)
        self._on_change = on_change
        self._hovered = False
        self._stepper_hovered = -1  # -1 none / 0 up / 1 down
        self._stepper_spacer: Optional[SizedBox] = None
        self._suffix_state: Optional[Tuple[bool, int]] = None
        self._suffix_component = suffix
        # 步进按钮显隐动效（绘制期 opacity）：无窗口 / 动效关闭 / duration=0 时
        # MotionValue 直接跳终值；动画帧只 request_repaint，不改槽宽 → 无布局跳动。
        self._stepper_fade = MotionValue(self, initial=0.0, duration="base")
        self._motion_values = [self._stepper_fade]

        self._input = Input(
            placeholder=placeholder,
            size=self.convert_enum(size, ComponentSize),
            variant=self.convert_enum(variant, InputVariant),
            height=height,
            font_size=font_size,
            status=self.convert_enum(status, ValidateStatus) if status is not None else None,
            disabled=disabled,
            read_only=read_only,
            prefix=prefix,
            on_change=self._handle_text_change,
            on_press_enter=self._commit,
            on_blur=self._commit,
        )
        self.add_child(self._input)
        # 记录用户高度意图（读取走 preferred_height；布局仍以内部 Input 生效高度为准）
        self.preferred_height = height
        self._sync_suffix()
        self._sync_display()

        # 捕获阶段拦截步进按钮点击（阻止 Input 定位光标/抢焦点）
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down_capture, capture=True)
        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        # 必须用目标阶段：捕获阶段会把子组件（Input/suffix）自身的 LEAVE 也转发进来，
        # 鼠标在输入框内部移动时会误将整个 InputNumber 判定为"已移出"
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        # 聚焦态同样显示步进按钮，聚焦变化时同步 suffix 让位槽位
        self._input.on(EventType.FOCUS_IN, self._handle_input_focus_change)
        self._input.on(EventType.FOCUS_OUT, self._handle_input_focus_change)

    # ==================== 公开属性 ====================

    @property
    def placeholder(self) -> str:
        """占位文本（代理内部 Input，运行期可替换）。"""
        return self._input.placeholder

    @placeholder.setter
    def placeholder(self, value: str):
        self._input.placeholder = value

    @property
    def font_size(self) -> Optional[int]:
        """字号（代理内部 Input；None 使用 size 档位）。"""
        return self._input.font_size

    @font_size.setter
    def font_size(self, value: Optional[int]):
        self._input.font_size = value

    @property
    def value(self) -> Optional[float]:
        return self._value

    @value.setter
    def value(self, value: Optional[float]):
        normalized = self._normalize(value)
        if normalized == self._value:
            self._sync_display()
            return
        self._value = normalized
        self._sync_display()

    @property
    def min(self) -> Optional[float]:
        return self._min

    @min.setter
    def min(self, value: Optional[float]):
        if value is not None and self._max is not None and value > self._max:
            raise ValueError("InputNumber.min 不能大于 max")
        self._min = value
        self.value = self._value

    @property
    def max(self) -> Optional[float]:
        return self._max

    @max.setter
    def max(self, value: Optional[float]):
        if value is not None and self._min is not None and value < self._min:
            raise ValueError("InputNumber.max 不能小于 min")
        self._max = value
        self.value = self._value

    @property
    def step(self) -> float:
        return self._step

    @step.setter
    def step(self, value: float):
        if value <= 0:
            raise ValueError("InputNumber.step 必须大于 0")
        self._step = float(value)

    @property
    def precision(self) -> Optional[int]:
        return self._precision

    @precision.setter
    def precision(self, value: Optional[int]):
        if value is not None and value < 0:
            raise ValueError("InputNumber.precision 不能小于 0")
        self._precision = value
        self.value = self._value

    @property
    def formatter(self) -> Optional[Callable[[str], str]]:
        return self._formatter

    @formatter.setter
    def formatter(self, value: Optional[Callable[[str], str]]):
        self._formatter = value
        self._sync_display()

    @property
    def parser(self) -> Optional[Callable[[str], object]]:
        return self._parser

    @parser.setter
    def parser(self, value: Optional[Callable[[str], object]]):
        self._parser = value

    @property
    def on_change(self) -> Optional[Callable[[Optional[float]], None]]:
        return self._on_change

    @on_change.setter
    def on_change(self, value: Optional[Callable[[Optional[float]], None]]):
        self._on_change = value

    @property
    def size(self) -> ComponentSize:
        return self._input.size

    @size.setter
    def size(self, value: Union[ComponentSize, str]):
        self._input.size = self.convert_enum(value, ComponentSize)
        self.request_layout()

    @property
    def variant(self) -> InputVariant:
        return self._input.variant

    @variant.setter
    def variant(self, value: Union[InputVariant, str]):
        self._input.variant = self.convert_enum(value, InputVariant)
        self.request_repaint()

    @property
    def status(self) -> Optional[ValidateStatus]:
        return self._input.status

    @status.setter
    def status(self, value: Optional[Union[ValidateStatus, str]]):
        self._input.status = self.convert_enum(value, ValidateStatus) if value is not None else None

    @property
    def disabled(self) -> bool:
        return self._input.disabled

    @disabled.setter
    def disabled(self, value: bool):
        if self._input.disabled == value:
            return
        self._input.disabled = value
        self._sync_suffix()
        self.request_layout()
        self.request_repaint()

    @property
    def read_only(self) -> bool:
        return self._input.read_only

    @read_only.setter
    def read_only(self, value: bool):
        if self._input.read_only == value:
            return
        self._input.read_only = value
        self._sync_suffix()
        self.request_layout()

    @property
    def controls(self) -> bool:
        return self._controls

    @controls.setter
    def controls(self, value: bool):
        value = bool(value)
        if self._controls == value:
            return
        self._controls = value
        self._stepper_hovered = -1
        self._sync_suffix()
        self.request_layout()

    @property
    def prefix(self) -> Optional[Component]:
        return self._input.prefix

    @prefix.setter
    def prefix(self, value: Optional[Component]):
        self._input.prefix = value

    @property
    def suffix(self) -> Optional[Component]:
        return self._suffix_component

    @suffix.setter
    def suffix(self, value: Optional[Component]):
        self._suffix_component = value
        self._sync_suffix()

    @property
    def effective_height(self) -> int:
        return self._input.effective_height

    # ==================== 数值处理 ====================

    def _normalize(self, value: Optional[float]) -> Optional[float]:
        if value is None:
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"InputNumber.value 必须是数字，收到 {value!r}") from None
        if number != number or number in (float("inf"), float("-inf")):
            raise ValueError("InputNumber.value 必须是有限数字")
        if self._precision is not None:
            number = round(number, self._precision)
        if self._min is not None:
            number = max(number, self._min)
        if self._max is not None:
            number = min(number, self._max)
        return number

    def _numeric_text(self, value: float) -> str:
        if self._precision is not None:
            return f"{value:.{self._precision}f}"
        if float(value).is_integer():
            return str(int(value))
        return f"{value:.10g}"

    def _display_text(self, value: Optional[float]) -> str:
        if value is None:
            return ""
        text = self._numeric_text(value)
        if self._formatter is not None:
            try:
                return str(self._formatter(text))
            except Exception:
                from ...core.logger import logger

                logger.warning("[InputNumber] formatter 异常", exc_info=True)
        return text

    def _sync_display(self) -> None:
        text = self._display_text(self._value)
        if self._input.value != text:
            self._input.value = text
        self.request_repaint()

    def _parse_text(self, text: str) -> Optional[float]:
        raw: object = text.strip()
        if not raw:
            return None
        if self._parser is not None:
            try:
                raw = self._parser(str(raw))
            except Exception:
                from ...core.logger import logger

                logger.warning("[InputNumber] parser 异常", exc_info=True)
                return None
        if raw is None or str(raw).strip() == "":
            return None
        try:
            number = float(str(raw))
        except ValueError:
            return None
        if number != number or number in (float("inf"), float("-inf")):
            return None
        return number

    def _handle_text_change(self, text: str):
        parsed = self._parse_text(text)
        if parsed is None:
            if not text.strip():
                if self._value is not None:
                    self._value = None
                    self._emit_change()
            return
        if self._precision is not None:
            parsed = round(parsed, self._precision)
        if parsed != self._value:
            self._value = parsed
            self._emit_change()

    def _commit(self, event=None):
        if self._value is None:
            self._input.value = ""
            return
        clamped = self._normalize(self._value)
        changed = clamped != self._value
        self._value = clamped
        self._sync_display()
        if changed:
            self._emit_change()

    def _emit_change(self):
        if self._on_change is not None:
            self._on_change(self._value)
        self.request_repaint()

    def step_up(self):
        self._step_by(1)

    def step_down(self):
        self._step_by(-1)

    def _step_by(self, direction: int):
        if self.disabled or self.read_only:
            return
        base = self._value if self._value is not None else 0.0
        next_value = base + direction * self._step
        next_value = round(next_value, 10)
        if self._precision is not None:
            next_value = round(next_value, self._precision)
        if self._min is not None:
            next_value = max(next_value, self._min)
        if self._max is not None:
            next_value = min(next_value, self._max)
        if next_value == self._value:
            return
        self._value = next_value
        self._sync_display()
        self._emit_change()

    def _can_step(self, direction: int) -> bool:
        if self.disabled or self.read_only:
            return False
        if direction > 0 and self._max is not None and self._value is not None:
            return self._value < self._max
        if direction < 0 and self._min is not None and self._value is not None:
            return self._value > self._min
        return True

    # ==================== 步进按钮 ====================

    def _stepper_width(self) -> float:
        """步进按钮宽度（渲染 / 命中 / 槽位计算时读 metrics，不缓存）。"""
        return float(input_number_metrics()["stepper_width"])

    def _sync_suffix(self) -> None:
        suffix = self._suffix_component
        steppable = self._controls and not self.disabled and not self.read_only
        state = (steppable, id(suffix))
        if state == self._suffix_state:
            self._sync_stepper_fade()
            return
        self._suffix_state = state
        self._stepper_spacer = None
        if not steppable:
            # 步进按钮不会出现时不预留槽位（对齐 antd 禁用/只读隐藏 handler-wrap）
            self._input.suffix = suffix
            self._sync_stepper_fade()
            return
        children = [suffix] if suffix is not None else []
        # 固定槽位：无论步进按钮当前是否可见都保留宽度，显隐只改绘制期 opacity
        spacer = SizedBox(width=int(self._stepper_width()))
        children.append(spacer)
        self._stepper_spacer = spacer
        self._input.suffix = Row(children=children, spacing=0, main_axis_size="min", cross_axis_align="center")
        self._sync_stepper_fade()

    def _sync_stepper_fade(self) -> None:
        """同步步进按钮淡入淡出目标（绘制期 opacity，不触发布局）。

        槽位固定后显隐不再改 ``SizedBox.preferred_width``：动画帧只有
        ``request_repaint()``（AGENTS §8.7 / 审计批次 2 InputNumber）。
        """
        if not self._controls or self.disabled or self.read_only:
            # 不可步进时直接落 0（禁用 / 只读不播放消失动画）
            self._stepper_fade.snap_to(0.0)
            return
        self._stepper_fade.set_target(1.0 if self._stepper_visible else 0.0)

    @property
    def _stepper_visible(self) -> bool:
        """步进按钮是否可见（对齐 antd：默认隐藏，悬停或聚焦时显示；禁用/只读不显示）。"""
        if not self._controls or self.disabled or self.read_only:
            return False
        return self._hovered or self._input.focused

    def _stepper_rects(self) -> Tuple[Tuple[float, float, float, float], Tuple[float, float, float, float]]:
        """步进按钮矩形（贴右边框，位于上下边框内侧）。"""
        stepper_width = self._stepper_width()
        x = self.width - stepper_width
        top = 1.0
        half = (self.height - 2) / 2
        return ((x, top, stepper_width, half), (x, top + half, stepper_width, half))

    def _stepper_hit_rects(self) -> Tuple[Tuple[float, float, float, float], ...]:
        """步进按钮命中矩形：视觉矩形以中心外扩到 ≥24×24（视觉 / 布局不变）。

        审计 F-INN-01：视觉 22×15 不足最小命中 24×24；绘制仍用
        :meth:`_stepper_rects`，命中经 :func:`expand_hit_rect` 外扩。两按钮
        上下相邻（各 15 高），外扩后必然重叠，命中归属见 :meth:`_hit_stepper`。
        """
        return tuple(expand_hit_rect(x, y, w, h) for x, y, w, h in self._stepper_rects())

    def _hit_stepper(self, lx: float, ly: float) -> int:
        """步进按钮命中（视觉 22×15 → 外扩 ≥24×24；disabled / read_only 不响应）。

        视觉矩形优先（视觉内点击语义与旧实现一致），外扩区重叠时按视觉中心
        最近归属，避免上下按钮交界处把步进方向判反。命中矩形以视觉中心对称
        外扩（22×15 → 24×24），可能越过布局矩形；点击经 ``find_component_at``
        的布局矩形守卫不可达组件外，不影响实际派发。浮点比较不做 ``int()``
        截断。
        """
        if not self._controls or self.disabled or self.read_only:
            return -1
        visual = self._stepper_rects()
        # 1) 视觉矩形优先：保持既有步进点击语义（含边界，与旧实现一致）
        for index, (x, y, w, h) in enumerate(visual):
            if x <= lx <= x + w and y <= ly <= y + h:
                return index
        # 2) 外扩命中区：重叠时按视觉中心最近归属
        best_index = -1
        best_distance: Optional[float] = None
        for index, hit in enumerate(self._stepper_hit_rects()):
            if not contains_hit(hit, lx, ly):
                continue
            x, y, w, h = visual[index]
            distance = (lx - (x + w / 2.0)) ** 2 + (ly - (y + h / 2.0)) ** 2
            if best_distance is None or distance < best_distance:
                best_index, best_distance = index, distance
        return best_index

    def _handle_mouse_down_capture(self, event):
        if not hasattr(event, "mouse") or not event.mouse:
            return
        index = self._hit_stepper(event.local_x, event.local_y)
        if index < 0:
            return
        if index == 0:
            self.step_up()
        else:
            self.step_down()
        event.stop_propagation()

    def _handle_mouse_enter(self, event):
        if self._hovered:
            return
        self._hovered = True
        self._sync_stepper_fade()
        self.request_repaint()

    def _handle_mouse_move(self, event):
        if not hasattr(event, "mouse") or not event.mouse:
            return
        index = self._hit_stepper(event.local_x, event.local_y)
        if index != self._stepper_hovered:
            self._stepper_hovered = index
            self.request_repaint()
        if index >= 0:
            self.set_cursor(CursorType.HAND if self._can_step(1 if index == 0 else -1) else CursorType.NO)

    def _handle_mouse_leave(self, event):
        if not self._hovered and self._stepper_hovered == -1:
            return
        self._hovered = False
        self._stepper_hovered = -1
        self._sync_stepper_fade()
        self.request_repaint()

    def _handle_input_focus_change(self, event=None):
        self._sync_stepper_fade()
        self.request_repaint()

    # ==================== 布局 / 渲染 ====================

    def get_preferred_size(self) -> Tuple[float, float]:
        width = float(resolve_component_tokens("InputNumber", self._input.size)["control_width"])
        return (width, float(self._input.effective_height))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))
        tokens = resolve_component_tokens("InputNumber", self._input.size)
        self._input.set_state_backgrounds(hover_bg=tokens["hover_bg"], active_bg=tokens["active_bg"])
        self._input.layout(BoxConstraints.tight(self.width, self.height))
        self._input.set_bounds_internal(0, 0, self.width, self.height)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        # ThemeScope can resolve a different theme without calling the host's layout hook;
        # draw-time refresh keeps normal/hover/active backgrounds from the InputNumber namespace.
        tokens = resolve_component_tokens("InputNumber", self._input.size)
        self._input.set_state_backgrounds(hover_bg=tokens["hover_bg"], active_bg=tokens["active_bg"])
        self._input.paint(context)
        if not self._controls or self.disabled or self.read_only:
            return
        # 绘制期 fade：槽位固定，显隐只改 opacity（分层渲染逐帧 request_repaint 由
        # MotionValue 上报；动画帧绝不 request_layout，AGENTS §8.7）。
        progress = float(self._stepper_fade.value)
        if progress <= 0.0 and not self._stepper_visible:
            return
        faded = progress < 1.0
        if faded:
            context.save()
            context.set_opacity(progress)
        try:
            t = theme_manager.current_theme
            metrics = input_number_metrics()
            x, y, w, h = self._stepper_rects()[0]
            wrap_w = max(0.0, self.width - x - 1)  # 右侧留出 1px 边框
            wrap_h = max(0.0, self.height - 2)
            if self.variant != InputVariant.BORDERLESS:
                # antd：handler-wrap 背景 handleBg
                # + 左侧竖线与上下分隔线 handleBorderColor
                wrap_bg = tokens["handle_bg"]
                context.draw_rectangle(
                    Rect(x, y, wrap_w, wrap_h),
                    fill_color=wrap_bg,
                    radius=max(0.0, self._input.border_radius - 1),
                )
                border_color = tokens["handle_border_color"]
                context.draw_line(x, y, x, y + wrap_h, border_color, 1)
                context.draw_line(x, y + wrap_h / 2, x + wrap_w, y + wrap_h / 2, border_color, 1)
            half = float(metrics["handle_font_size"]) / 2
            for index, (rx, ry, rw, rh) in enumerate(self._stepper_rects()):
                enabled = self._can_step(1 if index == 0 else -1)
                if index == self._stepper_hovered and enabled:
                    context.draw_rectangle(
                        Rect(rx, ry, rw, rh), fill_color=tokens["handle_active_bg"]
                    )
                if not enabled:
                    color = t.text_disabled
                elif index == self._stepper_hovered:
                    color = tokens["handle_hover_color"]
                else:
                    color = t.text_tertiary
                cx = rx + rw / 2
                cy = ry + rh / 2
                if index == 0:
                    points = [(cx - half, cy + 2), (cx + half, cy + 2), (cx, cy - 2)]
                else:
                    points = [(cx - half, cy - 2), (cx + half, cy - 2), (cx, cy + 2)]
                context.draw_polygon(points, fill_color=color)
        finally:
            if faded:
                context.restore()

    def on_mount(self):
        """挂载时接回步进按钮淡入动画（复用同一实例再挂载：Card / Alert 主题重建）。"""
        super().on_mount()
        revive_motion_values(self)

    def on_unmount(self):
        dispose_motion_values(self)
        super().on_unmount()

    def find_component_at(self, x: float, y: float):
        if not self.visible or not self.contains_point(x, y):
            return None
        # Input 仍是文本编辑目标；步进按钮通过捕获阶段拦截
        child = self._input
        if child.contains_point(x, y):
            result = child.find_component_at(x, y)
            if result is not None:
                return result
        return self
