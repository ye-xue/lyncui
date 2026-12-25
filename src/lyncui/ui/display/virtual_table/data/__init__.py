"""VirtualTable 数据层包

包含数据 CRUD、排序、筛选、剪贴板等 Mixin。
参考 VTable 的 data/ 模块拆分：DataSource/CachedDataSource 负责数据管理，
排序/筛选逻辑独立维护索引映射。

子模块：
  - data_mixin.py: VirtualTableDataMixin（数据 CRUD + key 索引 + 行索引映射）
  - sort_mixin.py: VirtualTableSortMixin（多列排序 + 三态切换）
  - clipboard_mixin.py: VirtualTableClipboardMixin（剪贴板复制 / 粘贴）
"""

from .clipboard_mixin import VirtualTableClipboardMixin
from .data_mixin import VirtualTableDataMixin
from .sort_mixin import VirtualTableSortMixin, _sort_key_safe
from .tree_mixin import VirtualTableTreeMixin

__all__ = [
    "VirtualTableDataMixin",
    "VirtualTableSortMixin",
    "_sort_key_safe",
    "VirtualTableClipboardMixin",
    "VirtualTableTreeMixin",
]
