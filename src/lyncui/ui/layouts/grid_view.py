"""
GridView 网格布局组件（Flutter GridView）
"""

import math
from typing import TYPE_CHECKING, List, Optional, Tuple, Union

from ...core.events import EventType, MouseInputEvent
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._metrics import grid_view_metrics
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import CrossAxisAlignment, MainAxisAlignment, ScrollbarMode, ScrollPhysics
from ._align import align_offset

if TYPE_CHECKING:  # pragma: no cover
    from .scrollbar import Scrollbar
from ._virtual_scroll_container import fixed_extent_content_size, fixed_extent_visible_range

_GRID_MAIN_ALIGNMENTS = {
    MainAxisAlignment.START,
    MainAxisAlignment.CENTER,
    MainAxisAlignment.END,
}

# 未显式指定 min_cell_width 时的推导比例：最小单元格宽度 = 3 × 主题 height_large。
# 默认主题 40 × 3 = 120，compact 随 height_large 收缩（保持 4px 网格口径）。
_MIN_CELL_WIDTH_HEIGHT_RATIO = 3


def _pixel_floor(value: float) -> int:
    """像素对齐取整：统一向下取整（``math.floor``，F-PRIM-18）。

    ``int()`` 对负数是**向零截断**（-12.5 → -12），会把分数 / 负滚动偏移下的行
    位置压缩到相邻像素，使视觉与命中几何在负偏移区间产生半像素级偏差。``math.floor``
    对非负值等价 ``int()``（合法非负几何视觉零变化），对负值保持行序单调，视觉与
    命中同源。
    """
    return int(math.floor(value))


