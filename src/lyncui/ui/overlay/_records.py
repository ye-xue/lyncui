"""浮层条目记录（OverlayHost 内部元数据）

模型（ADR 0005）：
- **浮层是窗口组件树中的真实组件**：每个浮层记录由宿主（``OverlayHost``）
  挂入语义层（``OverlayLayer``）并挂载，参与布局、挂载/卸载、resize
  通知与事件注册，不存在“栈外组件”。
- **记录只保存浮层元数据**：哪些组件是浮层、浮层之间的全局插入序、是否
  拦截下层交互（barrier / focus_trap）。内容区归 ``BaseLayer`` 组件树管理，
  本类不保存内容条目，也不做镜像。
- **插入序即 z 序**：``_entries`` 顺序从底到顶，是绘制、命中、焦点与视觉组的
  唯一权威；层名只提供 barrier / focus_trap / 布局等语义预设。
- **出栈 ≠ 销毁**：``pop`` 只把浮层移出层级（宿主负责隐藏，实例与层保留可复用）；
  销毁走 ``dispose``（卸载层子树并移除）。
- **生命周期所有权（owner）**：每条记录登记声明者；owner 卸载时沿
  ``logical_parent`` 级联销毁名下浮层（``OverlayHost.dispose_owned_by``）。

线程模型：仅主线程访问（后台线程经 ``EventLoop.post_event`` 投递）。
"""

from typing import List, Optional

from ._defaults import LAYER_BARRIER_DEFAULTS, LAYER_FOCUS_TRAP_DEFAULTS


class _OverlayRecord:
    """
    浮层条目 - 描述一个窗口浮层组件及其交互行为

    对应 Flutter 的 OverlayEntry。条目只是元数据，组件本身在窗口组件树中：
    由 ``_OverlayRecords.push`` 交给宿主挂载，或由组件自身在挂载时注册
    （``OverlayComponent``）。

    Attributes:
        component: 浮层组件
        barrier: 是否拦截下层交互（True = 不透明遮罩；不再是“内容区”标志）
        focus_trap: 是否限制 Tab 在条目范围内（由层预设解析）
        layer_name: 语义层级名称（映射到默认 barrier / focus_trap 预设）
        added: 组件是否由本栈交给宿主挂载（宿主拥有的 stack-only 浮层）
        owner: 生命周期所有者（声明该浮层的组件；None = 不参与级联销毁）
        placement: 锚定放置描述（UI 层对象，core 只透传不解析；None = 非锚定）
        dismiss_on_outside_click: 点击面板外时是否由宿主调用组件钩子关闭
        consume_outside_press: 外点关闭后是否消费该 MOUSE_DOWN（False = 继续传给下层）

    浮层被宿主移入独立 ``OverlayLayer`` 后，``component.parent`` 不再指向声明者，
    因此「谁卸载时该销毁这个浮层」必须由 ``owner`` 单独记录（对齐 React 声明式挂载 /
    Flutter OverlayPortal 的 owner 语义）。
    """

    # 语义层级名称到默认 barrier 的映射见 ``_defaults.LAYER_BARRIER_DEFAULTS``
    # （唯一权威表，A10；本类不再维护副本）。

    def __init__(
        self,
        component,
        layer_name: Optional[str] = None,
        barrier: Optional[bool] = None,
        owner=None,
        placement=None,
        dismiss_on_outside_click: bool = False,
        consume_outside_press: bool = False,
    ):
        """
        Args:
            component: 浮层组件（通常是窗口组件树中的组件）
            layer_name: 语义层级名称（modal / tooltip / popover 等）
            barrier: 是否拦截下层交互（None 时根据 layer_name 推断，无层级则 False）
            owner: 生命周期所有者（声明组件；None = 不参与 owner 级联销毁）
            placement: 锚定放置描述（UI 层 ``OverlayPlacement``；core 不解析）
            dismiss_on_outside_click: 点击面板外是否触发组件的关闭钩子
            consume_outside_press: 外点关闭后是否消费该 MOUSE_DOWN
                （False 与 Flutter ``consumeOutsideTap=false`` 一致：
                关闭浮层后同一击继续路由到下层组件）
        """
        if layer_name == "base":
            raise ValueError(
                "layer_name='base' is not supported: window content lives in the component tree, "
                "not in the content stack"
            )

        self.component = component
        self.layer_name = layer_name
        self.added: bool = False
        self.owner = owner
        self.placement = placement
        self.dismiss_on_outside_click = bool(dismiss_on_outside_click)
        self.consume_outside_press = bool(consume_outside_press)

        default_barrier = LAYER_BARRIER_DEFAULTS.get(layer_name, False) if layer_name else False
        self.barrier = bool(barrier if barrier is not None else default_barrier)
        self.focus_trap = bool(LAYER_FOCUS_TRAP_DEFAULTS.get(layer_name, False)) if layer_name else False
        self._stack: Optional["_OverlayRecords"] = None

    def __repr__(self):
        comp_name = type(self.component).__name__ if self.component else "None"
        return (
            f"_OverlayRecord(component={comp_name}, barrier={self.barrier}, "
            f"focus_trap={self.focus_trap}, layer_name={self.layer_name!r})"
        )


