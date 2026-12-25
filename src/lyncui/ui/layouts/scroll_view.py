"""
ScrollView 滚动视图（Flutter SingleChildScrollView）

单子组件的可滚动视口：视口填满可用约束，子组件主轴收到无界约束，
内容超出视口时按需滚动；滚动条为 overlay，不挤占内容空间。
"""

from functools import partial
from typing import Optional, Tuple, Union

from ...core.logger import logger
from ...platform.rendering import IGraphicsContext
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ScrollbarMode, ScrollDirection, ScrollPhysics
from ._wheel import resolve_wheel_deltas
from .list_view import ScrollController
from .scrollbar import Scrollbar

_INF = float("inf")


class _HorizontalAxisProxy:
    """把 ScrollController 的单偏移契约映射到 ScrollView 的水平轴。"""

    def __init__(self, owner: "ScrollView"):
        self._owner = owner

    @property
    def scroll_offset(self) -> float:
        return self._owner.horizontal_scroll_offset

    @scroll_offset.setter
    def scroll_offset(self, value: float):
        self._owner.horizontal_scroll_offset = value

    @property
    def max_scroll(self) -> float:
        return self._owner.max_horizontal_scroll

    def request_layout(self):
        self._owner.request_layout()

    def request_repaint(self):
        self._owner.request_repaint()


