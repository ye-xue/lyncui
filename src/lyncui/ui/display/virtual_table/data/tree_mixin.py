"""VirtualTable 树形数据行 Mixin（AntD ``treeData`` 等价）。

树形数据下渲染使用「可见行」扁平投影：

- 逐兄弟层递归排序（父/子各自按当前排序状态排列）；
- 可见行 = 顶层行深度优先展开（仅展开节点的子行）；
- 全选作用于全部层级（含折叠子行）；
- ``check_strictly=False`` 时父子级联 + 半选（conduct-check）。

行数据仍取自原始嵌套 dict（不复制），原地编辑直接写回。

命名说明：明细行展开沿用既有 ``expanded_row_keys`` / ``on_expand``；
树形展开使用 ``tree_expanded_row_keys`` / ``on_tree_expand``，避免语义冲突。
"""

from functools import cmp_to_key
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence, Set, Tuple

from .....core import Color, Font
from .....platform.rendering import IGraphicsContext
from ...._metrics import table_metrics
from ..interaction.edit_mixin import VirtualTableEditMixin
from ..interaction.events_mixin import VirtualTableEventsMixin
from ..interaction.selection_mixin import VirtualTableSelectionMixin
from ..render.cells_mixin import VirtualTableCellsMixin
from .data_mixin import VirtualTableDataMixin
from .sort_mixin import VirtualTableSortMixin, _sort_key_safe

if TYPE_CHECKING:
    from .._typing import VirtualTableHost

_ViewSiblings = List[Tuple[Dict, "_ViewSiblings"]]


