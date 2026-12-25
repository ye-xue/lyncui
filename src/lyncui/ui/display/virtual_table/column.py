"""Table 列定义

``data_index`` 是数据字段（当前仅支持平面字符串字段）；``key`` 是列身份，
省略时使用 ``data_index``。排序/列宽等状态按列身份 key 记录。
"""

import math
from typing import Any, Callable, Dict, Optional, Union, cast

from ...core import Component
from ...enums import (
    TableCellType,
    TableColumnAlign,
    TableColumnWidthMode,
)


class TableColumn:
    """表格列定义。"""

    editable: bool
    sorter: Union[bool, Callable[[Dict, Dict], int]]
    visible: bool
    # 类级注解：仅 __init__ 赋值的属性在跨模块 TYPE_CHECKING 场景下 mypy 无法推断
    render: Optional[Callable[[Any, Dict, int], Any]]

    def __init__(
        self,
        data_index: str,
        title: str,
        key: Optional[str] = None,
        width: Optional[float] = None,
        width_mode: Union[TableColumnWidthMode, str] = TableColumnWidthMode.FIXED,
        min_width: Optional[float] = None,
        max_width: Optional[float] = None,
        align: Union[TableColumnAlign, str] = TableColumnAlign.LEFT,
        sorter: Union[bool, Callable[[Dict, Dict], int]] = False,
        cell_type: Optional[Union["TableCellType", str]] = None,
        render: Optional[Callable[[Any, Dict, int], Any]] = None,
        cell_style: Optional[Callable[[Any, Dict, int], Dict]] = None,
        resizable: bool = True,
        visible: bool = True,
        editable: bool = False,
        editor: str = "text",
        validator: Optional[Callable[[Any, Dict, int], Union[bool, str]]] = None,
        draggable: bool = False,
        conditional_format: Optional[Dict] = None,
        thousands: bool = False,
        precision: Optional[int] = None,
    ) -> None:
        """
        Args:
            data_index: 数据字段名（当前仅支持平面字符串字段）
            title: 列标题
            key: 列身份（省略时使用 data_index）
            width: 列宽
            width_mode: 列宽模式 fixed/auto/min/max
            min_width: 最小宽度约束
            max_width: 最大宽度约束
            align: 对齐方式 left/center/right
            sorter: True 使用内置排序；callable 为 (record_a, record_b) -> int 比较器
            cell_type: 单元格类型 text/link/progress/checkbox/radio/sequence/image
            render: 单元格渲染 (value, record, index) -> str/Component/样式字典
            cell_style: 原生样式字典回调 (value, record, index) -> dict；支持键：
                color / bg_color / border_color（颜色，语义 token 或颜色字面量）、
                font_size / font_weight（数值）、italic / underline / strikeout（bool）、
                align（TableColumnAlign / 字符串）、border_width / border_radius（非负数值）；
                非法值只告警并忽略，不中断绘制
            resizable: 是否允许手动调整列宽
            visible: 列是否可见
            editable: 单元格是否可编辑
            editor: 编辑器类型 text/number/date
            validator: 校验函数
            draggable: 是否允许拖拽列标题
            conditional_format: 条件格式化配置
            thousands: 数值列是否显示千分位（默认 False，纯文本零变化）
            precision: 数值列固定小数位（None = 保留原值精度）；设置后按 ``f"{n:,.p f}"`` 格式化
        """
        self.data_index = data_index
        self.key = key or data_index
        self.title = title
        self.width = width
        self.width_mode = cast(TableColumnWidthMode, width_mode)
        self.min_width = min_width
        self.max_width = max_width
        self.align = cast(TableColumnAlign, align)
        self.sorter = sorter
        self.cell_type = cell_type
        self.render = render
        self.cell_style = cell_style
        self.resizable = resizable
        self.visible = visible
        self.editable = editable
        self.editor = editor
        self.validator = validator
        self.draggable = draggable
        self.conditional_format = conditional_format
        self.thousands = bool(thousands)
        self.precision = None if precision is None else max(0, int(precision))

    @property
    def align(self) -> TableColumnAlign:
        return self._align

    @align.setter
    def align(self, value: Union[TableColumnAlign, str]):
        self._align = Component.convert_enum(value, TableColumnAlign)

    @property
    def width_mode(self) -> TableColumnWidthMode:
        return self._width_mode

    @width_mode.setter
    def width_mode(self, value: Union[TableColumnWidthMode, str]):
        self._width_mode = Component.convert_enum(value, TableColumnWidthMode)

    @property
    def cell_type(self):
        return self._cell_type

    @cell_type.setter
    def cell_type(self, value):
        from ...enums import TableCellType

        self._cell_type = TableCellType.TEXT if value is None else Component.convert_enum(value, TableCellType)

    def format_value(self, value: Any, row_data: Dict, row_idx: int) -> str:
        """文本格式化入口：``render`` 返回字符串时使用，其余结果由渲染层消费。

        数值列可选用 ``thousands`` / ``precision``（与 Chart / Statistic 的数字
        口径一致，GUIDE_design §3.5）；非数值、布尔与 NaN / inf 保持 ``str()``。
        """
        if self.render is not None:
            result = self.render(value, row_data, row_idx)
            return result if isinstance(result, str) else ""
        if value is None:
            return ""
        if (
            (self.thousands or self.precision is not None)
            and isinstance(value, (int, float))
            and not isinstance(value, bool)
        ):
            number = float(value)
            if math.isfinite(number):
                if self.precision is not None:
                    spec = f",.{self.precision}f" if self.thousands else f".{self.precision}f"
                    return format(number, spec)
                if self.thousands:
                    # 保留原值精度，只补千分位（避免 1.5 被四舍五入成 2）
                    return format(number, ",")
        return str(value)
