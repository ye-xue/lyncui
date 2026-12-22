"""VirtualTable 排序 Mixin

从原 __init__.py 拆分而来。负责：
- 多列排序状态管理（_sort_states）
- 三态切换（asc → desc → 取消）
- 排序索引映射生成（_sorted_indices）
- 自定义排序函数支持（col.sorter 为 callable 时）

参考 VTable 的排序逻辑：排序不修改原始数据顺序，
而是生成 sorted_indices 映射，渲染时通过映射访问。
"""

from functools import cmp_to_key
from typing import TYPE_CHECKING, Callable, Dict, List, Optional

from .....core.logger import logger


def _sort_key_safe(val):
    """排序安全包装器，处理 None、数字、字符串的混合类型比较

    返回元组 (类型优先级, 排序键)，利用 Python 元组比较保证：
    - None 始终排在最后
    - 数字按数值大小排序
    - 字符串按字典序排序
    - 不同类型间不抛 TypeError
    """
    if val is None:
        return (2, "")  # None 排最后
    if isinstance(val, bool):
        return (0, float(val))
    if isinstance(val, (int, float)):
        return (0, float(val))  # 数字同类型优先级，按数值排序
    return (1, str(val))  # 字符串次优先级，按字典序


if TYPE_CHECKING:
    from .._typing import VirtualTableHost


class VirtualTableSortMixin:
    """排序 mixin for VirtualTable"""

    # 宿主属性类型声明：排序索引映射未排序时为 None
    _sorted_indices: Optional[List[int]]
    scroll_offset: float

    @property
    def sort_state(self: "VirtualTableHost") -> List[Dict]:
        """当前排序状态：[{'column_key', 'field', 'order'}, ...]。"""
        col_map = {c.key: c for c in self._columns}
        result = []
        for key, order in self._sort_states:
            col = col_map.get(key)
            result.append(
                {
                    "column_key": key,
                    "field": col.data_index if col is not None else key,
                    "order": order,
                }
            )
        return result

    @property
    def multiple_sort(self: "VirtualTableHost") -> bool:
        return self._multiple_sort

    @multiple_sort.setter
    def multiple_sort(self: "VirtualTableHost", value: bool):
        if self._multiple_sort != value:
            self._multiple_sort = value
            if not value:
                self._sort_states.clear()
                self._invalidate_sort()
            self.request_repaint()

    def _invalidate_sort(self: "VirtualTableHost"):
        """数据变更时使排序缓存失效"""
        self._sorted_indices = None
        self._invalidate_row_heights()
        if self._sort_states:
            self._apply_sort()

    def _sort_affected_by(
        self: "VirtualTableHost",
        col_key: Optional[str] = None,
        field: Optional[str] = None,
    ) -> bool:
        """编辑指定列/字段后排序结果是否可能变化。

        自定义比较器（callable sorter）可能依赖任意字段，保守返回 True；
        内置排序只在被编辑列就是排序键列（按 key 或 data_index）时变化。
        """
        if not self._sort_states:
            return False
        col_map = {c.key: c for c in self._columns}
        for sort_key, _order in self._sort_states:
            col_def = col_map.get(sort_key)
            if col_def is not None and callable(col_def.sorter) and not isinstance(col_def.sorter, bool):
                return True
            if col_key is not None and sort_key == col_key:
                return True
            sorted_field = col_def.data_index if col_def is not None else sort_key
            if field is not None and sorted_field == field:
                return True
        return False

    def _apply_sort(self: "VirtualTableHost"):
        """应用当前排序状态，生成排序索引映射"""
        # 排序改变内容采样顺序，AUTO/MAX 列宽需重算（VT9）
        self._invalidate_content_cache()
        if not self._sort_states:
            self._sorted_indices = None
            self._rebuild_display()
            return

        # 仅对 data 模式支持内置排序
        if not self._data:
            if self._row_count > 0 and self._row_builder is not None:
                logger.warning("排序在 row_builder 模式下不可用（数据按需构建，无法预排序）")
            self._sorted_indices = None
            self._rebuild_display()
            return

        n = len(self._data)
        self._sorted_indices = list(range(n))

        # 预构建 col_key -> col_def 映射，避免每行 O(n) 列查找
        col_map = {c.key: c for c in self._columns}

        # 多列排序：从最后一个排序条件开始（优先级最低），逐层排序
        for sort_key, sort_order in reversed(self._sort_states):
            col_def = col_map.get(sort_key)
            reverse = sort_order == "descend"

            # 自定义比较器：sorter 为 callable（且非 bool）时按 (record_a, record_b) -> int 使用
            if col_def and callable(col_def.sorter) and not isinstance(col_def.sorter, bool):
                sort_fn = col_def.sorter

                def _compare(i: int, j: int, _fn: Callable[[Dict, Dict], int] = sort_fn) -> int:
                    return _fn(self._data[i], self._data[j])

                self._sorted_indices.sort(key=cmp_to_key(_compare), reverse=reverse)
            else:
                # 内置排序按列字段（data_index）取值；列身份 key 只用于状态记录（F02）
                field = col_def.data_index if col_def is not None else sort_key
                self._sorted_indices.sort(
                    key=lambda i: _sort_key_safe(self._data[i].get(field, "")), reverse=reverse
                )

        # VT12：主键为 None 的行恒定后置（升序/降序皆然）。
        # reverse=True 会反转整个 (priority, key) 元组，_sort_key_safe 的
        # (2, "") 会被翻到最前；排序完成后做一次稳定分组，None 组内部保持
        # 其余排序键决定的相对顺序。
        primary_key = self._sort_states[0][0]
        primary_col = col_map.get(primary_key)
        primary_field = primary_col.data_index if primary_col is not None else primary_key
        non_none = [i for i in self._sorted_indices if self._data[i].get(primary_field, "") is not None]
        none_rows = [i for i in self._sorted_indices if self._data[i].get(primary_field, "") is None]
        self._sorted_indices = non_none + none_rows

        # 显示顺序变化：行高缓存 / 焦点 / 交互锚点统一失效
        self._rebuild_display()

    def _toggle_sort(self: "VirtualTableHost", col_key: str):
        """切换排序列的排序方向"""
        existing = None
        for i, (k, o) in enumerate(self._sort_states):
            if k == col_key:
                existing = i
                break

        if existing is not None:
            key, order = self._sort_states[existing]
            if order == "ascend":
                self._sort_states[existing] = (key, "descend")
            else:
                # 三态循环：ascend → descend → 取消
                self._sort_states.pop(existing)
        else:
            if not self._multiple_sort:
                self._sort_states.clear()
            self._sort_states.append((col_key, "ascend"))

        self._apply_sort()
        self.scroll_offset = 0.0
        self.request_layout()
        self.request_repaint()

        self._emit_table_change("sort")