class _OverlayRecords:
    """
    窗口浮层栈 - 全局插入序（z 序唯一权威）与交互拦截元数据

    对应 Flutter 的 Overlay（entry 列表部分）。**它不再是窗口全部内容的
    Z 轴管理器**：内容区由 ``Window._children`` 组件树负责；浮层也是树中的
    组件，由宿主（Window）布局、挂载、卸载。本类维护：

    - 浮层全局插入序（绘制顺序、命中顺序、焦点顺序、视觉组顺序；底 → 顶）
    - 每个浮层的 barrier / focus_trap 配置（条目级，层名只提供预设）
    - 宿主挂载/卸载/隐藏的协调（通过 host 回调）

    宿主协议（由 OverlayHost 实现）：
        _attach_overlay_entry(entry, show: bool) -> bool
            确保条目组件已挂载在独立视觉层中；返回 True 表示层子树由宿主拥有
            （出栈隐藏保留、dispose 卸载）。``show`` 为 True 时同时确保可见。
        _detach_overlay_entry(entry) -> None
            浮层出栈：隐藏组件并保留层与实例（层表面由渲染器回收）。
        _dispose_overlay_entry(entry) -> None
            浮层销毁：卸载层子树并从宿主移除。
        _dispose_overlay_component(component) -> None
            销毁已出栈但仍保留在宿主层内的组件（release 后兜底路径）。
        _reorder_overlay_entries() -> None
            栈序变化后的重绘通知。
        _clear_overlay_entries() -> None
            清空前的层清理（卸载/移除全部条目层）。
    """

    def __init__(self, host):
        self._entries: List[_OverlayRecord] = []
        self._version: int = 0
        self._host = host

    def _bump_version(self):
        self._version += 1

    @property
    def version(self) -> int:
        """当前结构版本号（任何插入/移除/重排都会让它变化）"""
        return self._version

    @property
    def host(self):
        """宿主（OverlayHost）"""
        return self._host

    # ==================== 宿主协调 ====================

    def _attach(self, entry: _OverlayRecord, show: bool) -> None:
        entry.added = bool(self._host._attach_overlay_entry(entry, show))

    def _detach(self, entry: _OverlayRecord) -> None:
        self._host._detach_overlay_entry(entry)

    def _dispose(self, entry: _OverlayRecord, terminal: bool = True) -> None:
        self._host._dispose_overlay_entry(entry, terminal=terminal)

    def _notify_reorder(self) -> None:
        self._host._reorder_overlay_entries()

    # ==================== 条目管理 ====================

    def insert(self, entry: _OverlayRecord, index: Optional[int] = None, *, show: bool = True):
        """
        插入浮层条目（宿主会确保组件已挂载到语义层；默认追加到全局栈顶）

        Args:
            entry: 要插入的 _OverlayRecord
            index: 插入位置（None = 栈顶；越界自动钳制）
            show: 入栈后是否确保组件可见（False 用于组件自注册，避免强制显示）
        """
        if entry._stack is not None and entry._stack is not self:
            raise RuntimeError("_OverlayRecord is already mounted to another stack")

        # 已在本栈中：先摘除旧条目再重新插入（避免重复）
        was_present = entry._stack is self
        old_index = self._entries.index(entry) if was_present else None
        if was_present:
            self._entries.remove(entry)

        if index is None:
            index = len(self._entries)
        index = max(0, min(index, len(self._entries)))
        self._entries.insert(index, entry)
        entry._stack = self

        self._bump_version()
        try:
            self._attach(entry, show)
        except Exception:
            # 宿主挂载失败：回滚条目元数据，避免"栈里有条目、树里没有层"的幽灵状态
            self._entries.remove(entry)
            entry._stack = None
            if was_present and old_index is not None:
                self._entries.insert(old_index, entry)
                entry._stack = self
            self._bump_version()
            if not was_present:
                # 宿主可能已创建部分层结构；销毁新条目的残留层（无层时为 no-op）
                self._host._dispose_overlay_component(entry.component, terminal=False)
            raise

    def remove(self, entry: _OverlayRecord):
        """
        移除浮层条目（宿主拥有的组件会被隐藏，不销毁）

        Args:
            entry: 要移除的 _OverlayRecord
        """
        if entry not in self._entries:
            raise RuntimeError(f"_OverlayRecord({entry}) not found in this stack")
        self._entries.remove(entry)
        entry._stack = None
        self._bump_version()
        self._detach(entry)

    def dispose(self, component, *, terminal: bool = True):
        """
        销毁浮层：出栈并卸载宿主层内的组件

        已出栈但仍保留在层内的组件（release 后）同样销毁。
        ``terminal=False``：内部重新配置（换层/内联切换），组件可再次采用。
        """
        entry = self.get_entry(component)
        if entry is not None:
            self._entries.remove(entry)
            entry._stack = None
            self._bump_version()
            self._dispose(entry, terminal=terminal)
        else:
            self._host._dispose_overlay_component(component, terminal=terminal)
            self._bump_version()

    def get_entry(self, component) -> Optional[_OverlayRecord]:
        """获取组件对应的 _OverlayRecord"""
        for entry in self._entries:
            if entry.component is component:
                return entry
        return None

    def index_of(self, component) -> Optional[int]:
        """组件在插入序中的索引（底 = 0；不在栈中返回 None）"""
        for index, entry in enumerate(self._entries):
            if entry.component is component:
                return index
        return None

    # ==================== 遮挡查询 ====================

    def is_blocked_by_opaque(self, component) -> bool:
        """
        检查组件是否被上方的 barrier 条目遮挡

        用于焦点管理：如果组件被 barrier 浮层遮挡，不应获得焦点。
        遮挡判定按全局插入序（条目级）由宿主负责。

        Args:
            component: 要检查的组件

        Returns:
            True = 被遮挡，不应获得焦点/事件
        """
        return bool(self._host.is_blocked_by_opaque(component))

    # ==================== 重排 ====================

    def move_to_front(self, component):
        """将浮层移到全局栈顶（跨层）"""
        entry = self.get_entry(component)
        if entry is None:
            return
        if self._entries and self._entries[-1] is entry:
            return
        self._entries.remove(entry)
        self._entries.append(entry)
        self._bump_version()
        self._notify_reorder()

    def move_to_back(self, component):
        """将浮层移到全局栈底（跨层，仍在内容区之上）"""
        entry = self.get_entry(component)
        if entry is None:
            return
        if self._entries and self._entries[0] is entry:
            return
        self._entries.remove(entry)
        self._entries.insert(0, entry)
        self._bump_version()
        self._notify_reorder()

    def reorder(self, component, new_index: int):
        """将浮层移到指定位置（越界自动钳制）"""
        entry = self.get_entry(component)
        if entry is not None:
            self._entries.remove(entry)
            index = max(0, min(new_index, len(self._entries)))
            self._entries.insert(index, entry)
            self._bump_version()
            self._notify_reorder()

    # ==================== 便捷 API ====================

    def push(
        self,
        component,
        *,
        layer_name: Optional[str] = None,
        barrier: Optional[bool] = None,
        index: Optional[int] = None,
        show: bool = True,
        owner=None,
        placement=None,
        dismiss_on_outside_click: Optional[bool] = None,
        consume_outside_press: Optional[bool] = None,
    ):
        """
        将组件推入浮层栈顶（宿主会确保组件已挂载到独立层）

        如果组件已在栈中，先移除旧条目再插入新条目（重排到 index/栈顶）。

        Args:
            component: 浮层组件
            layer_name: 语义层级名称（modal / tooltip / popover 等）
            barrier: 是否拦截下层交互（None 时根据 layer_name 推断）
            index: 插入位置（None 追加到栈顶）
            show: 是否确保组件可见（组件自注册传 False，避免强制显示）
            owner: 生命周期所有者（None = 保留既有归属；从未登记则不参与级联销毁）
            placement: 锚定放置描述（UI 层对象；None = 非锚定 / 保留既有）
            dismiss_on_outside_click: 点击面板外是否关闭（None = 保留既有 / 默认 False）
            consume_outside_press: 外点关闭后是否消费事件（None / False = 放行到下层）
        """
        old_entry = self.get_entry(component)
        if old_entry is not None:
            self._entries.remove(old_entry)
            old_entry._stack = None

        entry = _OverlayRecord(
            component=component,
            layer_name=layer_name,
            barrier=barrier,
            owner=owner,
            placement=placement,
            dismiss_on_outside_click=bool(dismiss_on_outside_click),
            consume_outside_press=bool(consume_outside_press),
        )
        self.insert(entry, index=index, show=show)

    def pop(self, component):
        """
        从栈中移除组件（不销毁，宿主拥有的组件会被隐藏以保留实例）

        不存在时不报错。
        """
        entry = self.get_entry(component)
        if entry is not None:
            self.remove(entry)

    def contains(self, component) -> bool:
        """检查组件是否在浮层栈中（已出栈但仍由宿主保留的组件返回 False）"""
        return self.get_entry(component) is not None

    def clear(self):
        """清空所有浮层条目（宿主层内的保留实例一并销毁；窗口销毁时幂等）"""
        self._host._clear_overlay_entries()
        for entry in self._entries:
            entry._stack = None
        self._entries.clear()
        self._bump_version()

    @property
    def entry_count(self) -> int:
        """浮层条目数量"""
        return len(self._entries)

    @property
    def entries(self) -> List[_OverlayRecord]:
        """获取所有浮层条目（只读副本；插入序，底 → 顶 = z 序）"""
        return self._entries.copy()

    def __repr__(self):
        entries_str = ", ".join(repr(e) for e in self._entries)
        return f"_OverlayRecords([{entries_str}])"
