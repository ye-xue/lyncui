#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tiny GUI 综合演示 · 能力全景。

这个文件是框架的"门面"：把项目的主要功能点整理成 9 个能力域，
在同一个窗口里用真实组件逐页演示，方便第一次接触项目的人快速了解
Tiny GUI 大概支持什么。

    ┌──────────────────────────────────────────────────────────┐
    │ [Tiny GUI] 能力全景 · 交互式综合演示  ☾ [日志] ─ □ ×     │ ← 自绘标题栏
    ├──────────────┬───────────────────────────────────────────┤
    │ 功能总览     │                                           │
    │ 布局系统     │   右侧：当前能力域的交互演示页            │
    │ 展示组件     │   （首页是 9 大能力域卡片组成的能力地图） │
    │ …            │                                           │
    ├──────────────┴───────────────────────────────────────────┤
    │                       主窗口（无边框）                    │
    │      ┌──────────────────────────────┐  ← 运行日志浮层卡片  │
    │      │ 运行日志   清空 ×            │    （标题栏下方）   │
    │      │ Console 实时日志              │                   │
    └──────┴──────────────────────────────┴───────────────────┘

界面要点：
- 主窗口 ``Window(title_bar=False, frame=True, corner_radius=0)``：系统标题栏
  不绘制，外框为直角，标题栏完全由组件自绘；``DragArea`` 负责拖动 / 双击最大化，按钮照常点击。
- 标题栏「日志」按钮切换日志浮层面板的显示与隐藏；面板由主窗口的
  ``AnchoredPanel`` 锚定在标题栏下方（``popover`` 层，非模态），不创建第二个顶层窗口；
  可按住头部握把拖动，隐藏期间日志仍持续收集。
  日志按消息类型使用 ``ConsoleType`` 语义色：primary（主题 / 路由 / 启动等框架事件）、
  info（普通操作记录）、success（成功结果）、warning（边界 / 取消 / 重置）、
  danger（危险操作的确认）；语义色随亮 / 暗主题实时解析，非级别流水保持默认前景色。
- 标题栏主题按钮在亮色 / 暗色之间实时切换；自绘表面通过读取主题令牌跟随变化。
- 标题栏最大化 / 还原按钮随窗口状态在内置的方框 / 叠框图标之间切换。
- 每个能力域一页，全部由真实组件构成；首页卡片、左侧菜单、路由视图均由本文件
  统一组织。路由切换使用 ``RouterView`` 内置的 ``slide_left`` 过渡：旧页向左退场、
  新页从右侧进入，``router.back()`` 自动反向；时长与曲线读取主题动效令牌，动效档位
  为 ``reduced`` / ``off`` 时同步替换。运行：``python examples/demo_complete.py``。
