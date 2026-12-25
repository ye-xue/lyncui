"""
Divider 组件 - 约束驱动布局（Flutter 风格），外观与默认间距对齐 Ant Design 6

交叉轴尺寸策略：
- Divider 自行根据 layout 约束决定尺寸，不依赖父容器二次 re-layout
- 有限交叉轴约束：垂直分割线撑满可用高度；无限约束：使用首选占位尺寸

Ant Design 6 对齐项：
- 线色 colorSplit（theme.border_secondary），线宽 lineWidth（1px，compact 不变）
- 间距 / 标题留白 / 虚线段节拍走 ``ui/_metrics.py`` 的 divider schema（compact 收缩）
- 水平间距：无标题 24 / 有标题 16；size=small/medium 覆盖为 8/16（large 同默认）
- 有标题：heading 样式（font_size_lg / 600）；plain 用正文样式（font_size_base / 400）
- 标题两侧留白：非 plain 用 metrics ``title_padding``（默认 1em）；plain 跟随标题字号
- title_placement=start/end：标题侧短线占 5%（antd orientationMargin 默认）
- 垂直间距：margin_inline 8
"""

from typing import Optional, Tuple, Union

from ...core import Color, Font, Rect
from ...core.logger import logger
from ...core.text_utils import estimate_text_width
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._color import ColorLike
from .._metrics import divider_metrics, resolve_component_tokens
from ..attributes import color_attr, reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ComponentSize, DividerOrientation, DividerTitlePlacement, DividerVariant

_TITLE_RAIL_RATIO = 0.05  # antd orientationMargin 默认值：标题侧短线占可用宽度的 5%


