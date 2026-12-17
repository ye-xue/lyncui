"""Ant Design 6 通知视图：六种 placement 的进退场、可中断重排及悬停展开堆叠。"""

from typing import Callable, Dict, List, NamedTuple, Optional, Tuple, Union

from ...core import Font, Rect
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._focus_ring import FocusableMixin, paint_focus_ring
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import notification_metrics, resolve_component_tokens
from .._semantic_colors import resolve_type_color
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import NotificationPosition, NotificationType
from ..overlay.component import OverlayComponent
from ._items import NotificationItem
from ._notice_motion import (
    NOTICE_MOTION_OFFSET,
    STACK_VISIBLE_COUNT,
    NoticeListHeight,
    NoticeMotion,
    NoticePose,
    stack_fold_pose,
)
from ._shadow import paint_elevated_shadow
from ._type_style import icon_for_type


class _NotificationCloseButton(FocusableMixin, Component):
    """Notification 关闭件的可聚焦代理（视觉仍由视图按卡片几何自绘，不改外观）。

    关闭图标不是独立子组件（Notification 的卡片/文字/关闭图标都是绘制期产出），
    因此本组件只承担 FocusManager 注册与 Enter / Space 关闭语义；焦点环由视图在
    ``_render_item`` 中按统一设施绘制。命中矩形由 ``_close_at`` 经
    ``expand_hit_rect`` 外扩到 ≥24×24。
    """

    def __init__(self, owner: "Notification", on_activate: Callable[[], None]):
        super().__init__()
        self._owner = owner
        self._on_activate = on_activate
        self._init_focusable()
        self.on(EventType.KEY_DOWN, self._handle_key_down)

    def _is_interaction_blocked(self) -> bool:
        if super()._is_interaction_blocked():
            return True
        return bool(getattr(self._owner, "disabled", False))

    def _handle_key_down(self, event):
        """Enter / Space 关闭（复用既有 ``close_item`` 退出动画 / 服务回调链）。"""
        if self._is_interaction_blocked() or not hasattr(event, "key"):
            return
        if event.key.key_name.lower() in ("enter", "space"):
            self._on_activate()
            event.stop_propagation()

    def get_preferred_size(self) -> Tuple[float, float]:
        return (0.0, 0.0)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        # 焦点代理不参与卡片布局（关闭图标位置由视图的绘制期几何决定）
        self.width = self.height = 0.0
        return (0.0, 0.0)


class _CardGeometry(NamedTuple):
    """layout 生成的绘制/逆变换命中快照（坐标相对于视图）。"""

    pose: NoticePose
    width: float
    height: float
    bottom_origin: bool
    paint_x: float
    paint_y: float
    clip_y: float
    clip_height: float
    shadow_clip: Rect

    @property
    def bounds(self) -> Tuple[float, float, float, float]:
        return self.paint_x, self.paint_y, self.width * self.pose.scale, self.height * self.pose.scale


def _union(boxes: List[Tuple[float, float, float, float]]) -> Tuple[float, float, float, float]:
    if not boxes:
        return (0.0, 0.0, 0.0, 0.0)
    left = min(b[0] for b in boxes)
    top = min(b[1] for b in boxes)
    right = max(b[0] + b[2] for b in boxes)
    bottom = max(b[1] + b[3] for b in boxes)
    return left, top, right - left, bottom - top


