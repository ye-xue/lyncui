"""单元格渲染 mixin for VirtualTable"""

from typing import TYPE_CHECKING, Any, Dict, Optional, Tuple

from .....core import Color, Font, Rect
from .....core.logger import logger
from .....platform.rendering import IGraphicsContext
from .....theme import theme_manager
from ...._metrics import checkbox_metrics, radio_metrics, resolve_component_tokens, table_metrics
from ...._selection_controls import paint_checkbox, paint_radio
from ....enums import ComponentSize, TableCellType, TableColumnAlign
from ..column import TableColumn
from .cell_style import EMPTY_CELL_STYLE, CellStyle, parse_cell_style

if TYPE_CHECKING:
    from .._typing import VirtualTableHost


class VirtualTableCellsMixin:
    """单元格类型渲染 mixin for VirtualTable"""

    def _render_cell(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        col: TableColumn,
        cell_value: Any,
        cx: float,
        row_y: float,
        col_width: float,
        font: Font,
        text_color: Color,
        row_data: Optional[Dict] = None,
        row_idx: int = 0,
        cell_height: Optional[float] = None,
        box_rect: Optional[Tuple[float, float, float, float]] = None,
    ):
        """按列类型渲染单元格

        Args:
            cell_height: 单元格高度（合并单元格时使用，默认为行高）
            box_rect: 盒样式范围 ``(x, y, w, h)``；树形列内容缩进时传入整格矩形
        """
        if cell_height is None:
            cell_height = self._row_height

        if self._is_selection_column(col):
            self._render_selection_cell(context, row_idx, cx, row_y, col_width, cell_height)
            return

        if self._is_row_series_column(col):
            self._render_row_series_cell(context, col, cx, row_y, col_width, cell_height, row_idx)
            return

        # 单元格 render：字符串作为显示值，字典作为原生样式，Component 由渲染缓存绘制
        style_override: Optional[Dict] = None
        display_override: Optional[str] = None
        rendered_component = None
        render_error = False
        if col.render is not None:
            key = (row_idx, col.key)
            if key in self._custom_render_cache:
                rendered = self._custom_render_cache[key]
            else:
                try:
                    rendered = col.render(cell_value, row_data or {}, row_idx)
                except Exception as e:
                    logger.warning(f"render 失败 (row={row_idx}, col={col.key}): {e}", exc_info=True)
                    rendered = None
                    render_error = True
            if not render_error:
                if hasattr(rendered, "paint") and hasattr(rendered, "layout"):
                    rendered_component = rendered
                elif isinstance(rendered, dict):
                    style_override = rendered
                elif isinstance(rendered, str):
                    display_override = rendered

        # 样式解析：render 返回字典优先于 cell_style 回调；盒样式先于条件格式与内容
        style = self._resolve_cell_style(col, cell_value, row_data, row_idx, raw_override=style_override)
        box = box_rect if box_rect is not None else (cx, row_y, col_width, cell_height)
        self._paint_cell_style_background(context, style, *box)

        if col.conditional_format is not None:
            self._render_conditional_format(context, col, cell_value, cx, row_y, col_width, cell_height)
        self._paint_cell_style_border(context, style, *box)

        if render_error:
            error_color = theme_manager.current_theme.error
            # 渲染错误占位与小图标同位：内缩走 icon_gap（P2-1，默认 8）。
            error_pad = float(table_metrics()["icon_gap"])
            context.draw_text(
                "[渲染错误]",
                Rect(cx + error_pad, row_y, col_width - error_pad * 2, cell_height),
                font,
                error_color,
            )
            return
        if rendered_component is not None:
            self._render_custom_component(context, rendered_component, cx, row_y, col_width, cell_height)
            return

        cell_type = col.cell_type

        if cell_type == TableCellType.LINK:
            self._render_link_cell(context, col, cell_value, cx, row_y, col_width, font, text_color, cell_height, style)
        elif cell_type == TableCellType.PROGRESS:
            self._render_progress_cell(context, col, cell_value, cx, row_y, col_width, cell_height)
        elif cell_type == TableCellType.CHECKBOX:
            self._render_checkbox_cell(context, col, cell_value, cx, row_y, col_width, cell_height)
        elif cell_type == TableCellType.RADIO:
            self._render_radio_cell(context, col, cell_value, cx, row_y, col_width, cell_height)
        elif cell_type == TableCellType.IMAGE:
            self._render_image_cell(context, col, cell_value, cx, row_y, col_width, cell_height)
        else:
            self._render_text_cell(
                context,
                col,
                cell_value,
                cx,
                row_y,
                col_width,
                font,
                text_color,
                row_data,
                row_idx,
                cell_height,
                style,
                display_override,
            )

    def _resolve_cell_style(
        self: "VirtualTableHost",
        col: TableColumn,
        cell_value: Any,
        row_data: Optional[Dict],
        row_idx: int,
        raw_override: Optional[Dict] = None,
    ) -> CellStyle:
        """解析单元格样式：``render`` 返回的字典优先于 ``col.cell_style`` 回调。"""
        if raw_override is not None:
            return parse_cell_style(raw_override, row_idx=row_idx, col_key=col.key)
        if col.cell_style is None:
            return EMPTY_CELL_STYLE
        try:
            raw = col.cell_style(cell_value, row_data or {}, row_idx)
        except Exception:
            return EMPTY_CELL_STYLE
        return parse_cell_style(raw, row_idx=row_idx, col_key=col.key)

    def _paint_cell_style_background(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        style: CellStyle,
        cx: float,
        row_y: float,
        col_width: float,
        cell_height: float,
    ) -> None:
        """绘制单元格背景（条件格式与内容之前；圆角同时作用于背景填充）。"""
        if style.bg_color is None:
            return
        context.draw_rectangle(
            Rect(cx, row_y, col_width, cell_height),
            fill_color=style.bg_color,
            radius=style.border_radius if style.border_radius is not None else 0.0,
        )

    def _paint_cell_style_border(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        style: CellStyle,
        cx: float,
        row_y: float,
        col_width: float,
        cell_height: float,
    ) -> None:
        """绘制单元格边框（条件格式之后、内容之前，避免被条件格式底色覆盖）。"""
        border_color = style.border_color
        border_width = style.border_width
        if border_color is None:
            if border_width is None or border_width <= 0:
                return
            # 只给宽度未给颜色：沿用表格边框 token
            border_color = self._tokens()["border"]
        elif border_width is None:
            border_width = float(theme_manager.current_theme.line_width)
        if border_width <= 0:
            return
        context.draw_rectangle(
            Rect(cx, row_y, col_width, cell_height),
            border_color=border_color,
            border_width=border_width,
            radius=style.border_radius if style.border_radius is not None else 0.0,
        )

    def _styled_cell_font(self: "VirtualTableHost", font: Font, style: CellStyle) -> Font:
        """按 ``cell_style`` 的字形键派生 Font；无覆盖时复用原实例。"""
        if (
            style.font_size is None
            and style.font_weight is None
            and style.italic is None
            and style.underline is None
            and style.strikeout is None
        ):
            return font
        return Font(
            family=font.family,
            size=style.font_size if style.font_size is not None else font.size,
            weight=style.font_weight if style.font_weight is not None else font.weight,
            italic=style.italic if style.italic is not None else font.italic,
            underline=style.underline if style.underline is not None else font.underline,
            strikeout=style.strikeout if style.strikeout is not None else font.strikeout,
            tabular=font.tabular,
            fallback_families=font.fallback_families,
        )

    def _render_conditional_format(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        col: TableColumn,
        cell_value: Any,
        cx: float,
        row_y: float,
        col_width: float,
        cell_height: float,
    ):
        """渲染条件格式化（数据条/色阶/图标集）"""
        cfg = col.conditional_format
        if cfg is None:
            return
        fmt_type = cfg.get("type", "")

        # 尝试转换为数值
        try:
            num_value = float(cell_value)
        except (ValueError, TypeError):
            return

        if fmt_type == "data_bar":
            self._render_data_bar(context, num_value, cx, row_y, col_width, cell_height, cfg)
        elif fmt_type == "color_scale":
            self._render_color_scale(context, num_value, cx, row_y, col_width, cell_height, cfg)
        elif fmt_type == "icon_set":
            self._render_icon_set(context, num_value, cx, row_y, col_width, cell_height, cfg)

    def _render_data_bar(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        value: float,
        cx: float,
        row_y: float,
        col_width: float,
        cell_height: float,
        cfg: Dict,
    ):
        """数据条：在单元格内绘制比例条"""
        min_val = cfg.get("min", 0)
        max_val = cfg.get("max", 100)
        if max_val <= min_val:
            return

        ratio = max(0, min(1, (value - min_val) / (max_val - min_val)))
        raw_bar = cfg.get("color")
        raw_bg = cfg.get("bg_color")
        # F-TB-13：条件格式默认色取主题 primary（分类 / 强调语义），不再默认
        # success / error 等语义色；语义色只在显式配置时表达状态含义。
        bar_color = theme_manager.current_theme.primary if raw_bar is None else Color.from_hex(raw_bar)
        bg_color = self._tokens()["border"] if raw_bg is None else Color.from_hex(raw_bg)

        padding = float(table_metrics()["data_bar_padding"])
        bar_area = Rect(cx + padding, row_y + padding, col_width - padding * 2, cell_height - padding * 2)
        # 背景
        context.draw_rectangle(bar_area, fill_color=bg_color)
        # 数据条
        bar_w = max(2, bar_area.width * ratio)
        bar_rect = Rect(bar_area.x, bar_area.y, bar_w, bar_area.height)
        context.draw_rectangle(bar_rect, fill_color=bar_color)

    def _render_color_scale(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        value: float,
        cx: float,
        row_y: float,
        col_width: float,
        cell_height: float,
        cfg: Dict,
    ):
        """色阶：根据数值在 min_color 和 max_color 之间插值背景色"""
        min_val = cfg.get("min", 0)
        max_val = cfg.get("max", 100)
        if max_val <= min_val:
            return

        ratio = max(0, min(1, (value - min_val) / (max_val - min_val)))
        raw_min = cfg.get("min_color")
        raw_max = cfg.get("max_color")
        # F-TB-13：默认色阶取 primary 色板两端（primary_bg=palette[1] →
        # primary=palette[6]），语义色只在显式配置时使用。
        min_color = theme_manager.current_theme.primary_bg if raw_min is None else Color.from_hex(raw_min)
        max_color = theme_manager.current_theme.primary if raw_max is None else Color.from_hex(raw_max)

        # 线性插值
        alpha = int(table_metrics()["color_scale_alpha"])
        r = int(min_color.r + (max_color.r - min_color.r) * ratio)
        g = int(min_color.g + (max_color.g - min_color.g) * ratio)
        b = int(min_color.b + (max_color.b - min_color.b) * ratio)
        interpolated = Color(r, g, b, alpha)  # 半透明背景（alpha 走 metrics）

        cell_rect = Rect(cx, row_y, col_width, cell_height)
        context.draw_rectangle(cell_rect, fill_color=interpolated)

    def _render_icon_set(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        value: float,
        cx: float,
        row_y: float,
        col_width: float,
        cell_height: float,
        cfg: Dict,
    ):
        """图标集：根据数值显示对应图标"""
        icons = cfg.get("icons", [])
        colors = cfg.get("colors", [])
        if not icons:
            return

        # 找到匹配的图标（阈值升序，找到最后一个 <= value 的）
        matched_icon = icons[0][1] if icons else ""
        matched_color_idx = 0
        for i, (threshold, icon) in enumerate(icons):
            if value >= threshold:
                matched_icon = icon
                matched_color_idx = i
            else:
                break

        # 绘制图标（在单元格左侧）
        tokens = self._tokens()
        cell_font_size = int(tokens["cell_font_size"])
        font = Font(size=cell_font_size)
        icon_color = tokens["muted"]
        if matched_color_idx < len(colors):
            # 用户配置项（str / tuple / Color）
            icon_color = Color.from_hex(colors[matched_color_idx])

        padding = float(table_metrics()["icon_gap"])
        icon_slot = float(table_metrics()["icon_slot"])
        icon_rect = Rect(
            cx + padding,
            row_y + (cell_height - cell_font_size) / 2,
            icon_slot,
            cell_font_size,
        )
        context.draw_text(matched_icon, icon_rect, font, icon_color)

    def _render_custom_component(
        self: "VirtualTableHost", context: IGraphicsContext, component, cx: float, row_y: float, col_width: float, row_height: float
    ):
        """布局并渲染 custom_render 返回的 Component"""
        if isinstance(component, str):
            self._render_custom_str(context, component, cx, row_y, col_width, row_height)
        elif isinstance(component, dict):
            self._render_custom_dict(context, component, cx, row_y, col_width, row_height)
        elif hasattr(component, "layout") and hasattr(component, "render"):
            self._render_custom_component_obj(context, component, cx, row_y, col_width, row_height)

    def _render_custom_str(
        self: "VirtualTableHost", context: IGraphicsContext, text: str, cx: float, row_y: float, col_width: float, row_height: float
    ):
        """渲染 custom_render 返回的字符串"""
        tokens = self._tokens()
        cell_font_size = int(tokens["cell_font_size"])
        font = Font(size=cell_font_size)
        text_color = tokens["muted"]
        padding = float(table_metrics()["cell_padding_x"])
        text_rect = Rect(
            cx + padding,
            row_y + (row_height - cell_font_size) / 2,
            max(1, col_width - padding * 2),
            cell_font_size,
        )
        context.draw_text(text, text_rect, font, text_color)

    def _render_custom_dict(
        self: "VirtualTableHost", context: IGraphicsContext, config: Dict, cx: float, row_y: float, col_width: float, row_height: float
    ):
        """渲染 custom_render 返回的字典配置"""
        text = str(config.get("text", ""))
        color = config.get("color")
        bg_color = config.get("bg_color")
        align = config.get("align", "left")
        padding = float(table_metrics()["cell_padding_x"])

        # 背景色
        if bg_color:
            # 用户配置项（str / tuple / Color）
            bg = Color.from_hex(bg_color)
            context.draw_rectangle(Rect(cx, row_y, col_width, row_height), fill_color=bg)

        # 文本
        tokens = self._tokens()
        cell_font_size = int(tokens["cell_font_size"])
        text_color = tokens["muted"]
        if color:
            # 用户配置项（str / tuple / Color）
            text_color = Color.from_hex(color)

        font = Font(size=cell_font_size)
        content_w = col_width - padding * 2
        est_w = self._measure_text_precise(text, font)
        if align == "center":
            offset = max(0, (content_w - est_w) / 2)
        elif align == "right":
            offset = max(0, content_w - est_w)
        else:
            offset = 0
        text_rect = Rect(
            cx + padding + offset,
            row_y + (row_height - cell_font_size) / 2,
            max(1, content_w),
            cell_font_size,
        )
        context.draw_text(text, text_rect, font, text_color)

    def _render_custom_component_obj(
        self: "VirtualTableHost", context: IGraphicsContext, component, cx: float, row_y: float, col_width: float, row_height: float
    ):
        """只绘制 layout 阶段已布局的 custom_render 组件（VT16）。

        组件的 ``layout()`` / ``set_bounds_internal()`` 统一在
        ``_layout_custom_components()`` 中完成，render 阶段不得再算尺寸或改坐标。
        """
        context.save_clip()
        context.clip_rect(cx, row_y, col_width, row_height)
        try:
            component.paint(context)
        except Exception as e:
            logger.warning(f"custom_component render 失败: {e}")
        context.restore_clip()

    def _render_text_cell(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        col: TableColumn,
        cell_value: Any,
        cx: float,
        row_y: float,
        col_width: float,
        font: Font,
        text_color: Color,
        row_data: Optional[Dict] = None,
        row_idx: int = 0,
        cell_height: Optional[float] = None,
        style: Optional[CellStyle] = None,
        display_override: Optional[str] = None,
    ):
        """渲染文本单元格"""
        if cell_height is None:
            cell_height = self._row_height
        display_value = display_override if display_override is not None else col.format_value(cell_value, row_data or {}, row_idx)

        # 应用单元格样式（颜色 / 字形 / 对齐由 _resolve_cell_style 统一解析）
        cell_style = style if style is not None else EMPTY_CELL_STYLE
        actual_text_color = cell_style.color if cell_style.color is not None else text_color
        font = self._styled_cell_font(font, cell_style)
        align = cell_style.align if cell_style.align is not None else col.align

        # 单元格左右内边距统一走 table_metrics（P2-1）；图标集在左侧绘制图标时
        # 文本按 icon_slot 右移避让（默认与旧字面量一致）。
        metrics = table_metrics()
        padding = float(metrics["cell_padding_x"])
        conditional = col.conditional_format
        if conditional is not None and conditional.get("type") == "icon_set":
            padding += float(metrics["icon_slot"])  # 图标集在单元格左侧绘制图标，文本右移避让
        content_w = col_width - padding * 2

        if self._column_auto_wraps(col):
            line_h = self._auto_wrap_line_height(font)
            lines = self._wrap_text_to_width(display_value, content_w, font)
            start_y = row_y + max(0.0, (cell_height - line_h * len(lines)) / 2)
            context.save_clip()
            context.clip_rect(cx + padding, row_y, max(content_w, 1), cell_height)
            for i, line in enumerate(lines):
                line_w = self._measure_text_precise(line, font)
                offset = self._align_text_offset(align, content_w, line_w)
                context.draw_text(
                    line,
                    Rect(
                        cx + padding + offset,
                        start_y + i * line_h + (line_h - font.size) / 2,
                        max(content_w - offset, 1),
                        font.size,
                    ),
                    font,
                    actual_text_color,
                )
            context.restore_clip()
            return

        # 省略号处理：内容宽度不足时截断（使用真实字符宽度测量）
        if self._ellipsis:
            display_value = self._truncate_to_width(display_value, content_w, font=font)

        # 对齐计算使用与截断一致的精确测量，避免估算与实际渲染宽度不匹配
        est_text_w = self._measure_text_precise(display_value, font)

        text_offset = self._align_text_offset(align, content_w, est_text_w)

        text_x = cx + padding + text_offset
        # clip rect 不超出列右边界
        clip_w = min(content_w, col_width - (text_x - cx) - padding)
        clip_w = max(clip_w, 1)

        cell_rect = Rect(
            text_x,
            row_y + (cell_height - font.size) / 2,
            clip_w,
            font.size,
        )
        # 性能优化：文本完全在内容区时跳过 clip（避免每单元格 PushAxisAlignedClip/Pop）
        # 仅在文本宽度可能溢出时才设置裁剪：有截断或对齐方式不为 LEFT 时文本起点可能超出右边界
        needs_clip = self._ellipsis or est_text_w > content_w or align != TableColumnAlign.LEFT
        if needs_clip:
            context.save_clip()
            context.clip_rect(cx + padding, row_y, col_width - padding * 2, cell_height)
            context.draw_text(display_value, cell_rect, font, actual_text_color)
            context.restore_clip()
        else:
            context.draw_text(display_value, cell_rect, font, actual_text_color)

    def _render_link_cell(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        col: TableColumn,
        cell_value: Any,
        cx: float,
        row_y: float,
        col_width: float,
        font: Font,
        text_color: Color,
        cell_height: Optional[float] = None,
        style: Optional[CellStyle] = None,
    ):
        """渲染链接单元格（默认主题主色下划线文本，支持单元格样式覆盖字体 / 颜色 / 对齐）"""
        if cell_height is None:
            cell_height = self._row_height
        cell_style = style if style is not None else EMPTY_CELL_STYLE
        font = self._styled_cell_font(font, cell_style)
        link_color = cell_style.color if cell_style.color is not None else theme_manager.current_theme.primary
        align = cell_style.align if cell_style.align is not None else col.align
        display_value = str(cell_value) if cell_value is not None else ""

        padding = float(table_metrics()["cell_padding_x"])
        content_w = col_width - padding * 2

        # 省略号处理：内容宽度不足时截断
        if self._ellipsis:
            display_value = self._truncate_to_width(display_value, content_w, font=font)

        est_text_w = self._measure_text_precise(display_value, font)

        text_offset = self._align_text_offset(align, content_w, est_text_w)

        text_x = cx + padding + text_offset
        clip_w = min(content_w, col_width - (text_x - cx) - padding)
        clip_w = max(clip_w, 1)

        cell_font_size = font.size
        cell_rect = Rect(
            text_x,
            row_y + (cell_height - cell_font_size) / 2,
            clip_w,
            cell_font_size,
        )
        context.draw_text(display_value, cell_rect, font, link_color)

        # 下划线
        underline_y = row_y + (cell_height + cell_font_size) / 2 + 1
        context.draw_line(text_x, underline_y, text_x + min(est_text_w, clip_w), underline_y, link_color, 1)

    def _render_progress_cell(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        col: TableColumn,
        cell_value: Any,
        cx: float,
        row_y: float,
        col_width: float,
        cell_height: Optional[float] = None,
    ):
        """渲染进度条单元格"""
        if cell_height is None:
            cell_height = self._row_height
        # 解析进度值
        try:
            progress = float(cell_value)
            if progress > 1:
                progress = progress / 100.0
            progress = max(0.0, min(1.0, progress))
        except (ValueError, TypeError):
            progress = 0.0

        metrics = table_metrics()
        tokens = self._tokens()
        padding = float(metrics["cell_padding_x"])
        # 百分比是常规信息（非密集角标）：字号取组件 token（默认 font_size_sm）；
        # 条高独立走 metrics，避免随字号派生改变既有 16px 视觉。
        font_size = int(tokens["progress_font_size"])
        bar_height = float(metrics["progress_bar_height"])
        # 胶囊圆角按 antd lineBorderRadius 语义派生：min(bar_radius, bar_height/2)（§0.1 B-2）
        bar_radius = min(metrics["bar_radius"], bar_height / 2)
        bar_y = row_y + (cell_height - bar_height) / 2
        bar_width = col_width - padding * 2

        # 背景条走组件 token（默认中性填充 fill_secondary，表内填充语义）
        bg_color = tokens["progress_track"]
        bg_rect = Rect(cx + padding, bar_y, bar_width, bar_height)
        context.draw_rectangle(bg_rect, fill_color=bg_color, radius=bar_radius)

        # 进度条
        if progress > 0:
            primary_color = theme_manager.current_theme.primary
            fill_width = max(4, bar_width * progress)
            fill_rect = Rect(cx + padding, bar_y, fill_width, bar_height)
            context.draw_rectangle(fill_rect, fill_color=primary_color, radius=bar_radius)

        # 百分比文本（绘制在进度条上方，垂直居中）
        font = Font(size=font_size, weight=theme_manager.current_theme.font_weight_normal)
        text_color = tokens["muted"]
        pct_text = f"{progress * 100:.0f}%"
        text_rect = Rect(cx + padding, bar_y + (bar_height - font_size) / 2, bar_width, font_size)
        context.draw_text(pct_text, text_rect, font, text_color)

    def _render_checkbox_cell(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        col: TableColumn,
        cell_value: Any,
        cx: float,
        row_y: float,
        col_width: float,
        cell_height: Optional[float] = None,
    ):
        """渲染复选框单元格"""
        if cell_height is None:
            cell_height = self._row_height
        checked = bool(cell_value)
        disabled = bool(getattr(self, "disabled", False))
        box_size = checkbox_metrics(ComponentSize.MEDIUM)["box_size"]
        box_x = cx + (col_width - box_size) / 2
        box_y = row_y + (cell_height - box_size) / 2
        table_tokens = resolve_component_tokens("Table", self._size)
        paint_checkbox(
            context,
            box_x,
            box_y,
            box_size,
            checked=checked,
            disabled=disabled,
            radius=float(table_tokens["selection_check_radius"]),
        )

    def _render_radio_cell(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        col: TableColumn,
        cell_value: Any,
        cx: float,
        row_y: float,
        col_width: float,
        cell_height: Optional[float] = None,
    ):
        """渲染单选框单元格"""
        if cell_height is None:
            cell_height = self._row_height
        checked = bool(cell_value)
        disabled = bool(getattr(self, "disabled", False))
        size = radio_metrics(ComponentSize.MEDIUM)["dot_size"]
        x = cx + (col_width - size) / 2
        y = row_y + (cell_height - size) / 2
        paint_radio(context, x, y, size, checked=checked, disabled=disabled)

    # ===== 表头复选框 + 全选/全不选 =====

    def _render_image_cell(
        self: "VirtualTableHost",
        context: IGraphicsContext,
        col: TableColumn,
        cell_value: Any,
        cx: float,
        row_y: float,
        col_width: float,
        cell_height: Optional[float] = None,
    ):
        """渲染图片单元格（显示占位符或图片路径首字符）"""
        if cell_height is None:
            cell_height = self._row_height
        # 占位图四周留白沿用 icon_gap（默认 8 → 左右 16 / 上下 8，等于迁移前字面量）；
        # 32 是占位图尺寸上限（几何常量，不是间距）。
        image_gap = float(table_metrics()["icon_gap"])
        img_size = min(col_width - image_gap * 2, cell_height - image_gap, 32)
        if img_size < 8:
            return
        img_x = cx + (col_width - img_size) / 2
        img_y = row_y + (cell_height - img_size) / 2

        theme = theme_manager.current_theme
        tokens = self._tokens()
        # 占位图是表内容器表面：用组件 bg / border token（不再用页面级 bg_layout）
        bg_color = tokens["bg"]
        border_color = tokens["border"]

        # 绘制占位背景
        context.draw_rectangle(
            Rect(img_x, img_y, img_size, img_size),
            fill_color=bg_color,
            border_color=border_color,
            border_width=theme_manager.current_theme.line_width,
            radius=theme.border_radius_sm,
        )

        # 如果有值, 显示首字符作为占位
        if cell_value:
            display = str(cell_value)[:2]
            placeholder_font_size = int(tokens["image_placeholder_font_size"])
            font = Font(size=placeholder_font_size, weight=theme_manager.current_theme.font_weight_normal)
            text_color = tokens["empty"]
            text_rect = Rect(
                img_x, img_y + (img_size - placeholder_font_size) / 2, img_size, placeholder_font_size
            )
            context.draw_text(display, text_rect, font, text_color)
