"""
Wrap 自动换行布局组件（Flutter Wrap）

支持水平和垂直两个方向，子组件沿主轴排列，
超出可用空间时自动换行/列。
"""

from typing import List, Optional, Tuple, Union

from ...platform.rendering import IGraphicsContext
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import RunAlignment, WrapAlignment, WrapCrossAlignment, WrapDirection
from ._overflow import children_paint_bounds, paint_children
from .flexible import Flexible

INF = float("inf")


class Wrap(Component):
    """自动换行布局容器（Flutter Wrap）

    子组件沿主轴排列，超出可用空间时自动换行/换列。
    支持 Flexible/Expanded 子组件，弹性子组件按 flex 比例分配行内剩余空间。

    Args:
        direction: 排列方向，HORIZONTAL 从左到右换行，VERTICAL 从上到下换列
        alignment: 主轴对齐方式（行/列内子组件的对齐）
        run_alignment: 行/列对齐方式（多行/列在交叉轴上的对齐）
        cross_axis_align: 交叉轴对齐方式（行/列内子组件在交叉轴上的对齐）
        spacing: 主轴方向子组件间距
        run_spacing: 行/列间距
    """

    # ── 声明式属性（reactive_attr）──
    direction = reactive_attr(default=WrapDirection.HORIZONTAL, invalidates="layout", enum=WrapDirection)
    alignment = reactive_attr(default=WrapAlignment.START, invalidates="layout", enum=WrapAlignment)
    run_alignment = reactive_attr(default=RunAlignment.START, invalidates="layout", enum=RunAlignment)
    cross_axis_align = reactive_attr(
        default=WrapCrossAlignment.START, invalidates="layout", enum=WrapCrossAlignment
    )
    spacing = reactive_attr(default=0, invalidates="layout")
    # 默认不裁剪：子组件外溢绘制保留，需要裁到自身布局矩形时显式传 True。
    clip_content = reactive_attr(default=False, invalidates="repaint")

    # run_spacing 保留手写 property：None = 跟随主轴 spacing（行距 ≥ 主轴间距，
    # GUIDE_design §4.9）；显式传 0 仍是「不要行距」的明确选择。
    _run_spacing: Optional[int]

    @property
    def run_spacing(self) -> int:
        """行/列间距：未显式设置时跟随 ``spacing``（保证行距 ≥ 主轴间距）。"""
        if self._run_spacing is not None:
            return int(self._run_spacing)
        return int(self.spacing)

    @run_spacing.setter
    def run_spacing(self, value: Optional[int]):
        converted = None if value is None else max(0, int(value))
        if self._run_spacing == converted:
            return
        self._run_spacing = converted
        self.request_layout()

    def __init__(
        self,
        children: Optional[List[Component]] = None,
        direction: Union[WrapDirection, str] = WrapDirection.HORIZONTAL,
        spacing: int = 0,
        run_spacing: Optional[int] = None,
        alignment: Union[WrapAlignment, str] = WrapAlignment.START,
        run_alignment: Union[RunAlignment, str] = RunAlignment.START,
        cross_axis_align: Union[WrapCrossAlignment, str] = WrapCrossAlignment.START,
        child: Optional[Component] = None,
        clip_content: bool = False,
        key=None,
    ):
        """初始化 Wrap，``clip_content=True`` 时裁剪超出自身布局矩形的子组件绘制（默认不裁）。"""
        super().__init__(key=key)
        # run_spacing setter 相等守卫读取 _run_spacing：super 后、首次赋值前初始化
        self._run_spacing = None
        self.clip_content = bool(clip_content)
        self.direction = self.convert_enum(direction, WrapDirection)
        self.spacing = spacing
        if run_spacing is not None:
            self.run_spacing = run_spacing
        self.alignment = self.convert_enum(alignment, WrapAlignment)
        self.run_alignment = self.convert_enum(run_alignment, RunAlignment)
        self.cross_axis_align = self.convert_enum(cross_axis_align, WrapCrossAlignment)

        if children:
            for c in children:
                self.add_child(c)
        if child is not None:
            self.add_child(child)

    @staticmethod
    def _is_flexible(child: Component) -> bool:
        return isinstance(child, Flexible)

    def get_preferred_size(self) -> Tuple[float, float]:
        children = [c for c in self._children if c.visible]
        if not children:
            return (0.0, 0.0)

        is_horizontal = self.direction == WrapDirection.HORIZONTAL
        total_main = 0.0
        max_cross = 0.0
        for child in children:
            w, h = child.get_preferred_size()
            main, cross = (w, h) if is_horizontal else (h, w)
            total_main += main + self.spacing
            max_cross = max(max_cross, cross)
        total_main -= self.spacing
        if is_horizontal:
            return (total_main, max_cross)
        else:
            return (max_cross, total_main)

    # ---- main/cross 轴抽象 ----

    def _to_main_cross(self, w, h):
        """把物理尺寸 (width, height) 转为当前方向下的 (main, cross)"""
        return (w, h) if self.direction == WrapDirection.HORIZONTAL else (h, w)

    def _make_constraints(self, main_min=0, main_max=INF, cross_min=0, cross_max=INF):
        """按方向创建 (main, cross) 语义的 BoxConstraints"""
        if self.direction == WrapDirection.HORIZONTAL:
            return BoxConstraints(main_min, main_max, cross_min, cross_max)
        return BoxConstraints(cross_min, cross_max, main_min, main_max)

    def _set_child_bounds(self, child, main_pos, cross_pos, main_size, cross_size):
        """按方向把 (main, cross) 位置与尺寸写回子组件"""
        if self.direction == WrapDirection.HORIZONTAL:
            child.set_bounds_internal(main_pos, cross_pos, main_size, cross_size)
        else:
            child.set_bounds_internal(cross_pos, main_pos, cross_size, main_size)

    # ---- layout 管线（两个方向共用） ----

    def _intrinsic_size(self, child) -> Tuple[float, float]:
        """子组件固有尺寸（flex 子项取内部子组件的首选尺寸；inf 归一为 0）。"""
        if self._is_flexible(child):
            inner = child._children[0] if child._children else None
            if inner is None:
                return (0.0, 0.0)
            w, h = inner.get_preferred_size()
        else:
            w, h = child.get_preferred_size()
        if w == INF:
            w = 0.0
        if h == INF:
            h = 0.0
        return (float(w), float(h))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        # 忽略隐藏的子组件：布局与间距只针对可见元素计算
        children = [c for c in self._children if c.visible]
        if not children:
            self.width, self.height = constraints.constrain(0, 0)
            return (self.width, self.height)

        is_horizontal = self.direction == WrapDirection.HORIZONTAL
        # 无界约束：主轴按内容固有尺寸收敛，避免把 10000 当真实可用宽度
        intrinsic = (
            [self._intrinsic_size(child) for child in children]
            if (constraints.max_width == INF or constraints.max_height == INF)
            else []
        )
        max_pref_w = max((w for w, _ in intrinsic), default=0.0)
        available_w = constraints.max_width if constraints.max_width != INF else max_pref_w
        # 现有语义：水平方向交叉轴（高度）不设上限，垂直方向交叉轴（宽度）以可用宽度为上限
        if is_horizontal:
            available_main = (
                constraints.max_width
                if constraints.max_width != INF
                else sum(w for w, _ in intrinsic) + self.spacing * (len(children) - 1)
            )
            cross_cap = INF
        else:
            available_main = (
                constraints.max_height
                if constraints.max_height != INF
                else sum(h for _, h in intrinsic) + self.spacing * (len(children) - 1)
            )
            cross_cap = available_w

        child_sizes = self._measure_children(children, available_main, cross_cap, available_w)
        runs = self._split_runs(child_sizes, available_main, children)
        self._layout_flex_in_runs(runs, child_sizes, available_main, children)

        total_cross, max_run_main = self._calc_total_size(runs, child_sizes, children)
        final_main = max(max_run_main, 0)
        final_cross = max(total_cross, 0)
        if is_horizontal:
            self.width, self.height = constraints.constrain(final_main, final_cross)
        else:
            self.width, self.height = constraints.constrain(final_cross, final_main)
        final_main = self.width if is_horizontal else self.height
        final_cross = self.height if is_horizontal else self.width

        self._position_runs(runs, child_sizes, final_main, final_cross, children)
        return (self.width, self.height)

    def _measure_children(self, children, available_main, cross_cap, available_w):
        """Phase 1：测量非 flex 子组件；flex 子组件取内部子组件的首选尺寸"""
        child_sizes: List[Optional[Tuple[float, float]]] = [None] * len(children)
        for i, child in enumerate(children):
            if self._is_flexible(child):
                inner = child._children[0] if child._children else None
                if inner:
                    w, h = inner.get_preferred_size()
                    if w == INF:
                        w = 0
                    if h == INF:
                        h = 100
                else:
                    w, h = 0, 0
            else:
                child_constraints = self._make_constraints(
                    main_min=0,
                    main_max=available_main,
                    cross_min=0,
                    cross_max=cross_cap,
                )
                w, h = child.layout(child_constraints)
                if w == INF:
                    w = available_w
                if h == INF:
                    h = 100
            child_sizes[i] = self._to_main_cross(w, h)
        return child_sizes

    def _split_runs(self, child_sizes, available_main, children):
        """Phase 2：按主轴可用空间换行/换列（runs 为 (子组件索引, 交叉轴尺寸) 列表）"""
        runs = []
        current_indices: List[int] = []
        current_main = 0.0
        current_cross = 0.0

        for i, child in enumerate(children):
            child_main, child_cross = child_sizes[i]
            is_flex = self._is_flexible(child)

            # 非 flex 子组件放不下 → 换行；flex 子组件在当前行已满时换行
            if not is_flex and current_indices and current_main + child_main + self.spacing > available_main:
                runs.append((current_indices, current_cross))
                current_indices, current_main, current_cross = [], 0, 0
            if is_flex and current_main >= available_main and current_indices:
                runs.append((current_indices, current_cross))
                current_indices, current_main, current_cross = [], 0, 0

            current_indices.append(i)

            if not is_flex:
                if len(current_indices) > 1 and any(
                    not self._is_flexible(children[j]) for j in current_indices[:-1]
                ):
                    current_main += self.spacing
                current_main += child_main

            current_cross = max(current_cross, child_cross)

        if current_indices:
            runs.append((current_indices, current_cross))

        return runs

    def _layout_flex_in_runs(self, runs, child_sizes, available_main, children):
        """Phase 3：为每个 run 内的 flex 子组件分配主轴剩余空间"""
        for run_idx, (run_indices, run_cross) in enumerate(runs):
            non_flex_main = 0
            non_flex_gaps = 0
            run_flex_indices = []
            prev_was_non_flex = False

            for i in run_indices:
                if self._is_flexible(children[i]):
                    run_flex_indices.append(i)
                    prev_was_non_flex = False
                else:
                    non_flex_main += child_sizes[i][0]
                    if prev_was_non_flex:
                        non_flex_gaps += 1
                    prev_was_non_flex = True

            if run_flex_indices:
                remaining = max(0, available_main - non_flex_main - self.spacing * non_flex_gaps)
                total_flex = sum(children[i].flex for i in run_flex_indices)

                for i in run_flex_indices:
                    flex_child = children[i]
                    alloc_main = int(remaining * flex_child.flex / total_flex) if total_flex > 0 else 0

                    child_constraints = self._make_constraints(
                        main_min=alloc_main,
                        main_max=alloc_main,
                        cross_min=0,
                        cross_max=INF,
                    )
                    w, h = flex_child.layout(child_constraints)
                    child_main, child_cross = self._to_main_cross(w, h)
                    if child_main == INF:
                        child_main = alloc_main
                    if child_cross == INF:
                        child_cross = 100
                    child_sizes[i] = (child_main, child_cross)

                runs[run_idx] = (run_indices, max(child_sizes[i][1] for i in run_indices))

    def _calc_run_main(self, run_indices, child_sizes, children):
        """run 的主轴总尺寸（flex 与相邻 flex 之间不计 spacing）"""
        run_main = 0
        prev_non_flex = False
        for i in run_indices:
            child_main = child_sizes[i][0]
            if self._is_flexible(children[i]):
                run_main += child_main
                prev_non_flex = False
            else:
                if prev_non_flex:
                    run_main += self.spacing
                run_main += child_main
                prev_non_flex = True
        return run_main

    def _calc_total_size(self, runs, child_sizes, children):
        """Phase 4：返回 (交叉轴总尺寸, 最大 run 主轴尺寸)"""
        total_cross = 0
        max_run_main = 0
        for run_idx, (run_indices, run_cross) in enumerate(runs):
            total_cross += run_cross
            if run_idx < len(runs) - 1:
                total_cross += self.run_spacing
            max_run_main = max(max_run_main, self._calc_run_main(run_indices, child_sizes, children))
        return total_cross, max_run_main

    def _position_runs(self, runs, child_sizes, final_main, final_cross, children):
        """Phase 5：按 run_alignment / alignment / cross_axis_align 定位子组件"""
        total_runs_cross = 0
        for run_idx, (_, run_cross) in enumerate(runs):
            total_runs_cross += run_cross
            if run_idx < len(runs) - 1:
                total_runs_cross += self.run_spacing

        run_offset = self._calc_run_offset(self.run_alignment, final_cross, total_runs_cross, len(runs))

        current_cross = run_offset
        for run_indices, run_cross in runs:
            run_main = self._calc_run_main(run_indices, child_sizes, children)
            available_space = max(0, final_main - run_main)
            offset, gap = self._calc_alignment_offset(self.alignment, available_space, len(run_indices))

            current_main = offset
            for pos, i in enumerate(run_indices):
                child = children[i]
                child_main, child_cross = child_sizes[i]
                cross_offset = self._resolve_cross_align(child_cross, run_cross, self.cross_axis_align)
                self._set_child_bounds(
                    child,
                    int(current_main),
                    int(current_cross + cross_offset),
                    int(child_main),
                    int(child_cross),
                )

                extra = gap if gap > 0 else 0
                if gap == 0 and pos < len(run_indices) - 1:
                    next_child = children[run_indices[pos + 1]]
                    if not self._is_flexible(child) and not self._is_flexible(next_child):
                        extra = self.spacing
                current_main += child_main + extra

            current_cross += run_cross + self.run_spacing

    # ---- 通用辅助方法 ----

    def _calc_run_offset(self, run_alignment, total_cross, content_cross, run_count):
        """根据 run_alignment 计算行/列的起始偏移"""
        available = total_cross - content_cross
        if available < 0:
            available = 0

        if run_alignment == RunAlignment.CENTER:
            return available // 2
        elif run_alignment == RunAlignment.END:
            return available
        elif run_alignment == RunAlignment.SPACE_BETWEEN:
            return 0
        elif run_alignment == RunAlignment.SPACE_AROUND:
            if run_count > 0:
                return available / run_count / 2
            return 0
        elif run_alignment == RunAlignment.SPACE_EVENLY:
            if run_count >= 0:
                return available / (run_count + 1)
            return 0
        else:  # START
            return 0

    def _calc_alignment_offset(self, alignment, available_space, item_count):
        """根据 alignment 计算行/列内偏移和间距

        Returns:
            (offset, gap): 起始偏移和额外间距
        """
        if available_space < 0:
            available_space = 0

        if alignment == WrapAlignment.CENTER:
            return (available_space // 2, 0)
        elif alignment == WrapAlignment.END:
            return (available_space, 0)
        elif alignment == WrapAlignment.SPACE_BETWEEN:
            if item_count > 1:
                return (0, available_space / (item_count - 1))
            return (0, 0)
        elif alignment == WrapAlignment.SPACE_AROUND:
            if item_count > 0:
                gap = available_space / item_count
                return (gap / 2, gap)
            return (0, 0)
        elif alignment == WrapAlignment.SPACE_EVENLY:
            if item_count >= 0:
                gap = available_space / (item_count + 1)
                return (gap, gap)
            return (0, 0)
        else:  # START
            return (0, 0)

    @staticmethod
    def _resolve_cross_align(child_cross: float, run_cross: float, align: WrapCrossAlignment) -> float:
        """交叉轴对齐偏移：子组件尺寸不变，只偏移 (main, cross) 中的 cross 位置"""
        if align == WrapCrossAlignment.CENTER:
            return (run_cross - child_cross) // 2
        elif align == WrapCrossAlignment.END:
            return run_cross - child_cross
        return 0  # START

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：不裁剪时并入可见子组件的外溢绘制（AGENTS §18）。"""
        if self.clip_content:
            return super().paint_bounds()
        return children_paint_bounds(self._children, self.width, self.height)

    def render(self, context: IGraphicsContext):
        paint_children(self, context)
