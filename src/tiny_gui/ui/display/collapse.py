"""Collapse 折叠面板组件（active_key 数据源 + 稳定 key）。"""

from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple

from ...core import Font, Rect
from ...core.animation import AnimationController, CurvedAnimation, Curves
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from .._focus_ring import FocusableMixin, focus_ring_bounds, paint_focus_ring
from .._glyph_cache import paint_glyph_cached
from .._metrics import collapse_metrics, resolve_component_tokens
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..motion import animation_manager_of, motion_curve, motion_duration
from .icons import Right

# antd Collapse 展开箭头旋转 90°（motionEaseInOut，与高度过渡同为 0.3s =
# theme.duration_slow）；箭头角度直接用 item 展开进度驱动，不新增 controller。
_ARROW_ROTATE_DEG = 90.0


@dataclass
class CollapseItem:
    """折叠面板项（``key`` 为显式稳定身份）。"""

    label: str
    key: str
    children: Optional[Component] = None
    extra: Optional[Component] = None
    show_arrow: bool = True
    disabled: bool = False
    # 展开动画进度（0~1，由 Collapse 驱动，不属于用户配置）
    _progress: float = field(default=0.0, init=False, repr=False)
    _anim_from: float = field(default=0.0, init=False, repr=False)


class Collapse(FocusableMixin, Component):
    """折叠面板组件（active_key 为唯一展开状态源）。

    焦点：可聚焦（FocusableMixin），方向键在表头间移动焦点，Enter / Space
    展开/收起当前表头，聚焦表头绘制统一焦点环（F-DB-01）。
    """

    accordion = reactive_attr(default=False, invalidates="layout")
    _expand_icon: Optional[Callable[[bool], Component]]
    _expand_icon_cache: dict
    #: 键盘焦点所在表头索引（-1 = 无面板项）
    _focus_item_index: int

    def __init__(
        self,
        items: Optional[List[CollapseItem]] = None,
        active_key: Optional[List[str]] = None,
        accordion: bool = False,
        on_change: Optional[Callable[[List[str]], None]] = None,
        expand_icon: Optional[Callable[[bool], Component]] = None,
        **kwargs,
    ):
        """
        Args:
            items: 面板项列表（每项必须有显式唯一 key）
            active_key: 当前展开项 key 列表（accordion 时最多 1 项）
            accordion: 是否为手风琴模式
            on_change: 用户展开/折叠回调，载荷为最新 active_key 列表
            expand_icon: 自定义展开图标 ``fn(expanded) -> Component``
        """
        super().__init__(**kwargs)

        self._hovered_index = -1
        self._on_change = on_change
        self._expand_icon = expand_icon
        self._expand_icon_cache = {}
        self._active_keys: List[str] = []
        self._items: List[CollapseItem] = []

        # 占位 controller（时长 0）/ 中性曲线：真实时长与曲线在每次展开过渡
        # 启动期由 motion token 解析（构造器不读主题，主题切换即时生效）。
        self._anim_ctrl = AnimationController(duration=0.0)
        self._anim_curved = CurvedAnimation(self._anim_ctrl, Curves.linear)
        self._anim_ctrl.add_listener(self._on_anim_changed)

        self.items = items or []
        self.accordion = accordion
        self.active_key = active_key or []

        self._adopt_item_components()

        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)

        # 焦点：可聚焦（FocusableMixin）+ 方向键移动 / Enter·Space 展开（F-DB-01）
        self._focus_item_index = 0
        self._init_focusable()
        self.on(EventType.KEY_DOWN, self._handle_key_down)
        self.on(EventType.FOCUS_IN, self._handle_focus_in)

    # ==================== 焦点 / 键盘（表头） ====================

    def _register_focus(self) -> None:
        """挂载时注册 FocusManager：无面板项不注册。"""
        if not self._items:
            return
        super()._register_focus()

    def _clamp_focus_index(self) -> None:
        if not self._items:
            self._focus_item_index = -1
            return
        self._focus_item_index = max(0, min(self._focus_item_index, len(self._items) - 1))

    def _handle_focus_in(self, event):
        self._clamp_focus_index()
        self.request_repaint()

    def _move_focus_item(self, step: int) -> None:
        """在可交互表头间循环移动焦点（跳过 disabled 项）。"""
        count = len(self._items)
        if count <= 0:
            return
        self._clamp_focus_index()
        index = self._focus_item_index
        for _ in range(count):
            index = (index + step) % count
            if not self._items[index].disabled:
                self._focus_item_index = index
                self.request_repaint()
                return

    def _handle_key_down(self, event):
        """键盘：↑/↓ 移动焦点，Enter/Space 展开/收起，Home/End 首尾（禁用不响应）。"""
        if self.disabled or not self._items or not self.is_focused():
            return
        if getattr(event, "target", None) is not self:
            return
        key_name = event.key.key_name
        if key_name in ("ArrowUp", "ArrowLeft"):
            self._move_focus_item(-1)
        elif key_name in ("ArrowDown", "ArrowRight"):
            self._move_focus_item(1)
        elif key_name == "Home":
            self._focus_item_index = 0
            self.request_repaint()
        elif key_name == "End":
            self._focus_item_index = len(self._items) - 1
            self.request_repaint()
        elif key_name in ("Enter", "Space"):
            self._clamp_focus_index()
            item = self._items[self._focus_item_index]
            if not item.disabled:
                self._toggle_key(item.key)
        else:
            return
        event.stop_propagation()

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环在布局矩形外绘制（AGENTS §18）。"""
        return focus_ring_bounds(self.width, self.height)

    def _adopt_item_components(self, previous: Optional[List[CollapseItem]] = None) -> None:
        """内容 / extra 组件纳入组件树（``add_child`` 统一挂载 / 定位 / 命中）。

        P1：旧实现只赋 ``parent`` 不入 ``_children``，内容永不 mount、不可命中、
        ``update_absolute_position`` 不递归（滚动后可能被视口剔除）。作为真实子
        组件后，布局 / 绘制 / 命中 / 绝对坐标与组件树同源；绘制仍由本组件控制
        （按展开进度裁剪），见 ``find_component_at``。
        """
        current = [
            child
            for item in self._items
            for child in (item.children, item.extra)
            if child is not None
        ]
        live = set(current)
        for item in previous or []:
            for child in (item.children, item.extra):
                if child is not None and child not in live and child in self._children:
                    self.remove_child(child)
        for child in current:
            if child not in self._children:
                self.add_child(child)

    @property
    def on_change(self) -> Optional[Callable[[List[str]], None]]:
        return self._on_change

    @on_change.setter
    def on_change(self, value: Optional[Callable[[List[str]], None]]):
        self._on_change = value

    @property
    def expand_icon(self) -> Optional[Callable[[bool], Component]]:
        """自定义展开图标工厂 ``fn(expanded) -> Component``（None 用内置箭头）。"""
        return self._expand_icon

    @expand_icon.setter
    def expand_icon(self, value: Optional[Callable[[bool], Component]]):
        if value is not None and not callable(value):
            raise TypeError(
                f"Collapse.expand_icon 必须是 fn(expanded) -> Component 或 None，收到 {type(value).__name__}"
            )
        if value is self._expand_icon:
            return
        self._expand_icon = value
        self._expand_icon_cache.clear()
        self.request_repaint()

    @property
    def items(self) -> List[CollapseItem]:
        return self._items

    @items.setter
    def items(self, value: List[CollapseItem]):
        seen = set()
        for item in value:
            if not item.key:
                raise ValueError("CollapseItem 必须提供非空 key")
            if item.key in seen:
                raise ValueError(f"CollapseItem key 重复: {item.key!r}")
            seen.add(item.key)
        previous = self._items
        self._items = value
        self._adopt_item_components(previous)
        for item in self._items:
            item._progress = 1.0 if item.key in self._active_keys else 0.0
            item._anim_from = item._progress
        if self._active_keys:
            self.active_key = self._active_keys
        self.request_layout()

    @property
    def active_key(self) -> List[str]:
        """当前展开项 key 列表（唯一展开状态源）。"""
        return list(self._active_keys)

    @active_key.setter
    def active_key(self, value: Optional[List[str]]):
        keys = list(dict.fromkeys(value or []))
        known = {item.key for item in self._items}
        unknown = [key for key in keys if key not in known]
        if unknown:
            raise ValueError(f"Collapse.active_key 包含未知 key: {unknown}")
        if self.accordion and len(keys) > 1:
            raise ValueError("accordion 模式只允许最多 1 个展开项")
        if self._active_keys == keys:
            return
        self._active_keys = keys
        for item in self._items:
            item._progress = 1.0 if item.key in keys else 0.0
            item._anim_from = item._progress
        self.request_layout()

    def _is_expanded(self, item: CollapseItem) -> bool:
        return item.key in self._active_keys

    def _start_toggle_anim(self):
        """启动展开/折叠过渡（高度 + 箭头角度同一进度）。

        时长 / 曲线在**启动期**经 motion token 解析（antd Collapse
        motionDurationMid = 0.3s → ``motion_duration("slow")``；曲线取主题
        ``easing_default``），动效关闭 / 无 animation_manager 时直接落终值
        （高度终值 + 箭头角度终值），不注册 controller。
        """
        manager = animation_manager_of(self)
        duration = motion_duration("slow")
        if manager is None or duration <= 0.0:
            for item in self._items:
                item._progress = 1.0 if self._is_expanded(item) else 0.0
            self._stop_toggle_anim()
            self.request_layout()
            self.request_repaint()
            return
        for item in self._items:
            item._anim_from = item._progress
        self._anim_curved._curve = motion_curve("default")
        self._anim_ctrl.duration = duration
        self._anim_ctrl.reset()
        self._anim_ctrl.forward()
        manager.register(self._anim_ctrl)

    def _stop_toggle_anim(self) -> None:
        """停止并注销展开过渡（卸载 / 降级路径）。"""
        self._anim_ctrl.stop()
        manager = animation_manager_of(self)
        if manager is not None:
            manager.unregister(self._anim_ctrl)

    def _on_anim_changed(self):
        v = self._anim_curved.value
        for item in self._items:
            target = 1.0 if self._is_expanded(item) else 0.0
            item._progress = item._anim_from + (target - item._anim_from) * v
        self.request_layout()

    def on_unmount(self):
        self._stop_toggle_anim()
        super().on_unmount()

    def _get_header_height(self) -> float:
        return float(resolve_component_tokens("Collapse")["header_height"])

    def _content_pad(self) -> float:
        return float(collapse_metrics()["content_padding"])

    def _header_tops(self) -> List[float]:
        """各面板表头 top 坐标（与 ``layout`` 的行进量同源）。

        每个表头下方占用 ``(内容高 + contentPadding×2) × 展开进度``：内容区四边
        内边距同样计入高度。命中 / 悬停 / 焦点环必须复用这里的几何——历史事故
        是各写一份累加且漏掉 ``contentPadding×2``，展开首项后下方表头整体上移
        32px，点击第二个表头会命中第三个。
        """
        header_h = self._get_header_height()
        content_pad = self._content_pad()
        tops: List[float] = []
        y = 0.0
        for item in self._items:
            tops.append(y)
            y += header_h
            if item.children is not None:
                y += (item.children.height + content_pad * 2) * item._progress
        return tops

    def _header_index_at(self, local_y: float) -> int:
        """局部 y 命中的表头索引（-1 = 落在内容区 / 表头之间）。"""
        header_h = self._get_header_height()
        for index, top in enumerate(self._header_tops()):
            if top <= local_y < top + header_h:
                return index
        return -1

    def _handle_mouse_move(self, event):
        if not hasattr(event, "mouse") or not event.mouse:
            return
        if self.disabled:
            if self._hovered_index != -1:
                self._hovered_index = -1
                self.set_cursor(CursorType.ARROW)
                self.request_repaint()
            return
        idx = self._header_index_at(event.local_y)
        if idx != self._hovered_index:
            self._hovered_index = idx
            if idx >= 0 and not self._items[idx].disabled:
                self.set_cursor(CursorType.HAND)
            else:
                self.set_cursor(CursorType.ARROW)
            self.request_repaint()

    def _handle_mouse_leave(self, event):
        if self._hovered_index != -1:
            self._hovered_index = -1
            self.set_cursor(CursorType.ARROW)
            self.request_repaint()

    def _handle_mouse_down(self, event):
        if not hasattr(event, "mouse") or not event.mouse or self.disabled:
            return
        index = self._header_index_at(event.local_y)
        if index < 0:
            return
        item = self._items[index]
        if not item.disabled:
            # 鼠标与键盘共用焦点：点击表头请求焦点并对齐焦点索引
            self._focus_item_index = index
            self.request_focus()
            self._toggle_key(item.key)

    def _toggle_key(self, key: str):
        expanded = key in self._active_keys
        if expanded:
            new_keys = [k for k in self._active_keys if k != key]
        elif self.accordion:
            new_keys = [key]
        else:
            new_keys = self._active_keys + [key]
        if new_keys == self._active_keys:
            return
        self._active_keys = new_keys
        if self._on_change is not None:
            self._on_change(list(new_keys))
        self._start_toggle_anim()

    def get_preferred_size(self) -> Tuple[float, float]:
        header_h = self._get_header_height()
        content_pad = self._content_pad()
        total_h = header_h * len(self._items)
        max_w = 300.0
        for item in self._items:
            if item.children:
                child_w, child_h = item.children.get_preferred_size()
                # 内容区四边 contentPadding 与 layout 的占用高度一致
                total_h += (child_h + content_pad * 2) * item._progress
                max_w = max(max_w, child_w + content_pad * 2)
        return (max_w, total_h)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        header_h = self._get_header_height()
        content_pad = self._content_pad()
        total_h = 0.0
        max_child_w = 0.0

        # 表头行进量 = header_h + (内容高 + content_pad×2) × 进度；
        # _header_tops() 复用同一公式（命中 / 悬停 / 焦点环），改这里要同步。
        for item in self._items:
            total_h += header_h
            if item.children:
                child_constraints = BoxConstraints(
                    min_width=0,
                    max_width=max(0.0, constraints.max_width - content_pad * 2),
                    min_height=0,
                    max_height=float("inf"),
                )
                child_w, child_h = item.children.layout(child_constraints)
                item.children.set_bounds_internal(content_pad, total_h, child_w, child_h)
                total_h += (child_h + content_pad * 2) * item._progress
                max_child_w = max(max_child_w, child_w + content_pad * 2)

        self.width = max(constraints.min_width, min(max(max_child_w, 300), constraints.max_width))
        self.height = max(constraints.min_height, min(total_h, constraints.max_height))

        y_offset = 0.0
        metrics = collapse_metrics()
        for item in self._items:
            if item.extra is not None:
                extra_w, extra_h = item.extra.get_preferred_size()
                extra_w = min(float(extra_w), max(0.0, self.width * 0.4))
                item.extra.layout(BoxConstraints.loose(extra_w, header_h))
                extra_x = max(
                    float(metrics["extra_gap"]),
                    self.width - float(metrics["text_pad_x"]) - extra_w,
                )
                item.extra.set_bounds_internal(
                    extra_x, y_offset + (header_h - extra_h) / 2, extra_w, extra_h
                )
            if item.children:
                item.children.set_bounds_internal(
                    content_pad,
                    y_offset + header_h + content_pad,
                    item.children.width,
                    item.children.height,
                )
                y_offset += header_h + (item.children.height + content_pad * 2) * item._progress
            else:
                y_offset += header_h

        return (self.width, self.height)

    def find_component_at(self, x: float, y: float):
        if not self.visible or not self.contains_point(x, y):
            return None
        # 内容区按展开进度裁剪（与 render 的 clip_rect 同源）：折叠状态下内容
        # 不可命中；extra 位于表头区域，正常下探。
        for item in reversed(self._items):
            extra = item.extra
            if extra is not None and extra.visible:
                result = extra.find_component_at(x - extra.offset_x, y - extra.offset_y)
                if result:
                    return result
            child = item.children
            if child is not None and child.visible and item._progress > 0:
                visible_h = child.height * item._progress
                child_y = y - child.offset_y
                if 0 <= child_y <= visible_h:
                    result = child.find_component_at(x - child.offset_x, child_y)
                    if result:
                        return result
        return self

    def render(self, context: IGraphicsContext):
        header_h = self._get_header_height()
        content_pad = self._content_pad()
        tokens = resolve_component_tokens("Collapse")
        y_offset = 0.0

        for i, item in enumerate(self._items):
            self._render_header(context, i, item, y_offset, header_h)
            y_offset += header_h
            if item.children and item._progress > 0 and item.children.visible:
                child_h = item.children.height
                # antd collapse motion：height 与 opacity 同步过渡（0.3s）
                content_h = (child_h + content_pad * 2) * item._progress
                context.save_clip()
                context.clip_rect(0, y_offset, self.width, content_h)
                # antd：contentBg = colorBgContainer（内容区底色随组件 token 覆盖）
                context.draw_rectangle(
                    Rect(0, y_offset, self.width, content_h),
                    fill_color=tokens["content_bg"],
                )
                context.save()
                context.set_opacity(max(0.0, min(1.0, item._progress)))
                item.children.paint(context)
                context.restore()
                context.restore_clip()
                y_offset += (child_h + content_pad * 2) * item._progress

        # focus-visible：聚焦表头绘制统一焦点环（未聚焦零绘制）
        self._render_focus_ring(context)

    def _render_focus_ring(self, context: IGraphicsContext) -> None:
        """绘制键盘焦点表头的统一焦点环（F-DB-01）。"""
        if not self._items or not self.is_focused() or not self.is_focus_visible():
            return
        self._clamp_focus_index()
        if self._focus_item_index < 0:
            return
        tokens = resolve_component_tokens("Collapse")
        header_h = self._get_header_height()
        tops = self._header_tops()
        header_y = tops[self._focus_item_index]
        paint_focus_ring(
            context,
            Rect(1.0, header_y + 1.0, max(0.0, self.width - 2.0), header_h - 2.0),
            float(tokens["border_radius"]),
            border_width=float(tokens["border_width"]),
        )

    def _render_header(
        self, context: IGraphicsContext, index: int, item: CollapseItem, y_offset: float, header_h: float
    ):
        tokens = resolve_component_tokens("Collapse")
        header_y = y_offset
        header_rect = Rect(0, header_y, self.width, header_h)

        is_hovered = index == self._hovered_index

        if item.disabled:
            bg_color = tokens["header_bg_disabled"]
            text_color = tokens["header_text_disabled"]
        elif is_hovered:
            bg_color = tokens["header_bg_hover"]
            text_color = tokens["header_text"]
        else:
            bg_color = tokens["header_bg"]
            text_color = tokens["header_text"]

        context.draw_rectangle(
            header_rect,
            fill_color=bg_color,
            border_color=None,
        )

        font_size = int(tokens["header_font_size"])
        font = Font(size=font_size, weight=int(tokens["header_font_weight"]))
        metrics = collapse_metrics()
        text_pad_x = float(metrics["text_pad_x"])
        arrow_s = float(metrics["arrow_size"])
        arrow_gap = float(metrics["arrow_gap"])
        # antd：展开图标在标题**左侧**（`&-icon` 前置，marginInlineEnd = marginSM 12）
        arrow_x = text_pad_x
        arrow_y = y_offset + (header_h - arrow_s) / 2
        label_x = text_pad_x + ((arrow_s + arrow_gap) if item.show_arrow else 0.0)
        extra_w = 0.0
        if item.extra is not None and item.extra.visible:
            extra_w = item.extra.width + float(metrics["extra_gap"])
            item.extra.paint(context)
        text_rect = Rect(
            label_x,
            header_y + (header_h - font_size) / 2,
            max(0.0, self.width - extra_w - label_x - text_pad_x),
            font_size,
        )
        context.draw_text(item.label, text_rect, font, text_color)

        arrow_color = tokens["arrow"]
        expanded = self._is_expanded(item)
        if item.show_arrow and self._expand_icon is not None:
            icon = self._expand_icon_cache.get(expanded)
            if icon is None:
                icon = self._expand_icon(expanded)
                self._expand_icon_cache[expanded] = icon
            icon.layout(BoxConstraints.tight(float(arrow_s), float(arrow_s)))
            icon.set_bounds_internal(arrow_x, arrow_y, arrow_s, arrow_s)
            icon.paint(context)
        elif item.show_arrow:
            # antd Collapse：内置箭头为 RightOutlined，展开时绘制期 rotate(90°)；
            # 角度直接复用高度过渡的 item._progress（0.3s，零额外 controller）。
            angle = _ARROW_ROTATE_DEG * max(0.0, min(1.0, item._progress))
            rotated = angle > 0.0
            if rotated:
                context.save()
                context.rotate(angle, arrow_x + arrow_s / 2, arrow_y + arrow_s / 2)
            try:
                paint_glyph_cached(
                    context,
                    self,
                    "arrow",
                    lambda: Right(size=arrow_s, color=arrow_color),
                    arrow_x,
                    arrow_y,
                    arrow_s,
                    color=arrow_color,
                )
            finally:
                if rotated:
                    context.restore()

        context.draw_line(
            0,
            header_y + header_h,
            self.width,
            header_y + header_h,
            tokens["border"],
            float(tokens["border_width"]),
        )
