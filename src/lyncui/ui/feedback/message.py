"""消息视图；队列、上限与自动关闭策略由 MessageService 管理。"""

from typing import Callable, Dict, List, Optional, Tuple, Union

from ...core import Rect
from ...core.events import EventType
from ...theme import theme_manager
from .._metrics import resolve_component_tokens
from .._semantic_colors import resolve_type_color
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..display.close_button import CloseButton
from ..enums import MessagePosition, MessageType
from ..overlay.component import OverlayComponent
from ._items import MessageItem
from ._notice_motion import (
    NoticeListHeight,
    NoticeMotion,
    NoticePose,
    stack_fold_pose,
)
from ._shadow import paint_elevated_shadow
from ._type_style import icon_for_type

#: v6 Message 折叠：单层扁平占位（不再用 3 层卡片 + scale 的 3D 堆叠）
MESSAGE_STACK_SCALE_STEP = 0.0
MESSAGE_STACK_VISIBLE_COUNT = 2


class Message(OverlayComponent):
    """由窗口消息服务驱动的消息视图。"""

    default_layer = "message"
    position = reactive_attr(default=MessagePosition.TOP, invalidates="layout", enum=MessagePosition)
    message_spacing: Optional[float] = reactive_attr(default=None, invalidates="layout")
    #: 折叠堆叠开关（antd v6 Message ``DEFAULT_STACK_CONFIG = false``：默认不折叠，
    #: 多条消息仍逐条纵向排布；开启后非首条按 index 做 scale/clip/opacity 折叠）。
    stack: bool = reactive_attr(default=False, invalidates="layout")

    def __init__(
        self,
        position: Union[MessagePosition, str] = MessagePosition.TOP,
        spacing: Optional[float] = None,
        stack: bool = False,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self._items: List[MessageItem] = []
        self.on_item_removed: Optional[Callable[[MessageItem], None]] = None
        self.on_item_hover_changed: Optional[Callable[[MessageItem, bool], None]] = None
        self._hovered_item: Optional[MessageItem] = None
        # 列表容器高度过渡（v6 shared-list）：只在状态变化点布局一次，
        # 绘制期按过渡高度揭示；动画帧不 request_layout（ADR 0008）。
        self._height = NoticeListHeight(self)
        self._edge_offset = float(resolve_component_tokens("Message")["top"])
        self._viewport_width = 0.0
        self._viewport_height = 0.0
        self.message_spacing = spacing
        self.stack = stack
        self.position = self.convert_enum(position, MessagePosition)
        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_LEAVE, lambda event: self._set_hovered_item(None))

    @property
    def height_displayed(self) -> float:
        """列表容器当前绘制期高度（v6 height 过渡；布局高度见 ``height``）。"""
        return self._height.value

    @property
    def hovered_item(self) -> Optional[MessageItem]:
        return self._hovered_item

    def _set_hovered_item(self, item: Optional[MessageItem]) -> None:
        old = self._hovered_item
        if item is old:
            return
        self._hovered_item = item
        callback = self.on_item_hover_changed
        if callback is not None:
            if old is not None:
                callback(old, False)
            if item is not None:
                callback(item, True)

    def _handle_mouse_move(self, event) -> None:
        self._sync_offsets()
        for item in reversed(self._items):
            if item.closing or self._stack_index(item) > 0:
                # 折叠堆叠中非首条只是背后的堆叠层，不参与悬停/关闭按钮命中。
                continue
            if self._contains_item(item, event.local_x, event.local_y):
                self._set_hovered_item(item)
                return
        self._set_hovered_item(None)

    def _contains_item(self, item: MessageItem, x: float, y: float) -> bool:
        return (
            (item.motion is None or item.motion.value.opacity > 0)
            and item.msg_offset_x <= x < item.msg_offset_x + item.msg_width
            and item.msg_offset_y <= y < item.msg_offset_y + item.msg_height
        )

    def _active_items(self) -> List[MessageItem]:
        """当前参与排布的活动条目（创建顺序；不含退出动画中的条目）。"""
        return [item for item in self._items if not item.closing and item.visible]

    def _stack_collapsed(self, active: Optional[List[MessageItem]] = None) -> bool:
        """是否处于折叠堆叠（v6 Message stack：开启且有多个活动条目）。"""
        items = self._active_items() if active is None else active
        return bool(self.stack) and len(items) > 1

    def _stack_index(self, item: MessageItem) -> int:
        """条目在折叠栈内的位置（0 = 最前/最新；未折叠或不在栈内返回 0）。"""
        active = self._active_items()
        if not self._stack_collapsed(active) or item not in active:
            return 0
        return len(active) - 1 - active.index(item)

    def _content_height(self, active: List[MessageItem]) -> float:
        """列表容器目标高度（get_preferred_size / layout 共用）。

        展开态 = 逐条高度 + 间距；折叠堆叠态 = 首条高度 + 可见堆叠层的错开量
        （等价 v6 Message 的占位堆叠：容器只保留一张卡片 + 若干露出的边缘）。
        """
        if not active:
            return 0.0
        if not self._stack_collapsed(active):
            height = sum(item.msg_height for item in active)
            height += self.effective_message_spacing * (len(active) - 1)
            return height
        peek = float(resolve_component_tokens("Message")["stack_peek"])
        front_height = active[-1].msg_height
        folded = min(len(active) - 1, MESSAGE_STACK_VISIBLE_COUNT - 1)
        extent = front_height
        for index in range(1, folded + 1):
            extent = max(extent, peek * index + active[-1 - index].msg_height)
        return extent

    @property
    def effective_message_spacing(self) -> float:
        if self.message_spacing is not None:
            return self.message_spacing
        return float(resolve_component_tokens("Message")["item_gap"])

    @property
    def items(self) -> List[MessageItem]:
        """按创建顺序返回条目，含退出动画中的条目。"""
        return list(self._items)

    def append_item(self, item: MessageItem):
        host = self._ensure_adopted()
        if host is not None:
            host.move_to_front(self)
        self._items.append(item)
        for comp in self._create_message_parts(item):
            self.add_child(comp)
        self.request_layout()

    def remove_item(self, item: MessageItem):
        """立即移除条目，不播放退出动画。"""
        if item not in self._items:
            return
        self._items.remove(item)
        if self._hovered_item is item:
            self._set_hovered_item(None)
        if item.motion is not None:
            item.motion.dispose()
            item.motion = None
        for comp in list(item.parts.values()):
            self.remove_child(comp)
        item.parts = {}
        item.notify_close()
        self.request_layout()

    def clear(self):
        for item in list(self._items):
            self.remove_item(item)

    def update_item(self, item: MessageItem):
        """保留当前运动状态，只替换内容和类型。"""
        if item not in self._items:
            return
        for comp in list(item.parts.values()):
            self.remove_child(comp)
        item.parts = {}
        for comp in self._create_message_parts(item):
            self.add_child(comp)
        self.request_layout()

    def close_item(self, item: MessageItem):
        if item.closing or item not in self._items:
            return
        item.closing = True
        motion = item.motion
        if motion is None or not self._is_mounted:
            self._finish_close_item(item)
            return
        pose = motion.value
        direction = -1 if self.position is MessagePosition.TOP else 1
        motion.move_to(
            pose._replace(y=pose.y + direction * NoticeMotion.DISTANCE, opacity=0.0),
            on_complete=lambda: self._finish_close_item(item),
        )
        self.request_layout()

    def _finish_close_item(self, item: MessageItem):
        if item not in self._items:
            return
        self.remove_item(item)
        callback = self.on_item_removed
        if callback is not None:
            callback(item)

    def on_mount(self):
        super().on_mount()
        for item in list(self._items):
            if item.closing:
                self._finish_close_item(item)

    def on_unmount(self):
        self._hovered_item = None
        for item in self._items:
            if item.motion is not None:
                item.motion.dispose()
                item.motion = None
        self._height.dispose()
        super().on_unmount()

    def _handle_close_click(self, item: MessageItem):
        self.close_item(item)

    def _create_message_parts(self, msg: MessageItem) -> List[Component]:
        from ..display import Text

        tokens = resolve_component_tokens("Message")
        msg_type = msg.type
        icon: Component
        if msg_type == MessageType.LOADING:
            from .loading import Spin

            icon = Spin(
                size=int(tokens["icon_size"]),
                color=resolve_type_color(msg_type, default_token="primary"),
            )
        else:
            icon_fn = icon_for_type(msg_type)
            assert icon_fn is not None
            icon = icon_fn(
                size=float(tokens["icon_size"]),
                color=resolve_type_color(msg_type, default_token="info"),
            )
        parts = {
            "icon": icon,
            "content": Text(
                text=msg.content,
                font_size=int(tokens["font_size"]),
                color=tokens["text"],
                wrap=True,
            ),
        }
        if msg.closable:
            # 关闭件：视觉 = Close 图标（组件 token ``close_size``），命中外扩 ≥24、
            # 可聚焦 + 焦点环 + Enter/Space 关闭（统一 CloseButton）。
            parts["close"] = CloseButton(
                size=float(tokens["close_size"]),
                color=tokens["close"],
                owner=self,
                on_click=lambda event, item=msg: self._handle_close_click(item),
            )
        msg.parts = parts
        return list(parts.values())

    def get_preferred_size(self, constraints: Optional[BoxConstraints] = None) -> Tuple[float, float]:
        active = self._active_items()
        width = max((item.msg_width for item in active), default=0.0)
        if active and width == 0:
            tokens = resolve_component_tokens("Message")
            pad = float(tokens["padding_x"])
            gap = float(tokens["icon_gap"])
            for item in active:
                parts = item.parts
                sizes = [part.get_preferred_size() for part in parts.values()]
                item.msg_width = sum(w for w, _ in sizes) + gap * (len(sizes) - 1) + pad * 2
                item.msg_height = max(h for _, h in sizes) + pad * 2
            width = max(item.msg_width for item in active)
        return (width, self._content_height(active))

    def _sync_parts_theme(self, msg: MessageItem) -> None:
        """按当前主题重读条目内图标 / 文本 / 关闭按钮的尺寸与语义色（B3-5）。

        条目 parts 在构造期创建（图标以显式 Color 传入），若不重读，切主题后
        图标色 / 字号会停留在创建瞬间的快照。Message 条目通常短命，但打开态切主题
        仍需即时生效。
        """
        tokens = resolve_component_tokens("Message")
        parts = msg.parts
        icon = parts.get("icon")
        if icon is not None:
            # parts 声明为 Dict[str, Component]，具体是 Icon / Spin；用 setattr 收窄类型
            setattr(icon, "size", float(tokens["icon_size"]))
            setattr(
                icon,
                "color",
                resolve_type_color(msg.type, default_token="primary")
                if msg.type == MessageType.LOADING
                else resolve_type_color(msg.type, default_token="info"),
            )
        content = parts.get("content")
        if content is not None:
            setattr(content, "font_size", int(tokens["font_size"]))
            setattr(content, "color", tokens["text"])
        close = parts.get("close")
        if close is not None:
            setattr(close, "size", float(tokens["close_size"]))
            setattr(close, "color", tokens["close"])

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        self._viewport_width = constraints.max_width
        self._viewport_height = constraints.max_height
        if not self._items:
            self.width, self.height = constraints.constrain(0, 0)
            # 无可见内容可揭示：直接收起，不注册空转的高度动画帧。
            self._height.snap(0.0)
            return (self.width, self.height)

        for item in self._items:
            self._sync_parts_theme(item)

        tokens = resolve_component_tokens("Message")
        pad = float(tokens["padding_x"])
        pad_y = float(tokens["padding_y"])
        gap = float(tokens["icon_gap"])
        self._edge_offset = float(tokens["top"])
        available_width = constraints.max_width - float(tokens["edge_margin"]) * 2
        token_max_width = float(tokens["max_width"])
        if token_max_width > 0.0:
            available_width = min(available_width, token_max_width)
        max_message_width = max(0.0, available_width)
        for item in self._items:
            parts = item.parts
            icon = parts["icon"]
            icon.layout(BoxConstraints())
            close = parts.get("close")
            if close is not None:
                close.layout(BoxConstraints())
            close_width = close.width + gap if close is not None else 0.0
            text_max = max(0.0, max_message_width - icon.width - gap - close_width - pad * 2)
            content = parts["content"]
            content.layout(BoxConstraints(0, text_max, 0, float("inf")))
            item.msg_width = icon.width + gap + content.width + close_width + pad * 2
            item.msg_height = max(icon.height, content.height, close.height if close else 0.0) + pad_y * 2
            item.msg_offset_x = (constraints.max_width - item.msg_width) / 2

        bottom = self.position is MessagePosition.BOTTOM
        targets = self._layout_targets(self._active_items(), constraints, bottom)
        for item in self._items:
            if item.closing:
                continue
            target = targets.get(item)
            if target is None:
                continue
            if item.motion is None:
                # 入场从列表外侧滑入；折叠/裁剪从完全可见态开始，避免首帧闪烁。
                initial = target._replace(
                    y=target.y + (NoticeMotion.DISTANCE if bottom else -NoticeMotion.DISTANCE),
                    opacity=0.0,
                    scale=1.0,
                    clip=0.0,
                )
                item.motion = NoticeMotion(self, initial if self._is_mounted else target)
            item.motion.move_to(target)

        self._sync_offsets()
        width, height = self.get_preferred_size()
        self.width, self.height = constraints.constrain(width, height)
        # 状态变化点一次性布局：容器高度过渡只在绘制期揭示（动画帧不 request_layout）。
        self._height.sync(self.height)
        return (self.width, self.height)

    def _layout_targets(
        self,
        active: List[MessageItem],
        constraints: BoxConstraints,
        bottom: bool,
    ) -> Dict[MessageItem, NoticePose]:
        """计算活动条目的目标 pose（展开态逐条排布 / 折叠态堆叠在首条之后）。"""
        targets: Dict[MessageItem, NoticePose] = {}
        if not active:
            return targets
        ordered = list(reversed(active))  # 新 → 旧；最新一条靠近窗口边缘
        edge = self._edge_offset
        if not self._stack_collapsed(active):
            offset = edge
            for item in ordered:
                y = constraints.max_height - offset - item.msg_height if bottom else offset
                targets[item] = NoticePose(0.0, y)
                offset += item.msg_height + self.effective_message_spacing
            return targets

        # v6 Message 折叠堆叠：首条完整可见，非首条按 index 折叠为背后堆叠层。
        front = ordered[0]
        front_y = constraints.max_height - edge - front.msg_height if bottom else edge
        peek = float(resolve_component_tokens("Message")["stack_peek"])
        for index, item in enumerate(ordered):
            fold = stack_fold_pose(
                index,
                collapsed=True,
                visible_count=MESSAGE_STACK_VISIBLE_COUNT,
                scale_step=MESSAGE_STACK_SCALE_STEP,
            )
            if index == 0:
                y = front_y
            elif bottom:
                y = front_y - index * peek
            else:
                y = front_y + index * peek
            targets[item] = NoticePose(0.0, y, opacity=fold.opacity, scale=fold.scale, clip=fold.clip)
        return targets

    def _sync_offsets(self) -> None:
        """把当前动画 y 写入子组件 bounds（动画帧只重绘，不整窗布局）。"""
        tokens = resolve_component_tokens("Message")
        pad = float(tokens["padding_x"])
        pad_y = float(tokens["padding_y"])
        gap = float(tokens["icon_gap"])
        for item in self._items:
            if item.motion is None:
                continue
            item.msg_offset_y = item.motion.value.y
            parts = item.parts
            icon, content = parts["icon"], parts["content"]
            x, y, height = item.msg_offset_x, item.msg_offset_y, item.msg_height
            icon.set_bounds_internal(x + pad, y + (height - icon.height) / 2, icon.width, icon.height)
            content.set_bounds_internal(x + pad + icon.width + gap, y + pad_y, content.width, content.height)
            close = parts.get("close")
            if close is not None:
                close.set_bounds_internal(
                    content.offset_x + content.width + gap,
                    y + (height - close.height) / 2,
                    close.width,
                    close.height,
                )

    def render(self, context):
        self._sync_offsets()
        theme = theme_manager.current_theme
        bottom = self.position is MessagePosition.BOTTOM
        # 列表容器高度过渡：绘制期按 reveal 高度裁剪揭示，布局只发生在状态变化点。
        self._begin_reveal_clip(context, theme, bottom)
        try:
            for item in self._items:
                pose = item.motion.value if item.motion is not None else None
                opacity = pose.opacity if pose is not None else 1.0
                if opacity <= 0 or item.msg_width <= 0 or item.msg_height <= 0:
                    continue
                scale = pose.scale if pose is not None else 1.0
                clip = pose.clip if pose is not None else 0.0
                self._render_item(context, item, opacity, scale, clip, bottom, theme)
        finally:
            self._end_reveal_clip(context)

    def _render_item(
        self,
        context,
        item: MessageItem,
        opacity: float,
        scale: float,
        clip: float,
        bottom: bool,
        theme,
    ) -> None:
        width, height = item.msg_width, item.msg_height
        tokens = resolve_component_tokens("Message")
        radius = float(tokens["border_radius"])
        bg = tokens["bg"]
        if scale == 1.0 and clip <= 0.0:
            # 常规条目沿用绝对局部坐标绘制（与历史绘制 / 脏区断言同源）。
            context.save()
            context.set_opacity(opacity)
            rect = Rect(item.msg_offset_x, item.msg_offset_y, width, height)
            paint_elevated_shadow(context, rect, radius=radius)
            context.draw_rectangle(rect, fill_color=bg, radius=radius)
            for comp in item.parts.values():
                comp.paint(context)
            context.restore()
            return
        # 折叠堆叠 / 退场姿态：绘制期缩放 + 裁剪（top 保留底边、bottom 保留顶边）。
        x = item.msg_offset_x + width * (1.0 - scale) / 2
        y = item.msg_offset_y if bottom else item.msg_offset_y + height * (1.0 - scale)
        context.save()
        context.translate(x, y)
        if scale != 1.0:
            context.scale(scale, scale)
        context.set_opacity(opacity)
        if clip > 0.0:
            context.save_clip()
            if bottom:
                context.clip_rect(0.0, 0.0, width, height * (1.0 - clip))
            else:
                context.clip_rect(0.0, height * clip, width, height * (1.0 - clip))
        rect = Rect(0.0, 0.0, width, height)
        paint_elevated_shadow(context, rect, radius=radius)
        context.draw_rectangle(rect, fill_color=bg, radius=radius)
        for comp in item.parts.values():
            comp.paint(context)
        if clip > 0.0:
            context.restore_clip()
        context.restore()

    def _begin_reveal_clip(self, context, theme, bottom: bool) -> None:
        """列表容器高度揭示裁剪（覆盖阴影与入场/退场滑出余量）。"""
        blur = max(float(theme.shadow_secondary_blur), 0.0)
        dy = float(theme.shadow_secondary_offset_y)
        pad_x = blur + 2
        pad_top = max(0.0, blur - dy) + 2
        pad_bottom = max(0.0, blur + dy) + 2
        margin = NoticeMotion.DISTANCE
        reveal = max(0.0, self._height.value)
        if bottom:
            top = self._viewport_height - self._edge_offset - reveal - margin - pad_top
        else:
            top = self._edge_offset - margin - pad_top
        width = max(0.0, self._viewport_width)
        context.save_clip()
        context.clip_rect(-pad_x, top, width + pad_x * 2, reveal + margin * 2 + pad_top + pad_bottom)

    @staticmethod
    def _end_reveal_clip(context) -> None:
        context.restore_clip()

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        self._sync_offsets()
        boxes = []
        for item in self._items:
            if item.msg_width <= 0 or item.msg_height <= 0:
                continue
            y = item.msg_offset_y
            target_y = item.motion.target.y if item.motion is not None else y
            boxes.append((item.msg_offset_x, min(y, target_y), item.msg_width, item.msg_height + abs(target_y - y)))
        if not boxes:
            return (0.0, 0.0, 0.0, 0.0)
        theme = theme_manager.current_theme
        blur = max(float(theme.shadow_secondary_blur), 0.0)
        dy = float(theme.shadow_secondary_offset_y)
        left = min(x for x, _, _, _ in boxes) - blur - 2
        top = min(y for _, y, _, _ in boxes) - max(0.0, blur - dy) - 2
        right = max(x + w for x, _, w, _ in boxes) + blur + 2
        bottom = max(y + h for _, y, _, h in boxes) + max(0.0, blur + dy) + 2
        return (left, top, right - left, bottom - top)

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        if not self.visible:
            return None
        self._sync_offsets()
        for item in reversed(self._items):
            if item.closing or self._stack_index(item) > 0:
                # 折叠堆叠中非首条不参与命中（与悬停/关闭按钮同口径）。
                continue
            if item.motion is not None and item.motion.value.opacity <= 0:
                continue
            for child in reversed(list(item.parts.values())):
                result = child.find_component_at(x - child.offset_x, y - child.offset_y)
                if result is not None:
                    return result
            if self._contains_item(item, x, y):
                return self
        return None

    def hit_test(self, x: float, y: float) -> Optional[Component]:  # type: ignore[override]
        return None
