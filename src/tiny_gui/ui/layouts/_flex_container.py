"""
Flex 布局基类 - Column / Row 的公共逻辑

将主轴/交叉轴对称的布局计算统一到 _FlexContainer 中，
Column 和 Row 只需指定方向即可复用全部布局逻辑。
"""

from typing import List, Optional, Tuple, Union

from ...platform.rendering import IGraphicsContext
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import CrossAxisAlignment, FlexFit, MainAxisAlignment, MainAxisSize
from ._overflow import children_paint_bounds, paint_children
from .flexible import Flexible

INF = float("inf")


def _safe_int(value, fallback, available=None):
    """将布局尺寸转为 int，处理 float('inf') 的情况"""
    if value == INF:
        if available is not None and available != INF:
            return int(available)
        return fallback
    return int(value)


class _FlexContainer(Component):
    """Column / Row 的公共基类

    子类只需设置:
        _is_horizontal: True = Row(水平), False = Column(垂直)
        _default_main_axis_size: 默认主轴尺寸策略
        _default_cross_axis_align: 默认交叉轴对齐方式

    内部统一使用 main/cross 抽象主轴和交叉轴，
    通过 _is_horizontal 在与 BoxConstraints 交互时进行方向映射。
    """

    _is_horizontal: bool = True
    _default_main_axis_size: MainAxisSize = MainAxisSize.MAX
    _default_cross_axis_align: CrossAxisAlignment = CrossAxisAlignment.CENTER

    # ── 声明式属性（reactive_attr）──
    spacing = reactive_attr(default=0, invalidates="layout")
    padding = reactive_attr(default=0, invalidates="layout")
    main_axis_align = reactive_attr(default=MainAxisAlignment.START, invalidates="layout", enum=MainAxisAlignment)
    cross_axis_align = reactive_attr(default=CrossAxisAlignment.CENTER, invalidates="layout", enum=CrossAxisAlignment)
    main_axis_size = reactive_attr(default=MainAxisSize.MAX, invalidates="layout", enum=MainAxisSize)
    # 默认不裁剪：溢出（按钮点击光晕 / 焦点环 / 角标等）照常画到布局矩形外；
    # 需要严格裁到自身范围时显式传 ``clip_content=True``。
    clip_content = reactive_attr(default=False, invalidates="repaint")

    def __init__(
        self,
        children: Optional[List[Component]] = None,
        main_axis_align: Union[MainAxisAlignment, str] = MainAxisAlignment.START,
        cross_axis_align: Union[CrossAxisAlignment, str, None] = None,
        main_axis_size: Union[MainAxisSize, str, None] = None,
        spacing: int = 0,
        padding: int = 0,
        child: Optional[Component] = None,
        clip_content: bool = False,
        key=None,
    ):
        """初始化 _FlexContainer

        Args:
            children: 子组件列表
            main_axis_align: 主轴对齐方式
            cross_axis_align: 交叉轴对齐方式（默认 CENTER，Flutter 语义）
            main_axis_size: 主轴尺寸策略（默认为 MAX）
            spacing: 子组件间距
            padding: 内边距
            child: 单个子组件
            clip_content: 是否裁剪超出自身布局矩形的子组件绘制，默认 False 不裁剪
            key: 组件的可选标识 key
        """
        super().__init__(key=key)
        self.main_axis_align = self.convert_enum(main_axis_align, MainAxisAlignment)
        self.cross_axis_align = (
            self.convert_enum(cross_axis_align, CrossAxisAlignment)
            if cross_axis_align is not None
            else self._default_cross_axis_align
        )
        self.main_axis_size = (
            self.convert_enum(main_axis_size, MainAxisSize) if main_axis_size is not None else self._default_main_axis_size
        )
        self.spacing = spacing
        self.padding = padding
        self.clip_content = bool(clip_content)

        if children:
            for c in children:
                self.add_child(c)
        if child is not None:
            self.add_child(child)

    # ---- helpers ----

    @staticmethod
    def _is_flexible(child: Component) -> bool:
        # Flex(flex>0) 不带 Flexible 包装也应参与剩余空间分配
        return isinstance(child, Flexible) or getattr(child, "flex", 0) > 0

    def _to_main_cross(self, w, h):
        """将 layout 返回的 (width, height) 转为 (main, cross)"""
        return (w, h) if self._is_horizontal else (h, w)

    def _make_constraints(self, main_min=0, main_max=INF, cross_min=0, cross_max=INF):
        """根据方向创建 BoxConstraints"""
        if self._is_horizontal:
            return BoxConstraints(main_min, main_max, cross_min, cross_max)
        else:
            return BoxConstraints(cross_min, cross_max, main_min, main_max)

    def _set_child_bounds(self, child, main_pos, cross_pos, main_size, cross_size):
        """根据方向设置子组件边界"""
        if self._is_horizontal:
            child.set_bounds_internal(main_pos, cross_pos, main_size, cross_size)
        else:
            child.set_bounds_internal(cross_pos, main_pos, cross_size, main_size)

    # ---- layout ----

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        # 忽略隐藏的子组件：布局与间距只针对可见元素计算
        children = [c for c in self._children if c.visible]
        if not children:
            self.width, self.height = constraints.constrain(0, 0)
            return (self.width, self.height)

        # 从 constraints 中提取主轴/交叉轴最大值
        main_max, cross_max = self._to_main_cross(constraints.max_width, constraints.max_height)

        # 分类子组件
        flex_children = []
        non_flex_indices = []
        flex_indices = []
        for i, child in enumerate(children):
            if self._is_flexible(child):
                flex_children.append(child)
                flex_indices.append(i)
            else:
                non_flex_indices.append(i)

        has_flex = len(flex_children) > 0
        child_sizes: List[Optional[Tuple[float, float]]] = [None] * len(children)

        # 交叉轴可用空间（减去 padding）
        if cross_max == INF:
            available_cross = INF
        else:
            available_cross = max(0, cross_max - 2 * self.padding)

        # 交叉轴约束（Flutter RenderFlex.performLayout 做法）：
        # - STRETCH：交叉轴直接 tight 到可用空间，子组件第一遍即按最终尺寸布局
        # - 其他对齐：交叉轴 loose，子组件保持自然尺寸
        # 每个子组件每帧只 layout 一次，无二次 re-layout
        if self.cross_axis_align == CrossAxisAlignment.STRETCH and available_cross != INF:
            child_cross_min = available_cross
            child_cross_max = available_cross
        else:
            child_cross_min = 0
            child_cross_max = available_cross

        max_child_cross = 0

        # ---- Phase 1: 自由布局（非 flex；无界主轴下 flex 也取自然尺寸） ----
        free_indices = list(non_flex_indices)
        if has_flex and main_max == INF:
            free_indices += flex_indices
        free_main = 0
        for i in free_indices:
            child = children[i]
            child_constraints = self._make_constraints(
                main_min=0,
                main_max=INF,
                cross_min=child_cross_min,
                cross_max=child_cross_max,
            )
            w, h = child.layout(child_constraints)
            child_main, child_cross = self._to_main_cross(w, h)

            child_main = _safe_int(child_main, 100)
            child_cross = _safe_int(child_cross, 100, available_cross)

            child_sizes[i] = (child_main, child_cross)
            free_main += child_main
            max_child_cross = max(max_child_cross, child_cross)

        total_gaps = len(children) - 1
        total_main_with_spacing = free_main + self.spacing * total_gaps + 2 * self.padding

        # ---- Phase 2: 布局 flex 子组件（有界主轴：按比例分配剩余空间） ----
        if has_flex and main_max != INF:
            remaining = max(0, main_max - total_main_with_spacing)
            total_flex = sum(int(getattr(c, "flex", 1)) for c in flex_children)
            for idx, fc in enumerate(flex_children):
                flex_value = int(getattr(fc, "flex", 1))
                alloc_main = int(remaining * flex_value / total_flex) if total_flex > 0 else 0
                child_constraints = self._make_constraints(
                    main_min=alloc_main if getattr(fc, "fit", None) == FlexFit.TIGHT else 0,
                    main_max=alloc_main,
                    cross_min=child_cross_min,
                    cross_max=child_cross_max,
                )
                w, h = fc.layout(child_constraints)
                child_main, child_cross = self._to_main_cross(w, h)

                child_main = _safe_int(child_main, alloc_main)
                child_cross = _safe_int(child_cross, 100, available_cross)

                child_sizes[flex_indices[idx]] = (child_main, child_cross)
                max_child_cross = max(max_child_cross, child_cross)

        # ---- 计算最终尺寸 ----
        if has_flex and main_max != INF:
            # flex 子组件填满了有界父容器
            final_main = main_max
        elif self.main_axis_size == MainAxisSize.MIN:
            final_main = total_main_with_spacing
        else:
            final_main = main_max if main_max != INF else total_main_with_spacing

        final_cross = max_child_cross + 2 * self.padding

        # ---- Phase 3: 计算位置 ----
        all_mains = [s[0] for s in child_sizes if s is not None]
        total_all_main = sum(all_mains)
        # 内容宽度必须计入 spacing（红线 1）：CENTER/END 若只按子组件尺寸之和
        # 计算起点，末端会溢出 spacing×(n-1)（历史 P1）。
        total_content_main = total_all_main + self.spacing * max(0, len(children) - 1)

        main_align = self.main_axis_align
        is_space_align = main_align in (
            MainAxisAlignment.SPACE_BETWEEN,
            MainAxisAlignment.SPACE_AROUND,
            MainAxisAlignment.SPACE_EVENLY,
        )

        # 实际主轴尺寸（约束钳制后的值）
        if self._is_horizontal:
            actual_main = max(constraints.min_width, min(final_main, constraints.max_width))
        else:
            actual_main = max(constraints.min_height, min(final_main, constraints.max_height))

        current_main: float = self.padding
        available_space = actual_main - 2 * self.padding - total_all_main
        gap = self.spacing  # 默认间距

        if main_align == MainAxisAlignment.CENTER:
            current_main = self.padding + (actual_main - 2 * self.padding - total_content_main) // 2
        elif main_align == MainAxisAlignment.END:
            current_main = actual_main - self.padding - total_content_main
        elif is_space_align:
            if available_space > 0:
                if main_align == MainAxisAlignment.SPACE_BETWEEN:
                    gap = available_space / (len(children) - 1) if len(children) > 1 else 0
                elif main_align == MainAxisAlignment.SPACE_AROUND:
                    gap = available_space / len(children)
                    current_main = self.padding + gap / 2
                else:  # SPACE_EVENLY
                    gap = available_space / (len(children) + 1)
                    current_main = self.padding + gap

        # 计算可用交叉轴空间（考虑约束收紧）
        if self._is_horizontal:
            constrained_cross = max(constraints.min_height, min(final_cross, constraints.max_height))
        else:
            constrained_cross = max(constraints.min_width, min(final_cross, constraints.max_width))
        avail_cross = constrained_cross - 2 * self.padding

        cross_align = self.cross_axis_align
        for i, child in enumerate(children):
            child_size = child_sizes[i]
            if child_size is None:
                continue
            child_main, child_cross = child_size

            # 交叉轴位置（子组件尺寸 = layout() 返回值，不做任何覆盖）
            if cross_align == CrossAxisAlignment.CENTER:
                child_cross_pos = self.padding + (avail_cross - child_cross) // 2
            elif cross_align == CrossAxisAlignment.END:
                child_cross_pos = self.padding + (avail_cross - child_cross)
            else:  # START / STRETCH
                child_cross_pos = self.padding

            self._set_child_bounds(child, current_main, child_cross_pos, child_main, child_cross)

            # 推进主轴位置
            if i < len(children) - 1:
                extra = gap if (is_space_align and available_space > 0) else self.spacing
            else:
                extra = 0
            current_main += child_main + extra

        # 设置自身尺寸
        if self._is_horizontal:
            self.width, self.height = constraints.constrain(final_main, final_cross)
        else:
            self.width, self.height = constraints.constrain(final_cross, final_main)
        return (self.width, self.height)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：默认不裁剪时并入可见子组件的外溢绘制（AGENTS §18）。

        ``clip_content=True`` 时子组件都被裁到自身布局矩形，直接返回布局矩形。
        """
        if self.clip_content:
            return super().paint_bounds()
        return children_paint_bounds(self._children, self.width, self.height)

    def render(self, context: IGraphicsContext):
        paint_children(self, context)
