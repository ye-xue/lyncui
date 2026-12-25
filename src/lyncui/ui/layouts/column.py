"""Column 布局组件（Flutter Column）。

子组件按垂直方向排列，从上到下；``spacing`` / ``main_axis_align`` /
``cross_axis_align`` / ``main_axis_size`` 保持 Flutter 语义。
"""

from typing import Tuple

from ..enums import CrossAxisAlignment, MainAxisSize
from ._flex_container import _FlexContainer

__all__ = ["Column"]


class Column(_FlexContainer):
    """垂直布局容器（Flutter Column）。"""

    _is_horizontal = False
    _default_main_axis_size = MainAxisSize.MAX
    _default_cross_axis_align = CrossAxisAlignment.CENTER

    def get_preferred_size(self) -> Tuple[float, float]:
        children = [c for c in self._children if c.visible]
        if not children:
            return (0.0, 0.0)

        max_width = 0.0
        total_height = 0.0

        for child in children:
            w, h = child.get_preferred_size()
            max_width = max(max_width, w)
            total_height += h + self.spacing

        total_height += self.padding * 2 - self.spacing
        return (max_width + self.padding * 2, total_height)
