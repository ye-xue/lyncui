"""Table 行选择配置（对齐 Ant Design ``rowSelection``）。

字段使用 snake_case：``type`` / ``selected_row_keys`` / ``on_change`` /
``get_check_box_props`` / ``column_width``。``selected_row_keys`` 非 None 时为
受控模式（用户交互只触发 ``on_change``，由父层回写新配置）。
"""

from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Union

__all__ = ["TableRowSelection"]

_SELECTION_TYPES = ("checkbox", "radio")
_KNOWN_FIELDS = {
    "type",
    "selected_row_keys",
    "default_selected_row_keys",
    "on_change",
    "get_check_box_props",
    "column_width",
    "column_title",
    "check_strictly",
}


class TableRowSelection:
    """行选择配置。

    Args:
        type: ``"checkbox"``（多选，默认）或 ``"radio"``（单选）
        selected_row_keys: 受控选中行 key 列表（None = 非受控）
        default_selected_row_keys: 非受控初始选中行 key 列表
        on_change: 选择变化回调 ``(selected_keys, selected_rows)``
        get_check_box_props: 行级复选框属性回调 ``(record) -> {"disabled": bool}``
        column_width: 选择列宽度（None 使用默认 48）
        column_title: 选择列标题（默认空）
    """

    def __init__(
        self,
        *,
        type: str = "checkbox",
        selected_row_keys: Optional[Sequence[Any]] = None,
        default_selected_row_keys: Optional[Sequence[Any]] = None,
        on_change: Optional[Callable[[List[Any], List[Dict]], None]] = None,
        get_check_box_props: Optional[Callable[[Dict], Optional[Mapping[str, Any]]]] = None,
        column_width: Optional[Union[int, float]] = None,
        column_title: Optional[str] = None,
        check_strictly: bool = True,
    ):
        normalized_type = str(type).strip().lower()
        if normalized_type not in _SELECTION_TYPES:
            raise ValueError(f"row_selection.type 只支持 {list(_SELECTION_TYPES)}，收到 {type!r}")
        self.type = normalized_type
        self.selected_row_keys = (
            None if selected_row_keys is None else list(selected_row_keys)
        )
        self.default_selected_row_keys = (
            None if default_selected_row_keys is None else list(default_selected_row_keys)
        )
        if on_change is not None and not callable(on_change):
            raise TypeError("row_selection.on_change 必须是可调用对象")
        self.on_change = on_change
        if get_check_box_props is not None and not callable(get_check_box_props):
            raise TypeError("row_selection.get_check_box_props 必须是可调用对象")
        self.get_check_box_props = get_check_box_props
        if column_width is not None:
            if isinstance(column_width, bool) or not isinstance(column_width, (int, float)):
                raise TypeError("row_selection.column_width 必须是数字")
            if column_width <= 0:
                raise ValueError("row_selection.column_width 必须大于 0")
        self.column_width = None if column_width is None else float(column_width)
        self.column_title = "" if column_title is None else str(column_title)
        self.check_strictly = bool(check_strictly)

    # ==================== 派生 ====================

    @property
    def controlled(self) -> bool:
        return self.selected_row_keys is not None

    @property
    def is_radio(self) -> bool:
        return self.type == "radio"

    def is_row_disabled(self, record: Optional[Dict]) -> bool:
        if self.get_check_box_props is None or record is None:
            return False
        props = self.get_check_box_props(record)
        if not isinstance(props, Mapping):
            return False
        return bool(props.get("disabled", False))

    # ==================== 构造 ====================

    @classmethod
    def from_value(
        cls, value: Optional[Union["TableRowSelection", Mapping[str, Any]]]
    ) -> Optional["TableRowSelection"]:
        if value is None:
            return None
        if isinstance(value, cls):
            return value
        if isinstance(value, Mapping):
            unknown = set(value) - _KNOWN_FIELDS
            if unknown:
                raise ValueError(
                    f"row_selection 不支持键 {sorted(unknown)}，可用: {sorted(_KNOWN_FIELDS)}"
                )
            return cls(**dict(value))
        raise TypeError(
            f"row_selection 必须是 dict / TableRowSelection / None，收到 {type(value).__name__}"
        )
