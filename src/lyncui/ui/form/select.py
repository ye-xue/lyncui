"""
Select 下拉选择组件（组合式架构）
支持单选、搜索过滤、禁用状态
"""

import math
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Sequence, Tuple, Union, cast

from ...core import Color, Font, Rect
from ...core.events import EventType
from ...core.text_utils import estimate_text_width
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._color import ColorLike, coerce_color
from .._empty_state import create_empty_view, create_loading_view
from .._focus_ring import focus_ring_bounds, paint_focus_ring, register_focusable, unregister_focusable
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import select_metrics, select_tokens
from .._semantic_colors import resolve_color
from ..core import BoxConstraints, Component
from ..display import Text
from ..display.icon import Icon
from ..display.icons import Down
from ..enums import (
    ComponentSize,
    ScrollbarMode,
    ScrollPhysics,
    SelectMode,
    TooltipPosition,
    ValidateStatus,
)
from ..layouts import Align, Column, Container, Expanded, ListView, SizedBox
from ..motion import MotionValue, lerp_color
from ..overlay.anchored_panel import AnchoredPanel
from ..overlay.placement import OverlaySide
from ._trigger import ThemeListenerMixin, build_trigger
from .input import paint_validation_badge, validation_color

if TYPE_CHECKING:
    from ..feedback.tooltip import Tooltip
    from .input import Input


class SelectOption:
    """下拉选项（叶子项，不可嵌套分组）。"""

    def __init__(
        self,
        label: str,
        value: Any = None,
        disabled: bool = False,
    ):
        """
        Args:
            label: 选项显示文本
            value: 选项值（None 时使用 label）
            disabled: 是否禁用
        """
        self.label = label
        self.value = value if value is not None else label
        self.disabled = disabled
        self.group_header = False
        # 内部字段：所属分组名（由 options 中的分组结构写入，不作为公开参数）
        self._group_label: Optional[str] = None

    def __repr__(self):
        return f"SelectOption(label={self.label!r}, value={self.value!r})"


class SelectOptionGroup:
    """选项分组（对齐 Ant Design options 嵌套 ``{label, options}``）。"""

    def __init__(self, label: str, options: Optional[List[Union["SelectOption", dict]]] = None):
        self.label = label
        self.options = list(options or [])

    def __repr__(self):
        return f"SelectOptionGroup(label={self.label!r}, options={self.options!r})"


_GROUP_HEADER_VALUE = object()


