"""
Timeline 时间线组件
按时间顺序展示事件流
"""

from typing import List, Optional, Tuple, Union

from ...core import Color, Font, Rect
from ...platform.rendering import IGraphicsContext
from .._color import ColorLike, coerce_color, is_color_literal
from .._metrics import resolve_component_tokens, timeline_metrics
from .._semantic_colors import resolve_type_color
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component


class TimelineItem:
    """时间线项"""

    def __init__(
        self,
        title: str,
        content: str = "",
        timestamp: str = "",
        color: Optional[ColorLike] = "primary",
    ):
        """
        Args:
            title: 标题
            content: 内容描述
            timestamp: 时间戳文本
            color: 节点颜色（语义色 primary/success/warning/danger/info 或具体 Color/十六进制）
        """
        self.title = title
        self.content = content
        self.timestamp = timestamp
        self.color = color  # type: ignore[assignment]

    @property
    def color(self) -> Optional[Union[Color, str]]:
        return self._color

    @color.setter
    def color(self, value: Optional[ColorLike]):
        if isinstance(value, str) and is_color_literal(value):
            value = Color.from_hex(value)
        elif isinstance(value, (tuple, list)):
            value = coerce_color(value)
        elif isinstance(value, str):
            normalized = value.strip().lower()
            if normalized not in ("primary", "success", "warning", "danger", "info", "error", "default"):
                raise ValueError(f"未知 TimelineItem 颜色 {value!r}")
            value = normalized
        self._color = value


class Timeline(Component):
    """
    时间线组件

    特性：
    - 支持自定义节点颜色/类型
    - 支持时间戳显示
    - 支持标题和内容

    用法：
        Timeline(items=[
            TimelineItem("创建项目", "初始化项目结构", "2024-01-01"),
            TimelineItem("开发功能", "完成核心模块", "2024-01-15", color="success"),
            TimelineItem("发布上线", "v1.0 正式发布", "2024-02-01", color="danger"),
        ])
    """

    def _get_item_color(self, item: TimelineItem):
        """按 color 从当前主题动态解析节点颜色（主题切换安全）。"""
        color = item.color
        if isinstance(color, Color):
            return color
        if color in (None, "default"):
            return resolve_component_tokens("Timeline")["dot"]
        if color == "primary":
            return resolve_component_tokens("Timeline")["dot"]
        return resolve_type_color(color, default_token="primary")

    # ── 声明式属性（reactive_attr）──
    show_timestamp = reactive_attr(default=True, invalidates="layout")

    def __init__(self, items: Optional[List[TimelineItem]] = None, show_timestamp: bool = True, **kwargs):
        """
        Args:
            items: 时间线项列表（TimelineItem 列表）
            show_timestamp: 是否显示时间戳
        """
        super().__init__(**kwargs)

        self.items = items or []
        self.show_timestamp = show_timestamp

    @property
    def items(self) -> List[TimelineItem]:
        return self._items

    @items.setter
    def items(self, value: List[TimelineItem]):
        self._items = value or []
        self.request_layout()

    def _get_item_height(self, item: TimelineItem) -> float:
        metrics = timeline_metrics()
        tokens = resolve_component_tokens("Timeline")
        h = float(tokens["title_font_size"]) + metrics["item_gap"]
        if item.content:
            h += float(tokens["content_font_size"]) + metrics["row_gap"]
        if self.show_timestamp and item.timestamp:
            h += float(tokens["time_font_size"]) + metrics["row_gap"]
        h += float(tokens["item_padding_bottom"])
        return max(h, metrics["min_height"])

    def get_preferred_size(self) -> Tuple[float, float]:
        metrics = timeline_metrics()
        total_h = 0.0
        for i, item in enumerate(self._items):
            total_h += self._get_item_height(item)
            if i < len(self._items) - 1:
                total_h += metrics["item_gap"]
        return (300.0, total_h)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        metrics = timeline_metrics()
        tokens = resolve_component_tokens("Timeline")
        dot_r = metrics["dot_radius"]
        left_margin = metrics["left_margin"]
        content_gap = metrics["content_gap"]
        item_gap = metrics["item_gap"]
        row_gap = metrics["row_gap"]
        dot_offset_y = float(tokens["dot_offset_y"])
        dot_border_width = float(tokens["dot_border_width"])
        item_padding_bottom = float(tokens["item_padding_bottom"])
        # 局部坐标：line_x 即 left_margin，y 起始为 0
        line_x = left_margin
        y = 0.0

        title_size = int(tokens["title_font_size"])
        content_size = int(tokens["content_font_size"])
        time_size = int(tokens["time_font_size"])
        font_title = Font(size=title_size, weight=int(tokens["title_weight"]))
        font_content = Font(size=content_size, weight=int(tokens["content_weight"]))
        font_time = Font(size=time_size, weight=int(tokens["time_weight"]))

        # ✅ theme_manager.current_theme.X 现在直接返回 Color 实例，无需 to_rgb/from_tuple 往返
        border_color = tokens["tail"]
        title_color = tokens["title"]
        content_color = tokens["content"]
        time_color = tokens["time"]

        for i, item in enumerate(self._items):
            # 动态解析节点颜色（当前主题）
            dot_color = self._get_item_color(item)

            dot_rect = Rect(line_x - dot_r, y + dot_offset_y, dot_r * 2, dot_r * 2)
            # antd dotBorderWidth：外环取 tail 色，内芯取节点色（0 = 不画外环）。
            # 内描边宽度不得超过半径，否则内芯直径会变负；超限时夹到半径，内芯收为 0。
            border_w = min(dot_r, dot_border_width)
            if border_w > 0:
                inner_r = dot_r - border_w
                context.draw_ellipse(dot_rect, fill_color=border_color)
                inner_rect = Rect(
                    line_x - inner_r,
                    y + dot_offset_y + border_w,
                    inner_r * 2,
                    inner_r * 2,
                )
                context.draw_ellipse(inner_rect, fill_color=dot_color)
            else:
                context.draw_ellipse(dot_rect, fill_color=dot_color)

            if i < len(self._items) - 1:
                item_h = self._get_item_height(item) + item_gap
                context.draw_line(
                    line_x,
                    y + dot_r * 2 + dot_offset_y,
                    line_x,
                    y + item_h,
                    border_color,
                    metrics["line_width"],
                )

            content_x = line_x + dot_r + content_gap
            content_w = self.width - left_margin - dot_r - content_gap

            title_rect = Rect(content_x, y, content_w, title_size)
            context.draw_text(item.title, title_rect, font_title, title_color)
            y += title_size + row_gap

            if item.content:
                content_rect = Rect(content_x, y, content_w, content_size)
                context.draw_text(item.content, content_rect, font_content, content_color)
                y += content_size + row_gap

            if self.show_timestamp and item.timestamp:
                time_rect = Rect(content_x, y, content_w, time_size)
                context.draw_text(item.timestamp, time_rect, font_time, time_color)
                y += time_size + row_gap

            y += item_gap + item_padding_bottom
