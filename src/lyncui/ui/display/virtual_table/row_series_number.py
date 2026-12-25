"""Table 行序号列配置（对齐 VTable ``rowSeriesNumber``）。

行序号列是表格自建的内部列（不出现在 ``table.columns`` 中），显示 1 起的
显示行号；``cell_type`` 为 ``checkbox`` / ``radio`` 时该列承载行选择：

- ``cell_type="checkbox"``：多选，``header_type="checkbox"``（默认）时表头
  提供全选 / 半选；
- ``cell_type="radio"``：单选，表头不绘制选择框。

文本模式下 ``format(row_idx, row_data)`` 可自定义显示内容（默认 ``row_idx + 1``）。
"""

from typing import Any, Callable, Dict, Mapping, Optional, Union

__all__ = ["TableRowSeriesNumber"]

_SELECTION_TYPES = ("checkbox", "radio")
_KNOWN_FIELDS = {
    "width",
    "title",
    "field",
    "format",
    "cell_type",
    "header_type",
    "style",
    "header_style",
    "icon",
    "header_icon",
    "disable_column_resize",
    "on_change",
    "check_strictly",
}


class TableRowSeriesNumber:
    """行序号列配置。

    Args:
        width: 列宽（默认 60）
        title: 列标题（默认空）
        field: 显示记录字段而非行号（format 优先）
        format: 格式化回调 ``(row_idx, row_data) -> Any``
        cell_type: ``None`` / ``"text"`` / ``"checkbox"`` / ``"radio"``
        header_type: ``None`` / ``"text"`` / ``"checkbox"``；
            ``cell_type="checkbox"`` 时默认 ``"checkbox"``
        style: 单元格文字样式 dict 或 ``(row_idx, row_data) -> dict``（支持 color）
        header_style: 表头文字样式 dict 或零参回调
        icon: 单元格图标（文本字形，绘制在行号/选择框旁）
        header_icon: 表头图标（文本字形，拼在标题前）
        disable_column_resize: 是否禁止列宽调整
        on_change: 承载行选择时的变化回调 ``(keys, rows)``
        check_strictly: 承载行选择时的父子级联设置（树形模式）
    """

    def __init__(
        self,
        *,
        width: float = 60.0,
        title: str = "",
        field: Optional[str] = None,
        format: Optional[Callable[[int, Dict], Any]] = None,
        cell_type: Optional[str] = None,
        header_type: Optional[str] = None,
        style: Optional[Union[Dict, Callable[[int, Dict], Dict]]] = None,
        header_style: Optional[Union[Dict, Callable[[], Dict]]] = None,
        icon: Optional[str] = None,
        header_icon: Optional[str] = None,
        disable_column_resize: bool = False,
        on_change: Optional[Callable[[Any, Any], None]] = None,
        check_strictly: bool = True,
    ):
        if isinstance(width, bool) or not isinstance(width, (int, float)) or width <= 0:
            raise ValueError(f"row_series_number.width 必须是大于 0 的数字，收到 {width!r}")
        normalized_cell = "" if cell_type is None else str(cell_type).strip().lower()
        if normalized_cell in ("", "text", "sequence"):
            normalized_cell = ""
        elif normalized_cell not in _SELECTION_TYPES:
            raise ValueError(
                f"row_series_number.cell_type 只支持 text / checkbox / radio，收到 {cell_type!r}"
            )
        normalized_header = "" if header_type is None else str(header_type).strip().lower()
        if normalized_header in ("", "text"):
            normalized_header = ""
        elif normalized_header not in ("checkbox",):
            raise ValueError(
                f"row_series_number.header_type 只支持 text / checkbox，收到 {header_type!r}"
            )
        if normalized_header == "checkbox" and normalized_cell != "checkbox":
            raise ValueError("row_series_number.header_type='checkbox' 需要 cell_type='checkbox'")
        if format is not None and not callable(format):
            raise TypeError("row_series_number.format 必须可调用")
        if on_change is not None and not callable(on_change):
            raise TypeError("row_series_number.on_change 必须可调用")
        self.width = float(width)
        self.title = str(title)
        self.field = None if field is None else str(field)
        self.format = format
        self.cell_type = normalized_cell
        # header_type 显式传 "text" 时必须保留为空（关闭表头全选），
        # 不能再用 `or` 回退到 checkbox —— 否则用户无法关闭表头复选框。
        if header_type is None:
            resolved_header = "checkbox" if normalized_cell == "checkbox" else ""
        else:
            resolved_header = normalized_header
        self.header_type = resolved_header
        self.style = style
        self.header_style = header_style
        self.icon = "" if icon is None else str(icon)
        self.header_icon = "" if header_icon is None else str(header_icon)
        self.disable_column_resize = bool(disable_column_resize)
        self.on_change = on_change
        self.check_strictly = bool(check_strictly)
        if style is not None and not isinstance(style, dict) and not callable(style):
            raise TypeError("row_series_number.style 必须是 dict 或可调用对象")
        if (
            header_style is not None
            and not isinstance(header_style, dict)
            and not callable(header_style)
        ):
            raise TypeError("row_series_number.header_style 必须是 dict 或可调用对象")

    @property
    def selection_type(self) -> Optional[str]:
        """承载行选择时的选择类型（未承载返回 None）。"""
        return self.cell_type or None

    def display_value(self, row_idx: int, row_data: Optional[Dict]) -> str:
        if self.format is not None:
            try:
                return str(self.format(row_idx, row_data or {}))
            except Exception:
                pass
        if self.field is not None and row_data is not None:
            value = row_data.get(self.field)
            return "" if value is None else str(value)
        return str(row_idx + 1)

    def resolve_style(self, row_idx: int, row_data: Optional[Dict]) -> Dict:
        style = self.style
        if callable(style):
            try:
                style = style(row_idx, row_data or {})
            except Exception:
                style = None
        return style if isinstance(style, dict) else {}

    def resolve_header_style(self) -> Dict:
        style = self.header_style
        if callable(style):
            try:
                style = style()
            except Exception:
                style = None
        return style if isinstance(style, dict) else {}

    @classmethod
    def from_value(
        cls, value: Optional[Union[bool, "TableRowSeriesNumber", Mapping[str, Any]]]
    ) -> Optional["TableRowSeriesNumber"]:
        if value is None or value is False:
            return None
        if isinstance(value, cls):
            return value
        if value is True:
            return cls()
        if isinstance(value, Mapping):
            data = dict(value)
            # VTable 使用 camelCase：兼容两种写法，内部统一 snake_case
            for camel, snake in (
                ("cellType", "cell_type"),
                ("headerType", "header_type"),
                ("headerStyle", "header_style"),
                ("headerIcon", "header_icon"),
                ("disableColumnResize", "disable_column_resize"),
            ):
                if camel in data:
                    data.setdefault(snake, data.pop(camel))
            if "dragOrder" in data or "drag_order" in data:
                raise ValueError("row_series_number.drag_order 尚未实现（行拖拽排序为 P1 能力）")
            unknown = set(data) - _KNOWN_FIELDS
            if unknown:
                raise ValueError(
                    f"row_series_number 不支持键 {sorted(unknown)}，可用: {sorted(_KNOWN_FIELDS)}"
                )
            return cls(**data)
        raise TypeError(
            f"row_series_number 必须是 bool / dict / TableRowSeriesNumber / None，收到 {type(value).__name__}"
        )
