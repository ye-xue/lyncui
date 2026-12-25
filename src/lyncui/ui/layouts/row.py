"""Row 布局组件（Flutter Row）。

子组件按水平方向排列，从左到右；``spacing`` / ``main_axis_align`` /
``cross_axis_align`` / ``main_axis_size`` 保持 Flutter 语义。
"""

from typing import Tuple

from ..enums import CrossAxisAlignment, MainAxisSize
from ._flex_container import _FlexContainer

__all__ = ["Row"]


class Row(_FlexContainer):
    """水平布局容器（Flutter Row）。"""

    _is_horizontal = True
    _default_main_axis_size = MainAxisSize.MAX
    _default_cross_axis_align = CrossAxisAlignment.CENTER

    def get_preferred_size(self) -> Tuple[float, float]:
        children = [c for c in self._children if c.visible]
        if not children:
            return (0.0, 0.0)

        total_width = 0.0
        max_height = 0.0

        for child in children:
            w, h = child.get_preferred_size()
            total_width += w + self.spacing
            max_height = max(max_height, h)

        total_width += self.padding * 2 - self.spacing
        return (total_width, max_height + self.padding * 2)