class VirtualTableTreeMixin:
    """树形数据行支持 mixin（仅树形数据激活；平铺数据走原逻辑）。"""

    # 宿主属性声明（与 Protocol 保持一致，避免跨基类类型冲突）
    _row_builder: Optional[Any]
    _data: List[Dict]
    _row_key: Optional[str]
    _sort_states: List[Tuple[str, str]]
    _columns: List[Any]
    _selected_keys: Set[Any]
    _row_selection: Optional[Any]
    _hovered_row: int
    _content_version: int
    _row_height: float
    _v_scrollbar_width: float
    _checkbox_counts_cache: Dict[str, Tuple[int, int]]

    # ==================== 初始化 ====================

    def _init_tree_state(self: "VirtualTableHost") -> None:
        self._children_column_name = "children"
        self._default_expand_all_rows = False
        self._default_expanded_row_keys: List[Any] = []
        self._tree_expanded_row_keys_setting: Optional[Set[Any]] = None
        self._tree_expanded_keys: Set[Any] = set()
        self._tree_defaults_pending = True
        self._tree_on_expand: Optional[Any] = None
        self._tree_indent_size: Optional[float] = None
        self._tree_expand_on_row_click = False
        self._tree_active = False
        self._tree_flat: List[Dict] = []
        self._tree_depth: List[int] = []
        self._tree_has_children: List[bool] = []
        self._tree_parent_keys: List[Any] = []
        self._tree_key_to_flat: Dict[Any, int] = {}
        self._tree_all_records: Dict[Any, Dict] = {}
        self._tree_all_order: Dict[Any, int] = {}
        self._tree_children_map: Dict[Any, List[Any]] = {}
        self._tree_parent_map: Dict[Any, Any] = {}
        self._tree_top_count = 0
        self._tree_view_all_keys: List[Any] = []
        self._tree_half_cache: Set[Any] = set()
        self._tree_half_sig: Optional[Tuple[int, int, int]] = None
        self._tree_mode_cache_sig: Optional[Tuple[Any, ...]] = None
        self._tree_mode_cache_value = False

    # ==================== 公开配置 ====================

    @property
    def children_column_name(self: "VirtualTableHost") -> str:
        return self._children_column_name

    @children_column_name.setter
    def children_column_name(self: "VirtualTableHost", value: str):
        value = str(value)
        if self._children_column_name == value:
            return
        self._children_column_name = value
        self._invalidate_tree_defaults()
        self._rebuild_display()
        self.request_layout()

    @property
    def default_expand_all_rows(self: "VirtualTableHost") -> bool:
        return self._default_expand_all_rows

    @default_expand_all_rows.setter
    def default_expand_all_rows(self: "VirtualTableHost", value: bool):
        self._default_expand_all_rows = bool(value)
        self._invalidate_tree_defaults()

    @property
    def default_expanded_row_keys(self: "VirtualTableHost") -> List[Any]:
        return list(self._default_expanded_row_keys)

    @default_expanded_row_keys.setter
    def default_expanded_row_keys(self: "VirtualTableHost", value: Optional[Sequence[Any]]):
        self._default_expanded_row_keys = list(value or [])
        self._invalidate_tree_defaults()

    @property
    def tree_expanded_row_keys(self: "VirtualTableHost") -> Set[Any]:
        """树形展开 key（受控赋值覆盖内部状态）。"""
        return set(self._tree_expanded_keys)

    @tree_expanded_row_keys.setter
    def tree_expanded_row_keys(self: "VirtualTableHost", value: Optional[Set[Any]]):
        self._tree_expanded_row_keys_setting = set(value or set())
        self._tree_expanded_keys = set(value or set())
        self._tree_defaults_pending = False
        self._refresh_tree_view()

    @property
    def on_tree_expand(self):
        return self._tree_on_expand

    @on_tree_expand.setter
    def on_tree_expand(self, value):
        self._tree_on_expand = value

    @property
    def indent_size(self: "VirtualTableHost") -> Optional[float]:
        return self._tree_indent_size

    @indent_size.setter
    def indent_size(self: "VirtualTableHost", value: Optional[float]):
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0
        ):
            raise ValueError(f"Table.indent_size 必须是非负数值或 None，收到 {value!r}")
        self._tree_indent_size = None if value is None else float(value)
        self.request_layout()

    @property
    def tree_expand_on_row_click(self: "VirtualTableHost") -> bool:
        return self._tree_expand_on_row_click

    @tree_expand_on_row_click.setter
    def tree_expand_on_row_click(self: "VirtualTableHost", value: bool):
        self._tree_expand_on_row_click = bool(value)

    @property
    def row_builder(self: "VirtualTableHost") -> Optional[Any]:
        return self._row_builder

    @row_builder.setter
    def row_builder(self: "VirtualTableHost", value: Optional[Any]) -> None:
        if value is not None and self._data and self._data_has_children():
            raise ValueError("树形数据与 row_builder 模式不可同时使用")
        self._row_builder = value
        self._invalidate_content_cache()
        self._prune_selected_state()
        self._invalidate_sort()
        self._invalidate_key_index()
        self._rebuild_display()
        self.request_layout()

    # ==================== 树形判定与默认展开 ====================

    def _data_has_children(self: "VirtualTableHost") -> bool:
        name = self._children_column_name
        for record in self._data:
            children = record.get(name)
            if isinstance(children, (list, tuple)) and children:
                return True
        return False

    def _tree_mode(self: "VirtualTableHost") -> bool:
        if self._row_builder is not None:
            if self._data and self._data_has_children():
                raise ValueError("树形数据与 row_builder 模式不可同时使用")
            return False
        sig = (
            id(self._data),
            len(self._data),
            self._content_version,
            self._children_column_name,
        )
        if self._tree_mode_cache_sig == sig:
            return self._tree_mode_cache_value
        result = self._data_has_children()
        self._tree_mode_cache_sig = sig
        self._tree_mode_cache_value = result
        return result

    def _invalidate_tree_defaults(self: "VirtualTableHost") -> None:
        self._tree_defaults_pending = True
        self._refresh_tree_view()

    def _all_branch_keys(self: "VirtualTableHost") -> List[Any]:
        name = self._children_column_name
        keys: List[Any] = []

        def walk(records: Sequence[Dict]):
            for record in records:
                children = record.get(name)
                if isinstance(children, (list, tuple)) and children:
                    key = record.get(self._row_key) if self._row_key else None
                    if key is not None:
                        keys.append(key)
                    walk(children)

        walk(self._data)
        return keys

    def _ensure_tree_defaults(self: "VirtualTableHost") -> None:
        if not self._tree_defaults_pending:
            return
        self._tree_defaults_pending = False
        if self._tree_expanded_row_keys_setting is not None:
            self._tree_expanded_keys = set(self._tree_expanded_row_keys_setting)
        elif self._default_expand_all_rows:
            self._tree_expanded_keys = set(self._all_branch_keys())
        elif self._default_expanded_row_keys:
            self._tree_expanded_keys = set(self._default_expanded_row_keys)

    # ==================== 视图构建 ====================

    def _tree_sort_siblings(self: "VirtualTableHost", records: List[Dict]) -> List[Dict]:
        if not self._sort_states:
            return list(records)
        ordered = list(records)
        col_map = {c.key: c for c in self._columns}
        for sort_key, sort_order in reversed(self._sort_states):
            col = col_map.get(sort_key)
            reverse = sort_order == "descend"
            if col is not None and callable(col.sorter) and not isinstance(col.sorter, bool):
                sort_fn = col.sorter

                def _compare(a: Dict, b: Dict, _fn: Any = sort_fn) -> int:
                    return int(_fn(a, b))

                ordered.sort(key=cmp_to_key(_compare), reverse=reverse)
            else:
                field = col.data_index if col is not None else sort_key
                def _field_key(record: Dict, _field: Any = field) -> Any:
                    return _sort_key_safe(record.get(_field, ""))

                ordered.sort(key=_field_key, reverse=reverse)
        return ordered

    def _build_tree_view(self: "VirtualTableHost", records: List[Dict]) -> _ViewSiblings:
        name = self._children_column_name
        sorted_records = self._tree_sort_siblings(records)
        view: _ViewSiblings = []
        for record in sorted_records:
            children = record.get(name)
            child_records = list(children) if isinstance(children, (list, tuple)) else []
            view.append((record, self._build_tree_view(child_records) if child_records else []))
        return view

    def _rebuild_tree_view(self: "VirtualTableHost") -> None:
        """重建可见扁平视图与全树索引。"""
        if not self._tree_mode():
            self._tree_active = False
            self._tree_flat = []
            self._tree_depth = []
            self._tree_has_children = []
            self._tree_parent_keys = []
            self._tree_key_to_flat = {}
            self._tree_all_records = {}
            self._tree_all_order = {}
            self._tree_children_map = {}
            self._tree_parent_map = {}
            self._tree_view_all_keys = []
            self._tree_top_count = 0
            return

        self._tree_active = True
        self._ensure_tree_defaults()
        name = self._children_column_name
        row_key = self._row_key
        if not row_key:
            raise ValueError("树形数据需要设置 row_key（行 key 必须稳定且唯一）")

        # 全树校验 & 索引（一次性 DFS）
        all_records: Dict[Any, Dict] = {}
        all_order: Dict[Any, int] = {}
        children_map: Dict[Any, List[Any]] = {}
        parent_map: Dict[Any, Any] = {}
        counter = 0

        def index(nodes: Sequence[Dict], parent_key: Any):
            nonlocal counter
            for node in nodes:
                key = node.get(row_key)
                if key is None:
                    raise ValueError(f"树形数据行缺少 row_key 字段 {row_key!r}: {node!r}")
                if key in all_records:
                    raise ValueError(f"树形数据 row_key 重复: {key!r}")
                all_records[key] = node
                all_order[key] = counter
                counter += 1
                if parent_key is not None:
                    parent_map[key] = parent_key
                children = node.get(name)
                if isinstance(children, (list, tuple)) and children:
                    child_keys = [child.get(row_key) for child in children]
                    children_map[key] = [k for k in child_keys if k is not None]
                    index(children, key)

        index(self._data, None)

        view = self._build_tree_view(self._data)
        self._tree_top_count = len(view)

        flat: List[Dict] = []
        depths: List[int] = []
        flags: List[bool] = []
        parents: List[Any] = []

        def walk(entries: _ViewSiblings, depth: int, parent_key: Any):
            for record, kids in entries:
                key = record.get(row_key)
                flat.append(record)
                depths.append(depth)
                flags.append(bool(kids))
                parents.append(parent_key)
                if kids and key in self._tree_expanded_keys:
                    walk(kids, depth + 1, key)

        walk(view, 0, None)

        # 当前视图全部层级 key（含折叠子行）——全选语义
        page_all_keys: List[Any] = []

        def collect_all(entries: _ViewSiblings):
            for record, kids in entries:
                key = record.get(row_key)
                if key is not None:
                    page_all_keys.append(key)
                if kids:
                    collect_all(kids)

        collect_all(view)

        self._tree_flat = flat
        self._tree_depth = depths
        self._tree_has_children = flags
        self._tree_parent_keys = parents
        self._tree_key_to_flat = {
            record.get(row_key): idx for idx, record in enumerate(flat)
        }
        self._tree_all_records = all_records
        self._tree_all_order = all_order
        self._tree_children_map = children_map
        self._tree_parent_map = parent_map
        self._tree_view_all_keys = page_all_keys
        self._tree_half_sig = None

    def _refresh_tree_view(self: "VirtualTableHost") -> None:
        if not self._tree_active and not self._data_has_children():
            return
        self._rebuild_tree_view()
        self._invalidate_row_heights()
        self._clamp_focused_cell()
        self.request_layout()
        self.request_repaint()

    def _invalidate_tree_cache(self: "VirtualTableHost") -> None:
        self._invalidate_tree_defaults()

    # ==================== 覆写数据访问 ====================

    def _rebuild_display(self: "VirtualTableHost"):
        if not self._tree_mode():
            if getattr(self, "_tree_active", False):
                self._rebuild_tree_view()
            return VirtualTableDataMixin._rebuild_display(self)
        self._invalidate_content_cache()
        self._rebuild_tree_view()
        self._invalidate_row_heights()
        self._clamp_focused_cell()
        self._on_viewport_changed()

    def _apply_sort(self: "VirtualTableHost"):
        if self._tree_mode():
            self._rebuild_display()
            return
        return VirtualTableSortMixin._apply_sort(self)

    def _get_total_row_count(self: "VirtualTableHost") -> int:
        if self._tree_active:
            return len(self._tree_flat)
        return int(VirtualTableDataMixin._get_total_row_count(self))

    def _resolve_row_index(self: "VirtualTableHost", display_index: int) -> int:
        if self._tree_active:
            return display_index if 0 <= display_index < len(self._tree_flat) else -1
        return int(VirtualTableDataMixin._resolve_row_index(self, display_index))

    def _get_row_data(self: "VirtualTableHost", index: int) -> Optional[Dict]:
        if self._tree_active:
            if 0 <= index < len(self._tree_flat):
                return self._tree_flat[index]
            return None
        return VirtualTableDataMixin._get_row_data(self, index)

    def _get_row_key(self: "VirtualTableHost", data_index: int) -> Any:
        if self._tree_active:
            if 0 <= data_index < len(self._tree_flat):
                return self._tree_flat[data_index].get(self._row_key)
            return None
        return VirtualTableDataMixin._get_row_key(self, data_index)

    def _get_data_index_by_key(self: "VirtualTableHost", key: Any) -> int:
        if self._tree_active:
            return self._tree_all_order.get(key, -1)
        return int(VirtualTableDataMixin._get_data_index_by_key(self, key))

    def get_record_by_key(self: "VirtualTableHost", key: Any) -> Optional[Dict]:
        if self._tree_active:
            return self._tree_all_records.get(key)
        return VirtualTableDataMixin.get_record_by_key(self, key)

    def set_cell_value(
        self: "VirtualTableHost",
        col: int,
        row: int,
        value: Any,
        _suppress_repaint: bool = False,
    ) -> None:
        if not self._tree_active:
            VirtualTableEditMixin.set_cell_value(self, col, row, value, _suppress_repaint)
            return
        if not (0 <= row < len(self._tree_flat)) or not (0 <= col < len(self._columns)):
            return
        col_def = self._columns[col]
        field = col_def.data_index
        record = self._tree_flat[row]
        old_val = record.get(field)
        record[field] = value
        self._content_version += 1
        self._invalidate_content_cache()
        self._update_checkbox_count_cache(col_def.key, old_val, value)
        self._invalidate_row_heights_row(row)
        self.request_layout()
        if not _suppress_repaint:
            self.request_repaint()

    # ==================== 树形展开 ====================

    def _tree_expand_col_index(self: "VirtualTableHost") -> int:
        """展开列索引：跳过选择列与行序号列后的第一个用户列。"""
        for index, col in enumerate(self._columns):
            if self._is_selection_column(col) or self._is_row_series_column(col):
                continue
            return index
        return -1

    def _tree_toggle_expand(self: "VirtualTableHost", display_index: int) -> bool:
        if not self._tree_active or not (0 <= display_index < len(self._tree_flat)):
            return False
        if not self._tree_has_children[display_index]:
            return False
        record = self._tree_flat[display_index]
        key = record.get(self._row_key)
        if key is None:
            return False
        expanded = key not in self._tree_expanded_keys
        if expanded:
            self._tree_expanded_keys.add(key)
        else:
            self._tree_expanded_keys.discard(key)
        if self._tree_expanded_row_keys_setting is not None:
            self._tree_expanded_row_keys_setting = set(self._tree_expanded_keys)
        self._refresh_tree_view()
        if self._tree_on_expand is not None:
            try:
                self._tree_on_expand(self._tree_expanded_keys.copy(), record, expanded)
            except Exception:
                pass
        return True

    def _handle_mouse_down(self: "VirtualTableHost", event):
        if not self._tree_active or self.disabled or not hasattr(event, "mouse") or not event.mouse:
            VirtualTableEventsMixin._handle_mouse_down(self, event)
            return
        local_x, local_y = event.local_x, event.local_y
        if local_y >= self._header_height:
            row_idx = self._get_row_idx_at_y(local_y)
            total = self._get_total_row_count()
            if 0 <= row_idx < total:
                col_widths = self._get_col_widths(self.width - self._v_scrollbar_width)
                expand_col = self._tree_expand_col_index()
                if expand_col >= 0:
                    # 与绘制同源：三角属于单元格内容，起点必须用 _col_x_starts
                    # （含水平滚动 / 冻结列），否则水平滚动后热区与三角错位。
                    col_left = self._col_x_starts(col_widths)[expand_col]
                    depth = self._tree_depth[row_idx]
                    indent = self._effective_tree_indent
                    metrics = table_metrics()
                    arrow_x = (
                        col_left
                        + depth * indent
                        + float(metrics["expand_column_padding"])
                    )
                    arrow_right = (
                        arrow_x
                        + float(metrics["expand_icon_size"])
                        + float(metrics["expand_arrow_gap"])
                    )
                    viewport_right = max(0.0, self.width - self._v_scrollbar_width)
                    clicked_col = self._get_col_at(local_x)
                    if (
                        clicked_col == expand_col
                        and max(0.0, arrow_x) <= local_x < min(arrow_right, viewport_right)
                        and self._tree_has_children[row_idx]
                    ):
                        self._tree_toggle_expand(row_idx)
                        event.stop_propagation()
                        return
                if self._tree_expand_on_row_click and self._tree_has_children[row_idx]:
                    clicked_col = self._get_col_at(local_x)
                    if clicked_col >= 0 and not self._is_selection_column(
                        self._columns[clicked_col]
                    ):
                        self._tree_toggle_expand(row_idx)
                        event.stop_propagation()
                        return
        VirtualTableEventsMixin._handle_mouse_down(self, event)

    # ==================== 选择（级联 / 半选 / 全选含折叠子行） ====================

    def _selectable_row_keys(self: "VirtualTableHost") -> List[Any]:
        if self._tree_active:
            keys: List[Any] = []
            selection = self._row_selection
            for key in self._tree_view_all_keys:
                record = self._tree_all_records.get(key)
                if selection is not None and selection.is_row_disabled(record):
                    continue
                keys.append(key)
            return keys
        return VirtualTableSelectionMixin._selectable_row_keys(self)

    def _tree_descendant_keys(self: "VirtualTableHost", key: Any) -> List[Any]:
        result: List[Any] = []

        def walk(node_key: Any):
            for child in self._tree_children_map.get(node_key, []):
                result.append(child)
                walk(child)

        walk(key)
        return result

    def _tree_conduct(self: "VirtualTableHost", keys: Set[Any]) -> Set[Any]:
        selected = set(keys)
        for key in list(selected):
            selected.update(self._tree_descendant_keys(key))
        # 自底向上：全选→父选中；部分→父移除（半选）
        for key in sorted(
            (k for k in self._tree_children_map),
            key=lambda k: self._tree_all_order.get(k, 0),
            reverse=True,
        ):
            children = self._tree_children_map.get(key, [])
            if not children:
                continue
            if all(child in selected for child in children):
                selected.add(key)
            else:
                selected.discard(key)
        return selected

    def _tree_half_checked(self: "VirtualTableHost") -> Set[Any]:
        selection = self._row_selection
        if not self._tree_active or selection is None or self._check_strictly_of(selection):
            return set()
        sig = (len(self._selected_keys), self._content_version, id(self._data))
        if self._tree_half_sig == sig:
            return self._tree_half_cache
        half: Set[Any] = set()
        for key, children in self._tree_children_map.items():
            if not children:
                continue
            states = [child in self._selected_keys for child in children]
            if any(states) and not all(states):
                half.add(key)
        self._tree_half_sig = sig
        self._tree_half_cache = half
        return half

    @staticmethod
    def _check_strictly_of(selection: Any) -> bool:
        return bool(getattr(selection, "check_strictly", True))

    def _toggle_row_selection(self: "VirtualTableHost", display_index: int):
        selection = self._row_selection
        if (
            not self._tree_active
            or selection is None
            or selection.is_radio
            or self._check_strictly_of(selection)
        ):
            return VirtualTableSelectionMixin._toggle_row_selection(self, display_index)
        if self._is_row_select_disabled(display_index):
            return
        key = self._row_key_at(display_index)
        if key is None:
            return
        selected = set(self._selected_keys)
        subtree = set(self._tree_descendant_keys(key)) | {key}
        if key in selected and subtree.issubset(selected):
            selected -= subtree
        else:
            selected |= subtree
        self._apply_row_selection(selected)

    def _apply_row_selection(self: "VirtualTableHost", keys):
        selection = self._row_selection
        if (
            self._tree_active
            and selection is not None
            and not selection.is_radio
            and not self._check_strictly_of(selection)
        ):
            conducted = self._tree_conduct(set(keys))
            self._tree_half_sig = None
            return VirtualTableSelectionMixin._apply_row_selection(self, conducted)
        self._tree_half_sig = None
        return VirtualTableSelectionMixin._apply_row_selection(self, keys)

    def _render_selection_cell(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        row_idx: int,
        cx: float,
        row_y: float,
        col_width: float,
        cell_height: float,
    ) -> None:
        selection = self._row_selection
        if (
            self._tree_active
            and selection is not None
            and not selection.is_radio
            and not self._check_strictly_of(selection)
        ):
            key = self._row_key_at(row_idx)
            if key in self._tree_half_checked():
                from ...._metrics import checkbox_metrics
                from ....enums import ComponentSize

                box_size = checkbox_metrics(ComponentSize.MEDIUM)["box_size"]
                box_x = cx + (col_width - box_size) / 2
                box_y = row_y + (cell_height - box_size) / 2
                disabled = selection.is_row_disabled(self._get_row_data(row_idx))
                self._draw_selection_checkbox(
                    context, box_x, box_y, box_size, "partial", disabled=disabled
                )
                return
        VirtualTableSelectionMixin._render_selection_cell(self, context, row_idx, cx, row_y, col_width, cell_height)

    # ==================== 渲染（缩进 + 箭头） ====================

    @property
    def _effective_tree_indent(self: "VirtualTableHost") -> float:
        if self._tree_indent_size is not None:
            return float(self._tree_indent_size)
        return float(table_metrics()["tree_indent"])

    def _render_tree_arrow(
        self: "VirtualTableHost", context: IGraphicsContext, x: float, row_y: float, cell_height: float, expanded: bool
    ):
        size = float(table_metrics()["expand_icon_size"])
        color = self._tokens()["empty"]
        cy = row_y + cell_height / 2
        cx = x + size / 2
        if expanded:
            points = [(cx - size / 2, cy - 2), (cx + size / 2, cy - 2), (cx, cy + 3)]
        else:
            points = [(cx - 2, cy - size / 2), (cx + 3, cy), (cx - 2, cy + size / 2)]
        context.draw_polygon(points, fill_color=color)

    def _render_cell(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        col: Any,
        cell_value: Any,
        cx: float,
        row_y: float,
        col_width: float,
        font: Font,
        text_color: Color,
        row_data: Optional[Dict] = None,
        row_idx: int = 0,
        cell_height: Optional[float] = None,
        box_rect: Optional[Tuple[float, float, float, float]] = None,
    ) -> None:
        if (
            self._tree_active
            and 0 <= row_idx < len(self._tree_flat)
            and col is self._columns[self._tree_expand_col_index()]
        ):
            if cell_height is None:
                cell_height = self._row_height
            depth = self._tree_depth[row_idx]
            indent = depth * self._effective_tree_indent
            metrics = table_metrics()
            arrow_pad = float(metrics["expand_column_padding"])
            arrow_w = float(metrics["expand_icon_size"]) + float(metrics["expand_arrow_gap"])
            if self._tree_has_children[row_idx]:
                key = self._tree_flat[row_idx].get(self._row_key)
                expanded = key in self._tree_expanded_keys
                self._render_tree_arrow(
                    context, cx + indent + arrow_pad, row_y, cell_height, expanded
                )
            content_cx = cx + indent + arrow_w + arrow_pad
            content_w = max(1.0, col_width - (content_cx - cx))
            VirtualTableCellsMixin._render_cell(self,
                context,
                col,
                cell_value,
                content_cx,
                row_y,
                content_w,
                font,
                text_color,
                row_data,
                row_idx,
                cell_height,
                box_rect=(cx, row_y, col_width, cell_height),
            )
            return
        VirtualTableCellsMixin._render_cell(self,
            context, col, cell_value, cx, row_y, col_width, font, text_color, row_data, row_idx, cell_height, box_rect=box_rect
        )


__all__ = ["VirtualTableTreeMixin"]
