"""浮层宿主：OverlayHost 组件与语义层（O1.2，ADR 0005）

模型：

- **宿主是组件，不是管理器**：``OverlayHost`` 是窗口内容根（可配置、可嵌套），
  内部持有内容层 ``BaseLayer`` 与一组**命名语义层** ``OverlayLayer``。
- **z 序唯一来源是条目插入序**：``_records._entries``（底 → 顶）决定绘制、
  命中、焦点与视觉组顺序。新 adopt / show / 服务新增条目追加到栈顶；
  同一时刻后触发的在上。
- **层是语义预设**：``layers=`` 配置的层名（默认
  ``["loading", "modal", "message", "notification", "popover", "tooltip", "fullscreen"]``）
  只提供默认 barrier / focus_trap 与布局约束，**顺序不参与 z 序**；
  0.7 兼容层名（``dropdown`` / ``fixed`` / ``sticky``）由 :data:`LAYER_ALIASES`
  解析为规范层 ``popover``，不产生独立层。
- **层内可承载多个条目**：层内每个子组件按自己的 ``placement`` 落位；
  未锚定条目收到 loose 窗口约束并定位 ``(0, 0)``；``OverlayLayer`` 只作为
  布局容器存在，不负责绘制/命中。
- **视觉组**：每个活动条目一个 visual token（条目根组件自身）；内容区归
  ``BASE_LAYER``。隐藏条目（release 保留实例）不声明 token。

``_records`` 是宿主内部的条目账本，是 z 序与条目级交互语义（barrier /
focus_trap / owner / placement / dismiss）的唯一来源。

布局契约（不变量）：

- host 与层严格贴合窗口约束（``layout(tight)`` 尺寸即窗口尺寸）；
- 层内未锚定子组件使用 loose 约束并在 ``(0, 0)`` 落位；
- 锚定条目（``entry.placement``）的面板按内容 + 可用窗口约束布局，
  再落到每次布局重新解析的锚点位置（resize / 滚动 / DPI 后自然跟随）；
- 层对命中测试透明：``hit_test`` 恒 False；宿主按条目插入序反向命中，
  锚定条目额外把命中裁剪到面板实际矩形。

命中三段协议（``OverlayHost.find_component_at``）：

- 命中浮层组件 → 返回该组件；
- 条目未命中且条目是 barrier → 返回 ``None``（拦截，不落到下方内容/条目）；
- 其余未命中 → 落到 BaseLayer，再未命中时返回 ``fallback``（通常是 Window 自身）。

点击外部关闭（``OverlayHost.handle_overlay_outside_press``）：

- ``MOUSE_DOWN`` 目标解析之前自顶向下检查；面板或锚点（触发器）内都不算
  outside —— 点击锚点不消费事件，继续按正常路径路由到触发器；
- 面板外且条目声明 ``dismiss_on_outside_click`` 时调用组件钩子关闭；
  关闭后是否消费该事件由 ``consume_outside_press`` 决定（默认 False 放行，
  与 Flutter ``consumeOutsideTap=false`` 一致）；
- barrier 条目不会触发外部关闭；不用全屏 ``hit_test=True``。

浮层生命周期（adopt / release / dispose）：

- adopt 确保层存在并把组件挂到层内（组件在调用方 context 作用域内 mount）；
  已采用条目再次 adopt/show 时置顶（显示即置顶）；
- release 隐藏组件并出层，实例与层保留可再次 adopt 复用（重新入栈顶）；
- dispose 才从层内摘除并卸载组件（终态）。

焦点陷阱协议（``barrier + focus_trap`` 条目，如 modal / loading / fullscreen）：

- **进入**：陷阱条目出现时记录打开前的焦点组件，并把焦点移入条目内首个可
  聚焦组件；条目内暂无可聚焦组件时清空焦点（不把焦点留在被遮挡内容上），
  待条目子树完成挂载后的布局帧再补齐进入（``sync_focus_trap`` 幂等）；
- **归还**：陷阱条目隐藏 / release / dispose 后把焦点归还给打开前的组件，
  原组件已卸载或不可交互时清空焦点（对齐 antd Modal ``afterClose`` 归还焦点）；
- **嵌套**：多层陷阱按打开顺序记录/逐层归还；焦点已被用户移到陷阱外时不抢回；
- **Tab 不逃逸**：由 :meth:`OverlayHost.focus_order` 的陷阱过滤保证（本协议只
  负责焦点进入/归还，不改变遍历顺序）。

焦点作用域协议（非 barrier 交互面板，如 Picker 面板）：

- **注册**：面板打开期间由组件调用 :meth:`OverlayHost.set_focus_scope` 把条目
  根标记为焦点作用域；关闭 / 出层 / 销毁时取消标记（宿主在 detach / dispose
  时也会自动清除）。
- **遍历限制**：最靠上的可见 ``focus_scope`` 条目为当前作用域，
  :meth:`OverlayHost.focus_order` 把 Tab / Shift+Tab 候选裁剪到该条目子树；
  作用域内无可聚焦组件时 Tab 无操作（不逃逸到页面）。
- **与陷阱正交**：不移动焦点、不拦截鼠标、不改变外点关闭与
  ``consume_outside_press``；``barrier + focus_trap`` 条目更靠上时陷阱优先
  （modal 叠在 Picker 面板上时仍按 modal 陷阱遍历）。
"""

from typing import TYPE_CHECKING, Any, Dict, Iterable, List, Optional, Tuple

from ...platform import BASE_LAYER
from ...platform.rendering import IGraphicsContext
from ..core import BoxConstraints, Component
from ._defaults import LAYER_BARRIER_DEFAULTS, LAYER_FOCUS_TRAP_DEFAULTS
from ._records import _OverlayRecord, _OverlayRecords
from .placement import OverlayPlacement, OverlaySide

if TYPE_CHECKING:  # pragma: no cover - 仅类型检查（避免运行时循环导入）
    from .handle import OverlayHandle

#: 默认命名层预设名单。**顺序不决定 z 序**（z 序 = 条目插入序）；层名只用于
#: 解析默认 barrier / focus_trap 预设与布局容器归属。
DEFAULT_LAYERS: Tuple[str, ...] = (
    "loading",
    "modal",
    "message",
    "notification",
    "popover",
    "tooltip",
    "fullscreen",
)

#: 0.7 兼容层名 → 规范层名。别名在宿主内部解析，不产生独立层；
#: ``dropdown`` / ``fixed`` / ``sticky`` 与 ``popover`` 共享同一层与全部预设。
LAYER_ALIASES: Dict[str, str] = {
    "dropdown": "popover",
    "fixed": "popover",
    "sticky": "popover",
}

#: 层名 → 默认 barrier / 焦点陷阱由 ``_defaults.py`` 统一提供（A10），
#: 宿主只按需消费，不维护副本。


