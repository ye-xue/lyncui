"""
ListView 布局组件 - 基于设计令牌系统
普通列表布局，所有子组件都会被创建和布局
"""

from typing import Callable, List, Optional, Protocol, Tuple, Union

from ...core import Rect
from ...core.animation import AnimationController, CurvedAnimation, EaseOutCurve
from ...core.logger import logger
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._metrics import table_metrics
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ComponentSize, ScrollbarMode, ScrollDirection, ScrollPhysics
from ._virtual_scroll_container import fixed_extent_content_size, fixed_extent_visible_range
from ._wheel import resolve_wheel_deltas


class _ScrollHost(Protocol):
    """ScrollController 宿主契约：ListView / ScrollView 共同实现。"""

    @property
    def scroll_offset(self) -> float: ...

    @scroll_offset.setter
    def scroll_offset(self, value: float) -> None: ...

    @property
    def max_scroll(self) -> float: ...

    def request_layout(self) -> None: ...

    def request_repaint(self) -> None: ...


class ScrollController:
    """滚动控制器（Flutter ScrollController）

    用于程序化控制可滚动组件（ListView / ScrollView）的滚动位置，以及监听滚动事件。

    用法:
        controller = ScrollController()
        list_view = ListView(controller=controller, children=[...])

        # 程序化滚动
        controller.jump_to(100)
        controller.animate_to(200)

        # 监听滚动
        controller.on_scroll(lambda offset: print(f"scrolled to {offset}"))
    """

    def __init__(self):
        self._host: Optional[_ScrollHost] = None
        self._scroll_listeners: List[Callable] = []
        self._anim: Optional[AnimationController] = None

    def _attach(self, host: _ScrollHost):
        self._host = host

    def _detach(self):
        self._host = None

    @property
    def offset(self) -> float:
        if self._host is None:
            return 0
        return self._host.scroll_offset

    @property
    def max_scroll_extent(self) -> float:
        if self._host is None:
            return 0
        return self._host.max_scroll

    @property
    def has_clients(self) -> bool:
        return self._host is not None

    def jump_to(self, offset: float):
        if self._host is None:
            return
        self._host.scroll_offset = max(0.0, min(offset, self._host.max_scroll))
        self._host.request_layout()
        self._host.request_repaint()
        self._notify_listeners()

    def animate_to(self, offset: float, duration: float = 0.3):
        """平滑滚动到指定偏移（秒）。

        由核心 ``AnimationController`` + ``Curves`` 驱动，逐帧写入宿主
        ``scroll_offset`` 并请求重排；无窗口 / 无动画管理器 / 时长为 0 时
        退化为 ``jump_to``（§8.4：禁止自建时间插值）。
        """
        host = self._host
        if host is None:
            return
        target = max(0.0, min(float(offset), float(host.max_scroll)))
        start = float(host.scroll_offset)
        if abs(target - start) < 0.5:
            return
        window = getattr(host, "get_root_window", lambda: None)()
        manager = getattr(window, "animation_manager", None) if window is not None else None
        if manager is None or duration <= 0:
            self.jump_to(target)
            return

        self._stop_animation()
        controller = AnimationController(duration=duration)
        curved = CurvedAnimation(controller, EaseOutCurve())

        def _tick() -> None:
            host.scroll_offset = start + (target - start) * curved.value
            host.request_layout()
            host.request_repaint()

        controller.add_listener(_tick)
        self._anim = controller
        manager.register(controller)
        controller.forward()

    def _stop_animation(self) -> None:
        """停止进行中的平滑滚动并注销（卸载 / 再次 animate_to 时调用）。"""
        controller = self._anim
        if controller is None:
            return
        self._anim = None
        controller.stop()
        host = self._host
        window = getattr(host, "get_root_window", lambda: None)() if host is not None else None
        manager = getattr(window, "animation_manager", None) if window is not None else None
        if manager is not None:
            manager.unregister(controller)

    def scroll_to_start(self):
        self.jump_to(0)

    def scroll_to_end(self):
        if self._host is None:
            return
        self.jump_to(self._host.max_scroll)

    def on_scroll(self, listener: Callable[[float], None]):
        self._scroll_listeners.append(listener)

    def remove_scroll_listener(self, listener: Callable[[float], None]):
        if listener in self._scroll_listeners:
            self._scroll_listeners.remove(listener)

    def _notify_listeners(self):
        offset = self.offset
        for listener in self._scroll_listeners:
            try:
                listener(offset)
            except Exception:
                logger.warning("ScrollController listener 异常", exc_info=True)


