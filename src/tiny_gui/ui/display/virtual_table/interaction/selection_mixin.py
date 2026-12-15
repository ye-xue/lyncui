"""行选择 + checkbox mixin for VirtualTable（对齐 Ant Design ``rowSelection``）"""

from typing import TYPE_CHECKING, Any, List, Optional, Sequence, Set, Tuple

from .....core import Rect
from .....core.logger import logger
from .....platform.rendering import IGraphicsContext
from .....theme import theme_manager
from ...._color import resolve_style_color
from ...._metrics import checkbox_metrics, radio_metrics, resolve_component_tokens
from ....enums import ComponentSize
from ..column import TableColumn

if TYPE_CHECKING:
    from .._typing import VirtualTableHost


class VirtualTableSelectionMixin:
    """行选择 + checkbox mixin for VirtualTable"""

    # 宿主属性类型声明：缓存签名可为 None（尚未计算）
    _checkbox_cache_signature: Optional[Tuple[int, int, int, int]]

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
            self._apply_row_selection(self._ordered_keys(self._selected_keys | {key}))

    def deselect_row(self: "VirtualTableHost", display_index: int) -> None:
        """取消选中指定显示行。"""
        if self._row_selection is None:
            return
        key = self._row_key_at(display_index)
        if key is None:
            return
        self._apply_row_selection([k for k in self._ordered_keys(self._selected_keys) if k != key])

    def clear_selected(self: "VirtualTableHost") -> None:
        """清除所有选中行。"""
        self._apply_row_selection([])

    def get_selected_rows(self: "VirtualTableHost") -> List[int]:
        """获取选中的行索引列表（返回显示索引）"""
        result = []
        for display_idx in range(self._get_total_row_count()):
            key = self._row_key_at(display_idx)
            if key in self._selected_keys:
                result.append(display_idx)
        return result

    # ==================== 内部状态 ====================

    def _row_key_at(self: "VirtualTableHost", display_index: int) -> Any:
        data_idx = self._resolve_row_index(display_index)
        return self._get_row_key(data_idx)

    def _is_row_select_disabled(self: "VirtualTableHost", display_index: int) -> bool:
        selection = self._row_selection
        if selection is None:
            return True
        return selection.is_row_disabled(self._get_row_data(display_index))

    def _ordered_keys(self: "VirtualTableHost", keys: Set[Any]) -> List[Any]:
        """按数据顺序排列 key 列表（选择回调载荷稳定）。"""
        def sort_key(key: Any) -> Tuple[int, Any]:
            index = self._get_data_index_by_key(key)
            return (index if index >= 0 else 1 << 30, key)

        return sorted(keys, key=sort_key)

    def _apply_row_selection(self: "VirtualTableHost", keys: Sequence[Any]) -> None:
        """应用新的选择并按受控语义派发。"""
        selection = self._row_selection
        if selection is None:
            return
        ordered = self._ordered_keys(set(keys))
        if not selection.controlled:
            self._selected_keys = set(ordered)
            self.request_repaint()
        if selection.on_change is not None:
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
        self._apply_row_selection(self._ordered_keys(selected))

    def _selectable_row_keys(self: "VirtualTableHost") -> List[Any]:
        keys: List[Any] = []
        for display_idx in range(self._get_total_row_count()):
            if self._is_row_select_disabled(display_idx):
                continue
            key = self._row_key_at(display_idx)
            if key is not None:
                keys.append(key)
        return keys

    def _toggle_select_all(self: "VirtualTableHost") -> None:
        """表头全选 / 全不选（radio 无表头选择框）。"""
        selection = self._row_selection
        if selection is None or selection.is_radio:
            return
        selectable = self._selectable_row_keys()
        if not selectable:
            return
        selected = set(self._selected_keys)
        if all(key in selected for key in selectable):
            for key in selectable:
                selected.discard(key)
        else:
            selected.update(selectable)
        self._apply_row_selection(self._ordered_keys(selected))

    def _selection_check_state(self: "VirtualTableHost") -> str:
        """表头选择框状态：none / partial / all。"""
        selectable = self._selectable_row_keys()
        if not selectable:
            return "none"
        checked = sum(1 for key in selectable if key in self._selected_keys)
        if checked == 0:
            return "none"
        if checked == len(selectable):
            return "all"
        return "partial"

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
            tokens = resolve_component_tokens("Radio", ComponentSize.MEDIUM)
            size = radio_metrics(ComponentSize.MEDIUM)["dot_size"]
            box_x = cx + (col_width - size) / 2
            box_y = row_y + (cell_height - size) / 2
            if disabled:
                fill_color = tokens["disabled_bg"]
                border_color = tokens["disabled_border"]
                dot_color = tokens["disabled_dot"]
            elif checked:
                fill_color = tokens["checked_bg"]
                border_color = tokens["checked_bg"]
                dot_color = tokens["dot"]
            else:
                fill_color = tokens["bg"]
                border_color = tokens["border"]
                dot_color = tokens["dot"]
            context.draw_rectangle(
                Rect(box_x, box_y, size, size),
                fill_color=fill_color,
                border_color=border_color,
                border_width=float(tokens["border_width"]),
                radius=size / 2,
            )
            if checked:
                inner_size = size - 6
                context.draw_rectangle(
                    Rect(box_x + 3, box_y + 3, inner_size, inner_size),
                    fill_color=dot_color,
                    radius=inner_size / 2,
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
        tokens = resolve_component_tokens("Checkbox", ComponentSize.MEDIUM)
        if disabled:
            fill_color = tokens["disabled_bg"]
            border_color = tokens["disabled_border"]
            mark_color = tokens["disabled_mark"]
            active_fill = fill_color
        else:
            fill_color = tokens["bg"]
            border_color = tokens["border"]
            mark_color = tokens["check_mark"]
            active_fill = tokens["checked_bg"]

        theme = theme_manager.current_theme
        if state == "all":
            context.draw_rectangle(
                Rect(box_x, box_y, box_size, box_size),
                fill_color=active_fill,
                radius=theme.border_radius_sm,
            )
            s = 3
            mid_x = box_x + box_size / 2
            mid_y = box_y + box_size / 2
            context.draw_line(mid_x - s, mid_y, mid_x - 1, mid_y + s, mark_color, 2)
            context.draw_line(mid_x - 1, mid_y + s, mid_x + s, mid_y - s + 1, mark_color, 2)
        elif state == "partial":
            context.draw_rectangle(
                Rect(box_x, box_y, box_size, box_size),
                fill_color=active_fill,
                radius=theme.border_radius_sm,
            )
            mid_y = box_y + box_size / 2
            context.draw_line(box_x + 4, mid_y, box_x + box_size - 4, mid_y, mark_color, 2)
        else:
            context.draw_rectangle(
                Rect(box_x, box_y, box_size, box_size),
                fill_color=fill_color,
                border_color=border_color,
                border_width=float(tokens["border_width"]),
                radius=theme.border_radius_sm,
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

    def _get_checkbox_col_state(self: "VirtualTableHost", col: TableColumn) -> Tuple[int, int]:
        """获取 checkbox 列的选择状态（带缓存，O(1) 命中）

        Returns:
            (checked_count, total_count)
        """
        total = self._get_total_row_count()
        # 签名：数据行数 + 数据对象 id + 排序状态 + 内容版本（任一变化则失效）。
        # 编辑提交 / 撤销重做直接写 _data，只有内容版本能识别（P2）。
        sig = (
            total,
            id(self._data),
            len(self._sorted_indices) if self._sorted_indices is not None else -1,
            self._content_version,
        )
        if self._checkbox_cache_signature != sig or col.key not in self._checkbox_counts_cache:
            # 重算该列
            checked = sum(1 for i in range(total) if (rd := self._get_row_data(i)) is not None and rd.get(col.data_index))
            # 整体签名变化时清空全部列缓存
            if self._checkbox_cache_signature != sig:
                self._checkbox_counts_cache.clear()
                self._checkbox_cache_signature = sig
            self._checkbox_counts_cache[col.key] = (checked, total)
        return self._checkbox_counts_cache[col.key]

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

        border_color = self._tokens()["border"]
        primary_color = theme_manager.current_theme.primary
        white_color = theme_manager.current_theme.white
        radius = float(resolve_component_tokens("Table", self._size)["selection_check_radius"])

        if checked_count == total and total > 0:
            # 全选：填充 + 勾选
            context.draw_rectangle(
                Rect(box_x, box_y, box_size, box_size), fill_color=primary_color, radius=radius
            )
            # 勾选标记（使用线条绘制，与数据单元格保持一致，确保居中）
            s = 3
            mid_x = box_x + box_size / 2
            mid_y = box_y + box_size / 2
            context.draw_line(mid_x - s, mid_y, mid_x - 1, mid_y + s, white_color, 2)
            context.draw_line(mid_x - 1, mid_y + s, mid_x + s, mid_y - s + 1, white_color, 2)
        elif checked_count > 0:
            # 部分选中：填充 + 横线
            context.draw_rectangle(
                Rect(box_x, box_y, box_size, box_size), fill_color=primary_color, radius=radius
            )
            mid_y = box_y + box_size / 2
            context.draw_line(
                box_x + 4,
                mid_y,
                box_x + box_size - 4,
                mid_y,
                white_color,
                2,
            )
        else:
            # 全未选：边框
            context.draw_rectangle(
                Rect(box_x, box_y, box_size, box_size),
                fill_color=white_color,
                border_color=border_color,
                border_width=theme_manager.current_theme.line_width,
                radius=radius,
            )

    def _toggle_checkbox_all(self: "VirtualTableHost", col: TableColumn):
        """用户数据 checkbox 列的表头点击：全选或全不选（作为单个原子编辑动作记录）"""
        checked_count, total = self._get_checkbox_col_state(col)
        # 如果全部选中则取消全选，否则全选
        new_val = checked_count < total
        col_idx = self._columns.index(col)  # 循环外预计算，避免 O(n) 重复查找
        batch_entries = []
        for i in range(self._get_total_row_count()):
            row_data = self._get_row_data(i)
            if row_data is not None:
                old_val = row_data.get(col.data_index, False)
                if old_val != new_val:
                    self.set_cell_value(col_idx, i, new_val, _suppress_repaint=True)
                    data_idx = self._resolve_row_index(i)
                    batch_entries.append(
                        {
                            "row_key": self._get_row_key(data_idx),
                            "col_key": col.key,
                            "old_value": old_val,
                            "new_value": new_val,
                        }
                    )
        if batch_entries:
            self._edit_history.append({"batch": batch_entries})
            self._redo_history.clear()
        self.request_repaint()
