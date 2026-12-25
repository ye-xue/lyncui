"""
Tabs 选项卡组件
支持多个标签页切换
"""

from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple, Union, cast

from ...core import Color, Font, Rect
from ...core.animation import AnimationController, CurvedAnimation, Curves, Tween
from ...core.events import EventType
from ...core.text_utils import estimate_text_width
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._color import ColorLike
from .._focus_ring import FocusableMixin
from .._hit_area import HIT_MIN_SIZE, expand_hit_rect
from .._metrics import resolve_component_tokens, tabs_metrics
from .._semantic_colors import make_variants
from ..attributes import color_attr, reactive_attr
from ..core import BoxConstraints, Component
from ..display.close_button import CloseButton
from ..enums import ComponentSize, TabPosition, TabType
from ..motion import MotionValue, animation_manager_of, lerp_color, motion_curve, motion_duration

# 关闭按钮命中区：视觉图标以中心外扩到 HIT_MIN_SIZE（AGENTS §18：视觉与命中分离，
# 外扩只影响命中，不参与布局 / 不挤压标题文字）

# ink bar 绘制期过渡矩形（局部坐标 x, y, w, h）
_INDICATOR_RECT = Tuple[float, float, float, float]


@dataclass
class TabItem:
    """选项卡项（``key`` 为显式稳定身份）。

    ``closable``：None 时跟随 Tabs 类型（``editable-card`` 默认可关闭，
    其余类型默认不可关闭），显式 True/False 覆盖。
    """

    key: str
    label: str
    children: Optional[Component] = None
    disabled: bool = False
    icon: Optional[Component] = None
    closable: Optional[bool] = None