class _MultiValueView(Component):
    """多选触发器内的标签行（单行、溢出显示 +N、支持 max_tag_count）。

    每个标签带关闭按钮（×），点击删除对应选中值（对齐 antd 可关闭标签）。
    标签在 ``layout`` 阶段测量并缓存矩形，``render`` 只按缓存绘制（§18）。
    """

    # 标签固定几何中无 metrics key 的部分：关闭图标尺寸 / +N 槽宽
    _CLOSE_ICON = 10
    _PLUS_WIDTH = 30

    def __init__(self, select: "Select"):
        super().__init__()
        self._select = select
        self._chips: List[Tuple[str, float, float, float, float]] = []
        self._plus_text = ""
        self._plus_rect: Optional[Tuple[float, float, float, float]] = None
        self._font: Optional[Font] = None
        self._close_hovered: int = -1

    def _chip_metrics(self) -> Dict[str, int]:
        """标签内边距 / 间距（layout/render 时读取，不缓存）。"""
        return select_metrics(self._select.size)

    def _chip_fixed_width(self) -> float:
        """标签中不随文本变化的部分：左右内边距 + 关闭按钮 + 文本间距。"""
        metrics = self._chip_metrics()
        return metrics["chip_padding_x"] * 2 + self._CLOSE_ICON + metrics["chip_close_gap"]

    def close_rect(self, index: int) -> Tuple[float, float, float]:
        """第 index 个标签的关闭按钮局部矩形 (x, y, size)。"""
        _, x, y, w, h = self._chips[index]
        size = self._CLOSE_ICON
        return (x + w - self._chip_metrics()["chip_padding_x"] - size, y + (h - size) / 2, float(size))

    def close_hit_rect(self, index: int) -> Tuple[float, float, float, float]:
        """第 index 个标签关闭按钮的命中矩形（视觉 10，外扩到 ≥24×24）。

        水平方向保持命中宽度整体平移进该 chip 的矩形，避免扩到相邻 chip；
        垂直方向钳制到 ``[0, self.height]``，避免超出触发器。
        """
        cx, cy, size = self.close_rect(index)
        hit_x, hit_y, hit_w, hit_h = expand_hit_rect(cx, cy, size, size)
        _, chip_x, _chip_y, chip_w, _chip_h = self._chips[index]
        if chip_w < hit_w:
            # 极窄 chip（理论上不可达）：退化为整个 chip 宽，绝不越界
            hit_x, hit_w = chip_x, chip_w
        else:
            hit_x = min(max(hit_x, chip_x), chip_x + chip_w - hit_w)
        limit = float(self.height)
        if limit < hit_h:
            hit_y, hit_h = 0.0, max(0.0, limit)
        else:
            hit_y = min(max(hit_y, 0.0), limit - hit_h)
        return (hit_x, hit_y, hit_w, hit_h)

    def hit_close(self, lx: float, ly: float) -> int:
        """命中关闭按钮的标签下标（无命中返回 -1）。"""
        for index in range(len(self._chips)):
            if contains_hit(self.close_hit_rect(index), lx, ly):
                return index
        return -1

    def set_close_hover(self, index: int) -> None:
        if self._close_hovered == index:
            return
        self._close_hovered = index
        self.request_repaint()

    def _measure(self, text: str, font: Font) -> float:
        with self.measure_context() as ctx:
            if ctx is not None:
                try:
                    width, _ = ctx.measure_text(text, font)
                    return float(width)
                except Exception:
                    pass
        return estimate_text_width(text, font.size)

    def _truncate(self, text: str, max_width: float, font: Font) -> str:
        if max_width <= 0:
            return ""
        if self._measure(text, font) <= max_width:
            return text
        ellipsis = "…"
        if self._measure(ellipsis, font) > max_width:
            return ""
        result = text
        while result and self._measure(result + ellipsis, font) > max_width:
            result = result[:-1]
        return result + ellipsis if result else ""

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        self.width = constraints.max_width if constraints.max_width != float("inf") else constraints.min_width
        self.height = min(
            constraints.max_height if constraints.max_height != float("inf") else self._select.effective_height,
            float(self._select.effective_height),
        )
        font = Font(size=self._select.effective_font_size, weight=theme_manager.current_theme.font_weight_normal)
        self._font = font
        labels = self._select.selected_labels()
        self._chips = []
        self._plus_text = ""
        self._plus_rect = None
        if not labels:
            return (self.width, self.height)

        max_count = self._select.max_tag_count
        limit = len(labels) if max_count is None else max(0, min(max_count, len(labels)))
        footer = len(labels) > limit
        available = self.width
        chip_metrics = self._chip_metrics()
        chip_h = min(float(chip_metrics["chip_height"]), self.height)
        chip_gap = chip_metrics["chip_gap"]
        y = (self.height - chip_h) / 2
        x = 0.0
        for index, label in enumerate(labels[:limit]):
            reserve = self._PLUS_WIDTH + chip_gap if (footer or index < limit - 1) else 0.0
            max_chip_w = max(0.0, available - x - reserve)
            text_max = max_chip_w - self._chip_fixed_width()
            if text_max <= 0:
                # 剩余宽度连关闭按钮都放不下：后续全部计入 +N
                footer = True
                limit = index
                break
            text_w = self._measure(label, font)
            if text_w <= text_max:
                display = label
                chip_w = self._chip_fixed_width() + text_w
            else:
                display = self._truncate(label, text_max, font)
                if not display:
                    # 放不下任何可见文本：不渲染空白标签，后续全部计入 +N
                    footer = True
                    limit = index
                    break
                chip_w = self._chip_fixed_width() + self._measure(display, font)
            self._chips.append((display, x, y, chip_w, chip_h))
            x += chip_w + chip_gap

        hidden = len(labels) - len(self._chips)
        if hidden > 0:
            self._plus_text = f"+{hidden}"
            plus_w = min(available - x, self._PLUS_WIDTH + 4)
            if plus_w > 6:
                self._plus_rect = (x, y, plus_w, chip_h)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        tokens = select_tokens(self._select.size)
        font = self._font or Font(size=self._select.effective_font_size, weight=theme_manager.current_theme.font_weight_normal)
        chip_padding_x = self._chip_metrics()["chip_padding_x"]
        if not self._chips and self._plus_rect is None:
            if self._select._value:
                return
            placeholder_color = tokens["disabled_text"] if not self._select.enabled else tokens["placeholder"]
            text = self._select.placeholder
            _, text_h = context.measure_text(text, font)
            context.draw_text(text, Rect(0, (self.height - text_h) / 2, self.width, text_h), font, placeholder_color)
            return

        enabled = self._select.enabled
        text_color = tokens["chip_text"] if enabled else tokens["chip_disabled_text"]
        for index, (display, x, y, w, h) in enumerate(self._chips):
            context.draw_rectangle(
                Rect(x, y, w, h),
                fill_color=tokens["chip_bg"] if enabled else tokens["chip_disabled_bg"],
                border_color=tokens["chip_border"] if enabled else tokens["chip_disabled_border"],
                border_width=float(theme_manager.current_theme.line_width),
                radius=int(tokens["chip_radius"]),
            )
            _, text_h = context.measure_text(display, font)
            text_w = max(0.0, w - self._chip_fixed_width())
            context.draw_text(
                display,
                Rect(x + chip_padding_x, y + (h - text_h) / 2, text_w, text_h),
                font,
                text_color,
            )
            cx, cy, size = self.close_rect(index)
            if enabled and index == self._close_hovered:
                context.draw_rectangle(
                    Rect(cx - 2, cy - 2, size + 4, size + 4),
                    # 叠在标签底色之上需要更深的填充才可见
                    fill_color=tokens["chip_close_bg"],
                    radius=int(size // 2 + 2),
                )
            if not enabled:
                icon_color = tokens["chip_disabled_text"]
            elif index == self._close_hovered:
                icon_color = tokens["chip_icon_active"]
            else:
                icon_color = tokens["chip_icon"]
            ccx, ccy = cx + size / 2, cy + size / 2
            half = size / 2 - 2
            context.draw_line(ccx - half, ccy - half, ccx + half, ccy + half, icon_color, 1)
            context.draw_line(ccx + half, ccy - half, ccx - half, ccy + half, icon_color, 1)
        if self._plus_rect is not None:
            x, y, w, h = self._plus_rect
            context.draw_rectangle(
                Rect(x, y, w, h), fill_color=tokens["chip_bg"], radius=int(tokens["chip_radius"])
            )
            _, text_h = context.measure_text(self._plus_text, font)
            context.draw_text(
                self._plus_text,
                Rect(x + 4, y + (h - text_h) / 2, w - 8, text_h),
                font,
                tokens["chip_plus_text"],
            )


class _RotatingArrow(Component):
    """触发器箭头：展开 0→180° 旋转（绘制期 rotate，不参与布局）。

    状态过渡用 ``MotionValue``（batch0 基元，审计 §3.5）：``render`` 读取插值
    角度，动画帧只 ``request_repaint``（绝不 ``request_layout``）。
    旋转是装饰性绘制：视觉与命中同源由父组件（Select 自身命中矩形）保证。
    """

    # 对子树施加绘制期旋转：子组件布局坐标不代表实际绘制位置，禁用子树剔除
    _allows_subtree_culling = False

    def __init__(self, icon: Icon, *, open: bool):
        super().__init__()
        self._icon = icon
        self.add_child(icon)
        self._open = bool(open)
        self._motion = MotionValue(self, initial=1.0 if self._open else 0.0, duration="base")

    def set_open(self, is_open: bool) -> None:
        """动画到展开 / 收起角度（可中断；动效关闭时同步跳终值）。"""
        self._open = bool(is_open)
        self._motion.set_target(1.0 if self._open else 0.0)

    @property
    def angle(self) -> float:
        """当前旋转角度（度：0 = 向下，180 = 向上）。"""
        return 180.0 * self._motion.value

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        width, height = self._icon.layout(constraints)
        self._icon.set_bounds_internal(0, 0, width, height)
        self.width, self.height = width, height
        return (width, height)

    def render(self, context: IGraphicsContext):
        angle = self.angle
        if angle == 0.0:
            self._icon.paint(context)
            return
        center_x = self.width / 2
        center_y = self.height / 2
        context.save()
        context.rotate(angle, center_x, center_y)
        self._icon.paint(context)
        context.restore()

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：旋转外接圆保守边界（AGENTS §18）。"""
        center_x = self.width / 2
        center_y = self.height / 2
        radius = math.hypot(center_x, center_y)
        return (center_x - radius, center_y - radius, 2 * radius, 2 * radius)

    def on_mount(self):
        """挂载时接回旋转过渡（复用同一实例再挂载：主题重建换面板子树）。"""
        super().on_mount()
        self._motion.revive()

    def on_unmount(self):
        self._motion.dispose()
        super().on_unmount()


class _OptionRow(Container):
    """下拉选项行：hover 背景色绘制期过渡（``lerp_color``，可中断）。

    antd ``transition: all .2s`` 语义：hover / 移出都从当前颜色渐变到目标
    颜色。选中 / 分组标题 / 禁用行保持静态底色（antd 优先级：选中 > hover）；
    普通行在面板底色 ``surface`` 与 ``fill_tertiary`` 之间插值。

    过渡进度用 ``MotionValue``（batch0 基元）：``render`` 读取插值颜色，
    动画帧只 ``request_repaint``（绝不 ``request_layout``）。
    """

    def __init__(
        self,
        base_bg: Optional[Color],
        *,
        surface_color: Color,
        hover_color: Color,
        hovered: bool = False,
        **kwargs,
    ):
        # 底色由本类 render 绘制（需要逐帧插值），Container 自身不再画静态背景
        kwargs.pop("color", None)
        super().__init__(color=None, **kwargs)
        self._base_bg = base_bg
        self._surface_color = surface_color
        self._hover_color = hover_color
        self._motion = MotionValue(self, initial=1.0 if hovered else 0.0, duration="base")

    def set_hovered(self, hovered: bool) -> None:
        """动画到 hover / 复原地色（选中 / 分组 / 禁用行不受影响）。"""
        if self._base_bg is not None:
            return
        self._motion.set_target(1.0 if hovered else 0.0)

    @property
    def hover_progress(self) -> float:
        return self._motion.value

    def render(self, context: IGraphicsContext):
        progress = self._motion.value
        radius = float(self.effective_border_radius)
        if self._base_bg is not None:
            context.draw_rectangle(
                Rect(0, 0, self.width, self.height),
                fill_color=self._base_bg,
                radius=radius,
            )
        elif progress > 0.0:
            color = lerp_color(self._surface_color, self._hover_color, progress)
            context.draw_rectangle(
                Rect(0, 0, self.width, self.height), fill_color=color, radius=radius
            )
        for child in self._children:
            child.paint(context)

    def on_mount(self):
        """挂载时接回 hover 过渡（复用同一实例再挂载：主题重建换面板子树）。"""
        super().on_mount()
        self._motion.revive()

    def on_unmount(self):
        self._motion.dispose()
        super().on_unmount()


class _SelectOverlay(AnchoredPanel):
    """
    下拉覆盖层组件（锚定面板）

    面板参与正常 layout pass：``OverlayLayer`` 按锚点（Select 触发器）解析位置，
    面板宽度与触发器等宽（``match_anchor_width``），高度由选项内容 + 窗口约束决定。
    窗口 resize / 页面滚动后下一次布局自动重新解析，不再手工量算坐标。

    所有鼠标事件（hover、click）在 overlay 层直接处理，
    通过局部坐标映射确定鼠标位于哪个选项上，避免子组件事件传播问题。

    结构：
    _SelectOverlay (面板尺寸)
    └── _dropdown_panel (Container: 下拉面板，铺满 overlay)
        ├── Input (搜索过滤框, show_search=True 时)
        └── Expanded → ListView (可滚动选项列表 + 常驻滚动条)
            ├── Container(Text(选项0))
            ├── Container(Text(选项1))
            └── ...
    """

    def __init__(self, select: "Select"):
        super().__init__(
            select,
            anchor=select,
            preferred_side=OverlaySide.BOTTOM,
            gap=float(select.GAP),
            match_anchor_width=True,
            dismiss_on_outside_click=True,
        )
        self._select = select
        self._dropdown_panel: Optional[Container] = None
        self._options_list: Optional[ListView] = None
        self._option_rows: List[_OptionRow] = []
        self._option_texts: List[Optional[Text]] = []
        self._option_values: List[SelectOption] = []
        self._scroll_offset: float = 0.0
        self._last_mouse: Tuple[float, float] = (-1.0, -1.0)  # 窗口坐标（tooltip 锚点）
        self._last_local: Tuple[float, float] = (-1.0, -1.0)  # overlay 局部坐标
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_WHEEL, self._handle_mouse_wheel)

    def _to_local(self, component: Component, lx: float, ly: float) -> Tuple[float, float]:
        """overlay 局部坐标 → 指定后代组件的局部坐标（沿父链减 offset）。"""
        x, y = lx, ly
        node: Optional[Component] = component
        while node is not None and node is not self:
            x -= node.offset_x
            y -= node.offset_y
            node = node.parent
        return (x, y)

    def _get_option_at(self, lx: float, ly: float):
        """按 overlay 局部坐标命中选项（返回选项与可见索引）。"""
        list_view = self._options_list
        if not self._dropdown_panel or list_view is None:
            return None, -1

        rel_x, rel_y = self._to_local(list_view, lx, ly)
        if not list_view.contains_point(rel_x, rel_y):
            return None, -1

        visible_options = self._select._get_visible_options()
        item_height = self._select.effective_item_height
        idx = int((rel_y + list_view.scroll_offset) // item_height)
        if 0 <= idx < len(visible_options):
            return visible_options[idx], idx
        return None, -1

    def _rebuild(self):
        select = self._select
        if not select._dropdown_open:
            self.clear_children()
            self._dropdown_panel = None
            self._options_list = None
            self._option_rows = []
            self._option_texts = []
            self._option_values = []
            select._dropdown_empty_view = None
            select._empty_state_height = None
            return

        old_options_list = self._options_list
        loading = select.loading
        visible_options = select._get_visible_options() if not loading else []
        # 搜索有词但无匹配：保留单行「无匹配结果」，不切换到空态视图（F-SEL-01）
        no_match = bool(select.show_search and select._filter_text and len(visible_options) == 0)
        empty_view: Optional[Component] = None
        empty_height: Optional[float] = None
        if loading:
            # 加载态优先于空态：陈旧选项不再展示，面板高度按加载视图测量（≥ 选项行高）
            empty_view = create_loading_view()
            empty_height = select._measure_empty_height(empty_view)
        elif not visible_options and not no_match and select.show_empty:
            empty_view = select._get_empty_view()
            empty_height = select._measure_empty_height(empty_view)
        select._dropdown_empty_view = empty_view
        select._empty_state_height = empty_height
        # 空态组件可能是用户复用的实例，先摘离旧 ListView，避免同一子树被两棵树同时持有
        if old_options_list is not None and empty_view is not None and old_options_list.empty is empty_view:
            old_options_list.empty = None
        option_widgets: List[Component] = []
        self._option_rows = []
        self._option_texts = []
        self._option_values = []
        tokens = select_tokens(select.size)
        font_size = select.effective_font_size
        item_height = select.effective_item_height
        option_metrics = select_metrics(select.size)
        option_padding_x = option_metrics["option_padding_x"]
        option_padding_y = option_metrics["option_padding_y"]
        group_indent = option_metrics["group_indent"]

        if loading:
            # 加载中不构建选项行（避免展示陈旧数据与键盘误选）
            pass
        elif no_match:
            no_result = Container(
                child=Text(text="无匹配结果", font_size=font_size, color=tokens["empty_text"], selectable=False),
                height=item_height,
                color=None,
                alignment="center_left",
                padding=option_metrics["empty_padding"],
            )
            option_widgets.append(no_result)
        else:
            for idx, opt in enumerate(visible_options):
                opt_text: Optional[Text]
                if opt.group_header:
                    # antd 语义：组标题用小号灰色文本（colorTextDescription），与选项明显区分
                    opt_text = Text(
                        text=opt.label,
                        font_size=int(tokens["option_group_font_size"]),
                        selectable=False,
                        ellipsis=True,
                        color=tokens["option_group_text"],
                    )
                    row_child: Component = Align(child=opt_text, alignment="center_left")
                elif select.option_render is not None:
                    custom = select.option_render(opt, select._is_value_selected(opt.value))
                    if custom is not None:
                        opt_text = None
                        row_child = Align(child=custom, alignment="center_left")
                    else:
                        opt_text = self._build_option_text(opt, font_size, select._is_value_selected(opt.value))
                        row_child = Align(child=opt_text, alignment="center_left")
                else:
                    opt_text = self._build_option_text(opt, font_size, select._is_value_selected(opt.value))
                    row_child = Align(child=opt_text, alignment="center_left")
                opt_container = _OptionRow(
                    # ListView 给子项 loose 交叉轴约束：行容器保持无 alignment 才能
                    # 铺满面板宽度（hover/选中背景整行），文本居中由内部 Align 负责
                    child=row_child,
                    height=item_height,
                    border_radius=int(option_metrics["option_border_radius"]),
                    base_bg=self._option_base_bg(opt),
                    surface_color=tokens["dropdown_bg"],
                    hover_color=tokens["option_hover_bg"],
                    hovered=idx == select._hovered_index,
                    # 组内子选项左侧缩进，与组标题形成层级（标题/无分组选项保持基准内边距）
                    padding=(
                        (
                            option_padding_x + group_indent,
                            option_padding_y,
                            option_padding_x,
                            option_padding_y,
                        )
                        if opt._group_label is not None
                        else (
                            option_padding_x,
                            option_padding_y,
                            option_padding_x,
                            option_padding_y,
                        )
                    ),
                )
                option_widgets.append(opt_container)
                self._option_rows.append(opt_container)
                self._option_texts.append(opt_text)
                self._option_values.append(opt)

        from ..enums import CrossAxisAlignment, MainAxisSize

        list_view = ListView(
            children=option_widgets,
            empty=empty_view,
            spacing=0,
            padding=0,
            physics=ScrollPhysics.CLAMPING,
            scrollbar_mode=ScrollbarMode.THUMB_ONLY,
        )
        # 重建时保留滚动位置；下一次 layout pass 会把偏移烤进子项 offset
        list_view.scroll_offset = self._scroll_offset
        list_view.on(EventType.SCROLL, self._on_options_scroll)
        self._options_list = list_view

        dropdown_children: List[Component] = []
        if select.show_search and select._filter_input:
            # 过滤框跨面板复用：先从旧面板树摘除（不卸载，保留文本/焦点/绑定），
            # 避免旧面板整体卸载时把它一起销毁；随后挂到新面板。
            filter_input = select._filter_input
            if filter_input.parent is not None:
                filter_input.parent.detach_child(filter_input)
            dropdown_children.append(filter_input)
        # Column 撑满面板高度（OverlayLayer 传入 tight 高度），Expanded 让
        # ListView 视口随窗口 resize / 面板夹取自动收缩，无需手工算视口高度。
        dropdown_children.append(Expanded(child=list_view))

        old_panel = self._dropdown_panel
        self._dropdown_panel = Container(
            child=Column(
                children=dropdown_children,
                spacing=0,
                padding=0,
                main_axis_size=MainAxisSize.MAX,
                cross_axis_align=CrossAxisAlignment.STRETCH,
            ),
            # antd 语义：浮层用 colorBgElevated；表面圆角 / 阴影按「表面 8 + secondary 成组」
            # 统一（GUIDE_design §2.4，2026-12-01 视觉决策 ⑤/⑨）——描边不再承担抬升语义。
            # antd `.ant-select-dropdown { padding: paddingXXS }` = 4。
            color=tokens["dropdown_bg"],
            border_width=0,
            border_radius=int(tokens["panel_border_radius"]),
            padding=int(option_metrics["panel_padding"]),
            alignment="top_left",
        )
        if old_panel is not None and old_panel in self._children:
            # 旧面板其余子树整体卸载；过滤框已在上面转移，不受影响
            self.replace_child(old_panel, self._dropdown_panel)
        else:
            self.add_child(self._dropdown_panel)

        # 面板尺寸由 OverlayLayer 的约束决定；这里只请求下一次 layout pass
        self.request_layout()

    def _build_option_text(self, opt: SelectOption, font_size: int, selected: bool) -> Text:
        tokens = select_tokens(self._select.size)
        if opt.disabled:
            color = tokens["option_disabled_text"]
        elif selected:
            color = tokens["option_selected_color"]
        else:
            color = None
        return Text(
            text=opt.label,
            font_size=font_size,
            strong=selected,
            selectable=False,
            ellipsis=True,
            color=color,
        )

    def _option_bg(self, index: int, opt: SelectOption):
        """选项背景色优先级（查询辅助）：分组标题/禁用 > 选中 > hover > 无。

        实际绘制由 ``_OptionRow`` 完成：选中等静态底色取 ``_option_base_bg``，
        hover 底色由行内 ``MotionValue`` 逐帧插值（批次 1-C）。
        """
        if opt.group_header or opt.disabled:
            return None
        tokens = select_tokens(self._select.size)
        if self._select._is_value_selected(opt.value):
            # 选中面统一走组件 token（默认 = AntD colorPrimaryBg）
            return tokens["option_selected_bg"]
        if index == self._select._hovered_index:
            # antd 语义：hover 用 colorFillTertiary
            return tokens["option_hover_bg"]
        return None

    def _option_base_bg(self, opt: SelectOption):
        """选项静态底色（选中行；hover 由 ``_OptionRow`` 逐帧插值）。"""
        if opt.group_header or opt.disabled:
            return None
        if self._select._is_value_selected(opt.value):
            return select_tokens(self._select.size)["option_selected_bg"]
        return None

    def refresh_hover(self, old_index: int, new_index: int):
        """原地切换 hover 行（颜色过渡由行内 ``MotionValue`` 驱动，不重建列表）。"""
        for idx in (old_index, new_index):
            if 0 <= idx < len(self._option_rows):
                self._option_rows[idx].set_hovered(idx == new_index)
        self._select.request_repaint()

    def ensure_index_visible(self, index: int):
        """键盘导航：滚动使目标行完整可见。"""
        list_view = self._options_list
        if list_view is None or index < 0:
            return
        item_height = self._select.effective_item_height
        row_top = index * item_height
        row_bottom = row_top + item_height
        new_scroll = list_view.scroll_offset
        if row_top < new_scroll:
            new_scroll = row_top
        elif row_bottom > new_scroll + list_view.height:
            new_scroll = row_bottom - list_view.height
        if new_scroll != list_view.scroll_offset:
            list_view.scroll_offset = new_scroll
            list_view.request_layout()

    def _on_options_scroll(self, event):
        """ListView 滚动（滚轮/滑块）后：请求重布局 → 按最后鼠标位置刷新 hover。"""
        if self._options_list is None:
            return
        self._scroll_offset = float(self._options_list.scroll_offset)
        self.request_layout()
        self._refresh_hover_from_mouse()
        self._select._hide_tooltip()
        self._select.request_repaint()

    def _refresh_hover_from_mouse(self):
        """滚动后鼠标未移动，按最后一次鼠标位置重算 hover 行。"""
        _, idx = self._get_option_at(*self._last_local)
        select = self._select
        if idx != select._hovered_index:
            old = select._hovered_index
            select._hovered_index = idx
            self.refresh_hover(old, idx)

    def _update_option_tooltip(self, index: int):
        """hover 到被截断的选项时提示完整文本（未截断/未命中时隐藏）。"""
        select = self._select
        list_view = self._options_list
        panel = self._dropdown_panel
        option_text = self._option_texts[index] if 0 <= index < len(self._option_texts) else None
        if (
            list_view is None
            or panel is None
            or index < 0
            or index >= len(self._option_values)
            or option_text is None
            or not option_text.is_truncated
        ):
            select._hide_tooltip()
            return
        item_height = select.effective_item_height
        # 锚定到选项行顶部：用 ListView 绝对 y（过滤框下移时 offset_y 不可用）
        _, list_top = list_view.get_absolute_position()
        row_top = list_top + index * item_height - list_view.scroll_offset
        select._show_tooltip(
            self._option_values[index].label,
            self._last_mouse[0],
            row_top,
            TooltipPosition.TOP,
        )

    def _desired_width(self) -> float:
        width = float(self._select.width)
        return width if width > 0 else 160.0

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        """面板尺寸 = 内容高度 + 约束；宽度由 match_anchor_width 的 tight 约束决定。"""
        width = min(self._desired_width(), constraints.max_width)
        height = self._select._get_dropdown_height()
        self.width, self.height = constraints.constrain(width, height)
        if self._dropdown_panel is not None:
            self._dropdown_panel.layout(BoxConstraints.tight(self.width, self.height))
            self._dropdown_panel.set_bounds_internal(0, 0, self.width, self.height)
        return (self.width, self.height)

    def _render_content(self, context: IGraphicsContext):
        # 退场动画帧仍绘制最后一帧内容（pose 由 AnchoredPanel 施加），
        # 因此不再按 ``_dropdown_open`` 提前返回。
        if self._dropdown_panel:
            # 浮层抬升语义：secondary 成组软阴影（表面 8），与 Picker/Menu/Modal 统一
            from ..feedback._shadow import paint_shadow_group

            paint_shadow_group(
                context,
                Rect(0, 0, self.width, self.height),
                float(select_tokens(self._select.size)["panel_border_radius"]),
            )
            self._dropdown_panel.paint(context)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：pose 变换后的面板 + secondary 阴影外扩（AGENTS §18）。"""
        from ..feedback._shadow import shadow_group_bounds

        x, y, w, h = super().paint_bounds()
        sx, sy, sw, sh = shadow_group_bounds(float(self.width), float(self.height))
        left, top = min(x, sx), min(y, sy)
        right, bottom = max(x + w, sx + sw), max(y + h, sy + sh)
        return (left, top, right - left, bottom - top)

    def _on_overlay_outside_press(self, x: float, y: float):
        """点击面板外：请求关闭下拉（受控模式交给 on_open_change）。"""
        self._select._request_open(False)

    def _handle_mouse_move(self, event):
        if not self._select._dropdown_open:
            return
        if not hasattr(event, "mouse") or not event.mouse:
            return

        mx, my = event.mouse.x, event.mouse.y
        lx, ly = event.local_x, event.local_y
        self._last_mouse = (mx, my)
        self._last_local = (lx, ly)
        opt, idx = self._get_option_at(lx, ly)
        select = self._select

        if opt is not None:
            if idx != select._hovered_index:
                old = select._hovered_index
                select._hovered_index = idx
                if opt.group_header:
                    self.set_cursor(CursorType.ARROW)
                elif opt.disabled:
                    self.set_cursor(CursorType.NO)
                else:
                    self.set_cursor(CursorType.HAND)
                self.refresh_hover(old, idx)
                self._update_option_tooltip(idx)
        else:
            if select._hovered_index != -1:
                old = select._hovered_index
                select._hovered_index = -1
                self.set_cursor(CursorType.ARROW)
                self.refresh_hover(old, -1)
            select._hide_tooltip()

            # 过滤框上保留 Input 的 IBEAM 光标，其余面板区域恢复箭头
            filter_input = select._filter_input
            if filter_input is not None:
                fx, fy = self._to_local(filter_input, lx, ly)
                inside_filter = filter_input.contains_point(fx, fy)
            else:
                inside_filter = False
            if not inside_filter:
                self.set_cursor(CursorType.ARROW)

    def _handle_mouse_enter(self, event):
        pass

    def _handle_mouse_leave(self, event):
        select = self._select
        select._hide_tooltip()
        self.set_cursor(CursorType.ARROW)
        if select._hovered_index != -1:
            old = select._hovered_index
            select._hovered_index = -1
            self.refresh_hover(old, -1)

    def _handle_mouse_wheel(self, event):
        """滚轮落在面板非选项区域（过滤框/边缘）时转发给 ListView。"""
        if not self._select._dropdown_open or self._options_list is None:
            return
        if not hasattr(event, "mouse") or not event.mouse:
            return
        if self._options_list.hit_test(event.mouse.x, event.mouse.y):
            self._options_list._handle_mouse_wheel(event)

    def _handle_mouse_down(self, event):
        self._select._hide_tooltip()
        if not hasattr(event, "mouse") or not event.mouse:
            self._select._close_dropdown()
            return

        lx, ly = event.local_x, event.local_y
        panel = self._dropdown_panel
        if panel is not None:
            panel_x, panel_y = self._to_local(panel, lx, ly)
            if panel.contains_point(panel_x, panel_y):
                opt, _ = self._get_option_at(lx, ly)
                if opt is not None and not opt.disabled:
                    self._select._select_option(opt)
                # 面板内的按下由面板消费（过滤框自身的按下已在目标阶段处理）
                event.stop_propagation()
                return
        self._select._close_dropdown()


class Select(ThemeListenerMixin):
    """
    下拉选择组件

    组合式架构：
    Select
    ├── _trigger (Container: 触发区域)
    │   └── Row
    │       ├── Text(选中文本 / placeholder)
    │       └── _RotatingArrow 箭头图标（展开 0→180° 旋转过渡）
    └── _SelectOverlay (通过 z-index 覆盖层渲染下拉面板)
        └── _dropdown_panel (Container: 下拉面板)
            ├── Input (搜索过滤框, show_search=True 时)
            └── SizedBox → ListView (可滚动选项列表 + 常驻滚动条)

    特性：
    - 单选 / 多选（multiple）/ 标签（tags，可键入创建）
    - 多选标签展示（标签带 × 关闭按钮，点击删除该项）、退格删除、max_tag_count、+N 溢出提示
    - allow_clear 清空按钮
    - 支持禁用选项
    - 支持占位文本
    - 下拉面板通过 Z-index overlay 层叠，不受父容器裁剪和滚动影响
    - 点击外部关闭下拉面板
    - 支持搜索过滤
    - 选项超出 max_visible_items 时可滚动查看（常驻滚动条）

    用法：
        Select(options=["苹果", "香蕉", "橘子"],
               on_change=lambda v, opt: print(f"选中: {v}"))
    """

    DEFAULT_MAX_VISIBLE_ITEMS = 6
    GAP = 4

    # ── 声明式属性（reactive_attr）：相等守卫/失效通知由 descriptor 承担 ──
    # font_size / item_height / color 保留手写 property：字体与行高会烘焙进
    # 触发器 / 下拉面板，颜色参与触发器边框，运行期变化必须重建对应子树。
    _font_size_value: Optional[int]
    _item_height_value: Optional[int]
    _color_value: Optional[Color]
    # show_search 保留手写 property：setter 负责创建/移除搜索框
    _show_search: bool
    # empty / show_empty 保留手写 property：setter 负责重建下拉空态
    _empty: Optional[Component]
    _show_empty: bool
    # loading / empty_details：setter 需在面板打开时重建空态 / 加载态
    _loading: bool
    _empty_details: Optional[str]

    @property
    def font_size(self) -> Optional[int]:
        return self._font_size_value

    @font_size.setter
    def font_size(self, value: Optional[int]):
        if self._font_size_value == value:
            return
        self._font_size_value = value
        trigger_text = getattr(self, "_trigger_text", None)
        if trigger_text is not None:
            trigger_text.font_size = self.effective_font_size
        self.request_layout()
        if self._dropdown_open:
            self._rebuild_overlay()

    @property
    def item_height(self) -> Optional[int]:
        return self._item_height_value

    @item_height.setter
    def item_height(self, value: Optional[int]):
        if self._item_height_value == value:
            return
        self._item_height_value = value
        self.request_layout()
        if self._dropdown_open:
            self._rebuild_overlay()

    @property
    def color(self) -> Optional[Color]:
        return self._color_value

    @color.setter
    def color(self, value: Optional[ColorLike]):
        new_color = coerce_color(value)
        if self._color_value == new_color:
            return
        self._color_value = new_color
        if getattr(self, "_trigger", None) is not None:
            self._sync_trigger()
        self.request_repaint()
        if self._dropdown_open:
            self._rebuild_overlay()

    @property
    def show_search(self) -> bool:
        """是否显示搜索过滤框（运行时切换会创建/移除现有搜索框）。"""
        return self._show_search

    @show_search.setter
    def show_search(self, value: bool):
        value = bool(value)
        if self._show_search == value:
            return
        self._show_search = value
        if value:
            self._ensure_filter_input()
        else:
            self._filter_text = ""
            if self._filter_input is not None and self._filter_input.parent is not None:
                # 从下拉面板摘除并卸载；实例保留供再次开启
                parent = self._filter_input.parent
                if hasattr(parent, "remove_child"):
                    parent.remove_child(self._filter_input)
        self.request_layout()
        if self._dropdown_open:
            self._rebuild_overlay()

    def _ensure_filter_input(self) -> None:
        if self._filter_input is not None:
            return
        from .input import Input

        self._filter_input = Input(
            value="",
            placeholder="输入关键字过滤...",
            variant="borderless",
            on_change=self._on_filter_input_change,
        )
        # 过滤框聚焦时仍可 Esc 关闭 / ↑↓ 导航 / Enter 选中（对齐 antd 搜索选择）
        self._filter_input.on(EventType.KEY_DOWN, self._handle_key_down_nav)

    @property
    def empty(self) -> Optional[Component]:
        """下拉无数据时的空态视图（None 使用默认「暂无数据」空态）。"""
        return self._empty

    @empty.setter
    def empty(self, value: Optional[Component]):
        if self._empty is value:
            return
        self._empty = value
        self._empty_state_height = None
        self._dropdown_empty_view = None
        self.request_layout()
        if self._dropdown_open:
            self._rebuild_overlay()

    @property
    def show_empty(self) -> bool:
        """无数据时是否显示空态视图（False 时不渲染空态，面板保留安全高度）。"""
        return self._show_empty

    @show_empty.setter
    def show_empty(self, value: bool):
        value = bool(value)
        if self._show_empty == value:
            return
        self._show_empty = value
        self._empty_state_height = None
        self._dropdown_empty_view = None
        self.request_layout()
        if self._dropdown_open:
            self._rebuild_overlay()

    @property
    def on_change(self) -> Optional[Callable[[Any, Any], None]]:
        """值变化回调（用户选择触发）。

        单选载荷为 ``(value, SelectOption)``；多选 / tags 模式为
        ``(values, 选中 SelectOption 列表)``；清空时为 ``(None 或 [], None 或 [])``。
        """
        return self._on_change

    @on_change.setter
    def on_change(self, value: Optional[Callable[[Any, Any], None]]):
        self._on_change = value

    # 手写 property 依赖的私有字段类型声明（类级注解供 mypy 推断）
    _options: List[SelectOption]
    _options_source: Optional[Sequence[Union[SelectOption, "SelectOptionGroup", dict]]]
    _value: Any
    _selected_label: str
    _placeholder: str
    _size: ComponentSize
    _max_visible_items: int
    _filter_text: str
    _filter_input: Optional["Input"]
    _trigger: Optional[Container]
    _trigger_text: Optional[Text]
    _trigger_arrow: Optional[Icon]
    _trigger_arrow_view: Optional[_RotatingArrow]
    # 校验态双通道（F-SEL-06）：触发器内图标槽位（status 激活时占宽，绘制由 Select 负责）
    _status_slot: Optional[SizedBox]
    _status_gap: Optional[SizedBox]
    _dropdown: Optional[Container]
    _option_tooltip: Optional["Tooltip"]
    _hovered_index: int
    _status: Optional[ValidateStatus]
    _multi_view: Optional[_MultiValueView]
    _mode: SelectMode
    _allow_clear: bool
    _max_tag_count: Optional[int]
    _clear_hovered: bool
    _on_clear: Optional[Callable[[], None]]
    _on_search: Optional[Callable[[str], None]]
    _filter_option: Optional[Callable[[str, "SelectOption"], bool]]
    _option_render: Optional[Callable[["SelectOption", bool], Optional[Component]]]
    _open_setting: Optional[bool]
    _on_open_change: Optional[Callable[[bool], None]]
    _search_timer_id: Optional[int]
    # 下拉空态（F-SEL-01）：当前挂进 ListView 的空态视图 / 空态面板高度缓存
    _dropdown_empty_view: Optional[Component]
    _empty_state_height: Optional[float]

    @property
    def on_search(self) -> Optional[Callable[[str], None]]:
        """远程搜索回调（输入时调用，配合外部更新 options）。"""
        return self._on_search

    @on_search.setter
    def on_search(self, value: Optional[Callable[[str], None]]):
        self._on_search = value

    @property
    def filter_option(self) -> Optional[Callable[[str, "SelectOption"], bool]]:
        """本地过滤谓词 ``fn(query, option) -> bool``（None 使用包含匹配）。"""
        return self._filter_option

    @filter_option.setter
    def filter_option(self, value: Optional[Callable[[str, "SelectOption"], bool]]):
        self._filter_option = value
        if self._dropdown_open:
            self._rebuild_overlay()

    @property
    def option_render(self) -> Optional[Callable[["SelectOption", bool], Optional[Component]]]:
        """自定义选项渲染 ``fn(option, selected) -> Component | None``（AntD optionRender）。"""
        return self._option_render

    @option_render.setter
    def option_render(self, value: Optional[Callable[["SelectOption", bool], Optional[Component]]]):
        self._option_render = value
        if self._dropdown_open:
            self._rebuild_overlay()

    @property
    def open(self) -> bool:
        """下拉开关：None 非受控；True/False 受控（配合 ``on_open_change``）。"""
        if self._open_setting is not None:
            return bool(self._open_setting)
        return self._dropdown_open

    @open.setter
    def open(self, value: Optional[bool]):
        self._open_setting = value
        if value is not None and getattr(self, "_is_mounted", False):
            self._apply_open(bool(value))

    def on_mount(self):
        super().on_mount()
        # 注册可聚焦组件（Tab 焦点链；on_unmount 注销）
        register_focusable(self)
        if self._open_setting is not None:
            self._apply_open(bool(self._open_setting))

    @property
    def on_open_change(self) -> Optional[Callable[[bool], None]]:
        return self._on_open_change

    @on_open_change.setter
    def on_open_change(self, value: Optional[Callable[[bool], None]]):
        self._on_open_change = value

    def _request_open(self, next_open: bool) -> None:
        if self._disabled:
            return
        if self._open_setting is not None:
            if self._on_open_change is not None and next_open != self.open:
                self._on_open_change(next_open)
            return
        self._apply_open(next_open)

    def _apply_open(self, next_open: bool) -> None:
        if next_open:
            if not self._dropdown_open:
                self._open_dropdown()
            else:
                overlay = getattr(self, "_overlay", None)
                if overlay is not None:
                    overlay.open_panel()
        elif self._dropdown_open:
            self._close_dropdown()

    @property
    def size(self) -> ComponentSize:
        return self._size

    @size.setter
    def size(self, value: Union[ComponentSize, str]):
        converted = self.convert_enum(value, ComponentSize)
        if self._size == converted:
            return
        self._size = converted
        # 触发框 Text 的 font_size 是构建时快照，size 变化需重建
        self._rebuild_trigger()

    @property
    def status(self) -> Optional[ValidateStatus]:
        """校验反馈状态（``error`` / ``warning`` 同时改变触发器边框色并绘制校验图标；None / ``""`` 表示未设置）。"""
        return self._status

    @status.setter
    def status(self, value: Optional[Union[ValidateStatus, str]]):
        # 空串按「未设置」处理（表单 / 数据绑定常以空值表示无校验态）
        converted = self.convert_enum(value, ValidateStatus) if value else None
        if self._status == converted:
            return
        self._status = converted
        self._sync_trigger()

    @property
    def mode(self) -> SelectMode:
        """选择模式：single / multiple / tags。"""
        return self._mode

    @mode.setter
    def mode(self, value: Union[SelectMode, str]):
        converted = self.convert_enum(value, SelectMode)
        if self._mode == converted:
            return
        self._mode = converted
        if converted == SelectMode.SINGLE:
            if isinstance(self._value, (list, tuple)):
                self._value = self._value[0] if self._value else None
        else:
            if not isinstance(self._value, (list, tuple)):
                self._value = [] if self._value is None else [self._value]
            else:
                self._value = list(self._value)
        self._resolve_selected_label()
        self._rebuild_trigger()

    @property
    def allow_clear(self) -> bool:
        return self._allow_clear

    @allow_clear.setter
    def allow_clear(self, value: bool):
        value = bool(value)
        if self._allow_clear == value:
            return
        self._allow_clear = value
        self._rebuild_trigger()

    @property
    def max_tag_count(self) -> Optional[int]:
        """多选标签最多展示数量（None = 按宽度自适应，溢出显示 +N）。"""
        return self._max_tag_count

    @max_tag_count.setter
    def max_tag_count(self, value: Optional[int]):
        normalized = None if value is None else max(0, int(value))
        if self._max_tag_count == normalized:
            return
        self._max_tag_count = normalized
        if self._multi_view is not None:
            self._multi_view.request_layout()
        self.request_repaint()

    @property
    def on_clear(self) -> Optional[Callable[[], None]]:
        return self._on_clear

    @on_clear.setter
    def on_clear(self, value: Optional[Callable[[], None]]):
        self._on_clear = value

    def has_value(self) -> bool:
        if self._mode == SelectMode.SINGLE:
            return self._value is not None
        return bool(self._value)

    def selected_labels(self) -> List[str]:
        """当前选中值对应的标签列表（多选/标签模式下用于标签渲染）。"""
        if self._mode == SelectMode.SINGLE:
            return [self._selected_label] if self._selected_label else []
        labels = []
        for value in self._value or []:
            label = str(value)
            for opt in self._options:
                if opt.value == value:
                    label = opt.label
                    break
            labels.append(label)
        return labels

    def _is_value_selected(self, value: Any) -> bool:
        if self._mode == SelectMode.SINGLE:
            return bool(value == self._value)
        return bool(value in (self._value or []))

    @property
    def effective_item_height(self) -> int:
        """最终生效的选项高度（用户值优先于 size 档位默认值）。"""
        if self.item_height is not None:
            return int(self.item_height)
        return select_metrics(self._size)["item_height"]

    @property
    def effective_height(self) -> int:
        """最终生效的触发框高度（用户值优先于 size 档位默认值，对齐 antd controlHeight）。"""
        if self.preferred_height is not None:
            return int(self.preferred_height)
        return select_metrics(self._size)["height"]

    @property
    def effective_font_size(self) -> int:
        """最终生效的字体大小（用户值优先于 size 档位默认值）。"""
        if self.font_size is not None:
            return int(self.font_size)
        return select_metrics(self._size)["font_size"]

    @property
    def value(self) -> Any:
        return self._value

    @value.setter
    def value(self, val: Any):
        if self._mode != SelectMode.SINGLE:
            if isinstance(val, (list, tuple, set)):
                val = list(val)
            elif val is None:
                val = []
            else:
                val = [val]
        if self._value == val:
            return
        self._value = val
        self._resolve_selected_label()
        self._rebuild_trigger()

    def _resolve_selected_label(self):
        """按当前 _value 在 _options 中重查选中项 label（value/options 变化后调用）。"""
        self._selected_label = ""
        if self._mode != SelectMode.SINGLE:
            return
        for opt in self._options:
            if opt.value == self._value:
                self._selected_label = opt.label
                break

    @property
    def disabled(self) -> bool:
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        value = bool(value)
        if self._disabled == value:
            return
        self._disabled = value
        self._rebuild_trigger()

    @property
    def placeholder(self) -> str:
        return self._placeholder

    @placeholder.setter
    def placeholder(self, val: str):
        if self._placeholder == val:
            return
        self._placeholder = val
        self._rebuild_trigger()

    @property
    def dropdown_open(self) -> bool:
        return self._dropdown_open

    @property
    def options(self) -> List[SelectOption]:
        return self._options

    @options.setter
    def options(self, val: Optional[Sequence[Union[SelectOption, "SelectOptionGroup", dict]]]):
        # 输入引用短路：同一列表对象重复赋值不触发重建（列表项深比较不可靠）
        if val is self._options_source:
            return
        self._options_source = val
        self._options = self._normalize_options(val) if val is not None else []
        self._resolve_selected_label()
        self._rebuild_trigger()
        if self._dropdown_open:
            self._rebuild_overlay()

    @property
    def loading(self) -> bool:
        """下拉数据是否加载中（True 时面板显示居中 Spin，不展示陈旧选项）。"""
        return self._loading

    @loading.setter
    def loading(self, value: bool):
        normalized = bool(value)
        if self._loading == normalized:
            return
        self._loading = normalized
        self.request_layout()
        if self._dropdown_open:
            self._rebuild_overlay()

    @property
    def empty_details(self) -> Optional[str]:
        """默认空态的下一步说明（None 使用 ``EMPTY_DETAILS``；自定义 ``empty`` 时忽略）。"""
        return self._empty_details

    @empty_details.setter
    def empty_details(self, value: Optional[str]):
        converted = None if value is None else str(value)
        if self._empty_details == converted:
            return
        self._empty_details = converted
        if self._dropdown_open and not self._options:
            self._rebuild_overlay()

    def __init__(
        self,
        options: Optional[Sequence[Union[SelectOption, SelectOptionGroup, dict]]] = None,
        value: Any = None,
        placeholder: str = "请选择",
        on_change: Optional[Callable[[Any, Any], None]] = None,
        disabled: bool = False,
        color: Optional[ColorLike] = None,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        height: Optional[int] = None,
        show_search: bool = False,
        font_size: Optional[int] = None,
        item_height: Optional[int] = None,
        max_visible_items: int = 6,
        mode: Union[SelectMode, str] = SelectMode.SINGLE,
        allow_clear: bool = False,
        max_tag_count: Optional[int] = None,
        on_clear: Optional[Callable[[], None]] = None,
        on_search: Optional[Callable[[str], None]] = None,
        filter_option: Optional[Callable[[str, "SelectOption"], bool]] = None,
        option_render: Optional[Callable[["SelectOption", bool], Optional[Component]]] = None,
        open: Optional[bool] = None,
        on_open_change: Optional[Callable[[bool], None]] = None,
        status: Optional[Union[ValidateStatus, str]] = None,
        empty: Optional[Component] = None,
        show_empty: bool = True,
        empty_details: Optional[str] = None,
        loading: bool = False,
        **kwargs,
    ):
        """
        Args:
            options: 选项列表，支持 SelectOption / SelectOptionGroup /
                {label, value, disabled} 叶子字典 / {label, options} 分组字典
            value: 当前选中值
            placeholder: 占位提示文本
            on_change: 选中值变化回调，参数为 (value, SelectOption)（仅用户选择触发）
            disabled: 是否禁用
            color: 主色（None 时使用主题 primary）
            size: 组件尺寸（ComponentSize 或字符串 small/default/large），
                决定触发框高度/字号/选项行高的默认值
            height: 触发框高度（None 使用 size 档位默认值，遵循 §17）
            show_search: 是否显示搜索过滤框
            font_size: 字体大小（None 使用 size 档位默认值）
            item_height: 选项行高（None 使用 size 档位默认值）
            max_visible_items: 下拉视口最多显示的选项数（超出部分滚动查看，默认 6）
            mode: 选择模式（single / multiple / tags）
            allow_clear: 是否显示清空按钮（悬停/展开且有值时出现）
            max_tag_count: 多选标签最多展示数量（None = 按宽度自适应，溢出显示 +N）
            on_clear: 清空按钮回调（无参）
            on_search: 远程搜索回调（输入时调用；配合外部更新 options）
            filter_option: 本地过滤谓词 ``fn(query, option) -> bool``
            option_render: 自定义选项渲染 ``fn(option, selected) -> Component``（AntD optionRender）
            open: 受控开关（None 非受控）
            on_open_change: 受控模式下开合请求回调
            status: 校验反馈状态（error / warning 同时改变触发器边框色并绘制校验图标）
            empty: 无选项时的空态视图（None 使用默认「暂无数据 + 下一步」空态）
            show_empty: 无选项时是否显示空态视图（默认 True）
            empty_details: 默认空态的下一步说明（None 使用共享默认文案）
            loading: 下拉数据加载中（显示居中 Spin；不展示陈旧选项）
        """
        super().__init__(**kwargs)

        # 手写 property 依赖字段（super 后、第一次 setter 赋值前初始化）：
        # value/options/placeholder/enabled setter 调用 _rebuild_trigger，依赖以下子组件引用与状态
        self._dropdown_open = False
        self._selected_label = ""
        self._filter_text = ""
        self._filter_input = None
        self._overlay: Optional[_SelectOverlay] = None
        self._trigger = None
        self._option_tooltip = None
        self._trigger_arrow: Optional[Icon] = None
        self._trigger_arrow_view: Optional[_RotatingArrow] = None
        self._status_slot: Optional[SizedBox] = None
        self._status_gap: Optional[SizedBox] = None
        self._trigger_text = None
        self._options = []
        # 各 setter 有相等性/引用守卫（守卫会先读字段）
        self._value = None
        self._placeholder = ""
        self._size = ComponentSize.MEDIUM
        self._max_visible_items = self.DEFAULT_MAX_VISIBLE_ITEMS
        self._options_source = None
        # status setter 有相等性守卫（守卫会先读字段）
        self._status = None

        # 纯内部状态（无 property）
        self._hovered = False
        self._hovered_index = -1
        self._on_change = on_change
        self._on_clear = on_clear
        self._on_search = on_search
        self._filter_option = filter_option
        self._option_render = option_render
        self._open_setting = None
        self._on_open_change = on_open_change
        self._search_timer_id = None
        self._show_search = False
        self._empty = None
        self._show_empty = True
        self._empty_details: Optional[str] = None
        self._loading = False
        self._dropdown_empty_view = None
        self._empty_state_height = None
        self._multi_view = None
        self._mode = SelectMode.SINGLE
        self._allow_clear = False
        self._max_tag_count = None
        self._clear_hovered = False
        # 手写 property 的存储字段必须先于首次赋值初始化（setter 相等守卫会读取）
        self._font_size_value = None
        self._item_height_value = None
        self._color_value = None

        # property 参数走 setter（font_size/placeholder 需在 options/value 之前，_rebuild_trigger 依赖）
        # preferred_height 同样必须先于 options/value：build_trigger(height=effective_height) 会把高度烘进
        # 触发框，赋值晚于它时只有 Select 自身变高、触发框仍停在 size 档位默认高度（顶部对齐、悬停重建才回正）
        self.preferred_height = height
        self.font_size = font_size
        self.placeholder = placeholder
        self.disabled = disabled
        self.options = options  # type: ignore[assignment]
        self.mode = self.convert_enum(mode, SelectMode)
        self.value = value
        self.allow_clear = allow_clear
        self.max_tag_count = max_tag_count
        self.color = color  # type: ignore[assignment]
        self.size = self.convert_enum(size, ComponentSize)
        self.item_height = item_height
        self.max_visible_items = max_visible_items
        self.show_search = show_search
        self.empty = empty
        self.show_empty = show_empty
        self.empty_details = empty_details
        self.loading = loading
        self.open = cast(Any, open)
        # 空串按「未设置」处理（表单 / 数据绑定常以空值表示无校验态）
        self.status = self.convert_enum(status, ValidateStatus) if status else None

        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.on(EventType.KEY_DOWN, self._handle_key_down)
        self.on(EventType.KEY_DOWN, self._handle_key_down_nav, capture=True)
        self.on(EventType.KEY_DOWN, self._handle_multi_backspace_capture, capture=True)
        self.on(EventType.FOCUS_OUT, lambda e: self._on_blur_internal())
        # 焦点变化：同步触发器边框 + 重绘焦点环（绘制期属性，不触发布局）
        self.on(EventType.FOCUS_IN, self._handle_focus_changed)
        self.on(EventType.FOCUS_OUT, self._handle_focus_changed)

    @staticmethod
    def _normalize_options(
        options: Sequence[Union[SelectOption, "SelectOptionGroup", dict]],
    ) -> List[SelectOption]:
        result: List[SelectOption] = []

        def _append(entry, group_label: Optional[str]) -> None:
            if isinstance(entry, SelectOption):
                entry._group_label = group_label
                result.append(entry)
            elif isinstance(entry, SelectOptionGroup):
                _append_group(entry.label, entry.options)
            elif isinstance(entry, dict):
                if "options" in entry:
                    unknown = set(entry) - {"label", "options"}
                    if unknown:
                        raise ValueError(f"Select 分组字典不支持键: {sorted(unknown)}")
                    if "label" not in entry:
                        raise ValueError("Select 分组字典必须包含 'label'")
                    _append_group(entry["label"], entry.get("options") or [])
                    return
                unknown = set(entry) - {"label", "value", "disabled"}
                if unknown:
                    raise ValueError(f"Select options 字典不支持键: {sorted(unknown)}")
                if "label" not in entry:
                    raise ValueError("Select options 字典必须包含 'label'")
                option = SelectOption(
                    entry["label"],
                    entry.get("value"),
                    bool(entry.get("disabled", False)),
                )
                option._group_label = group_label
                result.append(option)
            else:
                raise TypeError(
                    "Select options 只接受 SelectOption / SelectOptionGroup / "
                    "{label, value, disabled} 或 {label, options} 字典，"
                    f"收到 {type(entry).__name__}"
                )

        def _append_group(label, entries) -> None:
            if not isinstance(entries, (list, tuple)):
                raise TypeError(f"Select 分组 {label!r} 的 options 必须是列表")
            group_label = str(label)
            for entry in entries:
                if isinstance(entry, SelectOptionGroup) or (
                    isinstance(entry, dict) and "options" in entry
                ):
                    raise ValueError("Select 不支持嵌套分组（仅一层分组）")
                _append(entry, group_label)

        for opt in options:
            _append(opt, None)
        return _insert_group_headers(result)

    @property
    def effective_color(self) -> Color:
        """最终生效的主色（用户值优先于主题 primary）。"""
        return resolve_color(self.color, default_token="primary")

    @property
    def max_visible_items(self) -> int:
        return self._max_visible_items

    @max_visible_items.setter
    def max_visible_items(self, value: int):
        converted = max(1, int(value))
        if self._max_visible_items == converted:
            return
        self._max_visible_items = converted
        self.request_layout()
        if self._dropdown_open:
            self._rebuild_overlay()

    def _get_visible_options(self) -> List[SelectOption]:
        if self._show_search and self._filter_text:
            query = self._filter_text
            if self._filter_option is not None:
                return _insert_group_headers(
                    [
                        opt
                        for opt in self._options
                        if not opt.group_header and self._filter_option(query, opt)
                    ]
                )
            if self._on_search is not None:
                # 远程搜索：options 由外部更新，不在本地二次过滤
                return [opt for opt in self._options if not opt.group_header]
            ft = query.lower()
            return _insert_group_headers(
                [
                    opt
                    for opt in self._options
                    if not opt.group_header and ft in opt.label.lower()
                ]
            )
        return self._options

    def _get_filter_height(self) -> float:
        if not self._show_search:
            return 0.0
        if self._filter_input:
            _, pref_h = self._filter_input.get_preferred_size()
            return float(pref_h)
        return float(self.effective_item_height)

    def _get_empty_view(self) -> Optional[Component]:
        """当前空态视图：``show_empty=False`` 返回 None；未自定义时用默认空态。"""
        if not self._show_empty:
            return None
        if self._empty is not None:
            return self._empty
        if self._empty_details is None:
            return create_empty_view()
        return create_empty_view(details=self._empty_details)

    def _measure_empty_height(self, empty_view: Optional[Component]) -> float:
        """空态高度：空态视图自然高度 + 上下 ``empty_padding``（令牌推导，≥ 选项行高）。"""
        view = empty_view if empty_view is not None else create_empty_view()
        _, pref_h = view.get_preferred_size()
        padding = float(select_metrics(self._size)["empty_padding"])
        return max(float(self.effective_item_height), float(pref_h) + 2.0 * padding)

    def _get_empty_state_height(self) -> float:
        """下拉空态高度（优先用最近一次重建的缓存，避免布局期反复测量）。"""
        height = self._empty_state_height
        if height is None:
            height = self._measure_empty_height(self._dropdown_empty_view)
            self._empty_state_height = height
        return height

    def _get_dropdown_height(self) -> float:
        filter_h = self._get_filter_height()
        # antd `.ant-select-dropdown { padding: paddingXXS }`：上下各 4px
        panel_pad = 2.0 * float(select_metrics(self._size)["panel_padding"])
        if self.loading:
            # 加载态优先于空态 / 无匹配：面板保持稳定高度，避免 spinner 跳动
            return panel_pad + filter_h + self._get_empty_state_height()
        visible_options = self._get_visible_options()
        if not visible_options:
            if self._show_search and self._filter_text:
                # 搜索有词但无匹配：保留「无匹配结果」单行（不显示空态）
                return panel_pad + filter_h + float(self.effective_item_height)
            # 无任何选项：空态面板必须有非 0 高度（F-SEL-01：此前为 0 高）
            return panel_pad + filter_h + self._get_empty_state_height()
        visible = min(len(visible_options), self.max_visible_items)
        return panel_pad + filter_h + visible * self.effective_item_height

    def _ensure_overlay(self) -> "_SelectOverlay":
        overlay = self._overlay
        if overlay is None:
            overlay = _SelectOverlay(self)
            self._overlay = overlay
        return overlay

    def _rebuild_overlay(self):
        self._ensure_overlay()._rebuild()

    def _ensure_tooltip(self) -> "Tooltip":
        """懒创建完整文本提示（手动模式，作为子组件挂载以随 Select 生命周期清理）。"""
        if self._option_tooltip is None:
            from ..feedback.tooltip import Tooltip

            self._option_tooltip = Tooltip(title="", placement=TooltipPosition.TOP)
            self.add_child(self._option_tooltip)
        return self._option_tooltip

    def _show_tooltip(self, text: str, x: float, y: float, position: TooltipPosition):
        """显示完整文本提示（长文本被截断时使用）。"""
        tooltip = self._ensure_tooltip()
        tooltip.title = text
        tooltip.placement = position
        tooltip.show(x, y)
        self.request_repaint()

    def _hide_tooltip(self):
        if self._option_tooltip is not None:
            self._option_tooltip.hide()
            self.request_repaint()

    def _trigger_colors(self):
        """触发器 (背景色, 边框色)：禁用 / 校验状态 / 焦点·悬停·展开 / 常规。

        校验态优先于 disabled：``disabled`` 只禁交互、不覆盖语义色（AGENTS §6 /
        审计 F-SEL-06），禁用背景仍走禁用色以保留「不可交互」的可辨识性。
        """
        t = theme_manager.current_theme
        tokens = select_tokens(self.size)
        disabled_bg = tokens["disabled_bg"]
        if self._status == ValidateStatus.ERROR:
            return (tokens["selector_bg"] if self.enabled else disabled_bg), t.error
        if self._status == ValidateStatus.WARNING:
            return (tokens["selector_bg"] if self.enabled else disabled_bg), t.warning
        if not self.enabled:
            return disabled_bg, tokens["disabled_border"]
        # antd Select：hover = colorPrimaryHover，focus / 展开 = colorPrimary
        # （focus-visible 焦点环本身由 render 绘制外扩光晕，不覆盖此边框语义）
        if self._is_focused() or self._dropdown_open:
            border = self.effective_color if self.color is not None else tokens["selector_border_active"]
        elif self._hovered:
            border = self.effective_color if self.color is not None else tokens["selector_border_hover"]
        else:
            border = tokens["selector_border"]
        return tokens["selector_bg"], border

    def _rebuild_trigger(self):
        tokens = select_tokens(self.size)
        old_trigger = self._trigger
        self._trigger_arrow = Down(size=int(tokens["arrow_size"]), color=tokens["arrow"])
        # 箭头以旋转过渡表达展开态（审计 §2.2）；重建时按当前开合状态就位（不重播动画）
        self._trigger_arrow_view = _RotatingArrow(self._trigger_arrow, open=self._dropdown_open)

        if self._mode == SelectMode.SINGLE:
            display_text = self._selected_label or self._placeholder
            # antd 语义：禁用时 colorTextDisabled；启用占位符时 colorTextPlaceholder
            text_color = None
            if not self.enabled:
                text_color = tokens["disabled_text"]
            elif not self._selected_label:
                text_color = tokens["placeholder"]
            single_text = Text(
                text=display_text,
                font_size=self.effective_font_size,
                selectable=False,
                ellipsis=True,
                color=text_color,
            )
            self._trigger_text = single_text
            self._multi_view = None
            content: Component = single_text
        else:
            self._trigger_text = None
            self._multi_view = _MultiValueView(self)
            content = self._multi_view

        end_children: List[Component] = []
        trigger_metrics = select_metrics(self.size)
        # 校验态图标槽位（F-SEL-06）：紧贴内容右侧、位于 clear/箭头之前；未激活时宽度 0，
        # 保持既有触发器布局不变；图标本身由 Select 在 render 期绘制（不新增外部尺寸）。
        self._status_slot = SizedBox(width=0)
        self._status_gap = SizedBox(width=0)
        self._sync_status_slots(trigger_metrics)
        end_children.append(self._status_slot)
        end_children.append(self._status_gap)
        if self._allow_clear:
            # 预留 clear 图标槽位（绘制与命中在 Select 层，触发器结构保持稳定）
            end_children.append(SizedBox(width=trigger_metrics["clear_slot"]))
        end_children.append(SizedBox(width=trigger_metrics["icon_gap"] if self._allow_clear else 10))
        end_children.append(self._trigger_arrow_view)

        trigger_bg, trigger_border = self._trigger_colors()
        self._trigger = build_trigger(
            content,
            end_children,
            height=self.effective_height,
            padding_x=trigger_metrics["padding_x"],
            bg_color=trigger_bg,
            border_color=trigger_border,
            border_radius=int(tokens["border_radius"]),
        )
        if old_trigger is not None and old_trigger in self._children:
            # 运行期重建：旧 trigger 走卸载，新 trigger 立即挂载
            self.replace_child(old_trigger, self._trigger)
        else:
            self.add_child(self._trigger)
        self.request_layout()

        if self._dropdown_open:
            self._rebuild_overlay()

    def _sync_trigger(self):
        """原地同步触发器文本与颜色（悬停/主题切换不重建整棵子树）。"""
        if self._trigger is None:
            return
        tokens = select_tokens(self.size)
        if self._trigger_text is not None:
            self._trigger_text.text = self._selected_label or self._placeholder
            self._trigger_text.font_size = self.effective_font_size
            if not self.enabled:
                self._trigger_text.color = tokens["disabled_text"]
            elif not self._selected_label:
                self._trigger_text.color = tokens["placeholder"]
            else:
                self._trigger_text.color = None
        if self._multi_view is not None:
            self._multi_view.request_layout()
        if self._trigger_arrow is not None:
            self._trigger_arrow.color = tokens["arrow"]
        self._trigger.preferred_height = self.effective_height
        self._trigger.bg_color, self._trigger.border_color = self._trigger_colors()
        self._sync_status_slots()
        self.request_layout()

    def _sync_status_slots(self, metrics: Optional[Dict[str, int]] = None) -> None:
        """同步校验图标槽位宽度（error / warning 激活时占宽，其余状态为 0）。

        槽位只占用触发器内部既有空间（Expanded 内容区让位），Select / 触发器
        外部布局尺寸不变；图标绘制由 :meth:`_draw_validation_icon` 负责。
        """
        if metrics is None:
            metrics = select_metrics(self.size)
        active = validation_color(self._status) is not None
        if self._status_slot is not None:
            self._status_slot.preferred_width = float(metrics["clear_icon_size"]) if active else 0.0
        if self._status_gap is not None:
            self._status_gap.preferred_width = float(metrics["icon_gap"]) if active else 0.0

    def _status_icon_rect(self) -> Optional[Tuple[float, float, float]]:
        """校验图标局部矩形 (x, y, size)；无校验态时返回 None。

        x 以触发器内布局好的图标槽位为准（§18：坐标在 layout 阶段完成）；
        未布局时回退到与尾槽位一致的几何公式。
        """
        if validation_color(self._status) is None:
            return None
        metrics = select_metrics(self.size)
        size = float(metrics["clear_icon_size"])
        x: Optional[float] = None
        if self._status_slot is not None and float(self._status_slot.width) > 0.0:
            trigger_x = float(self._trigger.offset_x) if self._trigger is not None else 0.0
            x = trigger_x + float(self._status_slot.offset_x)
        if x is None:
            # 12 = 箭头图标尺寸（与 _clear_icon_rect 的固定几何一致）
            x = self.width - float(metrics["padding_x"]) - 12.0 - float(metrics["icon_gap"]) - size
        y = (self.effective_height - size) / 2.0
        return (x, y, size)

    def _draw_validation_icon(self, context: IGraphicsContext) -> None:
        """绘制校验态图标（颜色 + 形状双通道，审计 F-SEL-06）。

        展开 / 收起只改变箭头旋转与焦点态，不影响校验图标与边框语义色。
        """
        color = validation_color(self._status)
        rect = self._status_icon_rect()
        if color is None or rect is None:
            return
        x, y, size = rect
        paint_validation_badge(
            context,
            x,
            y,
            size,
            color,
            warning=self._status == ValidateStatus.WARNING,
        )

    # ==================== 焦点（FocusManager / focus-visible） ====================

    def _is_focused(self) -> bool:
        """当前是否持有键盘焦点（焦点状态以 FocusManager 为唯一来源）。"""
        root = self.get_root_window()
        focus_manager = getattr(root, "focus_manager", None) if root is not None else None
        return bool(focus_manager is not None and focus_manager.has_focus(self))

    def _handle_focus_changed(self, event) -> None:
        """焦点变化：同步触发器边框色并请求重绘（绘制期属性，不触发布局）。"""
        self._sync_trigger_focus_border()
        self.request_repaint()

    def _sync_trigger_focus_border(self) -> None:
        """只同步触发器边框色（focus-visible 的 1px 主色边框），不触发重排。"""
        if self._trigger is None:
            return
        _, border = self._trigger_colors()
        self._trigger.border_color = border

    def _focus_ring_color(self) -> Color:
        """焦点环颜色：校验态用语义色，常规态用组件主色 token（默认 primary）。"""
        t = theme_manager.current_theme
        if self._status == ValidateStatus.ERROR:
            return t.error
        if self._status == ValidateStatus.WARNING:
            return t.warning
        if self.color is not None:
            return self.effective_color
        return cast(Color, select_tokens(self.size)["selector_border_active"])

    def _on_filter_input_change(self, text: str):
        self._filter_text = text
        self._hovered_index = -1
        if self._on_search is not None:
            self._schedule_search(text)
        if self._dropdown_open:
            self._ensure_overlay()._scroll_offset = 0.0
            self._rebuild_overlay()
            if self._show_search and self._filter_input:
                self._filter_input.set_focus(True)

    def _schedule_search(self, text: str) -> None:
        """远程搜索防抖（250ms；无 timer_manager 时立即调用）。"""
        root = self.get_root_window()
        timer_manager = getattr(root, "timer_manager", None) if root is not None else None
        if self._search_timer_id is not None and timer_manager is not None:
            timer_manager.kill_timer(self._search_timer_id)
            self._search_timer_id = None
        callback = self._on_search
        if callback is None:
            return
        if timer_manager is None:
            callback(text)
            return
        self._search_timer_id = timer_manager.set_timer(lambda: self._emit_search(text), 250)

    def _emit_search(self, text: str) -> None:
        self._search_timer_id = None
        if self._on_search is not None and self._filter_text == text:
            self._on_search(text)

    def _cancel_search_timer(self) -> None:
        if self._search_timer_id is None:
            return
        root = self.get_root_window()
        timer_manager = getattr(root, "timer_manager", None) if root is not None else None
        if timer_manager is not None:
            timer_manager.kill_timer(self._search_timer_id)
        self._search_timer_id = None

    def _handle_mouse_enter(self, event):
        # 必须在 _sync_trigger() 前读取（新文本布局前 is_truncated 未就绪）
        was_truncated = bool(self._trigger_text and self._trigger_text.is_truncated)
        if self.enabled:
            self._hovered = True
            self.set_cursor(CursorType.HAND)
        else:
            self.set_cursor(CursorType.NO)
        self._sync_trigger()
        if was_truncated:
            abs_x, abs_y = self.get_absolute_position()
            display_text = self._selected_label or self._placeholder
            self._show_tooltip(
                display_text,
                abs_x + self.width / 2,
                abs_y + self.effective_height,
                TooltipPosition.BOTTOM,
            )

    def _handle_mouse_leave(self, event):
        self._hide_tooltip()
        self._hovered = False
        self._clear_hovered = False
        if self._multi_view is not None:
            self._multi_view.set_close_hover(-1)
        self.set_cursor(CursorType.ARROW)
        self._sync_trigger()
        self.request_repaint()

    # ==================== allowClear ====================

    def _clear_icon_visible(self) -> bool:
        return self._allow_clear and self.has_value() and (self._hovered or self._dropdown_open or self._clear_hovered)

    def _clear_icon_rect(self) -> Tuple[float, float, float]:
        """clear 图标局部矩形 (x, y, size)；槽位在箭头左侧。"""
        metrics = select_metrics(self.size)
        padding = metrics["padding_x"]
        size = metrics["clear_icon_size"]
        slot = metrics["clear_slot"]
        # 12 = 箭头图标尺寸（无 select metrics key），不用图标间距 icon_gap 顶替
        slot_left = self.width - padding - 12 - metrics["icon_gap"] - slot
        x = slot_left + (slot - size) / 2
        y = (self.effective_height - size) / 2
        return (x, y, float(size))

    def _clear_hit_rect(self) -> Tuple[float, float, float, float]:
        """clear 图标命中矩形：视觉 14 以中心外扩到 24×24（GUIDE_design §3.3）。"""
        x, y, size = self._clear_icon_rect()
        return expand_hit_rect(x, y, size, size)

    def _hit_clear_icon(self, lx: float, ly: float) -> bool:
        if not self._clear_icon_visible():
            return False
        return contains_hit(self._clear_hit_rect(), lx, ly)

    def _hit_chip_close(self, lx: float, ly: float) -> int:
        """命中多选标签关闭按钮（Select 局部坐标 → 标签局部坐标）。"""
        mv = self._multi_view
        if mv is None or not self.enabled:
            return -1
        x, y = lx, ly
        node: Optional[Component] = mv
        while node is not None and node is not self:
            x -= node.offset_x
            y -= node.offset_y
            node = node.parent
        return mv.hit_close(x, y)

    def _remove_value_at(self, index: int) -> None:
        """删除指定位置的选中值（点击标签关闭按钮 / 退格删最后一个）。"""
        values = list(self._value or [])
        if not 0 <= index < len(values):
            return
        values.pop(index)
        self._value = values
        self._rebuild_trigger()
        if self._on_change:
            selected = [option for option in self._options if option.value in values]
            self._on_change(list(values), selected)
        self._sync_trigger()

    def _clear_value(self) -> None:
        if not self.has_value():
            return
        self._value = None if self._mode == SelectMode.SINGLE else []
        self._selected_label = ""
        self._rebuild_trigger()
        if self._on_change:
            option: Any = None if self._mode == SelectMode.SINGLE else []
            self._on_change(self._value, option)
        if self._on_clear:
            self._on_clear()
        self.request_repaint()

    def _draw_clear_icon(self, context: IGraphicsContext) -> None:
        if not self._clear_icon_visible():
            return
        x, y, size = self._clear_icon_rect()
        tokens = select_tokens(self.size)
        if self._clear_hovered:
            context.draw_rectangle(
                Rect(x - 2, y - 2, size + 4, size + 4),
                fill_color=tokens["icon_hover_bg"],
                radius=int(size // 2 + 2),
            )
        icon_color = tokens["clear_icon"]
        cx, cy = x + size / 2, y + size / 2
        half = size / 2 - 3
        context.draw_line(cx - half, cy - half, cx + half, cy + half, icon_color, 1.5)
        context.draw_line(cx + half, cy - half, cx - half, cy + half, icon_color, 1.5)

    def _handle_mouse_move(self, event):
        if not hasattr(event, "mouse") or not event.mouse:
            return
        if self._multi_view is not None:
            self._multi_view.set_close_hover(self._hit_chip_close(event.local_x, event.local_y))
        hovered = self._hit_clear_icon(event.local_x, event.local_y)
        if hovered != self._clear_hovered:
            self._clear_hovered = hovered
            self.request_repaint()

    def _handle_mouse_down(self, event):
        if not self.enabled:
            return
        if not hasattr(event, "mouse") or not event.mouse:
            return

        # 点击触发器请求键盘焦点（antd 点击即聚焦；焦点环 / 键盘导航的前提）
        self.request_focus()

        local_y = event.local_y

        close_index = self._hit_chip_close(event.local_x, local_y)
        if close_index >= 0:
            self._remove_value_at(close_index)
            event.stop_propagation()
            return

        if self._hit_clear_icon(event.local_x, local_y):
            self._clear_value()
            event.stop_propagation()
            return

        if 0 <= local_y < self.effective_height:
            self._request_open(not self.open)

    def _handle_key_down(self, event):
        if not self.enabled:
            return
        key_data = getattr(event, "key", None)
        if not key_data:
            return
        key = key_data.key_name
        if key in ("ArrowDown", "Down"):
            if not self.open:
                self._request_open(True)

    def _handle_key_down_nav(self, event):
        if not self._dropdown_open or not self.enabled:
            return
        key_data = getattr(event, "key", None)
        if not key_data:
            return
        key = key_data.key_name
        if key in ("Escape", "Esc"):
            self._request_open(False)
            event.stop_propagation()
        elif key in ("ArrowDown", "Down"):
            self._move_hover(1)
            event.stop_propagation()
        elif key in ("ArrowUp", "Up"):
            self._move_hover(-1)
            event.stop_propagation()
        elif key in ("Enter", "Return"):
            visible_options = self._get_visible_options()
            if 0 <= self._hovered_index < len(visible_options):
                opt = visible_options[self._hovered_index]
                if not opt.disabled and not opt.group_header:
                    self._select_option(opt)
            elif self._mode == SelectMode.TAGS and self._filter_text.strip():
                # tags：无高亮项时把键入文本创建为标签
                self._create_tag(self._filter_text)
            event.stop_propagation()

    def _move_hover(self, direction: int) -> None:
        """键盘导航：跳过分组标题与禁用项。"""
        visible = self._get_visible_options()
        candidates = [i for i, opt in enumerate(visible) if not opt.disabled and not opt.group_header]
        if not candidates:
            return
        old = self._hovered_index
        if direction > 0:
            next_index = next((i for i in candidates if i > old), candidates[0])
        else:
            next_index = next((i for i in reversed(candidates) if i < old), candidates[-1])
        if next_index != old:
            self._hovered_index = next_index
            self._refresh_dropdown_hover(old, next_index)

    def _refresh_dropdown_hover(self, old_index: int, new_index: int):
        """原地刷新下拉 hover 高亮并确保目标行可见（避免整体重建丢失滚动）。"""
        overlay = self._overlay
        if overlay is None:
            return
        overlay.refresh_hover(old_index, new_index)
        if new_index >= 0:
            overlay.ensure_index_visible(new_index)
        self.request_repaint()

    def _select_option(self, opt: SelectOption):
        if opt.group_header or opt.disabled:
            return
        if self._mode != SelectMode.SINGLE:
            values = list(self._value or [])
            if opt.value in values:
                values.remove(opt.value)
            else:
                values.append(opt.value)
            self._value = values
            self._selected_label = ""
            if self._show_search and self._filter_input is not None:
                self._filter_text = ""
                self._filter_input.value = ""
                self._filter_input.cursor_pos = 0
            self._rebuild_trigger()
            if self._on_change:
                selected = [option for option in self._options if option.value in values]
                self._on_change(list(values), selected)
            self._sync_trigger()
            return
        self._value = opt.value
        self._selected_label = opt.label
        self._request_open(False)
        if self._on_change:
            self._on_change(opt.value, opt)
        self._sync_trigger()

    def _remove_last_tag(self) -> None:
        values = list(self._value or [])
        if not values:
            return
        self._remove_value_at(len(values) - 1)

    def _create_tag(self, text: str) -> None:
        """tags 模式：把键入文本创建为标签（已存在则切换选中）。"""
        text = text.strip()
        if not text:
            return
        for option in self._options:
            if str(option.value) == text:
                if not self._is_value_selected(option.value):
                    self._select_option(option)
                return
        option = SelectOption(text, text)
        self._options.append(option)
        self._select_option(option)

    def _handle_multi_backspace_capture(self, event):
        """捕获阶段：多选退格删最后一个标签（过滤框有文本时留给输入框删字符）。

        捕获阶段先于目标（过滤框 / Input）执行，读到的是按键前的过滤文本。
        """
        if self._mode == SelectMode.SINGLE or not self._value:
            return
        key_data = getattr(event, "key", None)
        if not key_data or key_data.key_name != "Backspace":
            return
        if self._show_search and self._filter_text:
            return
        self._remove_last_tag()
        event.stop_propagation()

    def _open_dropdown(self):
        self._dropdown_open = True
        self._hovered_index = -1
        self._filter_text = ""
        overlay = self._ensure_overlay()
        # 每次打开从顶部开始（不自动定位到选中项）
        overlay._scroll_offset = 0.0

        root = self.get_root_window()
        if self._show_search and self._filter_input:
            # 必须在重建前恢复可见：Flex 布局会跳过不可见子组件，
            # 否则选项列表占据过滤框位置（二次打开时布局错位）
            self._filter_input.value = ""
            self._filter_input.cursor_pos = 0
            self._filter_input.selection_start = -1
            self._filter_input.selection_end = -1
            self._filter_input._visible = True
            if root is not None:
                if self._filter_input not in root.focus_manager._focusable_components:
                    root.focus_manager.register(self._filter_input)

        self._sync_trigger()
        self._rebuild_overlay()
        if self._trigger_arrow_view is not None:
            self._trigger_arrow_view.set_open(True)

        overlay.open_panel()

        if root is not None:
            # show_search：打开即可输入过滤（antd 行为）；否则焦点留在 Select 以支持键盘导航
            if self._show_search and self._filter_input:
                root.focus_manager.request_focus(self._filter_input)
            else:
                root.focus_manager.request_focus(self)

    def _close_dropdown(self):
        if not self._dropdown_open:
            return
        self._cancel_search_timer()
        self._dropdown_open = False
        self._hovered_index = -1
        self._filter_text = ""
        self._hide_tooltip()

        overlay = getattr(self, "_overlay", None)
        if overlay is not None:
            # 先播退场（settled 后宿主 release）；箭头同步反向旋转
            overlay.close()

        if self._filter_input:
            self._filter_input.set_focus(False)
            self._filter_input._visible = False

        self._sync_trigger()
        if self._trigger_arrow_view is not None:
            self._trigger_arrow_view.set_open(False)

    def _on_theme_changed(self, theme_name: str):
        """主题切换：重建触发器（B3-7 圆角/padding 槽位）并在打开态重建面板（B3-2）。

        触发器与下拉面板都在构造期把主题色 / 圆角写进 Container；只同步文本与颜色
        不足以更新圆角和槽位。``_rebuild_trigger`` 内部判断 ``_dropdown_open`` 时
        会调用 ``_rebuild_overlay``，因此面板表面随之刷新。
        """
        self._rebuild_trigger()

    def on_unmount(self):
        """卸载时销毁下拉浮层（stack-only 浮层作为隐藏窗口子组件保留，必须显式移除）。"""
        unregister_focusable(self)
        self._cancel_search_timer()
        overlay = getattr(self, "_overlay", None)
        if overlay is not None:
            overlay.dispose_panel()
            self._overlay = None
        self._dropdown_open = False
        super().on_unmount()

    def get_preferred_size(self) -> Tuple[float, float]:
        return (160, self.effective_height)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        pref_w, pref_h = self.get_preferred_size()
        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))

        if self._trigger:
            trigger_constraints = BoxConstraints.tight(self.width, self.effective_height)
            self._trigger.layout(trigger_constraints)
            self._trigger.set_bounds_internal(0, 0, self.width, self.effective_height)

        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        # focus-visible：统一焦点环（2px 10% 扩散外环，绘制期属性、不触发布局）。
        # 先画环、后画触发器：不透明触发器表面盖住环的内部淡染，只保留外扩 2px
        # 光晕（与 Input activeShadow 观感一致）；1px 主色边框由 _trigger_colors
        # 输出，避免环形描边覆盖 hover / 自定义主色的边框语义。
        if self.enabled and (self._is_focused() or self._dropdown_open):
            paint_focus_ring(
                context,
                Rect(0, 0, self.width, self.effective_height),
                int(select_tokens(self.size)["border_radius"]),
                color=self._focus_ring_color(),
            )
        if self._trigger:
            # _trigger 已通过 set_bounds_internal(0,0,...) 定位
            self._trigger.paint(context)
        self._draw_clear_icon(context)
        self._draw_validation_icon(context)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环在布局矩形外绘制，保守外扩（视觉外扩不扩大命中，AGENTS §18）。"""
        return focus_ring_bounds(self.width, self.height)

    def find_component_at(self, x: float, y: float):
        if not self.visible or not self.contains_point(x, y):
            return None
        return self

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        abs_x, abs_y = self.get_absolute_position()
        return abs_x <= window_mouse_x < abs_x + self.width and abs_y <= window_mouse_y < abs_y + self.effective_height

    def _on_blur_internal(self):
        """失去焦点时的内部状态处理（用户 on_blur 回调由基类事件注册分发）"""
        if self._dropdown_open:
            root = self.get_root_window()
            if root:
                focused = root.focus_manager.get_focused_component()
                if focused is self._filter_input:
                    return
            self._request_open(False)
            self.request_repaint()


def _insert_group_headers(options: List[SelectOption]) -> List[SelectOption]:
    """在组切换处插入不可选的分组标题行（group_header=True）。

    传入选项为过滤后的叶子项时同样适用：空组不会产生标题。
    """
    result: List[SelectOption] = []
    last_group: Optional[str] = None
    for option in options:
        group = option._group_label
        if group != last_group:
            if group is not None:
                header = SelectOption(str(group), value=None, disabled=True)
                header.value = _GROUP_HEADER_VALUE
                header.group_header = True
                result.append(header)
            last_group = group
        result.append(option)
    return result
