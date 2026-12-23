"""
Tree 树形控件组件
用于展示层级结构数据
"""

import asyncio
import inspect
from typing import TYPE_CHECKING, Any, Callable, List, Optional, Tuple, Union

from ...core import Font, Rect
from ...core.background import run_in_background
from ...core.events import EventType
from ...core.logger import logger
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._focus_ring import FOCUS_RING_SPREAD, FocusableMixin, focus_ring_bounds
from .._glyph_cache import paint_glyph_cached
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import resolve_component_tokens, tree_metrics
from .._selection_controls import paint_checkbox
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ScrollbarMode
from .icons import Down, Right

if TYPE_CHECKING:  # pragma: no cover
    from ..layouts.scrollbar import Scrollbar

class TreeNode:
    """树节点（``key`` 为显式稳定身份；展开/选中状态由 Tree 持有）。"""

    def __init__(self, title: str, key: str, children: Optional[List["TreeNode"]] = None, disabled: bool = False):
        self.title = title
        self.key = key
        self.children = children
        self.disabled = disabled


class Tree(FocusableMixin, Component):
    """树形控件组件

    特性：
    - 支持展开/折叠
    - 支持节点选中
    - 支持缩进层级
    - 支持禁用节点
    - 支持点击事件
    - 支持滚动条
    - 键盘可达（FocusManager 注册；方向键移动 / 展开收起 / Enter-Space 选中，
      聚焦行绘制统一焦点环）
    """

    # 展开/选中状态由 Tree 持有
    _selected_keys: List[str]
    _expanded_keys: List[str]
    _search_value: str
    _multiple: bool
    _block_node: bool
    scrollbar: Optional["Scrollbar"]
    scroll_offset: float
    #: 键盘焦点所在节点 key（roving focus；-1 语义由 None 表示未同步）
    _focus_key: Optional[str]

    @property
    def tree_data(self) -> List[TreeNode]:
        return self._nodes

    @tree_data.setter
    def tree_data(self, value: List[TreeNode]):
        roots = value or []
        seen = set()

        def validate(nodes: List[TreeNode]):
            for node in nodes:
                if not node.key:
                    raise ValueError("TreeNode 必须提供非空 key")
                if node.key in seen:
                    raise ValueError(f"TreeNode key 重复: {node.key!r}")
                seen.add(node.key)
                if node.children:
                    validate(node.children)

        validate(roots)
        self._nodes = roots
        kept = [k for k in self._selected_keys if k in seen]
        self._selected_keys = kept if self._multiple else kept[:1]
        self._expanded_keys = [k for k in self._expanded_keys if k in seen]
        self.scroll_offset = 0
        self.request_layout()

    @property
    def multiple(self) -> bool:
        """多选模式：``selected_keys`` 允许任意长度，点击节点切换选中。"""
        return self._multiple

    @multiple.setter
    def multiple(self, value: bool):
        value = bool(value)
        if self._multiple == value:
            return
        self._multiple = value
        if not value and len(self._selected_keys) > 1:
            self._selected_keys = self._selected_keys[:1]
        self.request_repaint()

    @property
    def block_node(self) -> bool:
        """节点内容包装是否铺满剩余行宽（antd ``blockNode``，TreeSelect 面板使用）。"""
        return self._block_node

    @block_node.setter
    def block_node(self, value: bool):
        value = bool(value)
        if self._block_node == value:
            return
        self._block_node = value
        self.request_repaint()

    @property
    def selected_keys(self) -> List[str]:
        """选中 key（单选模式最多 1 项；``multiple=True`` 时允许多项）。"""
        return list(self._selected_keys)

    @selected_keys.setter
    def selected_keys(self, value: Optional[List[str]]):
        keys = list(dict.fromkeys(value or []))
        if len(keys) > 1 and not self._multiple:
            raise ValueError("Tree.selected_keys 最多只能包含 1 个 key（multiple=True 除外）")
        known = {node.key for node, _ in self._all_nodes()}
        unknown = [k for k in keys if k not in known]
        if unknown:
            raise ValueError(f"Tree.selected_keys 包含未知 key: {unknown}")
        self._selected_keys = keys
        self.request_repaint()

    @property
    def expanded_keys(self) -> List[str]:
        """展开 key 列表（可多项）。"""
        return list(self._expanded_keys)

    @expanded_keys.setter
    def expanded_keys(self, value: Optional[List[str]]):
        keys = list(dict.fromkeys(value or []))
        known = {node.key for node, _ in self._all_nodes()}
        unknown = [k for k in keys if k not in known]
        if unknown:
            raise ValueError(f"Tree.expanded_keys 包含未知 key: {unknown}")
        self._expanded_keys = keys
        self.request_layout()

    @property
    def checked_keys(self) -> List[str]:
        """勾选 key 列表（父子联动写入；父节点全选时包含父 key）。"""
        return list(self._checked_keys)

    @checked_keys.setter
    def checked_keys(self, value: Optional[List[str]]):
        keys = list(dict.fromkeys(value or []))
        known = {node.key for node, _ in self._all_nodes()}
        unknown = [k for k in keys if k not in known]
        if unknown:
            raise ValueError(f"Tree.checked_keys 包含未知 key: {unknown}")
        # 父 key 视为整棵子树勾选
        expanded: List[str] = list(keys)
        key_set = set(keys)
        for node, _depth in self._all_nodes():
            if node.key in key_set and node.children:
                expanded.extend(entry.key for entry in self._descendants(node) if entry.key not in key_set)
        self._checked_keys = list(dict.fromkeys(expanded))
        self.request_repaint()

    @property
    def search_value(self) -> str:
        return self._search_value

    @search_value.setter
    def search_value(self, value: str):
        value = str(value or "")
        if self._search_value == value:
            return
        self._search_value = value
        self.scroll_offset = 0
        if self._search_input is not None:
            setattr(self._search_input, "value", value)
        self.request_layout()
        self.request_repaint()

    @property
    def on_check(self) -> Optional[Callable]:
        return self._on_check

    @on_check.setter
    def on_check(self, value: Optional[Callable]):
        self._on_check = value

    def _all_nodes(self, nodes: Optional[List[TreeNode]] = None, depth: int = 0) -> List[Tuple[TreeNode, int]]:
        result = []
        for node in nodes or self._nodes:
            result.append((node, depth))
            if node.children:
                result.extend(self._all_nodes(node.children, depth + 1))
        return result

    @property
    def on_select(self) -> Optional[Callable]:
        """选中变化回调 ``(keys, info)``（仅用户操作触发；可运行时替换/置 None）。"""
        return self._on_select

    @on_select.setter
    def on_select(self, value: Optional[Callable]):
        self._on_select = value

    @property
    def on_expand(self) -> Optional[Callable]:
        """展开变化回调 ``(keys, info)``（仅用户操作触发；可运行时替换/置 None）。"""
        return self._on_expand

    @on_expand.setter
    def on_expand(self, value: Optional[Callable]):
        self._on_expand = value

    # ── 声明式属性（reactive_attr）──
    indent: Optional[float] = reactive_attr(default=None, invalidates="layout")

    @property
    def effective_indent(self) -> float:
        """最终生效的缩进（用户值优先于 metrics 默认值）。"""
        if self.indent is not None:
            return self.indent
        return tree_metrics()["indent"]

    @property
    def effective_row_height(self) -> float:
        """最终生效的行高（读 Tree 组件 token ``row_height``，切主题自动更新）。"""
        return float(resolve_component_tokens("Tree")["row_height"])

    @property
    def scrollbar_mode(self) -> ScrollbarMode:
        return self._scrollbar_mode

    @scrollbar_mode.setter
    def scrollbar_mode(self, value: Union[ScrollbarMode, str]):
        self._scrollbar_mode = self.convert_enum(value, ScrollbarMode)
        if self.scrollbar:
            self.scrollbar.mode = self._scrollbar_mode

    def __init__(
        self,
        tree_data: Optional[List[TreeNode]] = None,
        selected_keys: Optional[List[str]] = None,
        expanded_keys: Optional[List[str]] = None,
        indent: Optional[float] = None,
        on_select: Optional[Callable] = None,
        on_expand: Optional[Callable] = None,
        scrollbar_mode: Union[ScrollbarMode, str] = ScrollbarMode.THUMB_ONLY,
        empty: Optional[Component] = None,
        checkable: bool = False,
        checked_keys: Optional[List[str]] = None,
        on_check: Optional[Callable] = None,
        show_search: bool = False,
        search_value: str = "",
        load_data: Optional[Callable[[TreeNode], Any]] = None,
        multiple: bool = False,
        block_node: bool = False,
        **kwargs,
    ):
        """初始化树组件。

        Args:
            tree_data: 根节点列表（``TreeNode``）
            selected_keys: 初始选中 key 列表
            expanded_keys: 初始展开 key 列表
            indent: 每级缩进（None 使用 ``tree_metrics`` 默认值）
            on_select: 选中回调 ``(selected_keys, info)``
            on_expand: 展开回调 ``(expanded_keys, info)``
            scrollbar_mode: 滚动条模式
            empty: 空数据占位组件
            checkable: 是否显示复选框
            checked_keys: 初始勾选 key 列表（父子联动）
            on_check: 勾选回调 ``(checked_keys, info)``
            show_search: 是否显示搜索框
            search_value: 初始搜索文本
            load_data: 懒加载回调 ``fn(node) -> 子节点列表``
            multiple: 是否多选
            block_node: 节点高亮背景是否铺满剩余行宽（antd ``blockNode``；TreeSelect 面板为 True）
            **kwargs: 基类 ``Component`` 参数（如 ``key`` / ``id``）
        """
        super().__init__(**kwargs)

        # multiple 需在 tree_data/selected_keys setter 之前就绪
        self._multiple = bool(multiple)
        self._block_node = bool(block_node)

        # scrollbar_mode setter 访问 self.scrollbar，setter 调用前初始化
        self.scrollbar = None

        # 纯内部状态（无 property）
        self._selected_keys = []
        self._expanded_keys = []
        self._hovered_node: Optional[TreeNode] = None
        # 键盘焦点节点 key（roving focus；首次聚焦时对齐选中 / 首个可用节点）
        self._focus_key: Optional[str] = None
        self.scroll_offset = 0
        self.max_scroll: float = 0
        self._content_size: float = 0
        self._on_select = on_select
        self._on_expand = on_expand
        self._empty = empty
        self._checkable = bool(checkable)
        self._checked_keys = []
        self._on_check = on_check
        self._search_value = ""
        self._show_search = bool(show_search)
        self._search_input: Optional[Component] = None
        self._loading_keys: set = set()
        self._load_data = load_data
        self._search_height = 0.0

        # property 参数走 setter
        self.tree_data = tree_data or []
        self.selected_keys = selected_keys or []
        self.expanded_keys = expanded_keys or []
        self.indent = indent
        self.scrollbar_mode = self.convert_enum(scrollbar_mode, ScrollbarMode)

        if self._scrollbar_mode != ScrollbarMode.NEVER:
            from ..layouts.scrollbar import Scrollbar

            self.scrollbar = Scrollbar(
                orientation="vertical", mode=self._scrollbar_mode, on_scroll=self._on_scrollbar_scroll
            )
            self.add_child(self.scrollbar)

        if empty is not None:
            empty.visible = False
            self.add_child(empty)

        if self._show_search:
            self._ensure_search_input()
        self.checked_keys = checked_keys or []
        self.search_value = search_value

        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.MOUSE_WHEEL, self._handle_mouse_wheel_event)

        # 焦点：注册 FocusManager + 焦点环（FocusableMixin）；方向键移动 / 展开收起，
        # Enter / Space 选中（F-DB-02：Tree 此前键盘不可达）。
        self._init_focusable()
        self.on(EventType.KEY_DOWN, self._handle_key_down)
        self.on(EventType.FOCUS_IN, self._on_focus_in)
        self.on(EventType.FOCUS_OUT, self._on_focus_out)

    # ==================== 焦点 / 键盘 ====================

    def _focus_candidates(self) -> List[Tuple[TreeNode, int]]:
        """可键盘聚焦的可见节点（排除禁用项）。"""
        return [(node, depth) for node, depth in self._visible_nodes() if not node.disabled]

    def _focus_node(self) -> Optional[TreeNode]:
        """当前键盘焦点节点（不在可见集合中则返回 None）。"""
        if self._focus_key is None:
            return None
        for node, _depth in self._visible_nodes():
            if node.key == self._focus_key:
                return node
        return None

    def _sync_focus_key(self) -> None:
        """对齐焦点节点：无效时优先选中项，其次首个可用可见节点。"""
        candidates = self._focus_candidates()
        if not candidates:
            self._focus_key = None
            return
        keys = [node.key for node, _depth in candidates]
        if self._focus_key in keys:
            return
        for key in self._selected_keys:
            if key in keys:
                self._focus_key = key
                return
        self._focus_key = keys[0]

    def _on_focus_in(self, event=None) -> None:
        self._sync_focus_key()
        self.request_repaint()

    def _on_focus_out(self, event=None) -> None:
        self.request_repaint()

    def _focus_visible_index(self) -> int:
        """焦点节点在全部可见行中的索引（含禁用行；-1 表示不可见）。"""
        if self._focus_key is None:
            return -1
        for index, (node, _depth) in enumerate(self._visible_nodes()):
            if node.key == self._focus_key:
                return index
        return -1

    def _scroll_focus_into_view(self) -> None:
        """把焦点行滚动进视口（只改滚动偏移，不触发整窗布局语义之外的逻辑）。"""
        index = self._focus_visible_index()
        if index < 0:
            return
        row_h = self.effective_row_height
        viewport = max(0.0, self.height - self._search_bar_height())
        row_top = index * row_h
        new_offset = self.scroll_offset
        if row_top < self.scroll_offset:
            new_offset = row_top
        elif row_top + row_h > self.scroll_offset + viewport:
            new_offset = row_top + row_h - viewport
        new_offset = max(0.0, min(new_offset, self.max_scroll))
        if new_offset != self.scroll_offset:
            self.scroll_offset = new_offset
            self.request_layout()
            self.request_repaint()

    def _move_focus(self, step: int) -> bool:
        """在可见节点间循环移动焦点（跳过禁用项）。"""
        candidates = self._focus_candidates()
        if not candidates:
            return False
        keys = [node.key for node, _depth in candidates]
        if self._focus_key in keys:
            position = keys.index(self._focus_key)
            self._focus_key = keys[(position + step) % len(keys)]
        else:
            self._focus_key = keys[0] if step > 0 else keys[-1]
        self._scroll_focus_into_view()
        self.request_repaint()
        return True

    def _parent_of(self, target: TreeNode) -> Optional[TreeNode]:
        """查找父节点（根节点的父为 None）。"""
        def walk(nodes: List[TreeNode]) -> Optional[TreeNode]:
            for node in nodes:
                if node is target:
                    return None
                if node.children:
                    if target in node.children:
                        return node
                    found = walk(node.children)
                    if found is not None:
                        return found
            return None

        return walk(self._nodes)

    def _toggle_expand_key(self, node: TreeNode, event=None) -> None:
        """展开 / 收起节点并触发 on_expand（鼠标与键盘共用）。"""
        expanded = node.key not in self._expanded_keys
        if expanded:
            self._expanded_keys = self._expanded_keys + [node.key]
        else:
            self._expanded_keys = [key for key in self._expanded_keys if key != node.key]
        if self._on_expand is not None:
            self._on_expand(
                list(self._expanded_keys),
                {"node": node, "expanded": expanded, "event": event},
            )
        self.request_layout()
        self.request_repaint()

    def _expand_focused(self) -> None:
        """→：展开子节点 / 展开后聚焦首个子节点；懒加载节点触发加载。"""
        node = self._focus_node()
        if node is None:
            return
        if node.children is None and self._load_data is not None:
            self._start_load(node)
            return
        if not node.children:
            return
        if node.key in self._expanded_keys:
            first_child = node.children[0]
            if not first_child.disabled:
                self._focus_key = first_child.key
                self._scroll_focus_into_view()
                self.request_repaint()
            return
        self._toggle_expand_key(node, event=None)

    def _collapse_focused(self) -> None:
        """←：收起已展开节点；未展开时聚焦父节点。"""
        node = self._focus_node()
        if node is None:
            return
        if node.key in self._expanded_keys and node.children:
            self._toggle_expand_key(node, event=None)
            return
        parent = self._parent_of(node)
        if parent is not None and not parent.disabled:
            self._focus_key = parent.key
            self._scroll_focus_into_view()
            self.request_repaint()

    def _select_focused(self, event=None) -> None:
        """Enter / Space：按鼠标点击语义选中焦点节点（多选切换 / 单选替换）。"""
        node = self._focus_node()
        if node is None or node.disabled:
            return
        if self._multiple:
            if node.key in self._selected_keys:
                self._selected_keys = [key for key in self._selected_keys if key != node.key]
                selected = False
            else:
                self._selected_keys = self._selected_keys + [node.key]
                selected = True
        else:
            self._selected_keys = [node.key]
            selected = True
        if self._on_select is not None:
            self._on_select(
                list(self._selected_keys),
                {"node": node, "selected": selected, "event": event},
            )
        self.request_repaint()

    def _handle_key_down(self, event) -> None:
        """键盘导航：↑↓ 移动、←→ 展开/收起、Enter/Space 选中（F-DB-02）。"""
        if event.target is not self or self.disabled or not self.is_focused():
            return
        key = getattr(event, "key", None)
        if key is None:
            return
        name = key.key_name
        handled = True
        if name == "ArrowDown":
            self._move_focus(1)
        elif name == "ArrowUp":
            self._move_focus(-1)
        elif name == "ArrowRight":
            self._expand_focused()
        elif name == "ArrowLeft":
            self._collapse_focused()
        elif name in ("Enter", "Space"):
            self._select_focused(event=None)
        elif name == "Home":
            candidates = self._focus_candidates()
            if candidates:
                self._focus_key = candidates[0][0].key
                self._scroll_focus_into_view()
                self.request_repaint()
        elif name == "End":
            candidates = self._focus_candidates()
            if candidates:
                self._focus_key = candidates[-1][0].key
                self._scroll_focus_into_view()
                self.request_repaint()
        else:
            handled = False
        if handled:
            event.stop_propagation()

    def _row_visual_rect(self, index: int) -> Optional[Tuple[float, float, float, float]]:
        """可见行索引 → 行视觉矩形（局部坐标，含搜索栏 / 滚动偏移）。"""
        if not (0 <= index < len(self._visible_nodes())):
            return None
        row_h = self.effective_row_height
        row_y = self._search_bar_height() + index * row_h - self.scroll_offset
        return (0.0, row_y, self.width, row_h)

    def _arrow_visual_rect(self, depth: int, row_y: float) -> Tuple[float, float, float, float]:
        """展开箭头字形矩形（在 switcher 槽位内居中；render 与命中同源，AGENTS §18）。"""
        indent_x = depth * self.effective_indent
        arrow_size = float(tree_metrics()["arrow_size"])
        slot_w = self._switcher_width()
        return (
            indent_x + (slot_w - arrow_size) / 2.0,
            row_y + (self.effective_row_height - arrow_size) / 2.0,
            arrow_size,
            arrow_size,
        )

    def _switcher_width(self) -> float:
        """展开按钮槽位宽度（antd ``switcherSize`` 默认等于 ``titleHeight`` / 行高）。"""
        return self.effective_row_height

    def _switcher_hit_rect(self, depth: int, row_y: float) -> Tuple[float, float, float, float]:
        """switcher 命中矩形 = 整个槽位（antd switcher 宽 ``switcherSize`` × 行高）。"""
        return (
            float(depth * self.effective_indent),
            float(row_y),
            self._switcher_width(),
            self.effective_row_height,
        )

    def _checkbox_visual_rect(self, depth: int, row_y: float) -> Tuple[float, float, float, float]:
        """复选框视觉矩形：位于 switcher 之后（``text_gap`` 对应 antd marginInlineEnd）。"""
        metrics = tree_metrics()
        size = float(metrics["checkbox_size"])
        x = depth * self.effective_indent + self._switcher_width() + float(metrics["text_gap"])
        y = row_y + (self.effective_row_height - size) / 2.0
        return (x, y, size, size)

    def _row_content_x(self, depth: int) -> float:
        """node-content-wrapper 左边界：indent + switcher 槽 + 间距 (+ checkbox 槽)。"""
        metrics = tree_metrics()
        x = depth * self.effective_indent + self._switcher_width() + float(metrics["text_gap"])
        if self._checkable:
            x += float(metrics["checkbox_size"]) + float(metrics["checkbox_gap"])
        return x

    def _content_wrapper_rect(self, depth: int, row_y: float, text_width: float) -> Rect:
        """node-content-wrapper 背景矩形（antd：圆角 + paddingInline；非 blockNode 随内容收缩）。"""
        pad = float(tree_metrics()["highlight_inset_x"])
        x = self._row_content_x(depth)
        available = max(0.0, self.width - x)
        if self._block_node:
            width = available
        else:
            width = min(max(0.0, text_width + pad * 2.0), available)
        return Rect(x, row_y, width, self.effective_row_height)

    def _paint_focus_ring(self, context: IGraphicsContext) -> None:
        """聚焦节点所在行绘制统一焦点环（绘制期属性，仅聚焦时）。"""
        if self.disabled or not self.is_focused():
            return
        self._sync_focus_key()
        index = self._focus_visible_index()
        rect = self._row_visual_rect(index)
        if rect is None:
            return
        _x, row_y, width, row_h = rect
        search_h = self._search_bar_height()
        if row_y + row_h <= search_h or row_y >= self.height:
            return
        # 环画在行内缘：Tree 的 body 有裁剪区，向外扩会被裁掉左右/上边；
        # 预先内缩 spread 后，外侧描边正好落在行的最外 2px，且不压相邻行。
        spread = float(FOCUS_RING_SPREAD)
        self.paint_focus_ring(
            context,
            Rect(spread, row_y + spread / 2.0, max(0.0, width - spread * 2.0), max(0.0, row_h - spread)),
            radius=float(resolve_component_tokens("Tree")["item_border_radius"]),
        )

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环外扩（AGENTS §18，视觉外扩不扩大命中）。"""
        return focus_ring_bounds(self.width, self.height)

    def _flatten_visible_nodes(self, nodes: Optional[List[TreeNode]] = None, depth: int = 0) -> List[Tuple[TreeNode, int]]:
        result = []
        for node in nodes or self._nodes:
            result.append((node, depth))
            if node.key in self._expanded_keys and node.children:
                result.extend(self._flatten_visible_nodes(node.children, depth + 1))
        return result

    def _visible_nodes(self) -> List[Tuple[TreeNode, int]]:
        """当前可见节点：搜索时过滤（保留匹配节点的祖先路径）。"""
        query = self._search_value.strip().lower()
        if not query:
            return self._flatten_visible_nodes()

        def walk(nodes: List[TreeNode], depth: int) -> Tuple[List[Tuple[TreeNode, int]], bool]:
            out: List[Tuple[TreeNode, int]] = []
            matched_any = False
            for node in nodes:
                child_out, child_match = walk(node.children or [], depth + 1)
                self_match = query in node.title.lower()
                if self_match:
                    out.append((node, depth))
                    out.extend(child_out)
                    matched_any = True
                elif child_match:
                    out.append((node, depth))
                    out.extend(child_out)
                    matched_any = True
            return out, matched_any

        result, _ = walk(self._nodes, 0)
        return result

    # ==================== 勾选（父子联动） ====================

    @property
    def checkable(self) -> bool:
        return self._checkable

    @checkable.setter
    def checkable(self, value: bool):
        value = bool(value)
        if self._checkable == value:
            return
        self._checkable = value
        self.request_layout()

    @property
    def show_search(self) -> bool:
        return self._show_search

    @show_search.setter
    def show_search(self, value: bool):
        value = bool(value)
        if self._show_search == value:
            return
        self._show_search = value
        if value:
            self._ensure_search_input()
        elif self._search_input is not None:
            self.remove_child(self._search_input)
            self._search_input = None
        self.request_layout()

    def _ensure_search_input(self):
        if self._search_input is not None:
            return
        from ..form.input import Input

        metrics = tree_metrics()
        # 搜索框高度 = 搜索栏高度 - 上下内边距（默认 36 - 4*2 = 28）
        input_height = max(0, metrics["search_height"] - metrics["search_pad_y"] * 2)
        # borderless：搜索栏是面板内的一行，不加独立边框（与 Select 下拉搜索一致），
        # 避免框线与行底色右缘对不齐
        self._search_input = Input(
            value=self._search_value,
            placeholder="搜索",
            size="small",
            height=input_height,
            variant="borderless",
            allow_clear=True,
            on_change=lambda text: setattr(self, "search_value", text),
        )
        self.add_child(self._search_input)

    def _descendants(self, node: TreeNode) -> List[TreeNode]:
        result = [node]
        for child in node.children or []:
            result.extend(self._descendants(child))
        return result

    def _node_check_state(self, node: TreeNode) -> Optional[bool]:
        """True=全选 / False=未选 / None=半选。"""
        if not node.children:
            return node.key in self._checked_keys
        states = [self._node_check_state(child) for child in node.children]
        if all(state is True for state in states):
            return True
        if all(state is False for state in states):
            return False
        return None

    def _toggle_check(self, node: TreeNode, event=None):
        state = self._node_check_state(node)
        targets = self._descendants(node)
        if state is True:
            remove = {entry.key for entry in targets}
            self._checked_keys = [key for key in self._checked_keys if key not in remove]
            checked = False
        else:
            existing = set(self._checked_keys)
            self._checked_keys.extend(entry.key for entry in targets if entry.key not in existing)
            checked = True
        self.request_repaint()
        if self._on_check is not None:
            self._on_check(
                list(self._checked_keys),
                {"node": node, "checked": checked, "event": event},
            )

    # ==================== 异步加载 ====================

    def _start_load(self, node: TreeNode):
        if self._load_data is None or node.key in self._loading_keys:
            return
        self._loading_keys.add(node.key)
        self.request_repaint()
        try:
            result = self._load_data(node)
        except Exception:
            logger.exception("[Tree] load_data 同步调用失败")
            self._loading_keys.discard(node.key)
            return

        def apply(children):
            if isinstance(children, tuple):
                children = list(children)
            node.children = list(children or [])
            self._loading_keys.discard(node.key)
            if node.children and node.key not in self._expanded_keys:
                self._expanded_keys.append(node.key)
            self.request_layout()
            self.request_repaint()

        def fail(exc):
            logger.error("[Tree] load_data 异步失败: %s", exc)
            self._loading_keys.discard(node.key)
            self.request_repaint()

        if inspect.isawaitable(result):
            window = self.get_root_window()
            loop = getattr(window, "event_loop", None) if window is not None else None
            if loop is None:
                try:
                    apply(asyncio.run(result))  # type: ignore[arg-type]
                except Exception as exc:
                    fail(exc)
                return

            def _run_loader():
                return asyncio.run(result)  # type: ignore[arg-type]

            run_in_background(
                _run_loader,
                on_complete=apply,
                on_error=fail,
                event_loop=loop,
            )
        elif isinstance(result, (list, tuple)):
            apply(result)
        else:
            # 同步返回 None：由调用方稍后设置 children，这里先展开
            self._loading_keys.discard(node.key)
            if node.key not in self._expanded_keys:
                self._expanded_keys.append(node.key)
            self.request_layout()

    def _handle_mouse_move(self, event):
        if not hasattr(event, "mouse") or not event.mouse:
            return
        local_y = event.local_y
        found = None
        if local_y >= self._search_height:
            visible = self._visible_nodes()
            idx = int((local_y - self._search_height + self.scroll_offset) / self.effective_row_height)
            if 0 <= idx < len(visible):
                node, _ = visible[idx]
                if not node.disabled:
                    found = node
        if found != self._hovered_node:
            self._hovered_node = found
            self.set_cursor(CursorType.HAND if found else CursorType.ARROW)
            self.request_repaint()

    def _handle_mouse_leave(self, event):
        if self._hovered_node:
            self._hovered_node = None
            self.set_cursor(CursorType.ARROW)
            self.request_repaint()

    def _handle_mouse_down(self, event):
        if not hasattr(event, "mouse") or not event.mouse or self.disabled:
            return
        local_x, local_y = event.local_x, event.local_y
        # 搜索栏不属于行区域：int() 向零取整会把栏内负偏移误算成行 0（点击搜索框下半
        # 部分会误选第一行）；负局部坐标先做区域守卫（AGENTS §18）
        if local_y < self._search_height or local_y < 0 or local_x < 0:
            return
        visible = self._visible_nodes()
        idx = int((local_y - self._search_height + self.scroll_offset) / self.effective_row_height)
        if 0 <= idx < len(visible):
            node, depth = visible[idx]
            if node.disabled:
                return

            # 鼠标点击同步键盘焦点（鼠标 + 键盘共用焦点环 / roving focus）
            self._focus_key = node.key
            self.request_focus()

            row_h = self.effective_row_height
            row_y = self._search_height + idx * row_h - self.scroll_offset
            has_arrow = bool(node.children) or (node.children is None and self._load_data is not None)
            # 几何与 antd 同源：switcher 占槽位（行高宽），checkbox 在 switcher 之后，
            # hit 外扩到 ≥24（视觉不变，AGENTS §18）。勾选区先判，再判 switcher 槽位，
            # 最后整行选中。
            if self._checkable:
                checkbox_hit = expand_hit_rect(*self._checkbox_visual_rect(depth, row_y))
                if contains_hit(checkbox_hit, local_x, local_y):
                    self._toggle_check(node, event)
                    self.request_repaint()
                    return
            if has_arrow:
                arrow_hit = self._switcher_hit_rect(depth, row_y)
                if contains_hit(arrow_hit, local_x, local_y):
                    if node.children is None and self._load_data is not None:
                        self._start_load(node)
                        return
                    self._toggle_expand_key(node, event=event)
                    return
            if self._multiple:
                if node.key in self._selected_keys:
                    self._selected_keys = [k for k in self._selected_keys if k != node.key]
                    selected = False
                else:
                    self._selected_keys = self._selected_keys + [node.key]
                    selected = True
            else:
                self._selected_keys = [node.key]
                selected = True
            if self._on_select is not None:
                self._on_select(
                    list(self._selected_keys),
                    {"node": node, "selected": selected, "event": event},
                )
            self.request_repaint()

    def _handle_mouse_wheel(self, event):
        if hasattr(event, "mouse") and event.mouse:
            delta = event.mouse.wheel_delta if hasattr(event.mouse, "wheel_delta") else 0
            if delta != 0:
                scroll_distance = int(delta / 120 * 40)
                self.scroll_offset -= scroll_distance
                self.scroll_offset = max(0, min(self.scroll_offset, self.max_scroll))

                if self.scrollbar:
                    self.scrollbar.update_scroll_state(
                        int(self.scroll_offset), int(self.max_scroll), int(self.height), int(self._content_size)
                    )
                    self.scrollbar.notify_scroll_active()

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

    def _search_bar_height(self) -> float:
        if self._search_input is not None and self._search_input.visible:
            return float(tree_metrics()["search_height"])
        return 0.0

    def get_preferred_size(self) -> Tuple[float, float]:
        visible = self._visible_nodes()
        if not visible and self._empty is not None:
            pref_w, pref_h = self._empty.get_preferred_size()
            return (max(200.0, pref_w), max(120.0, pref_h))
        total_height = len(visible) * self.effective_row_height
        return (200, self._search_bar_height() + total_height)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        visible = self._visible_nodes()
        if self._empty is not None:
            self._empty.visible = not visible
            if not visible:
                return self._layout_empty(constraints)

        pref_w, pref_h = self.get_preferred_size()

        scrollbar_width = 0.0
        if self.scrollbar:
            scrollbar_width = self.scrollbar.fixed_size

        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))

        search_h = self._search_bar_height()
        self._search_height = search_h
        if self._search_input is not None:
            metrics = tree_metrics()
            # 搜索块在搜索栏内垂直居中：栏高 - 上下内边距
            input_height = max(0.0, float(metrics["search_height"]) - metrics["search_pad_y"] * 2)
            # 与行同宽：行底色/命中区都按 self.width 计算，若这里预留 scrollbar_width，
            # 搜索栏右缘会比行底色内缩 8px（视觉错位）。滚动条自 search_h 起绘制，
            # 不会压住搜索栏，故无需为其让位。
            self._search_input.layout(BoxConstraints.tight(self.width, input_height))
            self._search_input.set_bounds_internal(0, float(metrics["search_pad_y"]), self.width, input_height)

        total_height = len(self._visible_nodes()) * self.effective_row_height
        viewport_height = max(0.0, self.height - search_h)
        self._content_size = total_height
        self.max_scroll = max(0.0, total_height - viewport_height)
        self.scroll_offset = max(0.0, min(self.scroll_offset, self.max_scroll))

        if self.scrollbar:
            self.scrollbar.update_scroll_state(
                int(self.scroll_offset), int(self.max_scroll), int(viewport_height), int(total_height)
            )
            self.scrollbar.set_bounds_internal(
                self.width - scrollbar_width, search_h, scrollbar_width, viewport_height
            )

        return (self.width, self.height)

    def _layout_empty(self, constraints: BoxConstraints) -> Tuple[float, float]:
        empty = self._empty
        assert empty is not None
        pref_w, pref_h = empty.get_preferred_size()
        width = int(constraints.max_width) if constraints.max_width != float("inf") else int(max(pref_w, 200))
        height = int(constraints.max_height) if constraints.max_height != float("inf") else int(max(pref_h, 120))
        self.width, self.height = constraints.constrain(width, height)
        search_h = self._search_bar_height()
        self._search_height = search_h
        if self._search_input is not None:
            metrics = tree_metrics()
            input_height = max(0.0, float(metrics["search_height"]) - metrics["search_pad_y"] * 2)
            self._search_input.layout(BoxConstraints.tight(max(0.0, self.width), input_height))
            self._search_input.set_bounds_internal(0, float(metrics["search_pad_y"]), self.width, input_height)
        empty.layout(BoxConstraints.tight(self.width, max(0.0, self.height - search_h)))
        empty.set_bounds_internal(0, search_h, self.width, max(0.0, self.height - search_h))
        self._content_size = float(self.height)
        self.max_scroll = 0.0
        self.scroll_offset = 0.0
        if self.scrollbar:
            scrollbar_width = self.scrollbar.fixed_size
            self.scrollbar.update_scroll_state(0, 0, int(self.height), int(self.height))
            self.scrollbar.set_bounds_internal(
                self.width - scrollbar_width, 0, scrollbar_width, self.height
            )
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        tokens = resolve_component_tokens("Tree")
        # antd Tree 容器：bg_container + borderRadius(6)
        context.draw_rectangle(
            Rect(0, 0, self.width, self.height),
            fill_color=tokens["bg"],
            border_color=None,
            border_width=0,
            radius=float(theme_manager.current_theme.border_radius),
        )
        search_h = self._search_bar_height()
        if self._search_input is not None and self._search_input.visible:
            self._search_input.paint(context)
        if self._empty is not None and self._empty.visible:
            self._empty.paint(context)
            return
        visible = self._visible_nodes()
        font = Font(size=int(tokens["font_size"]), weight=int(tokens["font_weight"]))
        metrics = tree_metrics()
        content_pad_x = float(metrics["highlight_inset_x"])

        primary_color = tokens["selected_color"]
        text_color = tokens["text"]
        disabled_color = tokens["disabled_text"]
        # 行状态：hover 用 fill 系列（colorFillTertiary），选中用 primary_bg
        hover_bg_color = tokens["hover_bg"]
        selected_bg_color = tokens["selected_bg"]
        band_radius = float(tokens["item_border_radius"])

        context.save_clip()
        context.clip_rect(0, search_h, self.width, max(0.0, self.height - search_h))

        for i, (node, depth) in enumerate(visible):
            row_y = search_h + i * self.effective_row_height - self.scroll_offset

            # 跳过不可见行
            if row_y + self.effective_row_height < 0:
                continue
            if row_y > self.height:
                break

            # antd：switcher（24）与 checkbox 在内容包装之外；高亮是 content wrapper
            # 自身（圆角 6 + paddingInline 8），不能压住 / 切到左侧箭头与勾选框。
            text_width, text_height = context.measure_text(node.title, font)
            wrapper = self._content_wrapper_rect(depth, row_y, text_width)
            if node.key in self._selected_keys:
                context.draw_rectangle(wrapper, fill_color=selected_bg_color, radius=band_radius)
            elif node == self._hovered_node:
                context.draw_rectangle(wrapper, fill_color=hover_bg_color, radius=band_radius)

            indent_x = depth * self.effective_indent
            has_arrow = bool(node.children) or (node.children is None and self._load_data is not None)
            arrow_color = tokens["arrow"]
            if node.key in self._loading_keys:
                ellipsis_w, arrow_h = context.measure_text("…", font)
                slot_w = self._switcher_width()
                context.draw_text(
                    "…",
                    Rect(
                        indent_x + (slot_w - ellipsis_w) / 2.0,
                        row_y + (self.effective_row_height - arrow_h) / 2.0,
                        ellipsis_w,
                        arrow_h,
                    ),
                    font,
                    arrow_color,
                )
            elif has_arrow:
                arrow_x, arrow_y, arrow_s, _ = self._arrow_visual_rect(depth, row_y)
                arrow_factory = Down if node.key in self._expanded_keys else Right
                paint_glyph_cached(
                    context,
                    self,
                    ("arrow", node.key in self._expanded_keys),
                    lambda: arrow_factory(size=arrow_s, color=arrow_color),
                    arrow_x,
                    arrow_y,
                    arrow_s,
                    color=arrow_color,
                )

            if self._checkable:
                checkbox_x, _checkbox_y, _checkbox_size, _ = self._checkbox_visual_rect(depth, row_y)
                self._draw_checkbox(context, node, checkbox_x, row_y)

            text_x = wrapper.x + content_pad_x
            label_color = (
                primary_color
                if node.key in self._selected_keys
                else (
                    disabled_color
                    if node.disabled
                    else (tokens["hover_color"] if node == self._hovered_node else text_color)
                )
            )
            text_y = row_y + (self.effective_row_height - text_height) / 2.0
            label_rect = Rect(text_x, text_y, max(0.0, wrapper.width - content_pad_x * 2.0), text_height)
            context.draw_text(node.title, label_rect, font, label_color)

        # focus-visible：焦点行统一焦点环（绘制期属性，只重绘不重排）
        self._paint_focus_ring(context)

        context.restore_clip()

        if self.scrollbar and self.scrollbar.visible:
            self.scrollbar.paint(context)

    def _draw_checkbox(self, context: IGraphicsContext, node: TreeNode, x: float, row_y: float):
        tokens = resolve_component_tokens("Tree")
        # 勾选框尺寸走 tree metrics（默认 14 = 迁移前视觉尺寸）
        size = float(tree_metrics()["checkbox_size"])
        y = row_y + (self.effective_row_height - size) / 2
        state = self._node_check_state(node)
        if node.disabled:
            colors = {
                "bg": tokens["check_bg_disabled"],
                "border": tokens["check_border_disabled"],
                "mark": tokens["check_mark_disabled"],
            }
        elif state is True:
            colors = {
                "bg": tokens["check_bg"],
                "border": tokens["check_bg"],
                "mark": tokens["check_mark"],
            }
        elif state is None:
            colors = {
                "bg": tokens["bg"],
                "border": tokens["check_border"],
                "mark": tokens["check_bg"],
            }
        else:
            colors = {
                "bg": tokens["bg"],
                "border": tokens["check_border"],
                "mark": tokens["check_mark"],
            }
        paint_checkbox(
            context,
            x,
            y,
            size,
            checked=state is True,
            indeterminate=state is None,
            disabled=node.disabled,
            colors=colors,
            radius=float(tokens["checkbox_radius"]),
            border_width=float(tokens["check_border_width"]),
            mark_width=float(tokens["check_mark_width"]),
        )

    def find_component_at(self, x: float, y: float):
        if not self.visible or not self.contains_point(x, y):
            return None

        if self._search_input is not None and self._search_input.visible:
            sx, sy = self._search_input.offset_x, self._search_input.offset_y
            result = self._search_input.find_component_at(x - sx, y - sy)
            if result is not None:
                return result

        if self.scrollbar and self.scrollbar.visible:
            child_x = x - self.scrollbar.offset_x
            child_y = y - self.scrollbar.offset_y
            result = self.scrollbar.find_component_at(child_x, child_y)
            if result:
                return result

        if self._empty is not None and self._empty.visible:
            # empty 子树位于搜索栏下方（offset_y = search_h）：命中需先换算局部坐标
            result = self._empty.find_component_at(x, y - self._search_height)
            return result if result is not None else self

        return self

    def _handle_mouse_wheel_event(self, event):
        from ...core.events import MouseInputEvent

        if not isinstance(event, MouseInputEvent):
            return

        if self.hit_test(event.mouse.x, event.mouse.y):
            self._handle_mouse_wheel(event)
