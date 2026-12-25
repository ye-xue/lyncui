"""
Chart 图表组件
参考 Chart.js 的接口设计，提供统一的图表入口
"""

import math
from typing import Any, Callable, Dict, List, Optional, Tuple, Union, cast

from ...core import Color, Event, Font, Rect
from ...core.events import EventType
from ...core.text_utils import estimate_text_width
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._color import ColorLike, coerce_color, coerce_color_list
from .._component_tokens import chart_colors
from .._empty_state import EMPTY_DESCRIPTION, create_empty_view, create_error_view, create_loading_view
from .._metrics import chart_metrics, resolve_component_tokens
from .._semantic_colors import make_variants
from ..attributes import color_attr, reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ChartIndexAxis, ChartType
from ..feedback.tooltip import Tooltip

CHART_LINE = ChartType.LINE
CHART_BAR = ChartType.BAR
CHART_PIE = ChartType.PIE
CHART_DOUGHNUT = ChartType.DOUGHNUT
CHART_RADAR = ChartType.RADAR
CHART_POLAR_AREA = ChartType.POLAR_AREA
CHART_SCATTER = ChartType.SCATTER
CHART_BUBBLE = ChartType.BUBBLE

# 系列标记形状（F-CHART-18 可访问性：颜色不是唯一系列区分通道）。
# 按系列索引循环；series 0 = circle 与既有数据点样式完全一致（默认少系列图表零视觉变化）。
_SERIES_SYMBOLS: Tuple[str, ...] = ("circle", "square", "triangle", "diamond")

# 形状标记适用的点类图表：折线 / 雷达 / 散点（柱状 / 饼图 / 气泡保留各自既有编码）。
_SYMBOL_CHART_TYPES = (ChartType.LINE, ChartType.RADAR, ChartType.SCATTER)

#: 数值标签碰撞抽稀的包围盒外扩（光学微调：让相邻标签留出呼吸空间，不参与布局）。
_VALUE_LABEL_PADDING = 2.0


