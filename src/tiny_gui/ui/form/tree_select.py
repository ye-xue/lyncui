"""TreeSelect 树选择：把 Tree 放进下拉选择器。

对齐 AntD ``TreeSelect``（tree_data / value / multiple / checkable / 展开控制 /
show_search / load_data / allow_clear / max_tag_count / size / status / placement）。
多选（无复选框）使用 Tree 多选高亮；``checkable=True`` 隐含多选并使用复选框级联。
"""

from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union, cast

from ...core import Color, Rect
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._empty_state import create_empty_view
from .._focus_ring import focus_ring_bounds, paint_focus_ring
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import resolve_component_tokens, tree_select_metrics
from ..core import BoxConstraints, Component
from ..display.icons import Close, Down
from ..display.text import Text
from ..display.tree import Tree, TreeNode
from ..enums import ComponentSize, ValidateStatus
from ..overlay.anchored_panel import AnchoredPanel
from ..overlay.placement import OverlaySide
from ._chip import SelectionChip
from ._trigger import ThemeListenerMixin


class _TreeSelectPanel(AnchoredPanel):
    """树选择面板：单个 Tree（含内建搜索框）。"""

    default_layer = None

    def __init__(self, tree_select: "TreeSelect"):
        super().__init__(
            tree_select,
            anchor=tree_select,
            preferred_side=tree_select.placement,
            gap=4.0,
            dismiss_on_outside_click=True,
            consume_outside_press=False,
        )
        self._tree_select = tree_select
        if tree_select._tree is not None:
            self.add_child(tree_select._tree)

    def _on_overlay_outside_press(self, x: float, y: float):
        self._tree_select._request_open(False)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        metrics = tree_select_metrics()
        pad_v = float(metrics["panel_padding_v"])
        pad_h = float(metrics["panel_padding_h"])
        anchor_width = self._tree_select.width
        width = max(float(metrics["min_width"]), anchor_width)
        width = min(width, constraints.max_width)
        tree = self._tree_select._tree
        pref_h = tree.get_preferred_size()[1] if tree is not None else 0.0
        height = min(float(metrics["max_height"]), pref_h + 2 * pad_v)
        self.width, self.height = constraints.constrain(width, height)
        if tree is not None:
            inner_w = max(10.0, self.width - 2 * pad_h)
            inner_h = max(10.0, self.height - 2 * pad_v)
            tree.layout(BoxConstraints.tight(inner_w, inner_h))
            tree.set_bounds_internal(pad_h, pad_v, inner_w, inner_h)
        return (self.width, self.height)

    def _render_content(self, context: IGraphicsContext):
        t = theme_manager.current_theme
        tokens = resolve_component_tokens("TreeSelect")
        # 浮层抬升语义：secondary 成组软阴影 + 表面圆角 8（与 Picker/Menu/Select 统一，
        # 2026-12-01 视觉决策 ⑤/⑨）；描边不再承担抬升语义。
        from ..feedback._shadow import paint_shadow_group

        radius = float(t.border_radius_lg)
        paint_shadow_group(context, Rect(0, 0, self.width, self.height), radius)
        context.draw_rectangle(
            Rect(0, 0, self.width, self.height),
            fill_color=tokens["panel_bg"],
            border_width=0,
            radius=radius,
        )
        if self._tree_select._tree is not None:
            self._tree_select._tree.paint(context)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：pose 变换后的面板 + secondary 阴影外扩（AGENTS §18）。"""
        from ..feedback._shadow import shadow_group_bounds

        x, y, w, h = super().paint_bounds()
        sx, sy, sw, sh = shadow_group_bounds(float(self.width), float(self.height))
        left, top = min(x, sx), min(y, sy)
        right, bottom = max(x + w, sx + sw), max(y + h, sy + sh)
        return (left, top, right - left, bottom - top)


class TreeSelect(ThemeListenerMixin):
    """树选择。

    用法::

        TreeSelect(tree_data=[TreeNode(title="根", key="root", children=[...])])
        TreeSelect(multiple=True, max_tag_count=2, tree_data=..., value=["a", "b"])
    """

    def __init__(
        self,
        tree_data: Sequence[TreeNode] = (),
        value: Any = None,
        on_change: Optional[Callable[[Any, List[TreeNode]], None]] = None,
        multiple: bool = False,
        checkable: bool = False,
        default_expand_all: bool = False,
        default_expanded_keys: Optional[List[str]] = None,
        expanded_keys: Optional[List[str]] = None,
        on_expand: Optional[Callable[[List[str]], None]] = None,
        show_search: bool = False,
        load_data: Optional[Callable[[TreeNode], Any]] = None,
        allow_clear: bool = False,
        max_tag_count: Optional[int] = None,
        placeholder: str = "请选择",
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        status: Optional[Union[ValidateStatus, str]] = None,
        disabled: bool = False,
        open: Optional[bool] = None,
        on_open_change: Optional[Callable[[bool], None]] = None,
        placement: Union[OverlaySide, str] = OverlaySide.BOTTOM,
        empty: Optional[Component] = None,
        **kwargs,
    ):
        """初始化树选择。

        Args:
            tree_data: 根节点列表（``TreeNode``）
            value: 初始值（单选为节点 key；多选 / 复选为 key 列表）
            on_change: 值变化回调 ``(value, selected_nodes)``
            multiple: 是否多选
            checkable: 是否显示复选框（父子级联）
            default_expand_all: 初始是否展开全部
            default_expanded_keys: 初始展开 key 列表
            expanded_keys: 受控展开 key 列表（设置后由调用方维护）
            on_expand: 展开回调 ``(expanded_keys)``
            show_search: 是否显示搜索框
            load_data: 懒加载回调 ``fn(node) -> 子节点列表``
            allow_clear: 是否允许清空
            max_tag_count: 多选标签最大显示数（超出显示 +N）
            placeholder: 占位文本
            size: 尺寸档位（small / medium / large）
            status: 校验反馈状态（None 使用默认边框色）
            disabled: 是否禁用
            open: 受控展开状态（None 为内部状态）
            on_open_change: 展开状态变化回调 ``(open)``
            placement: 下拉面板方位
            empty: 空树占位视图（None 使用默认「暂无数据」空态）
            **kwargs: 基类 ``Component`` 参数（如 ``key``）
        """
        super().__init__(disabled=disabled, **kwargs)

        self._tree_data: List[TreeNode] = list(tree_data)
        self._value: Any = None
        self._on_change = on_change
        self._multiple = bool(multiple)
        self._checkable = bool(checkable)
        self._default_expand_all = bool(default_expand_all)
        self._default_expanded_keys = list(default_expanded_keys or [])
        self._expanded_setting: Optional[List[str]] = None
        self._on_expand = on_expand
        self._show_search = bool(show_search)
        self._load_data = load_data
        self._allow_clear = bool(allow_clear)
        if max_tag_count is not None and (
            isinstance(max_tag_count, bool) or not isinstance(max_tag_count, int) or max_tag_count < 1
        ):
            raise ValueError(f"TreeSelect.max_tag_count 必须是 >= 1 的整数或 None，收到 {max_tag_count!r}")
        self._max_tag_count = max_tag_count
        self._placeholder = str(placeholder)
        self._size: ComponentSize = self.convert_enum(size, ComponentSize)
        self._status: Optional[ValidateStatus] = (
            self.convert_enum(status, ValidateStatus) if status is not None else None
        )
        self._placement = OverlaySide.coerce(placement)
        self._open_setting: Optional[bool] = None
        self._controlled_open = open is not None
        self._is_open = False
        self._on_open_change = on_open_change
        self._hovered = False
        self._panel: Optional[_TreeSelectPanel] = None
        self._tree: Optional[Tree] = None
        # 空树占位视图（None 时 _rebuild_tree 用默认「暂无数据」空态，F-SEL-01）
        self._empty: Optional[Component] = empty
        self._escape_registered = False
        self._kb_index = 0

        self._value_text: Optional[Text] = None
        self._tag_widgets: List[SelectionChip] = []
        self._more_text: Optional[Text] = None
        self._hidden_tags = 0
        trigger_metrics = tree_select_metrics()
        trigger_tokens = resolve_component_tokens("TreeSelect")
        self._arrow_icon = Down(
            size=float(trigger_metrics["icon_size"]), color=trigger_tokens["arrow"]
        )
        self._clear_icon = Close(
            size=float(trigger_metrics["icon_size"]), color=trigger_tokens["clear_icon"]
        )
        self._clear_icon.visible = False
        self._clear_icon.on_click = self._handle_clear_click

        if expanded_keys is not None:
            self._expanded_setting = list(expanded_keys)
        self._value = self._normalize_value(value)
        self._rebuild_tree()
        self._sync_trigger()

        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_CLICK, self._handle_trigger_click, capture=True)
        self.on(EventType.KEY_DOWN, self._handle_key_down)
        # 焦点变化：只重绘焦点环（绘制期属性，不触发布局；P1-6）
        self.on(EventType.FOCUS_IN, self._on_focus_repaint)
        self.on(EventType.FOCUS_OUT, self._on_focus_repaint)
        if open is not None:
            self.open = open

    # ==================== 属性 ====================

    @property
    def disabled(self) -> bool:
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        normalized = bool(value)
        if self._disabled == normalized:
            return
        self._disabled = normalized
        # 构造期 super().__init__ 尚未建立子组件：构造末尾 _sync_trigger 兜底
        if getattr(self, "_tag_widgets", None) is not None:
            self._sync_trigger()
        self.request_repaint()

    @property
    def tree_data(self) -> List[TreeNode]:
        return list(self._tree_data)

    @tree_data.setter
    def tree_data(self, value: Sequence[TreeNode]):
        self._tree_data = list(value)
        self._rebuild_tree()
        self._sync_trigger()

    @property
    def empty(self) -> Optional[Component]:
        """空树占位视图（None 使用默认「暂无数据」空态）。"""
        return self._empty

    @empty.setter
    def empty(self, value: Optional[Component]):
        if self._empty is value:
            return
        self._empty = value
        self._rebuild_tree()

    @property
    def value(self) -> Any:
        return self._value

    @value.setter
    def value(self, new_value: Any):
        normalized = self._normalize_value(new_value)
        if self._value == normalized:
            return
        self._value = normalized
        self._sync_tree_value()
        self._sync_trigger()

    @property
    def on_change(self):
        return self._on_change

    @on_change.setter
    def on_change(self, value):
        self._on_change = value

    @property
    def multiple(self) -> bool:
        return self._multiple

    @multiple.setter
    def multiple(self, value: bool):
        value = bool(value)
        if self._multiple == value:
            return
        self._multiple = value
        self._value = [] if value and self._value is None else self._value
        self._rebuild_tree()
        self._sync_trigger()

    @property
    def checkable(self) -> bool:
        return self._checkable

    @checkable.setter
    def checkable(self, value: bool):
        value = bool(value)
        if self._checkable == value:
            return
        self._checkable = value
        self._rebuild_tree()
        self._sync_trigger()

    @property
    def default_expand_all(self) -> bool:
        return self._default_expand_all

    @default_expand_all.setter
    def default_expand_all(self, value: bool):
        self._default_expand_all = bool(value)
        self._rebuild_tree()

    @property
    def default_expanded_keys(self) -> List[str]:
        return list(self._default_expanded_keys)

    @default_expanded_keys.setter
    def default_expanded_keys(self, value: Optional[List[str]]):
        self._default_expanded_keys = list(value or [])
        self._rebuild_tree()

    @property
    def expanded_keys(self) -> Optional[List[str]]:
        return self._expanded_setting

    @expanded_keys.setter
    def expanded_keys(self, value: Optional[List[str]]):
        self._expanded_setting = list(value) if value is not None else None
        if self._tree is not None:
            target = value if value is not None else self._tree.expanded_keys
            self._tree.expanded_keys = list(target)

    @property
    def on_expand(self):
        return self._on_expand

    @on_expand.setter
    def on_expand(self, value):
        self._on_expand = value

    @property
    def show_search(self) -> bool:
        return self._show_search

    @show_search.setter
    def show_search(self, value: bool):
        self._show_search = bool(value)
        self._rebuild_tree()

    @property
    def load_data(self):
        return self._load_data

    @load_data.setter
    def load_data(self, value):
        self._load_data = value
        self._rebuild_tree()

    @property
    def allow_clear(self) -> bool:
        return self._allow_clear

    @allow_clear.setter
    def allow_clear(self, value: bool):
        self._allow_clear = bool(value)
        self._sync_clear_visibility()

    @property
    def max_tag_count(self) -> Optional[int]:
        return self._max_tag_count

    @max_tag_count.setter
    def max_tag_count(self, value: Optional[int]):
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int) or value < 1
        ):
            raise ValueError(f"TreeSelect.max_tag_count 必须是 >= 1 的整数或 None，收到 {value!r}")
        self._max_tag_count = value
        self._sync_trigger()

    @property
    def placeholder(self) -> str:
        return self._placeholder

    @placeholder.setter
    def placeholder(self, value: str):
        self._placeholder = str(value)
        self._sync_trigger()

    @property
    def size(self) -> ComponentSize:
        return self._size

    @size.setter
    def size(self, value: Union[ComponentSize, str]):
        converted = self.convert_enum(value, ComponentSize)
        if self._size == converted:
            return
        self._size = converted
        self._sync_trigger()
        self.request_layout()

    @property
    def status(self) -> Optional[ValidateStatus]:
        return self._status

    @status.setter
    def status(self, value: Optional[Union[ValidateStatus, str]]):
        converted = self.convert_enum(value, ValidateStatus) if value is not None else None
        if self._status == converted:
            return
        self._status = converted
        self.request_repaint()

    @property
    def placement(self) -> OverlaySide:
        return self._placement

    @placement.setter
    def placement(self, value: Union[OverlaySide, str]):
        converted = OverlaySide.coerce(value)
        if self._placement == converted:
            return
        self._placement = converted
        if self._panel is not None and self._is_open:
            self._panel.open_panel()

    @property
    def open(self) -> bool:
        return self._open_setting if self._open_setting is not None else self._is_open

    @open.setter
    def open(self, value: bool):
        if self._controlled_open:
            self._open_setting = bool(value)
        self._set_open(bool(value), notify=False)

    @property
    def on_open_change(self):
        return self._on_open_change

    @on_open_change.setter
    def on_open_change(self, value):
        self._on_open_change = value

    # ==================== 树构建 ====================

    def _normalize_value(self, value):
        if value is None:
            return [] if (self._multiple or self._checkable) else None
        if self._multiple or self._checkable:
            if not isinstance(value, (list, tuple)):
                raise ValueError("TreeSelect(multiple/checkable) 的 value 必须是列表")
            return list(value)
        return value

    def _initial_expanded(self) -> List[str]:
        if self._expanded_setting is not None:
            return list(self._expanded_setting)
        if self._default_expand_all:
            keys: List[str] = []

            def walk(nodes: List[TreeNode]):
                for node in nodes:
                    if node.children:
                        keys.append(node.key)
                        walk(node.children)

            walk(self._tree_data)
            return keys
        return list(self._default_expanded_keys)

    def _all_keys(self) -> set:
        keys = set()

        def walk(nodes: List[TreeNode]):
            for node in nodes:
                keys.add(node.key)
                if node.children:
                    walk(node.children)

        walk(self._tree_data)
        return keys

    def _rebuild_tree(self) -> None:
        old_tree = self._tree
        preserved: Optional[List[str]] = None
        if old_tree is not None:
            preserved = [k for k in old_tree.expanded_keys if k in self._all_keys()]
            parent = old_tree.parent
            if parent is not None:
                parent.remove_child(old_tree)
        expanded = preserved if preserved is not None else self._initial_expanded()
        expanded = [k for k in expanded if k in self._all_keys()]
        tree = Tree(
            tree_data=self._tree_data,
            # 空树（含搜索无匹配）显示空态；Tree 空态最矮 120，面板高度不再塌成 8px（F-SEL-01）
            empty=self._empty or create_empty_view(description="暂无数据"),
            multiple=self._multiple or self._checkable,
            checkable=self._checkable,
            expanded_keys=expanded,
            show_search=self._show_search,
            load_data=self._load_data,
            on_select=self._handle_tree_select,
            on_expand=self._handle_tree_expand,
            on_check=self._handle_tree_check,
            # antd TreeSelect：下拉内 tree node content wrapper flex:auto 铺满剩余行宽
            block_node=True,
        )
        self._tree = tree
        if self._panel is not None:
            self._panel.add_child(tree)
        self._sync_tree_value()
        if self._panel is not None and self._is_open:
            self.request_layout()

    def _sync_tree_value(self) -> None:
        tree = self._tree
        if tree is None:
            return
        known = self._all_keys()
        if self._checkable:
            # antd TreeSelect checkable：值映射到 checkedKeys，仅复选框表达勾选态，
            # 不额外写 selectedKeys（与 Tree 的 selected/checked 双状态语义一致）
            tree.checked_keys = [k for k in (self._value or []) if k in known]
        elif self._multiple:
            tree.selected_keys = [k for k in (self._value or []) if k in known]
        else:
            keys = [self._value] if self._value in known else []
            tree.selected_keys = keys

    def _node_map(self) -> Dict[str, TreeNode]:
        result: Dict[str, TreeNode] = {}

        def walk(nodes: List[TreeNode]):
            for node in nodes:
                result[node.key] = node
                if node.children:
                    walk(node.children)

        walk(self._tree_data)
        return result

    def _nodes_for(self, keys: Sequence[str]) -> List[TreeNode]:
        mapping = self._node_map()
        return [mapping[key] for key in keys if key in mapping]

    # ==================== Tree 回调 ====================

    def _handle_tree_select(self, keys: List[str], info: Dict[str, Any]):
        tree = self._tree
        if tree is None:
            return
        if self._checkable:
            node = info.get("node")
            if node is not None:
                tree._toggle_check(node, info.get("event"))
            return
        values: Any
        if self._multiple:
            values = list(keys)
        else:
            values = keys[0] if keys else None
        self._value = values
        self._sync_trigger()
        if self._on_change is not None:
            self._on_change(values, self._nodes_for(keys))
        if not self._multiple:
            self._request_open(False)

    def _handle_tree_check(self, keys: List[str], info: Dict[str, Any]):
        values = list(keys)
        self._value = values
        self._sync_trigger()
        if self._on_change is not None:
            self._on_change(values, self._nodes_for(values))

    def _handle_tree_expand(self, keys: List[str], info: Dict[str, Any]):
        proposed = list(keys)
        tree = self._tree
        if tree is not None and self._expanded_setting is not None:
            # 受控展开：父级未更新前吸附回受控值
            tree.expanded_keys = list(self._expanded_setting)
        if self._on_expand is not None:
            self._on_expand(proposed)

    # ==================== 开合 ====================

    def _request_open(self, value: bool):
        if self.disabled and value:
            return
        if self._open_setting is not None:
            if value != self._is_open and self._on_open_change is not None:
                self._on_open_change(value)
            return
        self._set_open(value, notify=True)

    def _set_open(self, value: bool, notify: bool = True):
        if self._is_open == value:
            return
        self._is_open = value
        if value:
            if self._panel is None:
                self._panel = _TreeSelectPanel(self)
            elif self._tree is not None and self._tree.parent is not self._panel:
                self._panel.add_child(self._tree)
            self._panel.overlay_placement = self._make_placement()
            self._panel.open_panel()
            self._panel.request_layout()
            self._kb_index = 0
            self._register_escape()
        else:
            if self._panel is not None:
                self._panel.close()
            self._unregister_escape()
        if notify and self._on_open_change is not None:
            self._on_open_change(value)
        self.request_repaint()

    def _make_placement(self):
        from ..overlay.placement import OverlayPlacement

        offset = (
            (0.0, 4.0)
            if self._placement in (OverlaySide.TOP, OverlaySide.BOTTOM)
            else (4.0, 0.0)
        )
        return OverlayPlacement(
            anchor=self,
            preferred_side=self._placement,
            offset=offset,
            margin=4.0,
            cross_axis_align="start",
        )

    def _register_escape(self):
        if self._escape_registered:
            return
        window = self.get_root_window()
        if window is None:
            return
        window.on(EventType.KEY_DOWN, self._handle_escape, capture=True)
        host = getattr(window, "overlay_host", None)
        if host is not None:
            host.on(EventType.KEY_DOWN, self._handle_escape)
        self._escape_registered = True

    def _unregister_escape(self):
        if not self._escape_registered:
            return
        window = self.get_root_window()
        if window is not None:
            window.off(EventType.KEY_DOWN, self._handle_escape, capture=True)
            host = getattr(window, "overlay_host", None)
            if host is not None:
                host.off(EventType.KEY_DOWN, self._handle_escape)
        self._escape_registered = False

    def _handle_escape(self, event):
        key = getattr(event, "key", None)
        if key is not None and key.key_name == "Escape" and self._is_open:
            self._request_open(False)
            event.stop_propagation()

    # ==================== 触发区事件 ====================

    def _is_from_panel(self, event) -> bool:
        node = getattr(event, "target", None)
        while node is not None:
            if node is self._panel or (self._tree is not None and node is self._tree):
                return True
            node = getattr(node, "parent", None) or getattr(node, "_logical_parent", None)
        return False

    def _handle_mouse_enter(self, event):
        self._hovered = True
        self._sync_clear_visibility()
        if not self.disabled:
            self.set_cursor(CursorType.HAND)
        self.request_repaint()

    def _handle_mouse_leave(self, event):
        self._hovered = False
        self._sync_clear_visibility()
        self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    def _handle_trigger_click(self, event):
        if self.disabled or self._is_from_panel(event):
            return
        node = getattr(event, "target", None)
        while node is not None and node is not self:
            if node is self._clear_icon:
                return
            node = getattr(node, "parent", None)
        self.request_focus()
        self._request_open(not self._is_open)

    def _handle_clear_click(self, event=None):
        if self._checkable or self._multiple:
            if not self._value:
                return
            self._value = []
        else:
            if self._value is None:
                return
            self._value = None
        self._sync_tree_value()
        self._sync_trigger()
        if self._on_change is not None:
            self._on_change(None, [])

    def _sync_clear_visibility(self):
        has_value = bool(self._value) if (self._multiple or self._checkable) else self._value is not None
        self._clear_icon.visible = bool(self._allow_clear and self._hovered and has_value and not self.disabled)
        self.request_layout()

    # ==================== 键盘 ====================

    def _visible_nodes(self) -> List[Tuple[TreeNode, int]]:
        if self._tree is None:
            return []
        return self._tree._visible_nodes()

    def _highlight_index(self, index: int) -> None:
        tree = self._tree
        visible = self._visible_nodes()
        if tree is None or not visible:
            return
        index = max(0, min(index, len(visible) - 1))
        self._kb_index = index
        tree._hovered_node = visible[index][0]
        self._scroll_index_into_view(tree, index)
        tree.request_repaint()

    def _scroll_index_into_view(self, tree: Tree, index: int) -> None:
        """键盘高亮行滚入可视区（搜索栏下方区域），避免高亮停在视口外。"""
        row_h = float(tree.effective_row_height)
        search_h = float(getattr(tree, "_search_height", 0.0))
        viewport_h = max(0.0, float(tree.height) - search_h)
        if viewport_h <= 0:
            return
        top = search_h + index * row_h
        bottom = top + row_h
        offset = float(tree.scroll_offset)
        if top < search_h + offset:
            offset = top - search_h
        elif bottom > search_h + offset + viewport_h:
            offset = bottom - search_h - viewport_h
        new_offset = max(0.0, min(offset, float(tree.max_scroll)))
        if new_offset != tree.scroll_offset:
            tree.scroll_offset = new_offset
            tree.request_layout()

    def _choose_node(self, node: TreeNode) -> None:
        tree = self._tree
        if tree is None or node.disabled:
            return
        if self._checkable:
            tree._toggle_check(node, None)
            return
        if self._multiple:
            keys = list(tree.selected_keys)
            if node.key in keys:
                keys = [k for k in keys if k != node.key]
            else:
                keys = keys + [node.key]
            tree.selected_keys = keys
            self._value = keys
            self._sync_trigger()
            if self._on_change is not None:
                self._on_change(keys, self._nodes_for(keys))
            return
        tree.selected_keys = [node.key]
        self._value = node.key
        self._sync_trigger()
        if self._on_change is not None:
            self._on_change(node.key, [node])
        self._request_open(False)

    def _toggle_expand(self, node: TreeNode) -> None:
        tree = self._tree
        if tree is None:
            return
        if node.children is None and self._load_data is not None:
            tree._start_load(node)
            return
        if not node.children:
            return
        keys = list(tree.expanded_keys)
        if node.key in keys:
            keys = [k for k in keys if k != node.key]
        else:
            keys = keys + [node.key]
        proposed = keys
        if self._expanded_setting is not None:
            tree.expanded_keys = list(self._expanded_setting)
        else:
            tree.expanded_keys = keys
        if self._on_expand is not None:
            self._on_expand(proposed)

    def _handle_key_down(self, event):
        if event.target is not self and not self._is_open:
            return
        key = getattr(event, "key", None)
        if key is None:
            return
        name = key.key_name
        if self._is_from_panel(event) and event.target is not self:
            if name == "Escape":
                self._request_open(False)
                event.stop_propagation()
            return
        if not self._is_open:
            if name in ("Enter", "Space", "ArrowDown"):
                self._request_open(True)
                event.stop_propagation()
            return
        tree = self._tree
        visible = self._visible_nodes()
        if tree is None:
            return
        if name == "Escape":
            self._request_open(False)
        elif name == "ArrowDown":
            self._highlight_index(self._kb_index + 1)
        elif name == "ArrowUp":
            self._highlight_index(self._kb_index - 1)
        elif name in ("ArrowRight", "ArrowLeft") and 0 <= self._kb_index < len(visible):
            node = visible[self._kb_index][0]
            if name == "ArrowRight":
                self._toggle_expand(node)
            else:
                keys = [k for k in tree.expanded_keys if k != node.key]
                tree.expanded_keys = keys
        elif name in ("Enter", "Space") and 0 <= self._kb_index < len(visible):
            node = visible[self._kb_index][0]
            if name == "Space" and self._checkable:
                if not node.disabled:
                    tree._toggle_check(node, None)
            else:
                self._choose_node(node)
        else:
            return
        event.stop_propagation()

    # ==================== 触发区渲染 ====================

    def _node_title(self, key: Any) -> str:
        node = self._node_map().get(key)
        return node.title if node is not None else str(key)

    def _display_text(self) -> str:
        if self._multiple or self._checkable:
            return ""
        if self._value is None:
            return ""
        return self._node_title(self._value)

    def _sync_trigger(self) -> None:
        for widget in self._tag_widgets:
            if widget.parent is self:
                self.remove_child(widget)
        self._tag_widgets = []
        if self._value_text is not None and self._value_text.parent is self:
            self.remove_child(self._value_text)
        self._value_text = None
        if self._more_text is not None and self._more_text.parent is self:
            self.remove_child(self._more_text)
        self._more_text = None
        self._hidden_tags = 0

        tokens = resolve_component_tokens("TreeSelect")
        from .._metrics import control_metrics

        metrics = control_metrics(self._size, component="TreeSelect")
        if (self._multiple or self._checkable) and self._value:
            keys = list(self._value)
            for index, key in enumerate(keys):
                if self._max_tag_count is not None and index >= self._max_tag_count:
                    self._hidden_tags = len(keys) - self._max_tag_count
                    break
                tag = SelectionChip(text=self._node_title(key))
                self._tag_widgets.append(tag)
                self.add_child(tag)
            # +N 占位始终创建（空文本隐藏）：窄宽度下由 layout 计算实际隐藏项，
            # 仅按 max_tag_count 创建会让「放不下的标签」永远没有 +N 提示。
            self._more_text = Text(
                text="", font_size=metrics["font_size"], color=tokens["more_text"]
            )
            self._more_text.visible = bool(self._hidden_tags)
            if self._hidden_tags:
                self._more_text.text = f"+{self._hidden_tags}"
            self.add_child(self._more_text)
        else:
            display = self._display_text()
            self._value_text = Text(
                text=display or self._placeholder,
                font_size=metrics["font_size"],
                color=(tokens["text"] if not self.disabled else tokens["disabled_text"])
                if display
                else tokens["placeholder"],
                ellipsis=True,
                selectable=False,
            )
            self.add_child(self._value_text)

        if self._arrow_icon.parent is not self:
            self.add_child(self._arrow_icon)
        if self._clear_icon.parent is not self:
            self.add_child(self._clear_icon)
        self._arrow_icon.size = float(tree_select_metrics()["icon_size"])
        self._clear_icon.size = float(tree_select_metrics()["icon_size"])
        self._arrow_icon.color = tokens["arrow"]
        self._clear_icon.color = tokens["clear_icon"]
        self._sync_clear_visibility()
        self.request_layout()

    def _effective_border_color(self):
        t = theme_manager.current_theme
        tokens = resolve_component_tokens("TreeSelect")
        if self.disabled:
            return tokens["disabled_border"]
        if self._status == ValidateStatus.ERROR:
            return t.error
        if self._status == ValidateStatus.WARNING:
            return t.warning
        if self._is_open:
            return tokens["selector_border_active"]
        if self._hovered:
            return tokens["selector_border_hover"]
        return tokens["selector_border"]

    def get_preferred_size(self) -> Tuple[float, float]:
        from .._metrics import control_metrics

        trigger_metrics = tree_select_metrics()
        return (
            float(trigger_metrics["trigger_width"]),
            float(control_metrics(self._size, component="TreeSelect")["height"]),
        )

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        from .._metrics import control_metrics

        metrics = control_metrics(self._size, component="TreeSelect")
        trigger_metrics = tree_select_metrics()
        icon_size = float(trigger_metrics["icon_size"])
        icon_gap = float(trigger_metrics["icon_gap"])
        tag_gap = float(trigger_metrics["tag_gap"])
        height = float(metrics["height"])
        pad_x = float(metrics["padding_x"])
        finite = constraints.max_width != float("inf") and constraints.max_width > 0
        width = float(constraints.max_width) if finite else float(trigger_metrics["trigger_width"])

        arrow_w = icon_size
        self._arrow_icon.layout(BoxConstraints(0, arrow_w, 0, arrow_w))
        arrow_x = width - pad_x - arrow_w
        self._arrow_icon.set_bounds_internal(
            arrow_x, (height - self._arrow_icon.height) / 2, arrow_w, arrow_w
        )
        right = arrow_x - icon_gap

        if self._clear_icon.visible:
            clear_w = icon_size
            self._clear_icon.layout(BoxConstraints(0, clear_w, 0, clear_w))
            self._clear_icon.set_bounds_internal(
                right - clear_w, (height - self._clear_icon.height) / 2, clear_w, clear_w
            )
            right -= clear_w + icon_gap
        else:
            self._clear_icon.set_bounds_internal(0, 0, 0, 0)

        content_w = max(1.0, right - pad_x)
        if self._tag_widgets:
            # 先测量全部标签，再按「实际放得下」的数量计算 +N 与隐藏项，
            # 避免只按 max_tag_count 统计导致 +N 与实际绘制不一致。
            sizes: List[Tuple[SelectionChip, float, float]] = []
            for tag in self._tag_widgets:
                tw, th = tag.layout(BoxConstraints(0, content_w, 0, float("inf")))
                sizes.append((tag, tw, th))
            hidden = self._hidden_tags
            placed = 0
            for _ in range(2):
                more_w = 0.0
                if self._more_text is not None:
                    text = f"+{hidden}" if hidden else ""
                    if self._more_text.text != text:
                        self._more_text.text = text
                    self._more_text.layout(BoxConstraints(0, content_w, 0, float("inf")))
                    more_w = self._more_text.width + tag_gap
                placed = 0
                x = pad_x
                for _tag, tw, _th in sizes:
                    if x + tw + more_w > pad_x + content_w:
                        break
                    placed += 1
                    x += tw + tag_gap
                new_hidden = self._hidden_tags + (len(sizes) - placed)
                if new_hidden == hidden:
                    break
                hidden = new_hidden
            self._hidden_tags = hidden

            x = pad_x
            for index, (tag, tw, th) in enumerate(sizes):
                if index < placed:
                    tag.visible = True
                    tag.set_bounds_internal(x, (height - th) / 2, tw, th)
                    x += tw + tag_gap
                else:
                    tag.visible = False
                    tag.set_bounds_internal(0, 0, 0, 0)
            if self._more_text is not None:
                self._more_text.visible = bool(hidden)
                if hidden:
                    more_w = self._more_text.width
                    more_x = min(x, max(pad_x, pad_x + content_w - more_w))
                    self._more_text.set_bounds_internal(
                        more_x,
                        (height - self._more_text.height) / 2,
                        more_w,
                        self._more_text.height,
                    )
                else:
                    self._more_text.set_bounds_internal(0, 0, 0, 0)
        elif self._value_text is not None:
            tw, th = self._value_text.layout(BoxConstraints(0, content_w, 0, float("inf")))
            self._value_text.set_bounds_internal(pad_x, (height - th) / 2, min(tw, content_w), th)

        self.width, self.height = constraints.constrain(width, height)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        t = theme_manager.current_theme
        tokens = resolve_component_tokens("TreeSelect")
        bg = tokens["disabled_bg"] if self.disabled else tokens["selector_bg"]
        context.draw_rectangle(
            Rect(0, 0, self.width, self.height),
            fill_color=bg,
            border_color=self._effective_border_color(),
            border_width=theme_manager.current_theme.line_width,
            radius=t.border_radius,
        )
        if self._value_text is not None:
            self._value_text.paint(context)
        for tag in self._tag_widgets:
            tag.paint(context)
        if self._more_text is not None:
            self._more_text.paint(context)
        self._arrow_icon.paint(context)
        if self._clear_icon.visible:
            self._clear_icon.paint(context)
        # focus-visible：统一焦点环（1px 语义色边框 + 2px 10% 外环，绘制期属性）。
        # 最后绘制，不改变子内容布局；颜色保留 error / warning 语义（P1-6）。
        if self._focus_visible():
            t = theme_manager.current_theme
            paint_focus_ring(
                context,
                Rect(0, 0, self.width, self.height),
                radius=t.border_radius,
                color=self._focus_ring_color(),
                border_width=t.line_width,
            )

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环在布局矩形外绘制，保守外扩（视觉外扩不扩大命中，AGENTS §18）。"""
        return focus_ring_bounds(self.width, self.height)

    def _clear_hit_rect(self) -> Tuple[float, float, float, float]:
        """清空件命中矩形：视觉 12 以中心为基准外扩到 ≥24×24（视觉 / 布局不变）。

        调用方先判 ``_clear_icon.visible``（隐藏时 bounds 为 0×0，外扩矩形无意义）。
        """
        icon = self._clear_icon
        return expand_hit_rect(icon.offset_x, icon.offset_y, icon.width, icon.height)

    def find_component_at(self, x: float, y: float):
        if self.disabled:
            return None
        # 清空件热区 ≥24×24（AGENTS §18）：视觉矩形保持不变，命中矩形外扩；
        # 先于子组件默认命中判定，命中后事件仍派发给清空图标（复用既有清空回调链）。
        icon = self._clear_icon
        if (
            icon.visible
            and icon.width > 0
            and icon.height > 0
            and self.contains_point(x, y)
            and contains_hit(self._clear_hit_rect(), x, y)
        ):
            return icon
        return super().find_component_at(x, y)

    # ==================== 焦点（FocusManager / focus-visible） ====================

    def _on_focus_repaint(self, event) -> None:
        """焦点变化：只重绘（焦点环是绘制期属性，不触发布局）。"""
        self.request_repaint()

    def _focus_visible(self) -> bool:
        """聚焦且 focus-visible 时返回 True；无 FocusManager 时安全返回 False。"""
        window = self.get_root_window()
        manager = getattr(window, "focus_manager", None) if window is not None else None
        if manager is None:
            return False
        return bool(manager.has_focus(self) and manager.is_focus_visible())

    def _focus_ring_color(self) -> Color:
        """焦点环颜色：error / warning 保留语义色，其余用组件选中边框 token。"""
        t = theme_manager.current_theme
        if self._status == ValidateStatus.ERROR:
            return t.error
        if self._status == ValidateStatus.WARNING:
            return t.warning
        return cast(Color, resolve_component_tokens("TreeSelect")["selector_border_active"])

    # ==================== 主题 / 生命周期 ====================

    def _on_theme_changed(self, theme_name: str) -> None:
        self._sync_trigger()
        self.request_layout()
        self.request_repaint()

    def on_mount(self):
        super().on_mount()
        window = self.get_root_window()
        if window is not None:
            window.focus_manager.register(self)
        if self._is_open and self._panel is not None:
            self._panel.open_panel()
            self._register_escape()

    def on_unmount(self):
        self._unregister_escape()
        window = self.get_root_window()
        if window is not None:
            window.focus_manager.unregister(self)
        if self._panel is not None:
            if window is not None:
                window.overlay_host.dispose(self._panel)
            self._panel = None
        super().on_unmount()


__all__ = ["TreeSelect"]
