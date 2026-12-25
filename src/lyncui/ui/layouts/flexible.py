"""
Flexible / Expanded 弹性布局组件（Flutter Flexible / Expanded）

这些组件必须在 Row 或 Column 内部使用。
它们告诉 Row/Column 在主轴方向上按比例分配剩余空间。

Flexible: 子组件可以在分配的空间内保持自身尺寸
Expanded: 子组件必须填满分配的空间（Flexible + fit='tight'）
"""

from typing import Optional, Tuple, Union

from ...platform.rendering import IGraphicsContext
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import FlexFit
from ._overflow import children_paint_bounds, paint_children


class Flexible(Component):
    """弹性布局组件（Flutter Flexible）

    按 flex 比例占据 Row/Column 主轴方向的剩余空间。
    fit='loose' 时，子组件可以在分配的空间内保持自身尺寸（不强制填满）。
    """

    # ── 声明式属性（reactive_attr）──
    flex = reactive_attr(default=1, invalidates="layout")
    fit = reactive_attr(default=FlexFit.LOOSE, invalidates="layout", enum=FlexFit)
    # 默认不裁剪：子组件外溢绘制保留；需要裁到自身布局矩形时显式传 True。
    clip_content = reactive_attr(default=False, invalidates="repaint")

    def __init__(
        self,
        child: Optional[Component] = None,
        flex: int = 1,
        fit: Union[FlexFit, str] = FlexFit.LOOSE,
        clip_content: bool = False,
        key=None,
    ):
        """初始化 Flexible。

        Args:
            child: 子组件。
            flex: 弹性比例系数。
            fit: 适配方式，LOOSE 允许子组件保持自身尺寸，TIGHT 强制填满。
            clip_content: 是否裁剪超出自身布局矩形的子组件绘制，默认 False 不裁剪。
            key: 组件标识键。
        """
        super().__init__(key=key)
        self.flex = flex
        self.fit = self.convert_enum(fit, FlexFit)
        self.clip_content = bool(clip_content)
        if child:
            self.add_child(child)

    def get_preferred_size(self) -> Tuple[float, float]:
        if self._children and self._children[0].visible:
            child_w, child_h = self._children[0].get_preferred_size()
            return (float(child_w), float(child_h))
        return (0.0, 0.0)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if not self._children:
            result = constraints.constrain(0, 0)
            return result

        child = self._children[0]

        if not child.visible:
            # 子组件隐藏：有界约束下保留父容器分配的空间（Flutter Expanded 占位不随内容变化），
            # 无界约束下收缩为 0
            width = constraints.max_width if constraints.max_width != float("inf") else 0
            height = constraints.max_height if constraints.max_height != float("inf") else 0
            result = constraints.constrain(width, height)
            self.width, self.height = result
            return result

        # fit=TIGHT 时，主轴保持 tight（已由 Row/Column 传入），交叉轴保持宽松
        # Row 传入的约束：width=alloc_main (tight), height=0..available (loose)
        # Column 传入的约束：width=0..available (loose), height=alloc_main (tight)
        # Expanded 不需要额外收紧交叉轴，否则子组件（如 Text）会被强制撑满
        child_w, child_h = child.layout(constraints)
        child.set_bounds_internal(0, 0, child_w, child_h)
        return constraints.constrain(child_w, child_h)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：不裁剪时并入可见子组件的外溢绘制（AGENTS §18）。"""
        if self.clip_content:
            return super().paint_bounds()
        return children_paint_bounds(self._children, self.width, self.height)

    def render(self, context: IGraphicsContext):
        paint_children(self, context)


class Expanded(Flexible):
    """扩展组件（Flutter Expanded）

    继承自 Flexible，但 fit 固定为 'fill'。
    子组件会被强制拉伸以填满分配的空间。
    """

    def __init__(self, child: Optional[Component] = None, flex: int = 1, clip_content: bool = False, key=None):
        """初始化 Expanded。

        Args:
            child: 子组件。
            flex: 弹性比例系数。
            clip_content: 是否裁剪超出自身布局矩形的子组件绘制，默认 False 不裁剪。
            key: 组件标识键。
        """
        super().__init__(key=key, child=child, flex=flex, fit=FlexFit.TIGHT, clip_content=clip_content)
