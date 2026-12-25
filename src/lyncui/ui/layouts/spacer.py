"""
Spacer 弹性间距组件（Flutter Spacer）

在 Row/Column 中占据弹性空间，用于在组件之间创建可自动调整的间距。
"""

from typing import Tuple

from ...platform.rendering import IGraphicsContext
from ..attributes import reactive_attr
from ..core import BoxConstraints
from .flexible import Expanded


class Spacer(Expanded):
    """弹性间距组件（Flutter Spacer）

    在 Row/Column 中，按 flex 比例占据主轴方向的剩余空间。
    继承自 Expanded（fit='tight'），相当于 Expanded(SizedBox()) 的便捷封装。
    """

    # ── 声明式属性（reactive_attr）──
    flex = reactive_attr(default=1, invalidates="layout")
    min_size = reactive_attr(default=0, invalidates="layout")

    def __init__(self, flex: int = 1, min_size: int = 0, key=None):
        """初始化 Spacer。

        Args:
            flex: 弹性比例系数。
            min_size: 最小尺寸。
            key: 组件标识键。
        """
        super().__init__(flex=flex, key=key)
        self.min_size = min_size

    def get_preferred_size(self) -> Tuple[float, float]:
        return (0.0, 0.0)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        width = max(0, constraints.min_width if constraints.min_width != float("inf") else 0)
        height = max(0, constraints.min_height if constraints.min_height != float("inf") else 0)
        # min_size：在父分配尺寸不足时争取最小占位（仍由父约束上限收敛）
        minimum = max(0.0, float(self.min_size))
        if minimum:
            width = max(width, minimum)
            height = max(height, minimum)
        result = constraints.constrain(width, height)
        return result

    def render(self, context: IGraphicsContext):
        pass