class Divider(Component):
    """分割线组件 - 外观与默认间距对齐 Ant Design 6"""

    # ── 声明式属性（reactive_attr）──
    variant = reactive_attr(default=DividerVariant.SOLID, invalidates="repaint", enum=DividerVariant)
    title_placement = reactive_attr(
        default=DividerTitlePlacement.CENTER, invalidates="repaint", enum=DividerTitlePlacement
    )
    color: Optional[Color] = color_attr(default=None)

    def __init__(
        self,
        title: str = "",
        orientation: Union[DividerOrientation, str] = DividerOrientation.HORIZONTAL,
        variant: Union[DividerVariant, str] = DividerVariant.SOLID,
        size: Optional[Union[ComponentSize, str]] = None,
        title_placement: Union[DividerTitlePlacement, str] = DividerTitlePlacement.CENTER,
        plain: bool = False,
        line_width: Optional[int] = None,
        margin_vertical: Optional[int] = None,
        margin_horizontal: Optional[int] = None,
        title_padding: Optional[int] = None,
        color: Optional[ColorLike] = None,
        **kwargs,
    ):
        """
        Args:
            title: 居中标题文字（空字符串表示无文字）
            orientation: 分割线方向（horizontal/vertical）
            variant: 线型（solid/dashed/dotted）
            size: 间距档位 small/medium/large（仅水平生效；large 等同默认）
            title_placement: 标题位置 start/center/end（antd titlePlacement）
            plain: 标题使用正文样式（antd plain）
            line_width: 线条宽度（None 使用默认值 1px）
            margin_vertical: 上下间距（None 表示按 size / 是否有标题取 antd 默认）
            margin_horizontal: 左右间距（None 使用 antd 默认 8px）
            title_padding: 标题与线条之间的留白（None = 1em，跟随标题字号）
            color: 线条颜色（None 使用主题 colorSplit 级颜色）
        """
        super().__init__(**kwargs)

        # 手写 setter 的相等守卫依赖这些字段，须在首次赋值前初始化
        self._plain = False
        self._size: Optional[ComponentSize] = None

        self.title = title
        self.orientation = self.convert_enum(orientation, DividerOrientation)
        self.variant = self.convert_enum(variant, DividerVariant)
        self.title_placement = self.convert_enum(title_placement, DividerTitlePlacement)
        self.plain = plain
        self.size = self.convert_enum(size, ComponentSize) if size is not None else None
        self._line_width = line_width
        self._margin_vertical = margin_vertical
        self._margin_horizontal = margin_horizontal
        self._text_padding = title_padding
        self.color = color  # type: ignore[assignment]
        # 布局阶段缓存的文字测量结果（render 只读缓存，不逐帧测量平台）
        self._text_metrics: Optional[Tuple[float, float]] = None

    @property
    def title(self) -> str:
        return self._text

    @title.setter
    def title(self, value: str):
        if getattr(self, "_text", None) == value:
            return
        self._text = value
        self._text_metrics = None
        self.request_layout()

    @property
    def orientation(self) -> DividerOrientation:
        return self._direction

    @orientation.setter
    def orientation(self, value: Union[DividerOrientation, str]):
        converted = self.convert_enum(value, DividerOrientation)
        if getattr(self, "_direction", None) == converted:
            return
        self._direction = converted
        self._text_metrics = None
        self.request_layout()

    @property
    def plain(self) -> bool:
        return self._plain

    @plain.setter
    def plain(self, value: bool):
        value = bool(value)
        if self._plain == value:
            return
        self._plain = value
        self._text_metrics = None
        self.request_layout()

    @property
    def size(self) -> Optional[ComponentSize]:
        return self._size

    @size.setter
    def size(self, value: Optional[Union[ComponentSize, str]]):
        converted = self.convert_enum(value, ComponentSize) if value is not None else None
        if self._size == converted:
            return
        self._size = converted
        self.request_layout()

    @property
    def _title_font_size(self) -> int:
        tokens = resolve_component_tokens("Divider", self._size or ComponentSize.MEDIUM)
        key = "plain_title_font_size" if self._plain else "title_font_size"
        return int(tokens[key])

    @property
    def _title_font_weight(self) -> int:
        tokens = resolve_component_tokens("Divider", self._size or ComponentSize.MEDIUM)
        key = "plain_title_font_weight" if self._plain else "title_font_weight"
        return int(tokens[key])

    @property
    def line_width(self) -> int:
        """线宽（默认读 divider metrics 的 1px，compact 不变）。"""
        if self._line_width is not None:
            return self._line_width
        return int(divider_metrics()["line_width"])

    @line_width.setter
    def line_width(self, value: int):
        if self._line_width == value:
            return
        self._line_width = value
        self.request_layout()

    @property
    def margin_vertical(self) -> int:
        """上下间距 - 对齐 antd：无标题 24 / 有标题 16；size 档位覆盖（compact 由 metrics 收缩）"""
        if self._margin_vertical is not None:
            return self._margin_vertical
        metrics = divider_metrics()
        if self._size is ComponentSize.SMALL:
            return int(metrics["margin_vertical_small"])
        if self._size is ComponentSize.MEDIUM:
            return int(metrics["margin_vertical_medium"])
        return int(metrics["margin_vertical_with_title"] if self.title else metrics["margin_vertical"])

    @margin_vertical.setter
    def margin_vertical(self, value: int):
        if self._margin_vertical == value:
            return
        self._margin_vertical = value
        self.request_layout()

    @property
    def margin_horizontal(self) -> int:
        """左右间距 - 对齐 antd verticalMarginInline（8px，compact 由 metrics 派生）"""
        if self._margin_horizontal is not None:
            return self._margin_horizontal
        return int(divider_metrics()["margin_horizontal"])

    @margin_horizontal.setter
    def margin_horizontal(self, value: int):
        if self._margin_horizontal == value:
            return
        self._margin_horizontal = value
        self.request_layout()

    @property
    def title_padding(self) -> int:
        """标题与线条之间的留白 - 非 plain 读 metrics（默认 1em）；plain 跟随标题字号"""
        if self._text_padding is not None:
            return self._text_padding
        if self._plain:
            return self._title_font_size
        return int(divider_metrics()["title_padding"])

    @title_padding.setter
    def title_padding(self, value: int):
        if self._text_padding == value:
            return
        self._text_padding = value
        self.request_layout()

    def get_preferred_size(self) -> Tuple[float, float]:
        """分割线首选大小 - 将 margin 和内容尺寸纳入计算"""
        theme = theme_manager.current_theme
        if self._direction == DividerOrientation.HORIZONTAL:
            # 水平分割线：宽度自适应，高度 = margin + 内容行高 + margin
            margin = self.margin_vertical
            if not self.title:
                content_height = float(self.line_width)
            else:
                content_height = float(theme.line_height_base if self._plain else theme.line_height_lg)
            return (200.0, margin * 2 + content_height)
        else:
            # 垂直分割线：宽度 = margin + 内容 + margin
            margin = self.margin_horizontal
            if not self.title:
                content_width = float(self.line_width)
                # antd：垂直分割线 height = 0.9em（随正文字号）
                min_height = float(round(theme.font_size_base * 0.9))
            else:
                if self._text_metrics is not None:
                    char_width, char_height = self._text_metrics
                else:
                    char_width = char_height = float(self._title_font_size)
                content_width = float(self.title_padding * 2) + char_width
                text_height = len(self.title) * char_height + self.title_padding * 2
                # 文字上下各留一段最小线长；默认高度恰等于文字总高时线条长度为 0
                min_line_length = float(self.title_padding * 2)
                min_height = text_height + min_line_length * 2
            width = float(margin * 2) + content_width
            return (width, min_height)

    def _measure_text_metrics(self):
        """布局阶段测量文字并缓存；render 只读缓存（无渲染上下文时估算）"""
        font_size = self._title_font_size
        if not self.title:
            self._text_metrics = None
            return

        with self.measure_context() as renderer:
            if renderer:
                try:
                    font = Font(size=font_size, weight=self._title_font_weight)
                    if self._direction == DividerOrientation.HORIZONTAL:
                        mw, mh = renderer.measure_text(str(self.title), font)
                    else:
                        mw, mh = renderer.measure_text("字", font)
                    self._text_metrics = (float(mw), float(mh))
                    return
                except Exception:
                    logger.warning("Divider 文字测量失败，回退到估算", exc_info=True)

        if self._direction == DividerOrientation.HORIZONTAL:
            self._text_metrics = (float(estimate_text_width(str(self.title), font_size)), float(font_size))
        else:
            self._text_metrics = (float(font_size), float(font_size))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        self._measure_text_metrics()
        pref_w, pref_h = self.get_preferred_size()
        if self._direction == DividerOrientation.HORIZONTAL:
            # 水平分割线：高度用首选值，宽度撑满父容器
            width = constraints.max_width if constraints.max_width != float("inf") else pref_w
            height = pref_h
        else:
            # 垂直分割线：宽度用首选值，高度撑满父容器（有限约束时）
            width = pref_w
            if constraints.max_height != float("inf"):
                # 有限交叉轴：撑满父容器（不超最大约束，不低于首选高度）
                height = max(pref_h, constraints.max_height)
            else:
                # 无界交叉轴（如 Row 处于无界高度链路）：使用首选占位高度
                height = pref_h
        # 出口统一 clamp 到约束范围（layout 返回值必须落在父约束内）
        self.width, self.height = constraints.constrain(width, height)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        """渲染分割线"""
        # antd Divider 使用 colorSplit 级颜色（本仓库对应 border_secondary）
        tokens = resolve_component_tokens("Divider", self._size or ComponentSize.MEDIUM)
        line_color = self.color if self.color is not None else tokens["line"]

        if self._direction == DividerOrientation.HORIZONTAL:
            self._render_horizontal(context, line_color)
        else:
            self._render_vertical(context, line_color)

    def _render_horizontal(self, context: IGraphicsContext, line_color: Color):
        """水平分割线：margin_vertical | 内容行 | margin_vertical（局部坐标）"""
        tokens = resolve_component_tokens("Divider", self._size or ComponentSize.MEDIUM)
        margin = self.margin_vertical
        content_height = self.height - margin * 2
        center_y = margin + content_height / 2

        if not self.title:
            self._paint_hline(context, 0, self.width, center_y, line_color)
            return

        font = Font(size=self._title_font_size, weight=self._title_font_weight)
        if self._text_metrics is not None:
            text_width, text_height = self._text_metrics
        else:
            text_width = float(estimate_text_width(str(self.title), self._title_font_size))
            text_height = float(self._title_font_size)

        padding = float(self.title_padding)
        # 长标题溢出处理（F-DA-26）：标题最多占满可用宽度（扣除两侧 padding），
        # 超长部分截断并加省略号，避免文本画出组件矩形、压住/越过两侧线段。
        available_text_width = max(0.0, self.width - padding * 2)
        display_title = str(self.title)
        if text_width > available_text_width:
            text_width = available_text_width
            display_title = self._ellipsize_title(display_title, self._title_font_size, available_text_width)
        total_text_width = text_width + padding * 2
        left_width, right_width = self._split_rails(self.width - total_text_width)

        if left_width > 0:
            self._paint_hline(context, 0, left_width, center_y, line_color)

        text_color = tokens["title"]
        text_x = left_width + padding
        text_y = center_y - text_height / 2
        text_rect = Rect(int(text_x), int(text_y), int(text_width), int(text_height))
        context.draw_text(display_title, text_rect, font, text_color)

        if right_width > 0:
            self._paint_hline(context, left_width + total_text_width, self.width, center_y, line_color)

    @staticmethod
    def _ellipsize_title(text: str, font_size: float, max_width: float) -> str:
        """按估算宽度截断标题并追加省略号（宽度超限时才调用）。"""
        if max_width <= 0.0:
            return ""
        ellipsis = "…"
        if estimate_text_width(ellipsis, font_size) > max_width:
            return ""
        low, high = 0, len(text)
        while low < high:
            mid = (low + high + 1) // 2
            if estimate_text_width(text[:mid] + ellipsis, font_size) <= max_width:
                low = mid
            else:
                high = mid - 1
        return text[:low] + ellipsis

    def _split_rails(self, remaining: float) -> Tuple[float, float]:
        """标题两侧线段宽度：center 均分；start/end 标题侧短线占 5%（antd 规则）"""
        remaining = max(0.0, remaining)
        if self.title_placement is DividerTitlePlacement.START:
            left = remaining * _TITLE_RAIL_RATIO
        elif self.title_placement is DividerTitlePlacement.END:
            left = remaining * (1 - _TITLE_RAIL_RATIO)
        else:
            left = remaining / 2
        return left, remaining - left

    def _render_vertical(self, context: IGraphicsContext, line_color: Color):
        """垂直分割线：margin_horizontal | 内容列 | margin_horizontal（局部坐标）"""
        tokens = resolve_component_tokens("Divider", self._size or ComponentSize.MEDIUM)
        margin = self.margin_horizontal
        content_width = self.width - margin * 2
        center_x = margin + content_width / 2

        if not self.title:
            self._paint_vline(context, 0, self.height, center_x, line_color)
            return

        font = Font(size=self._title_font_size, weight=self._title_font_weight)
        if self._text_metrics is not None:
            char_width, char_height = self._text_metrics
        else:
            char_width = char_height = float(self._title_font_size)

        padding = float(self.title_padding)
        total_text_height = len(self.title) * char_height + padding * 2
        top_height = max(0.0, (self.height - total_text_height) / 2)
        bottom_start = top_height + total_text_height

        if top_height > 0:
            self._paint_vline(context, 0, top_height, center_x, line_color)

        text_color = tokens["title"]
        text_start_y = top_height + padding
        for i, ch in enumerate(self.title):
            ch_rect = Rect(
                int(center_x - char_width / 2),
                int(text_start_y + i * char_height),
                int(char_width),
                int(char_height),
            )
            context.draw_text(str(ch), ch_rect, font, text_color)

        if bottom_start < self.height:
            self._paint_vline(context, bottom_start, self.height, center_x, line_color)

    def _paint_hline(self, context: IGraphicsContext, x_start: float, x_end: float, y_center: float, color: Color):
        """绘制一段水平线（solid 单矩形；dashed/dotted 分段）"""
        start = int(round(x_start))
        end = int(round(x_end))
        if end <= start:
            return
        if self.variant is DividerVariant.SOLID:
            top = int(y_center) - self.line_width // 2
            context.draw_rectangle(Rect(start, top, end - start, self.line_width), fill_color=color)
            return
        on, off = self._segment_pattern()
        self._draw_segmented_line(context, start, int(y_center), end, int(y_center), color, on, off)

    def _paint_vline(self, context: IGraphicsContext, y_start: float, y_end: float, x_center: float, color: Color):
        """绘制一段垂直线（solid 单矩形；dashed/dotted 分段）"""
        start = int(round(y_start))
        end = int(round(y_end))
        if end <= start:
            return
        if self.variant is DividerVariant.SOLID:
            left = int(x_center) - self.line_width // 2
            context.draw_rectangle(Rect(left, start, self.line_width, end - start), fill_color=color)
            return
        on, off = self._segment_pattern()
        self._draw_segmented_line(context, int(x_center), start, int(x_center), end, color, on, off)

    def _segment_pattern(self) -> Tuple[int, int]:
        """虚线段长 / 间隔（dotted 用方点；dash 节拍读 metrics，compact 收缩）"""
        if self.variant is DividerVariant.DOTTED:
            return max(1, self.line_width), max(2, self.line_width * 2)
        metrics = divider_metrics()
        return int(metrics["dash_on"]), int(metrics["dash_off"])

    def _draw_segmented_line(
        self, context: IGraphicsContext, x1: int, y1: int, x2: int, y2: int, color: Color, on: int, off: int
    ):
        """按 on/off 节拍绘制轴对齐分段线"""
        period = on + off
        if period <= 0:
            return
        width = self.line_width

        if x1 == x2:
            length = abs(y2 - y1)
            top = min(y1, y2)
            pos = 0
            while pos < length:
                seg_end = min(pos + on, length)
                context.draw_rectangle(Rect(x1 - width // 2, top + pos, width, seg_end - pos), fill_color=color)
                pos += period
        else:
            length = abs(x2 - x1)
            left = min(x1, x2)
            pos = 0
            while pos < length:
                seg_end = min(pos + on, length)
                context.draw_rectangle(Rect(left + pos, y1 - width // 2, seg_end - pos, width), fill_color=color)
                pos += period
