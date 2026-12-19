"""
Stack 堆叠布局组件 + Positioned 定位组件
"""

from typing import List, Optional, Tuple, Union

from ...platform.rendering import IGraphicsContext
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import StackAlignment, StackFit
from ._align import align_offset
from ._overflow import children_paint_bounds, paint_children

# 3/9 点对齐 → (水平系数, 垂直系数)
_ALIGN_FACTORS = {
    StackAlignment.TOP_LEFT: (0.0, 0.0),
    StackAlignment.TOP_CENTER: (0.5, 0.0),
    StackAlignment.TOP_RIGHT: (1.0, 0.0),
    StackAlignment.CENTER_LEFT: (0.0, 0.5),
    StackAlignment.CENTER: (0.5, 0.5),
    StackAlignment.CENTER_RIGHT: (1.0, 0.5),
    StackAlignment.BOTTOM_LEFT: (0.0, 1.0),
    StackAlignment.BOTTOM_CENTER: (0.5, 1.0),
    StackAlignment.BOTTOM_RIGHT: (1.0, 1.0),
}


class Positioned(Component):
    """定位组件（Flutter Positioned）

    用于 Stack 的子组件，通过 top/left/right/bottom 精确定位子组件位置。
    """

    # ── 声明式属性（reactive_attr）──
    top: Optional[int] = reactive_attr(default=None, invalidates="layout")
    left: Optional[int] = reactive_attr(default=None, invalidates="layout")
    right: Optional[int] = reactive_attr(default=None, invalidates="layout")
    bottom: Optional[int] = reactive_attr(default=None, invalidates="layout")

    def __init__(
        self,
        child: Optional[Component] = None,
        top: Optional[int] = None,
        left: Optional[int] = None,
        right: Optional[int] = None,
        bottom: Optional[int] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
        key=None,
    ):
        """初始化 Positioned

        Args:
            child: 被定位的子组件
            top: 距离顶部的偏移量（None 表示自动定位）
            left: 距离左侧的偏移量（None 表示自动定位）
            right: 距离右侧的偏移量（None 表示自动定位）
            bottom: 距离底部的偏移量（None 表示自动定位）
            width: 固定宽度（None 表示自动计算）
            height: 固定高度（None 表示自动计算）
            key: 组件的可选标识 key
        """
        super().__init__(key=key)
        self.top = top
        self.left = left
        self.right = right
        self.bottom = bottom
        self.preferred_width = width
        self.preferred_height = height
        if child:
            self.add_child(child)

    def get_preferred_size(self) -> Tuple[float, float]:
        if self._children:
            child_w, child_h = self._children[0].get_preferred_size()
            return (float(child_w), float(child_h))
        return (0.0, 0.0)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if not self._children:
            result = constraints.constrain(0, 0)
            return result

        child = self._children[0]

        child_width: float = 0
        child_height: float = 0

        if self.preferred_width is not None:
            child_width = self.preferred_width
        elif self.left is not None and self.right is not None:
            child_width = constraints.max_width - self.left - self.right

        if self.preferred_height is not None:
            child_height = self.preferred_height
        elif self.top is not None and self.bottom is not None:
            child_height = constraints.max_height - self.top - self.bottom

        child_constraints = BoxConstraints(
            min_width=child_width if child_width > 0 else 0,
            max_width=child_width if child_width > 0 else constraints.max_width,
            min_height=child_height if child_height > 0 else 0,
            max_height=child_height if child_height > 0 else constraints.max_height,
        )

        actual_w, actual_h = child.layout(child_constraints)
        child.set_bounds_internal(0, 0, actual_w, actual_h)

        return constraints.constrain(actual_w, actual_h)

    def render(self, context: IGraphicsContext):
        for child in self._children:
            child.paint(context)