class ListView(Component):
    """列表布局（Flutter ListView）

    可滚动的列表容器，子组件按垂直方向排列。
    所有子组件都会被创建和布局。

    默认保持 Flutter 语义（子组件按自身首选尺寸排列，向后兼容）。显式传入
    ``size``（small / medium / large）或 ``row_height`` 时启用「列表行」视觉：
    行高按 32 / 40 / 48（``table_metrics(size)["row_height"]``）固定，相邻行
    绘制 1px ``border_secondary`` 分割线，鼠标悬停行绘制 ``fill_secondary`` 背景。
    行视觉只影响主轴尺寸与绘制，不改变滚动 / 虚拟滚动 / 命中语义（AGENTS §6）。

    行悬停背景属于**行模式**：``hoverable=None``（默认）跟随行模式，
    ``True`` / ``False`` 可显式开关。自由布局把整个 ``child`` 当作一行，
    默认高亮会让「ListView 当页面滚动容器」的整页变浅灰（历史 bug），
    因此默认不在非行模式下绘制。
    """

    # ── 声明式属性（reactive_attr）──
    physics = reactive_attr(default=ScrollPhysics.CLAMPING, invalidates="layout", enum=ScrollPhysics)
    spacing = reactive_attr(default=0, invalidates="layout")
    padding = reactive_attr(default=0, invalidates="layout")
    shrink_wrap = reactive_attr(default=False, invalidates="layout")
    # 行视觉开关：None = 跟随「行模式」（size / row_height 显式传入时默认开启）
    divided: Optional[bool] = reactive_attr(default=None, invalidates="repaint")

    # size / row_height 保留手写 property：None 表示「不启用行模式」的语义值，
    # 不能走 reactive_attr 的 enum 转换（convert_enum 不接受 None）
    _size: Optional[ComponentSize]
    _row_height: Optional[float]
    # hoverable 保留手写 property：关闭时清空悬停残留，避免重新开启后旧 hover 复活
    _hoverable: Optional[bool]
    # 行 hover 状态：局部坐标（渲染期按当前子项 bounds 解析悬停行）
    _hover_pos: Optional[Tuple[float, float]]

    # scroll_direction 保留手写 property：setter 需拒绝 BOTH 并同步 scrollbar.orientation
    _scroll_direction: ScrollDirection
    # scrollbar_mode 保留手写 property：setter 需同步子组件 scrollbar.mode
    _scrollbar_mode: ScrollbarMode
    # controller 保留手写 property：setter 需 attach/detach 控制器
    _controller: Optional[ScrollController]

    # disabled 保留手写 property：setter 需同步内部滚动条闸门（P1-B 交互闸门）。
    @property
    def disabled(self) -> bool:
        """是否禁用（唯一公开禁用状态源）。

        ``disabled`` 只禁滚动交互（滚轮 / 滚动条拖拽 / 轨道点击），不覆盖语义色、
        不改变布局：列表项由调用方声明，本容器自身无条目点击语义（AGENTS §6）。
        """
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        normalized = bool(value)
        if self._disabled == normalized:
            return
        self._disabled = normalized
        scrollbar = getattr(self, "scrollbar", None)
        if scrollbar is not None:
            scrollbar.disabled = normalized
        # disabled 只禁交互：清掉悬停残留（AGENTS §6；render 亦按 disabled 闸门）
        if normalized and getattr(self, "_hover_pos", None) is not None:
            self._hover_pos = None
        self.request_repaint()

    @property
    def hoverable(self) -> Optional[bool]:
        """鼠标悬停行是否绘制 ``fill_secondary`` 背景。

        ``None``（默认）= 跟随行模式（``size`` / ``row_height`` 显式传入时开启）；
        ``True`` / ``False`` 显式开关（自由布局下也可为可点击行自行开启）。
        disabled 时始终不绘制。
        """
        return self._hoverable

    @hoverable.setter
    def hoverable(self, value: Optional[bool]):
        normalized = None if value is None else bool(value)
        if self._hoverable == normalized:
            return
        self._hoverable = normalized
        self._sync_hover_state()
        self.request_repaint()

    def __init__(
        self,
        spacing: int = 0,
        padding: int = 0,
        scroll_direction: Union[ScrollDirection, str] = ScrollDirection.VERTICAL,
        physics: Union[ScrollPhysics, str] = ScrollPhysics.CLAMPING,
        scrollbar_mode: Union[ScrollbarMode, str] = ScrollbarMode.THUMB_ONLY,
        shrink_wrap: bool = False,
        controller: Optional[ScrollController] = None,
        item_extent: Optional[int] = None,
        overscan_count: int = 3,
        empty: Optional[Component] = None,
        child: Optional[Component] = None,
        children: Optional[List[Component]] = None,
        size: Optional[Union[ComponentSize, str]] = None,
        row_height: Optional[float] = None,
        divided: Optional[bool] = None,
        hoverable: Optional[bool] = None,
        disabled: bool = False,
        key=None,
    ):
        """初始化列表布局。

        Args:
            spacing: 子项主轴间距（逻辑像素）
            padding: 内容内边距
            scroll_direction: 滚动方向（vertical / horizontal；不支持 both）
            physics: 滚动物理（clamping / bouncing）
            scrollbar_mode: 滚动条模式（always / auto / hover / thumb_only / never）
            shrink_wrap: 内容收缩到实际尺寸（不填满主轴）
            controller: 外部滚动控制器（可编程滚动 / 监听）
            item_extent: 固定项尺寸，设置后启用虚拟化布局
            overscan_count: 虚拟化视口外预布局项数
            empty: 空数据占位组件（无子项时显示）
            child: 单子组件便捷入口
            children: 子组件列表
            size: 行视觉档位（small / medium / large）。None = 保持 Flutter
                自由布局（向后兼容）；显式传入时启用固定行高 32 / 40 / 48
                （``table_metrics(size)["row_height"]``，主题切换动态读取）。
            row_height: 显式行高覆盖（逻辑像素；None = 按 ``size`` 派生）。
                显式传入同样启用行模式。
            divided: 相邻行之间是否绘制 1px ``border_secondary`` 分割线；
                None = 跟随行模式（行模式开启时绘制）。
            hoverable: 鼠标悬停行是否绘制 ``fill_secondary`` 背景。
                None（默认）= 跟随行模式（显式 ``size`` / ``row_height`` 时开启）；
                自由布局需要悬停高亮时显式传 True（disabled 时始终不绘制）
            disabled: 是否禁用滚动交互（滚轮 / 拖动滚动；视觉不变）
            key: 组件标识键
        """
        super().__init__(key=key, disabled=disabled)

        # scroll_direction setter 读取 _scroll_direction；scrollbar_mode setter 读取
        # _scrollbar_mode 并访问 self.scrollbar（子组件）；controller setter 访问
        # self._controller。super 后、setter 前初始化
        self._scroll_direction = ScrollDirection.VERTICAL
        self._scrollbar_mode = ScrollbarMode.THUMB_ONLY
        self.scrollbar = None
        self._controller = None
        # size / row_height setter 相等守卫读私有字段；None = 行模式关闭
        self._size = None
        self._row_height = None
        # None = 跟随行模式（见 effective_hoverable）；显式 bool 为开关
        self._hoverable = None
        self._hover_pos = None

        # 纯内部状态（无 property）
        self.scroll_offset: float = 0
        self.max_scroll: float = 0
        self._content_size: float = 0

        # 虚拟化内部状态（item_extent 固定尺寸模式）
        self._virtual_laid_out: set = set()
        self._virtual_ready = False

        # property 参数走 setter（controller setter 自动 _attach，无需末尾重复 _attach）
        self.size = size  # type: ignore[assignment]  # None = 不启用行模式
        self.row_height = row_height
        self.divided = divided
        self.hoverable = hoverable
        self.spacing = spacing
        self.padding = padding
        self.scroll_direction = self.convert_enum(scroll_direction, ScrollDirection)
        self.physics = self.convert_enum(physics, ScrollPhysics)
        self.scrollbar_mode = self.convert_enum(scrollbar_mode, ScrollbarMode)
        self.shrink_wrap = shrink_wrap
        self.controller = controller
        self.item_extent = item_extent
        self.overscan_count = overscan_count

        if self._scrollbar_mode != ScrollbarMode.NEVER:
            from .scrollbar import Scrollbar

            self.scrollbar = Scrollbar(
                orientation=self.scroll_direction,
                mode=self._scrollbar_mode,
                on_scroll=self._on_scrollbar_scroll,
                disabled=self.disabled,
            )
            self.add_child(self.scrollbar)

        self._empty: Optional[Component] = None

        self._child_ref: Optional[Component] = None
        if children:
            for c in children:
                self.add_child(c)
        if child is not None:
            self.child = child
        self.empty = empty

        from ...core.events import EventType

        self.on(EventType.MOUSE_WHEEL, self._handle_mouse_wheel_event)
        # 行 hover：容器自身悬停状态用目标阶段监听（§9.2：capture 会收到子组件 LEAVE）
        self.on(EventType.MOUSE_MOVE, self._handle_hover_move)
        self.on(EventType.MOUSE_LEAVE, self._handle_hover_leave)

    # ── 行视觉属性 ──

    @property
    def size(self) -> ComponentSize:
        """行视觉档位（未显式传入 size 时返回 medium，但行模式保持关闭）。"""
        return self._size if self._size is not None else ComponentSize.MEDIUM

    @size.setter
    def size(self, value: Optional[Union[ComponentSize, str]]):
        converted = None if value is None else self.convert_enum(value, ComponentSize)
        if self._size == converted:
            return
        self._size = converted
        self._sync_hover_state()
        self.request_layout()

    @property
    def row_height(self) -> Optional[float]:
        """显式行高覆盖（None = 按 size 派生；显式传入启用行模式）。"""
        return self._row_height

    @row_height.setter
    def row_height(self, value: Optional[float]):
        converted = None if value is None else max(0.0, float(value))
        if self._row_height == converted:
            return
        self._row_height = converted
        self._sync_hover_state()
        self.request_layout()

    @property
    def row_mode(self) -> bool:
        """是否启用固定行高模式（显式 size 或 row_height 时开启）。"""
        return self._size is not None or self._row_height is not None

    @property
    def effective_row_height(self) -> float:
        """最终生效行高：显式 row_height 优先，否则按 size 读
        ``table_metrics(size)["row_height"]``（medium=40 / small=32 / large=48）。"""
        if self._row_height is not None:
            return self._row_height
        return float(table_metrics(self.size)["row_height"])

    @property
    def effective_divided(self) -> bool:
        """是否绘制行分割线（divided=None 跟随行模式）。"""
        if self.divided is None:
            return self.row_mode
        return bool(self.divided)

    @property
    def effective_hoverable(self) -> bool:
        """是否绘制行悬停背景（hoverable=None 跟随行模式；disabled 恒 False）。

        非行模式的 ListView 通常被当成页面滚动容器（单个 ``child``）：此时整个
        内容就是「一行」，若照常高亮会把整页刷成 ``fill_secondary`` 浅灰。因此
        默认只在行模式下开启，自由布局需要高亮时显式 ``hoverable=True``。
        """
        if self.disabled:
            return False
        if self.hoverable is None:
            return self.row_mode
        return bool(self.hoverable)

    @property
    def child(self) -> Optional[Component]:
        """单子组件便捷入口（运行期可替换 / 置 None）。"""
        return self._child_ref

    @child.setter
    def child(self, value: Optional[Component]):
        if self._child_ref is value:
            return
        old = self._child_ref
        if old is not None and old in self._children:
            self.remove_child(old)
        self._child_ref = value
        if value is not None and value not in self._children:
            self.add_child(value)
        self.request_layout()

    @property
    def empty(self) -> Optional[Component]:
        """空数据占位组件（运行期可替换 / 置 None）。"""
        return self._empty

    @empty.setter
    def empty(self, value: Optional[Component]):
        if self._empty is value:
            return
        old = self._empty
        if old is not None and old in self._children:
            self.remove_child(old)
        self._empty = value
        if value is not None:
            value.visible = False
            if value not in self._children:
                self.add_child(value)
        self.request_layout()

    def on_mount(self):
        super().on_mount()
        # 重新挂载时重建 controller 绑定（unmount 会 detach，绑定关系保留）
        if self._controller is not None:
            self._controller._attach(self)

    def on_unmount(self):
        # 卸载后控制器不得继续持有已卸载的宿主（长生命周期 controller 泄漏）
        if self._controller is not None:
            self._controller._stop_animation()
            self._controller._detach()
        super().on_unmount()

    @property
    def scroll_direction(self) -> ScrollDirection:
        return self._scroll_direction

    @scroll_direction.setter
    def scroll_direction(self, value: Union[ScrollDirection, str]):
        direction = self.convert_enum(value, ScrollDirection)
        if direction == ScrollDirection.BOTH:
            raise ValueError("ListView 仅支持 vertical / horizontal 方向")
        if direction == self._scroll_direction:
            return
        self._scroll_direction = direction
        if self.scrollbar is not None:
            self.scrollbar.orientation = direction
        self.request_layout()

    @property
    def scrollbar_mode(self) -> ScrollbarMode:
        return self._scrollbar_mode

    @scrollbar_mode.setter
    def scrollbar_mode(self, value: Union[ScrollbarMode, str]):
        mode = self.convert_enum(value, ScrollbarMode)
        if self._scrollbar_mode == mode:
            return
        self._scrollbar_mode = mode
        if mode == ScrollbarMode.NEVER:
            if self.scrollbar is not None:
                self.scrollbar.visible = False
        elif self.scrollbar is None:
            # 运行期从 NEVER 切回：必须补建滚动条，否则永远无法滚动 / 拖动
            from .scrollbar import Scrollbar

            self.scrollbar = Scrollbar(
                orientation=self._scroll_direction,
                mode=mode,
                on_scroll=self._on_scrollbar_scroll,
                disabled=self.disabled,
            )
            self.add_child(self.scrollbar)
        else:
            self.scrollbar.visible = True
            self.scrollbar.mode = mode
        self.request_layout()

    @property
    def controller(self) -> Optional[ScrollController]:
        return self._controller

    @controller.setter
    def controller(self, value: Optional[ScrollController]):
        if self._controller is not None:
            self._controller._detach()
        self._controller = value
        if self._controller is not None:
            self._controller._attach(self)
        self.request_layout()

    @property
    def item_extent(self) -> Optional[int]:
        """固定主轴尺寸（None = 全量布局；设置后启用虚拟化布局）"""
        return self._item_extent

    @item_extent.setter
    def item_extent(self, value: Optional[int]):
        if value is not None and value <= 0:
            raise ValueError("item_extent must be a positive int or None")
        self._item_extent = value
        self._virtual_laid_out.clear()
        self._virtual_ready = False
        self.request_layout()

    @property
    def overscan_count(self) -> int:
        """虚拟化视口上下各预布局的缓冲项数"""
        return self._overscan_count

    @overscan_count.setter
    def overscan_count(self, value: int):
        converted = max(0, int(value))
        if getattr(self, "_overscan_count", None) == converted:
            return
        self._overscan_count = converted
        self._virtual_laid_out.clear()
        self._virtual_ready = False
        self.request_layout()

    def _items(self) -> List[Component]:
        """可见的非滚动条/空状态子项（虚拟化索引基于此列表）"""
        return [
            c
            for c in self._children
            if c is not self.scrollbar and c is not self._empty and c.visible
        ]

    def _place_scrollbar(self, x: float, y: float, width: float, height: float) -> None:
        """滚动条走完整布局（layout → set_bounds_internal）。

        只写 bounds 会沿用上一帧的滑块几何（尺寸/拇指比例在 layout 中计算）。
        """
        bar = self.scrollbar
        if bar is None:
            return
        bar.layout(BoxConstraints.tight(width, height))
        bar.set_bounds_internal(x, y, width, height)

    def get_preferred_size(self) -> Tuple[float, float]:
        if self._empty is not None and not self._items():
            pref_w, pref_h = self._empty.get_preferred_size()
            return (max(pref_w, 0.0), max(pref_h, 120.0))
        # 忽略隐藏的子组件：只对可见元素计算尺寸
        children = [c for c in self._children if c.visible]
        if not children:
            return (0.0, 0.0)

        if self.scroll_direction == ScrollDirection.VERTICAL:
            max_width = 0.0
            total_height = 0.0
            for child in children:
                if child == self.scrollbar:
                    continue
                w, h = child.get_preferred_size()
                max_width = max(max_width, w)
                total_height += (self.effective_row_height if self.row_mode else h) + self.spacing
            total_height += self.padding * 2 - self.spacing
            return (max_width + self.padding * 2, total_height)
        else:
            max_height = 0.0
            total_width = 0.0
            for child in children:
                if child == self.scrollbar:
                    continue
                w, h = child.get_preferred_size()
                total_width += (self.effective_row_height if self.row_mode else w) + self.spacing
                max_height = max(max_height, h)
            total_width += self.padding * 2 - self.spacing
            return (total_width, max_height + self.padding * 2)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        items = self._items()
        if self._empty is not None:
            self._empty.visible = not items
            if not items:
                return self._layout_empty(constraints)

        if not self._children:
            result = constraints.constrain(0, 0)
            self.width, self.height = result
            return result

        # 虚拟化布局：固定主轴尺寸时只布局视口内（含 overscan 缓冲）的子项
        if self._item_extent is not None:
            self._virtual_laid_out.clear()
            self._virtual_ready = False
            if self.scroll_direction == ScrollDirection.VERTICAL:
                return self._layout_virtual_vertical(constraints)
            return self._layout_virtual_horizontal(constraints)

        if self.scroll_direction == ScrollDirection.VERTICAL:
            return self._layout_vertical(constraints)
        else:
            return self._layout_horizontal(constraints)

    def _layout_empty(self, constraints: BoxConstraints) -> Tuple[float, float]:
        empty = self._empty
        assert empty is not None
        pref_w, pref_h = empty.get_preferred_size()
        width = int(constraints.max_width) if constraints.max_width != float("inf") else int(max(pref_w, 0))
        height = int(constraints.max_height) if constraints.max_height != float("inf") else int(max(pref_h, 120))
        self.width, self.height = constraints.constrain(width, height)

        avail_w = max(0.0, self.width - 2 * self.padding)
        avail_h = max(0.0, self.height - 2 * self.padding)
        empty.layout(BoxConstraints.tight(avail_w, avail_h))
        empty.set_bounds_internal(self.padding, self.padding, avail_w, avail_h)

        self._content_size = float(self.height)
        self.max_scroll = 0.0
        self.scroll_offset = 0.0
        if self.scrollbar:
            self.scrollbar.update_scroll_state(0, 0, int(self.height), int(self.height))
            scrollbar_size = self.scrollbar.fixed_size
            if self.scroll_direction == ScrollDirection.VERTICAL:
                self._place_scrollbar(
                    self.width - scrollbar_size, 0, scrollbar_size, self.height
                )
            else:
                self._place_scrollbar(
                    0, self.height - scrollbar_size, self.width, scrollbar_size
                )
        return (self.width, self.height)

    # ---- 固定尺寸虚拟化布局 ----

    def _layout_virtual_item(self, child: Component, extent: int, max_cross: float) -> Tuple[float, float]:
        """布局单个虚拟项：主轴 tight 到固定 extent，交叉轴 loose"""
        if self.scroll_direction == ScrollDirection.VERTICAL:
            child_constraints = BoxConstraints(
                min_width=0,
                max_width=max(0.0, max_cross - 2 * self.padding) if max_cross != float("inf") else float("inf"),
                min_height=extent,
                max_height=extent,
            )
        else:
            child_constraints = BoxConstraints(
                min_width=extent,
                max_width=extent,
                min_height=0,
                max_height=max(0.0, max_cross - 2 * self.padding) if max_cross != float("inf") else float("inf"),
            )
        child_w, child_h = child.layout(child_constraints)
        if child_w == float("inf"):
            child_w = 0.0
        if child_h == float("inf"):
            child_h = float(extent)
        self._virtual_laid_out.add(id(child))
        return (child_w, child_h)

    def _layout_virtual_vertical(self, constraints: BoxConstraints) -> Tuple[float, float]:
        items = self._items()
        n = len(items)
        extent = self._item_extent
        assert extent is not None
        total_height = fixed_extent_content_size(n, extent, self.spacing, self.padding)
        self._content_size = total_height

        viewport_height = int(constraints.max_height) if constraints.max_height != float("inf") else int(total_height)

        if self.shrink_wrap:
            viewport_height = int(total_height)
            self.max_scroll = 0.0
            self.scroll_offset = 0.0
        else:
            self.max_scroll = max(0.0, total_height - viewport_height)
            if self.physics == ScrollPhysics.CLAMPING:
                self.scroll_offset = max(0, min(self.scroll_offset, self.max_scroll))

        start, end = fixed_extent_visible_range(
            self.scroll_offset,
            viewport_height,
            extent,
            self.spacing,
            self.padding,
            n,
            self._overscan_count,
        )
        stride = extent + self.spacing
        max_child_width = 0.0

        for i, child in enumerate(items):
            y = self.padding + i * stride - self.scroll_offset
            if start <= i < end:
                child_w, child_h = self._layout_virtual_item(
                    child, extent, constraints.max_width if constraints.max_width != float("inf") else self.width
                )
                child.set_bounds_internal(self.padding, y, child_w, child_h)
                max_child_width = max(max_child_width, child_w)
            else:
                # 视口外：仅平移主轴 offset（不布局），避免 stale 位置参与渲染/命中
                child.offset_y = y

        if constraints.max_width != float("inf"):
            viewport_width = int(constraints.max_width)
        else:
            viewport_width = int(max_child_width + 2 * self.padding)

        if self.scrollbar:
            scrollbar_width = self.scrollbar.fixed_size
            self.scrollbar.update_scroll_state(self.scroll_offset, self.max_scroll, viewport_height, total_height)
            self._place_scrollbar(
                viewport_width - scrollbar_width, 0, scrollbar_width, viewport_height
            )

        self._virtual_ready = True
        result = constraints.constrain(viewport_width, viewport_height)
        self.width, self.height = result
        return result

    def _layout_virtual_horizontal(self, constraints: BoxConstraints) -> Tuple[float, float]:
        items = self._items()
        n = len(items)
        extent = self._item_extent
        assert extent is not None
        total_width = fixed_extent_content_size(n, extent, self.spacing, self.padding)
        self._content_size = total_width

        viewport_width = int(constraints.max_width) if constraints.max_width != float("inf") else int(total_width)

        if self.shrink_wrap:
            viewport_width = int(total_width)
            self.max_scroll = 0.0
            self.scroll_offset = 0.0
        else:
            self.max_scroll = max(0.0, total_width - viewport_width)
            if self.physics == ScrollPhysics.CLAMPING:
                self.scroll_offset = max(0, min(self.scroll_offset, self.max_scroll))

        start, end = fixed_extent_visible_range(
            self.scroll_offset,
            viewport_width,
            extent,
            self.spacing,
            self.padding,
            n,
            self._overscan_count,
        )
        stride = extent + self.spacing
        max_child_height = 0.0

        for i, child in enumerate(items):
            x = self.padding + i * stride - self.scroll_offset
            if start <= i < end:
                child_w, child_h = self._layout_virtual_item(
                    child, extent, constraints.max_height if constraints.max_height != float("inf") else self.height
                )
                child.set_bounds_internal(x, self.padding, child_w, child_h)
                max_child_height = max(max_child_height, child_h)
            else:
                child.offset_x = x

        if constraints.max_height != float("inf"):
            viewport_height = int(constraints.max_height)
        else:
            viewport_height = int(max_child_height + 2 * self.padding)

        if self.scrollbar:
            # overlay 水平滚动条：贴视口底部
            scrollbar_height = self.scrollbar.fixed_size
            self.scrollbar.update_scroll_state(self.scroll_offset, self.max_scroll, viewport_width, total_width)
            self._place_scrollbar(
                0, viewport_height - scrollbar_height, viewport_width, scrollbar_height
            )

        self._virtual_ready = True
        result = constraints.constrain(viewport_width, viewport_height)
        self.width, self.height = result
        return result

    def _sync_virtual_viewport(self) -> bool:
        """滚动后同步虚拟视口：平移子项 offset + 懒布局进入视口的项。

        不调用 request_layout()，避免滚动触发整树重新布局。
        """
        if self._item_extent is None or not self._virtual_ready or self.shrink_wrap:
            return False

        items = self._items()
        n = len(items)
        extent = self._item_extent
        stride = extent + self.spacing

        if self.scroll_direction == ScrollDirection.VERTICAL:
            viewport = int(self.height)
            start, end = fixed_extent_visible_range(
                self.scroll_offset, viewport, extent, self.spacing, self.padding, n, self._overscan_count
            )
            max_cross = self.width
            for i, child in enumerate(items):
                y = self.padding + i * stride - self.scroll_offset
                if start <= i < end:
                    if id(child) not in self._virtual_laid_out:
                        child_w, child_h = self._layout_virtual_item(child, extent, max_cross)
                    else:
                        child_w, child_h = child.width, child.height
                    child.set_bounds_internal(self.padding, y, child_w, child_h)
                else:
                    child.offset_y = y
        else:
            viewport = int(self.width)
            start, end = fixed_extent_visible_range(
                self.scroll_offset, viewport, extent, self.spacing, self.padding, n, self._overscan_count
            )
            max_cross = self.height
            for i, child in enumerate(items):
                x = self.padding + i * stride - self.scroll_offset
                if start <= i < end:
                    if id(child) not in self._virtual_laid_out:
                        child_w, child_h = self._layout_virtual_item(child, extent, max_cross)
                    else:
                        child_w, child_h = child.width, child.height
                    child.set_bounds_internal(x, self.padding, child_w, child_h)
                else:
                    child.offset_x = x

        if self.scrollbar:
            self.scrollbar.update_scroll_state(self.scroll_offset, self.max_scroll, viewport, self._content_size)
            self.scrollbar.notify_scroll_active()

        self.request_repaint()
        return True

    def _layout_vertical(self, constraints: BoxConstraints) -> Tuple[float, float]:
        current_y = float(self.padding)
        max_child_width = 0.0
        # 两遍布局：先测全部子项（每项只 layout 一次），得到内容总高后再钳制
        # scroll_offset，最后统一写 bounds。旧实现在测量循环里直接写 bounds，
        # 内容收缩那一帧会按旧偏移定位（错位一帧）。
        measured: List[Tuple[Component, float, float, float]] = []

        # 滚动条为 overlay 模式：不占布局空间，覆盖在内容之上
        available_width = max(0, constraints.max_width - 2 * self.padding)
        # 行模式：主轴固定行高（显式 size / row_height 时开启；默认关闭保持旧行为）
        row_extent = self.effective_row_height if self.row_mode else None

        for child in self._children:
            if child == self.scrollbar:
                continue
            # 忽略隐藏的子组件：不占位、不计入间距
            if not child.visible:
                continue

            if row_extent is None:
                child_constraints = BoxConstraints(
                    min_width=0, max_width=max(0, available_width), min_height=0, max_height=float("inf")
                )
            else:
                child_constraints = BoxConstraints(
                    min_width=0,
                    max_width=max(0, available_width),
                    min_height=row_extent,
                    max_height=row_extent,
                )

            child_width, child_height = child.layout(child_constraints)

            if child_width == float("inf"):
                child_width = int(constraints.max_width - 2 * self.padding)
            if child_height == float("inf"):
                child_height = 100

            measured.append((child, current_y, child_width, child_height))

            max_child_width = max(max_child_width, child_width)
            current_y += child_height + self.spacing

        visible_count = len(measured)
        if visible_count > 0:
            total_height = current_y - self.spacing + self.padding
        else:
            total_height = 2 * self.padding

        self._content_size = total_height
        if constraints.max_height != float("inf"):
            viewport_height = int(constraints.max_height)
        else:
            viewport_height = int(total_height)

        if constraints.max_width != float("inf"):
            viewport_width = int(constraints.max_width)
        else:
            viewport_width = int(max_child_width + 2 * self.padding)

        if self.shrink_wrap:
            viewport_height = int(total_height)
            self.max_scroll = 0.0
            self.scroll_offset = 0.0
        else:
            self.max_scroll = max(0.0, total_height - viewport_height)

        if not self.shrink_wrap and self.physics == ScrollPhysics.CLAMPING:
            self.scroll_offset = max(0, min(self.scroll_offset, self.max_scroll))

        # 偏移钳制完成后再写 bounds，保证本帧位置与滚动状态一致
        for child, base_y, child_width, child_height in measured:
            child.set_bounds_internal(
                self.padding, base_y - self.scroll_offset, child_width, child_height
            )

        if self.scrollbar:
            # 滚动条贴视口右缘内部，覆盖在内容上（overlay），不挤占子组件宽度
            scrollbar_width = self.scrollbar.fixed_size
            self.scrollbar.update_scroll_state(self.scroll_offset, self.max_scroll, viewport_height, total_height)
            self._place_scrollbar(viewport_width - scrollbar_width, 0, scrollbar_width, viewport_height)

        result = constraints.constrain(viewport_width, viewport_height)
        self.width, self.height = result
        return result

    def _layout_horizontal(self, constraints: BoxConstraints) -> Tuple[float, float]:
        current_x = float(self.padding)
        max_child_height = 0.0
        # 与垂直方向一致：先测量、再钳制偏移、最后统一写 bounds
        measured: List[Tuple[Component, float, float, float]] = []
        # 行模式：主轴（水平）固定行高
        row_extent = self.effective_row_height if self.row_mode else None

        for child in self._children:
            if child == self.scrollbar:
                continue
            # 忽略隐藏的子组件：不占位、不计入间距
            if not child.visible:
                continue

            if row_extent is None:
                child_constraints = BoxConstraints(
                    min_width=0,
                    max_width=float("inf"),
                    min_height=0,
                    max_height=constraints.max_height - 2 * self.padding,
                )
            else:
                child_constraints = BoxConstraints(
                    min_width=row_extent,
                    max_width=row_extent,
                    min_height=0,
                    max_height=constraints.max_height - 2 * self.padding,
                )

            child_width, child_height = child.layout(child_constraints)

            if child_width == float("inf"):
                child_width = 100
            if child_height == float("inf"):
                child_height = int(constraints.max_height - 2 * self.padding)

            measured.append((child, current_x, child_width, child_height))

            max_child_height = max(max_child_height, child_height)
            current_x += child_width + self.spacing

        visible_count = len(measured)
        if visible_count > 0:
            total_width = current_x - self.spacing + self.padding
        else:
            total_width = 2 * self.padding
        total_height = max_child_height + 2 * self.padding

        self._content_size = total_width
        viewport_width = constraints.max_width if constraints.max_width != float("inf") else total_width

        if self.shrink_wrap:
            viewport_width = total_width
            self.max_scroll = 0.0
            self.scroll_offset = 0
        else:
            self.max_scroll = max(0.0, total_width - viewport_width)

        if not self.shrink_wrap and self.physics == ScrollPhysics.CLAMPING:
            self.scroll_offset = max(0, min(self.scroll_offset, self.max_scroll))

        for child, base_x, child_width, child_height in measured:
            child.set_bounds_internal(
                base_x - self.scroll_offset, self.padding, child_width, child_height
            )

        if self.scrollbar:
            self.scrollbar.update_scroll_state(self.scroll_offset, self.max_scroll, viewport_width, total_width)
            if constraints.max_height != float("inf"):
                viewport_height = int(constraints.max_height)
            else:
                viewport_height = int(max_child_height + 2 * self.padding)

            # 滚动条贴视口底部，覆盖在内容上（overlay），不再增加整体高度
            scrollbar_height = self.scrollbar.fixed_size
            scrollbar_y = viewport_height - scrollbar_height
            self._place_scrollbar(0, scrollbar_y, viewport_width, scrollbar_height)

        result = constraints.constrain(viewport_width, total_height)
        self.width, self.height = result
        return result

    def _handle_mouse_wheel(self, event):
        # disabled 只禁滚动交互：不改变滚动偏移（事件继续冒泡）
        if self.disabled:
            return False
        if hasattr(event, "mouse") and event.mouse:
            vertical_delta, horizontal_delta = resolve_wheel_deltas(event.mouse)
            delta = vertical_delta if self.scroll_direction == ScrollDirection.VERTICAL else horizontal_delta

            if delta != 0:
                scroll_distance = int(delta / 120 * 40)

                if self.scroll_direction == ScrollDirection.VERTICAL:
                    self.scroll_offset -= scroll_distance
                else:
                    self.scroll_offset += scroll_distance

                if self.physics == ScrollPhysics.CLAMPING:
                    self.scroll_offset = max(0, min(self.scroll_offset, self.max_scroll))

                if not self._sync_virtual_viewport():
                    # 普通模式：滚动需要重新布局（内容尺寸可能受子项测量影响）
                    if self.scrollbar:
                        viewport_size = self.height if self.scroll_direction == ScrollDirection.VERTICAL else self.width
                        self.scrollbar.update_scroll_state(
                            self.scroll_offset, self.max_scroll, viewport_size, self._content_size
                        )
                        self.scrollbar.notify_scroll_active()
                    self.request_layout()
                    self.request_repaint()

                self._emit_scroll_event()
                event.stop_propagation()
                return True
        return False

    def _on_scrollbar_scroll(self, offset: int):
        # 禁用期间忽略内部滚动条回调（滚动条自身已闸门，此处兜底旧回调/程序化异常路径）
        if self.disabled:
            return
        self.scroll_offset = offset
        if self.scrollbar:
            self.scrollbar.notify_scroll_active()
        if not self._sync_virtual_viewport():
            self.request_layout()
            self.request_repaint()
        self._emit_scroll_event()

    def _emit_scroll_event(self):
        from ...core.events import EventType, ScrollEvent, ScrollInputEvent

        direction = "vertical" if self.scroll_direction == ScrollDirection.VERTICAL else "horizontal"
        scroll_data = ScrollEvent(
            scroll_offset=self.scroll_offset,
            max_scroll=self.max_scroll,
            viewport_size=self.height if self.scroll_direction == ScrollDirection.VERTICAL else self.width,
            content_size=self._content_size,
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
                    logger.error("ListView 事件回调处理异常: %s", e, exc_info=True)

        if self._controller is not None:
            self._controller._notify_listeners()

    def _sync_hover_state(self) -> None:
        """悬停高亮不可绘制时清空残留坐标（避免关闭后旧 hover 复活并补一次重绘）。"""
        if self._hover_pos is None or self.effective_hoverable:
            return
        self._hover_pos = None
        self.request_repaint()

    def _hover_row_rect(self) -> Optional[Rect]:
        """当前鼠标位置命中的行矩形（局部坐标；未启用 / disabled 时为 None）。

        渲染期按最新布局结果解析（而非缓存行索引），滚动 / 重排后悬停行自动跟随。
        """
        if not self.effective_hoverable or self._hover_pos is None:
            return None
        local_x, local_y = self._hover_pos
        if local_x < 0 or local_y < 0 or local_x > self.width or local_y > self.height:
            return None
        for child in reversed(self._items()):
            if self.scroll_direction == ScrollDirection.VERTICAL:
                if child.offset_y <= local_y < child.offset_y + child.height:
                    return Rect(0.0, child.offset_y, self.width, child.height)
            elif child.offset_x <= local_x < child.offset_x + child.width:
                return Rect(child.offset_x, 0.0, child.width, self.height)
        return None

    def _paint_dividers(self, context: IGraphicsContext) -> None:
        """相邻行之间绘制 1px ``border_secondary`` 分割线（行模式 / divided 开启时）。"""
        items = self._items()
        if len(items) < 2:
            return
        color = theme_manager.current_theme.border_secondary
        if self.scroll_direction == ScrollDirection.VERTICAL:
            for i in range(len(items) - 1):
                y = float(int(items[i].offset_y + items[i].height))
                if y < 0 or y > self.height:
                    continue
                context.draw_rectangle(Rect(0.0, y, self.width, 1.0), fill_color=color)
        else:
            for i in range(len(items) - 1):
                x = float(int(items[i].offset_x + items[i].width))
                if x < 0 or x > self.width:
                    continue
                context.draw_rectangle(Rect(x, 0.0, 1.0, self.height), fill_color=color)

    def _handle_hover_move(self, event):
        """行 hover：记录局部坐标并在悬停行变化时重绘（未启用时零开销）。

        未启用时连坐标都不记录：否则页面滚动容器会在每次鼠标移动时
        ``request_repaint()`` 整个视觉组（DComp 分层下整层重绘）。
        """
        if not self.effective_hoverable:
            self._sync_hover_state()
            return
        pos = (float(event.local_x), float(event.local_y))
        if self._hover_pos != pos:
            self._hover_pos = pos
            self.request_repaint()

    def _handle_hover_leave(self, event):
        if self._hover_pos is not None:
            self._hover_pos = None
            self.request_repaint()

    def render(self, context: IGraphicsContext):
        context.save_clip()
        context.clip_rect(0, 0, self.width, self.height)

        hover_rect = self._hover_row_rect()
        if hover_rect is not None:
            context.draw_rectangle(hover_rect, fill_color=theme_manager.current_theme.fill_secondary)

        for child in self._children:
            if child != self.scrollbar:
                if self.scroll_direction == ScrollDirection.VERTICAL:
                    if child.offset_y + child.height < 0 or child.offset_y > self.height:
                        continue
                else:
                    if child.offset_x + child.width < 0 or child.offset_x > self.width:
                        continue

                child.paint(context)

        if self.effective_divided:
            self._paint_dividers(context)

        context.restore_clip()

        if self.scrollbar and self.scrollbar.visible:
            self.scrollbar.paint(context)

    def find_component_at(self, x: float, y: float):
        if not self.visible or not self.contains_point(x, y):
            return None

        # overlay：无可滚动内容时滚动条不渲染也不参与命中，避免死区遮挡内容
        if self.scrollbar and self.scrollbar.visible and self.max_scroll > 0:
            child_x = x - self.scrollbar.offset_x
            child_y = y - self.scrollbar.offset_y
            result = self.scrollbar.find_component_at(child_x, child_y)
            if result:
                return result

        for child in reversed(self.all_children):
            if not child.visible:
                continue
            if child == self.scrollbar:
                continue
            child_x = x - child.offset_x
            child_y = y - child.offset_y
            result = child.find_component_at(child_x, child_y)
            if result:
                return result

        return self

    def _handle_mouse_wheel_event(self, event):
        from ...core.events import MouseInputEvent

        if not isinstance(event, MouseInputEvent):
            return

        if self.disabled:
            return

        if self.hit_test(event.mouse.x, event.mouse.y):
            self._handle_mouse_wheel(event)