class GridView(Component):
    """网格布局容器（Flutter GridView）

    将子组件按列数排列成网格。支持三种模式：
    1. 固定列数：通过 columns 参数显式指定（不随宽度自动调整）
    2. 自适应列数：通过 max_cross_axis_extent 指定每个单元格的最大宽度，
       列数根据可用宽度自动计算（类似 Flutter 的
       SliverGridDelegateWithMaxCrossAxisExtent）
    3. 默认自动减列：未显式指定 columns / max_cross_axis_extent 时按可用宽度
       自动计算列数：``max(1, int((width + gutter) // (min_cell_width + gutter)))``，
       窄宽时自动减列（min_cell_width 默认 3 × 主题 height_large = 120）。

    列间距（gutter）默认 16（``theme.spacing_md``）；兼容既有 ``spacing`` 语义：
    显式 ``gutter`` > 显式 ``spacing`` > 主题默认 16。``cell_padding`` 为单元格
    内边距（显式传入时生效，推荐 ``theme.spacing_sm``）。

    main_axis_align 仅支持 START / CENTER / END（单元格内水平对齐），
    不支持 SPACE_BETWEEN / SPACE_AROUND / SPACE_EVENLY（仅用于 Flex 容器）。
    """

    # ── 声明式属性（reactive_attr）──
    scrollbar: Optional["Scrollbar"]
    max_cross_axis_extent: Optional[int] = reactive_attr(default=None, invalidates="layout")
    cross_axis_align = reactive_attr(default=CrossAxisAlignment.START, invalidates="layout", enum=CrossAxisAlignment)
    physics = reactive_attr(default=ScrollPhysics.CLAMPING, invalidates="layout", enum=ScrollPhysics)
    shrink_wrap = reactive_attr(default=False, invalidates="layout")

    # spacing / run_spacing 保留手写 property：未显式指定时按主题 grid_view metrics 派生
    # （默认 12 / compact 8，4px 网格）；setter 相等守卫读私有字段
    _spacing: Optional[int]
    _run_spacing: Optional[int]

    # gutter / cell_padding / min_cell_width 保留手写 property：Optional 语义值
    # （None = 按主题 / 内建规则派生），且 setter 含非负校验
    _gutter: Optional[float]
    _cell_padding: Optional[float]
    _min_cell_width: Optional[float]

    # columns 保留手写 property：None = 按可用宽度自动减列；显式值钳制 max(1, value)
    _columns: Optional[int]
    _resolved_columns: int
    _item_extent: Optional[int]
    _overscan_count: int
    # main_axis_align 保留手写 property：setter 含 GridView 专属枚举白名单校验
    _main_axis_align: MainAxisAlignment
    # scrollbar_mode 保留手写 property：setter 需同步子组件 scrollbar.mode
    _scrollbar_mode: ScrollbarMode

    # disabled 保留手写 property：setter 需同步内部滚动条闸门（P1-B 交互闸门）。
    @property
    def disabled(self) -> bool:
        """是否禁用（唯一公开禁用状态源）。

        ``disabled`` 只禁滚动交互（滚轮 / 滚动条拖拽 / 轨道点击），不覆盖语义色、
        不改变布局：单元格由调用方声明，本容器自身无条目点击语义（AGENTS §6）。
        """
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        normalized = bool(value)
        if self._disabled == normalized:
            return
        self._disabled = normalized
        scrollbar = getattr(self, "scrollbar", None)
        if scrollbar is not None:
            scrollbar.disabled = normalized
        self.request_repaint()

    def __init__(
        self,
        children: Optional[List[Component]] = None,
        columns: Optional[int] = None,
        max_cross_axis_extent: Optional[int] = None,
        spacing: Optional[int] = None,
        run_spacing: Optional[int] = None,
        gutter: Optional[float] = None,
        cell_padding: Optional[float] = None,
        min_cell_width: Optional[float] = None,
        main_axis_align: Union[MainAxisAlignment, str] = MainAxisAlignment.START,
        cross_axis_align: Union[CrossAxisAlignment, str] = CrossAxisAlignment.START,
        item_extent: Optional[int] = None,
        scrollbar_mode: Union[ScrollbarMode, str] = ScrollbarMode.THUMB_ONLY,
        physics: Union[ScrollPhysics, str] = ScrollPhysics.CLAMPING,
        overscan_count: int = 2,
        shrink_wrap: bool = False,
        child: Optional[Component] = None,
        disabled: bool = False,
        key=None,
    ):
        """初始化 GridView

        Args:
            children: 子组件列表
            columns: 网格列数；None（默认）= 按可用宽度自动减列，显式值固定不自动调整
            max_cross_axis_extent: 最大单元格宽度，设置后列数根据可用宽度自适应
            spacing: 主轴方向子组件间距（None = 按主题 grid_view metrics：默认 12 / compact 8）；
                作为 ``gutter`` 的兼容别名，显式 ``gutter`` 优先
            run_spacing: 交叉轴方向行间距（None = 按主题 grid_view metrics）
            gutter: 列间距（None = 显式 spacing > 主题 ``spacing_md`` 16；
                显式值优先于 ``spacing``）
            cell_padding: 单元格内边距（None = 0，保持既有几何；推荐传
                ``theme.spacing_sm``；显式值优先）
            min_cell_width: 自动减列时的最小单元格宽度（None = 3 × 主题
                ``height_large`` = 120；显式 columns 时不影响列数）
            main_axis_align: 主轴对齐方式
            cross_axis_align: 交叉轴对齐方式
            item_extent: 固定行高（设置后启用垂直滚动 + 行虚拟化；None = 全量布局、不滚动）
            scrollbar_mode: 滚动条模式（仅虚拟滚动模式生效）
            physics: 滚动摩擦策略（仅虚拟滚动模式生效）
            overscan_count: 视口上下各预布局的缓冲行数
            shrink_wrap: 是否收缩为内容高度（True 时禁用滚动）
            child: 单个子组件
            disabled: 是否禁用滚动交互（滚轮 / 拖动滚动；视觉不变）
            key: 组件的可选标识 key
        """
        super().__init__(key=key, disabled=disabled)

        # scrollbar_mode setter 访问 self.scrollbar（子组件），super 后、setter 前初始化
        self.scrollbar = None
        # spacing 具体值（None = 跟随 grid_view metrics）：setter 相等守卫读私有字段
        self._spacing = None
        self._run_spacing = None
        # gutter / cell_padding / min_cell_width：None = 派生默认
        self._gutter = None
        self._cell_padding = None
        self._min_cell_width = None
        # columns：None = 自动减列；_resolved_columns 为最近一次布局解析结果
        self._columns = None
        self._resolved_columns = 3

        self.columns = columns  # type: ignore[assignment]  # None = 自动减列
        self.max_cross_axis_extent = max_cross_axis_extent
        self.spacing = spacing  # type: ignore[assignment]  # None = 跟随 grid_view metrics
        self.run_spacing = run_spacing  # type: ignore[assignment]  # None = 跟随 metrics
        self.gutter = gutter  # type: ignore[assignment]  # None = 主题 spacing_md
        self.cell_padding = cell_padding
        self.min_cell_width = min_cell_width
        self.main_axis_align = self.convert_enum(main_axis_align, MainAxisAlignment)
        self.cross_axis_align = self.convert_enum(cross_axis_align, CrossAxisAlignment)

        # 滚动 / 虚拟化状态
        self.scroll_offset: float = 0
        self.max_scroll: float = 0
        self._content_size: float = 0
        self._virtual_laid_out: set = set()
        self._virtual_ready = False
        self.item_extent = item_extent
        self.scrollbar_mode = self.convert_enum(scrollbar_mode, ScrollbarMode)
        self.physics = self.convert_enum(physics, ScrollPhysics)
        self.overscan_count = overscan_count
        self.shrink_wrap = shrink_wrap

        # 滚动条按需创建：item_extent / scrollbar_mode 运行期切换后同步
        self._sync_scrollbar()

        if children:
            for c in children:
                self.add_child(c)
        if child is not None:
            self.add_child(child)

        # 滚轮监听常驻：非虚拟模式 max_scroll=0 时 handler 内部自然无操作
        self.on(EventType.MOUSE_WHEEL, self._handle_mouse_wheel_event)

    def _sync_scrollbar(self) -> None:
        """按 item_extent / scrollbar_mode 创建或销毁垂直滚动条（幂等）。"""
        if not hasattr(self, "_scrollbar_mode"):
            # 构造期 item_extent 先于 scrollbar_mode：由构造函数末尾统一创建
            return
        want = self._item_extent is not None and self._scrollbar_mode != ScrollbarMode.NEVER
        if want and self.scrollbar is None:
            from .scrollbar import Scrollbar

            self.scrollbar = Scrollbar(
                orientation="vertical",
                mode=self._scrollbar_mode,
                on_scroll=self._on_scrollbar_scroll,
                disabled=self.disabled,
            )
            self.add_child(self.scrollbar)
            self.request_layout()
        elif not want and self.scrollbar is not None:
            self.remove_child(self.scrollbar)
            self.scrollbar = None
            self.request_layout()

    @property
    def spacing(self) -> int:
        """主轴方向间距（未显式指定时取主题 grid_view metrics：默认 12 / compact 8）。

        兼容别名：显式 ``spacing`` 参与列间距解析（显式 ``gutter`` 优先）；
        两者均未显式指定时布局列间距取 ``gutter`` 主题默认 16
        （``theme.spacing_md``），本属性仍返回 grid_view metrics 以保持既有 API 契约。
        """
        if self._spacing is not None:
            return self._spacing
        return grid_view_metrics()["spacing"]

    @spacing.setter
    def spacing(self, value: Optional[int]):
        converted = None if value is None else int(value)
        if getattr(self, "_spacing", None) == converted:
            return
        self._spacing = converted
        self.request_layout()

    @property
    def run_spacing(self) -> int:
        """交叉轴方向行间距（未显式指定时取主题 grid_view metrics）。"""
        if self._run_spacing is not None:
            return self._run_spacing
        return grid_view_metrics()["run_spacing"]

    @run_spacing.setter
    def run_spacing(self, value: Optional[int]):
        converted = None if value is None else int(value)
        if getattr(self, "_run_spacing", None) == converted:
            return
        self._run_spacing = converted
        self.request_layout()

    @property
    def effective_column_spacing(self) -> float:
        """最终列间距：显式 gutter > 显式 spacing > 主题 spacing_md（默认 16）。"""
        if self._gutter is not None:
            return self._gutter
        if self._spacing is not None:
            return float(self._spacing)
        return float(theme_manager.current_theme.spacing_md)

    @property
    def gutter(self) -> float:
        """列间距（默认 16；显式 spacing 时回退为 spacing，显式 gutter 优先）。"""
        return self.effective_column_spacing

    @gutter.setter
    def gutter(self, value: Optional[float]):
        converted = None if value is None else max(0.0, float(value))
        if getattr(self, "_gutter", None) == converted:
            return
        self._gutter = converted
        self.request_layout()

    @property
    def effective_cell_padding(self) -> float:
        """单元格内边距（None = 0，保持既有几何；显式值优先）。"""
        return 0.0 if self._cell_padding is None else self._cell_padding

    @property
    def cell_padding(self) -> Optional[float]:
        """单元格内边距（None = 0；推荐主题 spacing token，如 ``theme.spacing_sm``）。"""
        return self._cell_padding

    @cell_padding.setter
    def cell_padding(self, value: Optional[float]):
        converted = None if value is None else max(0.0, float(value))
        if self._cell_padding == converted:
            return
        self._cell_padding = converted
        self.request_layout()

    @property
    def effective_min_cell_width(self) -> float:
        """自动减列的最小单元格宽度（None = 3 × 主题 height_large，默认 120）。"""
        if self._min_cell_width is not None:
            return self._min_cell_width
        return float(theme_manager.current_theme.height_large) * _MIN_CELL_WIDTH_HEIGHT_RATIO

    @property
    def min_cell_width(self) -> Optional[float]:
        """自动减列的最小单元格宽度（None = 按主题 height_large 派生）。"""
        return self._min_cell_width

    @min_cell_width.setter
    def min_cell_width(self, value: Optional[float]):
        converted = None if value is None else max(1.0, float(value))
        if self._min_cell_width == converted:
            return
        self._min_cell_width = converted
        self.request_layout()

    @property
    def columns(self) -> int:
        """列数：显式 columns 固定返回；未显式指定时返回最近一次布局解析的自动列数。"""
        if self._columns is not None:
            return self._columns
        return self._resolved_columns

    @columns.setter
    def columns(self, value: Optional[int]):
        converted = None if value is None else max(1, int(value))
        if getattr(self, "_columns", "unset") == converted:
            return
        self._columns = converted
        if converted is not None:
            self._resolved_columns = converted
        self.request_layout()

    @property
    def main_axis_align(self) -> MainAxisAlignment:
        return self._main_axis_align

    @main_axis_align.setter
    def main_axis_align(self, value: Union[MainAxisAlignment, str]):
        val = self.convert_enum(value, MainAxisAlignment)
        if val not in _GRID_MAIN_ALIGNMENTS:
            raise ValueError(
                f"GridView.main_axis_align does not support {val!r}. "
                f"Only {', '.join(m.name for m in sorted(_GRID_MAIN_ALIGNMENTS, key=lambda m: m.value))} are supported."
            )
        if hasattr(self, "_main_axis_align") and self._main_axis_align == val:
            return
        self._main_axis_align = val
        self.request_layout()

    @property
    def item_extent(self) -> Optional[int]:
        """固定行高（None = 全量布局、不滚动）"""
        return self._item_extent

    @item_extent.setter
    def item_extent(self, value: Optional[int]):
        if value is not None and value <= 0:
            raise ValueError("item_extent must be a positive int or None")
        if hasattr(self, "_item_extent") and self._item_extent == value:
            return
        self._item_extent = value
        self._virtual_laid_out.clear()
        self._virtual_ready = False
        self._sync_scrollbar()
        self.request_layout()

    @property
    def scrollbar_mode(self) -> ScrollbarMode:
        return self._scrollbar_mode

    @scrollbar_mode.setter
    def scrollbar_mode(self, value: Union[ScrollbarMode, str]):
        mode = self.convert_enum(value, ScrollbarMode)
        if hasattr(self, "_scrollbar_mode") and self._scrollbar_mode == mode:
            return
        self._scrollbar_mode = mode
        if self.scrollbar is not None:
            self.scrollbar.mode = mode
        self._sync_scrollbar()
        self.request_layout()

    @property
    def overscan_count(self) -> int:
        return self._overscan_count

    @overscan_count.setter
    def overscan_count(self, value: int):
        converted = max(0, int(value))
        if hasattr(self, "_overscan_count") and self._overscan_count == converted:
            return
        self._overscan_count = converted
        self._virtual_laid_out.clear()
        self._virtual_ready = False
        self.request_layout()

    def _items(self) -> List[Component]:
        """可见的非滚动条子项（虚拟化索引基于此列表）"""
        return [c for c in self._children if c is not self.scrollbar and c.visible]

    def _calc_columns(self, available_width: float) -> int:
        """根据可用宽度计算列数

        - 显式 ``max_cross_axis_extent``：按其自适应计算（既有语义）；
        - 显式 ``columns``：固定列数，不自动调整；
        - 两者都未指定：按 ``min_cell_width`` 与 gutter 自动减列。
        """
        gap = self.effective_column_spacing
        if self.max_cross_axis_extent is not None and self.max_cross_axis_extent > 0:
            if available_width == float("inf"):
                return max(1, self.columns)
            # Flutter: columns = (width + gap) / (max_extent + gap)
            cols = int((available_width + gap) / (self.max_cross_axis_extent + gap))
            return max(1, cols)
        if self._columns is not None:
            return self._columns
        if available_width == float("inf"):
            return max(1, self.columns)
        # 自动减列：width 300 / min_cell 120 / gutter 16 → 2 列
        min_width = self.effective_min_cell_width
        return max(1, int((max(0.0, available_width) + gap) // (min_width + gap)))

    def get_preferred_size(self) -> Tuple[float, float]:
        # 忽略隐藏的子组件：只对可见元素计算尺寸
        children = [c for c in self._children if c.visible]
        if not children:
            return (0.0, 0.0)

        cols = self.columns
        n = len(children)
        rows = (n + cols - 1) // cols
        pad = self.effective_cell_padding
        gap = self.effective_column_spacing

        max_cell_w = 0.0
        max_cell_h = 0.0
        for child in children:
            w, h = child.get_preferred_size()
            max_cell_w = max(max_cell_w, w)
            max_cell_h = max(max_cell_h, h)

        cell_w = max_cell_w + 2 * pad
        cell_h = max_cell_h + 2 * pad
        total_w = cell_w * cols + gap * (cols - 1)
        total_h = cell_h * rows + self.run_spacing * (rows - 1)
        return (total_w, total_h)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if self._item_extent is not None:
            return self._layout_virtual_grid(constraints)

        # 忽略隐藏的子组件：隐藏项移出网格流，后续项紧凑重排
        children = [c for c in self._children if c.visible]
        if not children:
            self.width, self.height = constraints.constrain(0, 0)
            return (self.width, self.height)

        gap = self.effective_column_spacing
        pad = self.effective_cell_padding
        available_width = constraints.max_width
        if available_width == float("inf"):
            # 无界宽度：按内容固有宽度收敛（不得把 10000 当真实可用宽度，否则
            # 自身宽度会变成 10000）。自适应列数时一排放下全部子项。
            pref_widths = [max(1.0, float(child.get_preferred_size()[0])) for child in children]
            if self.max_cross_axis_extent is not None and self.max_cross_axis_extent > 0:
                columns = len(children)
            else:
                columns = max(1, self.columns)
            cell_width = (max(pref_widths) if pref_widths else 0.0) + 2 * pad
            available_width = cell_width * columns + gap * (columns - 1)
        else:
            # 计算实际列数（显式 columns 固定；未指定时按 min_cell_width 自动减列）
            columns = self._calc_columns(available_width)
            total_gap_w = gap * (columns - 1) if columns > 1 else 0
            cell_width = max(0.0, (available_width - total_gap_w) / columns)
        self._resolved_columns = columns

        content_width = max(0.0, cell_width - 2 * pad)
        cell_constraints = BoxConstraints(
            min_width=0, max_width=content_width, min_height=0, max_height=float("inf")
        )

        row_heights = []
        n = len(children)
        rows = (n + columns - 1) // columns

        for row_idx in range(rows):
            max_h = 0.0
            for col_idx in range(columns):
                child_idx = row_idx * columns + col_idx
                if child_idx < n:
                    child = children[child_idx]
                    _, child_h = child.layout(cell_constraints)
                    if child_h == float("inf"):
                        child_h = 50
                    max_h = max(max_h, child_h)
            row_heights.append(max_h + 2 * pad)

        total_height = sum(row_heights) + self.run_spacing * (len(row_heights) - 1) if row_heights else 0
        final_width = available_width
        final_height = max(total_height, constraints.min_height)
        self.width, self.height = constraints.constrain(final_width, final_height)
        final_width, final_height = self.width, self.height

        for row_idx in range(rows):
            y_offset = sum(row_heights[:row_idx]) + self.run_spacing * row_idx
            row_content_h = max(0.0, row_heights[row_idx] - 2 * pad)
            for col_idx in range(columns):
                child_idx = row_idx * columns + col_idx
                if child_idx < n:
                    child = children[child_idx]
                    actual_child_w, actual_child_h = child.width, child.height

                    if self.cross_axis_align == CrossAxisAlignment.CENTER:
                        child_y = y_offset + pad + align_offset(row_content_h, actual_child_h, 0.5)
                    elif self.cross_axis_align == CrossAxisAlignment.END:
                        child_y = y_offset + pad + align_offset(row_content_h, actual_child_h, 1.0)
                    elif self.cross_axis_align == CrossAxisAlignment.STRETCH:
                        child_y = y_offset + pad
                        actual_child_h = row_content_h
                    else:
                        child_y = y_offset + pad

                    child_x = self._cell_x(col_idx, cell_width, actual_child_w)

                    child.set_bounds_internal(
                        _pixel_floor(child_x),
                        _pixel_floor(child_y),
                        _pixel_floor(actual_child_w),
                        _pixel_floor(actual_child_h),
                    )

        return (self.width, self.height)

    # ---- 固定行高虚拟滚动 ----

    def _layout_virtual_item(self, child: Component, cell_width: float, extent: int) -> Tuple[float, float]:
        pad = self.effective_cell_padding
        content_w = max(0.0, cell_width - 2 * pad)
        content_h = max(0.0, float(extent) - 2 * pad)
        child_constraints = BoxConstraints(
            min_width=0, max_width=content_w, min_height=content_h, max_height=content_h
        )
        child_w, child_h = child.layout(child_constraints)
        if child_w == float("inf"):
            child_w = content_w
        if child_h == float("inf"):
            child_h = content_h
        self._virtual_laid_out.add(id(child))
        return (child_w, child_h)

    def _virtual_row_metrics(self, available_width: float, item_count: int):
        """计算虚拟网格的列数 / 单元格宽度 / 行数 / 内容高度"""
        assert self._item_extent is not None
        columns = self._calc_columns(available_width)
        gap = self.effective_column_spacing
        total_gap_w = gap * (columns - 1) if columns > 1 else 0
        cell_width = max(0.0, (available_width - total_gap_w) / columns)
        rows = (item_count + columns - 1) // columns
        content_height = fixed_extent_content_size(rows, self._item_extent, self.run_spacing, 0) if rows else 0.0
        return columns, cell_width, rows, content_height

    def _cell_x(self, col: int, cell_width: float, child_width: float) -> float:
        """单元格内主轴（水平）对齐的单一来源（layout 与虚拟滚动共用）。

        cell_padding 显式传入时内容盒整体内缩；START/CENTER/END 在内容盒内对齐。
        """
        gap = self.effective_column_spacing
        pad = self.effective_cell_padding
        content_x = col * (cell_width + gap) + pad
        content_width = max(0.0, cell_width - 2 * pad)
        if self._main_axis_align == MainAxisAlignment.CENTER:
            return content_x + align_offset(content_width, child_width, 0.5)
        elif self._main_axis_align == MainAxisAlignment.END:
            return content_x + align_offset(content_width, child_width, 1.0)
        return content_x

    def _layout_virtual_grid(self, constraints: BoxConstraints) -> Tuple[float, float]:
        extent = self._item_extent
        assert extent is not None
        items = self._items()
        n = len(items)
        self._virtual_laid_out.clear()
        self._virtual_ready = False

        available_width = constraints.max_width
        if available_width == float("inf"):
            available_width = self.width if self.width > 0 else 0.0
            if available_width <= 0 and n:
                max_pref = 0.0
                for c in items[: max(self.columns * 2, 1)]:
                    pref_w, _ = c.get_preferred_size()
                    max_pref = max(max_pref, float(pref_w))
                available_width = (
                    max_pref * self.columns + self.effective_column_spacing * max(0, self.columns - 1)
                )

        columns, cell_width, rows, content_height = self._virtual_row_metrics(available_width, n)
        self._resolved_columns = columns
        self._content_size = content_height

        if constraints.max_height != float("inf") and not self.shrink_wrap:
            viewport_height = int(constraints.max_height)
            self.max_scroll = max(0.0, content_height - viewport_height)
            if self.physics == ScrollPhysics.CLAMPING:
                self.scroll_offset = max(0, min(self.scroll_offset, self.max_scroll))
        else:
            viewport_height = int(content_height)
            self.max_scroll = 0.0
            self.scroll_offset = 0.0

        start_row, end_row = fixed_extent_visible_range(
            self.scroll_offset, viewport_height, extent, self.run_spacing, 0, rows, self._overscan_count
        )
        stride = extent + self.run_spacing
        pad = self.effective_cell_padding

        for row in range(rows):
            row_y = row * stride - self.scroll_offset
            for col in range(columns):
                idx = row * columns + col
                if idx >= n:
                    break
                child = items[idx]
                if start_row <= row < end_row:
                    child_w, child_h = self._layout_virtual_item(child, cell_width, extent)
                    child_x = self._cell_x(col, cell_width, child_w)
                    child.set_bounds_internal(
                        _pixel_floor(child_x),
                        _pixel_floor(row_y + pad),
                        _pixel_floor(child_w),
                        _pixel_floor(child_h),
                    )
                else:
                    # 视口外：仅平移主轴 offset（不布局），避免 stale 位置参与渲染/命中
                    child.offset_y = row_y

        viewport_width = constraints.max_width if constraints.max_width != float("inf") else available_width

        if self.scrollbar:
            scrollbar_width = self.scrollbar.fixed_size
            self.scrollbar.update_scroll_state(
                int(self.scroll_offset), int(self.max_scroll), viewport_height, int(content_height)
            )
            self.scrollbar.set_bounds_internal(int(viewport_width) - scrollbar_width, 0, scrollbar_width, viewport_height)

        self._virtual_ready = True
        result = constraints.constrain(viewport_width, viewport_height)
        self.width, self.height = result
        return result

    def _sync_virtual_viewport(self) -> bool:
        """滚动后同步虚拟视口：平移行 offset + 懒布局进入视口的行（不触发整树 layout）"""
        if self._item_extent is None or not self._virtual_ready or self.shrink_wrap:
            return False

        extent = self._item_extent
        items = self._items()
        n = len(items)
        columns, cell_width, rows, _ = self._virtual_row_metrics(self.width, n)

        start_row, end_row = fixed_extent_visible_range(
            self.scroll_offset, self.height, extent, self.run_spacing, 0, rows, self._overscan_count
        )
        stride = extent + self.run_spacing
        pad = self.effective_cell_padding

        for row in range(rows):
            row_y = row * stride - self.scroll_offset
            for col in range(columns):
                idx = row * columns + col
                if idx >= n:
                    break
                child = items[idx]
                if start_row <= row < end_row:
                    if id(child) not in self._virtual_laid_out:
                        child_w, child_h = self._layout_virtual_item(child, cell_width, extent)
                    else:
                        child_w, child_h = child.width, child.height
                    child_x = self._cell_x(col, cell_width, child_w)
                    child.set_bounds_internal(
                        _pixel_floor(child_x),
                        _pixel_floor(row_y + pad),
                        _pixel_floor(child_w),
                        _pixel_floor(child_h),
                    )
                else:
                    child.offset_y = row_y

        if self.scrollbar:
            self.scrollbar.update_scroll_state(
                int(self.scroll_offset), int(self.max_scroll), int(self.height), int(self._content_size)
            )
            self.scrollbar.notify_scroll_active()

        self.request_repaint()
        return True

    def _handle_mouse_wheel(self, event) -> bool:
        # disabled 只禁滚动交互：不改变滚动偏移（事件继续冒泡）
        if self.disabled:
            return False
        if self._item_extent is None or not self._virtual_ready:
            return False
        delta = event.mouse.wheel_delta if hasattr(event.mouse, "wheel_delta") else 0
        if delta == 0:
            return False

        self.scroll_offset -= int(delta / 120 * 40)
        if self.physics == ScrollPhysics.CLAMPING:
            self.scroll_offset = max(0, min(self.scroll_offset, self.max_scroll))

        self._sync_virtual_viewport()
        event.stop_propagation()
        return True

    def _handle_mouse_wheel_event(self, event):
        if not isinstance(event, MouseInputEvent):
            return
        if self.disabled:
            return
        if self.hit_test(event.mouse.x, event.mouse.y):
            self._handle_mouse_wheel(event)

    def _on_scrollbar_scroll(self, offset: int):
        # 禁用期间忽略内部滚动条回调（滚动条自身已闸门，此处兜底旧回调/程序化异常路径）
        if self.disabled:
            return
        self.scroll_offset = offset
        if self.scrollbar:
            self.scrollbar.notify_scroll_active()
        if not self._sync_virtual_viewport():
            self.request_layout()
            self.request_repaint()

    def render(self, context: IGraphicsContext):
        context.save_clip()
        context.clip_rect(0, 0, self.width, self.height)

        for child in self._children:
            if child is self.scrollbar:
                continue
            if not child.visible:
                continue
            if child.offset_y + child.height < 0 or child.offset_y > self.height:
                continue
            child.paint(context)

        context.restore_clip()

        if self.scrollbar and self.scrollbar.visible:
            self.scrollbar.paint(context)

    def find_component_at(self, x: float, y: float):
        if not self.visible or not self.contains_point(x, y):
            return None

        if self.scrollbar and self.scrollbar.visible and self.max_scroll > 0:
            result = self.scrollbar.find_component_at(x - self.scrollbar.offset_x, y - self.scrollbar.offset_y)
            if result:
                return result

        for child in reversed(self._children):
            if child is self.scrollbar or not child.visible:
                continue
            result = child.find_component_at(x - child.offset_x, y - child.offset_y)
            if result:
                return result

        return self