class Stack(Component):
    """堆叠布局容器（Flutter Stack）

    子组件按 Z 轴方向堆叠，后添加的子组件在上层。
    支持 Positioned 子组件进行精确定位，非 Positioned 子组件按 alignment 对齐。
    """

    # ── 声明式属性（reactive_attr）──
    alignment = reactive_attr(default=StackAlignment.TOP_LEFT, invalidates="layout", enum=StackAlignment)
    fit = reactive_attr(default=StackFit.LOOSE, invalidates="layout", enum=StackFit)
    # 默认不裁剪：溢出的子组件（Button 点击光晕 / Badge 角标等）正常绘制到 Stack 外；
    # 需要裁到自身布局矩形时显式传 ``clip_content=True``（叠放 / 圆角卡片内容等）。
    # 旧名 ``clip_behavior`` 保留兼容，是读写同一存储的 property 别名。
    clip_content = reactive_attr(default=False, invalidates="repaint")

    @property
    def clip_behavior(self) -> bool:
        """旧参数名（等价 ``clip_content``）；仅为兼容保留，新代码用 ``clip_content``。"""
        return bool(self.clip_content)

    @clip_behavior.setter
    def clip_behavior(self, value: bool):
        self.clip_content = bool(value)

    def __init__(
        self,
        children: Optional[List[Component]] = None,
        alignment: Union[StackAlignment, str] = StackAlignment.TOP_LEFT,
        fit: Union[StackFit, str] = StackFit.LOOSE,
        clip_behavior: bool = False,
        child: Optional[Component] = None,
        key=None,
        clip_content: Optional[bool] = None,
    ):
        """初始化 Stack。

        Args:
            children: 子组件列表。
            alignment: 堆叠对齐方式，决定非 Positioned 子组件在容器中的位置。
            fit: 非 Positioned 子组件的尺寸适配方式（LOOSE/EXPAND）。
            clip_behavior: 旧参数名，等同 ``clip_content``（位置保留兼容）；仅显式传 True 时裁剪。
            child: 单个子组件。
            key: 组件的可选标识 key。
            clip_content: 是否把子组件裁剪到本 Stack 布局矩形 ``(0, 0, w, h)``。
                默认 False = 不裁剪，让超出边界的绘制（点击光晕、焦点环、角标等）
                原样显示；需要严格边界（如占据固定卡片内容的叠层）时显式传 True。
                显式传入时优先于旧名 ``clip_behavior``。
        """
        super().__init__(key=key)
        self.alignment = self.convert_enum(alignment, StackAlignment)
        self.fit = self.convert_enum(fit, StackFit)
        # 新名显式传入时优先；未传时回退旧名（默认 False 不裁剪）。
        clip = clip_content if clip_content is not None else clip_behavior
        self.clip_content = bool(clip)

        if children:
            for c in children:
                self.add_child(c)
        if child is not None:
            self.add_child(child)

    def get_preferred_size(self) -> Tuple[float, float]:
        if not self._children:
            return (0.0, 0.0)

        max_w = 0.0
        max_h = 0.0
        for child in self._children:
            if isinstance(child, Positioned) or not child.visible:
                continue
            w, h = child.get_preferred_size()
            max_w = max(max_w, w)
            max_h = max(max_h, h)

        # 无可测量的非 Positioned 子组件时返回 (0, 0)（基类契约：未指定 = 自适应），
        # 不得用魔法 100 虚报尺寸
        return (max_w, max_h)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        # 忽略隐藏的子组件：只对可见元素计算尺寸与位置
        if not any(c.visible for c in self._children):
            result = constraints.constrain(0, 0)
            self.width, self.height = result
            return result

        non_positioned_sizes = []

        # 根据 fit 决定非 Positioned 子组件的约束
        # LOOSE: 0..max (默认，子组件可保持自身尺寸)
        # EXPAND: tight 约束，子组件必须填满 Stack 尺寸
        if (
            self.fit == StackFit.EXPAND
            and constraints.max_width != float("inf")
            and constraints.max_height != float("inf")
        ):
            non_positioned_constraints = BoxConstraints.tight(constraints.max_width, constraints.max_height)
        else:
            non_positioned_constraints = BoxConstraints(
                min_width=0,
                max_width=constraints.max_width if constraints.max_width != float("inf") else float("inf"),
                min_height=0,
                max_height=constraints.max_height if constraints.max_height != float("inf") else float("inf"),
            )

        for child in self._children:
            if isinstance(child, Positioned) or not child.visible:
                continue
            child_w, child_h = child.layout(non_positioned_constraints)
            non_positioned_sizes.append((child, child_w, child_h))

        # 计算自身尺寸（Flutter RenderStack）：从 constraints.min 起取非定位子组件最大值；
        # 无可见非定位子组件时使用有限的最大约束。layout 返回值必须落在约束内。
        stack_width = constraints.min_width
        stack_height = constraints.min_height
        if non_positioned_sizes:
            stack_width = max(stack_width, max(w for _, w, _ in non_positioned_sizes))
            stack_height = max(stack_height, max(h for _, _, h in non_positioned_sizes))
        else:
            if constraints.max_width != float("inf"):
                stack_width = max(stack_width, constraints.max_width)
            if constraints.max_height != float("inf"):
                stack_height = max(stack_height, constraints.max_height)

        self.width, self.height = constraints.constrain(stack_width, stack_height)

        # Positioned 子组件：基于最终自身尺寸布局与定位
        for child in self._children:
            if not isinstance(child, Positioned) or not child.visible:
                continue
            child_constraints = BoxConstraints(
                min_width=0,
                max_width=self.width if self.width > 0 else float("inf"),
                min_height=0,
                max_height=self.height if self.height > 0 else float("inf"),
            )
            child_w, child_h = child.layout(child_constraints)
            child_pos_x = 0.0
            child_pos_y = 0.0

            if child.left is not None:
                child_pos_x = child.left
            elif child.right is not None:
                child_pos_x = self.width - child_w - child.right
            if child.top is not None:
                child_pos_y = child.top
            elif child.bottom is not None:
                child_pos_y = self.height - child_h - child.bottom

            child.set_bounds_internal(child_pos_x, child_pos_y, child_w, child_h)

        for child, child_w, child_h in non_positioned_sizes:
            pos_x, pos_y = self._resolve_alignment(child_w, child_h, self.width, self.height)
            child.set_bounds_internal(pos_x, pos_y, child_w, child_h)

        return (self.width, self.height)

    def _resolve_alignment(self, child_w: float, child_h: float, stack_w: float, stack_h: float) -> Tuple[float, float]:
        ax, ay = _ALIGN_FACTORS.get(self.alignment, (0.0, 0.0))
        x = int(align_offset(stack_w, child_w, ax))
        y = int(align_offset(stack_h, child_h, ay))
        return (max(0, x), max(0, y))

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：不裁剪时并入可见子组件的外溢绘制；裁剪时即布局矩形。

        ``clip_content=False``（默认）时子组件可画到 Stack 之外（点击光晕、焦点环、
        角标等），因此边界取布局矩形 ∪ 子组件绘制边界；``clip_content=True`` 时全部
        子组件绘制被裁到布局矩形内，边界就是布局矩形（AGENTS §18）。
        """
        if self.clip_content:
            return super().paint_bounds()
        return children_paint_bounds(self._children, self.width, self.height)

    def render(self, context: IGraphicsContext):
        # 裁剪框为局部 (0, 0, w, h)；默认不裁剪（方案 B）。
        paint_children(self, context)