class Notification(OverlayComponent):
    """通知卡片视图；默认超过三条折叠，悬停整组展开。

    直接使用时 add_item 追加，close_item 播放退出，remove_item 立即移除。
    """

    default_layer = "notification"

    placement = reactive_attr(
        default=NotificationPosition.TOP_RIGHT, invalidates="layout", enum=NotificationPosition
    )
    offset: float = reactive_attr(default=24, invalidates="layout")
    item_gap: Optional[float] = reactive_attr(default=None, invalidates="layout")
    stack: bool = reactive_attr(default=True, invalidates="layout")
    stack_threshold: int = reactive_attr(default=3, invalidates="layout")

    def __init__(
        self,
        placement: Union[NotificationPosition, str] = NotificationPosition.TOP_RIGHT,
        offset: float = 24,
        item_gap: Optional[float] = None,
        stack: bool = True,
        stack_threshold: int = 3,
        **kwargs,
    ):
        """
        Args:
            placement: 位置（top/topLeft/topRight/bottom/bottomLeft/bottomRight，对齐 antd）。
            offset: 距窗口边缘的逻辑像素偏移。
            item_gap: 展开时卡片间距。
            stack: 是否启用堆叠折叠。
            stack_threshold: 超过此活动条数时折叠，悬停时展开。
        """
        super().__init__(**kwargs)
        self._items: List[NotificationItem] = []
        self._layouts: Dict[NotificationItem, _CardGeometry] = {}
        # 关闭件焦点代理（每条目一个；随条目 add / remove 建立与注销 FocusManager）
        self._close_buttons: Dict[NotificationItem, _NotificationCloseButton] = {}
        self._hovered = False
        self._hovered_close = -1
        self._pressed_close = -1
        self.on_hover_changed: Optional[Callable[[bool], None]] = None
        self.on_item_closing: Optional[Callable[[NotificationItem], None]] = None
        self.on_item_removed: Optional[Callable[[NotificationItem], None]] = None
        self._origin_x = 0.0
        self._origin_y = 0.0
        self._edge = 0.0
        self._group_height = 0.0
        self._hover_bounds = (0.0, 0.0, 0.0, 0.0)
        self._paint_box = (0.0, 0.0, 0.0, 0.0)
        self._previous_paint_box = self._paint_box
        self._geometry_signature: Optional[tuple] = None
        # 列表容器高度过渡（v6 shared-list：条目减少时 height 过渡；只在状态变化点
        # 布局一次，动画帧只更新绘制期高度 / 命中组框并请求重绘）。
        self._height = NoticeListHeight(self)

        self.offset = offset
        self.item_gap = item_gap
        self.placement = self.convert_enum(placement, NotificationPosition)
        self.stack = stack
        self.stack_threshold = stack_threshold

        self.on(EventType.MOUSE_ENTER, self._handle_mouse_move)
        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.MOUSE_UP, self._handle_mouse_up)

    @property
    def effective_item_gap(self) -> float:
        if self.item_gap is not None:
            return self.item_gap
        return float(resolve_component_tokens("Notification")["item_gap"])

    @property
    def items(self) -> List[NotificationItem]:
        """追加顺序的只读副本，包含退出中条目。"""
        return list(self._items)

    @property
    def _top(self) -> bool:
        return self.placement in (
            NotificationPosition.TOP,
            NotificationPosition.TOP_LEFT,
            NotificationPosition.TOP_RIGHT,
        )

    @property
    def _left(self) -> bool:
        return self.placement in (NotificationPosition.TOP_LEFT, NotificationPosition.BOTTOM_LEFT)

    @property
    def _right(self) -> bool:
        return self.placement in (NotificationPosition.TOP_RIGHT, NotificationPosition.BOTTOM_RIGHT)

    def _slide_offset(self, width: float, height: float) -> Tuple[float, float]:
        """进场起点相对目标位置的位移（antd v6 ``notificationMotionOffset = 64``）。

        v6 把 Message 与 Notification 统一到同一套列表动效：位移固定为
        ``notificationMotionOffset``（64px），不再按卡片宽 / 高整体滑入
        （这是 v5 ``translate3d(±100%)`` 的做法）。
        """
        offset = NOTICE_MOTION_OFFSET
        if self._left:
            return (-offset, 0.0)
        if self._right:
            return (offset, 0.0)
        if self._top:
            return (0.0, -offset)
        return (0.0, offset)

    def _active_items(self) -> List[NotificationItem]:
        return [item for item in reversed(self._items) if not item.closing and item.visible]

    def add_item(self, item: NotificationItem):
        """追加通知；低层操作不负责上限和自动关闭。"""
        host = self._ensure_adopted()
        if host is not None:
            host.move_to_front(self)
        self._items.append(item)
        # 关闭件焦点代理：挂为子组件以随视图挂载自动注册 FocusManager
        close_button = _NotificationCloseButton(self, on_activate=lambda: self.close_item(item))
        self._close_buttons[item] = close_button
        self.add_child(close_button)
        self.request_layout()

    def _drop_close_button(self, item: NotificationItem) -> None:
        """移除条目的关闭件焦点代理（注销 FocusManager；幂等）。"""
        close_button = self._close_buttons.pop(item, None)
        if close_button is not None:
            self.remove_child(close_button)

    def remove_item(self, index: int):
        """立即移除并通知一次（保留低层契约，不播放退出）。"""
        if not 0 <= index < len(self._items):
            return
        item = self._items.pop(index)
        self._drop_close_button(item)
        if item.motion is not None:
            item.motion.dispose()
            item.motion = None
        self._layouts.pop(item, None)
        self._set_close_hover(-1)
        self._set_close_pressed(-1)
        self.request_layout()
        callback = self.on_item_removed
        if callback is not None:
            callback(item)
        item.notify_close()

    def close_item(self, item: NotificationItem):
        """立即退出活动布局，停在当前 y/scale/clip，侧滑淡出后真正移除。"""
        if item not in self._items or item.closing:
            return
        item.closing = True
        # 退出中的条目不再接受键盘焦点 / Tab 遍历
        self._drop_close_button(item)
        self._set_close_hover(-1)
        self._set_close_pressed(-1)
        callback = self.on_item_closing
        if callback is not None:
            callback(item)
        if item.motion is None:
            # 首帧前关闭：不可见条目也遵循相同完成时序；未挂载则直接完成。
            item.motion = NoticeMotion(self, NoticePose(0, 0, opacity=0))
        pose = item.motion.value
        geometry = self._layouts.get(item)
        if geometry is not None:
            width, height = geometry.width, geometry.height
        else:
            width = self.width if self.width > 0 else float(resolve_component_tokens("Notification")["width"])
            height = self._get_item_height(item)
        dx, dy = self._slide_offset(width, height)
        item.motion.move_to(
            pose._replace(x=pose.x + dx, y=pose.y + dy, opacity=0),
            on_complete=lambda: self._finish_close(item),
        )
        self.request_layout()

    def _finish_close(self, item: NotificationItem):
        if item in self._items:
            self.remove_item(self._items.index(item))

    def _set_hovered(self, hovered: bool):
        if self._hovered == hovered:
            return
        self._hovered = hovered
        self.request_layout()
        callback = self.on_hover_changed
        if callback is not None:
            callback(hovered)

    def _set_close_hover(self, index: int):
        if self._hovered_close == index:
            return
        self._hovered_close = index
        self.set_cursor(CursorType.HAND if index >= 0 else CursorType.ARROW)
        self.request_repaint()

    def _set_close_pressed(self, index: int):
        if self._pressed_close == index:
            return
        self._pressed_close = index
        self.request_repaint()

    @staticmethod
    def _inside(box: Tuple[float, float, float, float], x: float, y: float) -> bool:
        bx, by, w, h = box
        return bx <= x < bx + w and by <= y < by + h

    @staticmethod
    def _close_hit_rect(close_cx: float, close_cy: float, close_size: float) -> Tuple[float, float, float, float]:
        """关闭件命中矩形：视觉 close_size（antd 22）不变，命中保证 ≥24×24。

        关闭图标位于卡片右上角：若纵向对称外扩，24 高命中区下缘会伸入卡片正文，
        折叠堆叠时前一张卡片正文区的点会被误判为关闭件（既有 folded-stack 命中
        契约）。因此纵向 slack 全部放在视觉矩形**上方**，命中区仍为 24 高。
        视觉尺寸本身就 ≥24 时（antd closeSize 22 + 主题差异）横向不再额外外扩，
        只保留纵向向上对齐，避免命中区横向溢出卡片。
        """
        visual_x = close_cx - close_size / 2
        visual_y = close_cy - close_size / 2
        hit_x, _hit_y, hit_w, hit_h = expand_hit_rect(visual_x, visual_y, close_size, close_size)
        # 下缘贴合视觉矩形底边：上半部分承担全部外扩量
        return (hit_x, visual_y - (hit_h - close_size), hit_w, hit_h)

    @staticmethod
    def _close_center_y(metrics: dict) -> float:
        """关闭件纵向中心：与图标 / 标题垂直中心对齐（padding_top + icon_size/2）。"""
        return float(metrics["padding_top"]) + float(metrics["icon_size"]) / 2.0

    def _close_at(self, x: float, y: float) -> int:
        self._sync_geometry()
        metrics = notification_metrics()
        close_size = float(metrics["close_size"])
        close_cy = self._close_center_y(metrics)
        for i in range(len(self._items) - 1, -1, -1):
            item = self._items[i]
            geometry = self._layouts.get(item)
            if item.closing or not item.visible or geometry is None or geometry.pose.opacity <= 0:
                continue
            scale = geometry.pose.scale
            if scale <= 0:
                continue
            local_x = (x - geometry.paint_x) / scale
            local_y = (y - geometry.paint_y) / scale
            if not self._inside((0, geometry.clip_y, geometry.width, geometry.clip_height), local_x, local_y):
                continue
            close_cx = geometry.width - float(metrics["close_inset"])
            # 视觉 16 保持不变，命中矩形外扩到 ≥24（AGENTS §18：视觉 / 命中分离）
            if contains_hit(self._close_hit_rect(close_cx, close_cy, close_size), local_x, local_y):
                return i
            return -1
        return -1

    def _handle_mouse_move(self, event):
        if not hasattr(event, "mouse") or not event.mouse:
            return
        self._set_hovered(self.find_component_at(event.local_x, event.local_y) is self)
        close_index = self._close_at(event.local_x, event.local_y)
        self._set_close_hover(close_index)
        if self._pressed_close >= 0 and close_index != self._pressed_close:
            self._set_close_pressed(-1)

    def _handle_mouse_leave(self, event):
        self._set_hovered(False)
        self._set_close_hover(-1)
        self._set_close_pressed(-1)

    def _handle_mouse_down(self, event):
        if not hasattr(event, "mouse") or not event.mouse:
            return
        index = self._close_at(event.local_x, event.local_y)
        if index >= 0:
            # antd Button 语义：按下进入 active 态（colorBgTextActive），
            # 释放时仍命中同一关闭件才执行关闭。
            self._set_close_hover(index)
            self._set_close_pressed(index)

    def _handle_mouse_up(self, event):
        if not hasattr(event, "mouse") or not event.mouse:
            return
        pressed = self._pressed_close
        self._set_close_pressed(-1)
        if pressed < 0 or pressed >= len(self._items):
            return
        if self._close_at(event.local_x, event.local_y) != pressed:
            return
        item = self._items[pressed]
        if not item.closing:
            self.close_item(item)

    def _get_item_height(self, item: NotificationItem) -> float:
        metrics = notification_metrics()
        tokens = resolve_component_tokens("Notification")
        h = float(metrics["padding_top"] + metrics["icon_size"] + metrics["padding_bottom"])
        if item.description:
            # 描述行高由组件 token ``desc_line_height`` 派生（与 _render_item 同源）
            h += float(metrics["desc_gap"]) + float(tokens["desc_line_height"])
        return h

    def _collapsed(self, active: List[NotificationItem]) -> bool:
        return self.stack and len(active) > self.stack_threshold and not self._hovered

    def get_preferred_size(self) -> Tuple[float, float]:
        tokens = resolve_component_tokens("Notification")
        active = self._active_items()
        if not active:
            return float(tokens["width"]), 0.0
        if self._collapsed(active):
            visible_count = min(3, self.stack_threshold, len(active))
            height = self._get_item_height(active[0]) + max(0, visible_count - 1) * float(tokens["stack_gap"])
        else:
            height = sum(self._get_item_height(item) for item in active) + (len(active) - 1) * self.effective_item_gap
        return float(tokens["width"]), height

    def _update_group_height(self, height: float) -> float:
        """列表容器高度过渡（v6 ``height calc(motionDurationSlow*2) easeInOut``）。

        增长立即生效；收缩在状态变化点启动绘制期过渡（延迟 ``motionDurationMid``，
        动画帧只更新命中组框 / 绘制边界并请求重绘，绝不逐帧布局）。
        """
        return self._height.sync(height)

    @staticmethod
    def _geometry(pose: NoticePose, width: float, height: float, top: bool) -> _CardGeometry:
        theme = theme_manager.current_theme
        blur = max(float(theme.shadow_secondary_blur), 0.0)
        dy = float(theme.shadow_secondary_offset_y)
        pad_x = blur + 2
        pad_top = max(0.0, blur - dy) + 2
        pad_bottom = max(0.0, blur + dy) + 2
        clip_top = -pad_top + (height / 2 + pad_top) * pose.clip * 2 if top else -pad_top
        clip_bottom = height + pad_bottom if top else height + pad_bottom - (height / 2 + pad_bottom) * pose.clip * 2
        visible_top = max(0.0, clip_top)
        visible_bottom = min(height, clip_bottom)
        return _CardGeometry(
            pose, width, height, top,
            pose.x + width * (1 - pose.scale) / 2,
            pose.y + (height * (1 - pose.scale) if top else 0),
            visible_top, max(0.0, visible_bottom - visible_top),
            Rect(-pad_x, clip_top, width + pad_x * 2, clip_bottom - clip_top),
        )

    def _layout_icon(self, item: NotificationItem):
        metrics = notification_metrics()
        icon_size = float(metrics["icon_size"])
        msg_type = self.convert_enum(item.type, NotificationType)
        icon = item.icon
        if icon is None or item.icon_type is not msg_type:
            factory = icon_for_type(msg_type)
            assert factory is not None
            icon = factory(size=icon_size)
            item.icon = icon
            item.icon_type = msg_type
        icon.color = resolve_type_color(msg_type, default_token="info")
        icon.parent = self
        w, h = icon.layout(BoxConstraints.tight(icon_size, icon_size))
        icon.set_bounds_internal(
            float(metrics["padding_left"]),
            float(metrics["padding_top"]),
            w,
            h,
        )

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width, self.height = constraints.constrain(pref_w, pref_h)
        margin = float(self.offset)
        if self._left:
            self._origin_x = margin
        elif self._right:
            self._origin_x = max(margin, constraints.max_width - margin - self.width)
        else:
            self._origin_x = max(margin, (constraints.max_width - self.width) / 2)
        self._edge = margin if self._top else constraints.max_height - margin
        self._origin_y = margin if self._top else max(margin, self._edge - self.height)
        self._group_height = self._update_group_height(pref_h)
        if not self._items:
            # 无可见条目可揭示：直接收起，避免卸载前的空转高度过渡帧。
            self._height.snap(0.0)
            self._group_height = 0.0
        self._retarget()
        self._sync_geometry()
        return self.width, self.height

    def _retarget(self) -> None:
        tokens = resolve_component_tokens("Notification")
        active = self._active_items()
        collapsed = self._collapsed(active)
        latest_height = self._get_item_height(active[0]) if active else 0.0
        distance = 0.0
        visible_count = min(STACK_VISIBLE_COUNT, self.stack_threshold)
        targets = {}
        for index, item in enumerate(active):
            height = self._get_item_height(item)
            gap = float(tokens["stack_gap"])
            offset = latest_height + index * gap - height if collapsed else distance
            y = self._edge + offset if self._top else self._edge - offset - height
            fold = stack_fold_pose(index, collapsed=collapsed, visible_count=visible_count)
            targets[item] = NoticePose(
                self._origin_x,
                y,
                opacity=fold.opacity,
                scale=fold.scale,
                clip=fold.clip,
            )
            distance += height + self.effective_item_gap
        for item in list(self._items):
            target = targets.get(item)
            if not item.visible or target is None:
                continue
            if item.motion is None:
                dx, dy = self._slide_offset(self.width, self._get_item_height(item))
                item.motion = NoticeMotion(
                    self,
                    target._replace(x=target.x + dx, y=target.y + dy, opacity=0, scale=1, clip=0),
                )
            # B3-4：图标语义色/尺寸每轮 layout 重读（打开态切主题后不得停留首帧快照）
            self._layout_icon(item)
            item.motion.move_to(target)

    def _geometry_signature_value(self) -> tuple:
        """几何输入快照：motion 进度、条目状态、尺寸与主题均未变时可复用上次结果。"""
        motions = []
        for item in self._items:
            motion = item.motion
            motions.append((
                item,
                item.visible,
                item.closing,
                None if motion is None else motion.target,
                None if motion is None else motion.controller.value,
            ))
        return (
            self.width,
            self._origin_x,
            self._edge,
            self._group_height,
            self._top,
            id(theme_manager.current_theme),
            tuple(motions),
        )

    def _sync_geometry(self) -> None:
        """动画帧同步绘制坐标/命中几何；只请求重绘，不触发整窗布局。

        同一次鼠标事件内窗口命中 / 悬停判断 / 关闭按钮命中会连续查询几何，
        motion 未推进时直接复用快照，避免重复 O(N) 分配。
        """
        # 高度过渡动画帧不触发布局：绘制 / 命中几何在此读取绘制期高度。
        self._group_height = self._height.value
        signature = self._geometry_signature_value()
        if signature == self._geometry_signature:
            return
        self._geometry_signature = signature
        group_y = self._edge if self._top else self._edge - self._group_height
        hover_boxes = [(self._origin_x, group_y, self.width, self._group_height)]
        boxes = []
        for item in list(self._items):
            if not item.visible:
                continue
            previous = self._layouts.get(item)
            motion = item.motion
            if motion is None:
                continue
            width = previous.width if item.closing and previous is not None else self.width
            height = previous.height if item.closing and previous is not None else self._get_item_height(item)
            top = previous.bottom_origin if item.closing and previous is not None else self._top
            geometry = self._geometry(motion.value, width, height, top)
            self._layouts[item] = geometry
            boxes.extend([geometry.bounds, self._geometry(motion.target, width, height, top).bounds])
            if not item.closing and geometry.pose.opacity > 0:
                hover_boxes.append((geometry.paint_x, geometry.paint_y + geometry.clip_y * geometry.pose.scale,
                                    width * geometry.pose.scale, geometry.clip_height * geometry.pose.scale))
        self._previous_paint_box = self._paint_box
        self._paint_box = _union(boxes)
        self._hover_bounds = _union(hover_boxes) if self._active_items() else (0.0, 0.0, 0.0, 0.0)
        if not self._active_items():
            self._set_hovered(False)

    def render(self, context: IGraphicsContext):
        self._sync_geometry()
        for i, item in enumerate(self._items):
            geometry = self._layouts.get(item)
            if not item.visible or geometry is None or geometry.pose.opacity <= 0:
                continue
            context.save()
            context.translate(geometry.paint_x, geometry.paint_y)
            if geometry.pose.scale != 1:
                context.scale(geometry.pose.scale, geometry.pose.scale)
            context.set_opacity(geometry.pose.opacity)
            if geometry.pose.clip > 0:
                context.save_clip()
                clip = geometry.shadow_clip
                context.clip_rect(clip.x, clip.y, clip.width, clip.height)
            self._render_item(
                context,
                item,
                i == self._hovered_close and not item.closing,
                i == self._pressed_close and not item.closing,
            )
            if geometry.pose.clip > 0:
                context.restore_clip()
            context.restore()

    def _render_item(
        self,
        context: IGraphicsContext,
        item: NotificationItem,
        close_hovered: bool,
        close_pressed: bool = False,
    ):
        geometry = self._layouts[item]
        metrics = notification_metrics()
        tokens = resolve_component_tokens("Notification")
        padding_top = float(metrics["padding_top"])
        padding_left = float(metrics["padding_left"])
        icon_size = float(metrics["icon_size"])
        close_size = float(metrics["close_size"])
        group_left = float(metrics["group_left"])
        group_right_gap = float(metrics["group_right"])
        desc_gap = float(metrics["desc_gap"])
        desc_line_height = float(tokens["desc_line_height"])
        close_inset = float(metrics["close_inset"])
        radius = float(tokens["border_radius"])
        item_rect = Rect(0, 0, geometry.width, geometry.height)
        paint_elevated_shadow(context, item_rect, radius=radius)
        context.draw_rectangle(item_rect, fill_color=tokens["bg"], radius=radius)
        if item.icon is not None:
            item.icon.paint(context)

        group_x = padding_left + icon_size + group_left
        # 右侧文字组让位：group_right 为右让位（废弃 key padding_right 是它的别名），
        # 再为关闭按钮留宽
        group_right = group_right_gap + close_size
        group_w = geometry.width - group_x - group_right
        font_title = Font(size=int(tokens["title_font_size"]), weight=int(tokens["title_weight"]))
        title_rect = Rect(group_x, padding_top, group_w, icon_size)
        context.draw_text(item.title, title_rect, font_title, tokens["title"])
        if item.description:
            font_msg = Font(size=int(tokens["text_font_size"]), weight=int(tokens["text_weight"]))
            msg_y = padding_top + icon_size + desc_gap
            context.draw_text(
                item.description,
                Rect(group_x, msg_y, group_w, desc_line_height),
                font_msg,
                tokens["text"],
            )

        close_cx = geometry.width - close_inset
        close_cy = self._close_center_y(metrics)
        close_active = close_hovered or close_pressed
        close_color = tokens["close_hover"] if close_active else tokens["close"]
        if close_active and not self.disabled:
            context.draw_rectangle(
                Rect(
                    close_cx - close_size / 2,
                    close_cy - close_size / 2,
                    close_size,
                    close_size,
                ),
                fill_color=(
                    tokens["close_bg_active"] if close_pressed else tokens["close_bg"]
                ),
                border_color=None,
                border_width=0,
                radius=float(theme_manager.current_theme.border_radius_sm),
            )
        s = close_size / 2 - 3
        context.draw_line(close_cx - s, close_cy - s, close_cx + s, close_cy + s, close_color, 1.5)
        context.draw_line(close_cx + s, close_cy - s, close_cx - s, close_cy + s, close_color, 1.5)

        # focus-visible：关闭件聚焦时绘制统一焦点环（绘制期，不影响布局）
        close_button = self._close_buttons.get(item)
        if close_button is not None and close_button.is_focused() and close_button.is_focus_visible():
            paint_focus_ring(
                context,
                Rect(close_cx - close_size / 2, close_cy - close_size / 2, close_size, close_size),
                float(theme_manager.current_theme.border_radius_sm),
                border_width=theme_manager.current_theme.line_width,
            )

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        """整组（包括 gap 和延迟收缩占位）命中，防止展开/折叠抖动。"""
        if not self.visible or self.disabled:
            return None
        self._sync_geometry()
        if not any(not item.closing and item.visible and g.pose.opacity > 0 for item, g in self._layouts.items()):
            return None
        return self if self._inside(self._hover_bounds, x, y) else None

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """覆盖前帧、当前及目标坐标和柔和阴影，包含退出/重排的扫过区域。"""
        if self._items:
            self._sync_geometry()
        boxes = [b for b in (self._previous_paint_box, self._paint_box) if b[2] > 0 and b[3] > 0]
        if not boxes:
            return (0.0, 0.0, 0.0, 0.0)
        x, y, w, h = _union(boxes)
        theme = theme_manager.current_theme
        blur = max(float(theme.shadow_secondary_blur), 0.0)
        shadow_dy = float(theme.shadow_secondary_offset_y)
        pad_x = blur + 2
        pad_top = max(0.0, blur - shadow_dy) + 2
        pad_bottom = max(0.0, blur + shadow_dy) + 2
        return x - pad_x, y - pad_top, w + pad_x * 2, h + pad_top + pad_bottom

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        abs_x, abs_y = self.get_absolute_position()
        return self.find_component_at(window_mouse_x - abs_x, window_mouse_y - abs_y) is self

    def on_unmount(self):
        # 关闭件焦点代理随条目卸载（递归 unmount 已注销 FocusManager，这里清引用）
        for close_button in list(self._close_buttons.values()):
            self.remove_child(close_button)
        self._close_buttons.clear()
        self._height.dispose()
        items = self.items
        self._items.clear()
        for item in items:
            if item.motion is not None:
                item.motion.dispose()
                item.motion = None
            # 卸载取消瞬时通知，不调用用户 on_close；通知服务清理其业务计时。
            callback = self.on_item_removed
            if callback is not None:
                callback(item)
        self._layouts.clear()
        self._set_hovered(False)  # 清空后发状态，不会让服务恢复被取消的定时器
        self._hovered_close = -1
        self._pressed_close = -1
        super().on_unmount()
