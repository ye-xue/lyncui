"""控制流组件共享布局实现。

控制流组件不承担布局职责，只负责按响应式条件维护子组件列表。
布局上分为两类，提取到本模块以消除各组件中逐字重复的 layout/render 样板：

- 单子组件透传（Show / Switch / Provider / ErrorBoundary）：
  父约束直接传给当前子组件，子组件尺寸即为自身尺寸
- 垂直堆叠（Index / For）：可见子组件按顺序纵向排列（For 支持 padding/spacing）
"""

from typing import List, Optional, Tuple

from ...core.reactive import Owner
from ..core import BoxConstraints, Component


class _SingleChildControlFlow(Component):
    """单子组件控制流组件共享基类。

    子组件统一存放在基类 ``_children``（最多一个元素，由子类维护）：

    - ``layout`` 把父约束直接透传给当前子组件
    - ``render`` 只绘制当前子组件
    - ``_destroy_child`` 统一销毁子组件并释放其子树 owner
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._child_owner: Optional[Owner] = None

    def _destroy_child(self) -> None:
        """移除并卸载全部子组件，释放当前子树 owner，请求重布局。"""
        for child in list(self._children):
            self.remove_child(child)
        self._release_subtree_owner(self._child_owner)
        self._child_owner = None
        self.request_layout()

    def layout(self, constraints):
        # 控制流组件不承担布局职责：直接把父约束透传给子组件，
        # 子组件尺寸即为自身尺寸。_children 最多一个元素。
        if not self._children:
            return constraints.constrain(0, 0)

        child = self._children[0]
        if not child.visible:
            return constraints.constrain(0, 0)

        child_w, child_h = child.layout(constraints)

        if child_w == float("inf"):
            child_w = int(constraints.max_width) if constraints.max_width != float("inf") else 100
        if child_h == float("inf"):
            child_h = 100

        child.set_bounds_internal(0, 0, child_w, child_h)

        return constraints.constrain(child_w, child_h)

    def render(self, context):
        for child in self._children:
            child.paint(context)


def layout_vertical_stack(
    children: List[Component],
    constraints: BoxConstraints,
    *,
    padding: float = 0.0,
    spacing: float = 0.0,
) -> Tuple[float, float]:
    """控制流组件的垂直堆叠布局（Index / For 共用）。

    可见子组件按顺序纵向排列；``padding`` 为四周内边距，``spacing`` 为子组件间距
    （Index 两者均为 0，For 使用自身配置）。返回约束闭合后的自身尺寸。
    """
    visible_children = [child for child in children if child.visible]
    if not visible_children:
        return constraints.constrain(0, 0)

    max_content_width = constraints.max_width - 2 * padding

    child_sizes: List[Tuple[float, float]] = []
    total_children_height = 0.0
    max_child_width = 0.0

    for child in visible_children:
        child_constraints = BoxConstraints(
            min_width=0,
            max_width=max_content_width,
            min_height=0,
            max_height=float("inf"),
        )
        child_width, child_height = child.layout(child_constraints)

        if child_width == float("inf"):
            child_width = int(max_content_width) if max_content_width != float("inf") else 100
        if child_height == float("inf"):
            child_height = 100

        child_sizes.append((child_width, child_height))
        total_children_height += child_height
        max_child_width = max(max_child_width, child_width)

    total_height = total_children_height + spacing * (len(visible_children) - 1) + 2 * padding

    current_y = padding
    for child, (child_width, child_height) in zip(visible_children, child_sizes):
        child.set_bounds_internal(padding, current_y, child_width, child_height)
        current_y += child_height + spacing

    return constraints.constrain(max_child_width + 2 * padding, total_height)