class _TabTitle(Component):
    """Tab 标题组件 - 直接处理点击事件"""

    def __init__(
        self,
        label: str,
        idx: int,
        tabs_ref: "Tabs",
        disabled: bool = False,
        is_active: bool = False,
        font_size: int = 14,
        icon: Optional[Component] = None,
        closable: bool = False,
        padding_x: float = 0.0,
        min_width: float = 0.0,
        **kwargs,
    ):
        # 注册点击回调
        super().__init__(on_click=self._handle_click, **kwargs)

        # 纯内部状态（无 property）
        self._label = label
        self._idx = idx
        self._tabs_ref = tabs_ref
        self._disabled = disabled
        self._is_active = is_active
        self._font_size = font_size
        self._padding_x = padding_x
        self._min_width = min_width
        self._hovered = False
        self._pressed = False
        self._icon = icon
        self._closable = closable
        self._close_hovered = False
        # 动效（批次 1，绘制期）：tab hover 文字色 / 关闭图标 color 0.3s（antd tab 按钮 all .3s）
        self._hover_motion = MotionValue(self, duration="slow", curve="default")
        self._close_motion = MotionValue(self, duration="slow", curve="default")
        self._close_button: Optional[CloseButton] = None
        if closable:
            tokens = resolve_component_tokens("Tabs", tabs_ref.size)
            # 行内关闭件：Tabs 自管轮转焦点 / 键盘 / 配色渐变；CloseButton 只负责
            # 关闭图标视觉与鼠标热区（focusable=False 不新增 Tab 停靠点）。
            self._close_button = CloseButton(
                size=self._close_icon_size(),
                box_size=self._close_icon_size(),
                color=tokens["close_color"],
                hover_color=tokens["close_hover_color"],
                active_color=tokens["close_hover_color"],
                owner=tabs_ref,
                focusable=False,
                disabled=disabled,
                on_click=lambda event: tabs_ref._on_tab_close(idx),
            )
            self.add_child(self._close_button)
        if icon is not None:
            self.add_child(icon)

        # 悬停态跟踪（EP：悬停文字 = 主色）
        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.MOUSE_UP, self._handle_mouse_up)

    def _is_disabled(self) -> bool:
        """标题自身或整个 Tabs 禁用：整体 disabled 时不显示手型光标（F-NAV-25）。"""
        return bool(self._disabled or getattr(self._tabs_ref, "disabled", False))

    def _handle_mouse_enter(self, event):
        if self._is_disabled():
            return
        self._hovered = True
        self._hover_motion.set_target(1.0)
        self.set_cursor(CursorType.HAND)
        self.request_repaint()

    def _handle_mouse_leave(self, event):
        self._hovered = False
        self._pressed = False
        self._close_hovered = False
        self._hover_motion.set_target(0.0)
        self._close_motion.set_target(0.0)
        self.request_repaint()

    def _handle_mouse_down(self, event):
        if self._is_disabled() or self._pressed:
            return
        self._pressed = True
        self.request_repaint()

    def _handle_mouse_up(self, event):
        if not self._pressed:
            return
        self._pressed = False
        self.request_repaint()

    def _sync_motion_targets(self) -> None:
        """把当前悬停态同步为动效目标（render 首行调用；只改进度不触发布局）。"""
        self._hover_motion.set_target(
            1.0 if (self._hovered and not self._is_disabled()) else 0.0
        )
        self._close_motion.set_target(1.0 if self._close_hovered else 0.0)

    def on_unmount(self):
        # 卸载时立即落位并注销 controller（保留 MotionValue 以便复挂载复用）
        self._hover_motion.snap_to(self._hover_motion.target)
        self._close_motion.snap_to(self._close_motion.target)
        super().on_unmount()

    def _icon_size(self) -> Tuple[float, float]:
        if self._icon is None:
            return (0.0, 0.0)
        raw = getattr(self._icon, "size", None)
        size = float(raw) if isinstance(raw, (int, float)) else float(self._font_size)
        return (size, size)

    def _close_icon_size(self) -> float:
        """关闭图标视觉尺寸（组件 token ``close_icon_size``，默认 AntD fontSizeSM）。"""
        return float(resolve_component_tokens("Tabs", self._tabs_ref.size)["close_icon_size"])

    def _close_slot(self) -> float:
        """关闭按钮占用的右侧宽度：``close_gap`` 间隙 + 图标。"""
        if not self._closable:
            return 0.0
        return float(resolve_component_tokens("Tabs", self._tabs_ref.size)["close_gap"]) + self._close_icon_size()

    def _close_icon_rect(self) -> Optional[Tuple[float, float, float, float]]:
        """关闭图标视觉矩形（右对齐，落在 padding_x 内）。"""
        if not self._closable:
            return None
        size = self._close_icon_size()
        return (self.width - self._padding_x - size, (self.height - size) / 2, size, size)

    def _close_rect(self) -> Optional[Tuple[float, float, float, float]]:
        """关闭按钮命中矩形：视觉图标以中心外扩到 24×24（AGENTS §18）。

        只用于命中 / 悬停反馈，绘制仍用 :meth:`_close_icon_rect` 的视觉尺寸，
        不参与布局、不挤压标题文字。
        """
        icon = self._close_icon_rect()
        if icon is None:
            return None
        x, y, w, h = icon
        return expand_hit_rect(x, y, w, h, HIT_MIN_SIZE)

    def _handle_mouse_move(self, event):
        if self._is_disabled():
            # 整体禁用：不显示手型 / 关闭悬停反馈（F-NAV-25）
            if self._close_hovered:
                self._close_hovered = False
                self._close_motion.set_target(0.0)
                self.request_repaint()
            self.set_cursor(CursorType.ARROW)
            return
        rect = self._close_rect()
        hovered = False
        if rect is not None and hasattr(event, "mouse") and event.mouse:
            x, y, w, h = rect
            hovered = x <= event.local_x <= x + w and y <= event.local_y <= y + h
        if hovered != self._close_hovered:
            self._close_hovered = hovered
            self._close_motion.set_target(1.0 if hovered else 0.0)
            self.request_repaint()
        # 标题 / 关闭按钮均用手型光标（antd tabs 可点击语义）
        self.set_cursor(CursorType.HAND)

    def _handle_click(self, event=None):
        if self._disabled or getattr(self._tabs_ref, "disabled", False):
            return
        if event is not None and getattr(event, "target", self) is not self:
            return  # 关闭件点击由 CloseButton.on_click 负责，不重复触发标题逻辑
        rect = self._close_rect()
        hit_close = self._close_hovered
        if rect is not None and event is not None:
            x, y, w, h = rect
            local_x = getattr(event, "local_x", -1)
            local_y = getattr(event, "local_y", -1)
            hit_close = hit_close or (x <= local_x <= x + w and y <= local_y <= y + h)
        if hit_close:
            self._tabs_ref._on_tab_close(self._idx)
            return
        self._tabs_ref._on_tab_click(self._idx)

    def _label_width(self) -> float:
        return max(float(self._font_size), estimate_text_width(self._label, self._font_size))

    def _content_width(self) -> float:
        """图标 + 文字宽度（不含关闭按钮占位与左右内边距）。"""
        icon_w = self._icon_size()[0]
        icon_gap = float(tabs_metrics(self._tabs_ref.size)["icon_gap"])
        return self._label_width() + (icon_w + icon_gap if icon_w > 0 else 0)

    def get_preferred_size(self) -> Tuple[float, float]:
        # 文字宽度用估算工具（与 Text 非渲染测量口径一致，避免每次构造 Text 组件）
        natural = self._content_width() + self._close_slot() + 2 * self._padding_x
        return (max(natural, self._min_width), self._font_size + 6)

    def _content_start(self) -> float:
        """图标 + 文字整体的起始 x（在关闭按钮占位之外的区域内居中）。"""
        inner = max(0.0, self.width - self._close_slot() - 2 * self._padding_x)
        return self._padding_x + max(0.0, (inner - self._content_width()) / 2)

    def _label_available_width(self) -> float:
        """标签文字实际可用宽度（扣除关闭槽 / 内边距 / 图标与图标间距）。"""
        icon_w = self._icon_size()[0]
        icon_gap = float(tabs_metrics(self._tabs_ref.size)["icon_gap"]) if self._icon is not None else 0.0
        available = self.width - self._close_slot() - 2 * self._padding_x - icon_w - icon_gap
        return max(0.0, available)

    @staticmethod
    def _fit_label(
        context: IGraphicsContext, label: str, font: Font, max_width: float
    ) -> Tuple[str, float]:
        """把标签截断到 ``max_width`` 内，溢出时追加省略号（GUIDE_design §3.4）。

        Returns:
            ``(display_text, measured_width)``；放不下任何文本（含省略号）时返回
            空串与宽度 0，调用方不绘制标签。
        """
        if not label or max_width <= 0:
            return ("", 0.0)
        full_w = float(context.measure_text(label, font)[0])
        if full_w <= max_width:
            return (label, full_w)

        ellipsis = "…"
        ellipsis_w = float(context.measure_text(ellipsis, font)[0])
        if ellipsis_w > max_width:
            return ("", 0.0)

        # 二分最大可保留前缀长度（宽度随前缀单调不减）
        best = 0
        best_w = 0.0
        low, high = 0, len(label)
        while low <= high:
            mid = (low + high) // 2
            candidate = label[:mid] + ellipsis
            width = float(context.measure_text(candidate, font)[0])
            if width <= max_width:
                best, best_w = mid, width
                low = mid + 1
            else:
                high = mid - 1
        if best <= 0:
            # 至少省略号本身放得下（上面已确认），保留一个可读的溢出提示。
            return (ellipsis, ellipsis_w)
        return (label[:best] + ellipsis, best_w)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        preferred_w, preferred_h = self.get_preferred_size()
        self.width = constraints.max_width if constraints.max_width != float("inf") else preferred_w
        self.height = constraints.max_height if constraints.max_height != float("inf") else preferred_h
        start = self._content_start()
        if self._icon is not None:
            icon_w, icon_h = self._icon_size()
            icon_y = (self.height - icon_h) / 2
            self._icon.layout(BoxConstraints.tight(icon_w, icon_h))
            self._icon.set_bounds_internal(start, icon_y, icon_w, icon_h)
        close_button = self._close_button
        if close_button is not None:
            rect = self._close_icon_rect()
            if rect is not None:
                close_x, close_y, close_size, _close_h = rect
                close_button.size = float(close_size)
                close_button.box_size = float(close_size)
                btn_w, btn_h = close_button.layout(BoxConstraints.tight(close_size, close_size))
                close_button.set_bounds_internal(close_x, close_y, btn_w, btn_h)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        n = len(self._tabs_ref.items)
        if n == 0:
            return

        tab_height = self._tabs_ref.effective_tab_height
        indicator_height = self._tabs_ref.effective_indicator_height
        content_height = tab_height - indicator_height

        tokens = resolve_component_tokens("Tabs", self._tabs_ref.size)
        tab_type = self._tabs_ref.type
        if tab_type in (TabType.CARD, TabType.EDITABLE_CARD):
            # antd card：选中 bgContainer / 未选中 fillTertiary（F-NAV-25）
            bg = tokens["card_bg_active"] if self._is_active else tokens["card_bg"]
            context.draw_rectangle(
                Rect(0, 0, self.width, tab_height),
                fill_color=bg,
                border_color=tokens["card_border"],
                border_width=int(tokens["card_border_width"]),
                radius=float(tokens["card_border_radius"]),
            )
        # line 模式：标题不绘制整块 bg_container 背景（逐标题铺色会形成条带，F-NAV-25）

        # 渲染图标 + 文字（整体居中；关闭按钮占右侧）
        self._sync_motion_targets()
        if self._disabled:
            color = tokens["item_disabled_color"]
        elif self._pressed:
            # antd `&:active { color: itemActiveColor }`（按压态优先于 hover / selected）
            color = tokens["item_active_color"]
        elif self._is_active:
            color = self._tabs_ref.effective_color
        else:
            color = tokens["item_color"]
        # hover 文字色过渡（0.3s）：从基础态插值到 colorPrimaryHover（禁用态不动）
        hover_progress = max(0.0, min(1.0, self._hover_motion.value))
        if not self._disabled and not self._pressed and hover_progress > 0.0:
            color = lerp_color(color, self._tabs_ref.effective_hover_color, hover_progress)

        _, text_h = self.get_preferred_size()
        icon_w = 0.0
        if self._icon is not None:
            icon_w = self._icon_size()[0]
            self._icon.color = color  # type: ignore[attr-defined]
            self._icon.paint(context)
        icon_gap = float(tabs_metrics(self._tabs_ref.size)["icon_gap"])
        text_x = self._content_start() + (icon_w + icon_gap if icon_w else 0)
        text_y = (content_height - text_h) / 2

        font = Font(
            size=self._font_size,
            weight=int(tokens["selected_font_weight"] if self._is_active else tokens["font_weight"]),
        )
        # 等分溢出兜底时标题矩形可能窄于自然文本宽：按实际可用宽度截断 + 省略号，
        # 绘制宽度取截断后测量宽，绝不压到相邻标签（AGENTS §18 / GUIDE_design §3.4）。
        available = self._label_available_width()
        natural_w = self._label_width()
        if natural_w <= available:
            # 快路径：宽度充足时沿用估算宽度（与改动前一致，render 不做平台测量）
            label, text_w = self._label, natural_w
        else:
            # 等分溢出兜底：按精确可用宽度截断 + 省略号，绝不压到相邻标签
            label, text_w = self._fit_label(context, self._label, font, available)
        if label:
            context.draw_text(
                label,
                Rect(text_x, text_y, text_w, text_h),
                font,
                color,
            )

        # 关闭图标：AntD tab-remove 无底色，默认 colorTextDescription，悬停 colorText（0.3s 过渡）
        rect = self._close_icon_rect()
        close_button = self._close_button
        if rect is not None and close_button is not None:
            x, y, size, h = rect
            close_progress = max(0.0, min(1.0, self._close_motion.value))
            if self._disabled or getattr(self._tabs_ref, "disabled", False):
                close_color = tokens["item_disabled_color"]
            else:
                close_color = lerp_color(tokens["close_color"], tokens["close_hover_color"], close_progress)
            # 宿主自管配色渐变（动效进度由 _TabTitle 的 MotionValue 驱动）
            close_button.color = close_color
            close_button.hover_color = close_color
            close_button.active_color = close_color
            close_button.paint(context)


