"""渲染入口 + 坐标缓存 + 布局 mixin for VirtualTable"""

from itertools import accumulate
from typing import TYPE_CHECKING, Any, Dict, Iterable, List, Optional, Set, Tuple, Union

from .....core import Color, Font, Rect
from .....core.logger import logger
from .....platform.rendering import IGraphicsContext
from .....theme import theme_manager
from ...._color import resolve_style_color
from ...._empty_state import (
    EMPTY_DESCRIPTION,
    EMPTY_GRAPHIC,
    EmptyGraphicSpec,
    draw_empty_graphic,
)
from ...._focus_ring import FOCUS_RING_SPREAD, focus_ring_bounds, paint_focus_ring
from ...._metrics import empty_metrics, resolve_component_tokens, table_metrics
from ....attributes import color_attr, reactive_attr
from ....core import BoxConstraints, Component
from ....enums import (
    TableCellType,
    TableColumnAlign,
    TableColumnWidthMode,
    TableWidthMode,
    TooltipPosition,
)
from ..column import TableColumn

if TYPE_CHECKING:
    from ....feedback.tooltip import Tooltip
    from .._typing import VirtualTableHost


#: 默认空态「下一步」引导（GUIDE_design §3.4：空态要说清「为什么空」与「下一步」，
#: 不能只有一句「暂无数据」）。与 ``ui/_empty_state.create_empty_view`` 的
#: ``details`` 槽位语义一致（F-TB-16）。
DEFAULT_EMPTY_NEXT_STEP = "调整筛选条件或添加数据后可显示"


def _empty_icon_size() -> float:
    """空态图形边长：与 ``Empty`` / ``draw_empty_state`` 同源于 ``empty_metrics()``。"""
    return float(empty_metrics()["icon_size"])


def _row_series_color(value: Any, fallback: Color) -> Color:
    """行序号 raw style 颜色：语义 token 名 / 字面量 → ``Color``，非法值告警回退。"""
    try:
        return resolve_style_color(value, default=fallback) or fallback
    except ValueError as exc:
        logger.warning("RowSeriesNumber 样式颜色无效：%s", exc)
        return fallback


def _parse_empty_tip_content(empty_tip: Any) -> Tuple[str, Optional[str], EmptyGraphicSpec]:
    """把 ``empty_tip`` 解析为 ``(主文案, 次级说明, 图形)``（F-TB-16）。

    与 ``ui/_empty_state.create_empty_view`` 的「说明 + 下一步」语义对齐：
    ``None`` 用默认文案 + 默认下一步引导；``str`` 为主文案；``dict`` 支持
    ``text`` / ``details`` / ``icon``（缺省 ``icon`` 用共享矢量插画
    ``EMPTY_GRAPHIC``，显式 ``icon=None`` 不绘制图形，与 ``draw_empty_state``
    契约一致）。绘制期读取，运行期修改 ``empty_tip`` 下一帧即生效。

    Returns:
        ``(description, details, image)``；``image`` 为 ``None`` 表示不绘制图形。
    """
    if empty_tip is None:
        return EMPTY_DESCRIPTION, DEFAULT_EMPTY_NEXT_STEP, EMPTY_GRAPHIC
    if isinstance(empty_tip, str):
        return empty_tip, None, EMPTY_GRAPHIC
    if isinstance(empty_tip, dict):
        raw_text = empty_tip.get("text", EMPTY_DESCRIPTION)
        description = raw_text if isinstance(raw_text, str) and raw_text else EMPTY_DESCRIPTION
        raw_details = empty_tip.get("details")
        details = raw_details if isinstance(raw_details, str) and raw_details else None
        if "icon" in empty_tip:
            raw_icon = empty_tip.get("icon")
            image: EmptyGraphicSpec = raw_icon if isinstance(raw_icon, str) and raw_icon else None
        else:
            image = EMPTY_GRAPHIC
        return description, details, image
    return EMPTY_DESCRIPTION, DEFAULT_EMPTY_NEXT_STEP, EMPTY_GRAPHIC


def _empty_tip_extra(empty_tip: Any) -> Optional[Component]:
    """从 ``empty_tip`` dict 取 ``extra`` 操作组件（非组件值忽略；F-TB-16）。"""
    if not isinstance(empty_tip, dict):
        return None
    extra = empty_tip.get("extra")
    if isinstance(extra, Component):
        return extra
    return None


