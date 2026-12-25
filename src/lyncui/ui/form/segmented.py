"""Segmented 分段控制器：轻量的互斥视图切换控件。

对齐 AntD ``Segmented``（options / value / block / size / disabled）：
选中态由滑块背景表示，切换时滑块用 ``AnimationController`` 滑动（0.2 秒），
左右方向键移动选中（跳过禁用项）。
"""

from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from ...core import Rect
from ...core.animation import AnimationController, CurvedAnimation, Curves, Tween
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._focus_ring import FocusableMixin, focus_ring_bounds
from .._metrics import control_metrics, resolve_component_tokens, segmented_metrics
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..display.text import Text
from ..enums import ComponentSize
from ..motion import lerp_color, motion_duration, should_animate


class SegmentedOption:
    """分段选项。

    Args:
        label: 展示内容（字符串或组件）
        value: 唯一值（用于选中比较）
        icon: 前置图标组件
        disabled: 单项禁用
    """

    def __init__(
        self,
        label: Union[str, int, Component],
        value: Any,
        icon: Optional[Component] = None,
        disabled: bool = False,
    ):
        if value is None:
            raise ValueError("SegmentedOption.value 不能为 None")
        self.label = label
        self.value = value
        self.icon = icon
        self.disabled = bool(disabled)


def _normalize_option(raw: Any, index: int) -> SegmentedOption:
    if isinstance(raw, SegmentedOption):
        return raw
    if isinstance(raw, (str, int)) and not isinstance(raw, bool):
        return SegmentedOption(label=raw, value=raw)
    if isinstance(raw, dict):
        unknown = set(raw) - {"label", "value", "icon", "disabled"}
        if unknown:
            raise ValueError(f"Segmented option[{index}] 含不支持的 key: {sorted(unknown)}")
        if "label" not in raw:
            raise ValueError(f"Segmented option[{index}] 缺少 label")
        label = raw["label"]
        return SegmentedOption(
            label=label,
            value=raw.get("value", label),
            icon=raw.get("icon"),
            disabled=raw.get("disabled", False),
        )
    raise ValueError(
        f"Segmented options 只接受 str / int / dict / SegmentedOption，收到 {type(raw).__name__}"
    )


