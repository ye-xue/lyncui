"""Table 虚拟滚动数据表格组件包。

模块拆分（参考 VTable 架构）:
  - table.py: Table 主类（Mixin 组装 + 生命周期）
  - column.py: TableColumn 列定义
  - data/: 数据 CRUD / 排序 / 剪贴板 Mixin
  - interaction/: 选择 / 编辑 / 事件处理 Mixin
  - render/: 渲染入口 / 单元格渲染 / 主题缓存 Mixin

设计参考: https://visactor.com/vtable
"""

from ...enums import SortOrder as SortOrder  # noqa: F401
from .column import TableColumn  # noqa: F401
from .data import (  # noqa: F401
    VirtualTableClipboardMixin,
    VirtualTableDataMixin,
    VirtualTableSortMixin,
    _sort_key_safe,
)
from .interaction import (  # noqa: F401
    VirtualTableEditMixin,
    VirtualTableEventsMixin,
    VirtualTableSelectionMixin,
)
from .render import (  # noqa: F401
    VirtualTableCellsMixin,
    VirtualTableRenderMixin,
)
from .render.theme_cache import ThemeCacheMixin  # noqa: F401
from .row_selection import TableRowSelection as TableRowSelection  # noqa: F401
from .row_series_number import TableRowSeriesNumber as TableRowSeriesNumber  # noqa: F401
from .table import Table as Table