class ScrollView(Component):
    """单子组件滚动视口（Flutter SingleChildScrollView）

    - 视口填满父约束的有限轴；滚动轴约束无界时收缩为内容尺寸（不滚动）。
    - 滚动轴上的子组件收到无界约束，内容超长/超宽时可滚动；非滚动轴仍受视口限制。
    - ``scroll_direction`` 支持 ``vertical`` / ``horizontal`` / ``both``：
      ``both`` 时两条滚动条都贴在同一个视口的右缘与底缘，右下角互相让位不重叠。
    - 滚动条为 overlay 模式，覆盖在内容之上，不参与布局空间分配。

    Example:
        ScrollView(padding=20, child=page_column)
        ScrollView(scroll_direction="both", child=large_canvas)
    """

    # ── 声明式属性（reactive_attr）──
    padding = reactive_attr(default=0, invalidates="layout")
    physics = reactive_attr(default=ScrollPhysics.CLAMPING, invalidates="layout", enum=ScrollPhysics)

    # 手写 property 的依赖字段（super 后、setter 前初始化）
    _scroll_direction: ScrollDirection
    _scrollbar_mode: ScrollbarMode

    def __init__(
        self,
        child: Optional[Component] = None,
        padding: int = 0,
        scroll_direction: Union[ScrollDirection, str] = ScrollDirection.VERTICAL,
        physics: Union[ScrollPhysics, str] = ScrollPhysics.CLAMPING,
        scrollbar_mode: Union[ScrollbarMode, str] = ScrollbarMode.THUMB_ONLY,
        controller: Optional[ScrollController] = None,
        horizontal_controller: Optional[ScrollController] = None,
        key=None,
    ):
        """初始化 ScrollView。

        Args:
            child: 滚动内容（单子组件）。
            padding: 视口内边距，四边均匀。
            scroll_direction: 滚动方向（vertical / horizontal / both）。
            physics: 滚动物理效果。
            scrollbar_mode: 滚动条显示模式（never 时不创建滚动条）。
            controller: 主/唯一轴控制器；both 模式下控制垂直轴。
            horizontal_controller: both 模式下的水平轴控制器（其余模式可省略）。
            key: 组件标识键。
        """
        super().__init__(key=key)

        self._child: Optional[Component] = None
        # 主滚动条：both 模式下为垂直条；horizontal 单轴模式下为水平条
        self.scrollbar: Optional[Scrollbar] = None
        # 副滚动条：仅 both 模式下存在（水平条）
        self.horizontal_scrollbar: Optional[Scrollbar] = None
        self._controller: Optional[ScrollController] = None
        self._horizontal_controller: Optional[ScrollController] = None
        self._horizontal_axis_proxy = _HorizontalAxisProxy(self)
        self._scroll_direction = self.convert_enum(scroll_direction, ScrollDirection)
        self._scrollbar_mode = self.convert_enum(scrollbar_mode, ScrollbarMode)

        # 双轴内部状态；scroll_offset / max_scroll 是主/唯一轴视图。
        # horizontal 单轴时主视图映射到 X 轴；vertical / both 时映射到 Y 轴。
        self._offset_x: float = 0.0
        self._offset_y: float = 0.0
        self._max_offset_x: float = 0.0
        self._max_offset_y: float = 0.0
        self._viewport_width: float = 0.0
        self._viewport_height: float = 0.0
        self._content_width: float = 0.0
        self._content_height: float = 0.0
        self._content_size: float = 0.0

        self.padding = padding
        self.physics = self.convert_enum(physics, ScrollPhysics)
        self.scrollbar_mode = self._scrollbar_mode
        self.controller = controller
        self.horizontal_controller = horizontal_controller

        if child is not None:
            self.child = child

        from ...core.events import EventType

        self.on(EventType.MOUSE_WHEEL, self._handle_mouse_wheel_event)

    # ==================== 属性 ====================

    @property
    def child(self) -> Optional[Component]:
        return self._child

    @child.setter
    def child(self, value: Optional[Component]):
        if value is self._child:
            return
        previous = self._child
        self._child = value
        if previous is not None and value is not None:
            self.replace_child(previous, value)
        elif previous is not None:
            self.remove_child(previous)
        elif value is not None:
            self.add_child(value)
        self.request_layout()

    @property
    def scroll_direction(self) -> ScrollDirection:
        return self._scroll_direction

    @scroll_direction.setter
    def scroll_direction(self, value: Union[ScrollDirection, str]):
        direction = self.convert_enum(value, ScrollDirection)
        if direction == self._scroll_direction:
            return
        self._scroll_direction = direction
        # 两轴偏移语义不同，切换方向后从起点重新开始
        self._offset_x = 0.0
        self._offset_y = 0.0
        self._rebuild_scrollbars()
        self.request_layout()

    @property
    def scrollbar_mode(self) -> ScrollbarMode:
        return self._scrollbar_mode

    @scrollbar_mode.setter
    def scrollbar_mode(self, value: Union[ScrollbarMode, str]):
        mode = self.convert_enum(value, ScrollbarMode)
        if mode == self._scrollbar_mode and self._bars_match_config():
            return
        self._scrollbar_mode = mode
        self._rebuild_scrollbars()
        self.request_layout()

    def on_mount(self):
        super().on_mount()
        # 重新挂载时重建控制器绑定（unmount 会 detach，绑定关系保留）
        if self._controller is not None:
            self._controller._attach(self)
        if self._horizontal_controller is not None:
            self._horizontal_controller._attach(self._horizontal_axis_proxy)

    def on_unmount(self):
        # 卸载后控制器不得继续持有已卸载宿主
        if self._controller is not None:
            self._controller._stop_animation()
            self._controller._detach()
        if self._horizontal_controller is not None:
            self._horizontal_controller._stop_animation()
            self._horizontal_controller._detach()
        super().on_unmount()

    @property
    def controller(self) -> Optional[ScrollController]:
        return self._controller

    @controller.setter
    def controller(self, value: Optional[ScrollController]):
        if value is self._controller:
            return
        if self._controller is not None:
            self._controller._detach()
        self._controller = value
        if self._controller is not None:
            self._controller._attach(self)
        self.request_layout()

    @property
    def horizontal_controller(self) -> Optional[ScrollController]:
        return self._horizontal_controller

    @horizontal_controller.setter
    def horizontal_controller(self, value: Optional[ScrollController]):
        if value is self._horizontal_controller:
            return
        if self._horizontal_controller is not None:
            self._horizontal_controller._detach()
        self._horizontal_controller = value
        if self._horizontal_controller is not None:
            self._horizontal_controller._attach(self._horizontal_axis_proxy)
        self.request_layout()

    @property
    def scroll_offset(self) -> float:
        """主/唯一轴偏移：horizontal 单轴为 X，vertical / both 为 Y。"""
        return self._offset_x if self._scroll_direction == ScrollDirection.HORIZONTAL else self._offset_y

    @scroll_offset.setter
    def scroll_offset(self, value: float):
        if self._scroll_direction == ScrollDirection.HORIZONTAL:
            if self._offset_x == value:
                return
            self._offset_x = value
        else:
            if self._offset_y == value:
                return
            self._offset_y = value
        self.request_layout()
        self.request_repaint()

    @property
    def max_scroll(self) -> float:
        """主/唯一轴最大偏移（与 scroll_offset 同轴）。"""
        return self._max_offset_x if self._scroll_direction == ScrollDirection.HORIZONTAL else self._max_offset_y

    @property
    def horizontal_scroll_offset(self) -> float:
        return self._offset_x

    @horizontal_scroll_offset.setter
    def horizontal_scroll_offset(self, value: float):
        if self._offset_x == value:
            return
        self._offset_x = value
        self.request_layout()
        self.request_repaint()

    @property
    def max_horizontal_scroll(self) -> float:
        return self._max_offset_x

    # ==================== 滚动条构建 ====================

    @property
    def _vertical_bar(self) -> Optional[Scrollbar]:
        if self._scroll_direction in (ScrollDirection.VERTICAL, ScrollDirection.BOTH):
            return self.scrollbar
        return None

    @property
    def _horizontal_bar(self) -> Optional[Scrollbar]:
        if self._scroll_direction == ScrollDirection.HORIZONTAL:
            return self.scrollbar
        if self._scroll_direction == ScrollDirection.BOTH:
            return self.horizontal_scrollbar
        return None

    def _bars_match_config(self) -> bool:
        if self._scrollbar_mode == ScrollbarMode.NEVER:
            return self.scrollbar is None and self.horizontal_scrollbar is None
        if self._scroll_direction == ScrollDirection.BOTH:
            return self.scrollbar is not None and self.horizontal_scrollbar is not None
        return self.scrollbar is not None and self.horizontal_scrollbar is None

    def _rebuild_scrollbars(self):
        for bar in (self.scrollbar, self.horizontal_scrollbar):
            if bar is not None:
                self.remove_child(bar)
        self.scrollbar = None
        self.horizontal_scrollbar = None

        if self._scrollbar_mode == ScrollbarMode.NEVER:
            return
        if self._scroll_direction in (ScrollDirection.VERTICAL, ScrollDirection.BOTH):
            self.scrollbar = self._create_scrollbar(ScrollDirection.VERTICAL)
            self.add_child(self.scrollbar)
        if self._scroll_direction == ScrollDirection.HORIZONTAL:
            self.scrollbar = self._create_scrollbar(ScrollDirection.HORIZONTAL)
            self.add_child(self.scrollbar)
        elif self._scroll_direction == ScrollDirection.BOTH:
            self.horizontal_scrollbar = self._create_scrollbar(ScrollDirection.HORIZONTAL)
            self.add_child(self.horizontal_scrollbar)

    def _create_scrollbar(self, orientation: ScrollDirection) -> Scrollbar:
        return Scrollbar(
            orientation=orientation,
            mode=self._scrollbar_mode,
            on_scroll=partial(self._on_scrollbar_scroll, orientation),
            disabled=self.disabled,
        )

    # ==================== 布局 ====================

    def get_preferred_size(self) -> Tuple[float, float]:
        insets = 2 * self.padding
        if self._child is not None and self._child.visible:
            child_w, child_h = self._child.get_preferred_size()
            return (child_w + insets, child_h + insets)
        return (float(insets), float(insets))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        insets = 2 * self.padding
        scroll_x = self._scroll_direction in (ScrollDirection.HORIZONTAL, ScrollDirection.BOTH)
        scroll_y = self._scroll_direction in (ScrollDirection.VERTICAL, ScrollDirection.BOTH)

        if scroll_x or not constraints.has_bounded_width:
            child_max_w = _INF
        else:
            child_max_w = max(0.0, constraints.max_width - insets)
        if scroll_y or not constraints.has_bounded_height:
            child_max_h = _INF
        else:
            child_max_h = max(0.0, constraints.max_height - insets)

        child_w = 0.0
        child_h = 0.0
        child = self._child
        if child is not None and child.visible:
            child_w, child_h = child.layout(BoxConstraints(0, child_max_w, 0, child_max_h))
            if child_w == _INF:
                child_w = max(0.0, constraints.max_width - insets) if constraints.has_bounded_width else 0.0
            if child_h == _INF:
                # 含 Expanded/Spacer 的子树在无界滚动轴下返回 inf：退化为视口轴尺寸
                child_h = max(0.0, constraints.max_height - insets) if constraints.has_bounded_height else 0.0

        self._content_width = child_w + insets
        self._content_height = child_h + insets
        self._viewport_width = (
            constraints.max_width if constraints.has_bounded_width else self._content_width
        )
        self._viewport_height = (
            constraints.max_height if constraints.has_bounded_height else self._content_height
        )

        self._max_offset_x = (
            max(0.0, self._content_width - self._viewport_width) if scroll_x else 0.0
        )
        self._max_offset_y = (
            max(0.0, self._content_height - self._viewport_height) if scroll_y else 0.0
        )

        if not scroll_x:
            self._offset_x = 0.0
        if not scroll_y:
            self._offset_y = 0.0
        if self.physics == ScrollPhysics.CLAMPING:
            self._offset_x = max(0.0, min(self._offset_x, self._max_offset_x))
            self._offset_y = max(0.0, min(self._offset_y, self._max_offset_y))

        if child is not None and child.visible:
            child.set_bounds_internal(
                self.padding - self._offset_x,
                self.padding - self._offset_y,
                child_w,
                child_h,
            )

        self._content_size = (
            self._content_height
            if self._scroll_direction in (ScrollDirection.VERTICAL, ScrollDirection.BOTH)
            else self._content_width
        )

        self._layout_scrollbars()

        result = constraints.constrain(self._viewport_width, self._viewport_height)
        self.width, self.height = result
        return result

    def _layout_scrollbars(self):
        vertical_bar = self._vertical_bar
        horizontal_bar = self._horizontal_bar
        if vertical_bar is None and horizontal_bar is None:
            return

        bar_size = self.scrollbar.fixed_size if self.scrollbar is not None else 8
        # 两条滚动条同时可用时互相让出角落，保证都贴同一个视口且不重叠
        vertical_trim = bar_size if (horizontal_bar is not None and self._max_offset_x > 0) else 0
        horizontal_trim = bar_size if (vertical_bar is not None and self._max_offset_y > 0) else 0

        if vertical_bar is not None:
            height = max(0.0, self._viewport_height - vertical_trim)
            vertical_bar.set_bounds_internal(self._viewport_width - bar_size, 0, bar_size, height)
        if horizontal_bar is not None:
            width = max(0.0, self._viewport_width - horizontal_trim)
            horizontal_bar.set_bounds_internal(0, self._viewport_height - bar_size, width, bar_size)

        self._sync_scrollbars()

    def _sync_scrollbars(self):
        vertical_bar = self._vertical_bar
        horizontal_bar = self._horizontal_bar
        # disabled 只禁交互：滚动条同步禁用态，视觉仍按默认 token 绘制
        for bar in (vertical_bar, horizontal_bar):
            if bar is not None and bar.disabled != self.disabled:
                bar.disabled = self.disabled
        if vertical_bar is not None:
            vertical_bar.update_scroll_state(
                int(self._offset_y),
                int(self._max_offset_y),
                int(self._viewport_height),
                int(self._content_height),
                track_length=int(vertical_bar.height),
            )
        horizontal_bar = self._horizontal_bar
        if horizontal_bar is not None:
            horizontal_bar.update_scroll_state(
                int(self._offset_x),
                int(self._max_offset_x),
                int(self._viewport_width),
                int(self._content_width),
                track_length=int(horizontal_bar.width),
            )

    # ==================== 滚动 ====================

    def _bar_for(self, axis: ScrollDirection) -> Optional[Scrollbar]:
        return self._vertical_bar if axis == ScrollDirection.VERTICAL else self._horizontal_bar

    def _scroll_axis(self, axis: ScrollDirection, distance: int) -> bool:
        if distance == 0:
            return False
        if axis == ScrollDirection.VERTICAL:
            if self._scroll_direction not in (ScrollDirection.VERTICAL, ScrollDirection.BOTH):
                return False
            new_offset = max(0.0, min(self._offset_y + distance, self._max_offset_y))
            if new_offset == self._offset_y:
                return False
            self._offset_y = new_offset
        else:
            if self._scroll_direction not in (ScrollDirection.HORIZONTAL, ScrollDirection.BOTH):
                return False
            new_offset = max(0.0, min(self._offset_x + distance, self._max_offset_x))
            if new_offset == self._offset_x:
                return False
            self._offset_x = new_offset

        bar = self._bar_for(axis)
        if bar is not None:
            bar.notify_scroll_active()
        self._sync_scrollbars()
        self.request_layout()
        self.request_repaint()
        self._emit_scroll_event(axis)
        return True

    def _on_scrollbar_scroll(self, axis: ScrollDirection, offset: int):
        if axis == ScrollDirection.VERTICAL:
            new_offset = max(0.0, min(float(offset), self._max_offset_y))
            if new_offset == self._offset_y:
                return
            self._offset_y = new_offset
        else:
            new_offset = max(0.0, min(float(offset), self._max_offset_x))
            if new_offset == self._offset_x:
                return
            self._offset_x = new_offset

        bar = self._bar_for(axis)
        if bar is not None:
            bar.notify_scroll_active()
        self._sync_scrollbars()
        self.request_layout()
        self.request_repaint()
        self._emit_scroll_event(axis)

    def _handle_mouse_wheel_event(self, event):
        from ...core.events import MouseInputEvent

        if not isinstance(event, MouseInputEvent):
            return
        if self.hit_test(event.mouse.x, event.mouse.y):
            self._handle_mouse_wheel(event)

    def _handle_mouse_wheel(self, event) -> bool:
        if not hasattr(event, "mouse") or not event.mouse:
            return False
        # disabled 只禁交互：滚轮不滚动，事件继续冒泡给父级（与 Scrollbar 同闸门）
        if self.disabled:
            return False
        mouse = event.mouse
        vertical_delta, horizontal_delta = resolve_wheel_deltas(mouse)

        moved = False
        if self._scroll_direction in (ScrollDirection.VERTICAL, ScrollDirection.BOTH):
            if vertical_delta:
                moved = self._scroll_axis(ScrollDirection.VERTICAL, -int(vertical_delta / 120 * 40))
        if self._scroll_direction in (ScrollDirection.HORIZONTAL, ScrollDirection.BOTH):
            if horizontal_delta:
                moved = self._scroll_axis(ScrollDirection.HORIZONTAL, int(horizontal_delta / 120 * 40)) or moved

        if moved:
            event.stop_propagation()
        return moved

    def _controller_for(self, axis: ScrollDirection) -> Optional[ScrollController]:
        if axis == ScrollDirection.HORIZONTAL:
            if self._horizontal_controller is not None:
                return self._horizontal_controller
            return self._controller if self._scroll_direction == ScrollDirection.HORIZONTAL else None
        return self._controller if self._scroll_direction in (ScrollDirection.VERTICAL, ScrollDirection.BOTH) else None

    def _emit_scroll_event(self, axis: ScrollDirection):
        from ...core.events import EventType, ScrollEvent, ScrollInputEvent

        if axis == ScrollDirection.VERTICAL:
            direction = "vertical"
            offset = self._offset_y
            max_scroll = self._max_offset_y
            viewport_size = self._viewport_height
            content_size = self._content_height
        else:
            direction = "horizontal"
            offset = self._offset_x
            max_scroll = self._max_offset_x
            viewport_size = self._viewport_width
            content_size = self._content_width

        scroll_data = ScrollEvent(
            scroll_offset=offset,
            max_scroll=max_scroll,
            viewport_size=viewport_size,
            content_size=content_size,
            direction=direction,
        )
        event = ScrollInputEvent(EventType.SCROLL, scroll_data)
        event.target = self
        event.current_target = self
        callbacks = self._event_callbacks.get(event.type)
        if callbacks:
            for cb in list(callbacks):
                try:
                    cb(event)
                except Exception as e:
                    logger.error("ScrollView 事件回调处理异常: %s", e, exc_info=True)

        controller = self._controller_for(axis)
        if controller is not None:
            controller._notify_listeners()

    # ==================== 绘制与命中 ====================

    def render(self, context: IGraphicsContext):
        context.save_clip()
        context.clip_rect(0, 0, self.width, self.height)

        if self._child is not None and self._child.visible:
            self._child.paint(context)

        context.restore_clip()

        if self._scrollbar_mode == ScrollbarMode.NEVER:
            return
        for bar in (self._vertical_bar, self._horizontal_bar):
            if bar is not None and bar.visible:
                bar.paint(context)

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        if not self.visible or not self.contains_point(x, y):
            return None

        # 内容不溢出时滚动条不参与命中，避免边缘死区遮挡内容
        if self._scrollbar_mode != ScrollbarMode.NEVER:
            for bar, max_offset in (
                (self._vertical_bar, self._max_offset_y),
                (self._horizontal_bar, self._max_offset_x),
            ):
                if bar is not None and bar.visible and max_offset > 0:
                    result: Optional[Component] = bar.find_component_at(
                        x - bar.offset_x, y - bar.offset_y
                    )
                    if result is not None:
                        return result

        child = self._child
        if child is not None and child.visible:
            result = child.find_component_at(x - child.offset_x, y - child.offset_y)
            if result is not None:
                return result

        return self
