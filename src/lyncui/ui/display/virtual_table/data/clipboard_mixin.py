"""VirtualTable 剪贴板 Mixin

从原 __init__.py 拆分而来。负责：
- 复制选中内容到剪贴板（行/单元格模式）
- 从剪贴板粘贴（批量填充可编辑单元格）

参考 VTable 的剪贴板交互：复制时按 Tab 分隔列、换行分隔行，
粘贴时解析 Tab/换行还原为行列，仅写入 editable=True 的列。

VT14：TSV 编解码统一走 ``csv`` 模块（QUOTE_MINIMAL），支持字段内的
制表符 / 换行 / 引号与 ``\\r\\n``；复制与粘贴共用同一份「可见列序号序列」，
隐藏列不再让粘贴写错列。
"""

import csv
import io
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from .....core.logger import logger

if TYPE_CHECKING:
    from .._typing import VirtualTableHost


def _tsv_encode(matrix: List[List[str]]) -> str:
    """矩阵 → TSV 文本（字段内 Tab / 换行 / 引号由 csv 规则转义）。

    末尾恰好去掉一个换行：单行单列复制保持与旧实现一致的裸值语义，
    csv.reader 仍能正确还原多行矩阵。
    """
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerows(matrix)
    text = buf.getvalue()
    text = text[:-1] if text.endswith("\n") else text
    # csv 会把「单个空字段」写成 `""`：复制空单元格应得到空串（与显示一致）
    if text == '""':
        return ""
    return text


def _tsv_decode(text: str) -> List[List[str]]:
    """TSV 文本 → 矩阵（处理引号包裹、字段内换行与 ``\\r\\n``）"""
    return [list(row) for row in csv.reader(io.StringIO(text, newline=""), delimiter="\t") if row]


class VirtualTableClipboardMixin:
    """剪贴板 + CSV mixin for VirtualTable"""

    _clipboard: Optional[str]

    def _writable_col_indices(self: "VirtualTableHost") -> List[int]:
        """可复制 / 可写的用户列序号（跳过 row_selection 自建选择列）。"""
        return [
            i
            for i, col in enumerate(self._columns)
            if col.visible and not self._is_selection_column(col)
        ]

    def _copy_selection(self: "VirtualTableHost"):
        """复制选中内容到剪贴板（同步到系统剪贴板）"""
        matrix: List[List[str]] = []
        rows = self.get_selected_rows()
        if rows:
            cols = self._writable_col_indices()
            for row_idx in rows:
                row_data = self._get_row_data(row_idx)
                if row_data:
                    # None 复制为空串（与单元格显示一致），避免粘贴后把 "None" 写回数据
                    matrix.append(
                        [
                            "" if row_data.get(self._columns[i].data_index) is None
                            else str(row_data.get(self._columns[i].data_index, ""))
                            for i in cols
                        ]
                    )
        elif self._focused_cell is not None:
            row, col = self._focused_cell
            row_data = self._get_row_data(row)
            if row_data and col < len(self._columns) and not self._is_selection_column(
                self._columns[col]
            ):
                value = row_data.get(self._columns[col].data_index)
                matrix = [["" if value is None else str(value)]]
        if not matrix:
            return
        self._clipboard = _tsv_encode(matrix)
        # 同步到系统剪贴板
        from .....platform import get_system

        try:
            get_system().clipboard.set_text(self._clipboard)
        except Exception as e:
            logger.debug(f"系统剪贴板写入失败，使用内部缓存: {e}")

    def _paste_clipboard(self: "VirtualTableHost"):
        """从剪贴板粘贴（优先读取系统剪贴板，回退到内部缓存）"""
        # 优先尝试系统剪贴板
        from .....platform import get_system

        sys_text = None
        try:
            sys_text = get_system().clipboard.get_text()
        except Exception as e:
            logger.debug(f"系统剪贴板读取失败: {e}")
        # 系统剪贴板有内容则使用，否则回退到内部缓存
        clipboard_text = sys_text if sys_text else self._clipboard
        if not clipboard_text or self._focused_cell is None:
            return
        row, col = self._focused_cell
        matrix = _tsv_decode(clipboard_text)
        # 统一列口径：从焦点列开始的可见用户列序列（跳过隐藏列与选择列），而非 col + c_offset
        visible = self._writable_col_indices()
        start = next((k for k, i in enumerate(visible) if i >= col), len(visible))
        col_indices = visible[start:]

        # VT18：先按当前映射物化写入计划与历史条目，避免循环中显示映射漂移。
        # VT10：整次粘贴是一个原子撤销动作，只入栈一次 {"batch": [...]}。
        batch_entries: List[Dict] = []
        plan: List[Tuple[int, int, str, str, Any]] = []
        for r_offset, line in enumerate(matrix):
            target_row = row + r_offset
            if target_row >= self._get_total_row_count():
                break
            row_data = self._get_row_data(target_row)
            if not row_data:
                continue
            for c_offset, cell_value in enumerate(line):
                if c_offset >= len(col_indices):
                    break
                target_col = col_indices[c_offset]
                col_def = self._columns[target_col]
                if not col_def.editable:
                    continue
                data_idx = self._resolve_row_index(target_row)
                row_key = self._get_row_key(data_idx)
                old_value = row_data.get(col_def.data_index)
                # 校验 + 类型转换（复用编辑器逻辑）
                ok, converted_value, _err = self._validate_cell_input(col_def, cell_value, row_data, target_row)
                if not ok:
                    continue
                # 收集到本次粘贴的批量条目（不逐格入栈）
                batch_entries.append(
                    {
                        "row_key": row_key,
                        "col_key": col_def.key,
                        "old_value": old_value,
                        "new_value": converted_value,
                    }
                )
                plan.append((target_row, data_idx, col_def.data_index, col_def.key, converted_value))

        # 统一写入：直接改底层数据后一次性失效缓存，避免逐格 set_cell_value
        tree_active = bool(getattr(self, "_tree_active", False))
        dirty_rows: List[int] = []
        sort_affected = False
        for target_row, data_idx, field, col_key, converted_value in plan:
            if tree_active:
                row_data = self._get_row_data(target_row)
                if row_data is None:
                    continue
                old_val = row_data.get(field)
                row_data[field] = converted_value
            else:
                if not self._data or not (0 <= data_idx < len(self._data)):
                    continue
                old_val = self._data[data_idx].get(field)
                self._data[data_idx][field] = converted_value
            self._update_checkbox_count_cache(col_key, old_val, converted_value)
            dirty_rows.append(target_row)
            if self._sort_affected_by(col_key=col_key, field=field):
                sort_affected = True
        if batch_entries:
            self._edit_history.append({"batch": batch_entries})
            self._redo_history.clear()
        if plan:
            # 末尾统一重算排序 / 缓存 / 布局
            if sort_affected:
                self._invalidate_sort()
            self._invalidate_content_cache()
            self._invalidate_row_heights_rows(dirty_rows)
            self.request_layout()
            self.request_repaint()
