"""
_VirtualScrollContainer 虚拟滚动容器基类

提取 VirtualTable 等虚拟滚动组件共有的：
- scroll_offset / max_scroll / _content_size 状态
- overscan_count (buffer) 策略
- scrollbar 创建与接线
- 鼠标滚轮处理
- scrollbar 滚动回调
"""

from typing import Tuple, Union

from ...core.events import EventType
from ..attributes import reactive_attr
from ..core import Component
from ..enums import ScrollbarMode, ScrollPhysics
from ._wheel import resolve_wheel_deltas
from .scrollbar import Scrollbar


def fixed_extent_content_size(count: int, item_extent: int, spacing: int, padding: int) -> float:
    """固定主轴尺寸虚拟列表的内容总长（含 padding 与 spacing）"""
    if count <= 0:
        return 2.0 * padding
    return 2.0 * padding + count * item_extent + max(0, count - 1) * spacing


def fixed_extent_visible_range(
    scroll_offset: float,
    viewport_size: float,
    item_extent: int,
    spacing: int,
    padding: int,
    count: int,
    overscan: int = 0,
) -> Tuple[int, int]:
    """固定主轴尺寸的可见项区间 [start, end)（含 overscan 缓冲）

    约定：第 i 项的主轴位置 = padding + i * (item_extent + spacing) - scroll_offset。
    """
    if count <= 0 or item_extent <= 0:
        return (0, 0)

    stride = item_extent + spacing
    first = int((scroll_offset - padding) // stride) if stride > 0 else 0
    first = max(0, min(first, count - 1))

    if viewport_size <= 0:
        visible_count = 1
    else:
        visible_count = int(viewport_size // stride) + 2

    start = max(0, first - overscan)
    end = min(count, first + visible_count + overscan)
    return (start, end)


class _VirtualScrollContainer(Component):
    """虚拟滚动容器基类，提供滚动状态管理和交互基础设施。"""

    # ── 声明式属性（reactive_attr）──
    physics = reactive_attr(default=ScrollPhysics.CLAMPING, invalidates="layout", enum=ScrollPhysics)

    # scrollbar_mode 保留手写 property：setter 需同步子组件 scrollbar.mode
    _scrollbar_mode: ScrollbarMode

    def __init__(
        self,
        physics: Union[ScrollPhysics, str] = ScrollPhysics.CLAMPING,
        scrollbar_mode: Union[ScrollbarMode, str] = ScrollbarMode.THUMB_ONLY,
        scroll_direction: str = "vertical",
        overscan_count: int = 5,
        key=None,
    ):
        super().__init__(key=key)

        # scrollbar_mode setter 访问 self.scrollbar（子组件），super 后、setter 前初始化
        self.scrollbar = None

        # 纯内部状态（scroll_direction 为 str，无 property）
        self.scroll_offset: float = 0.0
        self.max_scroll: float = 0.0
        self._content_size: float = 0.0
        self._scroll_direction = scroll_direction

        # property 参数走 setter
        self.physics = self.convert_enum(physics, ScrollPhysics)
        self.scrollbar_mode = self.convert_enum(scrollbar_mode, ScrollbarMode)
        self.overscan_count = overscan_count

        if self._scrollbar_mode != ScrollbarMode.NEVER:
            self.scrollbar = Scrollbar(
                orientation=self._scroll_direction, mode=self._scrollbar_mode, on_scroll=self._on_scrollbar_scroll
            )
            self.add_child(self.scrollbar)

        self.on(EventType.MOUSE_WHEEL, self._handle_mouse_wheel_event)

    # ===== 公开属性 =====

    @property
    def scrollbar_mode(self) -> ScrollbarMode:
        return self._scrollbar_mode

    @scrollbar_mode.setter
    def scrollbar_mode(self, value: Union[ScrollbarMode, str]):
        self._scrollbar_mode = self.convert_enum(value, ScrollbarMode)
        if self.scrollbar:
            self.scrollbar.mode = self._scrollbar_mode

    @property
    def overscan_count(self) -> int:
        return self._overscan_count

    @overscan_count.setter
    def overscan_count(self, value: int):
        converted = max(0, int(value))
        if getattr(self, "_overscan_count", None) == converted:
            return
        self._overscan_count = converted
        # 预渲染区间参与可见区间计算：必须重排才能改变实际布局的子项集合
        self.request_layout()

    # ===== 滚动处理 =====

    def _handle_mouse_wheel(self, event):
        if hasattr(event, "mouse") and event.mouse:
            is_vertical = self._scroll_direction == "vertical" or (
                hasattr(self._scroll_direction, "name") and self._scroll_direction.name == "VERTICAL"
            )
            vertical_delta, horizontal_delta = resolve_wheel_deltas(event.mouse)
            delta = vertical_delta if is_vertical else horizontal_delta

            if delta != 0:
                scroll_distance = int(delta / 120 * 40)

                if is_vertical:
                    self.scroll_offset -= scroll_distance
                else:
                    self.scroll_offset += scroll_distance

                # 不在这里 clamp，由各子类的 layout 统一处理
                # 因为 max_scroll 可能在 layout 后变化

                self.request_layout()
                self.request_repaint()
                event.stop_propagation()
                return True
        return False

    def _on_scrollbar_scroll(self, offset: int):
        self.scroll_offset = offset
        if self.scrollbar:
            self.scrollbar.notify_scroll_active()
        self.request_layout()
        self.request_repaint()

    def _handle_mouse_wheel_event(self, event):
        from ...core.events import MouseInputEvent

        if not isinstance(event, MouseInputEvent):
            return

        if self.hit_test(event.mouse.x, event.mouse.y):
            self._handle_mouse_wheel(event)
