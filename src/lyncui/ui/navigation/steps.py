"""
Steps 步骤条组件
引导用户按照流程完成任务的分步导航条
"""

from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple, Union

from ...core import Font, Rect
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._focus_ring import FocusableMixin, focus_ring_bounds
from .._metrics import resolve_component_tokens, steps_metrics
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import StepsOrientation


@dataclass
class StepItem:
    """步骤项

    ``status`` 覆盖该步骤的推导状态（antd ``Item.status``）：
    ``wait`` / ``process`` / ``finish`` / ``error``；空串 = 按 ``current`` 推导。
    """

    title: str
    content: str = ""
    icon: str = ""
    status: str = ""


#: 公开状态字符串 → 内部渲染状态（antd Steps status 取值）
_STEP_STATUS_MAP = {
    "wait": "waiting",
    "waiting": "waiting",
    "process": "active",
    "active": "active",
    "finish": "finished",
    "finished": "finished",
    "error": "error",
}


class Steps(FocusableMixin, Component):
    """
    步骤条组件

    特性：
    - 支持水平/垂直方向
    - 支持三种状态（等待/进行中/已完成）
    - 支持描述文字
    - 支持点击切换步骤（仅配置 ``on_change`` 时可点击；未配置时为纯展示，
      不切换 / 不抢焦点 / 不显示 HAND 光标与 hover 反馈，F-NAV-27 相邻）

    用法：
        Steps(
            items=[
                StepItem("步骤1", "描述1"),
                StepItem("步骤2", "描述2"),
                StepItem("步骤3", "描述3"),
            ],
            current=1,
        )

    """

    # ── 声明式属性（reactive_attr）──
    orientation = reactive_attr(default=StepsOrientation.HORIZONTAL, invalidates="layout", enum=StepsOrientation)

    # items/current/status 保留手写 property：setter 含列表归一化 / 值钳制 / 校验
    _status: Optional[str]

    @property
    def status(self) -> Optional[str]:
        """当前步骤的状态覆盖（None = 按 ``current`` 推导；antd ``Steps.status``）。

        支持 ``wait`` / ``process`` / ``finish`` / ``error``；只影响当前步骤，
        其余步骤仍按 ``current`` 推导。逐项状态用 ``StepItem.status``。
        """
        return self._status

    @status.setter
    def status(self, value: Optional[str]):
        if value is None:
            converted = None
        else:
            normalized = str(value).strip().lower()
            if normalized not in _STEP_STATUS_MAP:
                raise ValueError(
                    f"Steps.status 只接受 None / wait / process / finish / error，收到 {value!r}"
                )
            converted = normalized
        if getattr(self, "_status", None) == converted:
            return
        self._status = converted
        self.request_repaint()

    # items/current 保留手写 property：setter 含列表归一化 / 值钳制

    @property
    def items(self) -> List["StepItem"]:
        return self._items

    @items.setter
    def items(self, value):
        new_items = value or []
        if getattr(self, "_items", None) is new_items:
            return
        self._items = new_items
        # 列表变短时 current 必须同步钳制，否则索引越界 / 渲染无激活步骤
        current = getattr(self, "_current", 0)
        if new_items:
            self._current = max(0, min(current, len(new_items) - 1))
        else:
            self._current = 0
        self.request_layout()
        self.request_repaint()

    @property
    def on_change(self):
        return self._on_change

    @on_change.setter
    def on_change(self, value):
        self._on_change = value

    @property
    def current(self) -> int:
        return self._current

    @current.setter
    def current(self, value: int):
        if self._items:
            converted = max(0, min(int(value), len(self._items) - 1))
        else:
            converted = max(0, int(value))
        if getattr(self, "_current", None) == converted:
            return
        self._current = converted
        self.request_repaint()

    def __init__(
        self,
        items: Optional[List[StepItem]] = None,
        current: int = 0,
        orientation: Union[StepsOrientation, str] = StepsOrientation.HORIZONTAL,
        status: Optional[str] = None,
        on_change: Optional[Callable[[int], None]] = None,
        **kwargs,
    ):
        """
        Args:
            items: 步骤项列表（None 表示空列表）
            current: 当前步骤索引
            orientation: 步骤条方向（horizontal / vertical）
            status: 当前步骤状态覆盖（wait / process / finish / error；None = 推导）
            on_change: 用户/命令切换且实际变化时的回调，接收当前索引；
                提供后步骤可点击，hover 时标题显示 primary 反馈（F-NAV-27）；
                未提供时组件为纯展示：点击不切换、不请求焦点、光标保持箭头
            **kwargs: 基类 Component 参数（如 key, id, on_click 等）
        """
        super().__init__(**kwargs)

        # 纯内部状态（无 property）
        self._hovered_step = -1
        self._items = items or []
        self._on_change = on_change
        # status setter 相等守卫读取 _status：super 后、首次赋值前初始化
        self._status = None
        # 键盘焦点索引（roving focus；首次获得焦点时对齐当前步骤）
        self._focus_index = 0

        self.current = current
        self.orientation = self.convert_enum(orientation, StepsOrientation)
        self.status = status

        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)

        # 焦点：注册 FocusManager + 焦点环（FocusableMixin）；方向键移动焦点步骤，
        # Enter / Space 切换步骤（F-NAV-05）。
        self._init_focusable()
        self.on(EventType.KEY_DOWN, self._handle_key_down)
        self.on(EventType.FOCUS_IN, self._on_focus_in)
        self.on(EventType.FOCUS_OUT, self._on_focus_out)

    # ==================== 焦点 / 键盘 ====================

    def _step_circle_rect(self, index: int) -> Optional[Tuple[float, float, float, float]]:
        """步骤圆点的视觉矩形（局部坐标；焦点环与命中区共用几何）。"""
        if not (0 <= index < len(self._items)):
            return None
        metrics = steps_metrics()
        radius = float(metrics["circle_radius"])
        circle_gap = float(metrics["circle_gap"])
        if self.orientation == StepsOrientation.HORIZONTAL:
            step_w = self.width / max(len(self._items), 1)
            cx = step_w * index + step_w / 2
            cy = radius + circle_gap
        else:
            step_h = float(metrics["step_height"])
            cx = radius + circle_gap
            cy = step_h * index + radius + circle_gap
        return (cx - radius, cy - radius, radius * 2, radius * 2)

    def _sync_focus_index(self) -> None:
        """把焦点索引钳制到有效步骤：无效时回落到当前步骤。"""
        if not self._items:
            self._focus_index = 0
            return
        self._focus_index = max(0, min(int(self._focus_index), len(self._items) - 1))

    def _on_focus_in(self, event=None) -> None:
        if not self._items:
            return
        if not (0 <= self._focus_index < len(self._items)):
            self._focus_index = self._current
        self.request_repaint()

    def _on_focus_out(self, event=None) -> None:
        self.request_repaint()

    def _move_focus(self, step: int) -> None:
        n = len(self._items)
        if n == 0:
            return
        self._sync_focus_index()
        self._focus_index = (self._focus_index + step) % n
        self.request_repaint()

    def _handle_key_down(self, event) -> None:
        """键盘导航：方向键移动焦点并切换步骤（自动激活），Enter / Space 激活
        焦点步骤（重复确认幂等，F-NAV-05）。

        与点击闸门一致（用户 2026-12-02 确认「无 ``on_change`` 不可点击」）：仅当
        存在 ``on_change`` 且未禁用时才切换 ``current``；显示型 Steps 仍可用方向键
        移动焦点环（可访问性），但不改变当前步骤。
        """
        if event.target is not self or self.disabled or not self.is_focused():
            return
        key = getattr(event, "key", None)
        if key is None:
            return
        name = key.key_name
        handled = True
        if name in ("ArrowLeft", "ArrowUp"):
            self._move_focus(-1)
            self._activate_focus_step()
        elif name in ("ArrowRight", "ArrowDown"):
            self._move_focus(1)
            self._activate_focus_step()
        elif name in ("Enter", "Space"):
            self._sync_focus_index()
            self._activate_focus_step()
        elif name == "Home":
            self._focus_index = 0
            self._activate_focus_step()
        elif name == "End":
            self._focus_index = max(0, len(self._items) - 1)
            self._activate_focus_step()
        else:
            handled = False
        if handled:
            event.stop_propagation()

    def _activate_focus_step(self) -> None:
        """键盘激活焦点步骤：与点击共用「存在 on_change 且未禁用」闸门。"""
        if not self._hover_feedback_enabled:
            return
        self._set_current(self._focus_index)

    def _paint_focus_ring(self, context: IGraphicsContext) -> None:
        """在焦点步骤圆点处绘制统一焦点环（仅聚焦时，绘制期属性）。"""
        if self.disabled or not self.is_focused():
            return
        self._sync_focus_index()
        rect = self._step_circle_rect(self._focus_index)
        if rect is None:
            return
        x, y, w, h = rect
        self.paint_focus_ring(
            context,
            Rect(x, y, w, h),
            radius=max(w, h) / 2,
            border_width=theme_manager.current_theme.line_width,
        )

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环外扩（AGENTS §18，视觉外扩不扩大命中）。"""
        return focus_ring_bounds(self.width, self.height)

    def _get_step_status(self, index: int) -> str:
        """步骤状态：``StepItem.status`` > ``Steps.status``（仅当前步）> current 推导。"""
        if 0 <= index < len(self._items):
            item_status = str(getattr(self._items[index], "status", "") or "").strip().lower()
            if item_status:
                mapped = _STEP_STATUS_MAP.get(item_status)
                if mapped is None:
                    raise ValueError(
                        f"StepItem.status 只接受 wait / process / finish / error，收到 {item_status!r}"
                    )
                return mapped
        if self._status is not None and index == self._current:
            return _STEP_STATUS_MAP[self._status]
        if index < self._current:
            return "finished"
        elif index == self._current:
            return "active"
        else:
            return "waiting"

    @property
    def _hover_feedback_enabled(self) -> bool:
        """是否可交互：仅配置了 ``on_change`` 且未禁用（F-NAV-27）。

        同一闸门同时控制 hover 标题反馈、HAND 光标与点击切换：无回调的 Steps
        是纯展示组件，点击不得切换 / 抢焦点（审计「无 on_change 点击仍切换」）。
        """
        return self._on_change is not None and not self.disabled

    def _handle_mouse_move(self, event):
        if not hasattr(event, "mouse") or not event.mouse:
            return
        # 不可点击（无 on_change / disabled）：不留 hover 状态、光标保持箭头
        if not self._hover_feedback_enabled:
            if self._hovered_step != -1:
                self._hovered_step = -1
                self.request_repaint()
            self.set_cursor(CursorType.ARROW)
            return
        local_x, local_y = event.local_x, event.local_y
        step_h = float(steps_metrics()["step_height"])
        step_w = (
            self.width / max(len(self._items), 1)
            if self.orientation == StepsOrientation.HORIZONTAL
            else self.width
        )
        found = -1
        if self.orientation == StepsOrientation.HORIZONTAL:
            idx = int(local_x / step_w)
            if 0 <= idx < len(self._items):
                found = idx
        else:
            idx = int(local_y / step_h)
            if 0 <= idx < len(self._items):
                found = idx
        if found != self._hovered_step:
            self._hovered_step = found
            self.set_cursor(CursorType.HAND if found >= 0 else CursorType.ARROW)
            self.request_repaint()

    def _handle_mouse_leave(self, event):
        if self._hovered_step != -1:
            self._hovered_step = -1
            self.set_cursor(CursorType.ARROW)
            self.request_repaint()

    def _handle_mouse_down(self, event):
        # 无 on_change / disabled：纯展示，点击不切换、不请求焦点（F-NAV-27 相邻）
        if not self._hover_feedback_enabled:
            return
        if not hasattr(event, "mouse") or not event.mouse:
            return
        local_x, local_y = event.local_x, event.local_y
        # 负局部坐标先做区域守卫，不得 int() 向零截断成步骤 0（AGENTS §18）
        if local_x < 0 or local_y < 0:
            return
        if self.orientation == StepsOrientation.HORIZONTAL:
            step_w = self.width / max(len(self._items), 1)
            idx = int(local_x / step_w)
        else:
            step_h = float(steps_metrics()["step_height"])
            idx = int(local_y / step_h)
        if 0 <= idx < len(self._items):
            self._focus_index = idx
            self.request_focus()
            self._set_current(idx)

    def next(self):
        """切换到下一步"""
        n = len(self._items)
        if n == 0:
            return
        self._set_current(min(self._current + 1, n - 1))

    def prev(self):
        """切换到上一步"""
        if self._current > 0:
            idx = self._current - 1
            self._set_current(idx)

    def reset(self):
        """重置到第 0 步"""
        self._set_current(0)

    def _set_current(self, index: int):
        if self._items:
            index = max(0, min(index, len(self._items) - 1))
        else:
            index = max(0, index)
        if index == self._current:
            return
        self.current = index
        if self._on_change:
            self._on_change(index)

    def _horizontal_content_height(self) -> float:
        """水平步骤条所需高度：圆点 + 标题 +（可选）描述，按主题行高比例预留。

        ``preferred_height`` 是纯标题步骤的基线；带描述时若仍用该基线，
        描述文字下半部会超出组件高度被父容器裁切。这里按与渲染相同的
        font_size × 主题行高比例计算实际所需高度，并对组件 token 覆盖保持响应。
        """
        metrics = steps_metrics()
        if not self._items:
            return float(metrics["preferred_height"])
        tokens = resolve_component_tokens("Steps")
        theme = theme_manager.current_theme
        radius = float(metrics["circle_radius"])
        needed = (
            radius * 2
            + float(metrics["circle_gap"])
            + float(metrics["title_gap"])
            + self._line_height_for(float(tokens["title_font_size"]), float(theme.font_size_lg), float(theme.line_height_lg))
        )
        if any(item.content for item in self._items):
            needed += float(metrics["desc_gap"]) + self._line_height_for(
                float(tokens["desc_font_size"]), float(theme.font_size_base), float(theme.line_height_base)
            )
        return max(float(metrics["preferred_height"]), needed)

    @staticmethod
    def _line_height_for(font_size: float, base_font_size: float, base_line_height: float) -> float:
        if base_font_size <= 0:
            return font_size
        return font_size * base_line_height / base_font_size

    def get_preferred_size(self) -> Tuple[float, float]:
        metrics = steps_metrics()
        if self.orientation == StepsOrientation.HORIZONTAL:
            return (
                float(len(self._items) * metrics["step_width"]),
                self._horizontal_content_height(),
            )
        else:
            return (float(metrics["vertical_width"]), float(len(self._items) * metrics["step_height"]))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        # disabled 只禁交互，不覆盖语义色（AGENTS 红线 12）：状态圈仍按语义色绘制，
        # 仅把可点击 hover 反馈闸掉。antd Steps 无 disabled 变体，此处也不做整体压暗。
        if self.orientation == StepsOrientation.HORIZONTAL:
            self._render_horizontal(context)
        else:
            self._render_vertical(context)
        # focus-visible：焦点环最后绘制（绘制期属性，不触发布局）
        self._paint_focus_ring(context)

    def _render_horizontal(self, context: IGraphicsContext):
        n = len(self._items)
        if n == 0:
            return
        step_w = self.width / n
        metrics = steps_metrics()
        tokens = resolve_component_tokens("Steps")
        circle_r = float(metrics["circle_radius"])
        circle_gap = float(metrics["circle_gap"])
        title_gap = float(metrics["title_gap"])
        desc_gap = float(metrics["desc_gap"])
        line_gap = float(metrics["line_gap"])
        check_size = float(metrics["check_size"])
        number_size = float(metrics["number_size"])
        icon_slot = float(metrics["icon_slot"])
        line_width = float(tokens["line_width"])
        check_width = float(tokens["check_line_width"])
        font_num = Font(size=int(tokens["number_font_size"]), weight=int(tokens["number_weight"]))
        font_title = Font(size=int(tokens["title_font_size"]), weight=int(tokens["title_weight"]))
        font_desc = Font(size=int(tokens["desc_font_size"]), weight=int(tokens["desc_weight"]))
        font_sm = float(tokens["number_font_size"])

        # 状态语义色（F-NAV-21）：语义色只表达状态，不硬编码；finished 主色实心 +
        # ✓、active 主色描边 + 数字（不填充）、waiting 中性 fill_secondary/text_secondary
        primary_color = tokens["finish_bg"]
        active_color = tokens["active_border"]
        finish_text = tokens["finish_text"]
        wait_fill = tokens["wait_bg"]
        wait_text = tokens["wait_text"]
        pending_line = tokens["line"]
        error_color = tokens["error_border"]
        error_bg = tokens["error_bg"]
        active_bg = tokens["active_bg"]
        # F-NAV-27：仅「可点击」（存在 on_change）且未禁用时给 hover 反馈
        hovered_step = self._hovered_step if self._hover_feedback_enabled else -1

        for i, item in enumerate(self._items):
            status = self._get_step_status(i)
            cx = step_w * i + step_w / 2
            cy = circle_r + circle_gap

            circle_rect = Rect(cx - circle_r, cy - circle_r, circle_r * 2, circle_r * 2)
            # antd 6.7.2 默认 `variant="filled"`：三种状态都是**实心浅底 + 语义色内容**，无描边
            if status == "finished":
                context.draw_ellipse(circle_rect, fill_color=primary_color)
                icon_color = finish_text
            elif status == "active":
                context.draw_ellipse(circle_rect, fill_color=active_bg)
                icon_color = active_color
            elif status == "error":
                context.draw_ellipse(circle_rect, fill_color=error_bg)
                icon_color = error_color
            else:
                context.draw_ellipse(circle_rect, fill_color=wait_fill)
                icon_color = wait_text

            if item.icon:
                icon_rect = Rect(cx - icon_slot / 2, cy - font_sm / 2, icon_slot, font_sm)
                context.draw_text(item.icon, icon_rect, font_num, icon_color)
            elif status == "finished":
                context.draw_line(cx - check_size, cy, cx - 1, cy + check_size, finish_text, check_width)
                context.draw_line(cx - 1, cy + check_size, cx + check_size, cy - check_size, finish_text, check_width)
            elif status == "error":
                context.draw_line(cx - check_size, cy - check_size, cx + check_size, cy + check_size, error_color, check_width)
                context.draw_line(cx + check_size, cy - check_size, cx - check_size, cy + check_size, error_color, check_width)
            else:
                num_text = str(i + 1)
                # 数字宽度按实测文本取 max(number_size)（两位数不裁剪，F-NAV-20）
                measured_w, _measured_h = context.measure_text(num_text, font_num)
                num_w = max(number_size, measured_w)
                num_rect = Rect(cx - num_w / 2, cy - font_sm / 2, num_w, font_sm)
                context.draw_text(num_text, num_rect, font_num, icon_color)

            # antd 语义：标题各状态均为 colorText；可点击 hover 时转 primary 作为反馈
            # antd：等待步骤标题 = colorTextDescription；其余状态 = colorText
            title_color = (
                error_color
                if status == "error"
                else (
                    tokens["title_hover"]
                    if i == hovered_step
                    else (tokens["title"] if status != "wait" else tokens["wait_title"])
                )
            )
            title_w, title_h = context.measure_text(item.title, font_title)
            title_rect = Rect(cx - title_w / 2, cy + circle_r + title_gap, title_w, title_h)
            context.draw_text(item.title, title_rect, font_title, title_color)

            if item.content:
                desc_w, desc_h = context.measure_text(item.content, font_desc)
                desc_rect = Rect(
                    cx - desc_w / 2, cy + circle_r + title_gap + title_h + desc_gap, desc_w, desc_h
                )
                context.draw_text(item.content, desc_rect, font_desc, tokens["description"])

            if i < n - 1:
                line_y = cy
                line_start = cx + circle_r + line_gap
                line_end = step_w * (i + 1) + step_w / 2 - circle_r - line_gap
                line_color = primary_color if status == "finished" else pending_line
                context.draw_line(line_start, line_y, line_end, line_y, line_color, line_width)

    def _render_vertical(self, context: IGraphicsContext):
        n = len(self._items)
        if n == 0:
            return
        metrics = steps_metrics()
        tokens = resolve_component_tokens("Steps")
        step_h = float(metrics["step_height"])
        circle_r = float(metrics["circle_radius"])
        circle_gap = float(metrics["circle_gap"])
        desc_gap = float(metrics["desc_gap"])
        line_gap = float(metrics["line_gap"])
        vertical_text_gap = float(metrics["vertical_text_gap"])
        check_size = float(metrics["check_size"])
        number_size = float(metrics["number_size"])
        icon_slot = float(metrics["icon_slot"])
        line_width = float(tokens["line_width"])
        check_width = float(tokens["check_line_width"])
        font_num = Font(size=int(tokens["number_font_size"]), weight=int(tokens["number_weight"]))
        font_title = Font(size=int(tokens["title_font_size"]), weight=int(tokens["title_weight"]))
        font_desc = Font(size=int(tokens["desc_font_size"]), weight=int(tokens["desc_weight"]))
        font_sm = float(tokens["number_font_size"])

        # 状态语义色（F-NAV-21）：finished 主色实心 + ✓、active 主色描边 + 数字
        #（不填充）、waiting 中性 fill_secondary/text_secondary
        primary_color = tokens["finish_bg"]
        active_color = tokens["active_border"]
        finish_text = tokens["finish_text"]
        wait_fill = tokens["wait_bg"]
        wait_text = tokens["wait_text"]
        pending_line = tokens["line"]
        error_color = tokens["error_border"]
        error_bg = tokens["error_bg"]
        active_bg = tokens["active_bg"]
        # F-NAV-27：仅「可点击」（存在 on_change）且未禁用时给 hover 反馈
        hovered_step = self._hovered_step if self._hover_feedback_enabled else -1

        for i, item in enumerate(self._items):
            status = self._get_step_status(i)
            cx = circle_r + circle_gap
            cy = step_h * i + circle_r + circle_gap

            circle_rect = Rect(cx - circle_r, cy - circle_r, circle_r * 2, circle_r * 2)
            # antd 6.7.2 默认 `variant="filled"`：三种状态都是实心浅底 + 语义色内容
            if status == "finished":
                context.draw_ellipse(circle_rect, fill_color=primary_color)
                icon_color = finish_text
            elif status == "active":
                context.draw_ellipse(circle_rect, fill_color=active_bg)
                icon_color = active_color
            elif status == "error":
                context.draw_ellipse(circle_rect, fill_color=error_bg)
                icon_color = error_color
            else:
                context.draw_ellipse(circle_rect, fill_color=wait_fill)
                icon_color = wait_text

            if item.icon:
                icon_rect = Rect(cx - icon_slot / 2, cy - font_sm / 2, icon_slot, font_sm)
                context.draw_text(item.icon, icon_rect, font_num, icon_color)
            elif status == "finished":
                context.draw_line(cx - check_size, cy, cx - 1, cy + check_size, finish_text, check_width)
                context.draw_line(cx - 1, cy + check_size, cx + check_size, cy - check_size, finish_text, check_width)
            elif status == "error":
                context.draw_line(cx - check_size, cy - check_size, cx + check_size, cy + check_size, error_color, check_width)
                context.draw_line(cx + check_size, cy - check_size, cx - check_size, cy + check_size, error_color, check_width)
            else:
                num_text = str(i + 1)
                # 数字宽度按实测文本取 max(number_size)（两位数不裁剪，F-NAV-20）
                measured_w, _measured_h = context.measure_text(num_text, font_num)
                num_w = max(number_size, measured_w)
                num_rect = Rect(cx - num_w / 2, cy - font_sm / 2, num_w, font_sm)
                context.draw_text(num_text, num_rect, font_num, icon_color)

            # antd 语义：标题各状态均为 colorText；可点击 hover 时转 primary 作为反馈
            # antd：等待步骤标题 = colorTextDescription；其余状态 = colorText
            title_color = (
                error_color
                if status == "error"
                else (
                    tokens["title_hover"]
                    if i == hovered_step
                    else (tokens["title"] if status != "wait" else tokens["wait_title"])
                )
            )
            title_w, title_h = context.measure_text(item.title, font_title)
            title_rect = Rect(cx + circle_r + vertical_text_gap, cy - title_h / 2 - desc_gap, title_w, title_h)
            context.draw_text(item.title, title_rect, font_title, title_color)

            if item.content:
                desc_w, desc_h = context.measure_text(item.content, font_desc)
                desc_rect = Rect(
                    cx + circle_r + vertical_text_gap, cy + title_h / 2 + desc_gap, desc_w, desc_h
                )
                context.draw_text(item.content, desc_rect, font_desc, tokens["description"])

            if i < n - 1:
                line_x = cx
                line_start = cy + circle_r + line_gap
                line_end = step_h * (i + 1)
                line_color = primary_color if status == "finished" else pending_line
                context.draw_line(line_x, line_start, line_x, line_end, line_color, line_width)