"""

from dataclasses import replace
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from tiny_gui.core import Rect, Router, create_memo, create_signal
from tiny_gui.core.events import EventType
from tiny_gui.platform.rendering import IGraphicsContext
from tiny_gui.platform.window import CursorType
from tiny_gui.theme import theme_manager
from tiny_gui.ui import (
    CHART_BAR,
    CHART_DOUGHNUT,
    CHART_LINE,
    CHART_RADAR,
    Alert,
    App,
    Avatar,
    Badge,
    BoxConstraints,
    Breadcrumb,
    BreadcrumbItem,
    Button,
    Card,
    Chart,
    Checkbox,
    CheckboxGroup,
    Collapse,
    CollapseItem,
    Column,
    Console,
    ConsoleType,
    Container,
    DatePicker,
    Divider,
    DragArea,
    Dropdown,
    Expanded,
    For,
    Icon,
    Input,
    ListView,
    Menu,
    MenuItem,
    Padding,
    Pagination,
    Popconfirm,
    Progress,
    Radio,
    RadioGroup,
    Rate,
    RouterView,
    Row,
    Segmented,
    SegmentedOption,
    Select,
    Show,
    SizedBox,
    Slider,
    Splitter,
    SplitterPanel,
    Statistic,
    StepItem,
    Steps,
    Switch,
    TabItem,
    Table,
    TableColumn,
    Tabs,
    Tag,
    Text,
    Timeline,
    TimelineItem,
    TimePicker,
    Tooltip,
    Transfer,
    TransferItem,
    Tree,
    TreeNode,
    Window,
    Wrap,
    motion_tier,
    set_motion_tier,
)
from tiny_gui.ui.display.icons import (
    Appstore,
    BarChart,
    BgColors,
    Block,
    Border,
    CheckCircle,
    Close,
    Compass,
    ConsoleSql,
    Desktop,
    FileText,
    Form,
    Layout,
    Minus,
    Moon,
    Notification,
    Skin,
    Sun,
    Thunderbolt,
    create_icon,
)
from tiny_gui.ui.enums import CrossAxisAlignment, MainAxisAlignment, MenuMode, OverlaySide, ScrollbarMode
from tiny_gui.ui.overlay.anchored_panel import AnchoredPanel

WINDOW_TITLE = "Tiny GUI · 能力全景"

MAIN_WIDTH = 1120
MAIN_HEIGHT = 700
MAIN_X = 80
MAIN_Y = 40

#: 日志浮层卡片尺寸与间距（标题栏下方、右侧留 24px）
LOG_CARD_WIDTH = 470
LOG_CARD_HEIGHT = 320
LOG_CARD_GAP = 8
LOG_CARD_MARGIN = 24
LOG_CARD_RADIUS = 10
LOG_CARD_HEADER = 42
LOG_GAP = 10

# ============================================================================
# 通用辅助：时间戳、日志缓冲、主题感知表面、页面骨架
# ============================================================================


def _timestamp() -> str:
    return datetime.now().strftime("%H:%M:%S")


def _window_toggle_icon(maximized: bool, size: float = 14) -> Icon:
    """最大化 / 还原按钮图标：仅用项目内置图标，常规态单方框，最大化态叠方框。"""
    # Block 是内置叠框图标（表示还原），Border 是内置单方框图标（表示最大化）；
    # 默认颜色跟随主题，不手写 SVG、不硬编码色值。
    return Block(size=size) if maximized else Border(size=size)


def create_console() -> Console:
    """创建日志浮层卡片里的 Console（终端风格，跟随主题的代码底色）。"""
    return Console(
        max_lines=500,
        selectable=True,
        mono=True,
        scrollbar_mode=ScrollbarMode.THUMB_ONLY,
        border_width=0,
        border_radius=10,
    )


class _ThemedSurface(Container):
    """主题令牌表面：背景 / 边框 / 渐变在每次绘制时从当前主题解析。

    框架的 ``Container`` 在赋值时把颜色归一化为 ``Color`` 快照；自绘标题栏、
    侧边栏、能力卡片图标底等"外壳"表面需要跟随实时主题切换，因此这里在
    ``render`` 里按令牌名读取 ``theme_manager.current_theme``。
    """

    def __init__(
        self,
        *,
        bg: Optional[str] = None,
        border: Optional[str] = None,
        border_width: int = 1,
        gradient_tokens: Optional[Tuple[str, str]] = None,
        radius: Optional[int] = 0,
        **kwargs: Any,
    ) -> None:
        # 默认直角：未显式传 radius 的调用属于窗体骨架（根底、标题栏、侧栏、内容区）；
        # 内嵌卡片、图标底等装饰表面按各自设计显式传入圆角。
        self._bg_token = bg
        self._border_token = border
        self._border_line_width = border_width
        self._gradient_tokens = gradient_tokens
        super().__init__(color=None, border_color=None, border_width=0, border_radius=radius, **kwargs)

    def render(self, context: IGraphicsContext) -> None:
        theme = theme_manager.current_theme
        x, y = self.margin_left, self.margin_top
        w = self.width - self.margin_left - self.margin_right
        h = self.height - self.margin_top - self.margin_bottom
        raw_radius = self.border_radius
        radius = min(max(0.0, float(raw_radius or 0.0)), max(0.0, w / 2.0), max(0.0, h / 2.0))
        if w > 0 and h > 0:
            rect = Rect(x, y, w, h)
            if self.shadow is not None:
                # 与 Container 同源：阴影先于表面背景绘制，档位令牌实时读主题
                from tiny_gui.ui.feedback._shadow import paint_shadow_group

                paint_shadow_group(context, rect, radius, group=self.shadow)
            if self._gradient_tokens is not None:
                start = getattr(theme, self._gradient_tokens[0])
                end = getattr(theme, self._gradient_tokens[1])
                context.draw_gradient_rect(rect, start_color=start, end_color=end, horizontal=True, radius=radius)
            elif self._bg_token is not None:
                context.draw_rectangle(rect, fill_color=getattr(theme, self._bg_token), border_color=None, radius=radius)
        for child in self._children:
            child.paint(context)
        if self._border_token is not None and w > 0 and h > 0:
            context.draw_rectangle(
                Rect(x, y, w, h),
                fill_color=None,
                border_color=getattr(theme, self._border_token),
                border_width=self._border_line_width,
                radius=radius,
            )


def _icon_tile(icon_cls: Any, tone: str, *, size: int = 19, box: int = 38) -> _ThemedSurface:
    """语义色图标底块：浅底令牌 + 语义色图标（令牌在构造时解析，底色随主题）。"""
    color = getattr(theme_manager.current_theme, tone)
    return _ThemedSurface(
        bg=f"{tone}_bg",
        radius=10,
        width=box,
        height=box,
        alignment="center",
        child=icon_cls(size=size, color=color),
    )


def _page_body(content: Column) -> Expanded:
    """页面主体：统一内边距 + 垂直滚动，长页面底部不被裁掉。"""
    return Expanded(child=ListView(padding=22, child=content))


def _page_title(icon_cls: Any, tone: str, title: str, subtitle: str) -> Row:
    return Row(
        cross_axis_align=CrossAxisAlignment.CENTER,
        children=[
            _icon_tile(icon_cls, tone, size=22, box=44),
            SizedBox(width=12),
            Expanded(
                child=Column(
                    cross_axis_align=CrossAxisAlignment.START,
                    spacing=0,
                    children=[
                        Text(text=title, font_size=22, strong=True),
                        SizedBox(height=3),
                        Text(text=subtitle, font_size=13, color="secondary", wrap=True),
                    ],
                )
            ),
        ],
    )


def _card(title: str, child: Any, subtitle: str = "", padding: int = 16) -> Card:
    return Card(title=title, subtitle=subtitle, padding=padding, child=child)


def _info_strip(text: str) -> _ThemedSurface:
    return _ThemedSurface(
        bg="primary_bg",
        radius=8,
        padding=(12, 9, 12, 9),
        child=Text(text=text, font_size=12, color="primary", wrap=True),
    )


def _field_row(label: str, control: Any, label_width: int = 86) -> Row:
    return Row(
        cross_axis_align=CrossAxisAlignment.CENTER,
        children=[
            SizedBox(width=label_width, child=Text(text=label, font_size=14)),
            control,
        ],
    )


# ============================================================================
# 能力地图数据：九个能力域，驱动首页卡片、侧边栏与路由
# ============================================================================

CAPABILITIES: List[Dict[str, Any]] = [
    {
        "key": "layout",
        "path": "/layout",
        "title": "布局系统",
        "tagline": "Layout",
        "tone": "primary",
        "icon": Layout,
        "desc": "Flutter 风格单次约束布局，逻辑像素随 DPI 自适应。",
        "items": "Row · Column · Expanded · Wrap · Stack · Splitter",
    },
    {
        "key": "display",
        "path": "/display",
        "title": "展示组件",
        "tagline": "Display",
        "tone": "success",
        "icon": Skin,
        "desc": "从按钮、标签到表格、树与时间线的基础展示组件。",
        "items": "Button · Tag · Badge · Progress · Table · Tree",
    },
    {
        "key": "form",
        "path": "/form",
        "title": "表单组件",
        "tagline": "Form",
        "tone": "warning",
        "icon": Form,
        "desc": "输入、选择、日期时间、评级、穿梭框一应俱全。",
        "items": "Input · Select · Checkbox · Picker · Slider · Rate",
    },
    {
        "key": "navigation",
        "path": "/navigation",
        "title": "导航组件",
        "tagline": "Navigation",
        "tone": "info",
        "icon": Compass,
        "desc": "菜单、选项卡、步骤条、分页、面包屑与下拉导航。",
        "items": "Menu · Tabs · Steps · Breadcrumb · Pagination",
    },
    {
        "key": "feedback",
        "path": "/feedback",
        "title": "反馈与浮层",
        "tagline": "Feedback & Overlay",
        "tone": "error",
        "icon": Notification,
        "desc": "Alert、Modal、Drawer 与窗口级 Message / Notification 服务。",
        "items": "Alert · Modal · Drawer · Message · Notification · Tooltip",
    },
    {
        "key": "chart",
        "path": "/chart",
        "title": "图表",
        "tagline": "Chart",
        "tone": "primary",
        "icon": BarChart,
        "desc": "折线、柱状、饼图、环形、雷达等 8 种数据可视化图表。",
        "items": "Line · Bar · Pie · Doughnut · Radar · Scatter",
    },
    {
        "key": "theme",
        "path": "/theme",
        "title": "主题与动效",
        "tagline": "Theme & Motion",
        "tone": "warning",
        "icon": BgColors,
        "desc": "四层设计令牌，亮暗主题与三档动效策略实时切换。",
        "items": "SeedTokens · Alias · Component · Dark · MotionTier",
    },
    {
        "key": "core",
        "path": "/core",
        "title": "响应式与核心",
        "tagline": "Reactive & Core",
        "tone": "info",
        "icon": Thunderbolt,
        "desc": "细粒度响应式、控制流、路由、生命周期、定时与后台任务。",
        "items": "Signal · Memo · Store · Router · For / Show · Background",
    },
    {
        "key": "window",
        "path": "/window",
        "title": "窗口与平台",
        "tagline": "Window & Platform",
        "tone": "success",
        "icon": Desktop,
        "desc": "App 多窗口、自绘标题栏、悬浮面板与原生 Win32 后端。",
        "items": "App · Window · DragArea · OverlayHost · Headless",
    },
]


# ============================================================================
# 演示状态、日志浮层卡片与运行时
# ============================================================================

class DragHandle(Container):
    """日志卡片头部的拖拽握把（点阵图标 + hover / 拖动反馈）。

    仅在悬停握把或实际拖动期间显示移动光标；离开或松手后立即恢复标准箭头，
    避免移动光标粘在握把或窗口其它区域。
    """

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(color=None, **kwargs)
        self._hovered = False
        self._dragging = False

    def _sync_cursor(self) -> None:
        """按交互态写窗口光标：悬停 / 拖动握把用 MOVE，其余（含松手）恢复 ARROW。"""
        self.set_cursor(CursorType.MOVE if (self._dragging or self._hovered) else CursorType.ARROW)

    def set_hovered(self, value: bool) -> None:
        if self._hovered == value:
            return
        self._hovered = value
        self._sync_cursor()
        self.request_repaint()

    def set_dragging(self, value: bool) -> None:
        if self._dragging == value:
            return
        self._dragging = value
        self._sync_cursor()
        self.request_repaint()

    def render(self, context: IGraphicsContext) -> None:
        theme = theme_manager.current_theme
        if self._dragging or self._hovered:
            context.draw_rectangle(
                Rect(0, 0, self.width, self.height),
                fill_color=theme.fill if self._dragging else theme.fill_secondary,
                radius=float(theme.border_radius_sm),
            )
        color = theme.text if (self._hovered or self._dragging) else theme.text_tertiary
        cx, cy = self.width / 2.0, self.height / 2.0
        for dx in (-3.0, 3.0):
            for dy in (-6.0, 0.0, 6.0):
                context.draw_ellipse(
                    Rect(cx + dx - 1.2, cy + dy - 1.2, 2.4, 2.4),
                    fill_color=color,
                )
        for child in self._children:
            child.paint(context)


class LogCard(AnchoredPanel):
    """运行日志浮层（吊在标题栏下方的紧凑悬浮卡片）。

    替代独立日志窗口：卡片固定 470×320，不带遮罩，点窗口其它位置也不会自动收起
    （``dismiss_on_outside_click=False``），运行任务时可以一边操作主界面一边看日志。
    默认位置（含窗口缩放后的翻转 / 夹取）交给 ``OverlayPlacement`` 解析；按住头部
    握把拖动会把 ``offset`` 改成任意位置（仍夹在窗口内），关掉再打开停在用户拖到的位置。
    """

    def __init__(
        self,
        titlebar: "DragArea",
        state: "DemoState",
        on_close: Callable[[], None],
    ) -> None:
        self._titlebar = titlebar
        self._state = state
        self._on_close = on_close
        self._offset = (0.0, 0.0)
        self._drag_origin: Optional[Tuple[float, float, float, float, float, float]] = None
        super().__init__(
            titlebar,
            anchor_rect_provider=self._anchor_rect,
            preferred_side=OverlaySide.BOTTOM,
            gap=float(LOG_CARD_GAP),
            margin=float(LOG_CARD_MARGIN),
            cross_axis_align="end",
            dismiss_on_outside_click=False,
            consume_outside_press=False,
        )
        # 初始隐藏：加入主窗口内容区时不触发 OverlayComponent.on_mount 的自动采用；
        # 由标题栏「日志」按钮调用 open_panel() 时才进入 popover 层。
        self.visible = False
        self.overlay_placement = replace(self.overlay_placement, flip=False)
        self._drag_handle = self._build_handle()
        header = Container(
            height=LOG_CARD_HEADER,
            padding=(6, 0, 8, 0),
            child=Row(
                spacing=4,
                cross_axis_align=CrossAxisAlignment.CENTER,
                children=[
                    self._drag_handle,
                    Container(width=6),
                    Text(text="运行日志", strong=True),
                    Text(
                        text=create_memo(lambda: f"{state.log_count()} 条"),
                        font_size=12,
                        color="secondary",
                    ),
                    Expanded(child=Container()),
                    Button(text="清空", type="text", size="small", on_click=state.clear_log),
                    Button(
                        text="",
                        icon=create_icon("close", size=12),
                        type="text",
                        size="small",
                        padding_x=4,
                        on_click=self._request_close,
                    ),
                ],
            ),
        )
        self._surface = Container(
            color=None,
            child=Column(
                spacing=0,
                children=[
                    header,
                    Container(height=1, color=theme_manager.current_theme.border_secondary),
                    Expanded(
                        child=Container(
                            padding=LOG_GAP,
                            child=state.console,
                        )
                    ),
                ],
            ),
        )
        self.add_child(self._surface)

    def _anchor_rect(self) -> Optional[Tuple[float, float, float, float]]:
        """锚点矩形：整条标题栏（窗口坐标）。"""
        bar = self._titlebar
        if not getattr(bar, "_is_mounted", False):
            return None
        x, y = bar.get_absolute_position()
        return (x, y, float(bar.width), float(bar.height))

    def _build_handle(self) -> DragHandle:
        handle = DragHandle(width=26, height=26)
        handle.on(EventType.MOUSE_DOWN, self._on_drag_start)
        handle.on(EventType.MOUSE_MOVE, self._on_drag_move)
        handle.on(EventType.MOUSE_UP, self._on_drag_end)
        handle.on(EventType.MOUSE_ENTER, self._on_drag_hover)
        handle.on(EventType.MOUSE_LEAVE, self._on_drag_leave)
        return handle

    def _request_close(self, event: Any = None) -> None:
        if callable(self._on_close):
            self._on_close()

    # ---------- 拖动（按住头部握把移动浮卡） ----------

    def _on_drag_hover(self, event: Any = None) -> None:
        self._drag_handle.set_hovered(True)

    def _on_drag_leave(self, event: Any = None) -> None:
        # 拖动期间移动浮卡会改变命中路径，也可能收到 LEAVE：只收起悬停高亮，
        # MOVE 光标与拖动视觉由 _dragging 维持到松手。
        self._drag_handle.set_hovered(False)

    def _on_drag_start(self, event: Any) -> None:
        mouse = getattr(event, "mouse", None)
        if mouse is None or not getattr(mouse, "is_left_button", False):
            return
        bar = self._anchor_rect()
        window = self.get_root_window()
        if bar is None or window is None:
            return
        card_x, card_y = self.get_absolute_position()
        # 以「按下时的卡片位置 + 鼠标位移」计算目标位置，避免逐帧夹取累积漂移；
        # 基准点用 placement 的原始参照（BOTTOM 下边 + end 右边 + gap）。
        self._drag_origin = (
            float(mouse.x),
            float(mouse.y),
            float(card_x),
            float(card_y),
            float(bar[0] + bar[2] - self.width),
            float(bar[1] + bar[3] + self.gap),
        )
        window.focus_manager.request_mouse_capture(self._drag_handle)
        self._drag_handle.set_hovered(True)
        self._drag_handle.set_dragging(True)
        event.stop_propagation()

    def _on_drag_move(self, event: Any) -> None:
        origin = self._drag_origin
        mouse = getattr(event, "mouse", None)
        window = self.get_root_window()
        if mouse is None or window is None:
            return
        if origin is None:
            # 松手后若指针仍停在握把上，继续移动时恢复悬停反馈与 MOVE 光标；
            # 移出握把则保留松手时恢复的标准箭头。
            self._drag_handle.set_hovered(True)
            return
        start_x, start_y, card_x, card_y, base_x, base_y = origin
        desired_x = card_x + (mouse.x - start_x)
        desired_y = card_y + (mouse.y - start_y)
        self._move_to(
            self._clamp(desired_x, window.width, self.width) - base_x,
            self._clamp(desired_y, window.height, self.height) - base_y,
        )
        event.stop_propagation()

    def _on_drag_end(self, event: Any) -> None:
        if self._drag_origin is None:
            return
        self._drag_origin = None
        window = self.get_root_window()
        if window is not None:
            window.focus_manager.release_mouse_capture(self._drag_handle)
        self._reset_drag_feedback()
        event.stop_propagation()

    def _reset_drag_feedback(self) -> None:
        """松手：退出拖动与悬停视觉，恢复标准光标。

        松手后立即恢复标准箭头，不把拖动落点保留为悬停；再次在握把上移动或移入握把才显示 MOVE。
        """
        self._drag_handle.set_dragging(False)
        self._drag_handle.set_hovered(False)

    @staticmethod
    def _clamp(pos: float, extent: float, size: float) -> float:
        """把卡片在某一轴上的位置夹进窗口（留 LOG_CARD_MARGIN，窗口过小时贴边）。"""
        margin = float(LOG_CARD_MARGIN)
        max_pos = extent - size - margin
        return min(max(pos, margin), max(max_pos, margin))

    def _move_to(self, dx: float, dy: float) -> None:
        """按新 offset 重排浮卡（替换 placement 实例并交给所在层立即重排）。"""
        if abs(dx - self._offset[0]) < 0.5 and abs(dy - self._offset[1]) < 0.5:
            return
        self._offset = (dx, dy)
        self.overlay_placement = replace(self.overlay_placement, offset=(dx, dy), flip=False)
        root = self.get_root_window()
        layer = root.overlay_host.layer_for(self) if root is not None else None
        if layer is None:
            return
        layer.set_placement(self, self.overlay_placement)
        layer.request_layout()

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        """尺寸固定；窗口太小时按约束收缩，位置由 placement 翻转 / 夹取。"""
        width = min(float(LOG_CARD_WIDTH), constraints.max_width)
        height = min(float(LOG_CARD_HEIGHT), constraints.max_height)
        self.width, self.height = constraints.constrain(width, height)
        self._surface.layout(BoxConstraints.tight(self.width, self.height))
        self._surface.set_bounds_internal(0.0, 0.0, self.width, self.height)
        return (self.width, self.height)

    def _render_content(self, context: IGraphicsContext) -> None:
        """先画一层主题软阴影，再画卡片表面（表面颜色每次绘制时读主题）。"""
        theme = theme_manager.current_theme
        radius = float(LOG_CARD_RADIUS)
        rect = Rect(0.0, 0.0, self.width, self.height)
        from tiny_gui.ui.feedback._shadow import paint_shadow_group

        paint_shadow_group(context, rect, radius, group="secondary")
        context.draw_rectangle(
            rect,
            fill_color=theme.bg_elevated,
            border_color=theme.border,
            border_width=1,
            radius=radius,
        )
        for child in self._children:
            child.paint(context)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """脏区包含 Animatable pose 与阴影外扩量，避免移动 / 收起留下残影。"""
        left, top, width, height = super().paint_bounds()
        theme = theme_manager.current_theme
        blur = max(0.0, float(getattr(theme, "shadow_secondary_blur", 0.0)))
        offset_y = float(getattr(theme, "shadow_secondary_offset_y", 0.0))
        return (
            left - blur,
            top - blur,
            width + blur * 2,
            height + blur * 2 + abs(offset_y),
        )


class DemoState:
    """标题栏、各能力页与日志浮层卡片共享的控制器 / 状态。

    - 日志只写入一个 ``Console`` 缓冲；它被放进主窗口内的 ``LogCard``（``AnchoredPanel``）。
    - ``log_visible`` / ``dark_mode`` / ``log_count`` 是响应式信号，供页面与标题栏按钮同步状态。
    """

    def __init__(self) -> None:
        self.console = create_console()
        self.log_count, self._set_log_count = create_signal(0)
        self.log_visible, self._set_log_visible = create_signal(False)
        self.dark_mode, self._set_dark_signal = create_signal(theme_manager.current_theme.is_dark)
        self.main_window: Optional[Window] = None
        self.log_card: Optional["LogCard"] = None
        self.app: Optional[App] = None
        self.runtime: Optional["DemoRuntime"] = None
        self.router: Optional[Router] = None
        self._log_button: Optional[Button] = None
        self._theme_button: Optional[Button] = None
        self._max_buttons: List[Button] = []
        self._maximized_chrome: Optional[bool] = None

    # -------------------- 日志 --------------------
    def log(
        self,
        text: str,
        bold: bool = False,
        type: Optional[Union[ConsoleType, str]] = None,
    ) -> None:
        """写入共享日志缓冲。

        ``type`` 为 Console 的消息类型（default / primary / success / warning /
        danger / info）；语义色由 Console 按当前主题动态解析，切换亮 / 暗主题后
        已有日志自动换用对应主题色。不传时沿用 Console 的默认前景色。
        """
        self.console.write(text=f"[{_timestamp()}] {text}", type=type, bold=bold)
        self._set_log_count(self.log_count() + 1)

    def clear_log(self, event: Any = None) -> None:
        self.console.clear()
        self._set_log_count(0)
        self.log("[日志] 已清空历史记录", type="info")

    def _sync_log_chrome(self) -> None:
        button = self._log_button
        if button is None:
            return
        visible = bool(self.log_visible())
        if visible:
            button.type = "primary"
            button.variant = "filled"
        else:
            button.type = "default"
            button.variant = None

    def toggle_log(self, event: Any = None) -> bool:
        """标题栏「日志」按钮 / 页面按钮：切换日志浮层卡片的显示与隐藏。"""
        return self.hide_log() if self.log_visible() else self.show_log()

    def show_log(self, event: Any = None) -> bool:
        card = self.log_card
        if card is not None:
            root = card.get_root_window()
            host = root.overlay_host if root is not None else None
            adopted = host is not None and host.contains(card)
            # 未 adopt 时首次打开；关闭动画进行中再次点击则反转回打开态。
            if not adopted or card.is_animating:
                card.open_panel()
        if self.log_visible():
            return True
        self._set_log_visible(True)
        self._sync_log_chrome()
        if card is not None:
            self.log("[日志] 日志浮层已显示", type="info")
        return True

    def hide_log(self, event: Any = None) -> bool:
        was_visible = bool(self.log_visible())
        card = self.log_card
        if card is not None:
            root = card.get_root_window()
            host = root.overlay_host if root is not None else None
            if host is not None and host.contains(card):
                card.close()
        self._set_log_visible(False)
        self._sync_log_chrome()
        if card is not None and was_visible:
            self.log("[日志] 日志浮层已隐藏", type="info")
        return True

    # -------------------- 主题 --------------------
    def set_dark(self, value: bool) -> None:
        value = bool(value)
        if value != theme_manager.current_theme.is_dark:
            theme_manager.set_theme("dark" if value else "light")
            self._set_dark_signal(value)
            self._sync_theme_chrome()
            self.log(f"[主题] 已切换为{'暗色' if value else '亮色'}主题", bold=True, type="primary")
        else:
            self._set_dark_signal(value)
            self._sync_theme_chrome()

    def toggle_theme(self, event: Any = None) -> None:
        self.set_dark(not theme_manager.current_theme.is_dark)

    def _sync_theme_chrome(self) -> None:
        button = self._theme_button
        if button is None:
            return
        button.icon = Sun(size=16) if theme_manager.current_theme.is_dark else Moon(size=16)

    def _register_max_button(self, button: Button) -> Button:
        """登记最大化 / 还原入口（标题栏 + 窗口页），统一跟随窗口实际状态。"""
        self._max_buttons.append(button)
        return button

    def _sync_max_chrome(self) -> None:
        """按窗口实际最大化状态切换所有窗口控制入口的单框 / 叠框图标。

        与主题按钮一致，通过 Button.icon 插槽替换项目内置图标；状态未变时直接返回。
        """
        win = self.main_window
        maximized = win is not None and win.is_maximized()
        if maximized == self._maximized_chrome:
            return
        self._maximized_chrome = maximized
        for button in self._max_buttons:
            button.icon = _window_toggle_icon(maximized, size=14)

    # -------------------- 自绘标题栏窗口控制 --------------------
    def minimize(self, event: Any = None) -> None:
        if self.main_window is not None:
            self.main_window.minimize()

    def toggle_maximize(self, event: Any = None) -> None:
        win = self.main_window
        if win is None:
            return
        if win.is_maximized():
            win.restore()
        else:
            win.maximize()

    def request_close(self, event: Any = None) -> None:
        if self.runtime is not None:
            self.runtime.quit()
        elif self.main_window is not None:
            self.main_window.close()


class _DemoWindow(Window):
    """演示主窗口：将实际窗口状态变化同步到标题栏的还原 / 最大化图标。

    覆盖 ``maximize`` / ``restore`` 与系统派发的状态事件；系统贴边 / 快捷键
    改变状态时由 WINDOW_MAXIMIZE / WINDOW_RESIZE 驱动同步，不依赖轮询。
    """

    def __init__(self, **kwargs: Any) -> None:
        self._demo_state: Optional[DemoState] = kwargs.pop("demo_state", None)
        super().__init__(**kwargs)

    def maximize(self) -> None:
        super().maximize()
        self._sync_demo_chrome()

    def restore(self) -> None:
        super().restore()
        self._sync_demo_chrome()

    def handle_event(self, event: Any) -> None:
        super().handle_event(event)
        if event.type in (EventType.WINDOW_MAXIMIZE, EventType.WINDOW_RESIZE, EventType.WINDOW_RESTORE):
            self._sync_demo_chrome()

    def _sync_demo_chrome(self) -> None:
        if self._demo_state is not None:
            self._demo_state._sync_max_chrome()


class DemoRuntime:
    """完整运行时：一个 ``App`` 事件循环 + 主窗口（日志为窗口内浮层卡片）。"""

    def __init__(self, app: Optional[App] = None) -> None:
        self._owns_app = app is None
        self.app = app if app is not None else App()
        self.state = DemoState()
        self.state.runtime = self
        self.state.app = self.app
        self.main_window = _build_main_window(self.state, app=self.app)
        self.main_window.on_close(self._on_main_close)
        self.state._sync_log_chrome()
        self.state._sync_theme_chrome()
        self.state._sync_max_chrome()

    def open(self) -> None:
        """打开主窗口；日志浮层卡片默认隐藏，等待标题栏「日志」按钮首次唤出。"""
        if not self.main_window.is_open:
            self.main_window.open()
        self.state._set_log_visible(False)
        self.state._sync_log_chrome()
        self.state._sync_max_chrome()

    def run(self) -> int:
        self.open()
        return self.app.run()

    def quit(self) -> None:
        self.app.quit()

    def _on_main_close(self) -> bool:
        # Alt+F4 / 系统关闭：走 App.quit()，由 run() 的 finally 统一关闭全部窗口。
        self.app.quit()
        return False


def create_demo_runtime(app: Optional[App] = None) -> DemoRuntime:
    """构造完整演示运行时。

    真实运行：``create_demo_runtime().run()``。
    测试 / 嵌入：可传入自定义 ``App``（例如 headless message loop 的 App），
    再为 ``runtime.main_window`` 安装驱动。
    """
    return DemoRuntime(app)


# ============================================================================
# 页面：功能总览（能力地图）
# ============================================================================


class OverviewPage(Column):
    """首页：一眼看见项目整体能力的地图。"""

    def __init__(self, state: DemoState, **kwargs: Any) -> None:
        self._state = state
        card_rows: List[Any] = []
        for start in range(0, len(CAPABILITIES), 3):
            chunk = CAPABILITIES[start : start + 3]
            row_children: List[Any] = []
            for index, cap in enumerate(chunk):
                if index:
                    row_children.append(SizedBox(width=12))
                row_children.append(Expanded(child=self._capability_card(cap)))
            card_rows.append(Row(children=row_children))
            if start + 3 < len(CAPABILITIES):
                card_rows.append(SizedBox(height=12))
        content = Column(
            cross_axis_align=CrossAxisAlignment.STRETCH,
            spacing=0,
            children=[
                self._hero(),
                SizedBox(height=14),
                Row(
                    main_axis_align=MainAxisAlignment.SPACE_BETWEEN,
                    cross_axis_align=CrossAxisAlignment.CENTER,
                    children=[
                        Text(text="能力地图", font_size=18, strong=True),
                        Text(
                            text=f"{len(CAPABILITIES)} 个能力域 · 点击卡片进入交互演示，或用左侧菜单浏览",
                            font_size=12,
                            color="secondary",
                        ),
                    ],
                ),
                SizedBox(height=10),
                *card_rows,
            ],
        )
        super().__init__(children=[_page_body(content)], spacing=0, **kwargs)

    def _hero_line(self, text: str) -> Row:
        return Row(
            cross_axis_align=CrossAxisAlignment.CENTER,
            children=[
                CheckCircle(size=13, color="#ffffff"),
                SizedBox(width=6),
                Text(text=text, font_size=12, color="#ffffff"),
            ],
        )

    def _hero(self) -> _ThemedSurface:
        def pill(label: str) -> Container:
            return Container(
                color="rgba(255,255,255,0.16)",
                border_radius=12,
                padding=(10, 4, 10, 4),
                alignment="center",
                child=Text(text=label, font_size=12, color="#ffffff"),
            )

        return _ThemedSurface(
            gradient_tokens=("primary", "primary_hover"),
            radius=16,
            padding=(24, 16, 24, 16),
            child=Row(
                cross_axis_align=CrossAxisAlignment.CENTER,
                children=[
                    Expanded(
                        child=Column(
                            cross_axis_align=CrossAxisAlignment.START,
                            spacing=0,
                            children=[
                                Text(
                                    text="TINY GUI · CAPABILITY MAP",
                                    font_size=11,
                                    strong=True,
                                    color="rgba(255,255,255,0.78)",
                                ),
                                SizedBox(height=5),
                                Text(text="Tiny GUI 能力全景", font_size=26, bold=True, color="#ffffff"),
                                SizedBox(height=5),
                                Text(
                                    text="纯 Python 原生桌面 UI 框架：Ant Design v6 设计 · Flutter 约束布局 · 细粒度响应式",
                                    font_size=13,
                                    color="rgba(255,255,255,0.9)",
                                    wrap=True,
                                ),
                                SizedBox(height=10),
                                Wrap(
                                    spacing=8,
                                    run_spacing=8,
                                    children=[
                                        pill("纯 Python"),
                                        pill("零第三方依赖"),
                                        pill("Win32 原生渲染"),
                                        pill("Headless 可测"),
                                    ],
                                ),
                            ],
                        )
                    ),
                    SizedBox(width=24),
                    Container(
                        color="rgba(255,255,255,0.13)",
                        border_radius=12,
                        padding=14,
                        child=Column(
                            cross_axis_align=CrossAxisAlignment.START,
                            spacing=7,
                            children=[
                                Text(
                                    text="本演示即特性",
                                    font_size=12,
                                    strong=True,
                                    color="rgba(255,255,255,0.82)",
                                ),
                                self._hero_line("无边框窗口 · DragArea 自绘标题栏"),
                                self._hero_line("日志浮层卡片 · 标题栏一键显隐"),
                                self._hero_line("实时亮 / 暗主题 · 设计令牌驱动"),
                            ],
                        ),
                    ),
                ],
            ),
        )

    def _capability_card(self, cap: Dict[str, Any]) -> Card:
        router = self._state.router
        tone = cap["tone"]
        icon = cap["icon"](size=19, color=getattr(theme_manager.current_theme, tone))

        def open_page(event: Any, path: str = cap["path"]) -> None:
            if router is not None:
                router.push(path)

        return Card(
            on_click=open_page,
            hoverable=True,
            padding=14,
            child=Column(
                cross_axis_align=CrossAxisAlignment.START,
                spacing=0,
                children=[
                    Row(
                        cross_axis_align=CrossAxisAlignment.CENTER,
                        children=[
                            _ThemedSurface(
                                bg=f"{tone}_bg",
                                radius=10,
                                width=38,
                                height=38,
                                alignment="center",
                                child=icon,
                            ),
                            SizedBox(width=10),
                            Expanded(
                                child=Column(
                                    cross_axis_align=CrossAxisAlignment.START,
                                    spacing=0,
                                    children=[
                                        Text(text=cap["title"], font_size=15, strong=True),
                                        Text(text=cap["tagline"], font_size=11, color="secondary"),
                                    ],
                                )
                            ),
                            Text(text="→", font_size=17, color="primary"),
                        ],
                    ),
                    SizedBox(height=9),
                    Text(text=cap["desc"], font_size=13, color="secondary", wrap=True),
                    SizedBox(height=7),
                    Text(text=cap["items"], font_size=12, color="secondary", wrap=True),
                ],
            ),
        )


# ============================================================================
# 页面：导航组件
# ============================================================================


class NavigationPage(Column):
    def __init__(self, state: DemoState, **kwargs: Any) -> None:
        self._state = state
        self._step, self._set_step = create_signal(1)

        tabs = Tabs(
            active_key="overview",
            items=[
                TabItem(
                    key="overview",
                    label="组件概览",
                    children=Column(
                        cross_axis_align=CrossAxisAlignment.START,
                        spacing=8,
                        children=[
                            Text(
                                text="Tabs 内容区可承载任意组件；键值 + 标签 + 禁用项，指示条自动跟随当前项。",
                                font_size=13,
                                color="secondary",
                                wrap=True,
                            ),
                            Wrap(
                                spacing=8,
                                run_spacing=8,
                                children=[
                                    Tag(text="Tabs", color="primary"),
                                    Tag(text="Steps", color="success"),
                                    Tag(text="Breadcrumb", color="warning"),
                                    Tag(text="Pagination", color="danger"),
                                    Tag(text="Dropdown", color="info"),
                                    Tag(text="ContextMenu", color="primary"),
                                ],
                            ),
                        ],
                    ),
                ),
                TabItem(
                    key="api",
                    label="API 设计",
                    children=Text(
                        text="Items 描述式配置：TabItem(key, label, children, disabled, icon)；"
                        "支持线形 / 卡片 / 可编辑卡片、四种标签位置与增删回调。",
                        font_size=13,
                        color="secondary",
                        wrap=True,
                    ),
                ),
                TabItem(
                    key="events",
                    label="事件回调",
                    children=Text(
                        text="on_change 返回当前 key；切换标签会把操作写入标题栏下方的日志浮层卡片。",
                        font_size=13,
                        color="secondary",
                        wrap=True,
                    ),
                ),
                TabItem(key="disabled", label="禁用项", disabled=True, children=Text(text="不可达")),
            ],
            on_change=lambda key: state.log(f"[导航] Tabs 切换到：{key}", type="info"),
        )

        steps = Steps(
            current=self._step,
            items=[
                StepItem("选择能力域", "在功能总览里挑选"),
                StepItem("查看交互演示", "真实组件逐页呈现"),
                StepItem("调整主题风格", "标题栏一键切换"),
                StepItem("唤出日志浮层", "观察每一步操作"),
            ],
        )
        step_actions = Row(
            cross_axis_align=CrossAxisAlignment.CENTER,
            children=[
                Button(text="上一步", on_click=lambda event: self._move_step(-1)),
                SizedBox(width=8),
                Button(text="下一步", type="primary", on_click=lambda event: self._move_step(1)),
                SizedBox(width=14),
                Text(text=create_memo(self._step_hint), font_size=13, color="secondary"),
            ],
        )

        breadcrumb = Breadcrumb(
            items=[
                BreadcrumbItem("首页", "/"),
                BreadcrumbItem("能力地图", "/"),
                BreadcrumbItem("导航组件"),
            ]
        )
        dropdown = Dropdown(
            child=Button(text="更多操作", icon=Thunderbolt(size=15)),
            menu=[
                MenuItem("edit", "编辑"),
                MenuItem("copy", "复制"),
                MenuItem("rename", "重命名"),
                MenuItem("delete", "删除", divided=True, danger=True),
                MenuItem("archive", "归档（禁用）", disabled=True),
            ],
            placement="bottomLeft",
            on_select=lambda key, item: state.log(
                f"[导航] Dropdown 选择：{key}（{item.label}）", type="info"
            ),
        )
        footer_card = _card(
            "Breadcrumb / Pagination / Dropdown",
            Column(
                cross_axis_align=CrossAxisAlignment.START,
                spacing=14,
                children=[
                    Text(text="Breadcrumb 面包屑", font_size=13, color="secondary"),
                    breadcrumb,
                    Divider(),
                    Text(text="Pagination 分页器（total=86，page_size=10）", font_size=13, color="secondary"),
                    Pagination(
                        total=86,
                        page_size=10,
                        current=1,
                        on_change=lambda page, size: state.log(
                            f"[导航] Pagination 切换到第 {page} 页", type="info"
                        ),
                    ),
                    Divider(),
                    Text(text="Dropdown 下拉菜单（点击展开，支持 danger / disabled / divided）", font_size=13, color="secondary"),
                    dropdown,
                ],
            ),
            subtitle="页面路径、长列表分页与上下文操作入口",
        )

        content = Column(
            cross_axis_align=CrossAxisAlignment.STRETCH,
            spacing=16,
            children=[
                _page_title(
                    Compass,
                    "info",
                    "导航组件",
                    "左侧菜单本身就是 Menu 组件；本页继续演示 Tabs、Steps、Breadcrumb、Pagination 与 Dropdown。",
                ),
                _card("Tabs 选项卡", tabs, subtitle="标签页切换与内容区懒加载；支持线形 / 卡片、上下左右位置"),
                _card("Steps 步骤条", Column(cross_axis_align=CrossAxisAlignment.STRETCH, spacing=14, children=[steps, step_actions]), subtitle="受控 current 属性绑定 Signal，按钮更新后步骤状态自动重绘"),
                footer_card,
                _info_strip(
                    "同属导航层：Menu（内联 / 水平 / 垂直 / 子菜单 / 折叠）、ContextMenu 右键菜单服务、"
                    "Tabs 可编辑卡片与溢出滚动；路由导航与高亮由 Router.bind_active_key 自动同步。"
                ),
            ],
        )
        super().__init__(children=[_page_body(content)], spacing=0, **kwargs)

    def _step_hint(self) -> str:
        return f"当前步骤：{self._step() + 1} / 4"

    def _move_step(self, delta: int) -> None:
        new_value = max(0, min(3, self._step() + delta))
        if new_value == self._step():
            self._state.log("[导航] Steps 已到达边界", type="warning")
            return
        self._set_step(new_value)
        self._state.log(f"[导航] Steps 切换到第 {new_value + 1} 步", type="info")


# ============================================================================
# 页面：反馈与浮层
# ============================================================================


class FeedbackPage(Column):
    def __init__(self, state: DemoState, **kwargs: Any) -> None:
        self._state = state
        self._drawer_handle: Any = None

        alerts = Column(
            spacing=10,
            children=[
                Row(
                    children=[
                        Expanded(
                            child=Alert(
                                title="成功提示 Success",
                                description="变更已保存，全部窗口与主题令牌同步生效。",
                                type="success",
                                show_icon=True,
                            )
                        ),
                        SizedBox(width=10),
                        Expanded(
                            child=Alert(
                                title="信息提示 Info",
                                description="Alert 适合页面内的常驻说明与结果反馈。",
                                type="info",
                                show_icon=True,
                            )
                        ),
                    ]
                ),
                Row(
                    children=[
                        Expanded(
                            child=Alert(
                                title="警告提示 Warning",
                                description="有操作需要注意，但仍可继续执行。",
                                type="warning",
                                show_icon=True,
                            )
                        ),
                        SizedBox(width=10),
                        Expanded(
                            child=Alert(
                                title="错误提示 Error",
                                description="请求失败，请检查输入或稍后重试。",
                                type="error",
                                show_icon=True,
                            )
                        ),
                    ]
                ),
            ],
        )

        service_buttons = Wrap(
            spacing=10,
            run_spacing=10,
            children=[
                Button(text="轻提示 Message", type="primary", on_click=self._show_message),
                Button(text="通知 Notification", on_click=self._show_notification),
                Button(text="确认 Modal", type="primary", variant="filled", on_click=self._show_modal),
                Button(text="侧边抽屉 Drawer", on_click=self._show_drawer),
                Popconfirm(
                    title="确认删除该记录？",
                    description="删除后不可恢复，仅作演示。",
                    child=Button(text="Popconfirm 删除", danger=True),
                    on_confirm=self._on_popconfirm,
                ),
                Tooltip(title="Tooltip 文字提示：鼠标悬停查看", child=Button(text="Tooltip 悬停查看")),
            ],
        )

        log_buttons = Row(
            cross_axis_align=CrossAxisAlignment.CENTER,
            children=[
                Button(
                    text="显示 / 隐藏日志浮层",
                    type="primary",
                    icon=ConsoleSql(size=15),
                    on_click=state.toggle_log,
                ),
                SizedBox(width=10),
                Button(text="清空日志", on_click=state.clear_log),
                SizedBox(width=12),
                Text(
                    text=create_memo(
                        lambda: "日志浮层：显示中" if state.log_visible() else "日志浮层：已隐藏（点击按钮或标题栏「日志」唤出）"
                    ),
                    font_size=13,
                    color="secondary",
                ),
            ],
        )

        content = Column(
            cross_axis_align=CrossAxisAlignment.STRETCH,
            spacing=16,
            children=[
                _page_title(
                    Notification,
                    "error",
                    "反馈与浮层",
                    "Alert 常驻页面；Message / Notification / Modal / Drawer 由 window.* 窗口服务按需创建，统一由 OverlayHost 分层承载。",
                ),
                _card("Alert 警告提示", alerts, subtitle="四种语义类型、图标、描述、可关闭与顶部公告条"),
                _card(
                    "窗口服务 · 一键唤起浮层",
                    Column(cross_axis_align=CrossAxisAlignment.START, spacing=14, children=[service_buttons, _info_strip("浮层条目按插入序决定 z 序，命名层只是语义预设；服务 API 免挂树、跨页面可用，窗口销毁时统一释放。")]),
                    subtitle="点击按钮体验真实的 Message / Notification / Modal / Drawer；所有操作都会同步写入日志浮层卡片",
                ),
                _card(
                    "日志浮层卡片 · Console",
                    log_buttons,
                    subtitle="日志缓冲在 App 内共享：浮窗隐藏时仍持续收集，重新显示即可查看历史；Console 支持选择复制、换行与自动跟随滚动",
                ),
                _info_strip(
                    "更多反馈组件：Spin / SimpleLoading / DotLoading、Skeleton 骨架屏、Result 结果页、Popover 气泡卡片、"
                    "PerformanceOverlay 实时性能浮层、Fullscreen 全屏、ModalMask 裸模态遮罩等。"
                ),
            ],
        )
        super().__init__(children=[_page_body(content)], spacing=0, **kwargs)

    # -------------------- 窗口服务 --------------------
    def _show_message(self, event: Any = None) -> None:
        self._state.log("[反馈] window.message.success 轻提示", type="success")
        win = self._state.main_window
        if win is not None:
            win.message.success("操作成功：这是一条 Message 轻提示", duration=2.5)

    def _show_notification(self, event: Any = None) -> None:
        self._state.log("[反馈] window.notification.info 通知", type="info")
        win = self._state.main_window
        if win is not None:
            win.notification.info("构建完成", "这是一条由 window.notification 服务创建的通知。", duration=3.5)

    def _show_modal(self, event: Any = None) -> None:
        self._state.log("[反馈] window.modal.confirm 对话框", type="info")
        win = self._state.main_window
        if win is None:
            return
        win.modal.confirm(
            "这是由 window.modal.confirm 创建的命令式对话框，点击确定或取消都会写入日志。",
            title="确认操作",
            on_ok=self._on_modal_result,
            on_cancel=self._on_modal_cancel,
        )

    def _on_modal_result(self, event: Any = None) -> None:
        self._state.log("[反馈] Modal 已确认", type="success")

    def _on_modal_cancel(self, event: Any = None) -> None:
        self._state.log("[反馈] Modal 已取消", type="warning")

    def _show_drawer(self, event: Any = None) -> None:
        self._state.log("[反馈] window.drawer.open 打开抽屉", type="info")
        win = self._state.main_window
        if win is None:
            return
        content = Column(
            cross_axis_align=CrossAxisAlignment.START,
            spacing=12,
            children=[
                Text(text="抽屉 Drawer", font_size=18, strong=True),
                Text(
                    text="window.drawer.open 支持任意组件内容：这里是与主界面同源的主题化组件。",
                    font_size=13,
                    color="secondary",
                    wrap=True,
                ),
                Tag(text="OverlayHost 分层", color="primary"),
                Tag(text="遮罩 + 滑入动效", color="success"),
                Button(text="关闭抽屉", type="primary", on_click=self._close_drawer),
            ],
        )
        self._drawer_handle = win.drawer.open(child=content, title="侧边抽屉 Drawer", placement="right", size=320)

    def _close_drawer(self, event: Any = None) -> None:
        if self._drawer_handle is not None:
            self._drawer_handle.close()
        self._state.log("[反馈] Drawer 已关闭", type="info")

    def _on_popconfirm(self, event: Any = None) -> None:
        self._state.log("[反馈] Popconfirm 已确认删除（演示）", bold=True, type="danger")


# ============================================================================
# 页面：展示组件
# ============================================================================


class DisplayPage(Column):
    def __init__(self, state: DemoState, **kwargs: Any) -> None:
        self._state = state

        def log_click(label: str) -> Any:
            return lambda event: state.log(f"[展示] Button 点击：{label}", type="info")

        def sample_progress(label: str, percent: float) -> Row:
            return Row(
                cross_axis_align=CrossAxisAlignment.CENTER,
                children=[
                    SizedBox(width=86, child=Text(text=label, font_size=13)),
                    Expanded(child=Progress(percent=percent, stroke_width=14)),
                    SizedBox(width=8),
                    SizedBox(width=44, child=Text(text=f"{percent:g}%", font_size=13, strong=True)),
                ],
            )

        buttons = Column(
            cross_axis_align=CrossAxisAlignment.START,
            spacing=12,
            children=[
                Wrap(
                    spacing=10,
                    run_spacing=10,
                    children=[
                        Button(text="主要按钮", type="primary", on_click=log_click("主要按钮")),
                        Button(text="默认按钮", on_click=log_click("默认按钮")),
                        Button(text="虚线按钮", type="dashed", on_click=log_click("虚线按钮")),
                        Button(text="文字按钮", type="text", on_click=log_click("文字按钮")),
                        Button(text="链接按钮", type="link", on_click=log_click("链接按钮")),
                        Button(text="危险按钮", danger=True, on_click=log_click("危险按钮")),
                        Button(text="成功按钮", color="success", variant="solid", on_click=log_click("成功按钮")),
                        Button(
                            text="带图标",
                            type="primary",
                            variant="filled",
                            icon=Thunderbolt(size=15),
                            on_click=log_click("带图标"),
                        ),
                        Button(text="禁用按钮", disabled=True),
                    ],
                ),
                Wrap(
                    spacing=10,
                    run_spacing=10,
                    children=[
                        Button(text="小尺寸", size="small", on_click=log_click("小尺寸")),
                        Button(text="默认尺寸", size="medium", on_click=log_click("默认尺寸")),
                        Button(text="大尺寸", size="large", on_click=log_click("大尺寸")),
                        Button(text="胶囊按钮", type="primary", shape="round", on_click=log_click("胶囊按钮")),
                    ],
                ),
            ],
        )

        tags_badges = Wrap(
            spacing=18,
            run_spacing=14,
            children=[
                Tag(text="Primary", color="primary"),
                Tag(text="Success", color="success"),
                Tag(text="Warning", color="warning"),
                Tag(text="Error", color="danger"),
                Tag(text="Info", color="info"),
                Tag(text="Outlined", color="primary", variant="outlined"),
                Tag(text="可关闭", color="success", closable=True),
                Tag(text="可选中", color="primary", checkable=True, checked=True),
                Badge(count=5, child=Avatar(text="T", color="#1677ff")),
                Badge(dot=True, child=Avatar(text="G", color="#52c41a", shape="square")),
                Badge(count=120, overflow_count=99, child=Avatar(text="UI", color="#722ed1")),
                Badge(status="success", text="运行中"),
                Badge(status="processing", text="处理中"),
                Badge(status="warning", text="待处理"),
            ],
        )

        statistics = Row(
            children=[
                Expanded(child=Statistic(title="能力域", value=len(CAPABILITIES))),
                Expanded(child=Statistic(title="内置主题", value=2, suffix="套")),
                Expanded(child=Statistic(title="能力页面", value=len(CAPABILITIES) + 1)),
                Expanded(child=Statistic(title="演示完成度", value=99.2, precision=1, suffix="%")),
            ]
        )
        progresses = Column(
            spacing=12,
            children=[
                sample_progress("核心模块", 92),
                sample_progress("路由系统", 85),
                sample_progress("UI 组件库", 68),
            ],
        )

        collapse = Collapse(
            active_key=["reactive"],
            items=[
                CollapseItem(
                    label="响应式数据驱动",
                    key="reactive",
                    children=Text(
                        text="Signal 存状态、Memo 派生计算，组件自动订阅并只更新依赖它的节点。",
                        font_size=13,
                        color="secondary",
                        wrap=True,
                    ),
                ),
                CollapseItem(
                    label="四层设计令牌",
                    key="theme",
                    children=Text(
                        text="SeedTokens → Map → Alias → Component；组件只读取 Alias / Component 令牌。",
                        font_size=13,
                        color="secondary",
                        wrap=True,
                    ),
                ),
                CollapseItem(
                    label="窗口与日志浮层",
                    key="window",
                    children=Text(
                        text="一个 App 独占事件循环；日志卡片以 AnchoredPanel 浮层承载在主窗口内，不创建第二个窗口。",
                        font_size=13,
                        color="secondary",
                        wrap=True,
                    ),
                ),
            ],
            on_change=lambda keys: state.log(
                f"[展示] Collapse 展开: {', '.join(keys) or '(全部收起)'}", type="info"
            ),
        )

        tree = Tree(
            tree_data=[
                TreeNode(
                    title="基础组件",
                    key="basic",
                    children=[
                        TreeNode(title="Button 按钮", key="button"),
                        TreeNode(title="Icon 图标", key="icon"),
                        TreeNode(title="Text 文本", key="text"),
                    ],
                ),
                TreeNode(
                    title="数据展示",
                    key="data",
                    children=[
                        TreeNode(title="Table 表格", key="table"),
                        TreeNode(title="Tree 树", key="tree"),
                        TreeNode(title="Timeline 时间线", key="timeline"),
                    ],
                ),
                TreeNode(title="反馈状态", key="feedback", children=[TreeNode(title="Progress 进度", key="progress")]),
            ],
            selected_keys=["table"],
            expanded_keys=["basic", "data"],
        )
        timeline = Timeline(
            show_timestamp=True,
            items=[
                TimelineItem(title="设计令牌", content="Ant Design v6 默认视觉与四层设计令牌", timestamp="2026 Q2", color="primary"),
                TimelineItem(title="多窗口", content="App 多窗口运行时，窗口只是注册项", timestamp="2026 Q3", color="success"),
                TimelineItem(title="选择器", content="DatePicker(show_time) 对齐 antd 选择器", timestamp="2026 Q4", color="warning"),
                TimelineItem(title="无边框窗口", content="DragArea 事件期拖拽、无边框对齐 winit", timestamp="2026 Q4", color="info"),
            ],
        )

        table_rows = [
            {"key": "button", "component": "Button", "category": "通用", "feature": "语义类型 × 外观变体 × 尺寸 × 图标 × 加载", "adaptive": "令牌驱动"},
            {"key": "input", "component": "Input", "category": "表单", "feature": "校验、清除、密码可见切换、多行自适应高度", "adaptive": "令牌驱动"},
            {"key": "table", "component": "Table", "category": "数据展示", "feature": "虚拟滚动、固定列、排序、行选择、单元格编辑", "adaptive": "令牌驱动"},
            {"key": "chart", "component": "Chart", "category": "图表", "feature": "折线 / 柱状 / 饼图 / 环形 / 雷达等 8 种类型", "adaptive": "调色板"},
            {"key": "overlay", "component": "OverlayHost", "category": "浮层", "feature": "命名层、锚定定位、焦点陷阱、窗口级服务", "adaptive": "令牌驱动"},
        ]
        table = Table(
            columns=[
                TableColumn(data_index="component", title="组件", width=120),
                TableColumn(data_index="category", title="分类", width=96),
                TableColumn(data_index="feature", title="关键能力", width=430),
                TableColumn(data_index="adaptive", title="主题适配", width=110),
            ],
            data_source=table_rows,
            row_height=36,
            header_height=40,
            stripe=True,
        )

        content = Column(
            cross_axis_align=CrossAxisAlignment.STRETCH,
            spacing=16,
            children=[
                _page_title(
                    Skin,
                    "success",
                    "展示组件",
                    "基础展示层：Button / Tag / Badge / Avatar / Progress / Statistic / Collapse / Tree / Timeline / Table 等。",
                ),
                _card("Button 按钮", buttons, subtitle="语义类型 × 外观变体 × 三档尺寸，支持图标、加载态、禁用与危险操作；点击按钮可观察日志浮层卡片输出"),
                _card("Tag / Badge / Avatar", tags_badges, subtitle="语义色标签、可选 / 可关闭标签、计数与状态徽标、圆形 / 方形文字头像"),
                _card("Statistic / Progress", Column(cross_axis_align=CrossAxisAlignment.STRETCH, spacing=16, children=[statistics, progresses]), subtitle="统计数值与线性进度条；进度支持线形 / 环形 / 仪表盘与成功 / 异常状态"),
                _card("Collapse 折叠面板", collapse, subtitle="渐进式展开详情，支持手风琴、禁用面板与自定义展开图标"),
                Row(
                    cross_axis_align=CrossAxisAlignment.START,
                    children=[
                        Expanded(child=_card("Tree 树形控件", tree, subtitle="展开 / 选中 / 勾选 / 搜索 / 懒加载")),
                        SizedBox(width=16),
                        Expanded(child=_card("Timeline 时间线", timeline, subtitle="按时间轴呈现功能里程碑与事件")),
                    ],
                ),
                _card("Table 数据表格", table, subtitle="面向大数据量的虚拟滚动表格：固定列、排序、筛选、行选择、展开行、可编辑单元格"),
                _info_strip(
                    "同属展示层：Text / Icon / Svg / Image / Carousel / Descriptions / Divider / Empty / Upload / Badge 状态点，"
                    "以及数据驱动的 VirtualTable 系列能力。"
                ),
            ],
        )
        super().__init__(children=[_page_body(content)], spacing=0, **kwargs)


# ============================================================================
# 页面：表单组件
# ============================================================================


class FormPage(Column):
    """表单能力页：真实控件 + 保存 / 重置 + 日志回调。"""

    def __init__(self, state: DemoState, **kwargs: Any) -> None:
        self._state = state
        self._form_data: Dict[str, Any] = {
            "username": "",
            "city": None,
            "hobbies": [],
            "gender": "male",
            "notify": True,
            "volume": 60,
            "score": 3,
            "birthday": "",
            "permissions": ["read"],
        }

        self._username_input = Input(
            placeholder="请输入用户名...",
            allow_clear=True,
            on_change=self._on_username,
        )
        self._city_select = Select(
            options=[
                {"label": "北京", "value": "北京"},
                {"label": "上海", "value": "上海"},
                {"label": "广州", "value": "广州"},
                {"label": "深圳", "value": "深圳"},
                {"label": "杭州", "value": "杭州"},
            ],
            placeholder="请选择城市",
            on_change=self._on_city,
        )
        self._hobby_group = CheckboxGroup(
            value=[],
            show_select_all=True,
            on_change=self._on_hobbies,
            children=[
                Checkbox(text="阅读", value="阅读"),
                Checkbox(text="音乐", value="音乐"),
                Checkbox(text="运动", value="运动"),
                Checkbox(text="旅行", value="旅行"),
            ],
        )
        self._gender_group = RadioGroup(
            value="male",
            children=[
                Radio(text="男", value="male"),
                SizedBox(width=12),
                Radio(text="女", value="female"),
                SizedBox(width=12),
                Radio(text="保密（禁用）", value="secret", disabled=True),
            ],
            on_change=self._on_gender,
        )
        self._notify_switch = Switch(checked=True, text="启用通知", on_change=self._on_notify)
        self._volume_slider = Slider(
            value=60,
            min=0,
            max=100,
            step=5,
            show_value=True,
            on_change=self._on_volume,
        )
        self._score_rate = Rate(value=3, on_change=self._on_score)
        self._birthday_picker = DatePicker(placeholder="选择出生日期", on_change=self._on_birthday)
        self._permission_transfer = Transfer(
            data_source=[
                TransferItem("read", "查看权限"),
                TransferItem("write", "编辑权限"),
                TransferItem("delete", "删除权限"),
                TransferItem("admin", "管理权限", disabled=True),
                TransferItem("export", "导出权限"),
            ],
            target_keys=["read"],
            titles=("可选权限", "已选权限"),
            on_change=self._on_permissions,
        )

        def input_value(label: str, formatter: Any = None) -> Any:
            def handle(text: str) -> None:
                value = formatter(text) if formatter is not None else text
                self._log(label, value or "(空)")

            return handle

        inputs_card = _card(
            "Input 输入框",
            Column(
                cross_axis_align=CrossAxisAlignment.START,
                spacing=10,
                children=[
                    _field_row("用户名", SizedBox(width=300, child=self._username_input)),
                    _field_row(
                        "密码",
                        SizedBox(
                            width=300,
                            child=Input(
                                placeholder="请输入密码...",
                                type="password",
                                visibility_toggle=True,
                                on_change=input_value("密码输入", lambda text: "*" * len(text)),
                            ),
                        ),
                    ),
                    _field_row(
                        "备注",
                        SizedBox(
                            width=300,
                            child=Input(
                                placeholder="请输入多行备注...",
                                type="textarea",
                                auto_size={"min_rows": 2, "max_rows": 4},
                                on_change=input_value("备注输入", lambda text: f"{len(text)} 个字符"),
                            ),
                        ),
                    ),
                    _field_row(
                        "回车提交",
                        SizedBox(
                            width=300,
                            child=Input(
                                placeholder="输入后按 Enter 提交...",
                                on_press_enter=lambda event: self._log("回车提交", event.current_target.value),
                            ),
                        ),
                    ),
                ],
            ),
            subtitle="支持清除、密码可见切换、多行自适应高度、回车提交与各类校验状态",
        )

        select_card = _card(
            "Select 选择器",
            Column(
                cross_axis_align=CrossAxisAlignment.START,
                spacing=10,
                children=[
                    _field_row("城市", SizedBox(width=300, child=self._city_select)),
                    _field_row(
                        "可搜索",
                        SizedBox(
                            width=300,
                            child=Select(
                                options=[
                                    {"label": "北京", "value": "北京"},
                                    {"label": "上海", "value": "上海"},
                                    {"label": "广州", "value": "广州"},
                                    {"label": "深圳", "value": "深圳"},
                                    {"label": "杭州", "value": "杭州"},
                                    {"label": "南京", "value": "南京"},
                                    {"label": "成都", "value": "成都"},
                                    {"label": "武汉", "value": "武汉"},
                                ],
                                placeholder="输入关键字过滤城市...",
                                show_search=True,
                                on_change=lambda value, option=None: self._log("搜索选择", value),
                            ),
                        ),
                    ),
                ],
            ),
            subtitle="单选 / 多选 / 标签模式、可搜索过滤、可清除、分组选项与自定义选项渲染",
        )

        choice_card = _card(
            "Checkbox / Radio / Switch",
            Column(
                cross_axis_align=CrossAxisAlignment.START,
                spacing=12,
                children=[
                    Text(text="兴趣爱好（CheckboxGroup 自动管理全选 / 半选联动）", font_size=13, color="secondary"),
                    self._hobby_group,
                    Row(children=[Checkbox(text="禁用选项", checked=True, disabled=True)]),
                    Divider(),
                    Text(text="性别（RadioGroup）", font_size=13, color="secondary"),
                    self._gender_group,
                    Divider(),
                    Row(
                        cross_axis_align=CrossAxisAlignment.CENTER,
                        children=[
                            self._notify_switch,
                            SizedBox(width=24),
                            Switch(
                                checked=False,
                                text="声音提醒",
                                checked_children="开",
                                un_checked_children="关",
                                on_change=lambda value: self._log("声音提醒", "开启" if value else "关闭"),
                            ),
                            SizedBox(width=24),
                            Switch(checked=True, text="禁用开关", disabled=True),
                        ],
                    ),
                ],
            ),
            subtitle="布尔勾选、选项组、单选按钮组与开关；禁用态只禁交互、不覆盖语义色",
        )

        value_card = _card(
            "Slider / Rate 数值输入",
            Column(
                cross_axis_align=CrossAxisAlignment.START,
                spacing=10,
                children=[
                    Text(text="音量（0-100，步长 5）", font_size=13, color="secondary"),
                    self._volume_slider,
                    Text(text="评分", font_size=13, color="secondary"),
                    Row(
                        cross_axis_align=CrossAxisAlignment.CENTER,
                        children=[
                            Text(text="服务评分", font_size=13),
                            SizedBox(width=12),
                            self._score_rate,
                            SizedBox(width=24),
                            Text(text="半星评分", font_size=13),
                            SizedBox(width=12),
                            Rate(value=2.5, allow_half=True, on_change=lambda value: self._log("半星评分", f"{value} 星")),
                            SizedBox(width=24),
                            Text(text="只读", font_size=13),
                            SizedBox(width=12),
                            Rate(value=4, read_only=True),
                        ],
                    ),
                ],
            ),
            subtitle="滑块支持步长、刻度与区间；Rate 支持半星、只读、自定义数量与字符",
        )

        datetime_card = _card(
            "DatePicker / TimePicker",
            Column(
                cross_axis_align=CrossAxisAlignment.START,
                spacing=12,
                children=[
                    Row(
                        cross_axis_align=CrossAxisAlignment.CENTER,
                        children=[
                            SizedBox(width=86, child=Text(text="出生日期", font_size=14)),
                            SizedBox(width=210, child=self._birthday_picker),
                            SizedBox(width=20),
                            DatePicker(placeholder="禁用日期选择", disabled=True),
                        ],
                    ),
                    Row(
                        cross_axis_align=CrossAxisAlignment.CENTER,
                        children=[
                            SizedBox(width=86, child=Text(text="上班时间", font_size=14)),
                            TimePicker(value="09:00:00", on_change=lambda value: self._log("上班时间", value)),
                            SizedBox(width=24),
                            Text(text="会议时间", font_size=14),
                            SizedBox(width=12),
                            DatePicker(
                                show_time=True,
                                value="2024-06-15 14:30:00",
                                on_change=lambda value: self._log("会议时间", value),
                            ),
                        ],
                    ),
                ],
            ),
            subtitle="日期、时间、日期时间（show_time）面板，另有 Calendar / TimePanel / RangePicker",
        )

        transfer_card = _card(
            "Transfer 穿梭框",
            self._permission_transfer,
            subtitle="左右双列表穿梭选择，支持禁用项、标题与方向回调",
        )

        actions = Row(
            cross_axis_align=CrossAxisAlignment.CENTER,
            children=[
                Button(text="保存表单", type="primary", on_click=lambda event: self._save_form()),
                SizedBox(width=10),
                Button(text="重置表单", type="default", on_click=lambda event: self._reset_form()),
            ],
        )

        content = Column(
            cross_axis_align=CrossAxisAlignment.STRETCH,
            spacing=16,
            children=[
                _page_title(
                    Form,
                    "warning",
                    "表单组件",
                    "Input / Select / CheckboxGroup / RadioGroup / Switch / Slider / Rate / DatePicker / TimePicker / Transfer 全部可交互。",
                ),
                inputs_card,
                select_card,
                choice_card,
                value_card,
                datetime_card,
                transfer_card,
                actions,
                _info_strip(
                    "表单体系：Form / FormItem 支持 label_width=\"auto\" 自动最宽标签列、规则校验、依赖联动、"
                    "值收集与提交回调；完整全量示例见 examples/form/demo_form.py。"
                ),
            ],
        )
        super().__init__(children=[_page_body(content)], spacing=0, **kwargs)

    # -------------------- 回调 --------------------
    def _log(self, label: str, value: Any) -> None:
        self._state.log(f"[表单] {label}: {value}", type="info")

    def _on_username(self, text: str) -> None:
        self._form_data["username"] = text
        self._log("用户名", text or "(空)")

    def _on_city(self, value: Any, option: Any = None) -> None:
        self._form_data["city"] = value
        self._log("城市", value)

    def _on_gender(self, value: str) -> None:
        self._form_data["gender"] = value
        self._log("性别", value)

    def _on_notify(self, value: bool) -> None:
        self._form_data["notify"] = value
        self._log("启用通知", "开启" if value else "关闭")

    def _on_volume(self, value: float) -> None:
        self._form_data["volume"] = value
        self._log("音量", value)

    def _on_score(self, value: float) -> None:
        self._form_data["score"] = value
        self._log("服务评分", f"{value} 星")

    def _on_birthday(self, value: str) -> None:
        self._form_data["birthday"] = value
        self._log("出生日期", value)

    def _on_permissions(self, keys: List[str], direction: str, moved: List[str]) -> None:
        self._form_data["permissions"] = list(keys)
        self._log("权限变更", "、".join(keys) or "(无)")

    def _on_hobbies(self, values: List[str]) -> None:
        self._form_data["hobbies"] = list(values)
        self._log("爱好选择", "、".join(values) or "(无)")

    def _save_form(self) -> None:
        data = self._form_data
        self._state.log("[表单] 保存成功", bold=True, type="success")
        self._state.console.write(
            text=f"    用户名:{data['username'] or '(空)'} 城市:{data['city'] or '(未选)'} "
            f"爱好:{'、'.join(data['hobbies']) or '(无)'} 性别:{data['gender']}",
            type="default",
        )
        self._state.console.write(
            text=f"    通知:{'开' if data['notify'] else '关'} 音量:{data['volume']} "
            f"评分:{data['score']} 生日:{data['birthday'] or '(未选)'} "
            f"权限:{'、'.join(data['permissions']) or '(无)'}",
            type="default",
        )
        self._state._set_log_count(self._state.log_count() + 2)

    def _reset_form(self) -> None:
        self._form_data = {
            "username": "",
            "city": None,
            "hobbies": [],
            "gender": "male",
            "notify": True,
            "volume": 60,
            "score": 3,
            "birthday": "",
            "permissions": ["read"],
        }
        self._username_input.value = ""
        self._city_select.value = None
        self._hobby_group.value = []
        self._gender_group.value = "male"
        self._notify_switch.checked = True
        self._volume_slider.value = 60
        self._score_rate.value = 3
        self._birthday_picker.value = ""
        self._permission_transfer.value = ["read"]
        self.request_layout()
        self._state.log("[表单] 已重置为默认值", bold=True, type="warning")


# ============================================================================
# 页面：布局系统
# ============================================================================


class LayoutPage(Column):
    def __init__(self, state: DemoState, **kwargs: Any) -> None:
        self._state = state

        def flex_box(label: str, flex: int, tone: str) -> Expanded:
            return Expanded(
                flex=flex,
                child=_ThemedSurface(
                    bg=f"{tone}_bg",
                    radius=10,
                    height=54,
                    alignment="center",
                    padding=(8, 0, 8, 0),
                    child=Text(text=label, font_size=13, strong=True, color=tone),
                ),
            )

        def panel(label: str, detail: str) -> _ThemedSurface:
            return _ThemedSurface(
                bg="bg_layout",
                radius=8,
                alignment="center",
                padding=12,
                child=Column(
                    main_axis_align=MainAxisAlignment.CENTER,
                    cross_axis_align=CrossAxisAlignment.CENTER,
                    spacing=4,
                    children=[
                        Text(text=label, font_size=14, strong=True),
                        Text(text=detail, font_size=12, color="secondary"),
                    ],
                ),
            )

        tags = Wrap(
            spacing=8,
            run_spacing=8,
            children=[
                Tag(text=label, color=color)
                for label, color in [
                    ("响应式", "primary"),
                    ("自动换行", "success"),
                    ("run_spacing", "warning"),
                    ("跨轴对齐", "danger"),
                    ("标签流", "info"),
                    ("筛选条件", "primary"),
                    ("自适应宽度", "success"),
                    ("容器放不下就换行", "warning"),
                    ("WrapAlignment", "info"),
                ]
            ],
        )

        content = Column(
            cross_axis_align=CrossAxisAlignment.STRETCH,
            spacing=16,
            children=[
                _page_title(
                    Layout,
                    "primary",
                    "布局系统",
                    "Flutter 风格单次约束驱动：约束向下、尺寸向上、父组件决定位置；逻辑像素随 DPI 自动缩放。",
                ),
                _card(
                    "Row / Column / Expanded / Flexible",
                    Column(
                        cross_axis_align=CrossAxisAlignment.STRETCH,
                        spacing=10,
                        children=[
                            Row(
                                children=[
                                    flex_box("Expanded · flex=1", 1, "primary"),
                                    SizedBox(width=8),
                                    flex_box("flex=2", 2, "success"),
                                    SizedBox(width=8),
                                    flex_box("flex=1", 1, "warning"),
                                ]
                            ),
                            Text(
                                text="主轴按 flex 比例分配剩余空间；交叉轴支持 start / center / end / stretch。",
                                font_size=12,
                                color="secondary",
                                wrap=True,
                            ),
                        ],
                    ),
                    subtitle="弹性布局：Expanded 强制填充、Flexible 允许按内容收缩、Spacer 占位推开两端",
                ),
                _card("Wrap 自动换行", tags, subtitle="水平或垂直方向排布，空间不足自动折行，run_spacing 控制行间距"),
                _card(
                    "Splitter 可拖拽分栏",
                    Container(
                        height=150,
                        child=Container(
                            child=Splitter(
                                children=[
                                    SplitterPanel(
                                        default_size=190,
                                        min=120,
                                        max=320,
                                        collapsible=True,
                                        child=panel("面板 A", "default_size=190 · 可折叠"),
                                    ),
                                    SplitterPanel(child=panel("面板 B", "自动占据剩余空间")),
                                ]
                            )
                        ),
                    ),
                    subtitle="按住中间分隔条拖动调整比例；悬停可显示折叠按钮，尺寸变化回调可联动布局",
                ),
                _info_strip(
                    "更多布局能力：Container / SizedBox / Padding / Align / Center / Stack / Positioned / GridView / "
                    "ScrollView / ListView / Scrollbar / LayoutBuilder / MediaQuery；本页内容本身由 ListView 承载滚动。"
                ),
            ],
        )
        super().__init__(children=[_page_body(content)], spacing=0, **kwargs)


# ============================================================================
# 页面：图表
# ============================================================================


class ChartPage(Column):
    def __init__(self, state: DemoState, **kwargs: Any) -> None:
        self._state = state
        theme = theme_manager.current_theme

        line_chart = Chart(
            type=CHART_LINE,
            data=[12, 20, 15, 28, 23, 36, 31],
            labels=["周一", "周二", "周三", "周四", "周五", "周六", "周日"],
            smooth=True,
            fill=True,
            show_values=False,
        )
        bar_chart = Chart(
            type=CHART_BAR,
            data=[86, 72, 94, 65, 78],
            labels=["布局", "展示", "表单", "反馈", "图表"],
            show_values=True,
            bar_radius=4,
        )
        doughnut_chart = Chart(
            type=CHART_DOUGHNUT,
            data=[35, 25, 20, 12, 8],
            labels=["布局", "展示", "表单", "导航", "其他"],
            inner_radius_ratio=0.58,
        )
        radar_chart = Chart(
            type=CHART_RADAR,
            datasets=[
                {"label": "桌面端", "data": [90, 70, 85, 60, 80], "color": theme.primary},
                {"label": "移动端", "data": [65, 85, 70, 90, 60], "color": theme.success},
            ],
            labels=["布局", "展示", "表单", "反馈", "性能"],
        )

        def chart_row(chart: Chart) -> Row:
            return Row(children=[Expanded(child=chart)])

        content = Column(
            cross_axis_align=CrossAxisAlignment.STRETCH,
            spacing=16,
            children=[
                _page_title(
                    BarChart,
                    "primary",
                    "图表",
                    "纯 Python 绘制的数据可视化：折线、面积、柱状、饼图、环形、雷达、极坐标面积、散点、气泡共 8 种类型。",
                ),
                _card(
                    "折线图 Line · 平滑 + 面积填充",
                    chart_row(line_chart),
                    subtitle="Chart(type=\"line\", data=[...], labels=[...], smooth=True, fill=True)：悬停可查看数据点提示",
                ),
                Row(
                    cross_axis_align=CrossAxisAlignment.START,
                    children=[
                        Expanded(
                            child=_card(
                                "柱状图 Bar",
                                chart_row(bar_chart),
                                subtitle="柱状图支持圆角、数值标注与堆叠",
                            )
                        ),
                        SizedBox(width=16),
                        Expanded(
                            child=_card(
                                "环形图 Doughnut",
                                chart_row(doughnut_chart),
                                subtitle="饼图 / 环形图支持内径比例与百分比",
                            )
                        ),
                    ],
                ),
                _card(
                    "雷达图 Radar · 多数据集对比",
                    chart_row(radar_chart),
                    subtitle="datasets 支持多组数据与独立颜色；图表自动跟随主题背景与文字颜色",
                ),
                _info_strip(
                    "Chart 还支持：pie / polarArea / scatter / bubble，以及 legend、tooltip、参考线、堆叠、"
                    "空态 / 加载 / 错误重试；完整参数示例见 examples/chart/demo_chart.py。"
                ),
            ],
        )
        super().__init__(children=[_page_body(content)], spacing=0, **kwargs)


# ============================================================================
# 页面：主题与动效
# ============================================================================


class ThemePage(Column):
    def __init__(self, state: DemoState, **kwargs: Any) -> None:
        self._state = state
        self._motion, self._set_motion = create_signal(motion_tier().value)

        def stage(title: str, caption: str, tone: str) -> _ThemedSurface:
            return _ThemedSurface(
                bg=f"{tone}_bg",
                radius=10,
                padding=12,
                child=Column(
                    main_axis_align=MainAxisAlignment.CENTER,
                    cross_axis_align=CrossAxisAlignment.CENTER,
                    spacing=4,
                    children=[
                        Text(text=title, font_size=13, strong=True, color=tone),
                        Text(text=caption, font_size=12, color="secondary", wrap=True),
                    ],
                ),
            )

        def arrow() -> Padding:
            return Padding(padding=(6, 0, 6, 0), child=Text(text="→", font_size=16, color="secondary"))

        def swatch(token: str) -> Column:
            return Column(
                cross_axis_align=CrossAxisAlignment.START,
                spacing=4,
                children=[
                    _ThemedSurface(bg=token, radius=8, width=52, height=34, border="border", border_width=1),
                    Text(text=token, font_size=11, color="secondary"),
                ],
            )

        tokens = [
            "primary",
            "success",
            "warning",
            "error",
            "info",
            "primary_bg",
            "success_bg",
            "warning_bg",
            "error_bg",
            "text",
            "text_secondary",
            "border",
            "bg_layout",
            "bg_container",
            "bg_code",
        ]

        theme_card = _card(
            "实时亮 / 暗主题",
            Row(
                cross_axis_align=CrossAxisAlignment.CENTER,
                children=[
                    Switch(checked=state.dark_mode, on_change=state.set_dark),
                    SizedBox(width=10),
                    Text(
                        text=create_memo(
                            lambda: "当前主题：暗色 dark" if state.dark_mode() else "当前主题：亮色 light"
                        ),
                        font_size=14,
                        strong=True,
                    ),
                    SizedBox(width=16),
                    Button(text="切换亮 / 暗主题", type="primary", variant="filled", on_click=state.toggle_theme),
                    SizedBox(width=12),
                    Text(
                        text="与标题栏的月亮 / 太阳按钮同源，切换后主窗口与日志浮层卡片即时重绘。",
                        font_size=12,
                        color="secondary",
                    ),
                ],
            ),
            subtitle="内置 light / dark 两套主题（另有 register 自定义主题与 compact 紧凑密度）；所有颜色来自设计令牌",
        )

        swatch_card = _card(
            "颜色令牌 Color Tokens",
            Wrap(spacing=12, run_spacing=12, children=[swatch(token) for token in tokens]),
            subtitle="组件只读 Alias / Component 令牌；切换主题时色块实时变化，页面无需重建取值",
        )

        layers_card = _card(
            "四层设计令牌模型",
            Row(
                cross_axis_align=CrossAxisAlignment.STRETCH,
                children=[
                    Expanded(child=stage("SeedTokens", "种子变量：品牌色、圆角、字号、间距、控件高度", "primary")),
                    arrow(),
                    Expanded(child=stage("Map 梯度", "由种子派生 1-10 阶色板与中性梯度", "success")),
                    arrow(),
                    Expanded(child=stage("Alias 语义", "primary / success / bg_container / text_secondary 等语义令牌", "warning")),
                    arrow(),
                    Expanded(child=stage("Component 组件", "组件级 token schema，可逐项覆盖颜色与尺寸", "error")),
                ],
            ),
            subtitle="SeedTokens → Map → Alias → Component：支持 Theme(seeds) 注册新主题与 components 组件级覆盖",
        )

        motion_card = _card(
            "动效策略 MotionTier",
            Row(
                cross_axis_align=CrossAxisAlignment.CENTER,
                children=[
                    Text(text="动效档位", font_size=14),
                    SizedBox(width=12),
                    Segmented(
                        options=[
                            SegmentedOption("完整 full", "full"),
                            SegmentedOption("减弱 reduced", "reduced"),
                            SegmentedOption("关闭 off", "off"),
                        ],
                        value=self._motion,
                        on_change=self._on_motion_change,
                    ),
                    SizedBox(width=16),
                    Text(
                        text=create_memo(lambda: f"当前策略：{self._motion()}"),
                        font_size=13,
                        color="secondary",
                    ),
                ],
            ),
            subtitle="统一动效开关 / 时长 / 缓动曲线：full 完整动效、reduced 仅保留必要状态动效、off 全部即时落位；默认尊重系统 reduced-motion",
        )

        content = Column(
            cross_axis_align=CrossAxisAlignment.STRETCH,
            spacing=16,
            children=[
                _page_title(
                    BgColors,
                    "warning",
                    "主题与动效",
                    "Ant Design v6 设计语言：四层设计令牌驱动颜色、圆角、间距与字阶，亮暗主题与三档动效策略实时切换。",
                ),
                theme_card,
                swatch_card,
                layers_card,
                motion_card,
            ],
        )
        super().__init__(children=[_page_body(content)], spacing=0, **kwargs)

    def _on_motion_change(self, value: Any) -> None:
        self._set_motion(str(value))
        set_motion_tier(str(value))
        self._state.log(f"[动效] 策略已切换为：{value}", type="info")


# ============================================================================
# 页面：响应式与核心机制
# ============================================================================


class CorePage(Column):
    def __init__(self, state: DemoState, **kwargs: Any) -> None:
        self._state = state
        self._count, self._set_count = create_signal(0)
        self._items, self._set_items = create_signal(["布局", "展示", "表单"])
        double = create_memo(lambda: self._count() * 2)
        self._summary = create_memo(lambda: f"count = {self._count()}     double = count × 2 = {double()}")
        self._empty = create_memo(lambda: len(self._items()) == 0)

        counter_card = _card(
            "Signal / Memo · 细粒度响应式",
            Column(
                cross_axis_align=CrossAxisAlignment.START,
                spacing=12,
                children=[
                    Text(text=self._summary, font_size=17, strong=True),
                    Row(
                        cross_axis_align=CrossAxisAlignment.CENTER,
                        children=[
                            Button(text="-1", on_click=self._dec_count),
                            SizedBox(width=8),
                            Button(text="+1", type="primary", on_click=self._inc_count),
                            SizedBox(width=8),
                            Button(text="重置", on_click=self._reset_count),
                            SizedBox(width=14),
                            Text(text="count 是 Signal，double 是 Memo；点击按钮只更新依赖它们的文本节点。", font_size=12, color="secondary"),
                        ],
                    ),
                ],
            ),
            subtitle="SolidJS 风格函数式 API：create_signal / create_memo / create_effect / create_store / batch / untrack；组件直接绑定 getter 自动订阅",
        )

        def render_tag(item: str, index: int) -> Tag:
            colors = ["primary", "success", "warning", "danger", "info"]
            return Tag(text=f"{index + 1}. {item}", color=colors[index % len(colors)])

        list_card = _card(
            "For / Show · 声明式控制流",
            Column(
                cross_axis_align=CrossAxisAlignment.START,
                spacing=12,
                children=[
                    Row(
                        cross_axis_align=CrossAxisAlignment.CENTER,
                        children=[
                            Button(text="添加能力项", type="primary", variant="filled", on_click=self._add_item),
                            SizedBox(width=8),
                            Button(text="清空列表", on_click=self._clear_items),
                            SizedBox(width=14),
                            Text(
                                text=create_memo(lambda: f"当前共 {len(self._items())} 项"),
                                font_size=13,
                                color="secondary",
                            ),
                        ],
                    ),
                    Column(
                        cross_axis_align=CrossAxisAlignment.START,
                        spacing=8,
                        children=[
                            For(each=self._items, builder=render_tag),
                            Show(
                                when=self._empty,
                                builder=lambda: Text(
                                    text="列表为空：Show 条件渲染的空态占位",
                                    font_size=13,
                                    color="secondary",
                                ),
                            ),
                        ],
                    ),
                ],
            ),
            subtitle="For 按 key 复用行、Show 条件渲染；另有 Index / Switch+Match / ErrorBoundary / Provider / ThemeScope",
        )

        runtime_card = _card(
            "运行时能力 Runtime",
            Wrap(
                spacing=8,
                run_spacing=8,
                children=[
                    Tag(text="Router 路由 / 守卫 / 历史", color="primary"),
                    Tag(text="生命周期 before_mount / on_mount / on_unmount", color="success"),
                    Tag(text="TimerManager 定时器", color="warning"),
                    Tag(text="run_in_background 后台任务", color="danger"),
                    Tag(text="Shortcuts / Command 快捷键", color="info"),
                    Tag(text="Store / Selector / Context", color="primary"),
                    Tag(text="FocusManager 焦点与 Tab 顺序", color="success"),
                    Tag(text="ErrorBoundary / ThemeScope", color="warning"),
                    Tag(text="事件三阶段 捕获 → 目标 → 冒泡", color="info"),
                ],
            ),
            subtitle="本演示自身就在使用 Router / Signal / App / OverlayHost / 主题监听：切换左侧菜单由路由驱动页面，按钮操作实时写入日志浮层",
        )

        content = Column(
            cross_axis_align=CrossAxisAlignment.STRETCH,
            spacing=16,
            children=[
                _page_title(
                    Thunderbolt,
                    "info",
                    "响应式与核心机制",
                    "SolidJS 风格细粒度响应式 + 声明式控制流 + 路由 / 生命周期 / 定时 / 后台任务 / 快捷键等核心运行时能力。",
                ),
                counter_card,
                list_card,
                runtime_card,
                _info_strip(
                    "更多核心示例：examples/core/demo_reactive.py（响应式全家桶）、demo_store.py（细粒度 Store）、"
                    "demo_router.py、demo_lifecycle.py、demo_animation_*.py、demo_background.py、demo_shortcuts.py。"
                ),
            ],
        )
        super().__init__(children=[_page_body(content)], spacing=0, **kwargs)

    def _inc_count(self, event: Any = None) -> None:
        self._set_count(self._count() + 1)
        self._state.log(f"[响应式] count → {self._count()}，double → {self._count() * 2}", type="info")

    def _dec_count(self, event: Any = None) -> None:
        self._set_count(self._count() - 1)
        self._state.log(f"[响应式] count → {self._count()}，double → {self._count() * 2}", type="info")

    def _reset_count(self, event: Any = None) -> None:
        self._set_count(0)
        self._state.log("[响应式] count 已重置为 0", type="warning")

    def _add_item(self, event: Any = None) -> None:
        pool = ["导航", "反馈", "图表", "主题", "动效", "多窗口", "快捷键", "后台任务"]
        current = list(self._items())
        remaining = [name for name in pool if name not in current]
        new_item = remaining[0] if remaining else f"能力 {len(current) + 1}"
        self._set_items(current + [new_item])
        self._state.log(f"[控制流] For 列表新增：{new_item}（共 {len(current) + 1} 项）", type="success")

    def _clear_items(self, event: Any = None) -> None:
        self._set_items([])
        self._state.log("[控制流] 列表已清空，Show 渲染空态占位", type="warning")


# ============================================================================
# 页面：窗口与平台
# ============================================================================


class WindowPage(Column):
    def __init__(self, state: DemoState, **kwargs: Any) -> None:
        self._state = state
        self._status = create_memo(self._status_text)

        chrome_card = _card(
            "无边框窗口 · 自绘标题栏",
            Column(
                cross_axis_align=CrossAxisAlignment.START,
                spacing=12,
                children=[
                    Text(
                        text="主窗口使用 Window(title_bar=False, frame=True, corner_radius=0)：系统标题栏不绘制，"
                        "保留系统缩放与贴边分屏，程序外框为直角；标题栏内容完全由 Row / Button / Text / 图标自绘。",
                        font_size=13,
                        color="secondary",
                        wrap=True,
                    ),
                    Text(
                        text="DragArea 采用事件期拖拽：按住标题栏空白处拖动窗口，双击最大化 / 还原；"
                        "拖拽阈值 + 子组件守卫保证按钮照常响应，盖在标题栏上的浮层也不会被吞掉事件。",
                        font_size=13,
                        color="secondary",
                        wrap=True,
                    ),
                    Row(
                        cross_axis_align=CrossAxisAlignment.CENTER,
                        children=[
                            Button(text="最小化", icon=Minus(size=14), on_click=state.minimize),
                            SizedBox(width=8),
                            state._register_max_button(
                                Button(
                                    text="最大化 / 还原",
                                    type="primary",
                                    icon=_window_toggle_icon(
                                        state.main_window is not None and state.main_window.is_maximized(), size=14
                                    ),
                                    on_click=state.toggle_maximize,
                                )
                            ),
                            SizedBox(width=8),
                            Button(text="关闭窗口", danger=True, on_click=state.request_close),
                        ],
                    ),
                ],
            ),
            subtitle="标题栏按钮：主题切换（月亮 / 太阳）、日志浮层开关、最小化、最大化 / 还原、关闭",
        )

        multi_window_card = _card(
            "App 运行时 · 日志浮层卡片",
            Column(
                cross_axis_align=CrossAxisAlignment.START,
                spacing=12,
                children=[
                    Text(text=self._status, font_size=14, strong=True),
                    Text(
                        text="一个 App 独占唯一 EventLoop；日志浮层卡片（LogCard）是主窗口内的 AnchoredPanel，"
                        "锚定在标题栏下方，不创建第二个顶层窗口；共享同一个 Console 日志缓冲，隐藏期间仍持续收集；"
                        "标题栏「日志」按钮、这里以及反馈页都可以切换它的显示与隐藏。",
                        font_size=13,
                        color="secondary",
                        wrap=True,
                    ),
                    Row(
                        cross_axis_align=CrossAxisAlignment.CENTER,
                        children=[
                            Button(
                                text="显示 / 隐藏日志浮层",
                                type="primary",
                                icon=ConsoleSql(size=15),
                                on_click=state.toggle_log,
                            ),
                            SizedBox(width=8),
                            Button(text="清空日志", on_click=state.clear_log),
                        ],
                    ),
                ],
            ),
            subtitle="日志浮层是标题栏下方的紧凑悬浮卡片：可拖动、不遮挡主界面操作、隐藏复用；主窗口关闭时由 App.quit() 统一退出",
        )

        platform_card = _card(
            "原生平台能力",
            Wrap(
                spacing=8,
                run_spacing=8,
                children=[
                    Tag(text="Win32 原生窗口", color="primary"),
                    Tag(text="Direct2D 硬件加速", color="success"),
                    Tag(text="DirectComposition 分层合成", color="warning"),
                    Tag(text="Headless 可测试后端", color="danger"),
                    Tag(text="DPI 感知与逻辑像素", color="info"),
                    Tag(text="Aero Snap / 系统投影", color="primary"),
                    Tag(text="IME 输入法组合", color="success"),
                    Tag(text="剪贴板与系统对话框", color="warning"),
                    Tag(text="系统托盘与任务栏进度", color="danger"),
                    Tag(text="文件拖放 OLE DropTarget", color="info"),
                    Tag(text="快捷键 / 命令系统", color="primary"),
                    Tag(text="FrameClock 垂直同步帧调度", color="success"),
                ],
            ),
            subtitle="平台仅负责将 OS API 翻译为统一 Event 交给 Window；UI 与渲染后端解耦，新后端经一致性测试接入",
        )

        content = Column(
            cross_axis_align=CrossAxisAlignment.STRETCH,
            spacing=16,
            children=[
                _page_title(
                    Desktop,
                    "success",
                    "窗口与平台",
                    "这一页解释本演示的外壳本身：无边框自绘标题栏、DragArea 事件期拖拽、App 运行时与标题栏下方的日志浮层卡片。",
                ),
                chrome_card,
                multi_window_card,
                platform_card,
                _info_strip(
                    "相关示例：examples/platform/demo_window.py（窗口特性 / 无边框四组合 / 拖拽）、"
                    "demo_multi_window.py（多窗口共享状态）、demo_rendering.py、demo_system.py。"
                ),
            ],
        )
        super().__init__(children=[_page_body(content)], spacing=0, **kwargs)

    def _status_text(self) -> str:
        state = self._state
        visible = "显示中" if state.log_visible() else "已隐藏"
        app = state.app
        windows = len(app.windows) if app is not None else 1
        return f"日志浮层：{visible} · 已记录 {state.log_count()} 条日志 · App 已登记窗口：{windows} 个"


# ============================================================================
# 外壳：自绘标题栏、侧边导航、主窗口与日志浮层卡片
# ============================================================================


PAGE_CLASSES: Dict[str, Any] = {
    "/": OverviewPage,
    "/layout": LayoutPage,
    "/display": DisplayPage,
    "/form": FormPage,
    "/navigation": NavigationPage,
    "/feedback": FeedbackPage,
    "/chart": ChartPage,
    "/theme": ThemePage,
    "/core": CorePage,
    "/window": WindowPage,
}


def _build_titlebar(state: DemoState) -> DragArea:
    """无边框主窗口的自绘标题栏：品牌区 + 主题 / 日志 / 窗口控制按钮。

    外层 ``DragArea`` 使用事件期拖拽：空白处按住拖动窗口、双击最大化 / 还原；
    按钮等指针交互子组件由 DragArea 自动放行，照常接收点击。
    """
    dark = theme_manager.current_theme.is_dark
    theme_button = Button(
        text="",
        type="text",
        icon=Sun(size=16) if dark else Moon(size=16),
        on_click=state.toggle_theme,
    )
    log_button = Button(
        text="日志",
        icon=FileText(size=15),
        type="text",
        on_click=state.toggle_log,
    )
    state._theme_button = theme_button
    state._log_button = log_button
    max_button = state._register_max_button(
        Button(
            text="",
            id="window-maximize-button",
            type="text",
            icon=_window_toggle_icon(state.main_window is not None and state.main_window.is_maximized(), size=14),
            on_click=state.toggle_maximize,
        )
    )

    brand = Row(
        cross_axis_align=CrossAxisAlignment.CENTER,
        children=[
            _ThemedSurface(
                gradient_tokens=("primary", "primary_hover"),
                radius=8,
                width=30,
                height=30,
                alignment="center",
                child=Thunderbolt(size=17, color="#ffffff"),
            ),
            SizedBox(width=9),
            Text(text="Tiny GUI", font_size=16, strong=True),
            SizedBox(width=10),
            Text(text="能力全景 · 交互式综合演示", font_size=13, color="secondary"),
        ],
    )

    controls = Row(
        cross_axis_align=CrossAxisAlignment.CENTER,
        children=[
            theme_button,
            SizedBox(width=2),
            log_button,
            SizedBox(width=8),
            _ThemedSurface(bg="border", width=1, height=18),
            SizedBox(width=6),
            Button(text="", type="text", icon=Minus(size=15), on_click=state.minimize),
            SizedBox(width=2),
            max_button,
            SizedBox(width=2),
            Button(text="", type="text", icon=Close(size=14), on_click=state.request_close),
        ],
    )

    return DragArea(
        child=_ThemedSurface(
            bg="bg_container",
            height=48,
            padding=(14, 0, 8, 0),
            child=Row(
                main_axis_align=MainAxisAlignment.SPACE_BETWEEN,
                cross_axis_align=CrossAxisAlignment.CENTER,
                children=[brand, controls],
            ),
        )
    )


def _build_main_window(state: DemoState, app: Optional[App] = None) -> Window:
    router = Router()
    state.router = router
    # 页面切换过渡：旧页向左退场、新页从右侧进入（back 自动反向）；只影响路由视图，
    # 标题栏与左侧菜单保持静止。动效档位 reduced / off 时由 RouterView 自动降级为同步替换。
    router_view = RouterView(transition="slide_left")

    def on_navigate(record: Any) -> None:
        state.log(f"[路由] 切换 → {record.path}", bold=True, type="primary")
        router_view.update_route(record)

    router.on_navigate(on_navigate)
    router.add_route("/", lambda: OverviewPage(state), name="overview")
    for capability in CAPABILITIES:
        route_path = capability["path"]
        route_name = capability["key"]
        router.add_route(
            route_path,
            lambda path=route_path: PAGE_CLASSES[path](state),
            name=route_name,
        )

    menu_items = [MenuItem("/", "功能总览", icon=Appstore(size=16))]
    for capability in CAPABILITIES:
        menu_items.append(
            MenuItem(capability["path"], capability["title"], icon=capability["icon"](size=16))
        )
    menu = Menu(
        items=menu_items,
        mode=MenuMode.INLINE,
        selected_keys=["/"],
        on_select=lambda info: router.push(info["key"]),
    )
    router.bind_active_key(menu, attr="selected_keys")

    sidebar = _ThemedSurface(
        bg="bg_layout",
        width=214,
        child=Column(
            cross_axis_align=CrossAxisAlignment.STRETCH,
            spacing=0,
            children=[
                Padding(
                    padding=(16, 16, 16, 8),
                    child=Text(text="能力导航", font_size=12, strong=True, color="secondary"),
                ),
                Expanded(child=Padding(padding=(8, 0, 8, 8), child=menu)),
                Padding(
                    padding=(16, 0, 16, 14),
                    child=Text(
                        text="当前路由高亮由 Router 自动同步；点击条目或首页卡片进入对应能力页。",
                        font_size=11,
                        color="secondary",
                        wrap=True,
                    ),
                ),
            ],
        ),
    )
    titlebar = _build_titlebar(state)
    body = Row(
        spacing=0,
        children=[
            sidebar,
            Expanded(child=_ThemedSurface(bg="bg_layout", child=router_view)),
        ],
    )
    root = _ThemedSurface(
        bg="bg_layout",
        child=Column(
            cross_axis_align=CrossAxisAlignment.STRETCH,
            spacing=0,
            children=[
                titlebar,
                Expanded(child=body),
            ],
        ),
    )

    window_kwargs: Dict[str, Any] = {
        "title": WINDOW_TITLE,
        "width": MAIN_WIDTH,
        "height": MAIN_HEIGHT,
        "x": MAIN_X,
        "y": MAIN_Y,
        "title_bar": False,
        "frame": True,
        "corner_radius": 0,
        "router": router,
        "child": root,
    }
    window = _DemoWindow(demo_state=state, app=app, **window_kwargs)
    state.log_card = LogCard(titlebar, state, state.hide_log)
    window.add_child(state.log_card)
    window.demo_state = state  # type: ignore[attr-defined]
    state.main_window = window
    state._sync_log_chrome()
    state._sync_theme_chrome()

    state.log("Tiny GUI 能力全景演示已启动", bold=True, type="primary")
    state.log("  无边框窗口 + 自绘标题栏 · 日志浮层卡片 · 实时亮 / 暗主题", type="info")
    state.log("  首页能力地图 / 左侧菜单 / 标题栏「日志」按钮均可交互", type="info")
    router.push("/")
    return window


def create_demo_window() -> Window:
    """单窗口工厂（示例冒烟 / 嵌入使用）：返回带完整能力页的自绘标题栏主窗口。

    该入口不创建 App，便于 ``HeadlessRunner`` 无头驱动；日志浮层卡片仍可在主窗口内
    通过标题栏「日志」按钮开合。完整运行请使用 ``create_demo_runtime().run()``
    （即 ``python examples/demo_complete.py``）。
    """
    state = DemoState()
    return _build_main_window(state, app=None)


def create_app() -> Window:
    """兼容旧入口：等价于 :func:`create_demo_window`（历史上返回主 Window）。"""
    return create_demo_window()


def main() -> None:
    runtime = create_demo_runtime()
    runtime.run()


def _print_banner() -> None:
    print("=" * 72)
    print("Tiny GUI 能力全景演示 - 9 大能力域统一组织")
    print("=" * 72)
    print("能力页面：")
    for index, capability in enumerate(CAPABILITIES, start=1):
        print(f"  {index}. {capability['title']} - {capability['desc']}")
    print("界面特性：")
    print("  - 无边框主窗口 + 自绘标题栏（DragArea 拖动 / 双击最大化）")
    print("  - 标题栏「日志」按钮切换日志浮层卡片的显示与隐藏（可拖动）")
    print("  - 标题栏主题按钮实时切换亮色 / 暗色主题")
    print("  - 左侧菜单 / 首页能力卡片进入各能力域交互演示")
    print("=" * 72)


if __name__ == "__main__":
    _print_banner()
    main()
