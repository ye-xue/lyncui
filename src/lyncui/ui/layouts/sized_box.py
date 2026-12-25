"""
SizedBox 布局组件
"""

from typing import Optional, Tuple

from ...platform.rendering import IGraphicsContext
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ._overflow import children_paint_bounds, paint_children


class SizedBox(Component):
    """固定尺寸容器（Flutter SizedBox）

    创建一个具有指定宽度和/或高度的盒子。
    如果未指定宽度或高度，将适应子组件的大小。

    Example:
        # 固定尺寸
        SizedBox(width=100, height=50, child=Button(text="按钮"))

        # 仅固定宽度
        SizedBox(width=200, child=Text(text="文本"))

        # 作为间距使用
        SizedBox(height=20)  # 垂直间距
        SizedBox(width=10)   # 水平间距
    """

    # 默认不裁剪：子组件溢出固定盒子仍绘制；需要裁到盒子范围时显式传 True。
    clip_content = reactive_attr(default=False, invalidates="repaint")

    def __init__(
        self,
        width: Optional[int] = None,
        height: Optional[int] = None,
        child: Optional[Component] = None,
        clip_content: bool = False,
        key=None,
    ):
        """
        Args:
            width: 固定宽度（None 表示自适应）
            height: 固定高度（None 表示自适应）
            child: 子组件
            clip_content: 是否裁剪超出自身布局矩形的子组件绘制，默认 False 不裁剪
        """
        super().__init__(key=key)
        self.preferred_width = width
        self.preferred_height = height
        self.clip_content = bool(clip_content)
        if child:
            self.add_child(child)

    def get_preferred_size(self) -> Tuple[float, float]:
        """返回固定尺寸或子组件尺寸"""
        if self._children and self._children[0].visible:
            child_w, child_h = self._children[0].get_preferred_size()
            width = self.preferred_width if self.preferred_width is not None else child_w
            height = self.preferred_height if self.preferred_height is not None else child_h
            return (width, height)
        else:
            # 没有子组件（或子组件隐藏）时，使用固定尺寸或默认值
            return (self.preferred_width or 0, self.preferred_height or 0)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        """SizedBox 布局：应用固定尺寸约束"""
        if not self._children or not self._children[0].visible:
            # 子组件隐藏时：保留固定尺寸，未设定维度收缩为 0
            width = self.preferred_width if self.preferred_width is not None else 0
            height = self.preferred_height if self.preferred_height is not None else 0
            self.width, self.height = constraints.constrain(width, height)
            return (self.width, self.height)

        child = self._children[0]

        # 固定尺寸通道构造附加约束，再与父约束取交集（Flutter SizedBox._additionalConstraints.enforce）
        manual = BoxConstraints(
            min_width=self.preferred_width if self.preferred_width is not None else 0,
            max_width=self.preferred_width if self.preferred_width is not None else float("inf"),
            min_height=self.preferred_height if self.preferred_height is not None else 0,
            max_height=self.preferred_height if self.preferred_height is not None else float("inf"),
        )
        child_constraints = manual.enforce(constraints)

        child_width, child_height = child.layout(child_constraints)

        child.set_bounds_internal(0, 0, child_width, child_height)

        final_width = self.preferred_width if self.preferred_width is not None else child_width
        final_height = self.preferred_height if self.preferred_height is not None else child_height

        self.width, self.height = constraints.constrain(final_width, final_height)
        return (self.width, self.height)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：不裁剪时并入可见子组件的外溢绘制（AGENTS §18）。"""
        if self.clip_content:
            return super().paint_bounds()
        return children_paint_bounds(self._children, self.width, self.height)

    def render(self, context: IGraphicsContext):
        paint_children(self, context)
