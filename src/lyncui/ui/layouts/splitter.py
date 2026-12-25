"""
Splitter 分割面板组件 - 约束驱动布局（Ant Design Splitter 风格）

面板沿主轴排列，面板之间是可拖拽的分割条：
- ``orientation="horizontal"``：面板左右排列，分割条竖直；
- ``orientation="vertical"``：面板上下排列，分割条水平。

分割条以浮层形式覆盖在面板交界处（零布局尺寸，AntD 模型）：视觉线与命中带
不占布局空间，折叠面板后相邻面板直接贴合，不会留下缝隙。

尺寸语义：
- 数字（``200``）按逻辑像素处理；
- 字符串（``"40%"`` / ``"200px"``）按百分比 / 像素处理；
- 未指定尺寸的面板等分剩余空间。

面板尺寸在容器 resize 时按比例缩放（显式 ``size=`` 的百分比 / 像素规格优先）。
折叠按钮支持常显 / 隐藏 / 悬停显示三种模式（``show_collapsible_icon``）。
轨迹与折叠箭头颜色、命中区尺寸全部来自主题 / ``ui/_metrics.py``。
"""

import math
from typing import Callable, List, Optional, Sequence, Tuple, Union

from ...core import Rect
from ...core.events import EventType, MouseInputEvent
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from .._metrics import resolve_component_tokens, splitter_metrics
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import SplitterOrientation

SizeSpec = Union[float, int, str]
IconMode = Union[bool, str]
ResizeCallback = Callable[[List[float]], None]
CollapseCallback = Callable[[List[bool], List[float]], None]

_EPSILON = 0.01