class _TabAddButton(Component):
    """``editable-card`` 的“+”新增按钮。"""

    def __init__(self, tabs_ref: "Tabs"):
        super().__init__()
        self._tabs_ref = tabs_ref
        self._hovered = False
        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_CLICK, self._handle_click)

    def _handle_mouse_enter(self, event):
        self._hovered = True
        # 光标走平台 API（原 ``self.cursor = "hand"`` 是死属性，不生效）
        self.set_cursor(CursorType.HAND)
        self.request_repaint()

    def _handle_mouse_leave(self, event):
        self._hovered = False
        self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    def _handle_click(self, event=None):
        self._tabs_ref._on_add_click()

    def get_preferred_size(self) -> Tuple[float, float]:
        width = float(tabs_metrics(self._tabs_ref.size)["add_button_width"])
        return (width, float(self._tabs_ref.effective_tab_height))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        bar = float(self._tabs_ref.effective_tab_height)
        add_width = float(tabs_metrics(self._tabs_ref.size)["add_button_width"])
        width = min(add_width, constraints.max_width) if constraints.max_width != float("inf") else add_width
        self.width, self.height = constraints.constrain(width, bar)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        tokens = resolve_component_tokens("Tabs", self._tabs_ref.size)
        if self._tabs_ref.type is TabType.EDITABLE_CARD:
            context.draw_rectangle(
                Rect(0, 0, self.width, self.height),
                fill_color=tokens["add_bg_hover"] if self._hovered else tokens["add_bg"],
                border_color=tokens["card_border"],
                border_width=int(tokens["card_border_width"]),
                radius=float(tokens["card_border_radius"]),
            )
        elif self._hovered:
            context.draw_rectangle(Rect(0, 0, self.width, self.height), fill_color=tokens["add_bg"])
        color = tokens["add_color_hover"] if self._hovered else tokens["add_color"]
        cx, cy = self.width / 2, self.height / 2
        half = float(tokens["add_icon_size"]) / 2
        context.draw_line(cx - half, cy, cx + half, cy, color, 1.5)
        context.draw_line(cx, cy - half, cx, cy + half, color, 1.5)


