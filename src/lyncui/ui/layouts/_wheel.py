"""滚轮增量解析：Shift+垂直滚轮映射为水平滚动（对齐浏览器 / 桌面惯例）。"""

from typing import Any, Tuple


def resolve_wheel_deltas(mouse: Any) -> Tuple[int, int]:
    """返回 ``(vertical_delta, horizontal_delta)``。

    - 原生水平增量（倾斜滚轮 / 触控板）优先；
    - 无原生水平增量且按住 Shift 时，把垂直增量取反作为水平增量，并清零垂直增量，
      避免同一个滚轮同时驱动两轴。
    """
    vertical = getattr(mouse, "wheel_delta", 0) or 0
    horizontal = getattr(mouse, "wheel_delta_horizontal", 0) or 0
    if not horizontal and getattr(mouse, "shift", False) and vertical:
        return 0, -vertical
    return vertical, horizontal