def _coerce_icon_mode(value: IconMode, *, name: str = "show_collapsible_icon") -> IconMode:
    """校验折叠图标模式：``True`` 常显 / ``False`` 隐藏 / ``"auto"`` 悬停显示。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() == "auto":
        return "auto"
    raise ValueError(f"{name} 需为 True / False / 'auto'，收到 {value!r}")


def _merge_icon_modes(modes: Sequence[IconMode]) -> IconMode:
    """合并相邻面板的图标模式（AntD 规则：任一 True → True；否则任一 auto → auto）。"""
    if any(mode is True for mode in modes):
        return True
    if any(mode == "auto" for mode in modes):
        return "auto"
    return False


def _coerce_size_spec(value: Optional[SizeSpec], *, name: str) -> Optional[Union[float, str]]:
    """校验尺寸规格并归一化：数字 / px 字符串 → float，百分比 → ``"N%"``。"""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"{name} 不接受 bool，需为非负数字或百分比字符串")
    if isinstance(value, (int, float)):
        number = float(value)
        if not math.isfinite(number) or number < 0:
            raise ValueError(f"{name} 需为有限非负数，收到 {value!r}")
        return number
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise ValueError(f"{name} 不能为空字符串")
        if text.endswith("%"):
            try:
                percent = float(text[:-1].strip())
            except ValueError as exc:
                raise ValueError(f"{name} 百分比格式无效：{value!r}") from exc
            if not math.isfinite(percent) or percent < 0:
                raise ValueError(f"{name} 需为有限非负数，收到 {value!r}")
            return f"{percent:g}%"
        if text.lower().endswith("px"):
            text = text[:-2].strip()
        try:
            number = float(text)
        except ValueError as exc:
            raise ValueError(f"{name} 格式无效：{value!r}") from exc
        if not math.isfinite(number) or number < 0:
            raise ValueError(f"{name} 需为有限非负数，收到 {value!r}")
        return number
    raise ValueError(f"{name} 需为非负数字或百分比字符串，收到 {type(value).__name__}")


def _resolve_size_spec(spec: Optional[Union[float, str]], available: float) -> Optional[float]:
    """把尺寸规格解析为逻辑像素（``None`` 表示未指定）。"""
    if spec is None:
        return None
    if isinstance(spec, str):
        return available * float(spec[:-1]) / 100.0
    return float(spec)


def _same_kind(a: Union[float, str], b: Union[float, str]) -> bool:
    return isinstance(a, str) == isinstance(b, str)


def _spec_value(spec: Union[float, str]) -> float:
    return float(spec[:-1]) if isinstance(spec, str) else float(spec)


def _validate_range(min_spec: Optional[Union[float, str]], max_spec: Optional[Union[float, str]]):
    if min_spec is None or max_spec is None:
        return
    if _same_kind(min_spec, max_spec) and _spec_value(min_spec) > _spec_value(max_spec):
        raise ValueError(f"min_size 不能大于 max_size：{min_spec!r} > {max_spec!r}")


def _clamp(value: float, low: float, high: float) -> float:
    if high < low:
        high = low
    return max(low, min(high, value))


def _chevron_points(
    cross_center: float,
    long_center: float,
    direction: str,
    size: float,
    horizontal_split: bool,
) -> Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]:
    """折叠箭头三顶点：沿分割方向指向 start / end（水平分割左右、垂直分割上下）。

    Args:
        cross_center: 分割条短轴方向的中心（竖直分割条为 x，水平分割条为 y）。
        long_center: 分割条长轴方向的中心（竖直分割条为 y，水平分割条为 x）。
    """
    half = size / 2.0
    if horizontal_split:
        # 分割条竖直：start（左面板）/ end（右面板）箭头沿水平方向指
        if direction == "start":
            return (
                (cross_center + half, long_center - half),
                (cross_center - half, long_center),
                (cross_center + half, long_center + half),
            )
        return (
            (cross_center - half, long_center - half),
            (cross_center + half, long_center),
            (cross_center - half, long_center + half),
        )

    # 分割条水平：start（上方面板）/ end（下方面板）箭头沿垂直方向指
    if direction == "start":
        return (
            (long_center - half, cross_center + half),
            (long_center, cross_center - half),
            (long_center + half, cross_center + half),
        )
    return (
        (long_center - half, cross_center - half),
        (long_center, cross_center + half),
        (long_center + half, cross_center - half),
    )


def _distribute_to_total(
    sizes: List[float],
    available: float,
    mins: List[float],
    maxs: List[float],
) -> List[float]:
    """在 [min, max] 范围内把尺寸调整到总和等于 available。"""
    count = len(sizes)
    if count == 0:
        return sizes
    if available <= _EPSILON:
        return [0.0] * count

    # mins 本身放不下：按 mins 比例压缩（无法同时满足最小尺寸）
    min_total = sum(mins)
    if min_total > available:
        factor = available / min_total if min_total > 0 else 0.0
        return [m * factor for m in mins]

    for _ in range(32):
        diff = available - sum(sizes)
        if abs(diff) <= _EPSILON:
            break
        candidates = []
        for i in range(count):
            if diff > 0 and sizes[i] < maxs[i] - _EPSILON:
                candidates.append(i)
            elif diff < 0 and sizes[i] > mins[i] + _EPSILON:
                candidates.append(i)
        if not candidates:
            break
        share = diff / len(candidates)
        for i in candidates:
            sizes[i] = _clamp(sizes[i] + share, mins[i], maxs[i])

    # 浮点收尾：把剩余误差塞进还有空间的最后一个面板
    diff = available - sum(sizes)
    if abs(diff) > _EPSILON:
        for i in reversed(range(count)):
            if diff > 0 and sizes[i] < maxs[i]:
                add = min(diff, maxs[i] - sizes[i])
                sizes[i] += add
                diff -= add
            elif diff < 0 and sizes[i] > mins[i]:
                sub = min(-diff, sizes[i] - mins[i])
                sizes[i] -= sub
                diff += sub
            if abs(diff) <= _EPSILON:
                break
    return sizes


class SplitterPanel(Component):
    """Splitter 中的单个面板。

    Args:
        child: 面板内容（单个子组件）。
        default_size: 初始尺寸（数字=逻辑像素，``"40%"``=百分比）；仅首次布局生效。
        size: 显式尺寸规格；设置后每次布局按该规格解析（百分比随容器缩放）。
        min: 最小尺寸规格（拖拽 / 布局时生效，折叠时忽略）。
        max: 最大尺寸规格。
        collapsible: 是否允许快速折叠（分割条上显示折叠箭头）。
        resizable: 是否允许通过拖拽分割条调整尺寸；相邻面板任一为 False 时分割条不可拖拽。
        show_collapsible_icon: 折叠箭头的显示模式：``True`` 常显 / ``False`` 隐藏 /
            ``"auto"`` 悬停分割条时显示（默认，与 AntD 一致）。
    """

    resizable = reactive_attr(default=True, invalidates="repaint")

    def __init__(
        self,
        child: Optional[Component] = None,
        default_size: Optional[SizeSpec] = None,
        size: Optional[SizeSpec] = None,
        min: Optional[SizeSpec] = None,
        max: Optional[SizeSpec] = None,
        collapsible: bool = False,
        resizable: bool = True,
        show_collapsible_icon: IconMode = "auto",
        key=None,
        **kwargs,
    ):
        super().__init__(key=key, **kwargs)

        # 手写 property 依赖字段：super 后、setter 前初始化
        self._collapsible = False
        self._collapsed = False
        self._show_collapsible_icon: IconMode = "auto"
        self._size_spec: Optional[Union[float, str]] = None
        self._default_size: Optional[Union[float, str]] = None
        self._min_size: Optional[Union[float, str]] = None
        self._max_size: Optional[Union[float, str]] = None
        self._size_px: float = 0.0
        self._size_initialized = False
        self._expanded_size: float = 0.0

        self.resizable = resizable
        self.collapsible = collapsible
        self.show_collapsible_icon = show_collapsible_icon
        self.min = min
        self.max = max
        self.default_size = default_size
        # getter 返回当前像素尺寸，setter 接受尺寸规格；构造期仍需走 setter 以支持响应式绑定
        self.size = size  # type: ignore[assignment]
        if child is not None:
            self.child = child

    # ==================== 属性 ====================

    @property
    def child(self) -> Optional[Component]:
        return self._children[0] if self._children else None

    @child.setter
    def child(self, value: Optional[Component]):
        if self.child is value:
            return
        self.clear_children()
        if value is not None:
            self.add_child(value)
        self.request_layout()

    @property
    def default_size(self) -> Optional[Union[float, str]]:
        """初始尺寸规格（仅首次布局生效）。"""
        return self._default_size

    @default_size.setter
    def default_size(self, value: Optional[SizeSpec]):
        spec = _coerce_size_spec(value, name="default_size")
        if spec == self._default_size:
            return
        self._default_size = spec
        self._size_initialized = False
        self._invalidate_sizes()

    @property
    def size(self) -> float:
        """当前面板尺寸（逻辑像素）。"""
        return self._size_px

    @size.setter
    def size(self, value: Optional[SizeSpec]):
        spec = _coerce_size_spec(value, name="size")
        if spec == self._size_spec:
            return
        self._size_spec = spec
        self._invalidate_sizes()

    @property
    def min(self) -> Optional[Union[float, str]]:
        return self._min_size

    @min.setter
    def min(self, value: Optional[SizeSpec]):
        spec = _coerce_size_spec(value, name="min")
        _validate_range(spec, self._max_size)
        if spec == self._min_size:
            return
        self._min_size = spec
        self._invalidate_sizes()

    @property
    def max(self) -> Optional[Union[float, str]]:
        return self._max_size

    @max.setter
    def max(self, value: Optional[SizeSpec]):
        spec = _coerce_size_spec(value, name="max")
        _validate_range(self._min_size, spec)
        if spec == self._max_size:
            return
        self._max_size = spec
        self._invalidate_sizes()

    @property
    def collapsible(self) -> bool:
        return self._collapsible

    @collapsible.setter
    def collapsible(self, value: bool):
        value = bool(value)
        if value == self._collapsible:
            return
        self._collapsible = value
        if not value and self._collapsed:
            self.expand()
        self.request_repaint()

    @property
    def collapsed(self) -> bool:
        """面板是否处于折叠状态（只读）。"""
        return self._collapsed

    @property
    def show_collapsible_icon(self) -> IconMode:
        """折叠箭头显示模式：``True`` 常显 / ``False`` 隐藏 / ``"auto"`` 悬停显示。"""
        return self._show_collapsible_icon

    @show_collapsible_icon.setter
    def show_collapsible_icon(self, value: IconMode):
        mode = _coerce_icon_mode(value)
        if mode == self._show_collapsible_icon:
            return
        self._show_collapsible_icon = mode
        self.request_repaint()

    # ==================== 折叠 ====================

    def collapse(self):
        """折叠本面板（需 ``collapsible=True``）。"""
        if self._collapsed or not self._collapsible:
            return
        parent = self.parent
        if isinstance(parent, Splitter):
            parent._collapse_panel(self)
            return
        self._expanded_size = max(self._expanded_size, self._size_px)
        self._collapsed = True
        self._size_px = 0.0
        self._size_spec = None
        self._size_initialized = True
        self.request_layout()

    def expand(self):
        """展开本面板，恢复折叠前尺寸（空间不足时按可用空间展开）。"""
        if not self._collapsed:
            return
        parent = self.parent
        if isinstance(parent, Splitter):
            parent._expand_panel(self)
            return
        self._collapsed = False
        self._size_px = max(self._expanded_size, 0.0)
        self._size_spec = None
        self._size_initialized = True
        self.request_layout()

    def toggle(self):
        """切换折叠 / 展开。"""
        if self._collapsed:
            self.expand()
        else:
            self.collapse()

    # ==================== 布局与渲染 ====================

    def _invalidate_sizes(self):
        parent = self.parent
        if isinstance(parent, Splitter):
            parent._on_panel_spec_changed()
        else:
            self.request_layout()

    def get_preferred_size(self) -> Tuple[float, float]:
        child = self.child
        if child is not None and child.visible:
            return child.get_preferred_size()
        return (0.0, 0.0)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        child = self.child
        if child is not None and child.visible:
            pref_w, pref_h = child.get_preferred_size()
        else:
            pref_w, pref_h = 0.0, 0.0

        width = constraints.max_width if constraints.has_bounded_width else pref_w
        height = constraints.max_height if constraints.has_bounded_height else pref_h
        width, height = constraints.constrain(width, height)
        self.width = width
        self.height = height

        if child is not None and child.visible:
            child.layout(BoxConstraints.tight(width, height))
            child.set_bounds_internal(0.0, 0.0, width, height)

        return (width, height)

    def render(self, context: IGraphicsContext):
        child = self.child
        if child is None or not child.visible or self.width <= 0 or self.height <= 0:
            return
        context.save_clip()
        context.clip_rect(0, 0, self.width, self.height)
        child.paint(context)
        context.restore_clip()


class _SplitterBar(Component):
    """分割条（内部组件）：拖拽调整相邻面板尺寸，点击折叠箭头折叠面板。"""

    def __init__(self, splitter: "Splitter", key=None):
        super().__init__(key=key)
        self.splitter = splitter
        self.left_panel: Optional[SplitterPanel] = None
        self.right_panel: Optional[SplitterPanel] = None
        self.hovered = False
        self.dragging = False
        self._drag_moved = False
        self._drag_start_pos = 0.0
        self._hover_collapse_side: Optional[str] = None
        self._pending_collapse_side: Optional[str] = None

        self.on(EventType.MOUSE_ENTER, self._on_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._on_mouse_leave)
        self.on(EventType.MOUSE_DOWN, self._on_mouse_down)
        self.on(EventType.MOUSE_MOVE, self._on_mouse_move)
        self.on(EventType.MOUSE_UP, self._on_mouse_up)
        self.on(EventType.MOUSE_CLICK, self._on_mouse_click)

    # ==================== 状态 ====================

    @property
    def _horizontal(self) -> bool:
        return self.splitter.orientation == SplitterOrientation.HORIZONTAL

    def _is_disabled(self) -> bool:
        """是否随所属 Splitter 禁用（disabled 只禁交互，视觉与布局不变）。"""
        return bool(self.splitter.disabled)

    def _can_drag(self) -> bool:
        if self._is_disabled():
            return False
        return bool(
            self.splitter.enabled
            and self.left_panel is not None
            and self.right_panel is not None
            and self.left_panel.resizable
            and self.right_panel.resizable
        )

    def _resize_cursor(self) -> CursorType:
        return CursorType.SIZE_WE if self._horizontal else CursorType.SIZE_NS

    def _update_hover_side(self, local_x: float, local_y: float) -> None:
        # disabled 时折叠控件不响应 hover：清空悬停侧，避免 HAND 光标与高亮残留
        side = None if self._is_disabled() else self._collapse_side_at(local_x, local_y)
        if side != self._hover_collapse_side:
            self._hover_collapse_side = side
            self.request_repaint()

    def _update_cursor(self) -> None:
        if self._is_disabled():
            self.set_cursor(CursorType.ARROW)
            return
        if self.dragging:
            self.set_cursor(self._resize_cursor())
        elif self._hover_collapse_side is not None:
            self.set_cursor(CursorType.HAND)
        elif self._can_drag():
            self.set_cursor(self._resize_cursor())
        else:
            self.set_cursor(CursorType.ARROW)

    def cancel_drag(self) -> None:
        """终止拖拽并复位交互状态（disabled 中断路径：不触发 resize 回调）。"""
        self.dragging = False
        self._drag_moved = False
        self._pending_collapse_side = None
        self._hover_collapse_side = None
        self.hovered = False
        window = self.get_root_window()
        if window is not None:
            window.focus_manager.release_mouse_capture(self)
        self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    # ==================== 事件 ====================

    def _on_mouse_enter(self, event):
        if self._is_disabled():
            self.hovered = False
            self._hover_collapse_side = None
            self._update_cursor()
            self.request_repaint()
            return
        self.hovered = True
        self._pending_collapse_side = None
        self._update_hover_side(event.local_x, event.local_y)
        self._update_cursor()
        self.request_repaint()

    def _on_mouse_leave(self, event):
        self.hovered = self.dragging
        if not self.dragging:
            self._hover_collapse_side = None
            self._pending_collapse_side = None
            self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    def _on_mouse_down(self, event):
        if not isinstance(event, MouseInputEvent) or not event.mouse.is_left_button:
            return
        if not self.splitter.enabled or self._is_disabled():
            return

        self._drag_moved = False
        collapse_side = self._collapse_side_at(event.local_x, event.local_y)
        if collapse_side is not None:
            # 折叠按钮独立于拖拽手柄：按下不启动拖拽，避免点击折叠时误改尺寸
            self._pending_collapse_side = collapse_side
            self._hover_collapse_side = collapse_side
            self.set_cursor(CursorType.HAND)
            self.request_repaint()
            event.stop_propagation()
            return

        if not self._can_drag():
            return

        self._pending_collapse_side = None
        self.dragging = True
        self.hovered = True
        self._drag_start_pos = event.mouse.x if self._horizontal else event.mouse.y
        window = self.get_root_window()
        if window:
            window.focus_manager.request_mouse_capture(self)
        self.set_cursor(self._resize_cursor())
        self.splitter._begin_drag(self, self._drag_start_pos)
        self.request_repaint()
        event.stop_propagation()

    def _on_mouse_move(self, event):
        if self._is_disabled():
            # disabled 只禁交互：不拖动、不更新 hover / RESIZE 光标
            if self.hovered or self._hover_collapse_side is not None:
                self.hovered = False
                self._hover_collapse_side = None
                self.request_repaint()
            self._update_cursor()
            return
        if self.dragging:
            pos = event.mouse.x if self._horizontal else event.mouse.y
            if abs(pos - self._drag_start_pos) > 4.0:
                self._drag_moved = True
            self.splitter._drag_to(pos)
            event.stop_propagation()
            return

        # 命中本组件即视为悬停：拖拽/折叠结束后 hovered 可能已被清掉，而指针原地
        # 移动不会再触发 MOUSE_ENTER（auto 折叠箭头与高亮恢复依赖它）
        if not self.hovered:
            self.hovered = True
            self.request_repaint()
        self._update_hover_side(event.local_x, event.local_y)
        self._update_cursor()

    def _on_mouse_up(self, event):
        if self._is_disabled():
            if self.dragging:
                self.cancel_drag()
            self._pending_collapse_side = None
            return
        if not self.dragging:
            if self._pending_collapse_side is not None:
                self._update_hover_side(event.local_x, event.local_y)
                self._update_cursor()
                self.request_repaint()
                event.stop_propagation()
            return

        self.dragging = False
        window = self.get_root_window()
        if window:
            window.focus_manager.release_mouse_capture(self)
        self._pending_collapse_side = None
        self._update_hover_side(event.local_x, event.local_y)
        self._update_cursor()
        still_over = self.contains_point(event.local_x, event.local_y)
        self.hovered = still_over
        self.splitter._end_drag()
        self.request_repaint()
        event.stop_propagation()

    def _on_mouse_click(self, event):
        if self._drag_moved:
            self._drag_moved = False
            self._pending_collapse_side = None
            return
        if not self.splitter.enabled:
            self._pending_collapse_side = None
            return
        side = self._pending_collapse_side
        self._pending_collapse_side = None
        if side is not None:
            self.splitter._toggle_collapse(self, side)
            event.stop_propagation()

    # ==================== 折叠命中 ====================

    def _collapse_controls(self) -> List[Tuple[str, Rect, IconMode]]:
        """可交互折叠控件 ``(side, rect, mode)``（按 AntD 语义）。

        - start 控件（指向 start）只在左侧面板未折叠时出现：左侧可折叠则折叠左侧，
          否则用于展开右侧已折叠面板；
        - end 控件（指向 end）只在右侧面板未折叠时出现：右侧可折叠则折叠右侧，
          否则用于展开左侧已折叠面板；
        - 两侧面板都已折叠时该分割条不提供控件；
        - ``mode=False`` 的控件（AntD ``always-hidden``）不渲染也不参与命中。
        """
        if not self.splitter.enabled:
            return []
        left = self.left_panel
        right = self.right_panel
        if left is None or right is None:
            return []

        left_size = left._size_px
        right_size = right._size_px
        sides: List[Tuple[str, IconMode]] = []

        if left_size > _EPSILON:
            start_modes: List[IconMode] = []
            if left.collapsible:
                start_modes.append(left.show_collapsible_icon)
            if right.collapsible and right_size <= _EPSILON:
                start_modes.append(right.show_collapsible_icon)
            if start_modes:
                sides.append(("start", _merge_icon_modes(start_modes)))

        if right_size > _EPSILON:
            end_modes: List[IconMode] = []
            if right.collapsible:
                end_modes.append(right.show_collapsible_icon)
            if left.collapsible and left_size <= _EPSILON:
                end_modes.append(left.show_collapsible_icon)
            if end_modes:
                sides.append(("end", _merge_icon_modes(end_modes)))

        if not sides:
            return []

        metrics = splitter_metrics()
        button = float(metrics["button_size"])
        gap = float(self.splitter.bar_size) / 2.0
        line = (self.width if self._horizontal else self.height) / 2.0
        long_size = self.height if self._horizontal else self.width
        long_start = (long_size - button) / 2.0
        if self._horizontal:
            rects = {
                "start": Rect(line - gap - button, long_start, button, button),
                "end": Rect(line + gap, long_start, button, button),
            }
        else:
            rects = {
                "start": Rect(long_start, line - gap - button, button, button),
                "end": Rect(long_start, line + gap, button, button),
            }
        return [(side, rects[side], mode) for side, mode in sides if mode is not False]

    @staticmethod
    def _rect_contains(rect: Rect, x: float, y: float, pad: float = 0.0) -> bool:
        return (
            rect.x - pad <= x <= rect.x + rect.width + pad
            and rect.y - pad <= y <= rect.y + rect.height + pad
        )

    def _collapse_side_at(self, local_x: float, local_y: float) -> Optional[str]:
        for side, rect, _ in self._collapse_controls():
            if self._rect_contains(rect, local_x, local_y):
                return side
        return None

    def contains_point(self, x: float, y: float) -> bool:
        if super().contains_point(x, y):
            return True
        # 零宽分割条：主板轴方向 ±bar_size/2 是拖拽命中带（AntD splitTriggerSize）
        trigger = max(float(self.splitter.bar_size), 0.0) / 2.0
        if self._horizontal:
            if -trigger <= x <= trigger and 0 <= y <= self.height:
                return True
        elif -trigger <= y <= trigger and 0 <= x <= self.width:
            return True
        return any(
            self._rect_contains(rect, x, y, pad=2.0) for _, rect, _ in self._collapse_controls()
        )

    # ==================== 渲染 ====================

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        # 折叠按钮位于分割线两侧，会伸入相邻面板
        pad = float(splitter_metrics()["button_size"]) + float(self.splitter.bar_size) / 2.0 + 2.0
        return (-pad, -pad, self.width + pad * 2, self.height + pad * 2)

    def render(self, context: IGraphicsContext):
        tokens = resolve_component_tokens("Splitter")
        metrics = splitter_metrics()
        active = self.hovered or self.dragging
        line_color = tokens["bar_active"] if active else tokens["bar"]
        handle_color = tokens["handle_active"] if active else tokens["handle"]

        if self._horizontal:
            center_x = self.width / 2.0
            center_y = self.height / 2.0
            context.draw_line(center_x, 0.0, center_x, self.height, line_color, 1.0)
        else:
            center_x = self.width / 2.0
            center_y = self.height / 2.0
            context.draw_line(0.0, center_y, self.width, center_y, line_color, 1.0)

        if self._can_drag():
            self._draw_handle(context, center_x, center_y, metrics, handle_color)

        chevron_size = float(metrics["icon_size"])
        reveal_icons = self.hovered or self.dragging
        for side, rect, mode in self._collapse_controls():
            if mode == "auto" and not reveal_icons:
                continue
            is_hot = self._hover_collapse_side == side or self.dragging
            background = tokens["collapse_bg_hover"] if is_hot else tokens["collapse_bg"]
            radius = min(
                float(tokens["border_radius"]), rect.width / 2.0, rect.height / 2.0
            )
            context.draw_rectangle(rect, fill_color=background, border_color=None, radius=radius)

            color = tokens["collapse_icon_hover"] if is_hot else tokens["collapse_icon"]
            if self._horizontal:
                cross_center = rect.x + rect.width / 2.0
                long_center = rect.y + rect.height / 2.0
            else:
                cross_center = rect.y + rect.height / 2.0
                long_center = rect.x + rect.width / 2.0
            self._draw_chevron(context, cross_center, long_center, side, color, chevron_size)

    def _draw_handle(self, context, center_x, center_y, metrics, color):
        thickness = float(metrics["handle_thickness"])
        length = min(float(metrics["handle_size"]), self.height if self._horizontal else self.width)
        if thickness <= 0 or length <= 0:
            return
        if self._horizontal:
            rect = Rect(center_x - thickness / 2.0, center_y - length / 2.0, thickness, length)
        else:
            rect = Rect(center_x - length / 2.0, center_y - thickness / 2.0, length, thickness)
        context.draw_rectangle(
            rect,
            fill_color=color,
            border_color=None,
            radius=thickness / 2.0,
        )

    def _draw_chevron(
        self,
        context: IGraphicsContext,
        cross_center: float,
        long_center: float,
        direction: str,
        color,
        size: float,
    ):
        points = _chevron_points(cross_center, long_center, direction, size, self._horizontal)
        context.draw_line(points[0][0], points[0][1], points[1][0], points[1][1], color, 1.0)
        context.draw_line(points[1][0], points[1][1], points[2][0], points[2][1], color, 1.0)


class Splitter(Component):
    """分割面板布局（Ant Design Splitter 风格）。

    Args:
        children: ``SplitterPanel`` 列表；普通 ``Component`` 会被自动包装为面板。
        orientation: 面板排列方向（``horizontal`` / ``vertical``）。
        bar_size: 分割条命中 / 拖拽触发宽度（逻辑像素）；分割条以浮层覆盖在面板交界处，
            不占用布局空间。None 使用 ``ui/_metrics.py`` 中的主题默认值。
        on_resize_start: 开始拖拽回调，参数为各面板当前尺寸（逻辑像素）列表。
        on_resize: 拖拽过程中尺寸变化回调。
        on_resize_end: 结束拖拽回调。
        on_collapse: 折叠状态变化回调 ``(collapsed, sizes)``。
    """

    # disabled 保留手写 property：setter 需终止进行中的拖拽并复位分割条光标（P1-B 闸门）。
    @property
    def disabled(self) -> bool:
        """是否禁用（唯一公开禁用状态源）。

        ``disabled`` 只禁交互（拖拽调整、折叠控件、RESIZE 光标），不覆盖语义色：
        分割条与折叠箭头照常按主题 token 绘制（AGENTS §6）。
        """
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        normalized = bool(value)
        if self._disabled == normalized:
            return
        self._disabled = normalized
        if normalized:
            self._cancel_active_drag()
            for bar in getattr(self, "_bar_widgets", ()):
                bar.cancel_drag()
        self.request_repaint()

    def __init__(
        self,
        children: Optional[Sequence[Union[Component, SplitterPanel]]] = None,
        orientation: Union[SplitterOrientation, str] = SplitterOrientation.HORIZONTAL,
        bar_size: Optional[int] = None,
        on_resize_start: Optional[ResizeCallback] = None,
        on_resize: Optional[ResizeCallback] = None,
        on_resize_end: Optional[ResizeCallback] = None,
        on_collapse: Optional[CollapseCallback] = None,
        key=None,
        **kwargs,
    ):
        super().__init__(key=key, **kwargs)

        self._orientation = SplitterOrientation.HORIZONTAL
        self._bar_size: Optional[int] = None
        self._panels: List[SplitterPanel] = []
        self._bar_widgets: List[_SplitterBar] = []
        self._last_available: Optional[float] = None
        self._last_visible_count = -1
        self._needs_rebalance = True
        self._drag_bar: Optional[_SplitterBar] = None
        self._dragging = False
        self._drag_confirmed = False
        self._drag_start_pos = 0.0
        self._drag_start_sizes: Tuple[float, float] = (0.0, 0.0)

        self.on_resize_start = on_resize_start
        self.on_resize = on_resize
        self.on_resize_end = on_resize_end
        self.on_collapse = on_collapse

        self.orientation = self.convert_enum(orientation, SplitterOrientation)
        if bar_size is not None:
            self.bar_size = bar_size
        if children:
            for child in children:
                self.add_child(child)

    # ==================== 属性 ====================

    @property
    def orientation(self) -> SplitterOrientation:
        return self._orientation

    @orientation.setter
    def orientation(self, value: Union[SplitterOrientation, str]):
        orientation = self.convert_enum(value, SplitterOrientation)
        if orientation == self._orientation:
            return
        self._orientation = orientation
        self._last_available = None
        self.request_layout()

    @property
    def bar_size(self) -> int:
        if self._bar_size is not None:
            return self._bar_size
        return splitter_metrics()["bar_size"]

    @bar_size.setter
    def bar_size(self, value: Optional[int]):
        if value is None:
            spec = None
        else:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("bar_size 需为非负数字或 None")
            if not math.isfinite(value) or value < 0:
                raise ValueError("bar_size 需为有限非负数")
            spec = int(value)
        if spec == self._bar_size:
            return
        self._bar_size = spec
        self._last_available = None
        self.request_layout()

    @property
    def panels(self) -> Tuple[SplitterPanel, ...]:
        """按声明顺序返回面板元组。"""
        return tuple(self._panels)

    @property
    def children(self) -> List[Component]:
        """公开子组件仅包含面板（分割条是内部组件）。"""
        return list(self._panels)

    # ==================== 子组件管理 ====================

    def _wrap_panel(self, child: Union[Component, SplitterPanel]) -> SplitterPanel:
        return child if isinstance(child, SplitterPanel) else SplitterPanel(child=child)

    def add_child(self, child: Union[Component, SplitterPanel]):
        panel = self._wrap_panel(child)
        if panel in self._panels:
            return
        self._panels.append(panel)
        Component.add_child(self, panel)
        self._on_structure_changed()

    def insert_child(self, index: int, child: Union[Component, SplitterPanel]):
        panel = self._wrap_panel(child)
        if panel in self._panels:
            return
        self._panels.insert(index, panel)
        Component.add_child(self, panel)
        self._on_structure_changed()

    def remove_child(self, child: Component):
        if isinstance(child, SplitterPanel) and child in self._panels:
            self._panels.remove(child)
        Component.remove_child(self, child)
        self._on_structure_changed()

    def remove_child_at(self, index: int) -> Component:
        panel = self._panels.pop(index)
        Component.remove_child(self, panel)
        self._on_structure_changed()
        return panel

    def replace_child(self, old_child: Component, new_child: Component):
        if isinstance(old_child, SplitterPanel) and old_child in self._panels:
            index = self._panels.index(old_child)
            panel = self._wrap_panel(new_child)
            self._panels[index] = panel
            Component.remove_child(self, old_child)
            Component.add_child(self, panel)
        else:
            Component.replace_child(self, old_child, new_child)
        self._on_structure_changed()

    def swap_children(self, i: int, j: int):
        self._panels[i], self._panels[j] = self._panels[j], self._panels[i]
        self._on_structure_changed()

    def clear_children(self):
        self._panels.clear()
        self._bar_widgets.clear()
        self._last_available = None
        Component.clear_children(self)
        self.request_layout()

    def _on_structure_changed(self):
        self._last_available = None
        self._needs_rebalance = True
        self.request_layout()

    def _on_panel_spec_changed(self):
        self._last_available = None
        self.request_layout()

    # ==================== 分割条同步 ====================

    def _sync_bars(self, visible_count: int):
        if visible_count != self._last_visible_count:
            self._last_visible_count = visible_count
            self._last_available = None
            self._needs_rebalance = True

        desired = max(0, visible_count - 1)
        while len(self._bar_widgets) < desired:
            bar = _SplitterBar(splitter=self)
            Component.add_child(self, bar)
            self._bar_widgets.append(bar)
        while len(self._bar_widgets) > desired:
            bar = self._bar_widgets.pop()
            Component.remove_child(self, bar)

        visible = [p for p in self._panels if p.visible]
        ordered: List[Component] = list(visible)
        for i, bar in enumerate(self._bar_widgets):
            bar.left_panel = visible[i]
            bar.right_panel = visible[i + 1]
            ordered.append(bar)
        for panel in self._panels:
            if not panel.visible:
                ordered.append(panel)
        # 面板先绘制、分割条后绘制（分割条在上层）；命中测试反向遍历时
        # 分割条优先，折叠按钮溢出到面板上的点击区才能被命中。
        self._children = ordered

    # ==================== 尺寸计算 ====================

    def _visible_panels(self) -> List[SplitterPanel]:
        return [p for p in self._panels if p.visible]

    def _constraint_available(self) -> float:
        if self._last_available is not None:
            return self._last_available
        total = sum(p._size_px for p in self._visible_panels())
        return max(total, 1.0)

    def _panel_min(self, panel: SplitterPanel, available: float) -> float:
        if panel.collapsed or panel._min_size is None:
            return 0.0
        return max(0.0, _resolve_size_spec(panel._min_size, available) or 0.0)

    def _panel_max(self, panel: SplitterPanel, available: float) -> float:
        if panel._max_size is None:
            return available
        return max(0.0, _resolve_size_spec(panel._max_size, available) or 0.0)

    def _resolve_panel_sizes(self, panels: List[SplitterPanel], available: float) -> List[float]:
        if self._needs_rebalance:
            scale = 1.0
        elif self._last_available is not None and self._last_available > 0:
            scale = available / self._last_available if abs(available - self._last_available) > _EPSILON else 1.0
        else:
            current_total = sum(p._size_px for p in panels)
            scale = available / current_total if current_total > _EPSILON else 1.0

        raw: List[Optional[float]] = []
        for panel in panels:
            if panel.collapsed:
                raw.append(0.0)
                continue
            if panel._size_spec is not None:
                raw.append(_resolve_size_spec(panel._size_spec, available))
                continue
            if self._needs_rebalance or not panel._size_initialized:
                raw.append(_resolve_size_spec(panel._default_size, available))
                continue
            raw.append(panel._size_px * scale)

        mins = [0.0 if p.collapsed else self._panel_min(p, available) for p in panels]
        maxs = [0.0 if p.collapsed else self._panel_max(p, available) for p in panels]

        known_total = sum(v for v in raw if v is not None)
        unknown = [i for i, v in enumerate(raw) if v is None]
        if unknown:
            remaining = max(0.0, available - known_total)
            share = remaining / len(unknown)
            for i in unknown:
                raw[i] = share

        sizes = [float(v or 0.0) for v in raw]
        sizes = [_clamp(size, mins[i], maxs[i]) for i, size in enumerate(sizes)]

        # 显式 size= 规格优先：把剩余空间交给未指定规格的面板
        locked = [p._size_spec is not None and not p.collapsed for p in panels]
        if any(locked) and not all(locked):
            locked_total = sum(sizes[i] for i, is_locked in enumerate(locked) if is_locked)
            others = [i for i, is_locked in enumerate(locked) if not is_locked]
            free = available - locked_total
            if free >= sum(mins[i] for i in others) - _EPSILON:
                locked_mins = list(mins)
                locked_maxs = list(maxs)
                for i, is_locked in enumerate(locked):
                    if is_locked:
                        locked_mins[i] = sizes[i]
                        locked_maxs[i] = sizes[i]
                result = _distribute_to_total(list(sizes), available, locked_mins, locked_maxs)
                if abs(sum(result) - available) <= _EPSILON:
                    return result
                return _distribute_to_total(result, available, mins, maxs)

        return _distribute_to_total(sizes, available, mins, maxs)

    # ==================== 布局 ====================

    def get_preferred_size(self) -> Tuple[float, float]:
        panels = self._visible_panels()
        if not panels:
            return (0.0, 0.0)
        prefs = [p.get_preferred_size() for p in panels]
        if self._orientation == SplitterOrientation.HORIZONTAL:
            return (sum(w for w, _ in prefs), max(h for _, h in prefs))
        return (max(w for w, _ in prefs), sum(h for _, h in prefs))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        panels = self._visible_panels()
        self._sync_bars(len(panels))

        horizontal = self._orientation == SplitterOrientation.HORIZONTAL

        if horizontal:
            main_bounded = constraints.has_bounded_width
            cross_bounded = constraints.has_bounded_height
        else:
            main_bounded = constraints.has_bounded_height
            cross_bounded = constraints.has_bounded_width

        if panels:
            prefs = [p.get_preferred_size() for p in panels]
            if horizontal:
                pref_main = sum(w for w, _ in prefs)
                pref_cross = max(h for _, h in prefs)
            else:
                pref_main = sum(h for _, h in prefs)
                pref_cross = max(w for w, _ in prefs)
        else:
            pref_main = pref_cross = 0.0

        main = (constraints.max_width if horizontal else constraints.max_height) if main_bounded else pref_main
        cross = (constraints.max_height if horizontal else constraints.max_width) if cross_bounded else pref_cross

        if horizontal:
            self.width, self.height = constraints.constrain(main, cross)
        else:
            self.width, self.height = constraints.constrain(cross, main)

        if horizontal:
            main, cross = self.width, self.height
        else:
            main, cross = self.height, self.width
        cross_size = cross

        # 分割条不占布局空间：视觉线和命中带以浮层形式覆盖在面板交界处（AntD 模型）
        available = max(0.0, main)
        if not panels:
            self._last_available = available
            return (self.width, self.height)

        sizes = self._resolve_panel_sizes(panels, available)

        position = 0.0
        for i, panel in enumerate(panels):
            size = sizes[i]
            if horizontal:
                panel.layout(BoxConstraints.tight(size, cross_size))
                panel.set_bounds_internal(position, 0.0, size, cross_size)
            else:
                panel.layout(BoxConstraints.tight(cross_size, size))
                panel.set_bounds_internal(0.0, position, cross_size, size)
            panel._size_px = size
            panel._size_initialized = True
            position += size

            if i < len(self._bar_widgets):
                bar = self._bar_widgets[i]
                if horizontal:
                    bar.layout(BoxConstraints.tight(0.0, cross_size))
                    bar.set_bounds_internal(position, 0.0, 0.0, cross_size)
                else:
                    bar.layout(BoxConstraints.tight(cross_size, 0.0))
                    bar.set_bounds_internal(0.0, position, cross_size, 0.0)

        self._last_available = available
        self._needs_rebalance = False
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        for child in self._children:
            child.paint(context)

    # ==================== 拖拽 ====================

    def _begin_drag(self, bar: _SplitterBar, pos: float):
        left = bar.left_panel
        right = bar.right_panel
        if left is None or right is None or not left.resizable or not right.resizable:
            return
        self._drag_bar = bar
        self._dragging = True
        self._drag_confirmed = False
        self._drag_start_pos = pos
        self._drag_start_sizes = (left._size_px, right._size_px)
        self._emit_resize(self.on_resize_start)

    def _retarget_drag_toward_start(self) -> Optional["_SplitterBar"]:
        """零宽分割条重合时，向左拖拽改用左侧最近的有效分割条（AntD 语义）。

        折叠面板两侧的分割条落在同一坐标，命中的只会是最上层一条；向左拖拽时
        应回退到左侧仍可拖拽的边界，而不是对已折叠面板做无效拖拽。
        """
        bar = self._drag_bar
        if bar is None:
            return None
        index = self._bar_widgets.index(bar)
        for i in range(index, -1, -1):
            candidate = self._bar_widgets[i]
            left = candidate.left_panel
            right = candidate.right_panel
            if left is None or right is None:
                continue
            if left._size_px <= _EPSILON or not left.resizable or not right.resizable:
                continue
            self._drag_bar = candidate
            self._drag_start_sizes = (left._size_px, right._size_px)
            return candidate
        return None

    def _drag_to(self, pos: float):
        bar = self._drag_bar
        if not self._dragging or bar is None:
            return

        delta = pos - self._drag_start_pos
        if not self._drag_confirmed and abs(delta) > _EPSILON:
            self._drag_confirmed = True
            if delta < 0:
                bar = self._retarget_drag_toward_start() or bar

        left = bar.left_panel
        right = bar.right_panel
        if left is None or right is None:
            return

        start_left, start_right = self._drag_start_sizes
        total = start_left + start_right

        available = self._constraint_available()
        left_min = self._panel_min(left, available)
        left_max = self._panel_max(left, available)
        right_min = self._panel_min(right, available)
        right_max = self._panel_max(right, available)

        lo = max(left_min, total - right_max)
        hi = min(left_max, total - right_min)
        if lo > hi:
            lo = hi = _clamp(total / 2.0, left_min, left_max)

        new_left = _clamp(start_left + delta, lo, hi)
        new_right = total - new_left

        left_changed = abs(new_left - left._size_px) > _EPSILON
        right_changed = abs(new_right - right._size_px) > _EPSILON
        if not left_changed and not right_changed:
            return

        collapse_changed = False
        if left.collapsible:
            collapsed = new_left <= _EPSILON
            if collapsed != left.collapsed:
                collapse_changed = True
                if collapsed:
                    left._expanded_size = max(left._expanded_size, start_left)
                left._collapsed = collapsed
                if not collapsed:
                    left._expanded_size = new_left
        if right.collapsible:
            collapsed = new_right <= _EPSILON
            if collapsed != right.collapsed:
                collapse_changed = True
                if collapsed:
                    right._expanded_size = max(right._expanded_size, start_right)
                right._collapsed = collapsed
                if not collapsed:
                    right._expanded_size = new_right

        left._size_px = new_left
        right._size_px = new_right
        left._size_spec = None
        right._size_spec = None
        left._size_initialized = True
        right._size_initialized = True

        self.request_layout()
        self._emit_resize(self.on_resize)
        if collapse_changed:
            self._emit_collapse()

    def _end_drag(self):
        if not self._dragging:
            return
        self._dragging = False
        self._drag_bar = None
        self._drag_confirmed = False
        self._emit_resize(self.on_resize_end)

    def _cancel_active_drag(self) -> None:
        """终止进行中的拖拽但不触发 on_resize_end（disabled 只禁交互，不伪造结束回调）。"""
        bar = getattr(self, "_drag_bar", None)
        self._dragging = False
        self._drag_bar = None
        self._drag_confirmed = False
        if bar is not None:
            bar.cancel_drag()

    # ==================== 折叠 ====================

    def _toggle_collapse(self, bar: _SplitterBar, side: str):
        """分割条控件点击（AntD 语义：同一控件在相邻面板已折叠时转为展开）。"""
        left = bar.left_panel
        right = bar.right_panel
        if left is None or right is None:
            return
        current = left if side == "start" else right
        neighbor = right if side == "start" else left
        if not current.collapsible and not neighbor.collapsible:
            return
        if neighbor._size_px <= _EPSILON and neighbor.collapsible:
            self._expand_panel(neighbor, current)
        elif current.collapsible and current._size_px > _EPSILON:
            self._collapse_panel(current, neighbor)

    def _default_donor(self, panel: SplitterPanel) -> Optional[SplitterPanel]:
        visible = self._visible_panels()
        try:
            index = visible.index(panel)
        except ValueError:
            return None
        if index + 1 < len(visible):
            return visible[index + 1]
        if index > 0:
            return visible[index - 1]
        return None

    def _normalize_panel_sizes_now(self):
        """按当前可用空间把尺寸归一化到面板上（供交互回调报告最终尺寸）。"""
        panels = self._visible_panels()
        if not panels or self._last_available is None:
            return
        sizes = self._resolve_panel_sizes(panels, self._last_available)
        for panel, size in zip(panels, sizes):
            panel._size_px = size
            panel._size_initialized = True

    def _collapse_panel(self, panel: SplitterPanel, donor: Optional[SplitterPanel] = None):
        if panel.collapsed or not panel.collapsible or not panel.visible:
            return
        size = panel._size_px
        panel._expanded_size = max(panel._expanded_size, size)
        panel._collapsed = True
        panel._size_px = 0.0
        panel._size_spec = None
        panel._size_initialized = True
        if size > _EPSILON:
            self._give_space(size, exclude=panel, preferred=donor or self._default_donor(panel))
        self._normalize_panel_sizes_now()
        self.request_layout()
        self._emit_resize(self.on_resize)
        self._emit_collapse()

    def _expand_panel(self, panel: SplitterPanel, donor: Optional[SplitterPanel] = None):
        if not panel.visible or (not panel.collapsed and panel._size_px > _EPSILON):
            return
        available = self._constraint_available()
        target = panel._expanded_size
        if target <= _EPSILON:
            target = _resolve_size_spec(panel._default_size, available) or 0.0
        if target <= _EPSILON:
            target = self._panel_min(panel, available)
        if target <= _EPSILON:
            target = available * 0.2
        target = _clamp(target, self._panel_min(panel, available), self._panel_max(panel, available))

        taken = self._take_space(target, exclude=panel, preferred=donor or self._default_donor(panel))
        free = max(0.0, available - sum(p._size_px for p in self._visible_panels()))
        if free > 0:
            taken += min(target - taken, free)
        if taken <= _EPSILON:
            return

        panel._collapsed = False
        panel._size_px = taken
        panel._size_spec = None
        panel._size_initialized = True
        panel._expanded_size = taken
        self._normalize_panel_sizes_now()
        self.request_layout()
        self._emit_resize(self.on_resize)
        self._emit_collapse()

    def _give_space(self, amount: float, exclude: SplitterPanel, preferred: Optional[SplitterPanel]):
        available = self._constraint_available()
        candidates = [p for p in self._visible_panels() if p is not exclude]
        if preferred is not None and preferred in candidates:
            candidates.remove(preferred)
            candidates.insert(0, preferred)

        remaining = amount
        for panel in candidates:
            room = max(0.0, self._panel_max(panel, available) - panel._size_px)
            add = min(remaining, room)
            if add <= _EPSILON:
                continue
            was_collapsed = panel._collapsed
            panel._collapsed = False
            panel._size_px += add
            if was_collapsed:
                panel._expanded_size = panel._size_px
            panel._size_spec = None
            panel._size_initialized = True
            remaining -= add
            if remaining <= _EPSILON:
                break

    def _take_space(self, amount: float, exclude: SplitterPanel, preferred: Optional[SplitterPanel]) -> float:
        available = self._constraint_available()
        candidates = [p for p in self._visible_panels() if p is not exclude and not p.collapsed]
        if preferred is not None and preferred in candidates:
            candidates.remove(preferred)
            candidates.insert(0, preferred)

        taken = 0.0
        for panel in candidates:
            floor = self._panel_min(panel, available)
            room = max(0.0, panel._size_px - floor)
            sub = min(amount - taken, room)
            if sub <= _EPSILON:
                continue
            new_size = panel._size_px - sub
            if panel.collapsible and new_size <= _EPSILON:
                panel._expanded_size = max(panel._expanded_size, panel._size_px)
                panel._size_px = 0.0
                panel._collapsed = True
            else:
                panel._size_px = new_size
            panel._size_spec = None
            panel._size_initialized = True
            taken += sub
            if amount - taken <= _EPSILON:
                break
        return taken

    # ==================== 回调 ====================

    def _sizes_snapshot(self) -> List[float]:
        return [p._size_px if p.visible else 0.0 for p in self._panels]

    def _emit_resize(self, callback: Optional[ResizeCallback]):
        if callback is not None:
            callback(self._sizes_snapshot())

    def _emit_collapse(self):
        if self.on_collapse is not None:
            collapsed = [p.collapsed for p in self._panels]
            self.on_collapse(collapsed, self._sizes_snapshot())