class Chart(Component):
    """统一图表组件（参考 Chart.js 接口设计）。

    数据驱动组件在无数据 / 加载中 / 加载失败时给出明确状态（GUIDE_design §3.4）：
    空数据默认显示「暂无数据」空态（可用 ``empty`` 自定义），``loading=True``
    显示居中 Spin，``error`` 非 None 显示 Alert + 可选「重试」按钮。状态优先级
    ``loading > error > empty``；状态视图是图表子组件，激活期间保留 title /
    subtitle 上下文并跳过 plot / legend / axes 绘制与 hover tooltip。
    """

    DEFAULT_WIDTH = 400
    DEFAULT_HEIGHT = 250
    #: 响应式降级阈值（GUIDE_design §3.6 / §4.1 P1）：设计上的最小可读尺寸。
    #: 可用空间低于该阈值时隐藏图例并进一步抽稀轴标签；布局仍严格服从父约束
    #: （约束是唯一出口，AGENTS §5 / §19），空间更小时继续缩但保持内容可辨。
    MIN_WIDTH = 280
    MIN_HEIGHT = 200

    # 三态种类（内部状态视图标识；公开面只有 empty / show_empty / loading / error）
    _STATE_LOADING = "loading"
    _STATE_ERROR = "error"
    _STATE_EMPTY = "empty"

    # 三态手写 property 存储字段（先声明类型：property 位于 __init__ 之前）
    _empty: Optional[Component]
    _show_empty: bool
    _loading: bool
    _error: Optional[str]
    _on_retry: Optional[Callable[[Event], None]]
    _state_view: Optional[Component]
    _state_view_key: Optional[Tuple[Any, ...]]

    # ==================== 属性 ====================

    # ── 声明式属性（reactive_attr）──
    type = reactive_attr(default=ChartType.LINE, invalidates="layout", enum=ChartType)
    fill = reactive_attr(default=False, invalidates="repaint")
    smooth = reactive_attr(default=False, invalidates="repaint")
    show_dots = reactive_attr(default=True, invalidates="repaint")
    series_symbols = reactive_attr(default=True, invalidates="repaint")
    show_values = reactive_attr(default=False, invalidates="repaint")
    show_grid = reactive_attr(default=True, invalidates="repaint")
    show_labels = reactive_attr(default=True, invalidates="repaint")
    show_percent = reactive_attr(default=True, invalidates="repaint")
    line_width: float = reactive_attr(default=2.0, invalidates="repaint")
    inner_radius_ratio: float = reactive_attr(default=0.5, invalidates="repaint")
    grid_color: Optional[Color] = color_attr(default=None)
    tooltip = reactive_attr(default=True, invalidates="repaint")
    legend = reactive_attr(default=True, invalidates="repaint")
    background_color: Optional[Color] = color_attr(default=None)
    # 挖空区域（环形中心 / 数据点内芯）所在父表面；None 时按 background_color /
    # Chart token background（bg_layout）派生。放在 Card 等容器上时显式传 bg_container。
    surface_color: Optional[Color] = color_attr(default=None)
    stacked = reactive_attr(default=False, invalidates="repaint")
    index_axis = reactive_attr(
        default=ChartIndexAxis.X, invalidates="repaint", enum=ChartIndexAxis
    )

    # disabled 保留手写 property：重写以清理残留 hover / tooltip 状态（P1-B 闸门）。

    @property
    def disabled(self) -> bool:
        """是否禁用（唯一公开禁用状态源）。

        ``disabled`` 只禁交互（hover 命中 / tooltip / 点击回调），不覆盖语义色：
        数据、坐标轴、图例、标题等静态内容照常按主题色绘制（AGENTS §6）。
        """
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        normalized = bool(value)
        if self._disabled == normalized:
            return
        self._disabled = normalized
        if normalized and hasattr(self, "_hover_point"):
            # 悬停期间被程序置为 disabled：立即收起 tooltip 并清掉高亮残留
            self._clear_hover_state()
            self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    # data/datasets/colors/title 等保留手写 property：含数据集重建 / 默认配色 / 空值归一化逻辑
    @property
    def data(self) -> Optional[List]:
        return self._data

    @data.setter
    def data(self, val: Optional[List]):
        self._data = val
        self._rebuild_datasets()
        self.request_repaint()

    @property
    def datasets(self) -> List[Dict[str, Any]]:
        return self._datasets

    @datasets.setter
    def datasets(self, val: List[Dict[str, Any]]):
        self._datasets = val or []
        self.request_repaint()

    @property
    def labels(self) -> List[str]:
        return self._labels

    @labels.setter
    def labels(self, val: List[str]):
        self._labels = val or []
        self.request_repaint()

    @property
    def colors(self) -> List[Color]:
        return self._colors

    @colors.setter
    def colors(self, val: Optional[List[ColorLike]]):
        # None 使用默认配色（默认配色随主题切换重新派生）；显式列表逐项归一化为 Color
        self._colors_explicit = val is not None
        self._colors = self._default_colors() if val is None else cast(List[Color], coerce_color_list(val))
        self.request_repaint()

    @property
    def effective_grid_color(self) -> Color:
        """最终生效的网格色（用户值优先于 Chart 组件 token ``grid``）。"""
        if self.grid_color is not None:
            return self.grid_color
        return cast(Color, resolve_component_tokens("Chart")["grid"])

    # bar_radius 保留手写 property：未显式设置时需在读取/渲染期回退主题 border_radius_xs
    _bar_radius: Optional[float]

    @property
    def effective_bar_radius(self) -> float:
        """最终生效的柱状图圆角半径：显式值优先，未设置时读 chart metrics
        （``bar_radius`` 默认 = 当前主题 border_radius_xs，随圆角种子变化）。"""
        if self._bar_radius is not None:
            return self._bar_radius
        return float(chart_metrics()["bar_radius"])

    @property
    def bar_radius(self) -> float:
        """柱状图圆角半径（未显式设置时返回主题 ``border_radius_xs`` 回退值）。

        既有读取调用点（如默认值断言）依赖此语义；显式传入的值原样返回。
        """
        return self.effective_bar_radius

    @bar_radius.setter
    def bar_radius(self, value: Optional[float]):
        converted = None if value is None else float(value)
        if self._bar_radius == converted:
            return
        self._bar_radius = converted
        self.request_repaint()

    @property
    def reference_lines(self) -> List[Dict[str, Any]]:
        return self._reference_lines

    @reference_lines.setter
    def reference_lines(self, val: List[Dict[str, Any]]):
        self._reference_lines = val or []
        self.request_repaint()

    @property
    def subtitle(self) -> str:
        return self._subtitle

    @subtitle.setter
    def subtitle(self, val: str):
        self._subtitle = val or ""
        self.request_layout()

    @property
    def title(self) -> str:
        return self._title

    @title.setter
    def title(self, val: str):
        self._title = val or ""
        self.request_layout()

    @property
    def scales(self) -> Dict[str, Any]:
        return self._scales

    @scales.setter
    def scales(self, val: Dict[str, Any]):
        self._scales = val or {}
        self.request_repaint()

    # precision / unit 保留手写 property：含校验与失效通知
    _precision: Optional[int]
    _unit: str

    @property
    def precision(self) -> Optional[int]:
        """数值标签 / 轴刻度的小数位数（None 自动：整数无小数，小数保留 1 位）。"""
        return self._precision

    @precision.setter
    def precision(self, value: Optional[int]):
        if value is None:
            converted: Optional[int] = None
        else:
            if isinstance(value, bool) or int(value) != value or value < 0:
                raise ValueError("precision 必须为 None 或 >= 0 的整数")
            converted = int(value)
        if self._precision == converted:
            return
        self._precision = converted
        self.request_repaint()

    @property
    def unit(self) -> str:
        """数值标签 / 轴刻度的单位后缀（如 ``"%"`` / ``"元"``，默认空串）。"""
        return self._unit

    @unit.setter
    def unit(self, value: str):
        converted = "" if value is None else str(value)
        if self._unit == converted:
            return
        self._unit = converted
        self.request_repaint()

    # ==================== 空 / 加载 / 错误三态（F-CHART-01） ====================

    @property
    def empty(self) -> Optional[Component]:
        """自定义空态视图（运行期可替换 / 置 None）。

        None 时使用默认 ``Empty``：「暂无数据」+「配置 data / datasets 后将在此
        显示图表」。``show_empty=False`` 时不显示空态。
        """
        return self._empty

    @empty.setter
    def empty(self, value: Optional[Component]):
        if self._empty is value:
            return
        self._empty = value
        # 视图在 layout / render 中惰性重建；这里只请求重排
        self.request_layout()

    @property
    def show_empty(self) -> bool:
        """空数据时是否显示空态（``False`` 保持旧行为：整块空白）。"""
        return self._show_empty

    @show_empty.setter
    def show_empty(self, value: bool):
        normalized = bool(value)
        if self._show_empty == normalized:
            return
        self._show_empty = normalized
        self.request_layout()

    @property
    def loading(self) -> bool:
        """是否显示加载态（居中 Spin，优先级最高）。"""
        return self._loading

    @loading.setter
    def loading(self, value: bool):
        normalized = bool(value)
        if self._loading == normalized:
            return
        self._loading = normalized
        self.request_layout()

    @property
    def error(self) -> Optional[str]:
        """错误态文案（非 None 时显示 Alert + 可选「重试」按钮）。"""
        return self._error

    @error.setter
    def error(self, value: Optional[str]):
        normalized = None if value is None else str(value)
        if self._error == normalized:
            return
        self._error = normalized
        self.request_layout()

    @property
    def on_retry(self) -> Optional[Callable[[Event], None]]:
        """错误态重试回调（接收原生 ``Event``；None 不显示重试按钮）。"""
        return self._on_retry

    @on_retry.setter
    def on_retry(self, value: Optional[Callable[[Event], None]]):
        if self._on_retry is value:
            return
        self._on_retry = value
        # 回调在状态视图构造时已烘焙进重试按钮；错误态激活时需重建视图
        self.request_layout()

    def __init__(
        self,
        type: Union[ChartType, str] = ChartType.LINE,
        data: Optional[List] = None,
        datasets: Optional[List[Dict[str, Any]]] = None,
        labels: Optional[List[str]] = None,
        colors: Optional[List[ColorLike]] = None,
        fill: bool = False,
        smooth: bool = False,
        show_dots: bool = True,
        series_symbols: bool = True,
        show_values: bool = False,
        precision: Optional[int] = None,
        unit: str = "",
        show_grid: bool = True,
        show_labels: bool = True,
        show_percent: bool = True,
        line_width: float = 2.0,
        bar_radius: Optional[float] = None,
        inner_radius_ratio: float = 0.5,
        grid_color: Optional[Color] = None,
        reference_lines: Optional[List[Dict[str, Any]]] = None,
        tooltip: bool = True,
        legend: bool = True,
        title: str = "",
        subtitle: str = "",
        background_color: Optional[ColorLike] = None,
        surface_color: Optional[ColorLike] = None,
        stacked: bool = False,
        index_axis: Union[ChartIndexAxis, str] = ChartIndexAxis.X,
        scales: Optional[Dict[str, Any]] = None,
        empty: Optional[Component] = None,
        show_empty: bool = True,
        loading: bool = False,
        error: Optional[str] = None,
        on_retry: Optional[Callable[[Event], None]] = None,
        **kwargs,
    ):
        """
        Args:
            type: 图表类型（ChartType.LINE / BAR / PIE / DOUGHNUT / RADAR / POLAR_AREA / SCATTER / BUBBLE）
            data: 数据集（简化接口，用于单系列图表）
            datasets: 多系列数据集，每项包含 data, label, color 等
            labels: 数据标签列表
            colors: 颜色列表（自动循环使用，None 使用默认配色）
            fill: 是否填充面积（折线图）
            smooth: 是否使用平滑曲线（折线图）
            show_dots: 是否显示数据点
            series_symbols: 是否为点类系列（折线 / 雷达 / 散点）绘制可辨识的形状标记
                （circle / square / triangle / diamond 按系列循环，默认 True）。
                形状是颜色之外的第二区分通道（可访问性）；图例色块形状同步。
                ``False`` 时所有系列使用既有圆形数据点。默认 True 且系列 0 为圆点，
                单系列图表视觉零变化；柱状 / 饼图 / 气泡保留原有编码。
            show_values: 是否在数据点上显示数值
            precision: 数值标签 / 轴刻度的小数位数；None 自动（整数无小数、小数保留 1 位）
            unit: 数值标签 / 轴刻度的单位后缀（如 "%" / "元"，默认空串）
            show_grid: 是否显示网格线
            show_labels: 是否显示轴标签
            show_percent: 是否显示百分比（饼图/环形图）
            line_width: 折线宽度
            bar_radius: 柱状图圆角半径（None 跟随主题 border_radius_xs）
            inner_radius_ratio: 环形图内径比例
            grid_color: 网格线颜色
            reference_lines: 参考线列表，每项包含 value, label, color 等（None 表示无参考线）
            tooltip: 是否启用悬浮提示
            legend: 是否显示图例
            title: 标题文字
            subtitle: 副标题文字
            background_color: 背景色（None 表示无背景；显式 Color 时绘制圆角表面并作为挖空区域表面色）
            surface_color: 挖空区域（环形中心 / 数据点内芯）所在父表面色；None 时跟随
                ``background_color`` 或主题 ``bg_layout``。放在 Card / Modal 等
                ``bg_container`` / ``bg_elevated`` 表面上时显式传入，避免色块
            stacked: 是否堆叠（柱状图）
            index_axis: 索引轴方向（ChartIndexAxis.X / ChartIndexAxis.Y，字符串 "x"/"y"）
            scales: 刻度配置，如 {"x": {"min": 0, "max": 100}}（None 表示自动刻度）
            empty: 自定义空态视图（Component）；None 使用默认「暂无数据」Empty
            show_empty: 空数据时是否显示空态（False 保持旧行为：整块空白）
            loading: 是否显示加载态（居中 Spin；优先级高于 error / 空态）
            error: 错误态文案（非 None 时显示 Alert + 可选「重试」按钮）
            on_retry: 错误态重试回调（接收原生 Event；None 不显示重试按钮）
            **kwargs: 基类 Component 参数（如 key, id, on_click 等）
        """
        super().__init__(**kwargs)
        # 三态 property 的私有字段先于 setter 初始化（相等守卫 / 视图签名会读取）
        self._empty = None
        self._show_empty = True
        self._loading = False
        self._error = None
        self._on_retry = None
        self._state_view = None
        self._state_view_key = None
        self.type = self.convert_enum(type, ChartType)
        self._datasets = []
        self.datasets = datasets or []
        self.data = data
        self.labels = labels or []
        self._colors_explicit = colors is not None
        self._colors = (
            cast(List[Color], coerce_color_list(colors)) if colors is not None else self._default_colors()
        )
        self.fill = fill
        self.smooth = smooth
        self.show_dots = show_dots
        self.series_symbols = series_symbols
        self.show_values = show_values
        # precision/unit property 存储字段先于首次赋值初始化（setter 相等守卫会读取）
        self._precision = None
        self._unit = ""
        self.precision = precision
        self.unit = unit
        self.show_grid = show_grid
        self.show_labels = show_labels
        self.show_percent = show_percent
        # property 存储字段先于首次赋值初始化（setter 相等守卫会读取）
        self._bar_radius = None
        self.line_width = line_width
        if bar_radius is not None:
            self.bar_radius = bar_radius
        self.inner_radius_ratio = inner_radius_ratio
        self.grid_color = grid_color
        self.reference_lines = reference_lines or []
        self.tooltip = tooltip
        self.legend = legend
        self.title = title
        self.subtitle = subtitle
        self.background_color = background_color  # type: ignore[assignment]
        self.surface_color = surface_color  # type: ignore[assignment]
        self.stacked = stacked
        self.index_axis = self.convert_enum(index_axis, ChartIndexAxis)
        self.scales = scales or {}
        self._rebuild_datasets()

        # 空 / 加载 / 错误三态（状态视图在 layout / render 中惰性创建）
        self.empty = empty
        self.show_empty = show_empty
        self.loading = loading
        self.on_retry = on_retry
        self.error = error

        self._hover_point: Optional[Tuple[int, int]] = None
        self._hover_bar: Optional[Tuple[int, int]] = None
        self._hover_slice: Optional[int] = None
        self._tooltip_text = ""
        self._tooltip_visible = False

        self._chart_tooltip = Tooltip()
        # 入组件树而非仅赋 parent：否则永不 mount/unmount，图表卸载时气泡
        # 不会随之销毁（浮层释放 / on_unmount 均不执行）。
        self.add_child(self._chart_tooltip)

        self._cached_points: Dict[Tuple[int, int], Tuple[float, float]] = {}
        self._cached_bars: Dict[Tuple[int, int], Tuple[float, float, float, float]] = {}
        self._cached_pie_slices: Dict[int, Tuple[float, float]] = {}
        self._cached_radar_points: Dict[Tuple[int, int], Tuple[float, float]] = {}
        self._cached_scatter_points: Dict[Tuple[int, int], Tuple[float, float]] = {}
        self._cached_bubble_points: Dict[Tuple[int, int], Tuple[float, float, float]] = {}

        #: 本帧已绘制的数值标签矩形（``show_values`` 碰撞抽稀，绘制期状态）。
        self._value_label_rects: List[Tuple[float, float, float, float]] = []

        self.on(EventType.MOUSE_MOVE, self._on_mouse_move)
        self.on(EventType.MOUSE_LEAVE, self._on_mouse_leave)

    def on_mount(self):
        """挂载时注册主题监听，并补算默认配色（构造后/卸载期间切主题也能生效）。"""
        super().on_mount()
        theme_manager.add_listener(self._on_theme_changed)
        self._refresh_theme_colors()

    def on_unmount(self):
        theme_manager.remove_listener(self._on_theme_changed)
        super().on_unmount()

    def _on_theme_changed(self, theme_name: str):
        self._refresh_theme_colors()

    def _refresh_theme_colors(self):
        if self._colors_explicit:
            return
        colors = self._default_colors()
        if colors != self._colors:
            self._colors = colors
            self.request_repaint()

    def _default_colors(self) -> List[Color]:
        """从主题调色板动态派生 10 个分类色（切主题自动更新）。

        分类色由主题 primary 经色相旋转派生（``chart_colors`` resolver），
        与 ``error`` / ``success`` / ``warning`` 语义色分离：普通系列不再暗示
        状态含义，语义色保留给阈值 / 告警类着色（GUIDE_design §7 P1）。
        """
        return chart_colors(theme_manager.current_theme)

    def _surface_color(self) -> Color:
        """挖空区域（折线 / 雷达数据点内芯、环形中心）的「所在表面」色。

        优先级：显式 ``surface_color``（放在 Card / Modal 等其它表面时由调用方
        传入）> 显式 ``background_color`` > Chart token ``background``（bg_layout）。
        不再固定读 ``bg_container``（暗色主题下会与页面底色形成亮斑）。
        """
        if self.surface_color is not None:
            return self.surface_color
        if self.background_color is not None:
            return self.background_color
        return cast(Color, resolve_component_tokens("Chart")["background"])

    # ==================== 数据处理 ====================

    def _rebuild_datasets(self):
        if self._data and not self._datasets:
            self._datasets = [{"data": list(self._data)}]

    def _get_series_data(self) -> List[List[Any]]:
        return [ds.get("data", []) for ds in self._datasets]

    def _get_series_color(self, index: int) -> Color:
        if index < len(self._datasets):
            ds_color = self._datasets[index].get("color")
            if ds_color:
                return cast(Color, coerce_color(ds_color))
        return self._colors[index % len(self._colors)]

    def _get_series_name(self, index: int) -> str:
        if index < len(self._datasets):
            return str(self._datasets[index].get("label", ""))
        return ""

    def _get_point_color(self, series_index: int, point_index: int) -> Optional[Color]:
        if series_index < len(self._datasets):
            point_colors = self._datasets[series_index].get("point_colors", [])
            if point_index < len(point_colors) and point_colors[point_index]:
                return cast(Color, coerce_color(point_colors[point_index]))
        return None

    def _get_bar_color(self, series_index: int, group_index: int) -> Optional[Color]:
        if series_index < len(self._datasets):
            bar_colors = self._datasets[series_index].get("bar_colors", [])
            if group_index < len(bar_colors) and bar_colors[group_index]:
                return cast(Color, bar_colors[group_index])
        return None

    def _get_slice_color(self, slice_index: int) -> Color:
        if self._datasets:
            slice_colors = self._datasets[0].get("slice_color", [])
            if slice_index < len(slice_colors) and slice_colors[slice_index]:
                return cast(Color, slice_colors[slice_index])
        return self._colors[slice_index % len(self._colors)]

    # ==================== 系列形状标记（F-CHART-18 可访问性） ====================
    #
    # 颜色不是唯一的系列区分通道：点类系列（折线 / 雷达 / 散点）按系列索引使用
    # circle / square / triangle / diamond 形状标记，图例色块同步形状。形状只影响
    # 绘制（IGraphicsContext 既有图元），不参与布局与图例文字宽度计算。

    def _series_symbol(self, index: int) -> str:
        """返回系列 ``index`` 的标记形状名。

        ``series_symbols=False`` 或非点类图表（柱状 / 饼图 / 气泡）统一返回
        ``"circle"``（既有圆形数据点 / 圆角色块，视觉零变化）。
        """
        if not self.series_symbols or self.type not in _SYMBOL_CHART_TYPES:
            return "circle"
        return _SERIES_SYMBOLS[index % len(_SERIES_SYMBOLS)]

    @staticmethod
    def _draw_marker(context, symbol: str, cx: float, cy: float, radius: float, color: Color):
        """在 ``(cx, cy)`` 绘制实心形状标记（circle 以外的非颜色区分通道）。"""
        if symbol == "square":
            side = radius * 1.7
            half = side / 2
            # 方形用 4 点多边形绘制：与图例色块的 draw_rectangle 解耦，避免数据标记
            # 混入 rect 调用序列（既有测试以 draw_rectangle 数量断言图例 / 柱体）。
            context.draw_polygon(
                [
                    (cx - half, cy - half),
                    (cx + half, cy - half),
                    (cx + half, cy + half),
                    (cx - half, cy + half),
                ],
                fill_color=color,
            )
        elif symbol == "triangle":
            context.draw_polygon(
                [
                    (cx, cy - radius),
                    (cx + radius, cy + radius * 0.8),
                    (cx - radius, cy + radius * 0.8),
                ],
                fill_color=color,
            )
        elif symbol == "diamond":
            context.draw_polygon(
                [
                    (cx, cy - radius * 1.15),
                    (cx + radius * 0.95, cy),
                    (cx, cy + radius * 1.15),
                    (cx - radius * 0.95, cy),
                ],
                fill_color=color,
            )
        else:
            context.draw_ellipse(Rect(cx - radius, cy - radius, radius * 2, radius * 2), color)

    @staticmethod
    def _draw_legend_swatch(context, symbol: str, x: float, y: float, size: float, color: Color, radius: float):
        """图例色块：形状与点类系列的标记形状同步（circle 保持既有圆角色块）。"""
        if symbol == "square":
            context.draw_rectangle(Rect(x, y, size, size), fill_color=color, radius=0.0)
        elif symbol == "triangle":
            context.draw_polygon(
                [(x + size / 2, y), (x + size, y + size), (x, y + size)],
                fill_color=color,
            )
        elif symbol == "diamond":
            context.draw_polygon(
                [
                    (x + size / 2, y),
                    (x + size, y + size / 2),
                    (x + size / 2, y + size),
                    (x, y + size / 2),
                ],
                fill_color=color,
            )
        else:
            context.draw_rectangle(Rect(x, y, size, size), fill_color=color, radius=radius)

    def _get_scale_config(self, axis: str) -> Dict[str, Any]:
        return cast(Dict[str, Any], self._scales.get(axis, {}))

    # ==================== 空 / 加载 / 错误三态视图 ====================

    def _is_data_empty(self) -> bool:
        """数据是否为空：无系列或所有系列均无数据点。

        用 ``_get_series_data()`` 统一判定所有图表类型（pie / doughnut / radar /
        polarArea / scatter / bubble 的数据形态不同，但都以「系列内无元素」为空）。
        """
        series = self._get_series_data()
        return not series or all(not points for points in series)

    def _resolve_state_kind(self) -> Optional[str]:
        """当前激活的状态种类（优先级：loading > error > empty）。

        Returns:
            ``_STATE_LOADING`` / ``_STATE_ERROR`` / ``_STATE_EMPTY``；None 表示
            无状态（有数据，或 ``show_empty=False`` 且无 loading / error）。
        """
        if self._loading:
            return self._STATE_LOADING
        if self._error is not None:
            return self._STATE_ERROR
        if self._show_empty and self._is_data_empty():
            return self._STATE_EMPTY
        return None

    def _state_view_signature(self) -> Optional[Tuple[Any, ...]]:
        """状态视图重建签名：种类 + 影响内容的参数；变化才重建（幂等）。"""
        kind = self._resolve_state_kind()
        if kind is None:
            return None
        if kind == self._STATE_ERROR:
            return (kind, self._error, self._on_retry)
        if kind == self._STATE_EMPTY:
            return (kind, self._empty)
        return (kind,)

    def _create_state_view(self, kind: str) -> Component:
        """按状态种类构造视图组件（视觉统一由 ``_empty_state`` 提供）。"""
        if kind == self._STATE_LOADING:
            return create_loading_view()
        if kind == self._STATE_ERROR:
            return create_error_view(self._error or "", on_retry=self._on_retry)
        if self._empty is not None:
            return self._empty
        return create_empty_view(
            description=EMPTY_DESCRIPTION,
            details="配置 data / datasets 后将在此显示图表",
        )

    def _sync_state_view(self) -> Tuple[Optional[str], bool]:
        """按三态惰性创建 / 替换 / 隐藏 ``_state_view`` 子组件（幂等）。

        - loading → ``create_loading_view()``（居中 Spin，保持容器尺寸）；
        - error → ``create_error_view(error, on_retry=...)``（Alert + 可选重试）；
        - 空态 → 自定义 ``empty`` 或默认 ``create_empty_view()``；
        - 无状态 → 保留实例但 ``visible=False``（避免隐藏 Spin 卸载重建抖动）。

        状态视图是真实子组件：重试按钮走默认命中遍历，无需覆写
        ``find_component_at``。

        Returns:
            ``(state_kind, changed)``：当前激活的状态种类与本次是否创建 / 替换 /
            重新显示了视图。``changed=True`` 且发生在绘制期时，调用方需补请求
            下一帧布局，避免用未布局的视图绘制。
        """
        kind = self._resolve_state_kind()
        if kind is None:
            if self._state_view is not None:
                self._state_view.visible = False
            return (None, False)
        key = self._state_view_signature()
        if key == self._state_view_key and self._state_view is not None:
            if not self._state_view.visible:
                # 重新激活：隐藏期间图表可能已 resize，需下一帧重新布局
                self._state_view.visible = True
                return (kind, True)
            return (kind, False)
        current = self._state_view
        self._state_view = None
        self._state_view_key = None
        if current is not None and current.parent is self:
            self.remove_child(current)
        view = self._create_state_view(kind)
        self._state_view = view
        self._state_view_key = key
        self.add_child(view)
        view.visible = True
        return (kind, True)

    # ==================== 鼠标事件 ====================

    def _clear_hover_state(self) -> bool:
        """清理残留 hover 高亮与 tooltip，返回是否确有状态被清理。"""
        had_hover = (
            self._hover_point is not None
            or self._hover_bar is not None
            or self._hover_slice is not None
            or self._tooltip_visible
        )
        self._hover_point = None
        self._hover_bar = None
        self._hover_slice = None
        self._tooltip_visible = False
        if self._chart_tooltip.open:
            self._chart_tooltip.hide()
        return had_hover

    def _on_mouse_move(self, event):
        # disabled 只禁交互：不做 hover 命中 / 不显示 tooltip，光标保持 ARROW。
        if self.disabled:
            if self._clear_hover_state():
                self.request_repaint()
            self.set_cursor(CursorType.ARROW)
            return
        # 状态激活时无 plot / 数据点：不参与 hover 命中与 tooltip
        if self._resolve_state_kind() is not None:
            if self._tooltip_visible:
                # 状态可能在悬停期间被程序置位：收起残留气泡，避免遮住状态视图
                self._tooltip_visible = False
                self._chart_tooltip.hide()
            return
        if not self.tooltip:
            return
        # 命中测试与 _cached_* 均为局部坐标
        mx, my = event.local_x, event.local_y

        if self.type in (ChartType.PIE, ChartType.DOUGHNUT):
            self._hit_test_pie(mx, my)
        elif self.type == ChartType.BAR:
            self._hit_test_bar(mx, my)
        elif self.type == ChartType.RADAR:
            self._hit_test_nearest(mx, my, self._cached_radar_points, self._series_point_label)
        elif self.type == ChartType.POLAR_AREA:
            self._hit_test_pie(mx, my)
        elif self.type == ChartType.SCATTER:
            self._hit_test_nearest(mx, my, self._cached_scatter_points, self._xy_point_label)
        elif self.type == ChartType.BUBBLE:
            self._hit_test_nearest(
                mx,
                my,
                self._cached_bubble_points,
                lambda si, pi: self._xy_point_label(si, pi, with_radius=True),
                radius_for_item=lambda value: value[2],
            )
        else:
            self._hit_test_nearest(mx, my, self._cached_points, self._series_point_label)

        if self._tooltip_visible and self._tooltip_text:
            self._chart_tooltip.title = self._tooltip_text
            # 提示随鼠标移动：Tooltip.show 需要窗口绝对坐标，直接用指针位置
            self._chart_tooltip.show(event.mouse.x, event.mouse.y)
        elif not self._tooltip_visible and self._chart_tooltip.open:
            self._chart_tooltip.hide()

    def _on_mouse_leave(self, event):
        if self.disabled:
            self._clear_hover_state()
            self.set_cursor(CursorType.ARROW)
            return
        if self._tooltip_visible:
            self._tooltip_visible = False
            self._hover_point = None
            self._hover_bar = None
            self._hover_slice = None
            self._chart_tooltip.hide()
            self.request_repaint()

    def _hit_test_nearest(self, local_x, local_y, points, label_for_item, radius_for_item=None):
        """命中最近的数据点并更新 tooltip。

        points: {(series_index, point_index): (px, py[, ...])}
        label_for_item(si, pi): 返回 tooltip 文本；None 表示该点无可用数据
        radius_for_item(value): 可选，按点返回命中半径（气泡图用），默认 12px

        ``disabled`` 时不参与命中（返回 None，不产生 hover / tooltip 状态）。
        """
        if self.disabled:
            return None
        best = None
        best_dist = float("inf")
        for key, value in points.items():
            px, py = value[0], value[1]
            dist = math.dist((local_x, local_y), (px, py))
            limit = radius_for_item(value) if radius_for_item else 12.0
            if dist <= limit and dist < best_dist:
                best_dist = dist
                best = key

        old_hover = self._hover_point
        self._hover_point = best
        if best is not None:
            text = label_for_item(best[0], best[1])
            if text is not None:
                self._tooltip_text = text
                self._tooltip_visible = True
            else:
                self._tooltip_visible = False
        else:
            self._tooltip_visible = False
        if old_hover != self._hover_point:
            self.request_repaint()

    def _series_point_label(self, si, pi):
        """折线/雷达数据点的 tooltip 文本"""
        series = self._get_series_data()
        if si < len(series) and pi < len(series[si]):
            val = series[si][pi]
            name = self._get_series_name(si)
            label = self._labels[pi] if pi < len(self._labels) else f"#{pi + 1}"
            parts = [name] if name else []
            parts.append(f"{label}: {self._format_value(val)}")
            return "\n".join(parts)
        return None

    def _xy_point_label(self, si, pi, with_radius=False):
        """散点/气泡数据点的 tooltip 文本"""
        xy_data = self._get_series_data()
        if si < len(xy_data) and pi < len(xy_data[si]):
            pt = xy_data[si][pi]
            name = self._get_series_name(si)
            parts = [name] if name else []
            text = (
                f"x: {self._format_value(pt.get('x', 0))}, "
                f"y: {self._format_value(pt.get('y', 0))}"
            )
            if with_radius:
                text += f", r: {self._format_value(pt.get('r', 0))}"
            parts.append(text)
            return "\n".join(parts)
        return None

    def _hit_test_bar(self, local_x, local_y):
        """命中柱体并更新 tooltip；``disabled`` 时不参与命中。"""
        if self.disabled:
            return None
        best = None
        for (si, gi), (bx, by, bw, bh) in self._cached_bars.items():
            if bx <= local_x <= bx + bw and by <= local_y <= by + bh:
                best = (si, gi)
                break
        old_hover = self._hover_bar
        self._hover_bar = best
        if best:
            si, gi = best
            series = self._get_series_data()
            if si < len(series) and gi < len(series[si]):
                val = series[si][gi]
                name = self._get_series_name(si)
                label = self._labels[gi] if gi < len(self._labels) else f"#{gi + 1}"
                parts = []
                if name:
                    parts.append(name)
                parts.append(f"{label}: {self._format_value(val)}")
                self._tooltip_text = "\n".join(parts)
                self._tooltip_visible = True
        else:
            self._tooltip_visible = False
        if old_hover != self._hover_bar:
            self.request_repaint()

    def _hit_test_pie(self, mx, my):
        """命中扇形并更新 tooltip；``disabled`` 时不参与命中。"""
        if self.disabled:
            return None
        plot_x, plot_y, plot_w, plot_h = self._get_plot_area()
        cx = plot_x + plot_w / 2
        cy = plot_y + plot_h / 2
        dist = math.dist((mx, my), (cx, cy))
        radius = min(plot_w, plot_h) / 2 - 20
        if dist > radius:
            self._hover_slice = None
            self._tooltip_visible = False
            return
        if self.type == ChartType.DOUGHNUT:
            inner_r = radius * self.inner_radius_ratio
            if dist < inner_r:
                self._hover_slice = None
                self._tooltip_visible = False
                return
        angle = (math.degrees(math.atan2(my - cy, mx - cx)) + 90) % 360
        best = None
        for i, (start, sweep) in self._cached_pie_slices.items():
            start_norm = (start + 90) % 360
            if start_norm <= angle < start_norm + sweep:
                best = i
                break
        old_hover = self._hover_slice
        self._hover_slice = best
        if best is not None:
            data = self._datasets[0].get("data", []) if self._datasets else []
            total = sum(data) if data else 0
            if best < len(data) and total > 0:
                val = data[best]
                label = self._labels[best] if best < len(self._labels) else f"#{best + 1}"
                pct = (val / total) * 100
                self._tooltip_text = (
                    f"{label}: {self._format_value(val)} ({pct:.1f}%)"
                )
                self._tooltip_visible = True
        else:
            self._tooltip_visible = False
        if old_hover != self._hover_slice:
            self.request_repaint()

    # ==================== 布局 ====================

    def get_preferred_size(self) -> Tuple[float, float]:
        """首选画布尺寸：标准图 400×250，饼 / 环 / 雷达 280×280。

        最小可读尺寸见 :attr:`MIN_WIDTH` / :attr:`MIN_HEIGHT`（280×200）：
        首选取值恒不小于最小尺寸，实际布局仍由父约束 ``constrain`` 决定
        （AGENTS §5 / §19），空间不足时按响应式规则降级（隐藏图例 / 抽稀轴标签）。
        """
        min_w = float(self.MIN_WIDTH)
        min_h = float(self.MIN_HEIGHT)
        if self.type in (ChartType.PIE, ChartType.DOUGHNUT, ChartType.RADAR, ChartType.POLAR_AREA):
            return (max(280.0, min_w), max(280.0, min_h))
        return (max(float(self.DEFAULT_WIDTH), min_w), max(float(self.DEFAULT_HEIGHT), min_h))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        # 先同步三态视图（幂等）：状态激活时它参与本次布局
        state_kind, _changed = self._sync_state_view()
        pref_w, pref_h = self.get_preferred_size()
        self.width = max(constraints.min_width, min(pref_w, constraints.max_width))
        self.height = max(constraints.min_height, min(pref_h, constraints.max_height))

        # 状态视图以 tight 约束布局到 title/subtitle 之下、legend 之上的内容区
        # （AGENTS §5 / §19）。
        if state_kind is not None and self._state_view is not None:
            top = self._title_offset() + self._subtitle_offset()
            bottom = self._legend_offset()
            state_w = max(0.0, self.width)
            state_h = max(0.0, self.height - top - bottom)
            self._state_view.layout(BoxConstraints.tight(state_w, state_h))
            self._state_view.set_bounds_internal(0.0, top, state_w, state_h)
        return (self.width, self.height)

    # ==================== 渲染入口 ====================

    def render(self, context: IGraphicsContext):
        state_kind, state_changed = self._sync_state_view()
        self._cached_points.clear()
        self._cached_bars.clear()
        self._cached_pie_slices.clear()
        self._cached_radar_points.clear()
        self._cached_scatter_points.clear()
        self._cached_bubble_points.clear()
        self._value_label_rects.clear()

        # 绘制背景色
        if self.background_color is not None:
            # ✅ self.background_color 已是 Color 实例
            context.draw_rectangle(
                Rect(0, 0, self.width, self.height),
                fill_color=self.background_color,
                radius=float(chart_metrics()["background_radius"]),
            )

        if state_kind is not None:
            # 状态激活：保留 title / subtitle 上下文，跳过 plot / legend / axes
            if self._title:
                self._render_title(context)
            if self._subtitle:
                self._render_subtitle(context)
            if state_changed:
                # 绘制期才切换状态（如 data setter 仅请求重绘）：视图尚未布局，
                # 补请求下一帧布局，避免用未布局的视图绘制
                self.request_layout()
            elif self._state_view is not None:
                self._state_view.paint(context)
            return

        if self.type in (ChartType.PIE, ChartType.DOUGHNUT):
            self._render_pie(context)
        elif self.type == ChartType.BAR:
            self._render_bar(context)
        elif self.type == ChartType.RADAR:
            self._render_radar(context)
        elif self.type == ChartType.POLAR_AREA:
            self._render_polar_area(context)
        elif self.type == ChartType.SCATTER:
            self._render_scatter(context)
        elif self.type == ChartType.BUBBLE:
            self._render_bubble(context)
        else:
            self._render_line(context)

        if self.legend and self._datasets:
            self._render_legend(context)
        if self._title:
            self._render_title(context)
        if self._subtitle:
            self._render_subtitle(context)

    # ==================== Tooltip ====================

    # 改用 Tooltip 组件（self._chart_tooltip），在 _on_mouse_move/_on_mouse_leave 中控制。

    # ==================== 图例 ====================

    def _legend_items(self) -> List[Tuple[str, Color, str]]:
        """图例条目 (label, color, symbol)：定义在单一出口，布局与绘制共用。

        系列图表使用数据集顺序；饼 / 环形 / 极地图的条目是切片。symbol 与数据点
        标记同步（F-CHART-18：颜色不是唯一系列通道）。
        """
        if not self._datasets:
            return []
        if self.type in (ChartType.PIE, ChartType.DOUGHNUT, ChartType.POLAR_AREA):
            data = self._datasets[0].get("data", []) if self._datasets else []
            return [
                (self._labels[i] if i < len(self._labels) else f"#{i + 1}", self._get_slice_color(i), "circle")
                for i in range(len(data))
            ]
        return [
            (ds.get("label", f"系列{si + 1}"), self._get_series_color(si), self._series_symbol(si))
            for si, ds in enumerate(self._datasets)
        ]

    def _legend_is_visible(self) -> bool:
        """图例是否参与布局 / 绘制（响应式降级：窄画布或条目放不下时隐藏）。

        判定使用估算宽度（与 ``_max_label_text_width`` 同口径），供 ``layout``
        阶段没有渲染上下文时也能决定是否预留图例行高；绘制阶段再用精确测量
        截断文本，二者不会向容器外溢。
        """
        if not self.legend or not self._datasets:
            return False
        if self.width < float(self.MIN_WIDTH) or self.height < float(self.MIN_HEIGHT):
            return False
        items = self._legend_items()
        if not items:
            return False
        metrics = chart_metrics()
        box_size = float(metrics["legend_swatch_size"])
        gap = float(metrics["legend_gap"])
        item_gap = float(metrics["legend_item_gap"])
        font_size = float(resolve_component_tokens("Chart")["legend_font_size"])
        widths = [
            box_size + gap + estimate_text_width(label, font_size) + item_gap
            for label, _color, _symbol in items
        ]
        available = max(0.0, self.width)
        if sum(widths) <= available:
            return True
        # 放不下时允许逐项省略；每个条目至少要有「色块 + 间距 + 省略号」的预算，
        # 否则图例只剩色块、没有可读信息，直接隐藏。
        per_item = available / len(items)
        min_item = (
            box_size
            + gap
            + estimate_text_width("…", font_size)
            + item_gap
        )
        return per_item >= min_item

    @staticmethod
    def _ellipsize_text(context, text: str, font: Font, max_width: float) -> str:
        """按精确测量把文本截断到 ``max_width`` 内并追加省略号（放不下返回空串）。"""
        if max_width <= 0:
            return ""
        width, _ = context.measure_text(text, font)
        if width <= max_width:
            return text
        ellipsis = "…"
        ellipsis_w, _ = context.measure_text(ellipsis, font)
        if ellipsis_w > max_width:
            return ""
        low, high = 0, len(text)
        while low < high:
            mid = (low + high + 1) // 2
            candidate = text[:mid] + ellipsis
            candidate_w, _ = context.measure_text(candidate, font)
            if candidate_w <= max_width:
                low = mid
            else:
                high = mid - 1
        return text[:low] + ellipsis

    def _render_legend(self, context):
        if not self._legend_is_visible():
            return
        items = self._legend_items()
        if not items:
            return
        font = self._theme_font(
            "sm", weight=int(resolve_component_tokens("Chart")["legend_font_weight"])
        )
        # 图例几何统一读 chart metrics（P2-5，默认值=迁移前字面量）。
        legend_metrics = chart_metrics()
        box_size = float(legend_metrics["legend_swatch_size"])
        gap = float(legend_metrics["legend_gap"])
        item_gap = float(legend_metrics["legend_item_gap"])
        available = max(0.0, self.width)
        natural_widths = []
        for label, _color, _symbol in items:
            tw, _ = context.measure_text(label, font)
            natural_widths.append(box_size + gap + tw + item_gap)
        total_w = sum(natural_widths)
        if total_w <= available:
            display_labels = [label for label, _color, _symbol in items]
            item_widths = natural_widths
        else:
            # 溢出：给每个条目均分宽度并省略标签（比 start_x 为负 / 压出容器安全）。
            per_item = available / len(items)
            text_budget = max(0.0, per_item - box_size - gap - item_gap)
            display_labels = [
                self._ellipsize_text(context, label, font, text_budget)
                for label, _color, _symbol in items
            ]
            item_widths = []
            for display in display_labels:
                tw, _ = context.measure_text(display, font)
                item_widths.append(box_size + gap + tw + item_gap)
            total_w = sum(item_widths)
        # 绘制期再钳一次：浮点测量误差也不得把 start_x 推成负数。
        start_x = max(0.0, (available - total_w) / 2.0)
        y = self.height - self._legend_offset() + float(legend_metrics["legend_padding_y"])
        text_color = resolve_component_tokens("Chart")["legend_text"]
        x = start_x
        for index, (label, color, symbol) in enumerate(items):
            if x + item_widths[index] > available + 0.01:
                break
            # ✅ color 已是 Color 实例（来自 _get_series_color / _get_slice_color）
            self._draw_legend_swatch(
                context,
                symbol,
                x,
                y,
                box_size,
                color,
                # 图例色块圆角独立于柱圆角（F-CHART P2：bar_radius=0 时图例不应变方）
                float(legend_metrics["legend_swatch_radius"]),
            )
            display = display_labels[index]
            tw, th = context.measure_text(display, font)
            context.draw_text(display, Rect(x + box_size + gap, y - 1, tw, th), font, text_color)
            x += item_widths[index]

    # ==================== 副标题 ====================

    def _render_subtitle(self, context):
        tokens = resolve_component_tokens("Chart")
        font = self._theme_font(
            "sm",
            weight=int(tokens["subtitle_font_weight"]),
            token="subtitle_font_size",
        )
        text_color = tokens["subtitle"]
        tw, th = context.measure_text(self._subtitle, font)
        y = self._title_offset() + float(chart_metrics()["subtitle_padding_y"])
        context.draw_text(self._subtitle, Rect((self.width - tw) / 2, y, tw, th), font, text_color)

    # ==================== 标题 ====================

    def _render_title(self, context):
        tokens = resolve_component_tokens("Chart")
        font = self._theme_font("base", weight=int(tokens["title_font_weight"]))
        text_color = tokens["title"]
        tw, th = (
            context.measure_text(self._title, font)
        )
        title_y = float(chart_metrics()["title_padding_y"])
        context.draw_text(self._title, Rect((self.width - tw) / 2, title_y, tw, th), font, text_color)

    # ==================== 数值标签（碰撞抽稀） ====================

    def _paint_value_label(self, context, text: str, rect: Rect, font: Font, color: Color) -> bool:
        """绘制数值标签；与已绘制标签包围盒相交时跳过（``show_values`` 抽稀）。

        轴 / 图例 / 数据点本身不参与该碰撞集合：只抽稀数值标签，保证坐标轴与
        系列信息完整。抽稀是绘制期决策，不改变布局 / 数据缓存。
        """
        pad = _VALUE_LABEL_PADDING
        candidate = (
            float(rect.x) - pad,
            float(rect.y) - pad,
            float(rect.width) + pad * 2.0,
            float(rect.height) + pad * 2.0,
        )
        left, top, right, bottom = candidate[0], candidate[1], candidate[0] + candidate[2], candidate[1] + candidate[3]
        for other in self._value_label_rects:
            other_left, other_top = other[0], other[1]
            other_right, other_bottom = other_left + other[2], other_top + other[3]
            if left < other_right and other_left < right and top < other_bottom and other_top < bottom:
                return False
        self._value_label_rects.append(candidate)
        context.draw_text(text, rect, font, color)
        return True

    # ==================== 折线图 ====================

    def _render_line(self, context):
        series_list = self._get_series_data()
        if not series_list or not series_list[0]:
            return
        min_val, max_val = self._get_value_range(series_list)
        for ref in self._reference_lines:
            ref_val = ref.get("value", 0)
            min_val = min(min_val, ref_val)
            max_val = max(max_val, ref_val)
        ticks = self._nice_ticks(min_val, max_val)
        if ticks:
            min_val = ticks[0]
            max_val = ticks[-1]
        y_axis_width = self._calc_label_width([self._format_value(t) for t in ticks])
        right_margin = self._calc_label_half_width(self._labels)
        plot_x, plot_y, plot_w, plot_h = self._get_plot_area(y_axis_width, right_margin)
        if plot_w <= 0 or plot_h <= 0:
            return
        num_points = max(len(self._labels), max(len(s) for s in series_list)) if series_list else len(self._labels)
        self._draw_axes(context, plot_x, plot_y, plot_w, plot_h, min_val, max_val, ticks, num_points)
        val_range = max_val - min_val if max_val != min_val else 1
        for ref in self._reference_lines:
            self._render_reference_line(context, ref, plot_x, plot_y, plot_w, plot_h, min_val, val_range)
        for si, series in enumerate(series_list):
            # ✅ _get_series_color 已返回 Color 实例
            line_color = self._get_series_color(si)
            if len(series) < 1:
                continue
            points = self._calc_points(series, plot_x, plot_y, plot_w, plot_h, min_val, val_range, num_points)
            for pi, (px, py) in enumerate(points):
                self._cached_points[(si, pi)] = (px, py)
            if self.fill and len(points) >= 2:
                fill_color = line_color.with_alpha(50)
                path = context.create_path()
                path.move_to(points[0][0], plot_y + plot_h)
                if self.smooth and len(points) >= 3:
                    path.line_to(points[0][0], points[0][1])
                    for i in range(1, len(points)):
                        prev = points[i - 1]
                        curr = points[i]
                        cpx = (prev[0] + curr[0]) / 2
                        path.bezier_to(cpx, prev[1], cpx, curr[1], curr[0], curr[1])
                else:
                    for px, py in points:
                        path.line_to(px, py)
                path.line_to(points[-1][0], plot_y + plot_h)
                path.close()
                context.draw_path(path, fill_color=fill_color)
            if len(points) >= 2:
                if self.smooth and len(points) >= 3:
                    path = context.create_path()
                    path.move_to(points[0][0], points[0][1])
                    for i in range(1, len(points)):
                        prev = points[i - 1]
                        curr = points[i]
                        cpx = (prev[0] + curr[0]) / 2
                        path.bezier_to(cpx, prev[1], cpx, curr[1], curr[0], curr[1])
                    context.draw_path(path, border_color=line_color, border_width=self.line_width)
                else:
                    for i in range(len(points) - 1):
                        context.draw_line(
                            points[i][0], points[i][1], points[i + 1][0], points[i + 1][1], line_color, self.line_width
                        )
            if self.show_values:
                val_font = self._theme_font("xs")
                # ✅ theme_manager.current_theme.X 已是 Color 实例
                axis_text_color = resolve_component_tokens("Chart")["axis_text"]
                for pi, (px, py) in enumerate(points):
                    val_text = self._format_value(series[pi])
                    tw, th = context.measure_text(val_text, val_font)
                    self._paint_value_label(
                        context,
                        val_text,
                        Rect(px - tw / 2, py - th - 4, tw, th),
                        val_font,
                        axis_text_color,
                    )
            if self.show_dots:
                dot_r = max(2, self.line_width + 1)
                bg_color = self._surface_color()
                symbol = self._series_symbol(si)
                for pi, (px, py) in enumerate(points):
                    pt_color = self._get_point_color(si, pi) or line_color
                    is_hovered = self._hover_point == (si, pi)
                    r = dot_r + 3 if is_hovered else dot_r
                    if symbol == "circle":
                        context.draw_ellipse(Rect(px - r, py - r, r * 2, r * 2), pt_color)
                        inner_r = max(1, r - 1.5)
                        context.draw_ellipse(
                            Rect(px - inner_r, py - inner_r, inner_r * 2, inner_r * 2), bg_color
                        )
                    else:
                        # 可访问性（F-CHART-18）：不同系列用形状标记，颜色不再是唯一通道
                        self._draw_marker(context, symbol, px, py, r, pt_color)

    # ==================== 控制线 ====================

    def _render_reference_line(self, context, ref, plot_x, plot_y, plot_w, plot_h, min_val, val_range):
        ref_val = ref.get("value", 0)
        ref_label = ref.get("label", "")
        ref_color = ref.get("color", resolve_component_tokens("Chart")["reference"])
        ref_style = ref.get("style", "dashed")
        ref_width = ref.get("width", 1.5)
        ratio = (ref_val - min_val) / val_range
        y_pos = plot_y + plot_h - ratio * plot_h
        ref_line_color = coerce_color(ref_color)
        if ref_style == "dashed":
            x = plot_x
            while x < plot_x + plot_w:
                end_x = min(x + 6, plot_x + plot_w)
                context.draw_line(x, y_pos, end_x, y_pos, ref_line_color, ref_width)
                x += 10
        else:
            context.draw_line(plot_x, y_pos, plot_x + plot_w, y_pos, ref_line_color, ref_width)
        if ref_label:
            label_font = self._theme_font("xs")
            tw, th = context.measure_text(ref_label, label_font)
            context.draw_text(
                ref_label, Rect(plot_x + plot_w - tw - 4, y_pos - th - 4, tw, th), label_font, ref_line_color
            )

    # ==================== 柱状图 ====================

    def _render_bar(self, context):
        series_list = self._get_series_data()
        if not series_list or not series_list[0]:
            return
        horizontal = self.index_axis is ChartIndexAxis.Y
        if self.stacked:
            # 堆叠图的值域必须是各分组正 / 负累计值，而不是逐系列极值：
            # 否则先画的网格 / 刻度偏小，柱高却按累计总和绘制，轴刻度与柱高不一致。
            min_val, max_val = self._stacked_value_extents(series_list)
        else:
            min_val, max_val = self._get_value_range(series_list, include_zero=True)
        if min_val == max_val:
            max_val = min_val + 1.0
        for ref in self._reference_lines:
            ref_val = ref.get("value", 0)
            min_val = min(min_val, ref_val)
            max_val = max(max_val, ref_val)
        ticks = self._nice_ticks(min_val, max_val)
        if ticks:
            min_val = ticks[0]
            max_val = ticks[-1]
        if horizontal:
            y_axis_width = self._calc_label_width(self._labels)
            right_margin = self._calc_label_half_width([self._format_value(t) for t in ticks])
        else:
            y_axis_width = self._calc_label_width([self._format_value(t) for t in ticks])
            right_margin = self._calc_label_half_width(self._labels)
        plot_x, plot_y, plot_w, plot_h = self._get_plot_area(y_axis_width, right_margin)
        if plot_w <= 0 or plot_h <= 0:
            return
        num_groups = max(len(self._labels), len(series_list[0])) if series_list else len(self._labels)
        if horizontal:
            self._draw_axes_horizontal(context, plot_x, plot_y, plot_w, plot_h, min_val, max_val, ticks, num_groups)
        else:
            self._draw_axes(context, plot_x, plot_y, plot_w, plot_h, min_val, max_val, ticks, num_groups)
        val_range = max_val - min_val if max_val != min_val else 1
        for ref in self._reference_lines:
            self._render_reference_line(context, ref, plot_x, plot_y, plot_w, plot_h, min_val, val_range)
        num_series = len(series_list)
        if self.stacked:
            self._render_bar_stacked(
                context,
                plot_x,
                plot_y,
                plot_w,
                plot_h,
                min_val,
                val_range,
                num_groups,
                num_series,
                series_list,
                horizontal,
            )
        else:
            self._render_bar_grouped(
                context,
                plot_x,
                plot_y,
                plot_w,
                plot_h,
                min_val,
                val_range,
                num_groups,
                num_series,
                series_list,
                horizontal,
            )

    def _render_bar_grouped(
        self,
        context,
        plot_x,
        plot_y,
        plot_w,
        plot_h,
        min_val,
        val_range,
        num_groups,
        num_series,
        series_list,
        horizontal,
    ):
        zero_y = plot_y + plot_h - ((0 - min_val) / val_range) * plot_h
        zero_x = plot_x + ((0 - min_val) / val_range) * plot_w
        if horizontal:
            group_height = plot_h / num_groups if num_groups > 0 else plot_h
            group_padding = group_height * 0.2
            bar_area = group_height - group_padding
            bar_h = bar_area / num_series * 0.9 if num_series > 1 else bar_area * 0.6
        else:
            group_width = plot_w / num_groups if num_groups > 0 else plot_w
            group_padding = group_width * 0.2
            bar_area = group_width - group_padding
            bar_w = bar_area / num_series * 0.9 if num_series > 1 else bar_area * 0.6
        for gi in range(num_groups):
            for si, series in enumerate(series_list):
                if gi >= len(series):
                    continue
                val = series[gi]
                # ✅ _get_bar_color / _get_series_color 已返回 Color 实例
                bar_color = self._get_bar_color(si, gi) or self._get_series_color(si)
                if horizontal:
                    bar_y = (
                        plot_y + gi * group_height + group_padding / 2 + si * (bar_h + bar_h * 0.11)
                        if num_series > 1
                        else plot_y + gi * group_height + group_height / 2 - bar_h / 2
                    )
                    val_ratio = (val - min_val) / val_range
                    bar_end_x = plot_x + val_ratio * plot_w
                    if val >= 0:
                        bar_rect = Rect(zero_x, bar_y, bar_end_x - zero_x, bar_h)
                    else:
                        bar_rect = Rect(bar_end_x, bar_y, zero_x - bar_end_x, bar_h)
                else:
                    bar_x = (
                        plot_x + gi * group_width + group_padding / 2 + si * (bar_w + bar_w * 0.11)
                        if num_series > 1
                        else plot_x + gi * group_width + group_width / 2 - bar_w / 2
                    )
                    val_ratio = (val - min_val) / val_range
                    bar_top_y = plot_y + plot_h - val_ratio * plot_h
                    if val >= 0:
                        bar_rect = Rect(bar_x, bar_top_y, bar_w, zero_y - bar_top_y)
                    else:
                        bar_rect = Rect(bar_x, zero_y, bar_w, bar_top_y - zero_y)
                is_hovered = self._hover_bar == (si, gi)
                if is_hovered:
                    # hover 提亮取主题 X_hover / palette[5] 档位（F-CHART-18 邻近，暗色不过曝）
                    hover_color = self._hover_tint(bar_color)
                    context.draw_rectangle(bar_rect, fill_color=hover_color, radius=self.effective_bar_radius)
                else:
                    context.draw_rectangle(bar_rect, fill_color=bar_color, radius=self.effective_bar_radius)
                self._cached_bars[(si, gi)] = (bar_rect.x, bar_rect.y, bar_rect.width, bar_rect.height)
                if self.show_values:
                    self._render_bar_value(context, val, bar_rect, horizontal)

    @staticmethod
    def _stacked_value_extents(series_list: List[List[float]]) -> Tuple[float, float]:
        """堆叠柱状图值域：每个分组正 / 负分量分别累计后的极值。"""
        count = max((len(series) for series in series_list), default=0)
        max_pos = 0.0
        min_neg = 0.0
        for gi in range(count):
            positive = sum(
                series[gi] for series in series_list if gi < len(series) and series[gi] > 0
            )
            negative = sum(
                series[gi] for series in series_list if gi < len(series) and series[gi] < 0
            )
            max_pos = max(max_pos, positive)
            min_neg = min(min_neg, negative)
        return (min_neg, max_pos)

    def _render_bar_stacked(
        self,
        context,
        plot_x,
        plot_y,
        plot_w,
        plot_h,
        min_val,
        val_range,
        num_groups,
        num_series,
        series_list,
        horizontal=False,
    ):
        zero_y = plot_y + plot_h - ((0 - min_val) / val_range) * plot_h
        zero_x = plot_x + ((0 - min_val) / val_range) * plot_w
        if horizontal:
            group_height = plot_h / num_groups if num_groups > 0 else plot_h
            bar_height = group_height * 0.6
        else:
            group_width = plot_w / num_groups if num_groups > 0 else plot_w
            bar_width = group_width * 0.6
        for gi in range(num_groups):
            # 值空间累计基点：正负分量各自从 0 开始堆叠
            pos_base = 0.0
            neg_base = 0.0
            for si, series in enumerate(series_list):
                if gi >= len(series):
                    continue
                val = series[gi]
                # ✅ _get_bar_color / _get_series_color 已返回 Color 实例
                bar_color = self._get_bar_color(si, gi) or self._get_series_color(si)
                if horizontal:
                    bar_y = plot_y + gi * group_height + (group_height - bar_height) / 2
                    base = pos_base if val >= 0 else neg_base
                    start_x = zero_x + (base / val_range) * plot_w
                    end_x = start_x + (val / val_range) * plot_w
                    if val >= 0:
                        pos_base += val
                    else:
                        neg_base += val
                    bar_rect = Rect(
                        min(start_x, end_x), bar_y, abs(end_x - start_x), bar_height
                    )
                else:
                    bar_x = plot_x + gi * group_width + (group_width - bar_width) / 2
                    base = pos_base if val >= 0 else neg_base
                    start_y = zero_y - (base / val_range) * plot_h
                    end_y = start_y - (val / val_range) * plot_h
                    if val >= 0:
                        pos_base += val
                    else:
                        neg_base += val
                    bar_rect = Rect(
                        bar_x, min(start_y, end_y), bar_width, abs(end_y - start_y)
                    )
                is_hovered = self._hover_bar == (si, gi)
                if is_hovered:
                    # hover 提亮取主题 X_hover / palette[5] 档位（F-CHART-18 邻近，暗色不过曝）
                    hover_color = self._hover_tint(bar_color)
                    context.draw_rectangle(bar_rect, fill_color=hover_color, radius=self.effective_bar_radius)
                else:
                    context.draw_rectangle(bar_rect, fill_color=bar_color, radius=self.effective_bar_radius)
                self._cached_bars[(si, gi)] = (bar_rect.x, bar_rect.y, bar_rect.width, bar_rect.height)
                if self.show_values and val != 0:
                    self._render_bar_value(context, val, bar_rect, horizontal)

    def _render_bar_value(self, context, val, bar_rect, horizontal):
        # ✅ theme_manager.current_theme.X 已是 Color 实例，直接使用
        axis_text_color = resolve_component_tokens("Chart")["axis_text"]
        val_text = self._format_value(val)
        val_font = self._theme_font("xs")
        tw, th = (
            context.measure_text(val_text, val_font)
        )
        if horizontal:
            val_x = bar_rect.x + bar_rect.width + 4 if val >= 0 else bar_rect.x - tw - 4
            val_rect = Rect(val_x, bar_rect.y + bar_rect.height / 2 - th / 2, tw, th)
        else:
            val_y = bar_rect.y - th - 2 if val >= 0 else bar_rect.y + bar_rect.height + 2
            val_rect = Rect(bar_rect.x + bar_rect.width / 2 - tw / 2, val_y, tw, th)
        self._paint_value_label(context, val_text, val_rect, val_font, axis_text_color)

    # ==================== 饼图 ====================

    def _render_pie(self, context):
        if not self._datasets:
            return
        data = self._datasets[0].get("data", [])
        if not data:
            return
        total = sum(data)
        if total <= 0:
            return
        plot_x, plot_y, plot_w, plot_h = self._get_plot_area()
        cx = plot_x + plot_w / 2
        cy = plot_y + plot_h / 2
        radius = min(plot_w, plot_h) / 2 - 20
        if radius <= 0:
            return
        is_doughnut = self.type == ChartType.DOUGHNUT
        start_angle = -90
        self._cached_pie_slices.clear()
        for i, val in enumerate(data):
            if val <= 0:
                continue
            sweep = (val / total) * 360
            self._cached_pie_slices[i] = (start_angle, sweep)
            # ✅ _get_slice_color 已返回 Color 实例
            slice_color = self._get_slice_color(i)
            is_hovered = self._hover_slice == i
            offset = 6 if is_hovered else 0
            mid_rad = math.radians(start_angle + sweep / 2)
            draw_cx = cx + offset * math.cos(mid_rad)
            draw_cy = cy + offset * math.sin(mid_rad)
            path = context.create_path()
            path.move_to(draw_cx, draw_cy)
            arc_rect = Rect(draw_cx - radius, draw_cy - radius, radius * 2, radius * 2)
            if sweep >= 359.999:
                # 单扇形满圆：AddArc 起终点重合在 D2D 被判退化，拆两段半圆
                path.arc_to(arc_rect, 0.0, 180.0)
                path.arc_to(arc_rect, 180.0, 180.0)
            else:
                path.arc_to(arc_rect, start_angle, sweep)
            path.close()
            context.draw_path(path, fill_color=slice_color)
            if self.show_labels or self.show_percent:
                mid_rad = math.radians(start_angle + sweep / 2)
                label_r = radius * 0.65 if not is_doughnut else radius * (1 + self.inner_radius_ratio) / 2 * 0.85
                lx = draw_cx + label_r * math.cos(mid_rad)
                ly = draw_cy + label_r * math.sin(mid_rad)
                label_parts = []
                if self.show_labels and i < len(self._labels):
                    label_parts.append(self._labels[i])
                if self.show_percent:
                    label_parts.append(f"{(val / total) * 100:.0f}%")
                if label_parts:
                    label_text = " ".join(label_parts)
                    label_font = self._theme_font(
                        "xs", weight=int(resolve_component_tokens("Chart")["label_font_weight"])
                    )
                    tw, th = context.measure_text(label_text, label_font)
                    brightness = slice_color.r * 0.299 + slice_color.g * 0.587 + slice_color.b * 0.114
                    text_color = resolve_component_tokens("Chart")["label_text_inverse"] if brightness < 150 else resolve_component_tokens("Chart")["label_text"]
                    context.draw_text(label_text, Rect(lx - tw / 2, ly - th / 2, tw, th), label_font, text_color)
            if self.show_values:
                val_text = self._format_value(val)
                val_font = self._theme_font("xs")
                tw, th = context.measure_text(val_text, val_font)
                val_mid_rad = math.radians(start_angle + sweep / 2)
                vx = draw_cx + radius * 0.85 * math.cos(val_mid_rad)
                vy = draw_cy + radius * 0.85 * math.sin(val_mid_rad)
                brightness = slice_color.r * 0.299 + slice_color.g * 0.587 + slice_color.b * 0.114
                val_text_color = resolve_component_tokens("Chart")["label_text_inverse"] if brightness < 150 else resolve_component_tokens("Chart")["label_text"]
                context.draw_text(val_text, Rect(vx - tw / 2, vy - th / 2, tw, th), val_font, val_text_color)
            start_angle += sweep
        if is_doughnut:
            inner_r = radius * self.inner_radius_ratio
            context.draw_ellipse(Rect(cx - inner_r, cy - inner_r, inner_r * 2, inner_r * 2), self._surface_color())

    # ==================== 雷达图 ====================

    def _render_radar(self, context):
        series_list = self._get_series_data()
        if not series_list or not series_list[0]:
            return
        num_axes = len(self._labels)
        if num_axes < 3:
            return
        all_vals = [v for s in series_list for v in s]
        if not all_vals:
            return
        r_config = self._get_scale_config("r")
        max_val = r_config.get("max", max(all_vals))
        min_val = r_config.get("min", 0)
        val_range = max_val - min_val if max_val != min_val else 1
        plot_x, plot_y, plot_w, plot_h = self._get_plot_area()
        cx = plot_x + plot_w / 2
        cy = plot_y + plot_h / 2
        radius = min(plot_w, plot_h) / 2 - 30
        if radius <= 0:
            return
        # ✅ self.grid_color / theme_manager.current_theme.X 已是 Color 实例
        grid_color = self.effective_grid_color
        axis_text_color = resolve_component_tokens("Chart")["axis_text"]
        # 同心多边形网格
        num_rings = 5
        for ring in range(1, num_rings + 1):
            r = radius * ring / num_rings
            path = context.create_path()
            for j in range(num_axes):
                angle = math.radians(-90 + j * 360 / num_axes)
                px = cx + r * math.cos(angle)
                py = cy + r * math.sin(angle)
                if j == 0:
                    path.move_to(px, py)
                else:
                    path.line_to(px, py)
            path.close()
            context.draw_path(path, border_color=grid_color, border_width=0.5)
        # 轴线
        for j in range(num_axes):
            angle = math.radians(-90 + j * 360 / num_axes)
            context.draw_line(cx, cy, cx + radius * math.cos(angle), cy + radius * math.sin(angle), grid_color, 0.5)
        # 轴标签
        label_font = self._theme_font("xs")
        for j in range(num_axes):
            angle = math.radians(-90 + j * 360 / num_axes)
            lx = cx + (radius + 12) * math.cos(angle)
            ly = cy + (radius + 12) * math.sin(angle)
            label = self._labels[j] if j < len(self._labels) else f"#{j + 1}"
            tw, th = (
                context.measure_text(label, label_font)
            )
            context.draw_text(label, Rect(lx - tw / 2, ly - th / 2, tw, th), label_font, axis_text_color)
        # 数据系列
        for si, series in enumerate(series_list):
            # ✅ _get_series_color 已返回 Color 实例
            line_color = self._get_series_color(si)
            points = []
            for j in range(min(num_axes, len(series))):
                angle = math.radians(-90 + j * 360 / num_axes)
                r = radius * (series[j] - min_val) / val_range
                px = cx + r * math.cos(angle)
                py = cy + r * math.sin(angle)
                points.append((px, py))
                self._cached_radar_points[(si, j)] = (px, py)
            if len(points) >= 3:
                fill_color = line_color.with_alpha(40)
                path = context.create_path()
                path.move_to(points[0][0], points[0][1])
                for px, py in points[1:]:
                    path.line_to(px, py)
                path.close()
                context.draw_path(path, fill_color=fill_color, border_color=line_color, border_width=self.line_width)
            if self.show_dots:
                dot_r = max(2, self.line_width + 1)
                bg_color = self._surface_color()
                symbol = self._series_symbol(si)
                for pi, (px, py) in enumerate(points):
                    pt_color = self._get_point_color(si, pi) or line_color
                    is_hovered = self._hover_point == (si, pi)
                    r = dot_r + 3 if is_hovered else dot_r
                    if symbol == "circle":
                        context.draw_ellipse(Rect(px - r, py - r, r * 2, r * 2), pt_color)
                        inner_r = max(1, r - 1.5)
                        context.draw_ellipse(
                            Rect(px - inner_r, py - inner_r, inner_r * 2, inner_r * 2), bg_color
                        )
                    else:
                        # 可访问性（F-CHART-18）：雷达系列同样使用形状标记
                        self._draw_marker(context, symbol, px, py, r, pt_color)
            if self.show_values:
                val_font = self._theme_font("xs")
                # ✅ theme_manager.current_theme.X 已是 Color 实例
                axis_text_color = resolve_component_tokens("Chart")["axis_text"]
                for j in range(min(num_axes, len(series))):
                    px, py = self._cached_radar_points.get((si, j), (0, 0))
                    val_text = self._format_value(series[j])
                    tw, th = context.measure_text(val_text, val_font)
                    context.draw_text(
                        val_text, Rect(px - tw / 2, py - th - 4, tw, th), val_font, axis_text_color
                    )

    # ==================== 极地图 ====================

    def _render_polar_area(self, context):
        if not self._datasets:
            return
        data = self._datasets[0].get("data", [])
        if not data:
            return
        total = sum(data)
        if total <= 0:
            return
        max_val = max(data)
        plot_x, plot_y, plot_w, plot_h = self._get_plot_area()
        cx = plot_x + plot_w / 2
        cy = plot_y + plot_h / 2
        radius = min(plot_w, plot_h) / 2 - 20
        if radius <= 0:
            return
        # ✅ self.grid_color 已是 Color 实例
        grid_color = self.effective_grid_color
        # 同心圆网格
        for ring in range(1, 6):
            r = radius * ring / 5
            context.draw_ellipse(
                Rect(cx - r, cy - r, r * 2, r * 2), fill_color=Color(0, 0, 0, 0), border_color=grid_color
            )
        start_angle = -90.0
        self._cached_pie_slices.clear()
        for i, val in enumerate(data):
            if val <= 0:
                continue
            sweep = 360 / len(data)
            self._cached_pie_slices[i] = (start_angle, sweep)
            # ✅ _get_slice_color 已返回 Color 实例
            slice_base_color = self._get_slice_color(i)
            slice_color = slice_base_color.with_alpha(180)
            r = radius * (val / max_val) if max_val > 0 else 0
            is_hovered = self._hover_slice == i
            offset = 4 if is_hovered else 0
            mid_rad = math.radians(start_angle + sweep / 2)
            draw_cx = cx + offset * math.cos(mid_rad)
            draw_cy = cy + offset * math.sin(mid_rad)
            path = context.create_path()
            path.move_to(draw_cx, draw_cy)
            path.arc_to(Rect(draw_cx - r, draw_cy - r, r * 2, r * 2), start_angle, sweep)
            path.close()
            context.draw_path(
                path,
                fill_color=slice_color,
                border_color=slice_base_color,
                border_width=int(resolve_component_tokens("Chart")["axis_width"]),
            )
            if self.show_labels and i < len(self._labels):
                mid_rad = math.radians(start_angle + sweep / 2)
                lx = draw_cx + r * 0.6 * math.cos(mid_rad)
                ly = draw_cy + r * 0.6 * math.sin(mid_rad)
                label_font = self._theme_font("xs", weight=theme_manager.current_theme.font_weight_strong)
                tw, th = context.measure_text(self._labels[i], label_font)
                brightness = slice_base_color.r * 0.299 + slice_base_color.g * 0.587 + slice_base_color.b * 0.114
                text_color = resolve_component_tokens("Chart")["label_text_inverse"] if brightness < 150 else resolve_component_tokens("Chart")["label_text"]
                context.draw_text(self._labels[i], Rect(lx - tw / 2, ly - th / 2, tw, th), label_font, text_color)
            if self.show_values:
                val_text = self._format_value(val)
                val_font = self._theme_font("xs")
                tw, th = context.measure_text(val_text, val_font)
                mid_rad = math.radians(start_angle + sweep / 2)
                vx = draw_cx + r * 0.8 * math.cos(mid_rad)
                vy = draw_cy + r * 0.8 * math.sin(mid_rad)
                brightness = slice_base_color.r * 0.299 + slice_base_color.g * 0.587 + slice_base_color.b * 0.114
                val_text_color = resolve_component_tokens("Chart")["label_text_inverse"] if brightness < 150 else resolve_component_tokens("Chart")["label_text"]
                context.draw_text(val_text, Rect(vx - tw / 2, vy - th / 2, tw, th), val_font, val_text_color)
            start_angle += sweep

    # ==================== 散点图 / 气泡图 ====================

    def _prepare_xy_plot(self, context):
        """散点/气泡共用的 XY 坐标轴准备。

        返回 (xy_data_list, x_min, y_min, plot_x, plot_y, plot_w, plot_h, x_range, y_range)；
        数据为空或绘图区无空间时返回 None。
        """
        xy_data_list = self._get_series_data()
        if not xy_data_list or not xy_data_list[0]:
            return None
        all_x, all_y = [], []
        for xy_data in xy_data_list:
            for pt in xy_data:
                if isinstance(pt, dict):
                    all_x.append(pt.get("x", 0))
                    all_y.append(pt.get("y", 0))
        if not all_x:
            return None
        x_config = self._get_scale_config("x")
        y_config = self._get_scale_config("y")
        x_min = x_config.get("min", min(all_x))
        x_max = x_config.get("max", max(all_x))
        y_min = y_config.get("min", min(all_y))
        y_max = y_config.get("max", max(all_y))
        x_margin = (x_max - x_min) * 0.05 or 1
        y_margin = (y_max - y_min) * 0.05 or 1
        x_min -= x_margin
        x_max += x_margin
        y_min -= y_margin
        y_max += y_margin
        x_ticks = self._nice_ticks(x_min, x_max)
        y_ticks = self._nice_ticks(y_min, y_max)
        if x_ticks:
            x_min = x_ticks[0]
            x_max = x_ticks[-1]
        if y_ticks:
            y_min = y_ticks[0]
            y_max = y_ticks[-1]
        y_axis_width = self._calc_label_width([self._format_value(t) for t in y_ticks])
        right_margin = self._calc_label_half_width([self._format_value(t) for t in x_ticks])
        plot_x, plot_y, plot_w, plot_h = self._get_plot_area(y_axis_width, right_margin)
        if plot_w <= 0 or plot_h <= 0:
            return None
        x_range = x_max - x_min if x_max != x_min else 1
        y_range = y_max - y_min if y_max != y_min else 1
        self._draw_xy_axes(context, plot_x, plot_y, plot_w, plot_h, x_min, x_max, y_min, y_max, x_ticks, y_ticks)
        return (xy_data_list, x_min, y_min, plot_x, plot_y, plot_w, plot_h, x_range, y_range)

    def _render_scatter(self, context):
        prepared = self._prepare_xy_plot(context)
        if prepared is None:
            return
        xy_data_list, x_min, y_min, plot_x, plot_y, plot_w, plot_h, x_range, y_range = prepared
        for si, xy_data in enumerate(xy_data_list):
            # ✅ _get_series_color 已返回 Color 实例
            pt_color = self._get_series_color(si)
            # 可访问性（F-CHART-18）：散点系列使用不同形状标记
            symbol = self._series_symbol(si)
            for pi, pt in enumerate(xy_data):
                if not isinstance(pt, dict):
                    continue
                x_val, y_val = pt.get("x", 0), pt.get("y", 0)
                px = plot_x + ((x_val - x_min) / x_range) * plot_w
                py = plot_y + plot_h - ((y_val - y_min) / y_range) * plot_h
                self._cached_scatter_points[(si, pi)] = (px, py)
                is_hovered = self._hover_point == (si, pi)
                dot_r = 6 if is_hovered else 4
                if symbol == "circle":
                    context.draw_ellipse(Rect(px - dot_r, py - dot_r, dot_r * 2, dot_r * 2), pt_color)
                else:
                    self._draw_marker(context, symbol, px, py, dot_r, pt_color)
                if self.show_values:
                    val_font = self._theme_font("xs")
                    # ✅ theme_manager.current_theme.X 已是 Color 实例
                    axis_text_color = resolve_component_tokens("Chart")["axis_text"]
                    val_text = (
                        f"({self._format_value(x_val)}, {self._format_value(y_val)})"
                    )
                    tw, th = context.measure_text(val_text, val_font)
                    context.draw_text(
                        val_text, Rect(px - tw / 2, py - th - 4, tw, th), val_font, axis_text_color
                    )

    def _render_bubble(self, context):
        prepared = self._prepare_xy_plot(context)
        if prepared is None:
            return
        xy_data_list, x_min, y_min, plot_x, plot_y, plot_w, plot_h, x_range, y_range = prepared
        all_r = [
            pt.get("r", 5) for xy_data in xy_data_list for pt in xy_data if isinstance(pt, dict)
        ]
        max_r = max(all_r) if all_r else 1
        max_pixel_r = min(plot_w, plot_h) * 0.08
        for si, xy_data in enumerate(xy_data_list):
            # ✅ _get_series_color 已返回 Color 实例
            base_color = self._get_series_color(si)
            pt_color = base_color.with_alpha(180)
            for pi, pt in enumerate(xy_data):
                if not isinstance(pt, dict):
                    continue
                x_val, y_val, r_val = pt.get("x", 0), pt.get("y", 0), pt.get("r", 5)
                px = plot_x + ((x_val - x_min) / x_range) * plot_w
                py = plot_y + plot_h - ((y_val - y_min) / y_range) * plot_h
                pixel_r = (r_val / max_r) * max_pixel_r if max_r > 0 else max_pixel_r
                self._cached_bubble_points[(si, pi)] = (px, py, pixel_r)
                is_hovered = self._hover_point == (si, pi)
                if is_hovered:
                    # hover 提亮取主题 X_hover / palette[5] 档位 + 原 alpha=200
                    hover_color = self._hover_tint(base_color).with_alpha(200)
                    context.draw_ellipse(Rect(px - pixel_r, py - pixel_r, pixel_r * 2, pixel_r * 2), hover_color)
                else:
                    context.draw_ellipse(Rect(px - pixel_r, py - pixel_r, pixel_r * 2, pixel_r * 2), pt_color)
                if self.show_values:
                    val_font = self._theme_font("xs")
                    # ✅ theme_manager.current_theme.X 已是 Color 实例
                    axis_text_color = resolve_component_tokens("Chart")["axis_text"]
                    val_text = (
                        f"({self._format_value(x_val)}, {self._format_value(y_val)})"
                    )
                    tw, th = context.measure_text(val_text, val_font)
                    context.draw_text(
                        val_text,
                        Rect(px - tw / 2, py - pixel_r - th - 2, tw, th),
                        val_font,
                        axis_text_color,
                    )

    # ==================== 工具方法 ====================

    @staticmethod
    def _hover_tint(base: Color) -> Color:
        """hover 提亮色：取主题 ``X_hover`` / AntD 色板 palette[5] 档位。

        F-CHART-18 邻近项：旧实现按 RGB +30 提亮，暗色主题下会把亮通道推到
        255 过曝；改为语义色 token（primary / success / warning / error / info）
        或按 ``make_variants`` 从任意基色派生的 palette[5] 档位（暗色不过曝）。
        """
        theme = theme_manager.current_theme
        for token, hover in (
            (theme.primary, theme.primary_hover),
            (theme.success, theme.success_hover),
            (theme.warning, theme.warning_hover),
            (theme.error, theme.error_hover),
            (theme.info, theme.info_hover),
        ):
            if base == token:
                return hover
        return make_variants(base).hover

    @staticmethod
    def _theme_font(tier: str = "xs", weight: Optional[int] = None, *, token: Optional[str] = None) -> Font:
        """按 Chart 组件 token 构建绘制字体（§6 排版令牌：轴 / 图例 / 标题各档）。

        每次调用从 ``resolve_component_tokens("Chart")`` 动态读取，切主题后字号
        随种子派生值更新（禁止在类属性中缓存）。
        """
        tokens = resolve_component_tokens("Chart")
        if token is None:
            token = {
                "xs": "axis_font_size",
                "sm": "legend_font_size",
                "base": "title_font_size",
                "lg": "title_font_size",
                "xl": "title_font_size",
            }[tier]
        resolved_weight = int(tokens["axis_font_weight"]) if weight is None else int(weight)
        # 轴刻度 / 数值标签必须等宽数字（tabular-nums），位数变化不左右跳动（§3.5）
        return Font(size=int(tokens[token]), weight=resolved_weight, tabular=True)

    # ==================== 布局计算 ====================

    def _has_axes(self) -> bool:
        return self.type not in (
            ChartType.PIE,
            ChartType.DOUGHNUT,
            ChartType.RADAR,
            ChartType.POLAR_AREA,
        )

    def _title_offset(self) -> float:
        return float(chart_metrics()["title_height"]) if self._title else 0.0

    def _subtitle_offset(self) -> float:
        return float(chart_metrics()["subtitle_height"]) if self._subtitle else 0.0

    def _legend_offset(self) -> float:
        """图例占用的底部高度（响应式：窄画布 / 放不下时返回 0，绘图区回收空间）。"""
        return float(chart_metrics()["legend_height"]) if self._legend_is_visible() else 0.0

    @staticmethod
    def _format_number(value: Any, precision: Optional[int] = None, unit: str = "") -> str:
        """统一数字格式化：千分位 + ``precision`` + ``unit`` 后缀（F-CHART-15）。

        数值标签（``show_values``）、轴刻度与 tooltip 共用本函数：
        - ``precision=None`` 自动：整数无小数、小数保留 1 位；
        - 显式 ``precision`` 为固定小数位；``unit`` 为后缀（如 ``"%"`` / ``"元"``）；
        - None / 非数值 / NaN / inf 一律返回 ``"-"``（不产生 "nan" / "None" 文本）。
        """
        if value is None:
            return "-"
        try:
            number = float(value)
        except (TypeError, ValueError):
            return "-"
        if math.isnan(number) or math.isinf(number):
            return "-"
        if number == 0:
            number = 0.0  # 归一化 -0.0，避免出现 "-0"
        if precision is None:
            text = f"{number:,.0f}" if number == int(number) else f"{number:,.1f}"
        else:
            text = f"{number:,.{int(precision)}f}"
        return f"{text}{unit}"

    @classmethod
    def _format_tick(cls, tick: float) -> str:
        """轴刻度默认文本（自动精度、无单位；与数值标签共用 ``_format_number``）。"""
        return cls._format_number(tick)

    def _format_value(self, value: Any) -> str:
        """按实例 ``precision`` / ``unit`` 格式化数值（标签 / 刻度 / tooltip 统一出口）。"""
        return self._format_number(value, self.precision, self.unit)

    @staticmethod
    def _max_label_text_width(labels: List[str]) -> float:
        """标签最大显示宽度（CJK 感知，F-CHART-17）。

        CJK 按轴字号（全角）计宽，其余字符沿用 metrics ``char_width`` 口径以保持
        既有 ASCII 轴宽基线；不再用「字符数 × char_width」低估中文标签。
        """
        if not labels:
            return 0.0
        font_size = float(resolve_component_tokens("Chart")["axis_font_size"])
        char_width = float(chart_metrics()["char_width"])
        cjk_ratio = char_width / font_size if font_size > 0 else 0.6
        width = max(
            estimate_text_width(str(label), font_size, cjk_ratio=cjk_ratio)
            for label in labels
        )
        return round(width, 6)

    @classmethod
    def _calc_label_width(cls, labels: List[str]) -> float:
        """根据标签文字估算最大宽度（含间距；CJK 感知）"""
        if not labels:
            return 0
        return cls._max_label_text_width(labels) + float(chart_metrics()["y_label_gap"])

    @classmethod
    def _calc_label_half_width(cls, labels: List[str]) -> float:
        """标签最大宽度的一半，用于右边界防止溢出（CJK 感知）"""
        if not labels:
            return 0
        return cls._max_label_text_width(labels) / 2

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：轴标签按中心对齐、数据点标记与描边会越过布局矩形。

        分层渲染按该边界归因脏区；不重写会把越界的标签 / 标记裁掉不重绘。
        余量至少覆盖轴标签半高（CJK / 大字号种子下 ``paint_margin`` 不足）。
        """
        font_size = float(resolve_component_tokens("Chart")["axis_font_size"])
        margin = max(float(chart_metrics()["paint_margin"]), font_size / 2)
        return (-margin, -margin, self.width + margin * 2, self.height + margin * 2)

    def _get_plot_area(self, y_axis_width: float = 0, right_margin: float = 0) -> Tuple[float, float, float, float]:
        metrics = chart_metrics()
        top_extra = self._title_offset() + self._subtitle_offset()
        bottom_extra = self._legend_offset()
        if self._has_axes():
            top_extra += float(metrics["axis_top_margin"])
            bottom_extra += float(metrics["x_axis_height"])
            left_extra = y_axis_width
        else:
            left_extra = 0
        return (
            left_extra,
            top_extra,
            self.width - left_extra - right_margin,
            self.height - top_extra - bottom_extra,
        )

    def _get_value_range(self, series_list: List[List[float]], include_zero: bool = False) -> Tuple[float, float]:
        all_vals = [v for s in series_list for v in s]
        if not all_vals:
            return (0, 100)
        min_val = min(all_vals)
        max_val = max(all_vals)
        if include_zero:
            min_val = min(0, min_val)
        margin = (max_val - min_val) * 0.1 or max_val * 0.1 or 10
        return (min_val - margin, max_val + margin)

    def _nice_ticks(self, min_val: float, max_val: float, count: int = 5) -> List[float]:
        if max_val == min_val:
            return [min_val]
        raw_step = (max_val - min_val) / count
        magnitude = 10 ** math.floor(math.log10(abs(raw_step)))
        residual = raw_step / magnitude
        if residual <= 1.5:
            nice_step = magnitude
        elif residual <= 3:
            nice_step = 2 * magnitude
        elif residual <= 7:
            nice_step = 5 * magnitude
        else:
            nice_step = 10 * magnitude
        tick_min = math.floor(min_val / nice_step) * nice_step
        tick_max = math.ceil(max_val / nice_step) * nice_step
        ticks = []
        v = tick_min
        while v <= tick_max + nice_step * 0.01:
            ticks.append(round(v, 10))
            v += nice_step
        return ticks

    def _calc_points(self, series, plot_x, plot_y, plot_w, plot_h, min_val, val_range, num_points):
        points = []
        for i, val in enumerate(series):
            x = plot_x + plot_w / 2 if num_points <= 1 else plot_x + (i / (num_points - 1)) * plot_w
            y = plot_y + plot_h - ((val - min_val) / val_range) * plot_h
            points.append((x, y))
        return points

    @staticmethod
    def _non_overlapping_x_indices(
        positions: List[float], widths: List[float], min_gap: float
    ) -> List[int]:
        """按中心对齐标签的包围盒做贪心抽稀（保留互不重叠的标签下标）。

        轴标签数量超过可用宽度时，图例 / 刻度仍逐项绘制会让文字互相覆盖；
        这里以「上一个保留标签的右边界 + 间距」为门槛，跳过会碰撞的标签。
        """
        kept: List[int] = []
        last_right: Optional[float] = None
        for index, (position, width) in enumerate(zip(positions, widths)):
            left = position - width / 2.0
            right = position + width / 2.0
            if last_right is None or left >= last_right + min_gap:
                kept.append(index)
                last_right = right
        return kept

    @staticmethod
    def _non_overlapping_y_indices(
        positions: List[float], heights: List[float], min_gap: float
    ) -> List[int]:
        """按垂直中心对齐标签的包围盒做贪心抽稀（保留互不重叠的标签下标）。"""
        kept: List[int] = []
        last_bottom: Optional[float] = None
        for index, (position, height) in enumerate(zip(positions, heights)):
            top = position - height / 2.0
            bottom = position + height / 2.0
            if last_bottom is None or top >= last_bottom + min_gap:
                kept.append(index)
                last_bottom = bottom
        return kept

    def _draw_axes(self, context, plot_x, plot_y, plot_w, plot_h, min_val, max_val, ticks, num_points):
        # ✅ self.grid_color / theme_manager.current_theme.X 已是 Color 实例
        grid_color = self.effective_grid_color
        axis_text_color = resolve_component_tokens("Chart")["axis_text"]
        axis_font = self._theme_font("xs")
        # 轴标签与轴的间距：测量（_calc_label_width）与绘制必须同源（P2-5）。
        axis_metrics = chart_metrics()
        y_gap = float(axis_metrics["y_label_gap"])
        x_gap = float(axis_metrics["x_label_gap"])
        val_range = max_val - min_val if max_val != min_val else 1
        y_entries: List[Tuple[str, float, float, float]] = []
        for tick in ticks:
            ratio = (tick - min_val) / val_range
            y_pos = plot_y + plot_h - ratio * plot_h
            if self.show_grid:
                context.draw_line(
                    plot_x,
                    y_pos,
                    plot_x + plot_w,
                    y_pos,
                    grid_color,
                    float(resolve_component_tokens("Chart")["grid_width"]),
                )
            tick_text = self._format_value(tick)
            tw, th = context.measure_text(tick_text, axis_font)
            y_entries.append((tick_text, tw, th, y_pos))
        # 窄高画布：值轴标签按可用高度抽稀，网格线仍全量绘制。
        kept_y = self._non_overlapping_y_indices(
            [entry[3] for entry in y_entries], [entry[2] for entry in y_entries], y_gap
        )
        for index in kept_y:
            tick_text, tw, th, y_pos = y_entries[index]
            context.draw_text(
                tick_text, Rect(plot_x - tw - y_gap, y_pos - th / 2, tw, th), axis_font, axis_text_color
            )
        x_entries: List[Tuple[str, float, float, float]] = []
        for i, label in enumerate(self._labels[:num_points]):
            x_pos = plot_x + plot_w / 2 if num_points <= 1 else plot_x + (i / (num_points - 1)) * plot_w
            tw, th = context.measure_text(label, axis_font)
            x_entries.append((label, tw, th, x_pos))
        # 窄宽 / 多分类：类别标签按可用宽度抽稀，避免压到相邻标签。
        kept_x = self._non_overlapping_x_indices(
            [entry[3] for entry in x_entries], [entry[1] for entry in x_entries], x_gap
        )
        for index in kept_x:
            label, tw, th, x_pos = x_entries[index]
            context.draw_text(
                label, Rect(x_pos - tw / 2, plot_y + plot_h + x_gap, tw, th), axis_font, axis_text_color
            )

    def _draw_axes_horizontal(self, context, plot_x, plot_y, plot_w, plot_h, min_val, max_val, ticks, num_groups):
        # ✅ self.grid_color / theme_manager.current_theme.X 已是 Color 实例
        grid_color = self.effective_grid_color
        axis_text_color = resolve_component_tokens("Chart")["axis_text"]
        axis_font = self._theme_font("xs")
        axis_metrics = chart_metrics()
        y_gap = float(axis_metrics["y_label_gap"])
        x_gap = float(axis_metrics["x_label_gap"])
        val_range = max_val - min_val if max_val != min_val else 1
        # X轴刻度（值轴）：网格全量、标签按宽度抽稀。
        x_entries: List[Tuple[str, float, float, float]] = []
        for tick in ticks:
            ratio = (tick - min_val) / val_range
            x_pos = plot_x + ratio * plot_w
            if self.show_grid:
                context.draw_line(
                    x_pos,
                    plot_y,
                    x_pos,
                    plot_y + plot_h,
                    grid_color,
                    float(resolve_component_tokens("Chart")["grid_width"]),
                )
            tick_text = self._format_value(tick)
            tw, th = context.measure_text(tick_text, axis_font)
            x_entries.append((tick_text, tw, th, x_pos))
        kept_x = self._non_overlapping_x_indices(
            [entry[3] for entry in x_entries], [entry[1] for entry in x_entries], x_gap
        )
        for index in kept_x:
            tick_text, tw, th, x_pos = x_entries[index]
            context.draw_text(
                tick_text, Rect(x_pos - tw / 2, plot_y + plot_h + x_gap, tw, th), axis_font, axis_text_color
            )
        # Y轴标签：分组高度不足时按高度抽稀。
        group_height = plot_h / num_groups if num_groups > 0 else plot_h
        y_entries: List[Tuple[str, float, float, float]] = []
        for i, label in enumerate(self._labels[:num_groups]):
            y_pos = plot_y + i * group_height + group_height / 2
            tw, th = context.measure_text(label, axis_font)
            y_entries.append((label, tw, th, y_pos))
        kept_y = self._non_overlapping_y_indices(
            [entry[3] for entry in y_entries], [entry[2] for entry in y_entries], y_gap
        )
        for index in kept_y:
            label, tw, th, y_pos = y_entries[index]
            context.draw_text(
                label, Rect(plot_x - tw - y_gap, y_pos - th / 2, tw, th), axis_font, axis_text_color
            )

    def _draw_xy_axes(self, context, plot_x, plot_y, plot_w, plot_h, x_min, x_max, y_min, y_max, x_ticks, y_ticks):
        # ✅ self.grid_color / theme_manager.current_theme.X 已是 Color 实例
        grid_color = self.effective_grid_color
        axis_text_color = resolve_component_tokens("Chart")["axis_text"]
        axis_font = self._theme_font("xs")
        axis_metrics = chart_metrics()
        y_gap = float(axis_metrics["y_label_gap"])
        x_gap = float(axis_metrics["x_label_gap"])
        x_range = x_max - x_min if x_max != x_min else 1
        y_range = y_max - y_min if y_max != y_min else 1
        # X轴刻度：网格全量、标签按宽度抽稀。
        x_entries: List[Tuple[str, float, float, float]] = []
        for tick in x_ticks:
            ratio = (tick - x_min) / x_range
            x_pos = plot_x + ratio * plot_w
            if self.show_grid:
                context.draw_line(
                    x_pos,
                    plot_y,
                    x_pos,
                    plot_y + plot_h,
                    grid_color,
                    float(resolve_component_tokens("Chart")["grid_width"]),
                )
            tick_text = self._format_value(tick)
            tw, th = context.measure_text(tick_text, axis_font)
            x_entries.append((tick_text, tw, th, x_pos))
        kept_x = self._non_overlapping_x_indices(
            [entry[3] for entry in x_entries], [entry[1] for entry in x_entries], x_gap
        )
        for index in kept_x:
            tick_text, tw, th, x_pos = x_entries[index]
            context.draw_text(
                tick_text, Rect(x_pos - tw / 2, plot_y + plot_h + x_gap, tw, th), axis_font, axis_text_color
            )
        # Y轴刻度：网格全量、标签按高度抽稀。
        y_entries: List[Tuple[str, float, float, float]] = []
        for tick in y_ticks:
            ratio = (tick - y_min) / y_range
            y_pos = plot_y + plot_h - ratio * plot_h
            if self.show_grid:
                context.draw_line(
                    plot_x,
                    y_pos,
                    plot_x + plot_w,
                    y_pos,
                    grid_color,
                    float(resolve_component_tokens("Chart")["grid_width"]),
                )
            tick_text = self._format_value(tick)
            tw, th = context.measure_text(tick_text, axis_font)
            y_entries.append((tick_text, tw, th, y_pos))
        kept_y = self._non_overlapping_y_indices(
            [entry[3] for entry in y_entries], [entry[2] for entry in y_entries], y_gap
        )
        for index in kept_y:
            tick_text, tw, th, y_pos = y_entries[index]
            context.draw_text(
                tick_text, Rect(plot_x - tw - y_gap, y_pos - th / 2, tw, th), axis_font, axis_text_color
            )