class BaseLayer(Component):
    """内容区视觉层：容纳全部内容组件，统一绘制到 BASE_LAYER。"""

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        self.width, self.height = constraints.constrain(constraints.max_width, constraints.max_height)
        child_constraints = BoxConstraints.loose(self.width, self.height)
        for child in self._children:
            if child.visible:
                child_w, child_h = child.layout(child_constraints)
                child.set_bounds_internal(0, 0, child_w, child_h)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        for child in self._children:
            if child.visible:
                child.paint(context)

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        for child in reversed(self._children):
            if not child.visible:
                continue
            result: Optional[Component] = child.find_component_at(
                x - child.offset_x, y - child.offset_y
            )
            if result is not None:
                return result
        return None

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        return False


class OverlayLayer(Component):
    """一个命名语义层（宿主的布局容器，不参与 z 序）。

    - 层自身贴合窗口（tight），对命中透明；
    - 层内每个子组件独立落位：有 ``placement`` 时按锚点解析，否则 loose + ``(0, 0)``；
    - 只负责布局与放置解析；绘制 / 命中 / 视觉组归因由宿主按条目插入序完成；
    - ``barrier`` / ``focus_trap`` 是层名预设，条目创建时解析到记录上。
    """

    def __init__(
        self,
        name: str = "",
        child: Optional[Component] = None,
        placement: Optional[OverlayPlacement] = None,
        barrier: Optional[bool] = None,
        focus_trap: Optional[bool] = None,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.name = name
        self.barrier = LAYER_BARRIER_DEFAULTS.get(name, False) if barrier is None else bool(barrier)
        self.focus_trap = (
            LAYER_FOCUS_TRAP_DEFAULTS.get(name, False) if focus_trap is None else bool(focus_trap)
        )
        self._placements: Dict[Component, Optional[OverlayPlacement]] = {}
        self._resolved_sides: Dict[Component, Optional[OverlaySide]] = {}
        # 自由定位条目的几何提交槽；组件在 layout 中写入，本层只提交。
        self._positioned: Dict[Component, Tuple[float, float, float, float]] = {}
        self._default_placement: Optional[OverlayPlacement] = placement
        if child is not None:
            self.attach(child, placement)

    # ==================== 子组件管理 ====================

    @property
    def child(self) -> Optional[Component]:
        """首个（通常也是唯一）子组件；多层内条目场景请用 ``children``。"""
        return self._children[0] if self._children else None

    def attach(self, child: Component, placement: Optional[OverlayPlacement] = None):
        """把组件挂到本层（不触发挂载，挂载经 mount / add_child 的常规传播）。"""
        child.parent = self
        if child not in self._children:
            self._children.append(child)
        if placement is None:
            placement = self._default_placement
        self._placements[child] = placement
        self._resolved_sides.pop(child, None)
        self._positioned.pop(child, None)

    def detach(self, child: Optional[Component] = None):
        """摘下子组件（不卸载，生命周期由调用方决定）。

        ``child`` 为 None 时清空整层（兼容 0.7 单子组件语义）。
        """
        targets = list(self._children) if child is None else [child]
        for target in targets:
            if target in self._children:
                self._children.remove(target)
            self._placements.pop(target, None)
            self._resolved_sides.pop(target, None)
            self._positioned.pop(target, None)
            if target.parent is self:
                target.parent = None

    # ==================== 放置描述 ====================

    @property
    def placement(self) -> Optional[OverlayPlacement]:
        """兼容属性：单条目层的放置描述（多层内条目请用 ``placement_for``）。"""
        child = self.child
        if child is None:
            return self._default_placement
        return self._placements.get(child)

    @placement.setter
    def placement(self, value: Optional[OverlayPlacement]):
        self._default_placement = value
        for child in self._children:
            self._placements[child] = value

    def set_placement(self, child: Component, placement: Optional[OverlayPlacement]) -> None:
        """设置某个层内条目的放置描述（None = 非锚定 loose + (0,0)）。"""
        self._placements[child] = placement
        self._positioned.pop(child, None)

    def placement_for(self, child: Component) -> Optional[OverlayPlacement]:
        return self._placements.get(child)

    @property
    def resolved_side(self) -> Optional[OverlaySide]:
        """最近一次布局解析出的放置方向（多层内条目请用 ``resolved_side_for``）。"""
        if len(self._children) == 1:
            return self._resolved_sides.get(self._children[0])
        return None

    @resolved_side.setter
    def resolved_side(self, value: Optional[OverlaySide]):
        for child in self._children:
            self._resolved_sides[child] = value

    def resolved_side_for(self, child: Component) -> Optional[OverlaySide]:
        return self._resolved_sides.get(child)

    # ==================== 可见性 / 视觉组 ====================

    @property
    def visible(self) -> bool:
        # 层可见性随子组件：空层不可见（不参与布局/绘制/视觉组）
        if self._children:
            return any(child.visible for child in self._children)
        return False

    @visible.setter
    def visible(self, value: bool):
        if self._children:
            for child in self._children:
                child.visible = bool(value)
        else:
            self._visible = bool(value)

    # ==================== 布局 ====================

    def _panel_constraints(self, placement: OverlayPlacement) -> BoxConstraints:
        """锚定面板的内容约束：窗口可用区域，可选与锚点等宽。"""
        margin = placement.margin
        max_width = max(0.0, self.width - 2 * margin)
        max_height = max(0.0, self.height - 2 * margin)
        anchor_rect = placement.anchor_rect()
        if placement.match_anchor_width and anchor_rect is not None:
            width = min(float(anchor_rect[2]), max_width)
            return BoxConstraints(
                min_width=width,
                max_width=width,
                min_height=0.0,
                max_height=max_height,
            )
        return BoxConstraints.loose(max_width, max_height)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        self.width, self.height = constraints.constrain(constraints.max_width, constraints.max_height)
        for child in self._children:
            if not child.visible:
                continue
            self.layout_entry(child)
        return (self.width, self.height)

    def layout_entry(self, child: Component, *, relayout: bool = True) -> bool:
        """布局/重定位层内单个条目（条目级布局根入口，§1）。

        Args:
            child: 层内条目根组件。
            relayout: ``True`` 重新测量并解析放置；``False`` 只按当前尺寸重新解析
                anchored 位置（锚点几何变化后跟随，不重复调用 ``layout()``）。

        Returns:
            条目 offset / 尺寸是否变化。
        """
        if child not in self._children:
            return False
        old_bounds = (child.offset_x, child.offset_y, child.width, child.height)
        placement = self._placements.get(child)
        if placement is not None and getattr(placement, "fixed", False):
            # 自由定位条目由组件提交几何；本层不把它重新居中/贴到 (0,0)。
            self._resolved_sides[child] = None
            if relayout:
                child_w, child_h = child.layout(BoxConstraints.loose(self.width, self.height))
                rect = self._positioned.get(child)
                if rect is None:
                    rect = (child.offset_x, child.offset_y, child_w, child_h)
                child.set_bounds_internal(*rect)
            else:
                child.set_bounds_internal(
                    child.offset_x, child.offset_y, child.width, child.height
                )
            return (child.offset_x, child.offset_y, child.width, child.height) != old_bounds
        if placement is None:
            self._resolved_sides[child] = None
            if relayout:
                child_constraints = BoxConstraints.loose(self.width, self.height)
                child_w, child_h = child.layout(child_constraints)
                child.set_bounds_internal(0, 0, child_w, child_h)
        else:
            if relayout:
                child_w, child_h = child.layout(self._panel_constraints(placement))
            else:
                child_w, child_h = child.width, child.height
            x, y, side = placement.resolve((child_w, child_h), (self.width, self.height))
            self._resolved_sides[child] = side
            notify_side = getattr(child, "on_overlay_side_resolved", None)
            if callable(notify_side):
                notify_side(side)
            child.set_bounds_internal(x, y, child_w, child_h)
        return (child.offset_x, child.offset_y, child.width, child.height) != old_bounds

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        return False


class OverlayHost(Component):
    """窗口浮层宿主组件：内容层 + 语义层 + 条目插入序。

    一般不需要直接创建：``Window`` 已自带默认根宿主；仅在需要嵌套作用域或
    自定义层集合时使用。内容统一通过 ``window.add_child`` 加入。

    - 自身尺寸贴合窗口（tight 布局）；``_children = [BaseLayer] + 语义层...``；
    - **z 序 = ``_records`` 条目插入序**（底 → 顶），与层名、层顺序无关；
    - 每个语义层可承载多个浮层条目，层只负责布局（placement / loose + (0,0)）；
    - 每个活动条目一个视觉组 token（条目根组件自身）。
    """

    def __init__(
        self,
        layers: Optional[List[str]] = None,
        content: Optional[Component] = None,
        default_layer: Optional[str] = None,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.default_layer = default_layer
        # layers= 是层名预设名单（顺序只影响 layers 列表展示，不决定 z 序）；
        # 配置外层名（含兼容别名解析后的规范名）惰性追加
        self._configured_layers: List[str] = list(DEFAULT_LAYERS if layers is None else layers)
        self._layer_by_name: Dict[str, OverlayLayer] = {}
        # 采用期重入保护：adopt 内部触发 on_mount 再次 adopt 时只更新元数据
        self._adopting: set = set()

        self._base_layer = BaseLayer()
        if content is not None:
            self._base_layer.add_child(content)
        self.add_child(self._base_layer)

        # 配置层立即创建（空层不参与布局/绘制/命中），顺序 = z 序
        for name in self._configured_layers:
            self._ensure_layer(name)

        self._records = _OverlayRecords(host=self)

        # 焦点陷阱协议状态（F-INFRA-03）：当前陷阱条目根 + 各陷阱打开前的焦点
        # 组件（嵌套 modal 逐层记录）；``_focus_trap_pending_enter`` 用于「打开
        # 时条目子树尚未挂载完成、暂无可聚焦组件」的延迟进入（下一次布局补齐）。
        self._focus_trap_owner: Optional[Component] = None
        self._focus_trap_returns: Dict[Component, Optional[Component]] = {}
        self._focus_trap_pending_enter: Optional[Component] = None
        # 窗口销毁 / 清空条目期间挂起焦点同步（避免关闭过程中逐条归还焦点）
        self._focus_sync_suspended = False
        # 焦点作用域协议（非 barrier 交互面板）：显式标记的条目根组件集合。
        # 与 barrier + focus_trap 正交，只影响 focus_order 的 Tab 遍历过滤。
        self._focus_scope_components: set = set()

    # ==================== 查询 ====================

    @property
    def base_layer(self) -> BaseLayer:
        return self._base_layer

    @property
    def layers(self) -> List[OverlayLayer]:
        """命名层列表（创建顺序；**顺序不决定 z 序**，层只是语义预设/布局容器）。"""
        return [child for child in self._children if isinstance(child, OverlayLayer)]

    @property
    def layer_names(self) -> List[str]:
        return [layer.name for layer in self.layers]

    def get_layer(self, name: str) -> OverlayLayer:
        """按名取层（不存在时惰性创建并追加）。"""
        return self._ensure_layer(name)

    def layer_for(self, component: Component) -> Optional[OverlayLayer]:
        """组件所在的命名层（未采用时 None）——兼容 0.7 的 layer_for。"""
        parent = getattr(component, "parent", None)
        return parent if isinstance(parent, OverlayLayer) else None

    def is_overlay_component(self, component: Component) -> bool:
        """组件是否由本宿主以浮层层持有（含出栈保留的隐藏条目）。"""
        return isinstance(getattr(component, "parent", None), OverlayLayer)

    # ==================== 条目查询（内部实现；用户面用 window.overlays / layer_for） ====================

    @property
    def _entries(self) -> List[Any]:
        """当前活动条目（内部只读副本，按入栈顺序）。"""
        return list(self._records.entries)

    @property
    def _entry_count(self) -> int:
        """当前活动浮层条目数量（内部/调试）。"""
        return self._records.entry_count

    def contains(self, component: Component) -> bool:
        """组件当前是否为活动浮层条目（release 后返回 False）。"""
        return self._records.get_entry(component) is not None

    def _get_entry(self, component: Component):
        """组件对应的条目元数据（内部：barrier / placement / dismiss 等；无则 None）。"""
        return self._records.get_entry(component)

    def _get_render_list(self) -> List[Component]:
        """按 z 序（底→顶）的活动浮层组件列表（内部）。"""
        return self.active_overlay_components()

    def move_to_front(self, component: Component) -> None:
        """全局置顶（跨层：之后的绘制 / 命中 / 视觉组都排在最上）。"""
        self._records.move_to_front(component)

    def move_to_back(self, component: Component) -> None:
        """全局置底（跨层：沉到所有浮层之下，仍在内容区之上）。"""
        self._records.move_to_back(component)

    def clear(self) -> None:
        """销毁全部浮层（窗口关闭/重置入口；等价 ``_clear_overlay_entries``）。"""
        self._clear_overlay_entries()

    def _content_components(self) -> List[Component]:
        """内容区组件（含隐藏组件，按树序；内部）。"""
        return list(self._base_layer.children)

    def active_overlay_components(self) -> List[Component]:
        """活动浮层组件（z 序：条目插入序，自底向顶）"""
        return [entry.component for entry in self._records.entries]

    def _visual_layers(self) -> List[Tuple[Any, Component]]:
        """当前帧视觉组（内部，自底向上）：[(BASE_LAYER, base), (entry, entry), ...]

        每个可见条目一个 token（条目根组件自身）；隐藏条目（release 保留实例、
        组件级 hide）不声明，表面由渲染器回收。
        """
        result: List[Tuple[Any, Component]] = [(BASE_LAYER, self._base_layer)]
        for entry in self._records.entries:
            component = entry.component
            if component.visible:
                result.append((component, component))
        return result

    # ==================== 内容区 ====================

    def _ensure_content_child(self, child: Component) -> None:
        """内容区与浮层层互斥：已由浮层层持有的组件禁止再加入内容树。"""
        if self.is_overlay_component(child):
            raise ValueError(
                "Component is already owned by an overlay layer; "
                "dispose the overlay before adding it as content"
            )

    def add_content(self, child: Component):
        self._ensure_content_child(child)
        self._base_layer.add_child(child)
        self.request_repaint()

    def insert_content(self, index: int, child: Component):
        self._ensure_content_child(child)
        self._base_layer.insert_child(index, child)
        self.request_repaint()

    def remove_content(self, child: Component):
        self._base_layer.remove_child(child)
        self.request_repaint()

    def remove_content_at(self, index: int) -> Component:
        child = self._base_layer.remove_child_at(index)
        self.request_repaint()
        return child

    def replace_content(self, old_child: Component, new_child: Component):
        self._ensure_content_child(new_child)
        self._base_layer.replace_child(old_child, new_child)
        self.request_repaint()

    def clear_content(self):
        self._base_layer.clear_children()
        self.request_repaint()

    def swap_content(self, i: int, j: int):
        self._base_layer.swap_children(i, j)
        self.request_layout()

    # ==================== 层（语义预设 / 布局容器） ====================

    def _ensure_layer(self, name: Optional[str]) -> OverlayLayer:
        """按名取层；不存在时惰性创建并追加（层顺序不影响 z 序）。

        旧层名先经 :data:`LAYER_ALIASES` 解析为规范名（``dropdown`` → ``popover``）。
        """
        resolved = self._canonical_layer(name or self.default_layer or "modal")
        existing = self._layer_by_name.get(resolved)
        if existing is not None:
            return existing

        layer = OverlayLayer(
            name=resolved,
            barrier=LAYER_BARRIER_DEFAULTS.get(resolved, False),
        )
        self._layer_by_name[resolved] = layer
        self.add_child(layer)
        self.request_layout()
        return layer

    @staticmethod
    def _canonical_layer(name: str) -> str:
        """把兼容层名解析为规范层名。"""
        return LAYER_ALIASES.get(name, name)

    @staticmethod
    def of(component: Component) -> "Optional[OverlayHost]":
        """沿 ``logical_parent`` 找最近的宿主（嵌套 host 取最近的）。"""
        node = getattr(component, "logical_parent", None)
        while node is not None:
            if isinstance(node, OverlayHost):
                return node
            node = getattr(node, "logical_parent", None)
        return None

    # ==================== adopt / release / dispose（O1.3） ====================

    def adopt(
        self,
        component: Component,
        *,
        layer: Optional[str] = None,
        placement: Optional[OverlayPlacement] = None,
        barrier: Optional[bool] = None,
        dismiss_on_outside_click: bool = False,
        consume_outside_press: bool = False,
        owner: Optional[Component] = None,
        show: bool = True,
    ) -> "OverlayHandle":
        """采用组件到宿主层（幂等；重入只更新元数据，不建第二个层/条目）。

        - 创建/复用命名层 → 挂到层内 → 设置 ``logical_parent`` → mount（若未挂载）；
        - ``owner`` 是生命周期所有者（声明者）；None 时按声明父 / 根 Window 推断；
        - ``consume_outside_press`` 控制外点关闭后是否吞噬事件（默认放行到下层）；
        - 声明但从未 adopt 的组件不占层（惰性采用由组件 ``show()`` 驱动）。
        """
        from .handle import OverlayHandle

        # 兼容层名（dropdown/fixed/sticky）在入口处解析为规范层（popover）
        if layer is not None:
            layer = self._canonical_layer(layer)

        if component in self._adopting:
            # 重入 adopt（如 on_mount 内部再次 adopt）：只同步元数据
            self._update_entry_metadata(
                component,
                layer=layer,
                placement=placement,
                barrier=barrier,
                dismiss_on_outside_click=dismiss_on_outside_click,
                consume_outside_press=consume_outside_press,
                owner=owner,
                show=show,
            )
            return OverlayHandle(self, component)

        if getattr(component, "_overlay_disposed", False):
            raise RuntimeError(
                "Overlay instance was disposed and cannot be shown again; "
                "create a new instance"
            )

        current_layer = self.layer_for(component)
        if current_layer is not None and current_layer not in self.layers:
            # 层属于其他宿主：不能当作"本宿主已采用"复用（否则组件物理留在
            # 原宿主层内、记录却进入本宿主）。跨窗口由 _validate_adopt_window
            # 拦截；同窗跨宿主按全新采用重新挂层。
            current_layer = None
        if current_layer is None:
            self._validate_adopt_window(component)
        entry = self._records.get_entry(component)
        if current_layer is not None and entry is None:
            # release 后再次采用：复用层内实例，只重新入栈（不重新 mount）
            self._records.push(
                component,
                layer_name=layer or current_layer.name,
                barrier=barrier,
                owner=owner if owner is not None else component._logical_parent,
                placement=placement,
                dismiss_on_outside_click=bool(dismiss_on_outside_click),
                consume_outside_press=bool(consume_outside_press),
                show=show,
            )
            return OverlayHandle(self, component)

        if current_layer is not None:
            self._update_entry_metadata(
                component,
                layer=layer,
                placement=placement,
                barrier=barrier,
                dismiss_on_outside_click=dismiss_on_outside_click,
                consume_outside_press=consume_outside_press,
                owner=owner,
                show=show,
            )
            return OverlayHandle(self, component)

        self._records.push(
            component,
            layer_name=layer or self.default_layer or "modal",
            barrier=barrier,
            owner=owner,
            placement=placement,
            dismiss_on_outside_click=bool(dismiss_on_outside_click),
            consume_outside_press=bool(consume_outside_press),
            show=show,
        )
        return OverlayHandle(self, component)

    def _validate_adopt_window(self, component: Component) -> None:
        """已挂载组件不得跨窗口采用（与 add_child 的 reparent 守卫语义一致）。

        ``_attach_overlay_entry`` 会先 detach 再挂层；若不预检，跨窗口 adopt
        会静默搬移组件，导致渲染在目标窗口而 owner 缓存仍指向源窗口。
        """
        if not getattr(component, "_is_mounted", False):
            return
        target_window = self.get_root_window()
        component_window = component.get_root_window()
        if (
            target_window is not None
            and component_window is not None
            and target_window is not component_window
        ):
            raise ValueError(
                "cannot adopt a mounted component across windows; "
                "remove or unmount it in the source window first"
            )

    def _update_entry_metadata(
        self,
        component: Component,
        *,
        layer: Optional[str],
        placement: Optional[OverlayPlacement],
        barrier: Optional[bool],
        dismiss_on_outside_click: bool,
        consume_outside_press: bool,
        owner: Optional[Component],
        show: bool,
    ) -> None:
        """同步已采用组件的条目元数据（层/放置/barrier/owner/可见性）。"""
        entry = self._records.get_entry(component)
        current_layer = self.layer_for(component)

        if entry is not None and layer is not None:
            # 层名以最新 adopt 为准（含 mount 期重入自注册）；barrier / focus_trap
            # 随层预设重算（z 序不受换层影响，需要调整顺序用 to_front / to_back）
            if current_layer is None or layer != current_layer.name:
                entry.layer_name = layer
                entry.focus_trap = LAYER_FOCUS_TRAP_DEFAULTS.get(layer, False)
                if barrier is None:
                    entry.barrier = LAYER_BARRIER_DEFAULTS.get(layer, False)

        if current_layer is not None and layer is not None and layer != current_layer.name:
            # 层变化：从旧层摘出、挂到新层（仅改变预设与布局容器）
            current_layer.detach(component)
            new_layer = self._ensure_layer(layer)
            new_layer.attach(component, placement)
            current_layer = new_layer

        if placement is not None and current_layer is not None:
            current_layer.set_placement(component, placement)
        if entry is not None:
            if placement is not None:
                entry.placement = placement
            if barrier is not None:
                entry.barrier = bool(barrier)
            if dismiss_on_outside_click:
                entry.dismiss_on_outside_click = True
            if consume_outside_press:
                entry.consume_outside_press = True
            if owner is not None:
                entry.owner = owner
                component._set_logical_parent(owner)

        if show:
            self._apply_visibility(component, True)
            # 显示即置顶：重复 adopt / show 的路径也把条目提到全局栈顶
            self._records.move_to_front(component)
        component.request_layout()
        self.request_layout()
        self._refresh_interaction()

    def release(self, component: Component) -> None:
        """出栈并隐藏，**保留层内实例**（可再次 adopt / open）。"""
        if self._records.get_entry(component) is not None:
            self._records.pop(component)
            return
        if self.is_overlay_component(component):
            self._apply_visibility(component, False)
            component.request_layout()
            self.request_layout()
            self._refresh_interaction()

    def dispose(self, component: Component, *, terminal: bool = True) -> None:
        """销毁浮层：摘层 + 卸载 + 断开声明关系。

        ``terminal=True``（默认，面向用户句柄）：组件进入终态，再次 adopt 抛错；
        ``terminal=False`` 用于内部重新配置（换层 / 内联切换后复用同一实例）。
        """
        if self._records.get_entry(component) is not None:
            self._records.dispose(component, terminal=terminal)
            return
        if self.is_overlay_component(component):
            self._dispose_component(component, terminal=terminal)
            return
        if terminal:
            setattr(component, "_overlay_disposed", True)

    def dispose_owned_by(self, owner) -> int:
        """沿 ``logical_parent`` 级联销毁 owner 名下的浮层（含出栈保留实例）。"""
        if owner is None:
            return 0
        disposed = 0
        for child in list(owner.logical_children):
            if self.is_overlay_component(child):
                self.dispose(child)
                disposed += 1
        return disposed

    # ==================== 浮层宿主协议（条目账本回调） ====================


    def _refresh_interaction(self) -> None:
        """浮层层级/可见性变化后校正焦点、鼠标捕获与悬停态（Window 实现）。

        先同步焦点陷阱（进入/归还），再交由窗口校正被遮挡的焦点/捕获/悬停：
        顺序保证「打开」时记录到打开前的焦点组件、「关闭」时先归还再校正。
        """
        self.sync_focus_trap()
        window = self.get_root_window()
        refresh = getattr(window, "refresh_overlay_interaction", None)
        if refresh is not None:
            refresh()

    @staticmethod
    def _apply_visibility(component: Component, visible: bool) -> None:
        """按浮层语义切换可见性。

        ``OverlayComponent`` 子类经 ``_set_overlay_visible`` 走
        ``show()`` / ``hide()``（触发 ``_on_show`` / ``_on_hide`` 与过渡动画）；
        普通组件直接设置 ``visible``。
        """
        apply = getattr(component, "_set_overlay_visible", None)
        if callable(apply):
            apply(visible)
            return
        if bool(component.visible) == visible:
            return
        component.visible = visible
        component.request_layout()

    def _attach_overlay_entry(self, entry, show: bool) -> bool:
        """入栈：确保组件挂载在命名层中；返回 True（层子树由管理器拥有）。"""
        component = entry.component
        if not isinstance(component, Component):
            raise TypeError(f"overlay expects a Component, got {type(component).__name__}")

        layer = self.layer_for(component)
        if layer is None:
            # 声明父（O1.1）：优先沿用已记录的声明关系；其次取采用前的宿主父
            # （普通内容组件被提升时，原父即声明者）；都缺失时用显式 owner，
            # 最后回退到根 Window（命令式 show_overlay 的窗口级浮层）。
            declarer = component._logical_parent
            previous_parent = component.parent
            if (
                declarer is None
                and previous_parent is not None
                and not isinstance(previous_parent, OverlayLayer)
            ):
                declarer = previous_parent
            if declarer is None:
                declarer = entry.owner
            if declarer is None:
                # 根宿主采用归 Window（窗口级浮层）；嵌套宿主采用归宿主自身
                # （``Overlay.of`` 才能沿 logical_parent 找到作用域宿主）。
                root = self.get_root_window()
                if root is not None and getattr(root, "overlay_host", None) is self:
                    declarer = root
                elif self._is_mounted:
                    declarer = self
                else:
                    declarer = root

            if previous_parent is not None:
                # 普通内容组件被提升为浮层：从原父摘下（不卸载），改由层持有
                previous_parent.detach_child(component)

            # 声明关系在 mount 之前写入：on_mount 内的 context 读取与
            # 晚到 add_child 都能沿 logical_parent 找到声明处。
            # mount 期间的重入 adopt 由 _adopting 守卫（只更新元数据）。
            component._set_logical_parent(declarer)
            if not component._is_mounted:
                self._adopting.add(component)
                try:
                    # 先于层挂载：捕获调用方 context 作用域（声明式包装器的 Context 语义）
                    component.mount()
                finally:
                    self._adopting.discard(component)

            layer = self._ensure_layer(entry.layer_name)
            layer.attach(component, entry.placement)

        # 放置描述以条目为权威，层只在布局期读取（派生引用）
        layer.set_placement(component, entry.placement)

        if show:
            self._apply_visibility(component, True)
        component.request_layout()
        self.request_layout()
        self._refresh_interaction()
        return True

    def _detach_overlay_entry(self, entry) -> None:
        """出栈：隐藏组件并保留层内实例（可再次入栈复用）。"""
        self._focus_scope_components.discard(entry.component)
        component = entry.component
        if not getattr(component, "_is_mounted", False):
            return
        self._apply_visibility(component, False)
        component.request_layout()
        self.request_layout()
        self._refresh_interaction()

    def _dispose_overlay_entry(self, entry, terminal: bool = True) -> None:
        self._dispose_component(entry.component, terminal=terminal)

    def _dispose_overlay_component(self, component: Component, terminal: bool = True) -> None:
        """销毁已出栈但仍保留在层内的组件（stack-only 浮层的兜底路径）。"""
        self._dispose_component(component, terminal=terminal)

    def _reorder_overlay_entries(self) -> None:
        # z 序 = 条目插入序；顺序变化只影响绘制/命中/焦点，无需改组件树
        self.request_repaint()
        self._refresh_interaction()

    def _clear_overlay_entries(self) -> None:
        self._focus_sync_suspended = True
        try:
            for layer in list(self.layers):
                for component in list(layer._children):
                    self._dispose_component(component)
        finally:
            # 窗口关闭/清空是焦点陷阱与焦点作用域的终点：不再逐条归还焦点
            self._focus_sync_suspended = False
            self._focus_trap_owner = None
            self._focus_trap_returns.clear()
            self._focus_trap_pending_enter = None
            self._focus_scope_components.clear()

    def _dispose_component(self, component: Component, terminal: bool = True) -> None:
        self._focus_scope_components.discard(component)
        layer = self.layer_for(component)
        if layer is None:
            if terminal:
                setattr(component, "_overlay_disposed", True)
            return
        if getattr(component, "_is_mounted", False):
            component.unmount()
        layer.detach(component)
        # 销毁是声明关系的终点（O1.1）
        component._set_logical_parent(None)
        if terminal:
            setattr(component, "_overlay_disposed", True)
            # 终态销毁后组件不再可见（OverlayHandle.is_open 以 visible 为准）
            if getattr(component, "_visible", False):
                component._visible = False
        self.request_layout()
        self._refresh_interaction()

    # ==================== 布局 / 绘制 / 命中 ====================

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        self.width, self.height = constraints.constrain(constraints.max_width, constraints.max_height)
        layer_constraints = BoxConstraints.tight(self.width, self.height)
        for child in self._children:
            if not child.visible:
                continue
            child_w, child_h = child.layout(layer_constraints)
            child.set_bounds_internal(0, 0, child_w, child_h)
        # 焦点陷阱兜底：声明式 open=True 在挂载期先 adopt、子组件后挂载，
        # 打开时可能还没有可聚焦目标；整窗布局帧（子树已挂载）补齐初始焦点进入。
        self.sync_focus_trap()
        return (self.width, self.height)

    # ==================== 条目级布局根（§1） ====================

    def layout_base(self) -> None:
        """只重新布局内容区（条目级布局根：base 部分）。

        宿主与命名层的几何不变（窗口未 resize）；调用方负责随后重定位 anchored 条目
        （``relayout_anchored_entries``）。
        """
        base = self._base_layer
        base_constraints = BoxConstraints.tight(self.width, self.height)
        base_w, base_h = base.layout(base_constraints)
        base.set_bounds_internal(0, 0, base_w, base_h)

    def layout_entry(self, component: Component, *, relayout: bool = True) -> bool:
        """只重新布局单个浮层条目（条目级布局根，§1）。

        条目隐藏在层内（组件级 hide / release 保留实例）时返回 False；调用方按
        「布局脏组保留待可见」处理。
        """
        if not component.visible:
            return False
        layer = self.layer_for(component)
        if layer is None:
            return False
        changed = layer.layout_entry(component, relayout=relayout)
        if relayout or changed:
            component.update_absolute_position(force=True)
        return changed

    def relayout_anchored_entries(
        self, already_laid_out: Optional[Iterable[Component]] = None
    ) -> List[Component]:
        """按最新锚点几何重新放置全部可见 anchored 条目（§1）。

        base 布局（锚点在内容区）或条目布局（锚点在另一个条目内）后调用。
        已在本帧 ``layout()`` 过的条目只重新解析放置、不重复测量（单次布局约束）；
        宽度跟随锚点（``match_anchor_width``）且本帧未测量的条目需要重新测量。

        Returns:
            位置或尺寸发生变化的条目列表（调用方据此标脏对应视觉组）。
        """
        measured = set(already_laid_out or ())
        changed: List[Component] = []
        for entry in self._records.entries:
            component = entry.component
            placement = entry.placement
            if placement is None or not component.visible:
                continue
            layer = self.layer_for(component)
            if layer is None:
                continue
            need_measure = placement.match_anchor_width and component not in measured
            if layer.layout_entry(component, relayout=need_measure):
                changed.append(component)
                component.update_absolute_position(force=True)
        return changed

    def render(self, context: IGraphicsContext):
        """按 z 序绘制：内容区 → 条目插入序（底 → 顶）。

        条目是真实组件，``paint`` 统一处理可见性与 offset 平移；层不承担绘制。
        """
        if self._base_layer.visible:
            self._base_layer.paint(context)
        for entry in self._records.entries:
            entry.component.paint(context)

    def containing_layer(self, component: Component) -> Optional[OverlayLayer]:
        """组件所在的命名层（沿宿主父链找最近的层；内容组件返回 None）。"""
        node: Optional[Component] = component
        while node is not None and node is not self:
            parent = getattr(node, "parent", None)
            if isinstance(parent, OverlayLayer):
                return parent
            node = parent
        return None

    def _entry_root_of(self, component: Component) -> Optional[Component]:
        """组件所属条目的根（父节点是根宿主 ``OverlayLayer`` 的祖先）。

        内容组件与嵌套宿主的条目返回 None（嵌套作用域的浮层随外层内容绘制）。
        """
        root_layers = set(self.layers)
        node: Optional[Component] = component
        while node is not None and node is not self:
            parent = getattr(node, "parent", None)
            if isinstance(parent, OverlayLayer) and parent in root_layers:
                return node
            node = parent
        return None

    def _entry_index_of(self, component: Component) -> Optional[int]:
        """组件所属条目在插入序中的索引；内容 / 嵌套宿主条目返回 None。"""
        root = self._entry_root_of(component)
        if root is None:
            return None
        return self._records.index_of(root)

    def is_blocked_by_opaque(self, component: Component) -> bool:
        """组件是否被其上方（插入序更大）的可见 barrier 条目遮挡。

        - 内容组件 / 嵌套宿主条目（``_entry_index_of`` 为 None）→ 任一可见
          barrier 条目都遮挡；
        - 条目内组件 → 只看索引更大（更靠上）的可见 barrier 条目，不看自身。
        """
        start = self._entry_index_of(component)
        start = -1 if start is None else start
        for index, entry in enumerate(self._records.entries):
            if index <= start:
                continue
            if entry.component.visible and entry.barrier:
                return True
        return False

    def focus_order(self, components: Iterable[Component]) -> List[Component]:
        """按「内容逻辑树 → 条目插入序」给出可聚焦顺序。

        - 内容组件在前（深度优先）；条目组件按插入序及其内部树序；
        - 被 barrier 条目遮挡的组件不参与（焦点不下沉）；
        - 存在可见的 barrier + ``focus_trap`` 条目时，焦点限制在该条目及其
          上方条目（modal 内 Tab 不逃逸）；
        - 存在可见的 ``focus_scope`` 条目（非 barrier 交互面板，如 Picker 面板）
          时，焦点限制在该条目子树内；作用域条目位于 ``focus_trap`` 条目之下时
          陷阱优先，不叠加作用域过滤。
        """
        candidates = set(components)
        entries = self._records.entries

        # 1) DFS 顺序键：内容 (0, path...)，条目 (1, entry_index, path...)
        order: Dict[Component, Tuple[int, ...]] = {}
        entry_of: Dict[Component, int] = {}

        def walk(
            node: Component,
            prefix: Tuple[int, ...],
            key_prefix: Tuple[int, ...],
            entry_index: Optional[int],
        ) -> None:
            # 隐藏节点及其子树不参与焦点顺序（隐藏浮层 / keep_alive 子树）
            if not getattr(node, "visible", True):
                return
            # 退场中的旧路由页仍绘制但 inert：其子树不进入 Tab 顺序
            if getattr(node, "_inert", False):
                return
            if node in candidates:
                order[node] = key_prefix + prefix
                if entry_index is not None:
                    entry_of[node] = entry_index
            for index, child in enumerate(node.all_children):
                walk(child, prefix + (index,), key_prefix, entry_index)

        walk(self._base_layer, (), (0,), None)
        for entry_index, entry in enumerate(entries):
            walk(entry.component, (), (1, entry_index), entry_index)

        # 2) 焦点陷阱：最靠上的可见 barrier + focus_trap 条目限制范围
        trap_index: Optional[int] = None
        for entry_index, entry in enumerate(entries):
            if entry.component.visible and entry.barrier and entry.focus_trap:
                trap_index = entry_index
        if trap_index is not None:
            order = {
                component: key
                for component, key in order.items()
                if component in entry_of and entry_of[component] >= trap_index
            }

        # 2b) 焦点作用域（非 barrier 交互面板）：最靠上的可见 focus_scope 条目
        #     把 Tab 限制在其子树内。barrier + focus_trap 条目更靠上时陷阱优先。
        scope_root = self.focus_scope_root()
        scope_index = self._records.index_of(scope_root) if scope_root is not None else None
        if scope_root is not None and scope_index is not None:
            if trap_index is None or scope_index >= trap_index:
                order = {
                    component: key
                    for component, key in order.items()
                    if component in entry_of and entry_of[component] == scope_index
                }

        # 3) 过滤被遮挡组件，按插入序 + 树序排序
        return sorted(
            (component for component in order if not self.is_blocked_by_opaque(component)),
            key=lambda component: order[component],
        )

    # ==================== 焦点作用域协议（非 barrier 交互面板） ====================

    def set_focus_scope(self, component: Component, enabled: bool = True) -> None:
        """标记 / 取消浮层条目的焦点作用域（Tab 遍历限制协议）。

        焦点作用域是 **非 barrier** 交互面板（如 Picker 面板）的 Tab 限制协议：
        作用域条目可见期间，Tab / Shift+Tab 只在该条目子树内遍历，不逃逸到
        页面其余组件（也就不会触发触发器 focus-out 而误关面板）。

        与 ``barrier + focus_trap`` 协议正交：

        - 不移入 / 归还焦点，不拦截鼠标，不改变外点关闭与 ``consume_outside_press``；
        - 只影响 :meth:`focus_order` 的 Tab 遍历过滤；
        - barrier + focus_trap 条目更靠上时陷阱优先（modal 内 Tab 仍按陷阱遍历）。

        Args:
            component: 本宿主的浮层条目根组件（adopt 后调用）。
            enabled: True = 注册 / 保持作用域标记；False = 取消标记。
        """
        if enabled:
            self._focus_scope_components.add(component)
        else:
            self._focus_scope_components.discard(component)

    def clear_focus_scope(self) -> None:
        """清空全部焦点作用域标记（窗口销毁 / 批量清理入口）。"""
        self._focus_scope_components.clear()

    def focus_scope_root(self) -> Optional[Component]:
        """当前生效的焦点作用域根：最靠上的可见 ``focus_scope`` 条目组件。

        无有效作用域（未标记 / 作用域条目已隐藏或已出层）时返回 ``None``。
        """
        root: Optional[Component] = None
        for entry in self._records.entries:
            component = entry.component
            if component.visible and component in self._focus_scope_components:
                root = component
        return root

    def is_in_focus_scope(self, component: Component) -> bool:
        """``component`` 是否位于当前焦点作用域内（作用域条目子树；无作用域 False）。"""
        root = self.focus_scope_root()
        if root is None:
            return False
        return self._is_in_subtree(component, root)

    # ==================== 焦点陷阱协议（focus trap） ====================

    def sync_focus_trap(self) -> None:
        """按当前可见条目校正焦点陷阱（幂等）：进入新陷阱 / 归还已关闭陷阱焦点。

        协议（对齐 antd Modal focus trap 与 ``afterClose`` 归还焦点）：

        - 最靠上的可见 ``barrier + focus_trap`` 条目为当前陷阱：陷阱出现时记录
          打开前的焦点组件，并把焦点移入条目内首个可聚焦组件；条目内暂无可聚焦
          组件时清空焦点，待条目子树挂载完成的布局帧再补齐进入；
        - 陷阱隐藏 / release / dispose 后把焦点归还给打开前的组件（已卸载或不可
          交互则清空）；
        - 嵌套陷阱按打开顺序逐层记录、关闭时逐层归还；焦点已被用户移到陷阱外时
          不抢回。

        宿主生命周期（adopt / release / dispose / 重排 / 整窗布局）会自动调用；
        直接控制显隐的浮层组件（Modal / Drawer / Fullscreen 等）在 ``_on_show``
        与退场动画收尾（``_on_animation_settled(False)``）调用本方法，保证
        「打开即进入、关闭动画结束即归还」。
        """
        if self._focus_sync_suspended:
            return
        manager = self._focus_manager()
        if manager is None:
            return
        trap_entry = self._top_focus_trap_entry()
        trap: Optional[Component] = (
            trap_entry.component if trap_entry is not None else None
        )
        owner = self._focus_trap_owner
        if trap is owner:
            if trap is not None and self._focus_trap_pending_enter is trap:
                self._try_pending_focus_enter(trap, manager)
            return
        if trap is not None and self._is_nested_trap(trap, owner):
            # 上层新陷阱（如 modal 内再开 modal）：保留旧陷阱记录，焦点移入新条目
            self._focus_trap_pending_enter = None
            self._focus_trap_owner = trap
            self._focus_trap_returns[trap] = manager.get_focused()
            self._enter_focus_trap(trap, manager)
            return
        # 关闭当前陷阱（或切回更下层陷阱）：先归还打开前焦点，再按需进入下层
        self._leave_focus_trap(manager)
        self._focus_trap_pending_enter = None
        self._focus_trap_owner = trap
        if trap is not None:
            current = manager.get_focused()
            if current is None or not self._is_in_subtree(current, trap):
                # 下层陷阱的「打开前焦点」在它首次成为 owner 时已记录，不覆盖
                self._focus_trap_returns.setdefault(trap, current)
                self._enter_focus_trap(trap, manager)
        self._prune_focus_trap_returns()

    def _focus_manager(self):
        """当前窗口的 FocusManager（未挂载 / 无窗口时 None）。"""
        window = self.get_root_window()
        return getattr(window, "focus_manager", None) if window is not None else None

    def _top_focus_trap_entry(self) -> "Optional[_OverlayRecord]":
        """最靠上的可见 ``barrier + focus_trap`` 条目（当前焦点陷阱）。"""
        trap: "Optional[_OverlayRecord]" = None
        for entry in self._records.entries:
            if entry.component.visible and entry.barrier and entry.focus_trap:
                trap = entry
        return trap

    def _is_nested_trap(self, trap: Optional[Component], owner: Optional[Component]) -> bool:
        """``trap`` 是否为 ``owner`` 之上新打开的嵌套陷阱（插入序更大）。"""
        if trap is None or owner is None:
            return False
        trap_index = self._entry_index_of(trap)
        owner_index = self._entry_index_of(owner)
        return trap_index is not None and owner_index is not None and trap_index > owner_index

    @staticmethod
    def _is_in_subtree(component: Component, root: Component) -> bool:
        """组件是否在 ``root`` 的宿主父链子树内（含 root 自身）。"""
        node: Optional[Component] = component
        while node is not None:
            if node is root:
                return True
            node = getattr(node, "parent", None)
        return False

    def _first_focusable_in(
        self, root: Component, manager
    ) -> Optional[Component]:
        """``root`` 子树内按焦点顺序的首个可聚焦组件（无则 None）。

        复用 :meth:`focus_order` 的排序与遮挡过滤（FocusManager 已注册集合 →
        内容逻辑树在前、条目按插入序；被遮挡者排除），再裁剪到 ``root`` 子树。
        """
        for component in manager.focus_order():
            if isinstance(component, Component) and self._is_in_subtree(component, root):
                return component
        return None

    def _enter_focus_trap(self, trap: Component, manager) -> None:
        """把焦点移入陷阱条目；条目内暂无可用目标时清空焦点并登记延迟进入。"""
        target = self._first_focusable_in(trap, manager)
        if target is not None:
            self._focus_trap_pending_enter = None
            manager.request_focus(target)
            return
        # 打开时子树可能尚未挂载完成（声明式 open=True 先 adopt、后挂子组件）：
        # 旧焦点已被 barrier 遮挡，先清空避免输入穿透，布局帧再补齐进入。
        self._focus_trap_pending_enter = trap
        current = manager.get_focused()
        if current is None or not self._is_in_subtree(current, trap):
            manager.clear_focus()

    def _try_pending_focus_enter(self, trap: Component, manager) -> None:
        """延迟进入：条目子树挂载完成后补上初始焦点（幂等）。"""
        target = self._first_focusable_in(trap, manager)
        if target is None:
            return
        self._focus_trap_pending_enter = None
        manager.request_focus(target)

    def _leave_focus_trap(self, manager) -> None:
        """归还当前陷阱打开前的焦点（原组件不可用则清空）。"""
        owner = self._focus_trap_owner
        if owner is None:
            return
        previous = self._focus_trap_returns.pop(owner, None)
        current = manager.get_focused()
        if current is not None and not self._is_in_subtree(current, owner):
            # 焦点已被用户移到陷阱外（例如陷阱上方的非陷阱浮层）：不抢回
            return
        if previous is not None:
            manager.request_focus(previous)
            if manager.get_focused() is previous:
                return
        manager.clear_focus()

    def _prune_focus_trap_returns(self) -> None:
        """丢弃已不再是活动条目的陷阱记录（非 LIFO 关闭时的残留）。"""
        for component in list(self._focus_trap_returns):
            if not self.contains(component):
                self._focus_trap_returns.pop(component, None)

    def find_component_at(
        self, x: float, y: float, fallback: Optional[Component] = None
    ) -> Optional[Component]:
        """按全局插入序反向命中（后显示者优先），条目级 barrier 拦截。"""
        for entry in reversed(self._records.entries):
            component: Component = entry.component
            if not component.visible:
                continue
            local_x = x - component.offset_x
            local_y = y - component.offset_y
            if entry.placement is None or (
                0 <= local_x <= component.width and 0 <= local_y <= component.height
            ):
                result = component.find_component_at(local_x, local_y)
                if result is not None:
                    return result
            if entry.barrier:
                return None

        base_result: Optional[Component] = self._base_layer.find_component_at(x, y)
        if base_result is not None:
            return base_result
        return fallback

    @staticmethod
    def _point_in_anchor(entry: _OverlayRecord, x: float, y: float) -> bool:
        """点击点是否落在条目锚点（触发器）窗口矩形内。"""
        placement: Optional[OverlayPlacement] = entry.placement
        if placement is None or placement.anchor is None:
            return False
        rect = placement.anchor_rect()
        if rect is None:
            return False
        ax, ay, aw, ah = rect
        return ax <= x <= ax + aw and ay <= y <= ay + ah

    def handle_overlay_outside_press(self, x: float, y: float) -> bool:
        """处理浮层面板外的 MOUSE_DOWN（点击外部关闭，含嵌套宿主）。

        先处理本宿主的条目（根宿主浮层位于最上层），未被消费时按树序
        递归到嵌套宿主——嵌套宿主采用的浮层此前永远不会收到外点关闭。
        """
        if self._handle_own_outside_press(x, y):
            return True
        for host in self._nested_hosts():
            if host.handle_overlay_outside_press(x, y):
                return True
        return False

    def _nested_hosts(self) -> List["OverlayHost"]:
        """子树内的嵌套宿主（深度优先；嵌套宿主的内部由它自己递归）。"""
        result: List[OverlayHost] = []
        stack: List[Any] = list(self.all_children)
        while stack:
            node = stack.pop()
            if isinstance(node, OverlayHost):
                result.append(node)
                continue
            stack.extend(getattr(node, "all_children", ()))
        return result

    def _handle_own_outside_press(self, x: float, y: float) -> bool:
        """处理本宿主账本内的外点关闭（坐标按宿主绝对原点换算）。"""

        # 面板 / 锚点矩形使用窗口坐标；组件 offset 相对宿主层（嵌套宿主有偏移）
        origin_x, origin_y = self.get_absolute_position()
        for entry in reversed(self._records.entries):
            component = entry.component
            if not component.visible:
                continue
            local_x = x - origin_x - component.offset_x
            local_y = y - origin_y - component.offset_y
            if component.contains_point(local_x, local_y):
                return False
            if self._point_in_anchor(entry, x, y):
                return False
            if entry.barrier:
                return False
            if not entry.dismiss_on_outside_click:
                continue

            handler = getattr(component, "_on_overlay_outside_press", None)
            if callable(handler):
                handler(x, y)
            else:
                hide = getattr(component, "hide", None)
                if callable(hide):
                    hide()
                else:
                    component.visible = False
                    component.request_layout()
            # 默认放行：关闭浮层后同一击继续路由到下层组件
            # （Flutter consumeOutsideTap=false / rc-trigger 语义）
            return entry.consume_outside_press
        return False

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        return False

    # ==================== 生命周期 ====================

    def on_unmount(self):
        # 内容与层子树已由 unmount 递归卸载；这里只清理层元数据，避免残留引用
        for layer in self.layers:
            for component in list(layer._children):
                component._set_logical_parent(None)
            layer.detach()
            if layer in self._children:
                self._children.remove(layer)
        self._layer_by_name.clear()
        self._configured_layers.clear()
        self._records.clear()
        self._focus_trap_owner = None
        self._focus_trap_returns.clear()
        self._focus_trap_pending_enter = None
        self._focus_scope_components.clear()
        super().on_unmount()


__all__ = [
    "BaseLayer",
    "DEFAULT_LAYERS",
    "LAYER_ALIASES",
    "LAYER_BARRIER_DEFAULTS",
    "OverlayHost",
    "OverlayLayer",
]