class Tabs(FocusableMixin, Component):
    """
    选项卡组件

    Tabs
    ├── _tab_titles (多个 _TabTitle 子组件，按内容宽度排列 + 固定间距，对齐 AntD)
    └── content children (TabItem.children 子组件)

    """

    # ── 声明式属性（reactive_attr）──
    color: Optional[Color] = color_attr(default=None, invalidates="layout")
    tab_height: Optional[int] = reactive_attr(default=None, invalidates="layout")
    indicator_height: Optional[int] = reactive_attr(default=None, invalidates="layout")
    tab_position = reactive_attr(default=TabPosition.TOP, invalidates="layout", enum=TabPosition)

    # active_key/items/size/font_size/type 保留手写 property：
    # setter 含条件校验、子组件重建（_rebuild_tab_titles）
    _active_key: str
    _items: List[TabItem]
    _type: TabType
    _tab_bar_extra_content: Optional[Component]
    #: 键盘焦点所在标题索引（roving focus；-1 表示未同步，F-NAV-05）
    _focus_index: int
    #: 标题布局快照：索引 → (x, y, width, height)（layout 后写入，render / 焦点环只读）
    _title_rects: Dict[int, Tuple[float, float, float, float]]
    #: 竖向标签栏宽度（layout 结果；水平标签为 0）——分割线 / 内容区 / ink bar 同源
    _bar_width: float

    @property
    def type(self) -> TabType:
        """选项卡样式（line / card / editable-card）。"""
        return self._type

    @type.setter
    def type(self, value: Union[TabType, str]):
        converted = self.convert_enum(value, TabType)
        if self._type == converted:
            return
        self._type = converted
        self._rebuild_tab_titles()
        self.request_layout()

    @property
    def active_key(self) -> str:
        """当前激活 key（程序赋值静默；用户切换才触发 on_change）。"""
        return self._active_key

    @active_key.setter
    def active_key(self, key: str):
        if key == self._active_key:
            return
        item = self._item_by_key(key)
        if item is None:
            raise ValueError(f"Tabs.active_key 包含未知 key: {key!r}")
        if item.disabled:
            raise ValueError(f"Tabs 不能选中禁用项: {key!r}")
        self._active_key = key
        self._update_child_visibility()
        self._rebuild_tab_titles()
        self.request_layout()

    @property
    def on_change(self) -> Optional[Callable[[str], None]]:
        return self._on_change

    @on_change.setter
    def on_change(self, value: Optional[Callable[[str], None]]):
        self._on_change = value

    @property
    def on_edit(self) -> Optional[Callable[[Optional[str], str], None]]:
        """编辑回调 ``(key, action)``：``action`` 为 ``"add"`` / ``"remove"``。

        add 时 key 为 None；remove 为被关闭标签的 key（条目移除由调用方更新 items）。
        """
        return self._on_edit

    @on_edit.setter
    def on_edit(self, value: Optional[Callable[[Optional[str], str], None]]):
        self._on_edit = value

    @property
    def tab_bar_extra_content(self) -> Optional[Component]:
        """选项卡栏右侧（top/bottom）或底部（left/right）的额外内容。"""
        return self._tab_bar_extra_content

    @tab_bar_extra_content.setter
    def tab_bar_extra_content(self, value: Optional[Component]):
        if self._tab_bar_extra_content is value:
            return
        old = self._tab_bar_extra_content
        if old is not None:
            self.remove_child(old)
        self._tab_bar_extra_content = value
        if value is not None:
            self.add_child(value)
        self.request_layout()

    def _item_by_key(self, key: str) -> Optional[TabItem]:
        for item in self._items:
            if item.key == key:
                return item
        return None

    def _active_index_of(self) -> int:
        for index, item in enumerate(self._items):
            if item.key == self._active_key:
                return index
        return -1

    @property
    def items(self) -> List[TabItem]:
        return self._items

    @items.setter
    def items(self, value: List[TabItem]):
        seen = set()
        for item in value or []:
            if not item.key:
                raise ValueError("TabItem 必须提供非空 key")
            if item.key in seen:
                raise ValueError(f"TabItem key 重复: {item.key!r}")
            seen.add(item.key)
        previous_items = list(self._items)
        self._items = value or []
        if self._active_key not in seen:
            self._active_key = ""
        # 自动选中首个可用项必须在重建标题之前：_TabTitle 构造时快照 is_active，
        # 否则默认激活标签不高亮（指示条却在它下面）。
        if not self._active_key:
            for item in self._items:
                if not item.disabled:
                    self._active_key = item.key
                    break
        self._rebuild_tab_titles()
        # 内容子组件按新 items 对齐：移除离开的、补齐新增的（幂等，不重复 add_child）
        live_children = [item.children for item in self._items if item.children is not None]
        for old_item in previous_items:
            child = old_item.children
            if child is not None and child not in live_children and child in self._children:
                self.remove_child(child)
        for child in live_children:
            if child not in self._children:
                self.add_child(child)
        self._update_child_visibility()
        self.request_layout()

    @property
    def effective_color(self) -> Color:
        """最终生效的主色（用户值优先于组件 token ``item_selected_color``）。"""
        if self.color is not None:
            return self.color
        return cast(Color, resolve_component_tokens("Tabs", self._size)["item_selected_color"])

    @property
    def effective_hover_color(self) -> Color:
        """悬停色：自定义主色按 AntD 色板派生，否则组件 token ``item_hover_color``。"""
        theme = theme_manager.current_theme
        if self.color is not None:
            return make_variants(self.color, theme=theme).hover
        return cast(Color, resolve_component_tokens("Tabs", self._size)["item_hover_color"])

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值优先于 size 档位默认值）。"""
        if self._font_size is not None:
            return int(self._font_size)
        return tabs_metrics(self._size)["font_size"]

    @property
    def font_size(self) -> Optional[int]:
        return self._font_size

    @font_size.setter
    def font_size(self, value: Optional[int]):
        self._font_size = value
        self._rebuild_tab_titles()
        self.request_layout()

    _size: ComponentSize

    @property
    def size(self) -> ComponentSize:
        return self._size

    @size.setter
    def size(self, value: Union[ComponentSize, str]):
        converted = self.convert_enum(value, ComponentSize)
        if self._size == converted:
            return
        self._size = converted
        # tab 标题组件快照了字号，size 变化需重建
        self._rebuild_tab_titles()
        self.request_layout()

    @property
    def effective_tab_height(self) -> int:
        """最终生效的选项卡高度（用户值优先于 size 档位默认值）。"""
        if self.tab_height is not None:
            return int(self.tab_height)
        return tabs_metrics(self._size)["tab_height"]

    @property
    def effective_indicator_height(self) -> int:
        """最终生效的指示条高度（用户值优先于 metrics 默认值）。"""
        if self.indicator_height is not None:
            return int(self.indicator_height)
        return tabs_metrics(self._size)["indicator_height"]

    def _is_card_type(self) -> bool:
        return self._type in (TabType.CARD, TabType.EDITABLE_CARD)

    def _tab_gap(self) -> float:
        """水平标签间距：line 用 AntD horizontalItemGutter，卡片用 cardGutter。"""
        metrics = tabs_metrics(self._size)
        return float(metrics["card_gap"] if self._is_card_type() else metrics["gap"])

    def _title_padding_x(self) -> float:
        """标题左右内边距：line 为 0（指示条与文字等宽），卡片走 cardPadding。"""
        return float(tabs_metrics(self._size)["card_padding_x"]) if self._is_card_type() else 0.0

    def _title_min_width(self) -> float:
        return float(tabs_metrics(self._size)["min_tab_width"]) if self._is_card_type() else 0.0

    def _horizontal_title_widths(self, avail: float) -> List[float]:
        """水平标签宽度：按内容自适应（对齐 AntD），放不下时退回等分。"""
        titles = self._tab_titles
        if not titles:
            return []
        gap = self._tab_gap()
        natural = [title.get_preferred_size()[0] for title in titles]
        if sum(natural) + gap * (len(titles) - 1) <= avail:
            return natural
        # 溢出兜底：等分（AntD 的滚动箭头尚未实现，宁可压缩也不越界）
        even = max(
            float(tabs_metrics(self._size)["min_tab_width"]),
            (avail - gap * (len(titles) - 1)) / len(titles),
        )
        return [even] * len(titles)

    def __init__(
        self,
        items: Optional[List[TabItem]] = None,
        active_key: Optional[str] = None,
        on_change: Optional[Callable[[str], None]] = None,
        color: Optional[ColorLike] = None,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        tab_height: Optional[int] = None,
        font_size: Optional[int] = None,
        indicator_height: Optional[int] = None,
        type: Union[TabType, str] = TabType.LINE,
        tab_position: Union[TabPosition, str] = TabPosition.TOP,
        on_edit: Optional[Callable[[Optional[str], str], None]] = None,
        tab_bar_extra_content: Optional[Component] = None,
        **kwargs,
    ):
        """
        Args:
            items: 选项卡项列表（每项必须有显式唯一 key）
            active_key: 当前激活 key（None 时选择首个可用项）
            on_change: 用户切换回调，接收激活 key
            color: 主题色（指示条颜色）
            size: 组件尺寸（ComponentSize 或字符串 small/default/large），决定选项卡高度/字号的默认值
            tab_height: 选项卡高度（None 使用 size 档位默认值）
            font_size: 标题字体大小（None 使用 size 档位默认值）
            indicator_height: 底部指示条高度（None 时使用 metrics 默认值）
            type: 外观（line / card / editable-card）
            tab_position: 标签栏位置（top / bottom / left / right）
            on_edit: 编辑回调 ``(key, action)``：action 为 "add"（key=None）/ "remove"
                （editable-card 的“+”与关闭按钮触发；条目增删由调用方更新 items）
            tab_bar_extra_content: 标签栏附加内容（Component）
            **kwargs: 基类 Component 参数（如 key, id, on_click 等）
        """
        super().__init__(**kwargs)

        # 纯内部状态（无 property）
        self._on_change = on_change
        self._active_key = ""
        # size setter 有相等性守卫（守卫会先读字段），super 后、setter 前初始化
        self._size = ComponentSize.MEDIUM
        self._type = TabType.LINE
        self._items = items or []
        self._tab_titles: List[_TabTitle] = []
        self._title_rects = {}
        self._content_rect: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
        # 竖向标签栏宽度（layout 后写入）：分割线 / 内容区 / ink bar 只读此出口，
        # 不得再用 _title_rects 的内缩宽度换算（会与 vertical_pad_x 的留白混淆）。
        self._bar_width = 0.0
        self._on_edit = on_edit
        self._tab_bar_extra_content: Optional[Component] = None
        self._add_button: Optional[_TabAddButton] = None
        # 键盘焦点标题索引（roving focus；首次获得焦点时对齐到激活项）
        self._focus_index = -1
        # ink bar 动效（antd 签名动效）：绘制期 Tween(x,w)/(y,h)，0.3s theme.duration_slow。
        # 起点/目标在 layout 后按新 _title_rects 计算；首帧直接落位；动画帧禁止 request_layout。
        self._ink_display: Optional[_INDICATOR_RECT] = None
        self._ink_target: Optional[_INDICATOR_RECT] = None
        self._ink_tweens: Optional[Tuple[Tween, Tween, Tween, Tween]] = None
        self._ink_ctrl = AnimationController(0.0)
        self._ink_curved = CurvedAnimation(self._ink_ctrl, Curves.ease_in_out)
        self._ink_ctrl.add_listener(self._on_ink_frame)

        # property 参数走 setter（color/tab_height/font_size/indicator_height 需在 _rebuild_tab_titles 之前赋值；
        # size setter 会触发 _rebuild_tab_titles，须在其后）
        self.color = color  # type: ignore[assignment]
        self.tab_height = tab_height
        self.font_size = font_size
        self.indicator_height = indicator_height
        self.type = self.convert_enum(type, TabType)
        self.tab_position = self.convert_enum(tab_position, TabPosition)
        self.size = self.convert_enum(size, ComponentSize)

        self.items = items or []

        if active_key is not None:
            self.active_key = active_key

        for item in self._items:
            if item.children:
                self.add_child(item.children)
        self._update_child_visibility()
        self.tab_bar_extra_content = tab_bar_extra_content

        # 焦点：注册 FocusManager + 焦点环（FocusableMixin）；方向键在标题间切换，
        # Enter / Space 激活当前标题（F-NAV-05）。
        self._init_focusable()
        self.on(EventType.KEY_DOWN, self._handle_key_down)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.FOCUS_IN, self._on_focus_in)
        self.on(EventType.FOCUS_OUT, self._on_focus_out)

    # ==================== 焦点 / 键盘 ====================

    def _focusable_indices(self) -> List[int]:
        """可聚焦（未禁用）的标题索引，按声明顺序。"""
        return [index for index, item in enumerate(self._items) if not item.disabled]

    def _sync_focus_index(self) -> None:
        """把焦点索引对齐到可用标题：无效时回落到激活项，其次首个可用项。"""
        allowed = self._focusable_indices()
        if self._focus_index in allowed:
            return
        active = self._active_index_of()
        self._focus_index = active if active in allowed else (allowed[0] if allowed else -1)

    def _on_focus_in(self, event=None) -> None:
        self._sync_focus_index()
        self.request_repaint()

    def _on_focus_out(self, event=None) -> None:
        self.request_repaint()

    def _title_index_at(self, x: float, y: float) -> int:
        """局部坐标 → 标题索引（未命中返回 -1，负坐标不做 int 截断）。"""
        for index, (tx, ty, tw, th) in self._title_rects.items():
            if tx <= x < tx + tw and ty <= y < ty + th:
                return index
        return -1

    def _handle_mouse_down(self, event) -> None:
        """点击标题时请求焦点并同步键盘焦点索引（鼠标 + 键盘共用焦点环）。"""
        if self.disabled or event is None or not hasattr(event, "local_x"):
            return
        index = self._title_index_at(event.local_x, event.local_y)
        if index < 0 or not (0 <= index < len(self._items)):
            return
        if not self._items[index].disabled:
            self._focus_index = index
        self.request_focus()
        self.request_repaint()

    def _move_focus(self, step: int) -> bool:
        """在可聚焦标题间循环移动（跳过禁用项）。"""
        allowed = self._focusable_indices()
        if not allowed:
            return False
        self._sync_focus_index()
        if self._focus_index not in allowed:
            self._focus_index = allowed[0]
        else:
            position = allowed.index(self._focus_index)
            self._focus_index = allowed[(position + step) % len(allowed)]
        self.request_repaint()
        return True

    def _activate_focused(self) -> None:
        """Enter / Space：激活当前焦点标题（复用鼠标点击的切换语义）。"""
        self._sync_focus_index()
        if not (0 <= self._focus_index < len(self._items)):
            return
        if self._items[self._focus_index].disabled:
            return
        self._on_tab_click(self._focus_index)
        self.request_repaint()

    def _handle_key_down(self, event) -> None:
        """键盘导航：方向键切换焦点并激活（WAI-ARIA tabs 自动激活语义），
        Enter / Space 激活当前焦点标题（手动激活模式 / 重复确认均幂等）。"""
        if event.target is not self or self.disabled or not self.is_focused():
            return
        key = getattr(event, "key", None)
        if key is None:
            return
        name = key.key_name
        handled = True
        if name in ("ArrowLeft", "ArrowUp"):
            self._move_focus(-1)
            self._activate_focused()
        elif name in ("ArrowRight", "ArrowDown"):
            self._move_focus(1)
            self._activate_focused()
        elif name in ("Enter", "Space"):
            self._activate_focused()
        else:
            handled = False
        if handled:
            event.stop_propagation()

    def _paint_focus_ring_at_title(self, context) -> None:
        """在当前焦点标题处绘制统一焦点环（仅聚焦时，绘制期属性）。"""
        if self.disabled or not self.is_focused():
            return
        self._sync_focus_index()
        rect = self._title_rects.get(self._focus_index)
        if rect is None:
            return
        x, y, w, h = rect
        self.paint_focus_ring(
            context,
            Rect(x, y, w, h),
            radius=float(resolve_component_tokens("Tabs", self.size)["card_border_radius"]),
            border_width=theme_manager.current_theme.line_width,
        )

    def on_mount(self):
        """挂载时注册主题监听：主题切换时重建 tab 标题（标题组件快照了主题字号）。"""
        super().on_mount()
        theme_manager.add_listener(self._on_theme_changed)

    def on_unmount(self):
        self._stop_indicator_animation()
        theme_manager.remove_listener(self._on_theme_changed)
        super().on_unmount()

    def _on_theme_changed(self, theme_name: str):
        self._rebuild_tab_titles()
        self.request_layout()

    def _on_tab_close(self, idx: int):
        """关闭按钮：回调 on_edit(key, "remove")，不自动移除条目（由调用方更新 items）。"""
        if self.disabled or not 0 <= idx < len(self._items):
            return
        item = self._items[idx]
        if item.key == "__add__":
            return
        if self._on_edit is not None:
            self._on_edit(item.key, "remove")

    def _on_add_click(self):
        """“+”按钮：回调 on_edit(None, "add")，条目增删由调用方更新 items。"""
        if self.disabled:
            return
        if self._on_edit is not None:
            self._on_edit(None, "add")

    def _on_tab_click(self, idx: int):
        if self.disabled:
            return
        item = self._items[idx]
        if item.disabled or item.key == self._active_key:
            return
        self._active_key = item.key
        self._update_child_visibility()
        self._rebuild_tab_titles()
        if self._on_change:
            self._on_change(item.key)
        self.request_layout()

    # ==================== ink bar 过渡（antd 签名动效，绘制期） ====================

    def _active_indicator_rect(self) -> Optional[_INDICATOR_RECT]:
        """由 layout 结果计算 ink bar 目标矩形（line 外观 / 有激活项时）。"""
        active_idx = self._active_index_of()
        if self.type is not TabType.LINE or not (0 <= active_idx < len(self._items)):
            return None
        rect = self._title_rects.get(active_idx)
        if rect is None:
            return None
        x, y, w, h = rect
        ind = float(self.effective_indicator_height)
        position = self.tab_position
        if position is TabPosition.TOP:
            return (x, y + h - ind, w, ind)
        if position is TabPosition.BOTTOM:
            return (x, y, w, ind)
        # antd `.ant-tabs-left ... .ant-tabs-ink-bar { right: 0 }` /
        # `.ant-tabs-right ... { left: 0 }`：竖向 ink bar 贴着标签栏与内容区的边界，
        # 而不是标题文字矩形（标题矩形两侧还留有 vertical_pad_x 内边距）。
        if position is TabPosition.LEFT:
            return (max(0.0, self._bar_width - ind), y, ind, h)
        return (max(0.0, self.width - self._bar_width), y, ind, h)

    def _sync_indicator(self) -> None:
        """layout 完成后对齐 ink bar。

        - 首帧 / 首次启用 line 外观：直接落位（无动画）；
        - 目标变化（切换 / 尺寸变化）：从当前显示矩形 Tween 到新目标（可中断续播）；
        - 动效关闭 / 无 ``animation_manager``：直接跳终值。
        """
        target = self._active_indicator_rect()
        if target is None:
            self._stop_indicator_animation()
            self._ink_display = None
            self._ink_target = None
            return
        if self._ink_target is not None and target == self._ink_target:
            return
        if self._ink_target is None:
            self._ink_target = target
            self._ink_display = target
            return
        begin = self._ink_display if self._ink_display is not None else self._ink_target
        # antd Tabs ink bar：width / left / right 过渡 0.3s（theme.duration_slow）
        duration = motion_duration("slow")
        manager = animation_manager_of(self)
        if duration <= 0.0 or manager is None or begin == target:
            self._stop_indicator_animation()
            self._ink_target = target
            self._ink_display = target
            self.request_repaint()
            return
        self._ink_tweens = (
            Tween(begin[0], target[0]),
            Tween(begin[1], target[1]),
            Tween(begin[2], target[2]),
            Tween(begin[3], target[3]),
        )
        self._ink_target = target
        self._ink_curved._curve = motion_curve("default")
        self._ink_ctrl.duration = duration
        self._ink_ctrl.reset()
        self._ink_ctrl.forward()
        manager.register(self._ink_ctrl)

    def _on_ink_frame(self) -> None:
        """controller listener：绘制期 Tween 求值并逐帧失效（禁止逐帧布局）。"""
        tweens = self._ink_tweens
        if tweens is None:
            return
        progress = self._ink_curved.value
        self._ink_display = (
            float(tweens[0].lerp(progress)),
            float(tweens[1].lerp(progress)),
            float(tweens[2].lerp(progress)),
            float(tweens[3].lerp(progress)),
        )
        if not self._ink_ctrl.is_animation_active():
            self._ink_display = self._ink_target
            self._ink_tweens = None
        self.request_repaint()

    def _stop_indicator_animation(self) -> None:
        if self._ink_tweens is None:
            return
        self._ink_tweens = None
        self._ink_ctrl.stop()
        manager = animation_manager_of(self)
        if manager is not None:
            manager.unregister(self._ink_ctrl)

    def _is_item_closable(self, item: TabItem) -> bool:
        if item.closable is not None:
            return bool(item.closable)
        return self._type is TabType.EDITABLE_CARD

    def _rebuild_tab_titles(self):
        """重建 tab 标题子组件"""
        # 移除旧的 tab titles（运行期重建：走卸载语义）
        for title in self._tab_titles:
            if title in self._children:
                self.remove_child(title)
        self._tab_titles.clear()

        # 创建新的 tab titles：插回子组件列表前部（与内容 child 的树序一致）
        for i, item in enumerate(self._items):
            is_active = item.key == self._active_key
            title = _TabTitle(
                label=item.label,
                idx=i,
                tabs_ref=self,
                disabled=item.disabled,
                is_active=is_active,
                font_size=self.effective_font_size,
                icon=item.icon,
                closable=self._is_item_closable(item),
                padding_x=self._title_padding_x(),
                min_width=self._title_min_width(),
            )
            self._tab_titles.append(title)
            self.insert_child(i, title)

        self._rebuild_add_button(len(self._items))

    def _rebuild_add_button(self, insert_at: int) -> None:
        if self._add_button is not None:
            if self._add_button in self._children:
                self.remove_child(self._add_button)
            self._add_button = None
        if self._type is not TabType.EDITABLE_CARD:
            return
        self._add_button = _TabAddButton(self)
        self.insert_child(insert_at, self._add_button)

    def _update_child_visibility(self):
        for i, item in enumerate(self._items):
            if item.children:
                item.children.visible = item.key == self._active_key

    def get_preferred_size(self) -> Tuple[float, float]:
        return (300, self.effective_tab_height + 100)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        self.width = constraints.max_width if constraints.max_width != float("inf") else max(constraints.min_width, 300)
        bar = float(self.effective_tab_height)
        n = len(self._items)
        position = self.tab_position
        horizontal_bar = position in (TabPosition.TOP, TabPosition.BOTTOM)

        extra_w = extra_h = 0.0
        if self._tab_bar_extra_content is not None:
            if horizontal_bar:
                extra_w, extra_h = self._tab_bar_extra_content.layout(
                    BoxConstraints.loose(max(60.0, self.width * 0.4), bar)
                )
            else:
                extra_w, extra_h = self._tab_bar_extra_content.get_preferred_size()

        add_w = float(tabs_metrics(self._size)["add_button_width"]) if self._add_button is not None else 0.0
        title_gap = self._tab_gap()
        # antd `horizontalMargin: 0 0 margin(16)px 0`：仅水平（line / card）nav 生效
        margin_below = (
            float(tabs_metrics(self._size)["horizontal_margin"]) if horizontal_bar else 0.0
        )
        self._title_rects.clear()
        self._bar_width = 0.0
        if horizontal_bar:
            extra_gap = float(tabs_metrics(self._size)["extra_gap"])
            avail = max(0.0, self.width - extra_w - add_w - (extra_gap if extra_w else 0))
            widths = self._horizontal_title_widths(avail)
            bar_y = 0.0 if position is TabPosition.TOP else None  # 高度确定后再定
            pen_x = 0.0
            for i, (title, title_w) in enumerate(zip(self._tab_titles, widths)):
                title.layout(BoxConstraints.tight(title_w, bar))
                self._title_rects[i] = (pen_x, bar_y or 0.0, title_w, bar)
                pen_x += title_w + title_gap
            title_right = pen_x
            if self._add_button is not None:
                self._add_button.layout(BoxConstraints.tight(add_w, bar))
            # antd `horizontalMargin: 0 0 margin(16)px 0`：line 型 nav 与内容之间留 16px
            content_max_h = (
                constraints.max_height - bar - margin_below
                if constraints.max_height != float("inf")
                else float("inf")
            )
            content_max_w = self.width
            content_x = 0.0
            content_y = bar + margin_below
        else:
            metrics = tabs_metrics(self._size)
            bar_w = min(160.0, max(80.0, self.width * 0.3))
            self._bar_width = bar_w
            # antd `verticalItemPadding: paddingXS(8)px paddingLG(24)px` +
            # `verticalItemMargin: margin(16)px 0 0 0`：竖向标签左右留白、项间 16px 间距
            title_h = bar
            vgap = float(metrics["vertical_gap"])
            vpad_x = float(metrics["vertical_pad_x"])
            vpad_y = float(metrics["vertical_pad_y"])
            for i, title in enumerate(self._tab_titles):
                title.layout(BoxConstraints.tight(bar_w, title_h))
                title_x = 0.0 if position is TabPosition.LEFT else self.width - bar_w
                title.set_bounds_internal(
                    title_x + vpad_x, i * (title_h + vgap) + vpad_y, bar_w - vpad_x * 2, title_h
                )
                self._title_rects[i] = (
                    title_x + vpad_x,
                    i * (title_h + vgap) + vpad_y,
                    bar_w - vpad_x * 2,
                    title_h,
                )
            if self._add_button is not None:
                self._add_button.layout(BoxConstraints.tight(bar_w, bar))
            content_max_h = constraints.max_height
            content_max_w = self.width - bar_w
            content_x = bar_w if position is TabPosition.LEFT else 0.0
            content_y = 0.0

        # 布局内容区域
        content_height = 0.0
        active_idx = self._active_index_of()
        if 0 <= active_idx < n:
            active_child = self._items[active_idx].children
            if active_child:
                content_constraints = BoxConstraints(
                    min_width=0,
                    max_width=max(0.0, content_max_w),
                    min_height=0,
                    max_height=max(0.0, content_max_h) if content_max_h != float("inf") else float("inf"),
                )
                child_w, child_h = active_child.layout(content_constraints)
                active_child.set_bounds_internal(content_x, content_y, child_w, child_h)
                content_height = child_h

        if horizontal_bar:
            # 内容从 bar + horizontalMargin 处开始绘制，总高必须把这段间距计入；
            # 否则内容区底边会超出 Tabs 自身高度，被父容器裁切（Tabs 内容显示不完整）。
            desired_h = bar + margin_below + max(content_height, 50)
        else:
            desired_h = max(bar * max(1, n) + extra_h, content_height, 80)
        if constraints.max_height != float("inf"):
            desired_h = min(desired_h, constraints.max_height)
        self.height = max(constraints.min_height, desired_h)

        # 位置/额外内容/内容区重新定位（高度确定后）
        if horizontal_bar:
            bar_y = 0.0 if position is TabPosition.TOP else self.height - bar
            for i, title in enumerate(self._tab_titles):
                x, _y, w, h = self._title_rects[i]
                title.set_bounds_internal(x, bar_y, w, h)
                self._title_rects[i] = (x, bar_y, w, h)
            if self._tab_bar_extra_content is not None:
                ew, eh = self._tab_bar_extra_content.layout(
                    BoxConstraints.loose(max(60.0, self.width * 0.4), bar)
                )
                self._tab_bar_extra_content.set_bounds_internal(
                    max(0.0, self.width - ew - float(tabs_metrics(self._size)["extra_gap"])),
                    bar_y + (bar - eh) / 2,
                    ew,
                    eh,
                )
            if self._add_button is not None:
                self._add_button.set_bounds_internal(title_right, bar_y, self._add_button.width, bar)
            content_h = max(0.0, self.height - bar - margin_below)
            content_top = bar_y + bar + margin_below if position is TabPosition.TOP else 0.0
            self._content_rect = (0.0, content_top, self.width, content_h)
            if position is TabPosition.BOTTOM and 0 <= active_idx < n and self._items[active_idx].children:
                child = self._items[active_idx].children
                assert child is not None
                child.set_bounds_internal(0.0, 0.0, child.width, child.height)
        else:
            bar_w = self._bar_width
            if self._tab_bar_extra_content is not None:
                ew, eh = self._tab_bar_extra_content.layout(BoxConstraints.loose(bar_w, 40))
                x = 0.0 if position is TabPosition.LEFT else self.width - bar_w
                self._tab_bar_extra_content.set_bounds_internal(x, n * bar, ew, eh)
            if self._add_button is not None:
                add_y = (n + (1 if self._tab_bar_extra_content is not None else 0)) * bar
                add_x = 0.0 if position is TabPosition.LEFT else self.width - self._add_button.width
                self._add_button.set_bounds_internal(add_x, add_y, self._add_button.width, bar)
            # 内容区从标签栏外沿开始：不能用标题内缩矩形（bar_w - 2 * vertical_pad_x），
            # 否则内容会压进标签栏、ink bar 也随之落进内容区。
            content_w = max(0.0, self.width - bar_w)
            content_x = bar_w if position is TabPosition.LEFT else 0.0
            self._content_rect = (content_x, 0.0, content_w, self.height)
            if 0 <= active_idx < n and self._items[active_idx].children:
                child = self._items[active_idx].children
                assert child is not None
                child.set_bounds_internal(content_x, 0.0, child.width, child.height)

        # ink bar 目标必须在布局完成后按新 _title_rects 计算（切换时标题已重建）
        self._sync_indicator()
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        n = len(self._items)
        if n == 0:
            return
        bar = float(self.effective_tab_height)
        position = self.tab_position
        tokens = resolve_component_tokens("Tabs", self.size)
        separator_color = tokens["card_border"]
        separator_width = int(tokens["card_border_width"])

        for title in self._tab_titles:
            title.paint(context)

        # 分隔线
        if position in (TabPosition.TOP, TabPosition.BOTTOM):
            line_y = bar if position is TabPosition.TOP else self.height - bar
            context.draw_line(0, line_y, self.width, line_y, separator_color, separator_width)
        else:
            # 分割线在标签栏与内容区的边界（标签栏外沿），与竖向 ink bar 同源
            line_x = self._bar_width if position is TabPosition.LEFT else self.width - self._bar_width
            context.draw_line(line_x, 0, line_x, self.height, separator_color, separator_width)

        # 指示条（line 外观）：绘制期 Tween 插值矩形（动画帧不触发布局）
        active_idx = self._active_index_of()
        if self.type is TabType.LINE and self._ink_display is not None:
            ink_x, ink_y, ink_w, ink_h = self._ink_display
            ink_color = self.color if self.color is not None else tokens["ink"]
            context.draw_rectangle(Rect(ink_x, ink_y, ink_w, ink_h), fill_color=ink_color)

        if self._add_button is not None and self._add_button.visible:
            self._add_button.paint(context)

        if self._tab_bar_extra_content is not None and self._tab_bar_extra_content.visible:
            self._tab_bar_extra_content.paint(context)

        if 0 <= active_idx < n:
            active_child = self._items[active_idx].children
            if active_child:
                active_child.paint(context)

        # focus-visible：焦点环最后绘制，避免被内容区底色覆盖（绘制期属性，不触发布局）
        self._paint_focus_ring_at_title(context)

    def find_component_at(self, x, y):
        """标题按实际矩形命中；内容区 / extra 递归查找。"""
        if not self.contains_point(x, y):
            return None

        title_index = self._title_index_at(x, y)
        if 0 <= title_index < len(self._tab_titles):
            title = self._tab_titles[title_index]
            close_button = title._close_button
            if close_button is not None and title._closable:
                hit = close_button.find_component_at(
                    x - title.offset_x - close_button.offset_x,
                    y - title.offset_y - close_button.offset_y,
                )
                if hit is not None:
                    return hit
            return title
        if self._add_button is not None and self._add_button.visible:
            bx, by = self._add_button.offset_x, self._add_button.offset_y
            if self._add_button.find_component_at(x - bx, y - by) is not None:
                return self._add_button
        if self._tab_bar_extra_content is not None and self._tab_bar_extra_content.visible:
            ex, ey = self._tab_bar_extra_content.offset_x, self._tab_bar_extra_content.offset_y
            result = self._tab_bar_extra_content.find_component_at(x - ex, y - ey)
            if result is not None:
                return result

        active_idx = self._active_index_of()
        if 0 <= active_idx < len(self._items):
            active_child = self._items[active_idx].children
            if active_child and active_child.visible:
                result = active_child.find_component_at(x - active_child.offset_x, y - active_child.offset_y)
                if result:
                    return result
        return self
