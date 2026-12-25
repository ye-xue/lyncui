"""多值触发方式解析（Dropdown / Tooltip / Popover 共用）。

``trigger`` 公开参数接受单值或序列（``"click"`` / ``"hover"`` / ``"focus"``
任意组合），统一解析为 ``frozenset[TriggerMode]``，组件内部用集合成员判断。
"""

from collections.abc import Iterable as _IterableABC
from typing import FrozenSet, Iterable, Optional, Union

from .core import Component
from .enums import TriggerMode

__all__ = ["TriggerSelection", "normalize_trigger_modes"]

TriggerSelection = Union[TriggerMode, str, Iterable[Union[TriggerMode, str]]]


def normalize_trigger_modes(
    value: TriggerSelection,
    *,
    allowed: Optional[Iterable[TriggerMode]] = None,
    param_name: str = "trigger",
) -> FrozenSet[TriggerMode]:
    """把单值/序列触发方式规范化为不可变集合。

    Args:
        value: 单个枚举/字符串，或它们的序列
        allowed: 允许的触发方式集合（None 表示全部）
        param_name: 报错信息中的参数名

    Raises:
        TypeError: 值不是枚举/字符串或其序列
        ValueError: 序列为空、包含未知成员或不在 ``allowed`` 内
    """
    if isinstance(value, (TriggerMode, str)):
        raw = [value]
    elif isinstance(value, _IterableABC):
        raw = list(value)
    else:
        raise TypeError(f"{param_name} 必须是 TriggerMode / str 或其序列，收到 {type(value).__name__}")
    if not raw:
        raise ValueError(f"{param_name} 至少需要一种触发方式")

    modes = set()
    for item in raw:
        if not isinstance(item, TriggerMode) and not isinstance(item, str):
            raise TypeError(f"{param_name} 序列元素必须是 TriggerMode / str，收到 {type(item).__name__}")
        modes.add(Component.convert_enum(item, TriggerMode))

    if allowed is not None:
        allowed_set = frozenset(allowed)
        invalid = modes - allowed_set
        if invalid:
            names = ", ".join(sorted(mode.value for mode in invalid))
            expected = ", ".join(sorted(mode.value for mode in allowed_set))
            raise ValueError(f"{param_name} 不支持 {names}，可用: {expected}")
    return frozenset(modes)
