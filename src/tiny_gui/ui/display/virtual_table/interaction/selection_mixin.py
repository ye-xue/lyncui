"""行选择 + checkbox mixin for VirtualTable（对齐 Ant Design ``rowSelection``）"""

from typing import TYPE_CHECKING, Any, Dict, Iterable, List, Optional, Set, Tuple

from .....core import Rect
from .....core.logger import logger
from .....platform.rendering import IGraphicsContext
from ...._color import resolve_style_color
from ...._metrics import checkbox_metrics, radio_metrics, resolve_component_tokens
from ...._selection_controls import paint_checkbox, paint_radio
from ....enums import ComponentSize
from ..column import TableColumn

if TYPE_CHECKING:
    from .._typing import VirtualTableHost


class VirtualTableSelectionMixin:
    """行选择 + checkbox mixin for VirtualTable"""

    # 宿主属性类型声明：缓存签名可为 None（尚未计算）
    _checkbox_cache_signature: Optional[Tuple[Any, ...]]
    _selectable_keys_cache: Optional[List[Any]]
    _selectable_keys_set: Optional[Set[Any]]
    _selectable_keys_sig: Optional[Tuple[Any, ...]]
    _selection_state_cache: Optional[str]
    _selection_state_sig: Optional[Tuple[Any, ...]]

    @property
    def frozen_col_count(self: "VirtualTableHost") -> int:
        return self._frozen_col_count

    @frozen_col_count.setter
    def frozen_col_count(self: "VirtualTableHost", value: int):
        self._frozen_col_count = max(0, value)
        self.request_layout()

    # ==================== 公开 API ====================

    def select_row(self: "VirtualTableHost", display_index: int) -> None:
        """选中指定显示行（radio 会替换原选择）。"""
        if self._row_selection is None:
            return
        key = self._row_key_at(display_index)
        if key is None or self._is_row_select_disabled(display_index):
            return
        if self._row_selection.is_radio:
            self._apply_row_selection([key])
        elif key not in self._selected_keys:
            self._apply_row_selection(self._selected_keys | {key})

    def deselect_row(self: "VirtualTableHost", display_index: int) -> None:
        """取消选中指定显示行。"""
        if self._row_selection is None:
            return
        key = self._row_key_at(display_index)
        if key is None:
            return
        self._apply_row_selection(self._selected_keys - {key})

    def clear_selected(self: "VirtualTableHost") -> None:
        """清除所有选中行。"""
        self._apply_row_selection([])

    def get_selected_rows(self: "VirtualTableHost") -> List[int]:
        """获取选中的行索引列表（返回显示索引）"""
        selected = self._selected_keys
        if not selected:
            return []
        total = self._get_total_row_count()
        if (
            not getattr(self, "_tree_active", False)
            and self._sorted_indices is None
            and self._row_builder is None
        ):
            if not self._row_key:
                return sorted(k for k in selected if isinstance(k, int) and 0 <= k < total)
            index_map = self._checkbox_key_index()
            result = []
            for key in selected:
                idx = index_map.get(key, -1)
                if 0 <= idx < total:
                    result.append(idx)
            result.sort()
            return result
        result = []
        for display_idx in range(total):
            key = self._row_key_at(display_idx)
            if key in selected:
                result.append(display_idx)
        return result

    def _checkbox_key_index(self: "VirtualTableHost") -> Dict[Any, int]:
        """获取 row_key -> data_index 的懒构建索引字典（无效返回空字典）。"""
        if self._key_index_cache is None:
            self._rebuild_key_index()
        return self._key_index_cache or {}

    # ==================== 内部状态 ====================

    def _row_key_at(self: "VirtualTableHost", display_index: int) -> Any:
        data_idx = self._resolve_row_index(display_index)
        return self._get_row_key(data_idx)

    def _is_row_select_disabled(self: "VirtualTableHost", display_index: int) -> bool:
        selection = self._row_selection
        if selection is None:
            return True
        return selection.is_row_disabled(self._get_row_data(display_index))

    def _ordered_keys(self: "VirtualTableHost", keys: Iterable[Any]) -> List[Any]:
        """按数据顺序排列 key 列表（选择回调载荷稳定）。"""
        keys_set = set(keys)
        if not keys_set:
            return []
        big = 1 << 30
        tree_active = bool(getattr(self, "_tree_active", False))
        data_len = len(self._data)
        if self._row_key and not tree_active:
            index_map = self._checkbox_key_index()
            data = self._data
            rk = self._row_key

            def sort_key_rowkey(key: Any) -> int:
                idx = index_map.get(key)
                if isinstance(idx, int) and 0 <= idx < data_len and data[idx].get(rk) == key:
                    return idx
                idx2 = self._get_data_index_by_key(key)
                return idx2 if idx2 >= 0 else big

            return sorted(keys_set, key=sort_key_rowkey)
        if not self._row_key:
            def sort_key_index(key: Any) -> int:
                if isinstance(key, int) and 0 <= key < data_len:
                    return key
                return big

            return sorted(keys_set, key=sort_key_index)

        def sort_key_fallback(key: Any) -> int:
            index = self._get_data_index_by_key(key)
            return index if index >= 0 else big

        return sorted(keys_set, key=sort_key_fallback)

    def _apply_row_selection(self: "VirtualTableHost", keys: Iterable[Any]) -> None:
        """应用新的选择并按受控语义派发（需要回调载荷时统一在此排序一次）。"""
        selection = self._row_selection
        if selection is None:
            return
        if selection.on_change is None:
            # 无回调时无需稳定顺序：直接落集合，避免对全量选中 key 排序
            if not selection.controlled:
                self._selected_keys = set(keys)
                self.request_repaint()
            return
        ordered = self._ordered_keys(keys)
        if not selection.controlled:
            self._selected_keys = set(ordered)
            self.request_repaint()
        rows = [record for key in ordered if (record := self.get_record_by_key(key)) is not None]
        selection.on_change(ordered, rows)

    def _toggle_row_selection(self: "VirtualTableHost", display_index: int) -> None:
        selection = self._row_selection
        if selection is None or self._is_row_select_disabled(display_index):
            return
        key = self._row_key_at(display_index)
        if key is None:
            return
        if selection.is_radio:
            self._apply_row_selection([key])
            return
        selected = set(self._selected_keys)
        if key in selected:
            selected.discard(key)
        else:
            selected.add(key)
        self._apply_row_selection(selected)

    def _selectable_row_keys(self: "VirtualTableHost") -> List[Any]:
        selection = self._row_selection
        disabled_predicate = selection.get_check_box_props if selection is not None else None
        total = self._get_total_row_count()
        # 平铺、未排序、非懒构建且无禁用谓词：直接按数据顺序收集，避免逐行方法调用
        if (
            not getattr(self, "_tree_active", False)
            and self._row_builder is None
            and disabled_predicate is None
            and self._sorted_indices is None
            and total == len(self._data)
        ):
            row_key = self._row_key
            if not row_key:
                return list(range(total))
            keys: List[Any] = []
            append = keys.append
            for row in self._data:
                key = row.get(row_key)
                if key is not None:
                    append(key)
            return keys
        keys = []
        for display_idx in range(total):
            if self._is_row_select_disabled(display_idx):
                continue
            key = self._row_key_at(display_idx)
            if key is not None:
                keys.append(key)
        return keys

    def _selectable_keys_source_sig(self: "VirtualTableHost") -> Tuple[Any, ...]:
        """可选行 key 缓存签名：数据 / 排序 / 树视图 / 选择配置变化时失效。"""
        selection = self._row_selection
        tree_active = bool(getattr(self, "_tree_active", False))
        return (
            self._get_total_row_count(),
            id(self._data),
            self._content_version,
            id(self._row_builder),
            self._row_key,
            tree_active,
            id(self._tree_view_all_keys) if tree_active else 0,
            id(selection),
            selection.get_check_box_props if selection is not None else None,
        )

    def _cached_selectable_row_keys(self: "VirtualTableHost") -> List[Any]:
        """按数据/选择配置版本缓存可选行 key 列表与集合（渲染每帧不再全表扫描）。"""
        sig = self._selectable_keys_source_sig()
        if self._selectable_keys_sig == sig and self._selectable_keys_cache is not None:
            return self._selectable_keys_cache
        keys = self._selectable_row_keys()
        self._selectable_keys_cache = keys
        self._selectable_keys_set = set(keys)
        self._selectable_keys_sig = sig
        self._selection_state_sig = None
        self._selection_state_cache = None
        return keys

    def _toggle_select_all(self: "VirtualTableHost") -> None:
        """表头全选 / 全不选（radio 无表头选择框）。"""
        selection = self._row_selection
        if selection is None or selection.is_radio:
            return
        selectable = self._cached_selectable_row_keys()
        if not selectable:
            return
        selected = set(self._selected_keys)
        selectable_set = self._selectable_keys_set or set(selectable)
        if selectable_set.issubset(selected):
            selected.difference_update(selectable_set)
        else:
            selected.update(selectable_set)
        self._apply_row_selection(selected)

    def _selection_check_state(self: "VirtualTableHost") -> str:
        """表头选择框状态：none / partial / all（缓存，避免每帧 O(N) 计数）。"""
        selected = self._selected_keys
        if not selected:
            return "none"
        selectable = self._cached_selectable_row_keys()
        selectable_set = self._selectable_keys_set
        if not selectable or selectable_set is None:
            return "none"
        sig = (self._selectable_keys_sig, id(selected), len(selected))
        if self._selection_state_sig == sig and self._selection_state_cache is not None:
            return self._selection_state_cache
        checked = len(selected.intersection(selectable_set))
        if checked == 0:
            state = "none"
        elif checked == len(selectable_set):
            state = "all"
        else:
            state = "partial"
        self._selection_state_sig = sig
        self._selection_state_cache = state
        return state

    # ==================== 渲染（自建选择列） ====================

    def _is_selection_column(self: "VirtualTableHost", col: TableColumn) -> bool:
        return self._selection_column is not None and col is self._selection_column

    def _is_row_series_column(self: "VirtualTableHost", col: TableColumn) -> bool:
        return self._row_series_column is not None and col is self._row_series_column

    def _render_row_series_cell(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        col: TableColumn,
        cx: float,
        row_y: float,
        col_width: float,
        cell_height: float,
        row_idx: int,
    ):
        """行序号单元格：选择模式复用选择控件，文本模式绘制行号。"""
        config = self._row_series_number
        if config is None:
            return
        row_data = self._get_row_data(row_idx)
        style = config.resolve_style(row_idx, row_data)
        raw_color = style.get("color")
        default_color = self._tokens()["text"]
        if raw_color:
            try:
                color = resolve_style_color(raw_color, default=default_color) or default_color
            except ValueError as exc:
                logger.warning("RowSeriesNumber 颜色无效（row=%s）：%s", row_idx, exc)
                color = default_color
        else:
            color = default_color
        font = self._get_body_font()
        if config.selection_type:
            self._render_selection_cell(context, row_idx, cx, row_y, col_width, cell_height)
            if config.icon:
                context.draw_text(
                    config.icon,
                    Rect(cx + 4, row_y + (cell_height - font.size) / 2, font.size, font.size),
                    font,
                    color,
                )
            return
        text = config.display_value(row_idx, row_data)
        if config.icon:
            text = f"{config.icon} {text}"
        text_w = self._measure_text_precise(text, font)
        text_x = cx + max(0.0, (col_width - text_w) / 2)
        text_y = row_y + (cell_height - font.size) / 2
        context.draw_text(text, Rect(text_x, text_y, max(text_w, 1.0), font.size), font, color)

    def _render_selection_header(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        cx: float,
        header_y: float,
        col_width: float,
        row_height: float,
    ):
        selection = self._row_selection
        if selection is None or selection.is_radio:
            return
        state = self._selection_check_state()
        box_size = checkbox_metrics(ComponentSize.MEDIUM)["box_size"]
        box_x = cx + (col_width - box_size) / 2
        box_y = header_y + (row_height - box_size) / 2
        self._draw_selection_checkbox(context, box_x, box_y, box_size, state)

    def _render_selection_cell(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        row_idx: int,
        cx: float,
        row_y: float,
        col_width: float,
        cell_height: float,
    ):
        selection = self._row_selection
        if selection is None:
            return
        key = self._row_key_at(row_idx)
        checked = key is not None and key in self._selected_keys
        disabled = selection.is_row_disabled(self._get_row_data(row_idx))
        if selection.is_radio:
            # 行选择单选框与独立 Radio 组件同源（antd rowSelection 直接渲染 Radio）：
            # 未选中边框 colorBorder、禁用底 colorBgContainerDisabled、禁用圆点 colorTextDisabled；
            # 禁用边框不再是 text_disabled（否则比正常行更醒目）。
            size = radio_metrics(ComponentSize.MEDIUM)["dot_size"]
            box_x = cx + (col_width - size) / 2
            box_y = row_y + (cell_height - size) / 2
            paint_radio(
                context,
                box_x,
                box_y,
                size,
                checked=checked,
                disabled=disabled,
            )
        else:
            box_size = checkbox_metrics(ComponentSize.MEDIUM)["box_size"]
            box_x = cx + (col_width - box_size) / 2
            box_y = row_y + (cell_height - box_size) / 2
            self._draw_selection_checkbox(
                context,
                box_x,
                box_y,
                box_size,
                "all" if checked else "none",
                disabled=disabled,
            )

    def _draw_selection_checkbox(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        box_x: float,
        box_y: float,
        box_size: float,
        state: str,
        *,
        disabled: bool = False,
    ):
        # 行选择复选框与独立 Checkbox 组件同源（antd rowSelection 直接渲染 Checkbox）：
        # 常态 / 禁用边框同为 colorBorder，禁用底 colorBgContainerDisabled，
        # 禁用勾选标记 colorTextDisabled；暗色主题不再用纯白方块。
        table_tokens = resolve_component_tokens("Table", getattr(self, "_size", ComponentSize.MEDIUM))
        paint_checkbox(
            context,
            box_x,
            box_y,
            box_size,
            checked=state == "all",
            indeterminate=state == "partial",
            disabled=disabled,
            radius=float(table_tokens["selection_check_radius"]),
        )

    # ===== 用户数据 checkbox 列 =====

    def get_visible_columns(self: "VirtualTableHost") -> List:
        """获取可见用户列（不含 row_selection / row_series_number 内部列）"""
        return [
            col
            for col in self._columns
            if col.visible
            and not self._is_selection_column(col)
            and not self._is_row_series_column(col)
        ]

    def _is_cell_selected(self: "VirtualTableHost", row: int, col: int) -> bool:
        """判断单元格所在行是否被 row_selection 选中。"""
        key = self._row_key_at(row)
        return key is not None and key in self._selected_keys

    def _update_checkbox_count_cache(
        self: "VirtualTableHost", col_key: str, old_val: Any, new_val: Any
    ) -> None:
        """单元格写入后增量维护 checkbox 列计数缓存（仅已缓存列）。"""
        cached = self._checkbox_counts_cache.get(col_key)
        if cached is None:
            return
        old_checked = bool(old_val)
        new_checked = bool(new_val)
        if old_checked == new_checked:
            return
        checked, total = cached
        self._checkbox_counts_cache[col_key] = (
            checked + (1 if new_checked else -1),
            total,
        )

    def _get_checkbox_col_state(self: "VirtualTableHost", col: TableColumn) -> Tuple[int, int]:
        """获取 checkbox 列的选择状态（带缓存，O(1) 命中）

        Returns:
            (checked_count, total_count)
        """
        total = self._get_total_row_count()
        # 结构签名：数据 / 排序 / 构建器 / 列定义变化时失效。
        # 单元格写入由 ``_update_checkbox_count_cache`` 增量维护，不再因
        # 内容版本变化而整表重扫（20 万行时每次编辑会阻塞 ~80ms）。
        sig = (
            total,
            id(self._data),
            len(self._sorted_indices) if self._sorted_indices is not None else -1,
            id(self._row_builder),
            id(self._columns),
        )
        if self._checkbox_cache_signature != sig:
            self._checkbox_counts_cache.clear()
            self._checkbox_cache_signature = sig
        cached = self._checkbox_counts_cache.get(col.key)
        if cached is not None:
            return cached
        if (
            not getattr(self, "_tree_active", False)
            and self._row_builder is None
            and self._sorted_indices is None
            and total == len(self._data)
        ):
            field = col.data_index
            checked = sum(1 for rd in self._data if rd is not None and rd.get(field))
        else:
            checked = sum(
                1
                for i in range(total)
                if (rd := self._get_row_data(i)) is not None and rd.get(col.data_index)
            )
        result = (checked, total)
        self._checkbox_counts_cache[col.key] = result
        return result

    def _render_header_checkbox(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        col: TableColumn,
        cx: float,
        header_y: float,
        col_width: float,
        row_height: float,
    ):
        """渲染用户数据 checkbox 列的表头全选复选框"""
        checked_count, total = self._get_checkbox_col_state(col)
        box_size = checkbox_metrics(ComponentSize.MEDIUM)["box_size"]
        box_x = cx + (col_width - box_size) / 2
        box_y = header_y + (row_height - box_size) / 2
        table_tokens = resolve_component_tokens("Table", self._size)
        state = "all" if (checked_count == total and total > 0) else ("partial" if checked_count > 0 else "none")
        paint_checkbox(
            context,
            box_x,
            box_y,
            box_size,
            checked=state == "all",
            indeterminate=state == "partial",
            disabled=bool(getattr(self, "disabled", False)),
            radius=float(table_tokens["selection_check_radius"]),
        )

    def _toggle_checkbox_all(self: "VirtualTableHost", col: TableColumn):
        """用户数据 checkbox 列的表头点击：全选或全不选（作为单个原子编辑动作记录）。

        批量写入直接改数据并统一失效缓存，不再逐格走 ``set_cell_value``
        （20 万行时逐格清缓存 + ``request_layout`` 会阻塞数百 ms）。
        """
        checked_count, total = self._get_checkbox_col_state(col)
        # 如果全部选中则取消全选，否则全选
        new_val = checked_count < total
        field = col.data_index
        tree_active = bool(getattr(self, "_tree_active", False))
        use_direct = (
            not tree_active
            and self._row_builder is None
            and self._sorted_indices is None
            and total == len(self._data)
        )
        row_key_col = self._row_key
        batch_entries: List[Dict[str, Any]] = []
        changed_rows: List[int] = []
        count_delta = 0
        for i in range(total):
            row_data = self._data[i] if use_direct else self._get_row_data(i)
            if row_data is None:
                continue
            old_val = row_data.get(field, False)
            if old_val == new_val:
                continue
            if use_direct:
                row_data[field] = new_val
                row_key = row_data.get(row_key_col) if row_key_col else i
            elif tree_active:
                row_data[field] = new_val
                row_key = self._get_row_key(i)
            else:
                data_idx = self._resolve_row_index(i)
                if self._data and 0 <= data_idx < len(self._data):
                    self._data[data_idx][field] = new_val
                row_key = self._get_row_key(data_idx)
            batch_entries.append(
                {
                    "row_key": row_key,
                    "col_key": col.key,
                    "old_value": old_val,
                    "new_value": new_val,
                }
            )
            changed_rows.append(i)
            if bool(old_val) != bool(new_val):
                count_delta += 1 if new_val else -1
        cached_state = self._checkbox_counts_cache.get(col.key)
        if cached_state is not None and count_delta:
            self._checkbox_counts_cache[col.key] = (
                max(0, cached_state[0] + count_delta),
                cached_state[1],
            )
        if batch_entries:
            self._edit_history.append({"batch": batch_entries})
            self._redo_history.clear()
        if changed_rows:
            self._invalidate_content_cache()
            self._invalidate_row_heights_rows(changed_rows)
            self.request_layout()
        self.request_repaint()