class Segmented(FocusableMixin, Component):
    """分段控制器。

    可聚焦（FocusManager 注册）并绘制统一焦点环；键盘 ←/→ 移动并选中（跳过禁用项），
    Enter/Space 在未选中时激活首个可用项（antd Segmented 语义）。

    用法::

        Segmented(options=["日", "周", "月"], value="日", on_change=fn)
        Segmented(options=[{"label": "列表", "value": "list"}, {"label": "卡片", "value": "card"}], block=True)
    """

    block = reactive_attr(default=False, invalidates="layout")

    # disabled 保留手写 property：setter 需重算禁用文字色并清理 hover 残留（P1-B）。
    @property
    def disabled(self) -> bool:
        """是否禁用（唯一公开禁用状态源）。

        ``disabled`` 只禁交互（鼠标 / 键盘），不覆盖语义色：禁用态用
        ``text_disabled`` / ``fill_quaternary`` 等主题 token 降可辨性，但选中项
        保留可辨的选中语义（thumb 背景 + 更强的禁用文字色，AGENTS §6）。
        """
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        normalized = bool(value)
        if self._disabled == normalized:
            return
        self._disabled = normalized
        if normalized:
            self._hover_index = -1
        # init 期（super kwargs）_items 尚未建立：跳过标签重染色，构造末尾会统一应用
        if getattr(self, "_items", None):
            self._apply_colors()
        self.request_repaint()

    def __init__(
        self,
        options: Sequence[Any] = (),
        value: Optional[Any] = None,
        on_change: Optional[Any] = None,
        block: bool = False,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        disabled: bool = False,
        **kwargs,
    ):
        """
        Args:
            options: 选项（str / int / dict / SegmentedOption）
            value: 当前选中值（None 表示未选中）
            on_change: 选中项变化回调 ``fn(value)``
            block: 是否撑满可用宽度且各项等宽
            size: 三档（small / medium / large）
            disabled: 整体禁用
        """
        super().__init__(disabled=disabled, **kwargs)

        # 焦点：注册 FocusManager + 焦点态重绘（FocusableMixin，on_mount 注册）
        self._init_focusable()

        self._options: List[SegmentedOption] = []
        self._items: List[Dict[str, Any]] = []
        self._value: Optional[Any] = None
        self._on_change = on_change
        self._size = ComponentSize.MEDIUM
        self._item_rects: List[Tuple[float, float, float, float]] = []
        self._hover_index = -1
        self._thumb_from = (0.0, 0.0)
        self._thumb_target: Optional[Tuple[float, float]] = None
        self._slide_x: Optional[Any] = None
        self._slide_w: Optional[Any] = None

        # 时长/曲线在启动期经 ui/motion 动态解析（主题切换即时生效，动效关闭跳变）
        self._ctrl = AnimationController(duration=0.0)
        self._curved = CurvedAnimation(self._ctrl, Curves.ease_out)
        self._ctrl.add_listener(self._on_anim_frame)

        # 标签文字色过渡（antd `transition: color .2s`）：按项记录起止色，
        # 由同一 controller 逐帧插值；动画帧只 request_repaint()（AGENTS §8.7）。
        self._text_ctrl = AnimationController(duration=0.0)
        self._text_curved = CurvedAnimation(self._text_ctrl, Curves.ease_in_out)
        self._text_ctrl.add_listener(self._on_text_frame)
        self._text_from: List[Any] = []
        self._text_to: List[Any] = []

        # 初始化阶段不做颜色过渡（无动画，直接落位目标色）
        self._initializing = True
        self.size = self.convert_enum(size, ComponentSize)
        self.block = block
        self.options = list(options)
        self.value = value
        self._initializing = False
        self._snap_text_colors()

        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.MOUSE_CLICK, self._handle_mouse_click)
        self.on(EventType.KEY_DOWN, self._handle_key_down)

    # ==================== 属性 ====================

    @property
    def options(self) -> List[SegmentedOption]:
        return list(self._options)

    @options.setter
    def options(self, value: Sequence[Any]):
        normalized = [_normalize_option(raw, i) for i, raw in enumerate(value)]
        seen = set()
        for option in normalized:
            try:
                if option.value in seen:
                    raise ValueError(f"Segmented options 值重复: {option.value!r}")
                seen.add(option.value)
            except TypeError:
                raise ValueError(f"Segmented option.value 必须可哈希，收到 {option.value!r}")
        self._options = normalized
        if self._value is not None and self._value not in seen:
            self._value = None
        self._rebuild_labels()
        self._apply_colors()
        self._thumb_target = None
        self.request_layout()

    @property
    def value(self) -> Optional[Any]:
        return self._value

    @value.setter
    def value(self, new_value: Optional[Any]):
        if new_value is not None and new_value not in [opt.value for opt in self._options]:
            raise ValueError(f"Segmented.value {new_value!r} 不在 options 中")
        if self._value == new_value and type(self._value) is type(new_value):
            return
        self._value = new_value
        self._apply_colors()
        self._start_thumb_animation()
        self.request_repaint()

    @property
    def on_change(self):
        return self._on_change

    @on_change.setter
    def on_change(self, value):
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
        self._apply_colors()
        self.request_layout()

    # ==================== 构建 ====================

    def _rebuild_labels(self) -> None:
        for entry in self._items:
            for widget in (entry["label"], entry["icon"]):
                if widget is not None and widget.parent is self:
                    self.remove_child(widget)
        self._items = []
        t = theme_manager.current_theme
        for option in self._options:
            label_widget: Optional[Component]
            if isinstance(option.label, Component):
                label_widget = option.label
            else:
                label_widget = Text(
                    text=str(option.label),
                    font_size=control_metrics(self._size, component="Segmented")["font_size"],
                    color=t.text_secondary,
                )
            icon_widget = option.icon
            for widget in (icon_widget, label_widget):
                if widget is not None:
                    self.add_child(widget)
            self._items.append(
                {
                    "option": option,
                    "label": label_widget,
                    "icon": icon_widget,
                    # 目标文字色与当前绘制色（antd `transition: color .2s` 的起点）
                    "text_target": t.text_secondary,
                    "text_current": t.text_secondary,
                }
            )

    def _apply_colors(self, *, animate: bool = True) -> None:
        """解析每项的**目标**文字色（antd：itemColor / itemHoverColor / itemSelectedColor）。

        目标色变化时按 antd ``transition: color .2s`` 从当前绘制色交叉淡入；动效关闭 /
        未挂载时直接落位。``render()`` 只读快照（绘制期属性，AGENTS §8.7）。
        """
        t = theme_manager.current_theme
        # 颜色经组件 token 出口解析，实例 / 主题覆盖生效（禁止在组件内拼主题属性名）
        tokens = resolve_component_tokens("Segmented", self._size)
        font_size = control_metrics(self._size, component="Segmented")["font_size"]
        selected_index = self._index_of(self._value)
        changed = False
        for index, entry in enumerate(self._items):
            option: SegmentedOption = entry["option"]
            label = entry["label"]
            if not isinstance(label, Text):
                continue
            label.font_size = font_size
            if option.disabled:
                target = t.text_disabled
            elif self.disabled:
                # 组件级禁用：整体降可辨性，但选中项保留更强的文字色 + thumb 背景，
                # 选中语义仍可辨（AGENTS §6：disabled 不覆盖语义色）
                target = t.text_tertiary if index == selected_index else t.text_disabled
            elif index == selected_index:
                target = tokens["item_selected_text"]
            elif index == self._hover_index:
                # antd：未选中项 hover / active 用 itemHoverColor = colorText
                target = tokens["item_hover_text"]
            else:
                target = tokens["item_text"]
            if entry["text_target"] != target:
                entry["text_target"] = target
                changed = True

        if changed:
            if animate and not self._initializing:
                self._start_text_animation()
            else:
                self._snap_text_colors()

    # ── 文字色过渡 ──

    def _snap_text_colors(self) -> None:
        """直接落位目标色（初始化 / 主题切换 / 动效关闭路径）。"""
        self._stop_text_animation()
        for entry in self._items:
            entry["text_current"] = entry["text_target"]
            label = entry["label"]
            if isinstance(label, Text):
                label.color = entry["text_target"]

    def _write_text_colors(self) -> None:
        """把当前插值色写回 Text 子组件（只在动画帧 / 状态变化时调用，不在 render 内写属性）。"""
        for entry in self._items:
            label = entry["label"]
            if isinstance(label, Text):
                label.color = entry["text_current"]

    def _start_text_animation(self) -> None:
        """从各项目前色插值到目标色（可中断续播；动效关闭直接落位）。"""
        duration = motion_duration("base")
        if duration <= 0.0 or not should_animate():
            self._snap_text_colors()
            return
        window = self.get_root_window()
        am = getattr(window, "animation_manager", None) if window else None
        if am is None:
            self._snap_text_colors()
            return
        self._text_from = [entry["text_current"] for entry in self._items]
        self._text_to = [entry["text_target"] for entry in self._items]
        self._text_ctrl.duration = duration
        self._text_ctrl.reset()
        self._text_ctrl.forward()
        am.register(self._text_ctrl)

    def _on_text_frame(self) -> None:
        if self._text_ctrl.is_animation_active():
            progress = self._text_curved.value
            for index, entry in enumerate(self._items):
                if index < len(self._text_from) and index < len(self._text_to):
                    entry["text_current"] = lerp_color(
                        self._text_from[index], self._text_to[index], progress
                    )
        else:
            for entry in self._items:
                entry["text_current"] = entry["text_target"]
        self._write_text_colors()
        self.request_repaint()

    def _stop_text_animation(self) -> None:
        if not self._text_ctrl.is_animation_active():
            return
        window = self.get_root_window()
        am = getattr(window, "animation_manager", None) if window else None
        self._text_ctrl.stop()
        if am is not None:
            am.unregister(self._text_ctrl)

    def _index_of(self, value: Optional[Any]) -> int:
        for index, option in enumerate(self._options):
            if value is not None and option.value == value:
                return index
        return -1

    # ==================== 主题 ====================

    def _on_theme_changed(self, theme_name: str):
        # 跨主题不做颜色过渡（否则首帧仍是旧主题色），直接落位新目标
        self._apply_colors(animate=False)
        self.request_layout()
        self.request_repaint()

    def on_mount(self):
        super().on_mount()
        theme_manager.add_listener(self._on_theme_changed)

    def on_unmount(self):
        self._stop_thumb_animation()
        self._stop_text_animation()
        theme_manager.remove_listener(self._on_theme_changed)
        super().on_unmount()

    # ==================== 滑块动画 ====================

    def _on_anim_frame(self):
        self.request_repaint()

    def _thumb_animation_active(self) -> bool:
        return self._slide_x is not None and self._ctrl.is_running

    def _selected_rect(self) -> Optional[Tuple[float, float]]:
        index = self._index_of(self._value)
        if index < 0 or index >= len(self._item_rects):
            return None
        x, _, w, _ = self._item_rects[index]
        return (x, w)

    def _start_thumb_animation(self) -> None:
        target = self._selected_rect()
        if target is None:
            self._stop_thumb_animation()
            self._thumb_target = None
            return
        window = self.get_root_window()
        am = getattr(window, "animation_manager", None) if window else None
        # 时长在启动期读取 token（不在构造器快照）；动效关闭时直接跳变终值
        duration = motion_duration("base")
        if am is None or self._thumb_target is None or duration <= 0.0 or not should_animate():
            self._thumb_target = target
            self._slide_x = None
            self._slide_w = None
            self.request_repaint()
            return
        self._thumb_from = self._thumb_target
        self._thumb_target = target
        self._ctrl.duration = duration
        self._slide_x = Tween(self._thumb_from[0], target[0]).animate(self._curved)
        self._slide_w = Tween(self._thumb_from[1], target[1]).animate(self._curved)
        self._ctrl.reset()
        self._ctrl.forward()
        am.register(self._ctrl)

    def _stop_thumb_animation(self) -> None:
        if self._slide_x is None:
            return
        window = self.get_root_window()
        am = getattr(window, "animation_manager", None) if window else None
        self._ctrl.stop()
        if am is not None:
            am.unregister(self._ctrl)
        self._slide_x = None
        self._slide_w = None

    def _current_thumb(self) -> Optional[Tuple[float, float]]:
        if self._thumb_animation_active() and self._slide_x is not None and self._slide_w is not None:
            return (float(self._slide_x.value), float(self._slide_w.value))
        return self._thumb_target

    # ==================== 几何 ====================

    def _content_width(self, entry: Dict[str, Any]) -> float:
        width = 0.0
        label = entry["label"]
        icon = entry["icon"]
        if icon is not None:
            width += icon.get_preferred_size()[0]
        if label is not None:
            width += label.get_preferred_size()[0]
        if icon is not None and label is not None:
            width += self._item_gap
        return width

    @property
    def _item_gap(self) -> float:
        """图标与文字间距（layout 时读 metrics，不缓存）。"""
        return float(segmented_metrics(self._size)["item_gap"])

    def get_preferred_size(self) -> Tuple[float, float]:
        metrics = segmented_metrics(self._size)
        if not self._items:
            return (0.0, 0.0)
        padding = float(metrics["padding"])
        item_pad = float(metrics["item_padding_x"])
        width = 2 * padding + sum(
            self._content_width(entry) + 2 * item_pad for entry in self._items
        )
        return (width, float(metrics["height"]))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        metrics = segmented_metrics(self._size)
        if not self._items:
            self._item_rects = []
            self._thumb_target = None
            self.width, self.height = constraints.constrain(0, 0)
            return (self.width, self.height)

        padding = float(metrics["padding"])
        item_pad = float(metrics["item_padding_x"])
        track_h = float(metrics["height"])
        item_h = track_h - 2 * padding

        finite = constraints.max_width != float("inf") and constraints.max_width > 0
        pref_w, _ = self.get_preferred_size()
        width = (float(constraints.max_width) if (self.block and finite) else pref_w)
        width = constraints.constrain(width, track_h)[0]
        content_avail = max(0.0, width - 2 * padding)

        if self.block:
            # 等分可用宽度；不用 max(1.0) 兜底，窄约束下宁可项变窄也不越出布局矩形
            item_w = content_avail / len(self._items)
            widths = [item_w] * len(self._items)
        else:
            widths = [self._content_width(entry) + 2 * item_pad for entry in self._items]
            total = sum(widths)
            if total > content_avail and total > 0:
                # 窄约束：按比例压缩到可用宽度，保证末项右缘不超过 self.width
                scale = content_avail / total
                widths = [item_w * scale for item_w in widths]

        self._item_rects = []
        x = padding
        for entry, item_w in zip(self._items, widths):
            self._item_rects.append((x, padding, item_w, item_h))
            label = entry["label"]
            icon = entry["icon"]
            icon_w = icon.get_preferred_size()[0] if icon is not None else 0.0
            gap = self._item_gap if (icon is not None and label is not None) else 0.0
            content_w = min(self._content_width(entry), item_w)
            content_x = x + max(0.0, (item_w - content_w) / 2)
            if icon is not None:
                icon_max_w = max(0.0, min(icon_w, item_w))
                iw, ih = icon.layout(BoxConstraints(0, icon_max_w, 0, item_h))
                icon.set_bounds_internal(content_x, padding + (item_h - ih) / 2, iw, ih)
                content_x += iw + gap
            if label is not None:
                # 标签最大宽度取「槽宽 - 图标 - 间距」与内容宽度的较小者：
                # 旧实现直接用内容宽，block 档槽宽更窄时文字会画出项外
                label_max_w = max(1.0, min(content_w, item_w - icon_w - gap))
                lw, lh = label.layout(BoxConstraints(0, label_max_w, 0, item_h))
                label.set_bounds_internal(content_x, padding + (item_h - lh) / 2, lw, lh)
            x += item_w

        if not self._thumb_animation_active():
            # 布局变化（resize / block 切换）后滑块跟随选中项，不播放动画
            self._thumb_target = self._selected_rect()
        self.width, self.height = constraints.constrain(width, track_h)
        return (self.width, self.height)

    # ==================== 渲染 ====================

    def render(self, context: IGraphicsContext):
        if not self._items:
            return
        tokens = resolve_component_tokens("Segmented", self._size)
        metrics = segmented_metrics(self._size)
        # antd：轨道圆角按 size 档（sm=borderRadiusSM / md=borderRadius / lg=borderRadiusLG），
        # 选项 / thumb 低一档（sm=borderRadiusXS / md=borderRadiusSM / lg=borderRadius）。
        track_radius = float(tokens["track_border_radius"])
        item_radius = float(tokens["item_border_radius"])

        # 轨道：禁用时降一档为 fill_quaternary（与正常/悬停态可辨，仍读组件 token）
        track_color = tokens["track_bg_disabled"] if self.disabled else tokens["track_bg"]
        context.draw_rectangle(
            Rect(0, 0, self.width, self.height), fill_color=track_color, radius=track_radius
        )

        if not self.disabled and self._hover_index >= 0 and 0 <= self._hover_index < len(self._item_rects):
            option = self._items[self._hover_index]["option"]
            if not option.disabled and self._hover_index != self._index_of(self._value):
                hx, hy, hw, hh = self._item_rects[self._hover_index]
                context.draw_rectangle(
                    Rect(hx, hy, hw, hh), fill_color=tokens["item_hover_bg"], radius=item_radius
                )

        thumb = self._current_thumb()
        if thumb is not None:
            thumb_x, thumb_w = thumb
            py = float(metrics["padding"])
            ph = self.height - 2 * py
            context.draw_rectangle(
                Rect(thumb_x, py + 1, thumb_w, ph),
                fill_color=tokens["thumb_shadow"],
                radius=item_radius,
            )
            context.draw_rectangle(
                Rect(thumb_x, py, thumb_w, ph), fill_color=tokens["thumb_bg"], radius=item_radius
            )

        for entry in self._items:
            for widget in (entry["icon"], entry["label"]):
                if widget is not None:
                    widget.paint(context)

        # focus-visible：统一焦点环（2px 10% 外环 + 1px primary 边框；未聚焦零绘制）
        self.paint_focus_ring(
            context,
            Rect(0, 0, self.width, self.height),
            radius=track_radius,
            border_width=float(tokens["border_width"]),
        )

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环在布局矩形外绘制，保守外扩（AGENTS §18）。"""
        return focus_ring_bounds(self.width, self.height)

    # ==================== 交互 ====================

    def _index_at(self, x: float, y: float) -> int:
        for index, (rx, ry, rw, rh) in enumerate(self._item_rects):
            if rx <= x < rx + rw and ry <= y < ry + rh:
                return index
        return -1

    def _handle_mouse_move(self, event):
        # disabled 只禁交互：不显示 hover 高亮，光标为禁止态（视觉由 token 降可辨性）
        if self.disabled:
            if self._hover_index != -1:
                self._hover_index = -1
                self.request_repaint()
            self.set_cursor(CursorType.NO)
            return
        index = self._index_at(event.local_x, event.local_y)
        if index != self._hover_index:
            self._hover_index = index
            # antd：未选中项 hover 文字色过渡（.2s）
            self._apply_colors()
            self.request_repaint()
        if index >= 0 and self._items[index]["option"].disabled:
            self.set_cursor(CursorType.NO)
        else:
            self.set_cursor(CursorType.HAND)

    def _handle_mouse_leave(self, event):
        if self._hover_index != -1:
            self._hover_index = -1
            self._apply_colors()
            self.request_repaint()
        self.set_cursor(CursorType.ARROW)

    def _handle_mouse_down(self, event):
        if self.disabled:
            return
        self.request_focus()

    def _handle_mouse_click(self, event):
        if self.disabled:
            return
        index = self._index_at(event.local_x, event.local_y)
        if index < 0:
            return
        option = self._items[index]["option"]
        if option.disabled or option.value == self._value:
            return
        self._set_user_value(option.value)

    def _set_user_value(self, value: Any) -> None:
        self.value = value
        if self._on_change is not None:
            self._on_change(value)

    def _move_selection(self, step: int) -> None:
        if not self._options:
            return
        count = len(self._options)
        start = self._index_of(self._value)
        if start < 0:
            indexes = range(count) if step > 0 else range(count - 1, -1, -1)
            for index in indexes:
                if not self._options[index].disabled:
                    self._set_user_value(self._options[index].value)
                    return
            return
        index = start
        for _ in range(count):
            index = (index + step) % count
            if not self._options[index].disabled:
                if index != start:
                    self._set_user_value(self._options[index].value)
                return

    def _handle_key_down(self, event):
        if self.disabled or event.target is not self:
            return
        name = event.key.key_name if getattr(event, "key", None) is not None else ""
        if name == "ArrowLeft":
            self._move_selection(-1)
            event.stop_propagation()
        elif name == "ArrowRight":
            self._move_selection(1)
            event.stop_propagation()
        elif name in ("Enter", "Space") and self._value is None:
            self._move_selection(1)
            event.stop_propagation()

    # ==================== 命中 ====================

    def find_component_at(self, x: float, y: float):
        """命中：整项为一个热区（档位高度 24/32/40 已满足 ≥24，无需外扩；AGENTS §18）。"""
        if self.disabled or not self.contains_point(x, y):
            return None
        return self


__all__ = ["Segmented", "SegmentedOption"]