class VirtualTableRenderMixin:
    """渲染入口 + 坐标缓存 + 布局 mixin for VirtualTable"""

    # 宿主属性类型声明：赋值推导会得到精确但可空性错误的结果，这里显式声明
    _border: bool
    _cell_tooltip: Optional["Tooltip"]
    _col_content_sig: Optional[Tuple[int, int, int, int]]
    _content_version: int
    _col_widths_cache: Optional[List[float]]
    _content_size: float
    _header_height: float
    _row_height: float
    _row_heights_cache: Optional[List[float]]
    _row_offsets_cache: Optional[List[float]]
    _row_heights_col_sig: Optional[Tuple[Any, ...]]
    _row_heights_dirty_rows: Set[int]
    _summary_sum_cache: Dict[str, str]
    _summary_sum_sig: Optional[Tuple[Any, ...]]
    _stripe: bool
    _tooltip_hovered_cell: Optional[Tuple[int, int]]
    # 空态 extra 操作子组件（F-TB-16；由 _sync_empty_extra_view 维护）
    _empty_extra: Optional[Component]
    max_scroll: float
    scroll_offset: float

    # ===== 容器表面（F-TB-12）=====
    # 默认取 Table 组件 token ``bg`` 绘制圆角表面；显式 background_color 覆盖。
    # 只重绘、不参与布局 / 命中。样式参数由组件构造器写入，render / 测试统一经
    # effective_border_radius 读取。
    background_color: Optional[Color] = color_attr(default=None)
    border_radius: Optional[float] = reactive_attr(default=None, invalidates="repaint")

    @property
    def stripe(self: Any) -> bool:
        return bool(self._stripe)

    @stripe.setter
    def stripe(self: Any, value: bool):
        self._stripe = value
        self.request_repaint()

    @property
    def bordered(self: Any) -> bool:
        return bool(self._border)

    @bordered.setter
    def bordered(self: Any, value: bool):
        self._border = value
        self.request_repaint()

    @property
    def effective_border_radius(self: Any) -> float:
        """容器表面圆角（F-TB-12）：显式 ``border_radius`` 优先，否则主题 lg。

        ``border_radius=0`` 是显式直角（不回退到主题值）；默认 None 时取
        ``theme.border_radius_lg``（表面角色，与 Card 一致）。
        """
        explicit = self.border_radius
        if explicit is not None:
            return float(explicit)
        return float(resolve_component_tokens("Table", self._size)["surface_border_radius"])

    @property
    def row_height(self: Any) -> float:
        return float(self._row_height)

    @row_height.setter
    def row_height(self: Any, value: float):
        self._row_height = value
        # 运行期用户赋值视为显式指定：后续 size 档位切换不得覆盖
        if not getattr(self, "_applying_size_preset", False):
            self._row_height_explicit = True
        # summary 未显式给 height 时行高是表尾高度的回退源：行高变化必须同步，
        # 否则构造期 row_height=None 会让 _summary_height 永久停在 None（P1）。
        if getattr(self, "_summary_config", None):
            self._summary_height = self._resolve_summary_height()
        self.request_layout()

    @property
    def effective_row_height_mode(self: "VirtualTableHost") -> str:
        """当前生效的行高策略：'fixed' | 'dynamic'"""
        return "dynamic" if self._dynamic_row_heights else "fixed"

    def effective_row_height_at(self: "VirtualTableHost", row_idx: int) -> float:
        """获取指定行的生效行高（统一出口，封装 _get_row_height_at）

        render / layout 代码应使用此方法，不直接访问 _row_height_func。
        """
        if self._dynamic_row_heights:
            return self._get_row_height_at(row_idx)
        return float(self._row_height)

    @property
    def header_height(self: Any) -> float:
        return float(self._header_height)

    @header_height.setter
    def header_height(self: Any, value: float):
        self._header_height = value
        if not getattr(self, "_applying_size_preset", False):
            self._header_height_explicit = True
        self.request_layout()

    @property
    def default_column_width(self: "VirtualTableHost") -> float:
        return self._default_column_width

    @default_column_width.setter
    def default_column_width(self: "VirtualTableHost", value: float):
        self._default_column_width = value
        self._invalidate_col_widths()
        self.request_layout()

    @property
    def tooltip_enabled(self: "VirtualTableHost") -> bool:
        return self._tooltip_enabled

    @tooltip_enabled.setter
    def tooltip_enabled(self: "VirtualTableHost", value: bool):
        self._tooltip_enabled = value
        self.request_repaint()

    @property
    def width_mode(self: "VirtualTableHost") -> TableWidthMode:
        return self._width_mode

    @width_mode.setter
    def width_mode(self: "VirtualTableHost", value: Union[TableWidthMode, str]):
        self._width_mode = self.convert_enum(value, TableWidthMode)
        self._invalidate_col_widths()
        self.request_layout()

    @property
    def summary(self: "VirtualTableHost"):
        return self._summary_config

    @summary.setter
    def summary(self: "VirtualTableHost", value):
        self._summary_config = value
        self._summary_height = self._resolve_summary_height()
        self.request_layout()

    def _resolve_summary_height(self: "VirtualTableHost") -> float:
        """表尾汇总行高度：显式 ``height`` 优先，否则回退当前行高（§12 计算默认值）。

        构造期 ``row_height`` 可能为 None（由 size 档位在稍后解析），因此不能
        在 __init__ 里直接把它当回退值写死。
        """
        config = self._summary_config
        if not config:
            return 0.0
        height = config.get("height") if isinstance(config, dict) else None
        return float(self._row_height if height is None else height)

    @property
    def header_groups(self: "VirtualTableHost"):
        return self._header_groups

    @header_groups.setter
    def header_groups(self: "VirtualTableHost", value):
        self._header_groups = value
        # VT17：渲染只支持 2 级分组；层级直接由是否嵌套决定（不做递归死计算），
        # 更深的 groups 一律钳制到 2，见模块文档「当前不支持的能力」。
        self._header_levels = 2 if any("groups" in g for g in (value or [])) else 1
        self.request_layout()

    @property
    def ellipsis(self: "VirtualTableHost") -> bool:
        return self._ellipsis

    @ellipsis.setter
    def ellipsis(self: "VirtualTableHost", value: bool):
        if self._ellipsis != value:
            self._ellipsis = value
            self.request_repaint()

    @property
    def auto_wrap_text(self: "VirtualTableHost") -> bool:
        return self._auto_wrap_text

    @auto_wrap_text.setter
    def auto_wrap_text(self: "VirtualTableHost", value: bool):
        value = bool(value)
        if self._auto_wrap_text != value:
            self._auto_wrap_text = value
            self._invalidate_row_heights()
            self.request_layout()
            self.request_repaint()

    @property
    def _dynamic_row_heights(self: "VirtualTableHost") -> bool:
        """行高是否按行动态计算（回调行高或自动换行）。"""
        return self._row_height_func is not None or self._auto_wrap_text

    def _invalidate_col_widths(self: "VirtualTableHost"):
        """标记列宽输入失效（滚动不应调用）。

        AUTO/MAX 的内容宽是列宽输入的一部分：原地修改单元格内容时，行数、
        ``id(_data)``、筛选/排序长度四项全都不变，旧签名识别不到变化，列宽会
        永远停在首次采样值（VT9）。这里连同内容宽缓存与签名一起清空。

        自动换行的行高由 ``_ensure_row_heights_cache`` 按换行列宽签名惰性比对，
        不在此处整表失效（单元格编辑不应触发全表行高重建）。
        """
        self._col_widths_dirty = True
        # 列宽变化时，文本测量缓存中基于旧列宽的截断结果可能失效，一并清理
        self._invalidate_text_measure_cache()
        self._col_content_width_cache.clear()
        self._col_content_sig = None

    def _invalidate_content_cache(self: "VirtualTableHost"):
        """数据 / 列 / 显示顺序变化：递增内容版本号并失效派生宽度缓存（VT9）。

        所有写入路径（set_cell_value / 提交 / 撤销重做 / _set_data / columns /
        排序 / 筛选 / row_count）都必须调用，采样逻辑（40 个样本）保持不变。
        """
        self._content_version += 1
        self._custom_render_cache.clear()  # VT16：内容变了，旧 custom_render 结果作废
        self._invalidate_col_widths()

    def _get_col_widths(self: "VirtualTableHost", available_width: float) -> List[float]:
        # 缓存有效：未脏 + 可用宽度未变
        if (
            self._col_widths_cache is not None
            and not self._col_widths_dirty
            and self._col_widths_input_w == available_width
        ):
            return self._col_widths_cache

        if self._width_mode == TableWidthMode.ADAPTIVE:
            widths = self._compute_adaptive_widths(available_width)
        elif self._width_mode == TableWidthMode.AUTO:
            widths = self._compute_auto_widths(available_width)
        else:
            widths = self._compute_fixed_widths(available_width)

        # 应用手动调整的列宽
        for i, col in enumerate(self._columns):
            if col.key in self._manual_widths:
                widths[i] = self._manual_widths[col.key]

        # row_selection 选择列保持固定宽度（不参与剩余空间分配）
        if self._selection_column is not None:
            for i, col in enumerate(self._columns):
                if col is self._selection_column:
                    widths[i] = float(col.width or 48)

        # row_series_number 行序号列同样保持固定宽度
        if self._row_series_column is not None:
            for i, col in enumerate(self._columns):
                if col is self._row_series_column:
                    widths[i] = float(col.width or 60)

        # 隐藏列宽度置 0，使渲染循环统一用 cx += col_widths[i] 推进坐标
        for i, col in enumerate(self._columns):
            if not col.visible:
                widths[i] = 0

        self._col_widths_cache = widths
        self._col_widths_dirty = False
        self._col_widths_input_w = available_width
        return widths

    def _compute_fixed_widths(self: "VirtualTableHost", available_width: float) -> List[float]:
        """固定模式: 按列的 width_mode 计算, 剩余空间分配给 MIN 模式列"""
        widths = []
        remaining = available_width
        flexible_indices = []  # MIN 模式的列, 吸收剩余空间

        for i, col in enumerate(self._columns):
            mode = col.width_mode
            default_w = self._default_column_width

            if mode == TableColumnWidthMode.MIN:
                min_w = col.width if col.width is not None else default_w
                if col.min_width is not None:
                    min_w = max(min_w, col.min_width)
                widths.append(min_w)
                remaining -= min_w
                flexible_indices.append(i)
            elif mode == TableColumnWidthMode.AUTO:
                w = self._estimate_content_width(col)
                if col.min_width is not None:
                    w = max(w, col.min_width)
                if col.max_width is not None:
                    w = min(w, col.max_width)
                widths.append(w)
                remaining -= w
            elif mode == TableColumnWidthMode.MAX:
                w = self._estimate_content_width(col)
                if col.width is not None:
                    w = min(w, col.width)
                if col.min_width is not None:
                    w = max(w, col.min_width)
                widths.append(w)
                remaining -= w
            else:  # FIXED
                w = col.width if col.width is not None else default_w
                widths.append(w)
                remaining -= w

        # 将剩余空间分配给 MIN 模式列
        if flexible_indices and remaining > 0:
            extra = remaining / len(flexible_indices)
            for i in flexible_indices:
                widths[i] += extra
        elif not flexible_indices:
            # 没有弹性列时, 将剩余空间分配给未指定宽度的 FIXED 列
            unspecified = [
                i
                for i, col in enumerate(self._columns)
                if col.width is None and col.width_mode == TableColumnWidthMode.FIXED
            ]
            if unspecified and remaining > 0:
                avg = remaining / len(unspecified)
                for i in unspecified:
                    widths[i] += avg
            elif remaining > 0:
                # 所有列都指定了 width, 按比例分配剩余空间以占满容器宽度
                visible_indices = [i for i, col in enumerate(self._columns) if col.visible]
                if visible_indices:
                    total_w = sum(widths[i] for i in visible_indices)
                    if total_w > 0:
                        for i in visible_indices:
                            widths[i] += remaining * widths[i] / total_w

        return widths

    def _compute_adaptive_widths(self: "VirtualTableHost", available_width: float) -> List[float]:
        """自适应模式: 按比例分配容器宽度"""
        total_weight = 0.0
        weights = []
        for col in self._columns:
            w = col.width or self._default_column_width
            weights.append(w)
            total_weight += w

        if total_weight == 0:
            n = len(self._columns) or 1
            return [available_width / n] * len(self._columns)

        widths = []
        for w in weights:
            widths.append(available_width * w / total_weight)
        return widths

    def _compute_auto_widths(self: "VirtualTableHost", available_width: float) -> List[float]:
        """自动模式: 按内容计算宽度"""
        widths = []
        for col in self._columns:
            if col.width is not None and col.width_mode == TableColumnWidthMode.FIXED:
                widths.append(col.width)
                continue
            w = self._estimate_content_width(col)
            if col.min_width is not None:
                w = max(w, col.min_width)
            if col.max_width is not None:
                w = min(w, col.max_width)
            widths.append(w)
        return widths

    def _measure_text(self: "VirtualTableHost", text: str) -> float:
        """估算文本像素宽度（区分 ASCII / CJK / 数字）

        优先使用渲染器 measure_text（若可用），否则按字符类型加权。
        render 阶段有 context，但 layout / event 阶段没有，
        因此这里保留估算，render 阶段可选用 context.measure_text。
        """
        if not text:
            return 0.0
        text = str(text)
        width = 0.0
        for ch in text:
            cp = ord(ch)
            if cp < 0x80:  # ASCII
                width += self._ASCII_CHAR_W
            elif 0x4E00 <= cp <= 0x9FFF:  # CJK 统一汉字
                width += self._CJK_CHAR_W
            elif 0x3000 <= cp <= 0x303F or 0xFF00 <= cp <= 0xFFEF:  # 全角标点/符号
                width += self._CJK_CHAR_W
            else:
                # 其他非 ASCII 按 CJK 处理（保守偏大）
                width += self._CJK_CHAR_W
        return width

    # ===== P0 性能优化：主题色缓存 + 精确文本测量 =====
    # 生产渲染路径读取 theme_manager.current_theme.X（Color 实例，零转换）；
    # ``_theme_color`` / ``_theme_rgb`` / ``_theme_color_alpha`` 是提供给扩展 /
    # 自定义 render 的 hex 缓存工具（生产路径 0 调用，单测覆盖其缓存语义）。
    # 以下方法实现已抽到 render/theme_cache.py 的 ThemeCacheMixin 中：
    #   _theme_color / _theme_rgb / _theme_color_alpha
    #   _get_body_font / _set_measure_context / _measure_text_precise
    #   _invalidate_text_measure_cache / _invalidate_theme_cache
    # VirtualTable 通过多继承 ThemeCacheMixin 复用，避免重复代码。
    # 此处保留的方法：_measure_text（估算回退）、_align_text_offset（布局辅助）

    def _column_auto_wraps(self: "VirtualTableHost", col: TableColumn) -> bool:
        """自动换行只作用于未自定义 render 的纯文本列。"""
        return (
            self._auto_wrap_text
            and col.render is None
            and col.cell_type == TableCellType.TEXT
        )

    def _wrap_text_to_width(
        self: "VirtualTableHost", text: str, max_width: float, font: Font
    ) -> List[str]:
        """按估算字符宽度把文本折成多行（渲染与行高计算共用同一口径）。"""
        raw = "" if text is None else str(text)
        if not raw:
            return [""]
        max_width = max(1.0, max_width)
        lines: List[str] = []
        for paragraph in raw.split("\n"):
            if not paragraph:
                lines.append("")
                continue
            current = ""
            current_w = 0.0
            for ch in paragraph:
                ch_w = (0.5 if ord(ch) < 0x80 else 1.0) * font.size
                if current and current_w + ch_w > max_width:
                    lines.append(current)
                    current = ch
                    current_w = ch_w
                else:
                    current += ch
                    current_w += ch_w
            lines.append(current)
        return lines

    def _auto_wrap_line_height(self: "VirtualTableHost", font: Optional[Font] = None) -> float:
        base_font = font if font is not None else self._get_body_font()
        return max(float(resolve_component_tokens("Table", self._size)["cell_line_height"]), base_font.size * 1.4)

    def _auto_wrap_height(self: "VirtualTableHost", row_data: Dict, row_idx: int) -> float:
        """按最长折行数计算行高（仅纯文本列参与）。"""
        if not self._auto_wrap_text:
            return float(self._row_height)
        # 单元格内容宽 = 列宽 - 左右内边距；行高余量走 auto_wrap_extra（P2-2）。
        metrics = table_metrics()
        cell_padding = float(metrics["cell_padding_x"])
        font = self._get_body_font()
        line_h = self._auto_wrap_line_height()
        avail_w = self.width if self.width > 0 else 600.0
        col_widths = self._get_col_widths(max(avail_w - self._v_scrollbar_width, 1.0))
        max_lines = 1
        for idx, col in enumerate(self._columns):
            if idx >= len(col_widths) or not col.visible:
                continue
            if self._is_selection_column(col) or self._is_row_series_column(col):
                continue
            if not self._column_auto_wraps(col):
                continue
            content_w = max(1.0, col_widths[idx] - cell_padding * 2)
            lines = self._wrap_text_to_width(row_data.get(col.data_index, ""), content_w, font)
            if len(lines) > max_lines:
                max_lines = len(lines)
        return max(float(self._row_height), max_lines * line_h + float(metrics["auto_wrap_extra"]))

    def _align_text_offset(self: "VirtualTableHost", align: "TableColumnAlign", content_w: float, text_w: float) -> float:
        """计算文本在内容区内的 x 偏移量（按对齐方式）

        Args:
            align: 对齐方式
            content_w: 单元格内容区宽度
            text_w: 文本像素宽度

        Returns:
            文本相对内容区左边缘的 x 偏移
        """
        if align == TableColumnAlign.CENTER:
            return max(0, (content_w - text_w) / 2)
        elif align == TableColumnAlign.RIGHT:
            return max(0, content_w - text_w)
        else:
            return 0.0

    def _col_x_starts(self: "VirtualTableHost", col_widths: List[float]) -> List[float]:
        """所有列在表格局部坐标系中的左边界（VT5 唯一坐标口径）。

        冻结列固定在 ``x∈[0, frozen_width)``：``prefix(i)``；
        非冻结列随水平滚动：``prefix(i) - h_offset``（``prefix`` 含冻结列宽度）。

        命中测试、表头 hover / 分割线热区、焦点框、编辑器 overlay、
        可见列区间（VT6）都必须复用本函数，禁止各自从 ``-h_offset`` 累加。
        """
        h_offset = self._get_h_scroll_offset()
        frozen = max(0, min(self._frozen_col_count, len(col_widths)))
        right_count = max(
            0, min(getattr(self, "_right_frozen_col_count", 0), len(col_widths) - frozen)
        )
        n = len(col_widths)
        right_prefix = sum(col_widths[: n - right_count]) if right_count else 0.0
        right_anchor = self.width - self._v_scrollbar_width - sum(col_widths[n - right_count :]) if right_count else 0.0
        starts: List[float] = []
        prefix = 0.0
        for i, w in enumerate(col_widths):
            if i < frozen:
                starts.append(prefix)
            elif right_count and i >= n - right_count:
                starts.append(right_anchor + (prefix - right_prefix))
            else:
                starts.append(prefix - h_offset)
            prefix += w
        return starts

    def _col_x_start(self: "VirtualTableHost", col_idx: int, col_widths: Optional[List[float]] = None) -> float:
        """单列左边界（``_col_x_starts`` 的单点入口）"""
        if col_widths is None:
            col_widths = self._get_col_widths(self.width - self._v_scrollbar_width)
        return self._col_x_starts(col_widths)[col_idx]

    def _get_col_at(self: "VirtualTableHost", local_x: float) -> int:
        """根据相对坐标定位列索引（冻结列固定、非冻结列随水平滚动）

        命中优先级与绘制 z 序一致：左冻结列 → 右冻结列 → 滚动列。右冻结列
        在视觉上覆盖滚动列，必须优先命中，否则右冻结区域内的 hover / 点击 /
        Tooltip 会被判给被盖住的滚动列（F-TB-14 同源问题）。

        Args:
            local_x: 相对组件左上角的 x 坐标
        Returns:
            列索引，未命中返回 -1
        """
        col_widths = self._get_col_widths(self.width - self._v_scrollbar_width)
        starts = self._col_x_starts(col_widths)
        n = len(col_widths)
        frozen = max(0, min(self._frozen_col_count, n))
        right_count = max(0, min(getattr(self, "_right_frozen_col_count", 0), n - frozen))
        # 冻结列覆盖在非冻结区之上，必须优先命中
        for i in range(frozen):
            w = col_widths[i]
            if w > 0 and starts[i] <= local_x < starts[i] + w:
                return i
        for i in range(n - 1, n - right_count - 1, -1):
            w = col_widths[i]
            if w > 0 and starts[i] <= local_x < starts[i] + w:
                return i
        for i in range(frozen, n - right_count):
            w = col_widths[i]
            if w > 0 and starts[i] <= local_x < starts[i] + w:
                return i
        return -1

    def _truncate_to_width(
        self: "VirtualTableHost",
        text: str,
        max_width: float,
        ellipsis: str = "…",
        font: Optional[Font] = None,
    ) -> str:
        """截断文本到指定宽度，超出加省略号（优先使用精确测量）

        性能优化：优先使用 measure_text_cumulative 一次性获取所有字符累积宽度
        （单次 COM 调用 via GetClusterMetrics），然后二分查找截断点。
        回退到 O(log N) 次前缀测量（无 context 时用估算）。

        Args:
            font: 测量字体（默认正文缓存字体；单元格字号覆盖时传入生效字体）
        """
        if font is None:
            font = self._get_body_font()
        if self._measure_text_precise(text, font) <= max_width:
            return text
        ellipsis_w = self._measure_text_precise(ellipsis, font)
        avail = max_width - ellipsis_w
        if avail <= 0:
            return ellipsis

        # 优先：measure_text_cumulative 一次 COM 调用获取所有累积宽度，二分查找截断点
        ctx = self._measure_context
        if ctx is not None:
            try:
                cum_widths = ctx.measure_text_cumulative(text, font)
                n = len(cum_widths)
                if n > 1:
                    # 二分查找最大的 i 使得 cum_widths[i] <= avail
                    lo, hi = 0, n - 1
                    while lo < hi:
                        mid = (lo + hi + 1) // 2
                        if cum_widths[mid] <= avail:
                            lo = mid
                        else:
                            hi = mid - 1
                    if lo == 0:
                        return ellipsis
                    # lo 是字符/簇索引；对多字符簇（emoji 等）可能不精确但不影响显示
                    if lo <= len(text):
                        return text[:lo] + ellipsis
            except Exception:
                pass  # 回退到下方二分查找

        # 回退：二分查找最长前缀，O(log N) 次测量替代 O(N) 逐字符累加
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self._measure_text_precise(text[:mid], font) <= avail:
                lo = mid
            else:
                hi = mid - 1
        if lo == 0:
            return ellipsis
        return text[:lo] + ellipsis

    def _estimate_content_width(self: "VirtualTableHost", col: TableColumn) -> float:
        """估算列内容所需宽度（列级缓存 + 分布式采样 + 真实字符宽度）"""
        # 内容签名（VT9）：数据版本号为主键，覆盖原地修改、整体替换、列定义变化、
        # 排序 / 筛选导致的采样顺序变化；行数 / 列数 / 数据对象 id 作辅助。
        sig = (
            self._content_version,
            id(self._data),
            self._row_count,
            len(self._columns),
        )
        if self._col_content_sig == sig and col.key in self._col_content_width_cache:
            return self._col_content_width_cache[col.key]

        font = self._get_body_font()
        max_w = self._measure_text_precise(col.title, font)
        total = self._row_count
        if total > 0:
            # 分布式采样：均匀分布取 min(total, 40) 个样本，覆盖长尾
            sample_count = min(40, total)
            indices: Iterable[int]
            if total <= sample_count:
                indices = range(total)
            else:
                step = total / sample_count
                indices = (int(i * step) for i in range(sample_count))
            for i in indices:
                rd = self._get_row_data(i)
                if rd:
                    val_w = self._measure_text_precise(str(rd.get(col.data_index, "")), font)
                    if val_w > max_w:
                        max_w = val_w

        estimated = max_w + float(table_metrics()["cell_padding_x"]) * 2
        result = max(60, min(300, estimated))

        # 整体签名变化时清空全部列缓存
        if self._col_content_sig != sig:
            self._col_content_width_cache.clear()
            self._col_content_sig = sig
        self._col_content_width_cache[col.key] = result
        return result

    # ===== 可见行范围 =====

    def _get_visible_row_range(self: "VirtualTableHost") -> Tuple[int, int]:
        total = self._get_total_row_count()
        if total == 0:
            return (0, 0)

        body_height = (
            self.height
            - self._header_height
            - self._summary_height
            - self._h_scrollbar_height
        )
        if body_height <= 0:
            return (0, 0)

        # 动态行高模式
        if self._dynamic_row_heights:
            return self._get_visible_row_range_dynamic(total, body_height)

        # 固定行高模式
        start_row = int(self.scroll_offset / self._row_height)
        start_row = max(0, start_row - self._overscan_count)

        visible_count = int(body_height / self._row_height) + self._overscan_count + 1
        end_row = min(total - 1, start_row + visible_count)

        return (start_row, end_row)

    def _get_visible_row_range_dynamic(self: "VirtualTableHost", total: int, body_height: float) -> Tuple[int, int]:
        """动态行高模式下计算可见行范围"""
        self._ensure_row_heights_cache(total)

        # 二分查找起始行
        offsets = self._row_offsets_cache

        # 找到第一个 offset >= scroll_offset 的行
        scroll = self.scroll_offset
        start_row = 0
        if offsets:
            lo, hi = 0, len(offsets) - 1
            while lo < hi:
                mid = (lo + hi) // 2
                if offsets[mid] < scroll:
                    lo = mid + 1
                else:
                    hi = mid
            start_row = max(0, lo - 1)

        # 添加 overscan 缓冲区
        start_row = max(0, start_row - self._overscan_count)

        # 二分查找结束行：第一个 top >= viewport_bottom 的行，其前一行即为最后一个可见行
        # offsets[i] = 第 i 行的顶部 y 坐标，offsets[total] = 最后一行底部
        viewport_bottom = scroll + body_height
        end_row = total - 1  # 默认所有行可见
        if offsets:
            lo, hi = 0, len(offsets) - 1
            while lo < hi:
                mid = (lo + hi) // 2
                if offsets[mid] < viewport_bottom:
                    lo = mid + 1
                else:
                    hi = mid
            # lo 是第一个 offsets[lo] >= viewport_bottom 的索引
            # row lo-1 是顶部仍在视口内的最后一行
            end_row = max(0, lo - 1)

        end_row = min(total - 1, end_row + self._overscan_count)
        return (start_row, end_row)

    def _auto_wrap_columns(self: "VirtualTableHost", col_widths: List[float]) -> List[Tuple[str, float]]:
        """自动换行列的 ``(data_index, 单元格内容宽)`` 列表（行高计算共用口径）。"""
        metrics = table_metrics()
        cell_padding = float(metrics["cell_padding_x"])
        infos: List[Tuple[str, float]] = []
        for idx, col in enumerate(self._columns):
            if idx >= len(col_widths) or not col.visible:
                continue
            if self._is_selection_column(col) or self._is_row_series_column(col):
                continue
            if not self._column_auto_wraps(col):
                continue
            content_w = max(1.0, col_widths[idx] - cell_padding * 2)
            infos.append((col.data_index, content_w))
        return infos

    def _compute_row_height(self: "VirtualTableHost", row_idx: int, row_data: Optional[Dict] = None) -> float:
        """单行高度计算（行高缓存整体构建与脏行增量重算共用）。"""
        if row_data is None:
            row_data = self._get_row_data(row_idx)
        if row_data is not None and self._dynamic_row_heights:
            if self._row_height_func is not None:
                try:
                    return max(self._row_height * 0.5, float(self._row_height_func(row_data, row_idx)))
                except Exception:
                    return float(self._row_height)
            return self._auto_wrap_height(row_data, row_idx)
        return float(self._row_height)

    def _ensure_row_heights_cache(self: "VirtualTableHost", total: int):
        """确保行高缓存已计算（自动换行按列宽签名失效，单元格编辑按脏行增量重算）"""
        avail_w = max(self.width - self._v_scrollbar_width, 1.0)
        col_sig: Optional[Tuple[Any, ...]] = None
        col_widths: List[float] = []
        if self._auto_wrap_text:
            # width==0 时沿用 _auto_wrap_height 的 600 回退口径
            width_for_cols = avail_w if self.width > 0 else max(600.0 - self._v_scrollbar_width, 1.0)
            col_widths = self._get_col_widths(width_for_cols)
            col_sig = tuple(self._auto_wrap_columns(col_widths))

        if (
            self._row_heights_cache is not None
            and len(self._row_heights_cache) == total
            and (not self._auto_wrap_text or self._row_heights_col_sig == col_sig)
        ):
            dirty = self._row_heights_dirty_rows
            if not dirty:
                return
            cached_heights = self._row_heights_cache
            if self._row_offsets_cache is not None and len(self._row_offsets_cache) == total + 1:
                for i in dirty:
                    if 0 <= i < total:
                        cached_heights[i] = self._compute_row_height(i)
                self._row_offsets_cache = list(accumulate(cached_heights, initial=0.0))
                dirty.clear()
                return
            dirty.clear()

        heights: List[float] = []
        append = heights.append
        direct = (
            not getattr(self, "_tree_active", False)
            and self._sorted_indices is None
            and self._row_builder is None
        )
        data = self._data
        direct = direct and len(data) >= total
        base_h = float(self._row_height)
        if self._auto_wrap_text and self._row_height_func is None:
            # 纯自动换行快路径：字体 / 列宽 / 行高常量外提；单行文本跳过逐字符折行
            metrics = table_metrics()
            font = self._get_body_font()
            line_h = self._auto_wrap_line_height()
            extra = float(metrics["auto_wrap_extra"])
            wrap_infos = self._auto_wrap_columns(col_widths)
            font_size = float(font.size)
            half_size = font_size * 0.5
            wrap_fn = self._wrap_text_to_width
            for i in range(total):
                row_data = data[i] if direct else self._get_row_data(i)
                if row_data is None:
                    append(base_h)
                    continue
                max_lines = 1
                for field, content_w in wrap_infos:
                    val = row_data.get(field, "")
                    if val is None:
                        continue
                    text = val if isinstance(val, str) else str(val)
                    if not text:
                        continue
                    if "\n" not in text:
                        length = len(text)
                        if length * font_size <= content_w:
                            continue
                        if text.isascii() and length * half_size <= content_w:
                            continue
                    lines = wrap_fn(text, content_w, font)
                    if len(lines) > max_lines:
                        max_lines = len(lines)
                append(max(base_h, max_lines * line_h + extra))
        elif self._row_height_func is not None and not self._auto_wrap_text:
            # 用户行高回调：绑定局部变量，平铺数据直接索引
            func = self._row_height_func
            min_h = base_h * 0.5
            for i in range(total):
                row_data = data[i] if direct else self._get_row_data(i)
                if row_data is not None:
                    try:
                        h = max(min_h, float(func(row_data, i)))
                    except Exception:
                        h = base_h
                else:
                    h = base_h
                append(h)
        else:
            for i in range(total):
                append(self._compute_row_height(i, data[i] if direct else None))

        self._row_heights_cache = heights
        self._row_offsets_cache = list(accumulate(heights, initial=0.0))
        self._row_heights_width = avail_w
        self._row_heights_col_sig = col_sig
        self._row_heights_dirty_rows.clear()

    def _get_row_height_at(self: "VirtualTableHost", row_idx: int) -> float:
        """获取指定行的实际高度"""
        if not self._dynamic_row_heights:
            return float(self._row_height)
        total = self._get_total_row_count()
        self._ensure_row_heights_cache(total)
        if self._row_heights_cache and 0 <= row_idx < len(self._row_heights_cache):
            return self._row_heights_cache[row_idx]
        return float(self._row_height)

    def _get_row_y_position(self: "VirtualTableHost", row_idx: int) -> float:
        """获取指定行的 Y 坐标（相对于表格内容顶部）"""
        if not self._dynamic_row_heights:
            return row_idx * self._row_height
        total = self._get_total_row_count()
        self._ensure_row_heights_cache(total)
        if self._row_offsets_cache and 0 <= row_idx < len(self._row_offsets_cache):
            return self._row_offsets_cache[row_idx]
        return row_idx * self._row_height

    def _invalidate_row_heights(self: "VirtualTableHost"):
        """使行高缓存整体失效（数据 / 排序 / 结构变化时调用）。"""
        self._row_heights_cache = None
        self._row_offsets_cache = None
        self._row_heights_width = -1.0
        self._row_heights_col_sig = None
        self._row_heights_dirty_rows.clear()

    def _invalidate_row_heights_rows(self: "VirtualTableHost", row_indices: Iterable[int]) -> None:
        """标记指定显示行为脏行；缓存存在时下帧仅重算这些行并重建偏移前缀和。"""
        cache = self._row_heights_cache
        if cache is None:
            return
        total = len(cache)
        dirty = self._row_heights_dirty_rows
        for idx in row_indices:
            if 0 <= idx < total:
                dirty.add(idx)

    def _invalidate_row_heights_row(self: "VirtualTableHost", row_idx: int) -> None:
        """标记单个显示行为脏行（单元格编辑的增量路径）。"""
        self._invalidate_row_heights_rows((row_idx,))

    def _get_row_idx_at_y(self: "VirtualTableHost", local_y: float) -> int:
        """根据 Y 坐标（相对于表格左上角）获取行索引，支持动态行高。

        命中语义：表头、表尾汇总行、水平滚动条与 body 裁剪区之外一律返回 -1。
        旧实现只判表头，点击汇总行 / body 下界之外仍会命中最后一个数据行
        （可选中不可见的行、双击在裁剪区外开启编辑），因此区域守卫在此统一。
        """
        body = self._body_clip()
        if local_y < body[1] or local_y > body[1] + body[3]:
            return -1
        content_y = local_y - self._header_height + self.scroll_offset
        if not self._dynamic_row_heights:
            return int(content_y / self._row_height)
        total = self._get_total_row_count()
        self._ensure_row_heights_cache(total)
        if not self._row_offsets_cache:
            return int(content_y / self._row_height)
        # 二分查找
        offsets = self._row_offsets_cache
        lo, hi = 0, len(offsets) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if offsets[mid] <= content_y:
                lo = mid
            else:
                hi = mid - 1
        return lo

    def _get_visible_col_range(
        self: "VirtualTableHost", col_widths: List[float], min_col: int = 0
    ) -> Tuple[int, int]:
        """获取可见列范围（水平虚拟滚动，含 overscan 缓冲）

        坐标基准统一来自 ``_col_x_starts``（VT5/VT6）：列左边界已经是
        "内容绝对坐标 - 水平偏移" 的**视口坐标**，直接与视口 ``[0, viewport_width)``
        比较即可；旧实现把「从 start_col 起的相对累加」拿去和
        ``h_offset + viewport_width`` 的绝对坐标比较，偏移越大渲染列越多。

        ``min_col`` 供冻结列渲染使用：冻结列固定可见且单独绘制，滚动区
        可见列从第 ``frozen_col_count`` 列开始计算。
        """
        if not col_widths:
            return (0, 0)

        n = len(col_widths)
        low = max(0, min(min_col, n - 1))
        # 如果没有水平滚动需求，返回全部列
        if self._h_max_scroll <= 0:
            return (low, n - 1)

        viewport_width = self.width - self._v_scrollbar_width
        starts = self._col_x_starts(col_widths)

        # 起点：第一列右边界严格越过视口左侧（> 而非 >=，修掉边界多算一列）
        first = n - 1
        for i in range(low, n):
            w = col_widths[i]
            if w > 0 and starts[i] + w > 0:
                first = i
                break

        # 终点：最后一列左边界仍落在视口右边界之内（零宽隐藏列不算可见）
        last = first
        for i in range(first, n):
            if starts[i] >= viewport_width:
                break
            if col_widths[i] > 0:
                last = i

        start_col = max(low, first - self._overscan_count)
        end_col = min(n - 1, last + self._overscan_count)
        return (start_col, end_col)

    def _get_h_scroll_offset(self: "VirtualTableHost") -> float:
        """获取当前水平滚动偏移量"""
        return self._h_scroll_offset if self._h_max_scroll > 0 else 0

    @property
    def _v_scrollbar_width(self: "VirtualTableHost") -> float:
        """当前垂直滚动条实际占用的宽度（内容不超过视口时为 0）"""
        return self.scrollbar.fixed_size if (self.scrollbar and self.max_scroll > 0) else 0

    @property
    def _h_scrollbar_height(self: "VirtualTableHost") -> float:
        """当前水平滚动条实际占用的高度（内容不超过视口时为 0）"""
        return self._h_scrollbar.fixed_size if (self._h_scrollbar and self._h_max_scroll > 0) else 0

    # ===== 排序 =====

    def _check_tooltip_needed(self: "VirtualTableHost", row_idx: int, local_x: float, local_y: float):
        """检查单元格内容是否超长需要显示 tooltip（带 per-cell throttle）"""
        if not self._tooltip_enabled:
            return
        # throttle：同一 cell 内不重复检测
        col_idx = self._get_col_at(local_x)
        if self._tooltip_hovered_cell == (row_idx, col_idx):
            return
        # 鼠标移动到新 cell 才计算
        self._do_check_tooltip(row_idx, local_x, local_y, col_idx)

    def _do_check_tooltip(self: "VirtualTableHost", row_idx: int, local_x: float, local_y: float, col_idx: Optional[int] = None):
        """实际执行 tooltip 检测"""
        if col_idx is None:
            col_idx = self._get_col_at(local_x)
        if col_idx < 0 or col_idx >= len(self._columns):
            self._hide_tooltip()
            return

        col = self._columns[col_idx]
        row_data = self._get_row_data(row_idx)
        if not row_data:
            self._hide_tooltip()
            return

        value = row_data.get(col.data_index, "")
        # tooltip 显示原始完整值（format_value 可能截断文本，不适合 tooltip）
        text = "" if value is None else str(value)
        # format_value 结果用于单元格显示和截断检测
        display_text = col.format_value(value, row_data, row_idx)

        # 使用精确文本测量（render 阶段有 context，event 阶段回退估算）
        # 检测显示文本是否被截断（宽度超出列宽）
        text_width = self._measure_text_precise(display_text, self._get_body_font())
        col_widths = self._get_col_widths(self.width - self._v_scrollbar_width)
        col_width = col_widths[col_idx] if col_idx < len(col_widths) else 0

        # 判断是否需要 tooltip：
        # 1. 显示文本宽度超出列宽（被截断）
        # 2. 或原始值与显示文本不同（format_value 做了截断/转换）
        needs_tooltip = text_width > col_width - table_metrics()["tooltip_slack"] or (
            text != display_text and display_text.endswith("...")
        )

        if needs_tooltip:
            # F-TB-14：锚点必须按「单元格 + 冻结列绘制偏移」计算（与视觉矩形同源）。
            # 冻结列固定贴边、非冻结列随水平滚动，统一复用 _col_x_starts；旧的
            # 「-h_offset 逐列累加」算法在左 / 右冻结列上会错位。
            starts = self._col_x_starts(col_widths)
            cell_center_x = starts[col_idx] + col_width / 2
            cell_top_y = self._header_height + self._get_row_y_position(row_idx) - self.scroll_offset
            self._show_tooltip(text, cell_center_x, cell_top_y)
            self._tooltip_hovered_cell = (row_idx, col_idx)
        else:
            self._hide_tooltip()

    def _show_tooltip(self: "VirtualTableHost", text: str, local_x: float, local_y: float):
        """显示 Tooltip"""
        if self._cell_tooltip is None:
            try:
                from ....feedback.tooltip import Tooltip

                self._cell_tooltip = Tooltip(title=text, placement=TooltipPosition.TOP)
                if hasattr(self, "add_child"):
                    self.add_child(self._cell_tooltip)
            except Exception as e:
                logger.warning(f"Tooltip 创建失败: {e}")
                return
        else:
            self._cell_tooltip.title = text

        # 使用 show/hide 方法（通过 overlay 栈渲染，需要窗口绝对坐标）
        # tooltip 宽度由 Tooltip 组件根据视口自动计算（内容驱动 + 视口约束换行）
        abs_x, abs_y = self.get_absolute_position()
        self._cell_tooltip.show(abs_x + local_x, abs_y + local_y)
        self.request_repaint()

    def _hide_tooltip(self: "VirtualTableHost"):
        """隐藏 Tooltip"""
        if self._cell_tooltip is not None:
            self._cell_tooltip.hide()
            self._tooltip_hovered_cell = None
            self.request_repaint()

    def _check_header_tooltip_needed(self: "VirtualTableHost", local_x: float):
        """检查表头标题是否需要显示 tooltip（被截断时）"""
        if not self._tooltip_enabled:
            return
        col_idx = self._get_col_at(local_x)
        if col_idx < 0 or col_idx >= len(self._columns):
            self._hide_header_tooltip()
            return
        col = self._columns[col_idx]
        col_widths = self._get_col_widths(self.width - self._v_scrollbar_width)
        col_width = col_widths[col_idx] if col_idx < len(col_widths) else 0
        title = col.title
        truncated = self._get_title_text(col, col_width)
        # 标题与被截断后的文本不同 → 需要 tooltip
        if title != truncated:
            if self._header_tooltip_col != col_idx:
                # F-TB-14：表头 tooltip 锚点与表头视觉矩形同源（含冻结列偏移）
                starts = self._col_x_starts(col_widths)
                cell_center_x = starts[col_idx] + col_width / 2
                cell_top_y = 0  # 表头顶部
                self._show_tooltip(title, cell_center_x, cell_top_y)
                self._header_tooltip_col = col_idx
        else:
            self._hide_header_tooltip()

    def _hide_header_tooltip(self: "VirtualTableHost"):
        """隐藏表头 tooltip"""
        if self._header_tooltip_col >= 0:
            self._header_tooltip_col = -1
            self._hide_tooltip()

    def set_column_visible(self: "VirtualTableHost", col_key: str, visible: bool):
        """设置列可见性"""
        for col in self._columns:
            if col.key == col_key:
                col.visible = visible
                self._invalidate_col_widths()
                self.request_layout()
                self.request_repaint()
                return

    # ===== 列宽持久化 =====

    def get_column_widths(self: "VirtualTableHost") -> Dict[str, float]:
        """获取当前所有列的宽度（用于持久化存储）

        Returns:
            Dict[col_key, width] 包含手动调整后的列宽
        """
        # 始终通过 _get_col_widths 获取（内部处理 dirty 检查）
        widths = self._get_col_widths(self.width - self._v_scrollbar_width)
        result = {}
        for i, col in enumerate(self._columns):
            if i < len(widths) and not self._is_selection_column(col):
                result[col.key] = widths[i]
        return result

    def set_column_widths(self: "VirtualTableHost", widths: Dict[str, float]):
        """恢复列宽（从持久化存储加载）

        Args:
            widths: Dict[col_key, width]
        """
        self._manual_widths.update(widths)
        self._invalidate_col_widths()
        self.request_layout()
        self.request_repaint()

    def reset_column_widths(self: "VirtualTableHost"):
        """重置所有手动调整的列宽"""
        self._manual_widths.clear()
        self._invalidate_col_widths()
        self.request_layout()
        self.request_repaint()

    def get_column_order(self: "VirtualTableHost") -> List[str]:
        """获取当前列顺序（用于持久化存储）

        Returns:
            List[col_key] 按当前显示顺序的列 key 列表
        """
        return [col.key for col in self._visible_user_columns()]

    def set_column_order(self: "VirtualTableHost", order: List[str]):
        """恢复列顺序（从持久化存储加载）

        Args:
            order: List[col_key] 按期望顺序的列 key 列表
        """
        col_map = {col.key: col for col in self._visible_user_columns()}
        new_columns = []
        for key in order:
            if key in col_map:
                new_columns.append(col_map.pop(key))
        # 添加未在 order 中的列
        new_columns.extend(col_map.values())
        # 内部列（row_series_number / row_selection）固定在列首，顺序 series → selection
        internal = [
            col
            for col in (self._row_series_column, self._selection_column)
            if col is not None
        ]
        self._columns = internal + new_columns
        self._invalidate_col_widths()
        self.request_layout()
        self.request_repaint()

    # ===== 列拖拽排序 =====

    def move_column(self: "VirtualTableHost", from_idx: int, to_idx: int):
        """移动列到新位置（row_series_number / row_selection 内部列固定在列首，不参与移动）"""
        internal_count = (1 if self._row_series_column is not None else 0) + (
            1 if self._selection_column is not None else 0
        )
        if internal_count:
            if from_idx < internal_count:
                return
            to_idx = max(internal_count, to_idx)
        if (
            from_idx < 0
            or from_idx >= len(self._columns)
            or to_idx < 0
            or to_idx >= len(self._columns)
            or from_idx == to_idx
        ):
            return
        col = self._columns.pop(from_idx)
        self._columns.insert(to_idx, col)
        self._invalidate_content_cache()  # VT9：列顺序变化影响内容采样
        self.request_layout()
        self._on_viewport_changed()  # VT15：列拖拽后旧菜单行/列锚点失效

    # ===== 列筛选 =====

    def get_preferred_size(self: "VirtualTableHost") -> Tuple[float, float]:
        total = self._get_total_row_count()
        # 动态行高模式：总高取偏移缓存末项（O(1)，不再每次布局 sum 全表）
        if self._dynamic_row_heights:
            self._ensure_row_heights_cache(total)
            offsets = self._row_offsets_cache
            body_height = offsets[-1] if offsets else total * self._row_height
        else:
            body_height = total * self._row_height
        # 汇总行是表格自身的一部分，必须计入首选高度（VT7）；否则 layout 的
        # viewport_body_height 扣掉 summary 后会凭空算出垂直滚动，末行被挤出。
        h = self._header_height + body_height + self._summary_height
        # 所有模式都希望占满父容器宽度，返回 inf 由约束截断
        # 列宽分配由 _get_col_widths 根据实际 self.width 处理：
        #   - MIN 列吸收剩余空间
        #   - 无弹性列时按比例拉伸占满
        return (float("inf"), h)

    def layout(self: "VirtualTableHost", constraints: BoxConstraints) -> Tuple[float, float]:
        # 首选宽度恒为 inf：先落入约束宽度，避免自动换行行高在 get_preferred_size
        # 阶段先用旧宽度（或 0 回退值）全量构建一次后又在约束宽度下重建。
        early_w = constraints.constrain(float("inf"), 0.0)[0]
        if early_w != float("inf") and early_w > 0 and self.width != early_w:
            self.width = early_w
        pref_w, pref_h = self.get_preferred_size()

        # 布局出口/入口统一走 constraints（AGENTS §5、VT16）
        self.width, self.height = constraints.constrain(pref_w, pref_h)

        # 注意：不再无条件清空列宽缓存。
        # 宽度变化由 _get_col_widths 内部的 input_w 比对处理。

        total = self._get_total_row_count()
        # 动态行高模式：总高取偏移缓存末项（O(1)）
        if self._dynamic_row_heights:
            self._ensure_row_heights_cache(total)
            offsets = self._row_offsets_cache
            body_height = offsets[-1] if offsets else total * self._row_height
        else:
            body_height = total * self._row_height
        self._content_size = float(body_height)  # VT16：动态行高下内容总高是 float

        # 迭代计算滚动条需求：内容不超过视口时不显示对应滚动条。
        # 垂直/水平滚动条会互相占用空间，列宽分配也依赖可用宽度，需迭代至稳定。
        # 当水平滚动条出现时，扩展表格高度为其腾出空间，避免挤压 body 视口
        # 导致垂直滚动条因 h-scrollbar 占位而误触发（cascading effect）。
        # 容差（_SCROLL_EPS）：溢出量极小（<= 2px）时视为不溢出，
        # 避免窗口拖动在过渡点附近因 1-2px 振荡导致滚动条闪烁。
        _SCROLL_EPS = 2
        v_sb_size = self.scrollbar.fixed_size if self.scrollbar else 0
        h_sb_size = self._h_scrollbar.fixed_size if self._h_scrollbar else 0
        scrollbar_width: float = 0.0
        scrollbar_height: float = 0.0
        col_widths = []
        total_cols_width = 0.0
        for _ in range(3):
            viewport_body_height = (
                self.height
                - self._header_height
                - scrollbar_height
                - self._summary_height
            )
            self.max_scroll = max(0.0, body_height - viewport_body_height)
            if self.max_scroll <= _SCROLL_EPS:
                self.max_scroll = 0
            # 先根据垂直滚动需求确定 scrollbar_width，再用扣除后的可用宽度计算列宽
            scrollbar_width = v_sb_size if self.max_scroll > 0 else 0
            viewport_width = self.width - scrollbar_width
            col_widths = self._get_col_widths(viewport_width)
            total_cols_width = sum(col_widths)
            # 右侧冻结列不参与水平滚动：滚动范围 = 非冻结宽度 - 非冻结视口宽度
            right_count = max(0, min(getattr(self, "_right_frozen_col_count", 0), len(col_widths)))
            right_width = sum(col_widths[len(col_widths) - right_count :]) if right_count else 0.0
            self._h_max_scroll = max(0, (total_cols_width - right_width) - (viewport_width - right_width))
            if self._h_max_scroll <= _SCROLL_EPS:
                self._h_max_scroll = 0
            scrollbar_height = h_sb_size if self._h_max_scroll > 0 else 0
            # h-scrollbar 出现时扩展表格高度（pref_h + h_sb），使其不挤压 body 视口；
            # 受 constraints.max_height 约束（无法扩展时回退为挤压 body，与旧行为一致）
            target_height = pref_h + scrollbar_height
            self.height = constraints.constrain(self.width, target_height)[1]

        self.scroll_offset = max(0, min(self.scroll_offset, self.max_scroll))
        self._h_scroll_offset = max(0, min(self._h_scroll_offset, self._h_max_scroll))

        # 滚动条子组件：先更新滚动状态（layout 依赖 content_size），再走一次
        # layout(BoxConstraints)，最后用组件自己算出的尺寸定位（AGENTS §5/§19、VT16）。
        if self.scrollbar:
            self.scrollbar.update_scroll_state(self.scroll_offset, self.max_scroll, viewport_body_height, body_height)
            if self.max_scroll > 0:
                self.scrollbar.layout(
                    BoxConstraints.tight(max(1, scrollbar_width), max(1, viewport_body_height))
                )
                self.scrollbar.set_bounds_internal(
                    self.width - scrollbar_width,
                    self._header_height,
                    self.scrollbar.width,
                    self.scrollbar.height,
                )

        if self._h_scrollbar:
            self._h_scrollbar.update_scroll_state(
                self._h_scroll_offset, self._h_max_scroll, viewport_width, total_cols_width
            )
            if self._h_max_scroll > 0:
                self._h_scrollbar.layout(
                    BoxConstraints.tight(max(1, viewport_width), max(1, scrollbar_height))
                )
                self._h_scrollbar.set_bounds_internal(
                    0,
                    self.height - scrollbar_height,
                    self._h_scrollbar.width,
                    self._h_scrollbar.height,
                )

        # 自定义单元格组件 / 编辑器在 layout 阶段布局，render 只 paint（VT16）
        self._layout_custom_components(col_widths)
        self._layout_editor_component()
        self._layout_expand_components()
        # loading / error 状态子视图：tight 布局到 body 区（排除表头 / 表尾 / 滚动条）
        self._layout_state_view()

        # 唯一尺寸出口：所有中间改写都必须回到约束闭合
        self.width, self.height = constraints.constrain(self.width, self.height)
        return (self.width, self.height)

    def _drop_custom_component_children(self: "VirtualTableHost", live: set):
        """移除离开可见区的 custom_render 子组件（VT16）"""
        for key in list(self._custom_components):
            if key not in live:
                component = self._custom_components.pop(key)
                if component in self._children:
                    self.remove_child(component)

    def _layout_custom_components(self: "VirtualTableHost", col_widths: List[float]):
        """layout 阶段物化 custom_render 结果并布局 Component 子组件（VT16）。

        render() 主循环不再对 custom_render 返回的组件执行 ``layout()`` /
        ``set_bounds_internal()``：本方法是唯一的布局入口，组件作为表格子
        组件加入组件树，render 阶段从缓存取结果只做 ``paint``。
        """
        if not col_widths or not any(col.render is not None for col in self._columns):
            self._custom_render_cache.clear()
            self._drop_custom_component_children(set())
            return

        vis_start, vis_end = self._get_visible_col_range(col_widths)
        start_row, end_row = self._get_visible_row_range()
        total = self._get_total_row_count()
        starts = self._col_x_starts(col_widths)
        live: set = set()
        for row_idx in range(start_row, min(end_row, total - 1) + 1):
            row_data = self._get_row_data(row_idx)
            if row_data is None:
                continue
            row_y = self._header_height + self._get_row_y_position(row_idx) - self.scroll_offset
            row_h = self._get_row_height_at(row_idx)
            for col_idx in range(vis_start, min(vis_end, len(self._columns) - 1) + 1):
                col = self._columns[col_idx]
                if col.render is None:
                    continue
                key = (row_idx, col.key)
                live.add(key)
                try:
                    result = col.render(row_data.get(col.data_index, ""), row_data, row_idx)
                except Exception as e:
                    logger.warning("custom_render 失败 (row=%s, col=%s): %s", row_idx, col.key, e)
                    result = None
                self._custom_render_cache[key] = result
                if hasattr(result, "layout") and hasattr(result, "render"):
                    component: Any = result  # duck-typed Component（可为任意自定义组件）
                    previous = self._custom_components.get(key)
                    if previous is not component:
                        if previous is not None and previous in self._children:
                            self.remove_child(previous)
                        self.add_child(component)
                        self._custom_components[key] = component
                    component.layout(BoxConstraints.tight(max(1, col_widths[col_idx]), max(1, row_h)))
                    component.set_bounds_internal(starts[col_idx], row_y, component.width, component.height)
                elif key in self._custom_components:
                    old = self._custom_components.pop(key)
                    if old in self._children:
                        self.remove_child(old)
        self._drop_custom_component_children(live)
        for key in list(self._custom_render_cache):
            if key not in live:
                del self._custom_render_cache[key]

    def _body_clip(self: "VirtualTableHost") -> Tuple[float, float, float, float]:
        """body 可见矩形 ``(x, y, w, h)``（VT7 统一口径）。

        不含表头、表尾汇总行与水平滚动条；数据行、焦点框、编辑器的裁剪
        一律使用本矩形，避免汇总行落在 body 裁剪区内与数据行重叠。
        """
        return (
            0.0,
            self._header_height,
            self.width - self._v_scrollbar_width,
            max(
                0.0,
                self.height
                - self._header_height
                - self._summary_height
                - self._h_scrollbar_height,
            ),
        )

    def _layout_state_view(self: "VirtualTableHost") -> None:
        """把 loading / error 状态子视图 tight 布局到 body 区域（AGENTS §5 / §19）。

        口径与 ``_body_clip`` 一致：排除表头、表尾汇总行与水平滚动条；
        状态视图自身尺寸取 tight 约束（Center 铺满 body，内部 Spin / Alert 居中）。

        空态主体仍是绘制型；若 ``empty_tip`` 配置了 ``extra`` 操作组件
        （F-TB-16），在这里同步并布局，保证其命中 / 绘制与空态文案同源。
        """
        host: Any = self
        host._sync_empty_extra_view()
        host._layout_empty_extra_view()
        view = self._state_view
        if view is None:
            return
        body_x, body_y, body_w, body_h = self._body_clip()
        width = max(1.0, body_w)
        height = max(1.0, body_h)
        view.layout(BoxConstraints.tight(width, height))
        view.set_bounds_internal(body_x, body_y, view.width, view.height)

    # ===== 渲染 =====

    def render(self: "VirtualTableHost", context: IGraphicsContext):
        # 容器表面：默认取 Table 组件 token ``bg``（bg_container）并绘制 8 圆角，
        # 显式 ``background_color`` 覆盖；与 ``bordered`` 外框同圆角（§2.4 / §5#9）。
        radius = float(getattr(self, "effective_border_radius", 0.0))
        surface = getattr(self, "background_color", None)
        if surface is None:
            surface = self._tokens()["bg"]
        surface_rect = Rect(0.0, 0.0, self.width, self.height)
        context.draw_rectangle(surface_rect, fill_color=surface, radius=radius)

        # 表头 / 行 / 表尾 / 空态统一裁剪到圆角表面内（避免方角填充盖住表面圆角）；
        # 边框与滚动条在裁剪之外绘制，保持贴边完整。
        context.save_clip()
        path = None
        if radius > 0 and hasattr(context, "create_path"):
            path = context.create_path()
            path.add_rect(surface_rect, radius)
            context.clip_path(path)
        try:
            col_widths = self._render_surface_content(context)
        finally:
            if path is not None:
                path.dispose()
            context.restore_clip()

        # 4. 边框（圆角与表面同源；bordered=False 时不绘制）
        if self._border:
            self._render_borders(context, col_widths)

        # 5. 垂直滚动条（内容不超过视口时不显示）
        if self.scrollbar and self.scrollbar.visible and self.max_scroll > 0:
            self.scrollbar.paint(context)

        # 6. 水平滚动条
        if self._h_scrollbar and self._h_scrollbar.visible and self._h_max_scroll > 0:
            self._h_scrollbar.paint(context)

    def _render_surface_content(self: "VirtualTableHost", context: IGraphicsContext) -> List[float]:
        """圆角表面内的内容：表头 / 数据行 / 状态 / 表尾 / 展开详情；返回列宽。"""
        # disabled 只禁交互：进入禁用态时清理残留的 hover 行高亮（F-TB-07）。
        # 仅清交互锚点，不触碰选中 / 斑马纹等语义底色（AGENTS §6）。
        if self.disabled and (self._hovered_row != -1 or self._hovered_col != -1):
            self._hovered_row = -1
            self._hovered_col = -1
        # P0 优化：注入渲染上下文供精确文本测量使用
        self._set_measure_context(context)
        col_widths = self._get_col_widths(self.width - self._v_scrollbar_width)
        h_offset = self._get_h_scroll_offset()
        # 水平虚拟化：仅渲染可见列范围（含 overscan 缓冲）
        vis_start, vis_end = self._get_visible_col_range(col_widths)

        # 实际可见的滚动条尺寸（内容不超过视口时不显示对应滚动条）
        v_sb_w = self._v_scrollbar_width

        # 1. 渲染冻结列区域（如果有）
        if self._frozen_col_count > 0 or getattr(self, "_right_frozen_col_count", 0) > 0:
            self._render_frozen_cols(context, col_widths)
        else:
            # 普通表头（应用水平偏移 + 可见列范围）
            context.save_clip()
            context.clip_rect(0, 0, self.width - v_sb_w, self._header_height)
            self._render_header(context, col_widths, start_col=vis_start, end_col=vis_end + 1, offset_x=-h_offset)
            context.restore_clip()

            # 普通数据行（应用水平偏移 + 可见列范围），裁剪统一用 body 矩形
            context.save_clip()
            context.clip_rect(*self._body_clip())
            self._render_rows(
                context,
                col_widths,
                start_col=vis_start,
                end_col=vis_end + 1,
                offset_x=-h_offset,
                with_expand=True,
            )
            # 渲染焦点单元格边框 / 编辑器（列坐标由 _col_x_start 统一给出）
            self._render_focus_cell(context, col_widths)
            self._render_editor_overlay(context, col_widths)
            context.restore_clip()

        # 2. 空 / 加载 / 错误状态（优先级 loading > error > 空态；状态视图在行之上、
        #    边框之下绘制：error 用容器底色遮住陈旧行，loading 保留行仅叠加指示器）
        #    空态 extra 操作组件（F-TB-16）在绘制期同步：首次挂载需补一帧布局，
        #    与 Chart 状态视图「绘制期切换 → 补 request_layout」策略一致。
        host: Any = self
        if host._sync_empty_extra_view():
            self.request_layout()
        if self._state_view is not None:
            self._render_state_view(context)
        elif self._get_total_row_count() == 0:
            self._render_empty_tip(context)

        # 3. 表尾汇总行
        if self._summary_config:
            self._render_summary(context, col_widths, offset_x=-h_offset)

        # 3.1 展开行详情 + 展开指示三角（状态视图激活时被覆盖，不再绘制）
        if self._state_view is None:
            self._render_expand_details(context)
            self._render_expand_carets(context)
        return col_widths

    def _render_summary(self: "VirtualTableHost", context: IGraphicsContext, col_widths: List[float], offset_x: float = 0):
        """渲染表尾汇总行"""
        if not self._summary_config:
            return

        summary_y = (
            self.height
            - self._summary_height
            - (self._h_scrollbar.fixed_size if self._h_scrollbar and self._h_max_scroll > 0 else 0)
        )
        self._render_summary_background(context, summary_y)

        tokens = self._tokens()
        font = Font(size=int(tokens["summary_font_size"]), weight=theme_manager.current_theme.font_weight_strong)
        text_color = tokens["summary_color"]
        border_color = tokens["border"]
        cells_config = self._summary_config.get("cells", {})
        auto_sum = self._summary_config.get("auto_sum", False)

        cx = offset_x
        for i, col in enumerate(self._columns):
            if i >= len(col_widths):
                break
            if not col.visible:
                cx += col_widths[i]
                continue

            cell_config = cells_config.get(col.key, {})
            cell_text = self._get_summary_cell_text(col, cell_config, auto_sum)

            self._render_summary_cell(
                context,
                cell_text,
                cell_config,
                col.align,
                cx,
                summary_y,
                col_widths[i],
                font,
                text_color,
                border_color,
                i,
            )
            cx += col_widths[i]

    def _render_summary_background(self: "VirtualTableHost", context: IGraphicsContext, summary_y: float):
        """绘制汇总行背景和顶部边框。

        F-TB-11：表尾是「表内填充」而非页面底，底色取中性填充 token
        ``fill_secondary``（不再用页面级 ``bg_layout``）。
        """
        summary_rect = Rect(0, summary_y, self.width, self._summary_height)
        bg_color = self._tokens()["summary_bg"]
        context.draw_rectangle(summary_rect, fill_color=bg_color)

        border_color = self._tokens()["border"]
        context.draw_line(0, summary_y, self.width, summary_y, border_color, 1)

    def _get_summary_cell_text(self: "VirtualTableHost", col: TableColumn, cell_config: Dict, auto_sum: bool) -> str:
        """获取汇总单元格文本（含自动求和；按内容版本缓存，避免每帧全表求和）"""
        text: str = cell_config.get("text", "")
        if not (auto_sum and not text):
            return text
        base_sig = (self._content_version, id(self._data), self._row_count)
        if self._summary_sum_sig != base_sig:
            self._summary_sum_cache.clear()
            self._summary_sum_sig = base_sig
        cached = self._summary_sum_cache.get(col.key)
        if cached is not None:
            return cached
        computed = ""
        try:
            values = []
            for row_data in self._data:
                v = row_data.get(col.data_index)
                if v is not None:
                    values.append(float(v))
            if values:
                total = sum(values)
                computed = str(int(total)) if total == int(total) else f"{total:.2f}"
        except (ValueError, TypeError):
            pass
        self._summary_sum_cache[col.key] = computed
        return computed

    def _render_summary_cell(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        text: str,
        cell_config: Dict,
        col_align: "TableColumnAlign",
        cx: float,
        summary_y: float,
        col_width: float,
        font: Font,
        text_color: Color,
        border_color: Color,
        col_idx: int,
    ):
        """渲染单个汇总单元格"""
        padding = float(table_metrics()["summary_padding_x"])
        align = cell_config.get("align", col_align)
        content_w = col_width - padding * 2
        est_text_w = self._measure_text(text)
        text_offset = self._align_text_offset(align, content_w, est_text_w)

        text_x = cx + padding + text_offset
        summary_font_size = float(self._tokens()["summary_font_size"])
        cell_rect = Rect(
            text_x,
            summary_y + (self._summary_height - summary_font_size) / 2,
            max(1, content_w),
            summary_font_size,
        )

        actual_text_color = text_color
        if "color" in cell_config:
            # 用户在 summary 配置中提供的颜色（str / tuple / Color）
            actual_text_color = Color.from_hex(cell_config["color"])

        context.draw_text(str(text), cell_rect, font, actual_text_color)

        if col_idx > 0 and self._border:
            context.draw_line(cx, summary_y, cx, summary_y + self._summary_height, border_color, 1)

    def _render_focus_cell(self: "VirtualTableHost", context: IGraphicsContext, col_widths: List[float]):
        """渲染焦点单元格（列坐标统一走 _col_x_start，VT5）。

        F-TB-05：原「2px 实心 primary 边框」改为全仓统一 focus-visible 焦点环
        （2px 10% primary 扩散外环 + 1px primary 边框，见 ``ui/_focus_ring.py``），
        与 Button / Input 等组件的焦点视觉一致；只重绘、不触发布局。

        焦点环画在单元格**内缘**：表格 body / 冻结列都有 clip，外扩会被相邻
        单元格与 body 边界裁掉；内缩 ``spread`` 后外侧描边正好落在单元格最外
        2px，视觉与 antd 的单元格 focus outline 一致。
        """
        if self._focused_cell is None or self._editing_cell is not None:
            return
        # focus-visible：指针点选（如点行选中）后不画环，键盘导航 / Tab 才画
        focus_manager = getattr(self.get_root_window(), "focus_manager", None)
        checker = getattr(focus_manager, "is_focus_visible", None)
        if checker is not None and not checker():
            return
        row_idx, col_idx = self._focused_cell
        if col_idx < 0 or col_idx >= len(col_widths):
            return
        total = self._get_total_row_count()
        if row_idx < 0 or row_idx >= total:
            return

        cx = self._col_x_start(col_idx, col_widths)
        row_y = self._header_height + self._get_row_y_position(row_idx) - self.scroll_offset
        row_h = self._get_row_height_at(row_idx)

        cell_w = col_widths[col_idx]
        spread = float(FOCUS_RING_SPREAD)
        if cell_w <= spread * 2.0 or row_h <= spread * 2.0:
            return
        paint_focus_ring(
            context,
            Rect(cx + spread, row_y + spread, cell_w - spread * 2.0, row_h - spread * 2.0),
            radius=float(resolve_component_tokens("Table", self._size)["focus_ring_radius"]),
            border_width=theme_manager.current_theme.line_width,
        )

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环在布局矩形外绘制，保守外扩（AGENTS §18）。"""
        return focus_ring_bounds(self.width, self.height)

    def _render_frozen_cols(self: "VirtualTableHost", context: IGraphicsContext, col_widths: List[float]):
        """渲染带冻结列的表格"""
        frozen_width = sum(col_widths[i] for i in range(min(self._frozen_col_count, len(col_widths))))
        h_offset = self._get_h_scroll_offset()
        # 非冻结区域可见列范围（含 overscan 缓冲），仅对非冻结列虚拟化
        vis_start, vis_end = self._get_visible_col_range(col_widths, min_col=self._frozen_col_count)
        # 限定到非冻结列范围
        non_frozen_start = max(self._frozen_col_count, vis_start)
        non_frozen_end = max(self._frozen_col_count - 1, vis_end)

        # body 矩形（含表头之外的所有数据区），汇总行不落在任何裁剪区内
        body = self._body_clip()
        body_bottom = body[1] + body[3]
        right_count = max(0, min(getattr(self, "_right_frozen_col_count", 0), len(col_widths)))
        right_width = sum(col_widths[len(col_widths) - right_count :]) if right_count else 0.0
        non_frozen_clip_right = max(frozen_width, self.width - self._v_scrollbar_width - right_width)

        # --- 非冻结区域（可滚动） ---
        context.save_clip()
        context.clip_rect(frozen_width, 0, max(0.0, non_frozen_clip_right - frozen_width), body_bottom)
        # 非冻结表头：应用水平偏移 + 可见列范围
        self._render_header(
            context,
            col_widths,
            start_col=non_frozen_start,
            end_col=non_frozen_end + 1,
            offset_x=-h_offset,
        )
        # 非冻结数据行
        context.save_clip()
        context.clip_rect(
            frozen_width, body[1], max(0.0, non_frozen_clip_right - frozen_width), body[3]
        )
        self._render_rows(
            context,
            col_widths,
            start_col=non_frozen_start,
            end_col=non_frozen_end + 1,
            offset_x=-h_offset,
            with_expand=True,
        )
        context.restore_clip()
        context.restore_clip()

        # --- 冻结区域（不随水平滚动） ---
        context.save_clip()
        context.clip_rect(0, 0, frozen_width, body_bottom)
        # 冻结列表头
        self._render_header(context, col_widths, end_col=self._frozen_col_count)
        # 冻结列数据行
        context.save_clip()
        context.clip_rect(0, body[1], frozen_width, body[3])
        self._render_rows(context, col_widths, end_col=self._frozen_col_count)
        context.restore_clip()
        context.restore_clip()

        # 冻结列右侧分割线
        border_color = self._tokens()["border"]
        context.draw_line(frozen_width, 0, frozen_width, self.height, border_color, 2)

        # 焦点框 / 编辑器：按统一列坐标定位（VT5），并裁剪到各自所属的冻结 / 滚动区域，
        # 避免编辑冻结列时编辑器被画到滚动后的位置，或非冻结编辑器盖住冻结列。
        frozen = max(0, min(self._frozen_col_count, len(col_widths)))
        overlays = []
        if self._focused_cell is not None and self._editing_cell is None:
            overlays.append(("focus", self._focused_cell[1]))
        if self._editing_cell is not None:
            overlays.append(("editor", self._editing_cell[1]))
        for kind, col_idx in overlays:
            if not 0 <= col_idx < len(col_widths):
                continue
            context.save_clip()
            if col_idx < frozen:
                context.clip_rect(0, body[1], frozen_width, body[3])
            else:
                context.clip_rect(frozen_width, body[1], self.width - frozen_width, body[3])
            if kind == "focus":
                self._render_focus_cell(context, col_widths)
            else:
                self._render_editor_overlay(context, col_widths)
            context.restore_clip()

        self._render_right_frozen_cols(context, col_widths)

    def _render_right_frozen_cols(self: "VirtualTableHost", context: IGraphicsContext, col_widths: List[float]):
        """右侧冻结列：固定贴住视口右缘，不随水平滚动。"""
        count = max(0, min(getattr(self, "_right_frozen_col_count", 0), len(col_widths)))
        if count <= 0:
            return
        n = len(col_widths)
        start = n - count
        right_width = sum(col_widths[start:])
        x0 = max(0.0, self.width - self._v_scrollbar_width - right_width)
        prefix = sum(col_widths[:start])
        offset_x = x0 - prefix
        body = self._body_clip()
        body_bottom = body[1] + body[3]

        context.save_clip()
        context.clip_rect(x0, 0, right_width, body_bottom)
        self._render_header(context, col_widths, start_col=start, end_col=n, offset_x=offset_x)
        context.save_clip()
        context.clip_rect(x0, body[1], right_width, body[3])
        self._render_rows(context, col_widths, start_col=start, end_col=n, offset_x=offset_x)
        context.restore_clip()

        frozen = max(0, min(self._frozen_col_count, n))
        overlays = []
        if self._focused_cell is not None and self._editing_cell is None:
            overlays.append(("focus", self._focused_cell[1]))
        if self._editing_cell is not None:
            overlays.append(("editor", self._editing_cell[1]))
        for kind, col_idx in overlays:
            if not start <= col_idx < n or col_idx < frozen:
                continue
            context.save_clip()
            context.clip_rect(x0, body[1], right_width, body[3])
            if kind == "focus":
                self._render_focus_cell(context, col_widths)
            else:
                self._render_editor_overlay(context, col_widths)
            context.restore_clip()
        context.restore_clip()

        border_color = self._tokens()["border"]
        context.draw_line(x0, 0, x0, self.height, border_color, 2)

    def _render_header(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        col_widths: List[float],
        start_col: int = 0,
        end_col: Optional[int] = None,
        offset_x: float = 0,
    ):
        """渲染表头（支持多级分组和省略号）

        当 self._header_groups 有值时，渲染两级表头：
        - 上层：分组标题
        - 下层：各列标题
        """
        # 表头底色走 Table 组件 token（默认 = colorFillQuaternary）
        header_bg_color = self._tokens()["header_bg"]
        # 表头背景宽度需覆盖所有列（水平滚动时背景应填充所有列区域）
        total_cols_width = sum(col_widths)
        header_bg_width = max(self.width, total_cols_width)
        header_rect = Rect(offset_x, 0, header_bg_width, self._header_height)
        context.draw_rectangle(header_rect, fill_color=header_bg_color)

        tokens = self._tokens()
        font = Font(size=int(tokens["header_font_size"]), weight=theme_manager.current_theme.font_weight_strong)
        text_color = tokens["header_color"]
        border_color = tokens["border"]

        if end_col is None:
            end_col = len(self._columns)

        header_groups = self._header_groups or []
        use_groups = bool(header_groups)
        header_padding = float(table_metrics()["header_padding_x"])
        if use_groups:
            # 固定两层表头：分组行 + 列标题行（本轮仅支持 2 级，VT17）。
            # _header_levels 参与渲染：嵌套分组的子列展平到顶层分组标题的 span，
            # 避免嵌套 group 因没有 cols 而被整组跳过（标题塌陷）。
            level_height = self._header_height / 2
            flatten_nested = self._header_levels >= 2
            group_row_y = 0
            title_row_y = 0 + level_height
            # 构建列 key -> 索引映射
            col_key_to_idx = {col.key: i for i, col in enumerate(self._columns)}

            # 先绘制分组行背景（覆盖整个分组行区域，避免列标题渲染时溢出遮挡）
            context.draw_rectangle(
                Rect(offset_x, 0, header_bg_width, level_height),
                fill_color=header_bg_color,
                border_width=0,
            )

            # 绘制分组标题（仅一次）
            cx = offset_x
            for group in header_groups:
                cols = list(group.get("cols", []))
                if flatten_nested:
                    for sub in group.get("groups", []):
                        cols.extend(sub.get("cols", []))
                title = group.get("title", "")
                col_indices = [col_key_to_idx.get(k, -1) for k in cols]
                col_indices = [idx for idx in col_indices if idx >= 0]
                if not col_indices:
                    continue
                min_idx = min(col_indices)
                max_idx = max(col_indices)
                span_width = sum(col_widths[i] for i in range(min_idx, max_idx + 1) if i < len(col_widths))
                # 绘制分组标题（居中；字号走 header_font_size token）
                group_font_size = float(self._tokens()["header_font_size"])
                cell_rect = Rect(
                    cx + header_padding,
                    group_row_y + (level_height - group_font_size) / 2,
                    span_width - header_padding * 2,
                    group_font_size,
                )
                context.draw_text(title, cell_rect, font, text_color)
                # 分组底部边框
                context.draw_line(
                    cx, group_row_y + level_height, cx + span_width, group_row_y + level_height, border_color, 1
                )
                # 分组右侧分割线
                if self._border:
                    context.draw_line(
                        cx + span_width, group_row_y, cx + span_width, group_row_y + level_height, border_color, 1
                    )
                cx += span_width

            # 下层：各列标题（在分组行之下，不会遮挡分组标题）
            self._render_column_titles(
                context,
                col_widths,
                title_row_y,
                level_height,
                offset_x,
                font,
                text_color,
                border_color,
                start_col,
                end_col,
            )
        else:
            # 单层表头
            self._render_column_titles(
                context,
                col_widths,
                0,
                self._header_height,
                offset_x,
                font,
                text_color,
                border_color,
                start_col,
                end_col,
            )

        # 表头底部横线
        header_bottom = self._header_height
        context.draw_line(
            offset_x, header_bottom, offset_x + self.width, header_bottom, border_color, 1
        )

    def _render_column_titles(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        col_widths: List[float],
        header_y: float,
        row_height: float,
        offset_x: float,
        font: Font,
        text_color: Color,
        border_color: Color,
        start_col: int = 0,
        end_col: Optional[int] = None,
    ):
        """渲染各列标题（支持省略号）"""
        if end_col is None:
            end_col = len(self._columns)
        header_bottom = header_y + row_height

        cx = offset_x
        for i in range(len(col_widths)):
            if i < start_col:
                cx += col_widths[i]
                continue
            if i >= end_col:
                break

            col = self._columns[i]
            if not col.visible:
                cx += col_widths[i]
                continue

            # 排序列表头底色：已排序 / 悬停排序列表头（antd headerSortActiveBg / HoverBg）
            tokens = self._tokens()
            if col.sorter:
                if any(sk == col.key for sk, _order in self._sort_states):
                    context.draw_rectangle(
                        Rect(cx, header_y, col_widths[i], row_height),
                        fill_color=tokens["header_sort_active_bg"],
                    )
                elif self._hovered_col == i:
                    context.draw_rectangle(
                        Rect(cx, header_y, col_widths[i], row_height),
                        fill_color=tokens["header_sort_hover_bg"],
                    )

            self._render_single_col_title(
                context, col, cx, header_y, col_widths[i], row_height, font, text_color, i
            )

            # 列间垂直分割线
            if i > start_col and self._border:
                context.draw_line(cx, header_y, cx, header_bottom, self._tokens()["header_split"], 1)

            # 排序指示器
            self._render_sort_indicator(context, col, cx, col_widths[i], header_y, row_height)

            cx += col_widths[i]

        # 最右侧分割线
        if self._border and end_col == len(self._columns):
            context.draw_line(cx, header_y, cx, header_bottom, border_color, 1)

    def _get_title_text(self: "VirtualTableHost", col: TableColumn, col_width: float) -> str:
        """获取标题文本（如需省略号截断）"""
        title = col.title
        if self._ellipsis:
            padding = float(table_metrics()["ellipsis_reserve"])
            title = self._truncate_to_width(title, col_width - padding)
        return title

    def _render_single_col_title(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        col: TableColumn,
        cx: float,
        header_y: float,
        col_width: float,
        row_height: float,
        font: Font,
        text_color: Color,
        col_idx: int = -1,
    ):
        """渲染单个列标题"""
        # 拖拽中的列高亮提示
        if self._dragging_col_idx == col_idx:
            hl_color = theme_manager.current_theme.text_selection_bg
            context.draw_rectangle(Rect(cx, header_y, col_width, row_height), fill_color=hl_color)
            context.draw_rectangle(
                Rect(cx, header_y, col_width, row_height),
                fill_color=None,
                border_color=theme_manager.current_theme.primary,
                border_width=int(theme_manager.current_theme.line_width),
                radius=float(resolve_component_tokens("Table", self._size)["header_indicator_radius"]),
            )

        if self._is_selection_column(col):
            self._render_selection_header(context, cx, header_y, col_width, row_height)
            return

        if self._is_row_series_column(col):
            config = self._row_series_number
            if config is not None and config.selection_type == "checkbox" and config.header_type == "checkbox":
                self._render_selection_header(context, cx, header_y, col_width, row_height)
                return
            if config is not None:
                header_style = config.resolve_header_style()
                raw_color = header_style.get("color")
                if raw_color:
                    text_color = _row_series_color(raw_color, text_color)

        if col.cell_type == TableCellType.CHECKBOX:
            self._render_header_checkbox(context, col, cx, header_y, col_width, row_height)
            return

        title_text = self._get_title_text(col, col_width)
        # 表头文字左内边距 / 右侧省略号+排序指示器预留统一走 metrics（P2-1/P2-2）。
        header_metrics = table_metrics()
        trailing = float(header_metrics["ellipsis_reserve"])
        header_font_size = float(self._tokens()["header_font_size"])
        cell_rect = Rect(
            cx + float(header_metrics["header_padding_x"]),
            header_y + (row_height - header_font_size) / 2,
            col_width - trailing,
            header_font_size,
        )
        context.draw_text(title_text, cell_rect, font, text_color)

    def _render_sort_indicator(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        col: TableColumn,
        cx: float,
        col_width: float,
        header_y: float,
        row_height: float,
    ):
        """渲染列排序指示器（上下三角）"""
        sort_info = None
        for si, (sk, so) in enumerate(self._sort_states):
            if sk == col.key:
                sort_info = (si, so)
                break

        if not col.sorter:
            return

        # 三角形定位（列右侧）：宽高 / 列右间距统一读 table metrics
        # （默认值 = 迁移前字面量：16 / 16 / 4，零视觉变化）。
        sort_metrics = table_metrics()
        rect_w = float(sort_metrics["sort_indicator_size"])
        rect_h = rect_w
        rect_x = cx + col_width - rect_w - float(sort_metrics["sort_indicator_gap"])
        rect_y = header_y + (row_height - rect_h) / 2
        center_x = rect_x + rect_w / 2

        # 三角形颜色
        is_sorted = sort_info is not None
        order = sort_info[1] if sort_info is not None else ""
        primary = theme_manager.current_theme.primary
        disabled = theme_manager.current_theme.text_disabled
        up_color = primary if is_sorted and order == "ascend" else disabled
        down_color = primary if is_sorted and order == "descend" else disabled

        t = float(sort_metrics["sort_indicator_arrow_size"])  # 三角形半宽

        # 上三角（填充路径）：基线位置 = 指示器高度的 up ratio（默认 30%）
        up_y = rect_y + rect_h * float(sort_metrics["sort_indicator_up_ratio"]) / 100.0
        path = context.create_path()
        path.move_to(center_x, up_y - t)
        path.line_to(center_x - t, up_y)
        path.line_to(center_x + t, up_y)
        path.close()
        context.draw_path(path, fill_color=up_color)
        path.dispose()

        # 下三角（填充路径）：基线位置 = 指示器高度的 down ratio（默认 70%）
        down_y = rect_y + rect_h * float(sort_metrics["sort_indicator_down_ratio"]) / 100.0
        path = context.create_path()
        path.move_to(center_x - t, down_y)
        path.line_to(center_x + t, down_y)
        path.line_to(center_x, down_y + t)
        path.close()
        context.draw_path(path, fill_color=down_color)
        path.dispose()

        # 多列排序序号（F-TB-15）：序号是常规表头信息而非密集 HUD / 角标，
        # 字号取 ``font_size_sm``（12）——``font_size_xs``（10）低于 antd 最小
        # 正文 12，仅允许密集 HUD / 角标使用（如工具栏图标内数字）。
        if self._multiple_sort and sort_info is not None and len(self._sort_states) > 1:
            number_gap = float(sort_metrics["sort_indicator_number_gap"])
            num_font_size = int(resolve_component_tokens("Table", self._size)["sort_number_font_size"])
            num_font = Font(size=num_font_size, weight=int(theme_manager.current_theme.font_weight_strong))
            context.draw_text(
                str(sort_info[0] + 1),
                Rect(
                    rect_x + rect_w + number_gap,
                    rect_y + (rect_h - num_font_size) / 2,
                    num_font_size - number_gap,
                    num_font_size,
                ),
                num_font,
                primary,
            )

    def _render_rows(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        col_widths: List[float],
        start_col: int = 0,
        end_col: Optional[int] = None,
        offset_x: float = 0,
        with_expand: bool = False,
    ):
        """渲染数据行（P0 优化：缓存 Font/Color，避免每帧重复创建）"""
        font = self._get_body_font()
        text_color = self._tokens()["text"]

        start_row, end_row = self._get_visible_row_range()
        total = self._get_total_row_count()

        if end_col is None:
            end_col = len(self._columns)

        # 行背景宽度覆盖全部列宽（水平滚动时背景应填充所有列）—— 在循环外计算一次
        total_content_w = sum(col_widths)
        row_bg_width = max(self.width, total_content_w)
        sorted_keys = {sk for sk, _order in self._sort_states}
        body_sort_bg = self._tokens()["body_sort_bg"]

        for row_idx in range(start_row, end_row + 1):
            if row_idx >= total:
                break
            row_data = self._get_row_data(row_idx)
            if row_data is None:
                continue

            row_y = self._header_height + self._get_row_y_position(row_idx) - self.scroll_offset
            row_h = self._get_row_height_at(row_idx)
            row_rect = Rect(offset_x, row_y, row_bg_width, row_h)

            # 行背景
            self._render_row_background(context, row_idx, row_rect)

            # 渲染每个单元格
            cx = offset_x
            for i in range(len(col_widths)):
                if i < start_col:
                    cx += col_widths[i]
                    continue
                if i >= end_col:
                    break

                col = self._columns[i]
                if not col.visible:
                    cx += col_widths[i]
                    continue

                cell_value = row_data.get(col.data_index, "")
                cell_width = col_widths[i]
                # 展开行：单元格仍以基础行高垂直居中，详情区在基础行下方绘制
                cell_height = self._get_row_base_height(row_idx)
                if col.key in sorted_keys:
                    context.draw_rectangle(
                        Rect(cx, row_y, cell_width, cell_height),
                        fill_color=body_sort_bg,
                    )

                # 空文本单元格：仅普通文本列（自定义 render / 内部列 / 非文本类型
                # 的既有渲染路径不变）。
                is_empty_text_cell = (
                    (cell_value is None or cell_value == "")
                    and col.render is None
                    and col.cell_type == TableCellType.TEXT
                    and not self._is_selection_column(col)
                    and not self._is_row_series_column(col)
                )
                if is_empty_text_cell:
                    # 空单元格占位（F-TB-10 / F-TB-16）：绘制 "-"（text_tertiary），
                    # 对齐与普通文本单元格一致；有值的单元格（含长文本 ellipsis +
                    # tooltip）保持既有渲染路径不变。cell_style 与普通文本单元格同源。
                    style = self._resolve_cell_style(col, cell_value, row_data, row_idx)
                    self._paint_cell_style_background(context, style, cx, row_y, cell_width, cell_height)
                    self._paint_cell_style_border(context, style, cx, row_y, cell_width, cell_height)
                    empty_font = self._styled_cell_font(font, style)
                    empty_color = style.color if style.color is not None else self._tokens()["empty"]
                    empty_align = style.align if style.align is not None else col.align
                    padding = float(table_metrics()["cell_padding_x"])
                    content_w = max(cell_width - padding * 2, 1.0)
                    text_w = self._measure_text_precise("-", empty_font)
                    text_offset = self._align_text_offset(empty_align, content_w, text_w)
                    context.draw_text(
                        "-",
                        Rect(
                            cx + padding + text_offset,
                            row_y + (cell_height - empty_font.size) / 2,
                            max(content_w - text_offset, 1.0),
                            empty_font.size,
                        ),
                        empty_font,
                        empty_color,
                    )
                else:
                    self._render_cell(
                        context, col, cell_value, cx, row_y, cell_width, font, text_color, row_data, row_idx, cell_height
                    )

                cx += col_widths[i]

    def _render_row_background(self: "VirtualTableHost", context: IGraphicsContext, row_idx: int, row_rect: Rect):
        """渲染行背景（选中、悬停、斑马纹）- P0 优化：使用主题色缓存"""
        data_idx = self._resolve_row_index(row_idx)
        key = self._get_row_key(data_idx)
        row_selected = self._row_selection is not None and key in self._selected_keys

        # 选中优先于悬停；悬停须与斑马纹可区分（斑马纹用更弱一档的填充）
        tokens = self._tokens()
        is_hovered = not self.disabled and row_idx == self._hovered_row
        if row_selected:
            selected_fill = tokens["row_selected_hover_bg"] if is_hovered else tokens["row_selected_bg"]
            context.draw_rectangle(row_rect, fill_color=selected_fill)
        elif is_hovered:
            context.draw_rectangle(row_rect, fill_color=tokens["row_hover_bg"])
        elif self._is_row_expanded_at(row_idx):
            context.draw_rectangle(row_rect, fill_color=tokens["row_expanded_bg"])
        elif self._stripe and row_idx % 2 == 1:
            context.draw_rectangle(row_rect, fill_color=tokens["stripe_bg"])

        # row_class_name 样式覆盖（当前支持 bg_color；选中行保持选中色优先）
        if not row_selected:
            row_data = self._get_row_data(row_idx)
            style = self._row_style(row_idx, row_data or {})
            bg = style.get("bg_color")
            if bg is not None:
                try:
                    resolved_bg = resolve_style_color(bg)
                except ValueError as exc:
                    logger.warning("row_classes 颜色无效（row=%s）：%s", row_idx, exc)
                else:
                    if resolved_bg is not None:
                        context.draw_rectangle(row_rect, fill_color=resolved_bg)

    def _render_state_view(self: "VirtualTableHost", context: IGraphicsContext) -> None:
        """绘制 loading / error 状态子视图（行之上、边框之下）。

        - error：先用 ``bg_container`` 实心矩形覆盖 body（遮住陈旧数据行），
          再 paint Alert（标题 + 描述 + 可选重试）；
        - loading：不覆盖行（antd 风格，行保持可见），只在 body 裁剪区 paint Spin。
        状态视图在 layout 阶段完成布局，这里只做 paint（AGENTS §19）。
        """
        view = self._state_view
        if view is None or not view.visible:
            return
        body = self._body_clip()
        if self._error and not self._loading:
            context.save_clip()
            context.clip_rect(*body)
            context.draw_rectangle(Rect(*body), fill_color=self._tokens()["bg"])
            context.restore_clip()
        context.save_clip()
        context.clip_rect(*body)
        view.paint(context)
        context.restore_clip()

    # ===== 空态 extra 操作组件（F-TB-16）=====

    def _sync_empty_extra_view(self: Any) -> bool:
        """同步空态 ``extra`` 操作子组件；返回是否发生增删（调用方需补一次布局）。

        空态主体仍是绘制型（既有 ``_state_view is None`` 契约不变）；只有
        dict ``empty_tip["extra"]`` 需要真实组件承载点击 / 焦点时才挂为子组件。
        数据恢复 / ``show_empty=False`` / 状态视图激活时自动摘除。

        ``extra`` 必须是未挂载的新组件实例（与 add_child 的跨父约束一致）；
        已经属于其它父组件的实例会被忽略（不迁移归属）。
        """
        desired: Optional[Component] = None
        if self._show_empty and self._state_view is None and self._get_total_row_count() == 0:
            candidate = _empty_tip_extra(getattr(self, "_empty_tip", None))
            if candidate is not None and (candidate.parent is None or candidate.parent is self):
                desired = candidate
        current: Optional[Component] = getattr(self, "_empty_extra", None)
        if desired is current:
            return False
        self._empty_extra = desired
        if current is not None and current.parent is self:
            self.remove_child(current)
        if desired is not None:
            self.add_child(desired)
        return True

    def _layout_empty_extra_view(self: Any) -> None:
        """按「图形 → 主文案 → 下一步说明 → 操作」序列居中对齐空态 extra 组件。

        几何口径与 ``_render_empty_tip`` 共用空态令牌（``empty_metrics()["icon_size"]``
        / ``font_size_lg`` / ``font_size_sm`` / ``spacing_xs``），保证文字与操作
        按钮的视觉序列同源；所有绘制由 render 侧裁剪到 body 可视矩形内。
        """
        extra: Optional[Component] = getattr(self, "_empty_extra", None)
        if extra is None:
            return
        _description, details, image = _parse_empty_tip_content(getattr(self, "_empty_tip", None))
        theme = theme_manager.current_theme
        gap = float(theme.spacing_xs)
        body_x, body_y, body_w, body_h = self._body_clip()
        extra.layout(BoxConstraints.loose(max(1.0, body_w), max(1.0, body_h)))
        above = 0.0
        if image:
            above += _empty_icon_size() + gap
        above += float(theme.font_size_lg)
        if details:
            above += gap + float(theme.font_size_sm)
        total_h = above + gap + float(extra.height)
        start_y = body_y + max(0.0, (body_h - total_h) / 2.0)
        extra_x = body_x + max(0.0, (body_w - float(extra.width)) / 2.0)
        extra_y = start_y + above + gap
        extra.set_bounds_internal(extra_x, extra_y, extra.width, extra.height)
        extra.visible = True

    def _render_empty_tip(self: "VirtualTableHost", context: IGraphicsContext):
        """渲染空数据提示（绘制型空态 + 可选 extra 操作组件；F-TB-16）。

        - ``show_empty=False``：完全 opt-out（零绘制）；
        - ``empty_tip is None``：默认「暂无数据」+ 下一步引导（对齐 antd
          ``emptyText`` / ``Empty`` 的「说明 + 下一步」语义，审计 F-TB-01 /
          F-TB-16 要求默认非零绘制且有引导）；
        - ``empty_tip`` 为 str：主文案；dict：``text`` / ``icon`` / ``details`` /
          ``extra``（可传操作按钮；真实子组件，可点击）；
        - 视觉令牌与 ``Empty`` / ``draw_empty_state`` 同源：默认图形为共享矢量
          插画（``draw_empty_graphic``），自定义文本图标 ``empty_metrics()["icon_size"]``
          / ``text_quaternary``；主文案 ``font_size_lg`` / ``text_secondary``；
          次级说明 ``font_size_sm`` / ``text_tertiary``；间距 ``spacing_xs``；
        - 几何：按 ``_body_clip()`` 测量并居中，主文案 / 说明矩形钳制在 body
          宽度内，整体裁剪到表格可视矩形（修复固定 200px 文本盒越界）。
        """
        if not self._show_empty:
            return

        description, details, image = _parse_empty_tip_content(getattr(self, "_empty_tip", None))
        theme = theme_manager.current_theme
        gap = float(theme.spacing_xs)
        icon_size = _empty_icon_size()
        description_size = float(theme.font_size_lg)
        details_size = float(theme.font_size_sm)

        extra = getattr(self, "_empty_extra", None)
        extra_height = 0.0
        extra_ready = False
        if extra is not None:
            extra_ready = (
                extra.parent is self
                and extra.visible
                and float(extra.width) > 0
                and float(extra.height) > 0
            )
            if extra_ready:
                extra_height = float(extra.height)

        total_h = 0.0
        if image:
            total_h += icon_size + gap
        total_h += description_size
        if details:
            total_h += gap + details_size
        if extra_ready:
            total_h += gap + extra_height

        body_x, body_y, body_w, body_h = self._body_clip()
        start_y = body_y + max(0.0, (body_h - total_h) / 2.0)
        center_x = body_x + body_w / 2.0
        max_text_w = max(1.0, body_w)

        context.save_clip()
        context.clip_rect(body_x, body_y, body_w, body_h)
        try:
            y = start_y
            if image is EMPTY_GRAPHIC:
                draw_empty_graphic(context, Rect(center_x - icon_size / 2.0, y, icon_size, icon_size))
                y += icon_size + gap
            elif isinstance(image, str) and image:
                icon_font = Font(size=int(icon_size))
                icon_w = min(self._measure_text_precise(image, icon_font), max_text_w)
                context.draw_text(
                    image,
                    Rect(center_x - icon_w / 2.0, y, max(icon_w, 1.0), icon_size),
                    icon_font,
                    theme.text_quaternary,
                )
                y += icon_size + gap

            description_font = Font(size=theme.font_size_lg)
            description_w = min(self._measure_text_precise(description, description_font), max_text_w)
            context.draw_text(
                description,
                Rect(center_x - description_w / 2.0, y, max(description_w, 1.0), description_size),
                description_font,
                theme.text_secondary,
            )
            y += description_size

            if details:
                details_font = Font(size=theme.font_size_sm)
                details_w = min(self._measure_text_precise(details, details_font), max_text_w)
                context.draw_text(
                    details,
                    Rect(center_x - details_w / 2.0, y + gap, max(details_w, 1.0), details_size),
                    details_font,
                    theme.text_tertiary,
                )

            if extra is not None and extra_ready:
                extra.paint(context)
        finally:
            context.restore_clip()

    def _render_borders(self: "VirtualTableHost", context: IGraphicsContext, col_widths: List[float]):
        """渲染边框"""
        border_color = self._tokens()["border"]

        # 外边框（与容器表面同圆角；直角表面时保持直角）
        context.draw_rectangle(
            Rect(0, 0, self.width, self.height),
            fill_color=None,
            border_color=border_color,
            border_width=theme_manager.current_theme.line_width,
            radius=float(getattr(self, "effective_border_radius", 0.0)),
        )

        # 表头分隔线
        context.draw_line(
            0,
            self._header_height,
            self.width,
            self._header_height,
            border_color,
            1,
        )

        body_top = self._header_height
        # 扣除表尾汇总行与水平滚动条占用的高度，防止行/列分隔线画进汇总行区域
        body_bottom = self.height - self._summary_height - self._h_scrollbar_height

        # 数据为空时不绘制列分割线和行分割线
        if self._get_total_row_count() == 0:
            return

        # 列分隔线（应用水平偏移，与表头/行对齐）
        h_offset = self._get_h_scroll_offset()
        cx = -h_offset
        for i in range(len(col_widths) - 1):
            cx += col_widths[i]
            if self._frozen_col_count > 0 and i == self._frozen_col_count - 1:
                continue
            # 裁剪到可视区域
            line_x = cx
            if line_x < 0:
                continue
            if line_x > self.width:
                break
            context.draw_line(line_x, body_top, line_x, body_bottom, border_color, 1)

        # 行分隔线（动态行高模式下使用实际行偏移量）
        start_row, end_row = self._get_visible_row_range()
        total = self._get_total_row_count()
        for row_idx in range(start_row, end_row + 1):
            if row_idx >= total:
                break
            next_row_y = body_top + self._get_row_y_position(row_idx + 1) - self.scroll_offset
            if next_row_y <= body_top:
                continue
            if next_row_y > body_bottom:
                break
            context.draw_line(0, next_row_y, self.width, next_row_y, border_color, 1)
