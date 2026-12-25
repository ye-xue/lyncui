"""内边距约束工具（C3）

``Padding`` 与 ``Container`` 共享的 insets 归一化 / 约束收缩 / 尺寸膨胀计算。
两者语义不同（shrink-wrap vs fill），只共享计算，不合并类。
"""

from typing import Tuple, Union

from ..core import BoxConstraints

Insets = Tuple[float, float, float, float]


def normalize_insets(value: Union[int, float, Tuple[float, float, float, float]]) -> Insets:
    """把 int / 四元组统一为 (left, top, right, bottom)。"""
    if isinstance(value, (int, float)):
        return (value, value, value, value)
    left, top, right, bottom = value
    return (left, top, right, bottom)


def deflate_constraints(constraints: BoxConstraints, insets: Insets) -> BoxConstraints:
    """按 insets 收缩父约束（各轴减去左右 / 上下边距，下限 0）。"""
    return constraints.deflate(*insets)


def inflate_size(width: float, height: float, insets: Insets) -> Tuple[float, float]:
    """按 insets 膨胀内容尺寸（各轴加上左右 / 上下边距）。"""
    left, top, right, bottom = insets
    return (width + left + right, height + top + bottom)


__all__ = ["Insets", "normalize_insets", "deflate_constraints", "inflate_size"]
