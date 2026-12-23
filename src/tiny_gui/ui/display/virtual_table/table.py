"""VirtualTable 主类（Mixin 组装 + 状态初始化 + 生命周期）。

数据 / 交互 / 渲染行为分别位于 ``data`` / ``interaction`` / ``render`` 子包；
本模块只保留主类，不承担包级 re-export。

当前不支持的能力（明确标注，本轮不扩范围）：
- 多级分组表头：仅支持 2 级（分组行 + 列标题行），更深嵌套钳制到 2 级。
"""

from typing import Any, Callable, Dict, List, Mapping, Optional, Set, Tuple, Union, cast

from ....core import Rect
from ....core.events import EventType
from ....libs.lru_cache import LruCache
from ....platform.rendering import IGraphicsContext
from ..._color import ColorLike
from ..._hit_area import HIT_MIN_SIZE, expand_hit_rect
from ..._metrics import table_metrics
from ...core import BoxConstraints, Component
from ...enums import ComponentSize, ScrollbarMode, TableCellType, TableColumnAlign, TableWidthMode
from ...layouts._virtual_scroll_container import _VirtualScrollContainer
from ...layouts.scrollbar import Scrollbar
from .column import TableColumn
from .data import (
    VirtualTableClipboardMixin,
    VirtualTableDataMixin,
    VirtualTableSortMixin,
)
from .data.tree_mixin import VirtualTableTreeMixin
from .interaction import (
    VirtualTableEditMixin,
    VirtualTableEventsMixin,
    VirtualTableSelectionMixin,
)
from .render import (
    VirtualTableCellsMixin,
    VirtualTableRenderMixin,
)
from .render.theme_cache import ThemeCacheMixin
from .row_selection import TableRowSelection
from .row_series_number import TableRowSeriesNumber

# ===== VirtualTable =====


class Table(
    ThemeCacheMixin,
    VirtualTableTreeMixin,
    VirtualTableDataMixin,
    VirtualTableSortMixin,
    VirtualTableSelectionMixin,
    VirtualTableEditMixin,
    VirtualTableClipboardMixin,
    VirtualTableEventsMixin,
    VirtualTableRenderMixin,
    VirtualTableCellsMixin,
    _VirtualScrollContainer,
):
    """虚拟滚动数据表格组件 - VTable 风格"""

    # ===== 类级常量：字符宽度估算表（FONT_SIZE_BASE=14 时）=====
    _ASCII_CHAR_W = 7.0  # 等宽字体下 ASCII 平均宽度
    _CJK_CHAR_W = 14.0  # CJK 全角字符宽度
    _DIGIT_CHAR_W = 8.0
    # 单元格水平内边距 / 省略号预留统一读 ``table_metrics()``（P2-1），
    # 不再保留 ``_CELL_PADDING`` / ``_ELLIPSIS_PADDING`` 私有双源常量。
    # ===== 布局常量（可被子类覆盖）=====
    _WHEEL_STEP = 40  # 滚轮步长
    _RESIZE_HIT_RADIUS = 4  # 列宽拖拽热区半径
    _DRAG_THRESHOLD = 4  # 列拖拽触发位移阈值（超过才判定为拖拽，否则视为点击排序）
    #: row_selection 选择列的列 key（内部列，不出现在 ``table.columns`` 中）
    _SELECTION_COLUMN_KEY = "__table_row_selection__"
    #: row_series_number 行序号列的列 key（内部列）
    _ROW_SERIES_COLUMN_KEY = "__table_row_series__"
    # 行高函数：_row_height_func 是内部生效函数（expandable 时叠加展开行），
    # _user_row_height_func 保存用户传入值；显式注解避免多 mixin 推断漂移
    _row_height_func: Optional[Callable[[Dict, int], float]]
    _user_row_height_func: Optional[Callable[[Dict, int], float]]
    _row_height_explicit: bool
    _header_height_explicit: bool
    _applying_size_preset: bool

    def __init__(
        self,
        columns: Optional[List[TableColumn]] = None,
        data_source: Optional[List[Dict]] = None,
        row_count: Optional[int] = None,
        row_builder: Optional[Callable[[int], Dict]] = None,
        stripe: bool = False,
        bordered: bool = False,
        background_color: Optional[ColorLike] = None,
        border_radius: Optional[float] = None,
        row_height: Optional[float] = None,
        header_height: Optional[float] = None,
        default_column_width: float = 120,
        row_key: Optional[str] = "key",
        empty_tip: Optional[Union[str, Dict]] = None,
        show_empty: bool = True,
        loading: bool = False,
        error: Optional[str] = None,
        on_retry: Optional[Callable] = None,
        tooltip_enabled: bool = True,
        on_row_click: Optional[Callable[[int, Dict], None]] = None,
        on_cell_double_click: Optional[Callable[[int, int, Any], None]] = None,
        on_row_double_click: Optional[Callable[[int, Dict], None]] = None,
        on_change: Optional[Callable] = None,
        row_selection: Optional[Union[Mapping[str, Any], TableRowSelection]] = None,
        row_series_number: Optional[Union[bool, Mapping[str, Any], TableRowSeriesNumber]] = None,
        on_cell_click: Optional[Callable[[int, int, Any], None]] = None,
        scrollbar_mode: Union[ScrollbarMode, str] = ScrollbarMode.THUMB_ONLY,
        frozen_col_count: int = 0,
        right_frozen_col_count: int = 0,
        width_mode: Union[TableWidthMode, str] = TableWidthMode.FIXED,
        multiple_sort: bool = False,
        summary: Optional[Dict] = None,
        row_height_func: Optional[Callable[[Dict, int], float]] = None,
        header_groups: Optional[List[Dict]] = None,
        ellipsis: bool = True,
        auto_wrap_text: bool = False,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        expandable: bool = False,
        expand_render: Optional[Callable[[Dict, int], Optional[Component]]] = None,
        expand_height: float = 120.0,
        expanded_row_keys: Optional[Set[Any]] = None,
        on_expand: Optional[Callable[[bool, Dict], None]] = None,
        expand_on_row_click: bool = True,
        row_class_name: Optional[Callable[[Dict, int], Optional[Union[str, Dict]]]] = None,
        row_classes: Optional[Dict[str, Dict]] = None,
        on_row: Optional[Callable[[Dict, int], Optional[Dict[str, Callable]]]] = None,
        children_column_name: str = "children",
        default_expand_all_rows: bool = False,
        default_expanded_row_keys: Optional[List[Any]] = None,
        tree_expanded_row_keys: Optional[Set[Any]] = None,
        on_tree_expand: Optional[Callable[[List[Any], Dict, bool], None]] = None,
        indent_size: Optional[float] = None,
        tree_expand_on_row_click: bool = False,
        **kwargs,
    ) -> None:
        """Initialize VirtualTable.

        Args:
            columns: 列定义列表（TableColumn 列表）
            data_source: 数据行（普通 dict 列表 / Signal getter）
            row_count: 数据行总数，与 data_source 二选一（延迟构建模式）
            row_builder: 行数据构建器，接收索引返回字典
            stripe: 是否显示斑马纹（tiny_gui 扩展，非 AntD 参数）
            bordered: 是否显示边框与列分割线（AntD ``bordered``，默认 False）
            background_color: 容器表面底色（None = 使用 Table 组件 token ``bg``
                （bg_container）并绘制圆角表面；显式 Color 覆盖底色，不改变布局 / 命中）
            border_radius: 容器表面圆角（None = 主题 ``border_radius_lg``；
                显式 0 为直角）
            row_height: 行高（None 按 size 档位：small 32 / medium 40 / large 48）
            header_height: 表头高度（None 按 size 档位：small 36 / medium 44 / large 52）
            size: 表格密度档位（small / medium / large）
            default_column_width: 默认列宽（列未指定 width 时使用）
            row_key: 行唯一键字段名，默认 "key"；显式 None 才使用索引身份（不稳定）
            empty_tip: 空数据提示，可为字符串或 {'text': str, 'icon': str, 'details': str}；
                None 使用默认文案「暂无数据」（对齐 antd emptyText）
            show_empty: 是否显示空态（False 仅关闭空态绘制）
            loading: 是否显示加载态（body 居中 Spin，行保持绘制、交互阻断）
            error: 错误态文案（None 表示无错误）；非空时用 Alert + 可选重试覆盖 body
            on_retry: 错误态重试回调（接收原生 Event；None 不显示重试按钮）
            tooltip_enabled: 是否启用单元格超长省略提示
            on_row_click: 行点击回调 (row_idx, row_data)
            on_cell_double_click: 单元格双击回调 (row_idx, col_idx, cell_value)
            on_row_double_click: 行双击回调 (row_idx, row_data)
            on_change: 用户排序后统一回调 (sorter, extra)
            row_selection: 行选择配置（dict 或 TableRowSelection）：type（checkbox/radio）、
                selected_row_keys（受控）、on_change(selected_keys, rows)、
                get_check_box_props(record)、column_width、check_strictly
            row_series_number: 行序号列（VTable 风格）：width / title /
                format(row_idx, row_data) / cell_type（text/checkbox/radio）/
                header_type（text/checkbox）。cell_type 为 checkbox/radio 时
                该列承载行选择，不能再设置 row_selection
            on_cell_click: 单元格点击回调 (row_idx, col_idx, cell_value)
            scrollbar_mode: 滚动条模式
            frozen_col_count: 冻结列数（左侧固定列数）
            right_frozen_col_count: 右侧冻结列数
            width_mode: 容器级列宽模式 fixed/adaptive/auto
            multiple_sort: 是否支持多列排序
            summary: 表尾汇总配置 {'height': float, 'cells': {col_key: {'text': str, 'align': str, 'bg': str, 'color': str}}}
                     或 {'height': float, 'auto_sum': True} 自动求和数值列
            row_height_func: 动态行高计算函数 (row_data, row_idx) -> height，为 None 则使用固定行高
            header_groups: 列分组表头配置（仅支持 2 级）
            ellipsis: 内容超出宽度时显示省略号，鼠标悬停显示 tooltip
            auto_wrap_text: 文本列按列宽自动换行，行高随换行行数自动增长
                （对 render 回调列与选项类单元格不生效）
            expandable: 是否支持展开行
            expand_render: 展开区构建器 (row_data, row_idx) -> Component
            expand_height: 展开区高度
            expanded_row_keys: 受控展开行 key 集合
            on_expand: 展开/收起回调 (expanded, row_data)
            expand_on_row_click: 点击行是否切换展开（默认 True）
            row_class_name: 行样式类名解析 (row_data, row_idx) -> 类名 / dict
            row_classes: 类名 → 样式字典映射
            on_row: AntD 风格行事件映射 (row_data, row_idx) -> {'on_click': fn, ...}
            children_column_name: 树形子节点字段名（默认 "children"）
            default_expand_all_rows: 初始是否展开全部树节点
            default_expanded_row_keys: 初始展开的树节点 key 列表
            tree_expanded_row_keys: 受控树展开 key 集合
            on_tree_expand: 树展开回调 (expanded_keys, row_data, expanded)
            indent_size: 树形每级缩进（None 使用 table_metrics 默认值）
            tree_expand_on_row_click: 点击行是否切换树节点展开
        """
        # 从 kwargs 中提取（必须在 super 前 pop，避免透传给父类）
        cell_edit_cb = kwargs.pop("on_cell_edit", None)
        user_overscan = kwargs.pop("overscan_count", None)
        super().__init__(scrollbar_mode=scrollbar_mode, scroll_direction="vertical", **kwargs)
        if user_overscan is not None:
            self._overscan_count = user_overscan
        else:
            self._overscan_count = 2

        # 纯内部状态（统一在 super 之后初始化）
        self._hovered_row = -1
        self._hovered_col = -1
        self._sort_states: List[Tuple[str, str]] = []  # [(key, 'asc'|'desc'), ...]
        self._selected_keys: Set[Any] = set()
        self._row_selection: Optional[TableRowSelection] = None
        self._selection_column: Optional[TableColumn] = None
        self._row_series_number: Optional[TableRowSeriesNumber] = None
        self._row_series_column: Optional[TableColumn] = None
        self._row_series_selection = False
        self._selection_defaults_applied = False
        self._col_widths_cache = None
        self._frozen_col_count = frozen_col_count
        self._right_frozen_col_count = max(0, int(right_frozen_col_count))
        self._size = self.convert_enum(size, ComponentSize)
        # ===== 扩展行 / 行样式 / 行事件 =====
        self._expandable = bool(expandable)
        self._expand_render = expand_render
        self._expand_height = max(1.0, float(expand_height))
        self._expanded_row_keys: Set[Any] = set(expanded_row_keys or [])
        self._on_expand = on_expand
        self._expand_on_row_click = bool(expand_on_row_click)
        self._expand_components: Dict[Any, Component] = {}
        self._row_class_name = row_class_name
        self._row_classes = dict(row_classes or {})
        self._on_row = on_row
        self._user_row_height_func = row_height_func
        self._width_mode = self.convert_enum(width_mode, TableWidthMode)
        self._multiple_sort = multiple_sort
        self._sorted_indices = None  # 排序后的行索引映射
        self._summary_config = summary  # 表尾汇总配置
        # 行高在稍后按 size 档位解析，这里先落 0；row_height setter 会按
        # 「显式 height > 行高回退」重新归一（见 _resolve_summary_height）。
        self._summary_height = 0.0
        # auto_sum 按内容版本缓存（20 万行时每帧全表求和会阻塞渲染）
        self._summary_sum_cache: Dict[str, str] = {}
        self._summary_sum_sig: Optional[Tuple[Any, ...]] = None
        self._row_height_func = row_height_func  # 动态行高函数
        self._row_heights_cache: Optional[List[float]] = None  # 行高缓存
        self._row_offsets_cache: Optional[List[float]] = None  # 行偏移量缓存
        self._row_heights_width: float = -1.0  # 自动换行缓存构建时的可用宽度
        self._row_heights_col_sig: Optional[Tuple[Any, ...]] = None  # 换行列宽签名
        self._row_heights_dirty_rows: Set[int] = set()  # 待增量重算的脏行索引
        self._header_groups = header_groups  # 列分组表头配置
        # 表头分组仅支持 2 级（VT17）：非嵌套=1，存在嵌套=2，更深层级一律钳制。
        self._header_levels = 2 if any("groups" in g for g in (header_groups or [])) else 1
        self._ellipsis = ellipsis  # 内容超长显示省略号
        self._auto_wrap_text = bool(auto_wrap_text)  # 文本自动换行 + 自动行高

        # 水平虚拟滚动状态
        self._h_scroll_offset: float = 0  # 水平滚动偏移量
        self._h_max_scroll: float = 0  # 水平最大滚动距离
        self._h_scrollbar = None  # 水平滚动条
        self._enable_h_scroll: bool = True  # 是否启用水平虚拟滚动

        # 渲染缓存
        self._body_font_cache = None  # 正文字体缓存
        # Table ComponentToken 缓存（类型由 ThemeCacheMixin 声明：按主题 identity 分槽）
        self._component_tokens_cache = None
        self._col_widths_dirty: bool = True  # 列宽缓存是否脏
        self._col_widths_input_w: float = 0  # 列宽计算时的容器宽度
        self._col_content_sig = None  # 内容宽度缓存签名
        self._col_content_width_cache: Dict[str, float] = {}  # 列内容宽度缓存
        self._content_version = 0  # 数据内容版本号（VT9，所有写入路径递增）
        # VT16：custom_render 结果缓存 + 已加入组件树的自定义组件（layout 阶段物化）
        self._custom_render_cache: Dict[Tuple[int, str], Any] = {}
        self._custom_components: Dict[Tuple[int, str], Any] = {}

        # P0 性能优化：精确文本测量缓存
        # 文本测量缓存：LRU 淘汰避免全量清空引起的缓存抖动
        self._text_measure_cache: "LruCache[Tuple[str, int, str, int, bool, float], float]" = LruCache(
            max_size=2000
        )
        self._measure_context: Optional[IGraphicsContext] = None  # 测量用 context（render 阶段注入）
        self._measure_dpi_scale = 1.0  # VT16：DPI 变化时失效文本测量缓存
        # VTable 新增属性
        self._default_column_width = default_column_width
        self._row_key = row_key
        self._empty_tip = empty_tip
        # 空 / 加载 / 错误三态（P0 F-TB-01/02/03）：私有字段先落默认值，
        # 构造器末尾统一走 property setter（loading / error 会惰性建立状态子视图）。
        self._show_empty = True
        self._loading = False
        self._error = None
        self._on_retry = None
        self._state_view = None
        self._state_view_key = None
        # 空态 extra 操作子组件（F-TB-16；空态主体仍是绘制型）
        self._empty_extra: Optional[Component] = None
        self._tooltip_enabled = tooltip_enabled
        self._manual_widths: Dict[str, float] = {}  # 手动调整后的列宽 {col_key: width}
        self._resize_col_idx: Optional[int] = None  # 正在拖拽调整的列索引
        self._resize_start_x: float = 0
        self._resize_start_width: float = 0
        self._hovered_divider: Optional[int] = None  # 悬停的分割线对应的列索引

        # Tooltip
        self._cell_tooltip = None
        self._tooltip_hovered_cell: Optional[Tuple[int, int]] = None
        self._header_tooltip_col: int = -1  # header tooltip 当前显示的列，-1 表示隐藏

        # 单元格编辑状态
        self._editing_cell: Optional[Tuple[int, int]] = None  # (row_idx, col_idx)
        self._editing_value: str = ""
        self._editor_component = None  # 编辑器组件实例（Input/Select）
        self._edit_history: List[Dict] = []  # 撤销栈 [{'row_key', 'col_key', 'old_value', 'new_value'}]
        self._redo_history: List[Dict] = []  # 重做栈
        self._on_cell_edit: Optional[Callable] = cell_edit_cb
        self._edit_error: Optional[str] = None  # 当前编辑校验错误信息

        # 键盘导航状态
        self._focused_cell: Optional[Tuple[int, int]] = None  # (row_idx, col_idx)
        self._keyboard_navigation_enabled: bool = True

        # Key 索引缓存
        self._key_index_cache: Optional[Dict[Any, int]] = None  # row_key -> data_index（懒构建）

        # Checkbox 状态缓存（用于增量更新优化）
        # 结构: Dict[col_key, Tuple[checked_count, total_count]]
        self._checkbox_counts_cache: Dict[str, Tuple[int, int]] = {}
        self._checkbox_cache_signature = None
        # 行选择可选 key / 表头选择态缓存（按数据与选择配置版本失效）
        self._selectable_keys_cache: Optional[List[Any]] = None
        self._selectable_keys_set: Optional[Set[Any]] = None
        self._selectable_keys_sig: Optional[Tuple[Any, ...]] = None
        self._selection_state_cache: Optional[str] = None
        self._selection_state_sig: Optional[Tuple[Any, ...]] = None

        # 列拖拽排序状态
        self._dragging_col_idx: Optional[int] = None  # 正在拖拽的列索引
        self._drag_pending_col: Optional[int] = None  # 按下未确认的列索引（移动超过阈值才进入拖拽）
        self._drag_start_x: float = 0  # 拖拽按下起点 x
        self._drag_start_y: float = 0  # 拖拽按下起点 y

        # 右键菜单状态（window.context_menu 返回的浮层句柄）
        self._context_menu = None

        # 复制粘贴状态（VT14：TSV 文本缓存）
        self._clipboard: Optional[str] = None

        # 创建水平滚动条
        if self._enable_h_scroll and self._scrollbar_mode != ScrollbarMode.NEVER:
            self._h_scrollbar = Scrollbar(
                orientation="horizontal",
                mode=self._scrollbar_mode,
                on_scroll=cast(Callable[..., Any], self._on_h_scrollbar_scroll),
            )
            self.add_child(self._h_scrollbar)

        self.columns = columns or []

        # 树形数据状态必须早于数据初始化（首个显示映射重建就要能识别树形）
        self._init_tree_state()
        self._children_column_name = str(children_column_name)
        self._default_expand_all_rows = bool(default_expand_all_rows)
        self._default_expanded_row_keys = list(default_expanded_row_keys or [])
        self._tree_expanded_row_keys_setting = (
            set(tree_expanded_row_keys) if tree_expanded_row_keys is not None else None
        )
        self._tree_on_expand = on_tree_expand
        if indent_size is not None and (
            isinstance(indent_size, bool)
            or not isinstance(indent_size, (int, float))
            or indent_size < 0
        ):
            raise ValueError(f"Table.indent_size 必须是非负数值或 None，收到 {indent_size!r}")
        self._tree_indent_size = None if indent_size is None else float(indent_size)
        self._tree_expand_on_row_click = bool(tree_expand_on_row_click)

        # 数据初始化: data_source 优先（支持 Signal getter / 普通 list），
        # 其次 row_count + row_builder 懒构建模式
        self._row_count = 0  # _set_data 依赖，先初始化
        if data_source is not None:
            self.data_source = data_source
        elif row_count is not None:
            self._data = []
            self._row_count = row_count
            self._row_builder = row_builder
        else:
            self._data = []
            self._row_count = 0
            self._row_builder = None

        self.stripe = stripe
        self.bordered = bordered
        # 容器表面（F-TB-12）：默认 None = 不绘制；只影响重绘。
        self.background_color = background_color  # type: ignore[assignment]
        self.border_radius = border_radius
        self.row_selection = cast(Any, row_selection)
        self.row_series_number = cast(Any, row_series_number)
        preset = table_metrics(self._size)
        self._row_height_explicit = row_height is not None
        self._header_height_explicit = header_height is not None
        # 构造期写预设值不得被 setter 标记为“用户显式指定”
        self._applying_size_preset = True
        try:
            self.row_height = (
                float(preset["row_height"]) if row_height is None else float(row_height)
            )
            self.header_height = (
                float(preset["header_height"]) if header_height is None else float(header_height)
            )
        finally:
            self._applying_size_preset = False
        if self._expandable:
            self._row_height_func = self._combined_row_height
        self._on_row_click = on_row_click
        self._on_cell_double_click = on_cell_double_click
        self._on_row_double_click = on_row_double_click
        self._on_change = on_change
        self._on_cell_click = on_cell_click

        # 事件回调的 self 类型为宿主 Protocol；注册时收窄为普通 Callable，
        # 避免 mypy 因 VirtualTable 与 Protocol 的结构性检查产生误报。
        self.on(EventType.MOUSE_MOVE, cast(Callable[..., Any], self._handle_mouse_move))
        self.on(EventType.MOUSE_LEAVE, cast(Callable[..., Any], self._handle_mouse_leave))
        self.on(EventType.MOUSE_DOWN, cast(Callable[..., Any], self._handle_mouse_down))
        self.on(EventType.MOUSE_UP, cast(Callable[..., Any], self._handle_mouse_up))
        self.on(EventType.MOUSE_DOUBLE_CLICK, cast(Callable[..., Any], self._handle_double_click))
        self.on(EventType.CONTEXT_MENU, cast(Callable[..., Any], self._handle_right_click))
        self.on(EventType.KEY_DOWN, cast(Callable[..., Any], self._handle_key_down))
        # 滚轮由 _VirtualScrollContainer 统一注册 _handle_mouse_wheel_event（VT3）：
        # 包装器完成 MouseInputEvent 类型检查 + hit_test 后动态分派到本类覆盖的
        # _handle_mouse_wheel，此处不得重复注册，否则一次滚轮会走两遍（80 而非 40）。

        # 空 / 加载 / 错误三态属性（放在全部内部状态初始化之后：setter 会读取
        # 交互 / 渲染状态并可能建立 / 移除状态子视图。优先级 loading > error > 空态）。
        self.show_empty = show_empty
        self.on_retry = on_retry
        self.error = error
        self.loading = loading

    @property
    def on_change(self):
        """用户排序/筛选后的统一回调（可运行时替换/置 None）。"""
        return self._on_change

    @on_change.setter
    def on_change(self, value):
        self._on_change = value

    def _emit_table_change(self, action: str):
        if self._on_change is None:
            return
        sorter_items = self.sort_state
        sorter: Any = None if not sorter_items else (sorter_items[0] if len(sorter_items) == 1 else sorter_items)
        self._on_change(sorter, {"action": action})

    def _reset_interaction_state(self):
        """卸载 / 重挂载时重置所有瞬时交互状态（VT15）。

        ``unmount`` 只清理订阅并保留属性绑定；编辑态、右键菜单、tooltip、
        拖拽与 hover 若不清掉，重挂载后会作为僵尸状态继续参与命中与渲染。
        """
        if self._editing_cell is not None or self._editor_component is not None:
            self._teardown_editor()
        self.close_context_menu()
        self._hovered_row = -1
        self._hovered_col = -1
        self._hovered_divider = None
        self._tooltip_hovered_cell = None
        self._header_tooltip_col = -1
        self._cell_tooltip = None
        self._resize_col_idx = None
        self._dragging_col_idx = None
        self._drag_pending_col = None
        self._edit_error = None
        self.request_repaint()

    # ==================== 命中测试：空态 extra 操作组件 ====================

    def find_component_at(self, x: float, y: float):
        """命中测试：既有表格命中之后补空态 ``extra`` 操作组件下探（F-TB-16）。

        空态主体是绘制型（不占 ``_state_view``），只有 dict
        ``empty_tip["extra"]`` 是真实子组件；若不在此下探，操作按钮只能被
        绘制而收不到点击 / hover。区域守卫与 ``_body_clip`` 绘制裁剪同源。
        """
        result = super().find_component_at(x, y)
        if result is not self:
            return result
        extra = getattr(self, "_empty_extra", None)
        if extra is None or not getattr(extra, "visible", False):
            return result
        if getattr(extra, "width", 0) <= 0 or getattr(extra, "height", 0) <= 0:
            return result
        body = self._body_clip()
        if extra.offset_y + extra.height <= body[1] or extra.offset_y >= body[1] + body[3]:
            return result
        found = extra.find_component_at(x - extra.offset_x, y - extra.offset_y)
        if found:
            return found
        return result

    # ==================== P1：size / 行样式 / onRow / 展开行 ====================

    @property
    def size(self) -> ComponentSize:
        return self._size

    @size.setter
    def size(self, value: Union[ComponentSize, str]):
        converted = self.convert_enum(value, ComponentSize)
        if self._size == converted:
            return
        self._size = converted
        preset = table_metrics(converted)
        self._applying_size_preset = True
        try:
            if not self._row_height_explicit:
                self.row_height = float(preset["row_height"])
            if not self._header_height_explicit:
                self.header_height = float(preset["header_height"])
        finally:
            self._applying_size_preset = False
        self.request_layout()

    @property
    def right_frozen_col_count(self) -> int:
        return self._right_frozen_col_count

    @right_frozen_col_count.setter
    def right_frozen_col_count(self, value: int):
        normalized = max(0, int(value))
        if self._right_frozen_col_count == normalized:
            return
        self._right_frozen_col_count = normalized
        self._invalidate_col_widths()
        self.request_layout()

    @property
    def row_selection(self) -> Optional[TableRowSelection]:
        """行选择配置（None = 不显示选择列）。"""
        return self._row_selection

    @row_selection.setter
    def row_selection(self, value: Optional[Union[Mapping[str, Any], TableRowSelection]]):
        if self._row_series_selection and value is not None:
            raise ValueError(
                "row_series_number 已承载行选择（cell_type=checkbox/radio），不能再设置 row_selection"
            )
        selection = TableRowSelection.from_value(value)
        previous = self._row_selection
        self._row_selection = selection
        if selection is None:
            self._selected_keys.clear()
            self._remove_selection_column()
        else:
            if selection.controlled:
                self._selected_keys = set(selection.selected_row_keys or [])
            elif previous is None and not self._selection_defaults_applied:
                self._selected_keys = set(selection.default_selected_row_keys or [])
                self._selection_defaults_applied = True
            self._sync_selection_column(selection)
        self._invalidate_col_widths()
        self.request_layout()
        self.request_repaint()

    def _sync_selection_column(self, selection: TableRowSelection) -> None:
        column = TableColumn(
            key=self._SELECTION_COLUMN_KEY,
            data_index=self._SELECTION_COLUMN_KEY,
            title=selection.column_title,
            # antd：tableSelectionColumnWidth = controlHeight(32)
            width=(
                selection.column_width
                if selection.column_width is not None
                else table_metrics(self._size)["selection_column_width"]
            ),
            align=TableColumnAlign.CENTER,
            cell_type=TableCellType.RADIO if selection.is_radio else TableCellType.CHECKBOX,
            resizable=False,
        )
        self._selection_column = column
        columns = list(self._columns)
        if columns and columns[0] is not None and columns[0].key == self._SELECTION_COLUMN_KEY:
            columns[0] = column
        elif columns and columns[0] is self._row_series_column:
            columns.insert(1, column)
        else:
            columns.insert(0, column)
        self._columns = columns

    def _remove_selection_column(self) -> None:
        self._selection_column = None
        self._columns = [
            col for col in self._columns if col.key != self._SELECTION_COLUMN_KEY
        ]

    @property
    def row_series_number(self) -> Optional[TableRowSeriesNumber]:
        """行序号列配置（None = 不显示行序号列）。"""
        return self._row_series_number

    @row_series_number.setter
    def row_series_number(
        self, value: Optional[Union[bool, Mapping[str, Any], TableRowSeriesNumber]]
    ):
        config = TableRowSeriesNumber.from_value(value)
        previous_type = (
            self._row_series_number.selection_type if self._row_series_number is not None else None
        )
        if config is not None and config.selection_type:
            if self._row_selection is not None and not self._row_series_selection:
                raise ValueError(
                    "row_series_number 承载行选择时不能再设置 row_selection"
                )
            self._row_selection = TableRowSelection(
                type=config.selection_type,
                on_change=config.on_change,
                check_strictly=config.check_strictly,
            )
            self._row_series_selection = True
            if previous_type != config.selection_type:
                self._selected_keys.clear()
        elif self._row_series_selection:
            self._row_selection = None
            self._selected_keys.clear()
            self._row_series_selection = False
        self._row_series_number = config
        self._sync_row_series_column()
        self._invalidate_col_widths()
        self.request_layout()
        self.request_repaint()

    def _sync_row_series_column(self) -> None:
        columns = [col for col in self._columns if col.key != self._ROW_SERIES_COLUMN_KEY]
        config = self._row_series_number
        if config is None:
            self._row_series_column = None
        else:
            title = config.title
            if config.header_icon:
                title = f"{config.header_icon} {title}".strip()
            column = TableColumn(
                key=self._ROW_SERIES_COLUMN_KEY,
                data_index=self._ROW_SERIES_COLUMN_KEY,
                title=title,
                width=config.width,
                align=TableColumnAlign.CENTER,
                resizable=not config.disable_column_resize,
            )
            self._row_series_column = column
            columns.insert(0, column)
        self._columns = columns

    def _visible_user_columns(self) -> List[TableColumn]:
        """用户列（不含表格自建的 row_selection / row_series_number 内部列）。"""
        return [
            col
            for col in self._columns
            if col is not self._selection_column and col is not self._row_series_column
        ]

    @property
    def expandable(self) -> bool:
        return self._expandable

    @property
    def expanded_row_keys(self) -> Set[Any]:
        return set(self._expanded_row_keys)

    @expanded_row_keys.setter
    def expanded_row_keys(self, value: Optional[Set[Any]]):
        self._expanded_row_keys = set(value or set())
        self._invalidate_row_heights()
        self.request_layout()

    def _get_row_base_height(self, row_idx: int) -> float:
        data = self._get_row_data(row_idx)
        base = self._row_height
        if data is not None and self._user_row_height_func is not None:
            try:
                base = max(self._row_height * 0.5, float(self._user_row_height_func(data, row_idx)))
            except Exception:
                base = self._row_height
        if self._auto_wrap_text and data is not None:
            base = max(base, self._auto_wrap_height(data, row_idx))
        return base

    def _combined_row_height(self, row_data: Dict, row_idx: int) -> float:
        base = self._get_row_base_height(row_idx)
        key = self._get_row_key(self._resolve_row_index(row_idx))
        if self._expandable and key in self._expanded_row_keys:
            return base + self._expand_height
        return base

    def _is_row_expanded_at(self, row_idx: int) -> bool:
        if not self._expandable:
            return False
        key = self._get_row_key(self._resolve_row_index(row_idx))
        return key in self._expanded_row_keys

    def toggle_row_expand(self, row_key: Any) -> None:
        """切换指定行 key 的展开状态。"""
        if not self._expandable:
            return
        expanded = row_key not in self._expanded_row_keys
        if expanded:
            self._expanded_row_keys.add(row_key)
        else:
            self._expanded_row_keys.discard(row_key)
        self._invalidate_row_heights()
        self._clamp_focused_cell()
        self.request_layout()
        self.request_repaint()
        if self._on_expand is not None:
            record = self.get_record_by_key(row_key) if self._row_key else None
            if record is None:
                data_idx = self._resolve_row_index(int(row_key)) if isinstance(row_key, int) else -1
                record = self._get_row_data(data_idx) if data_idx >= 0 else {}
            self._on_expand(expanded, record or {})

    def toggle_row_expand_at(self, display_index: int) -> None:
        """按显示行索引切换展开状态。"""
        data_idx = self._resolve_row_index(display_index)
        if data_idx < 0:
            return
        self.toggle_row_expand(self._get_row_key(data_idx))

    def _row_style(self, row_idx: int, row_data: Dict) -> Dict:
        if self._row_class_name is None:
            return {}
        try:
            result = self._row_class_name(row_data, row_idx)
        except Exception:
            return {}
        if result is None:
            return {}
        if isinstance(result, str):
            return dict(self._row_classes.get(result, {}))
        if isinstance(result, dict):
            return dict(result)

    def _row_event_handlers(self, row_data: Dict, row_idx: int) -> Dict:
        if self._on_row is None:
            return {}
        try:
            return dict(self._on_row(row_data, row_idx) or {})
        except Exception:
            return {}

    def _layout_expand_components(self) -> None:
        if not self._expandable or self._expand_render is None:
            return
        start_row, end_row = self._get_visible_row_range()
        live: Set[Any] = set()
        for row_idx in range(start_row, end_row + 1):
            if row_idx < 0 or row_idx >= self._get_total_row_count():
                continue
            if not self._is_row_expanded_at(row_idx):
                continue
            data_idx = self._resolve_row_index(row_idx)
            key = self._get_row_key(data_idx)
            record = self._get_row_data(row_idx)
            if record is None:
                continue
            live.add(key)
            component = self._expand_components.get(key)
            if component is None:
                component = self._expand_render(record, row_idx)
                if component is None:
                    continue
                self._expand_components[key] = component
                self.add_child(component)
            base_h = self._get_row_base_height(row_idx)
            row_y = self._header_height + self._get_row_y_position(row_idx) - self.scroll_offset + base_h
            width = max(0.0, self.width - self._v_scrollbar_width)
            component.layout(BoxConstraints.tight(width, self._expand_height))
            component.set_bounds_internal(0, row_y, width, self._expand_height)
        for key in list(self._expand_components):
            if key in live:
                continue
            component = self._expand_components.pop(key)
            if component.parent is self:
                self.remove_child(component)

    def _render_expand_details(self, context: IGraphicsContext) -> None:
        if not self._expandable:
            return
        body = self._body_clip()
        col_widths = self._get_col_widths(self.width - self._v_scrollbar_width)
        left = sum(col_widths[: max(0, min(self._frozen_col_count, len(col_widths)))])
        right_count = max(0, min(self._right_frozen_col_count, len(col_widths) - self._frozen_col_count))
        right = sum(col_widths[len(col_widths) - right_count :]) if right_count else 0.0
        clip_width = max(0.0, self.width - self._v_scrollbar_width - right - left)
        context.save_clip()
        context.clip_rect(left, body[1], clip_width, body[3])
        for component in self._expand_components.values():
            if component.visible:
                component.paint(context)
        context.restore_clip()

    def _expand_caret_geometry(self) -> Optional[Tuple[float, float, float]]:
        """展开三角几何 ``(首列左边界, 热区左, 热区右)``；首列不可见返回 None。

        VTable 模型：三角属于首列单元格内容，随首列横向滚动 / 冻结规则移动，
        热区为「首列左边界起 ``expand_caret_width``（默认 14px）」被视口裁剪后的
        区间。渲染与命中必须共用。
        """
        col_widths = self._get_col_widths(self.width - self._v_scrollbar_width)
        if not col_widths:
            return None
        metrics = table_metrics()
        first_x = self._col_x_starts(col_widths)[0]
        left = max(0.0, first_x)
        right = min(
            first_x + min(col_widths[0], float(metrics["expand_caret_width"])),
            self.width - self._v_scrollbar_width,
        )
        if right <= left:
            return None
        return (first_x, left, right)

    def _expand_caret_hit_range(self) -> Optional[Tuple[float, float]]:
        """展开三角外扩命中带（F-TB-17）：视觉三角外扩到短边 ≥24 的横向区间。

        视觉几何不变（三角仍是首列左侧手绘图形，见 ``_render_expand_carets``）；
        命中以视觉三角矩形为基准经 :func:`expand_hit_rect` 外扩，再钳到首列
        可见区间——外扩只在本列内放宽，不抢占相邻列单元格点击。

        首列已水平滚出（``first_x < 0``，三角被视口裁剪）时返回 None：此时
        热区与视觉裁剪带同源（沿用首列左 ``expand_caret_width`` 视觉带），避免
        外扩区压住首列剩余可见内容。
        """
        geometry = self._expand_caret_geometry()
        if geometry is None:
            return None
        first_x = geometry[0]
        if first_x < 0:
            return None
        metrics = table_metrics()
        icon_x = first_x + float(metrics["expand_column_padding"])
        icon_width = max(
            1.0, float(metrics["expand_icon_size"]) - float(metrics["expand_column_padding"])
        )
        hit_x, _hit_y, hit_w, _hit_h = expand_hit_rect(icon_x, 0.0, icon_width, HIT_MIN_SIZE)
        col_widths = self._get_col_widths(self.width - self._v_scrollbar_width)
        if not col_widths:
            return None
        content_right = float(self.width - self._v_scrollbar_width)
        first_col_right = min(first_x + float(col_widths[0]), content_right)
        left = max(0.0, hit_x)
        if left + hit_w > first_col_right:
            # 首列起点贴表格左缘（或首列较窄）：向右平移，尽量保持 ≥24 命中
            left = max(0.0, first_col_right - hit_w)
        right = min(left + hit_w, first_col_right)
        if right <= left:
            return None
        return (left, right)

    def _try_expand_caret_press(self, event) -> bool:
        """展开三角外扩命中（F-TB-17）：命中返回 True 并消费按下事件。

        与 events mixin 的交互闸门保持一致（disabled / loading-error 不响应、
        编辑态先让原逻辑提交编辑）；命中后切换行展开，视觉与布局不变。
        """
        if getattr(event, "type", None) is not EventType.MOUSE_DOWN:
            # 直接调用本方法的合成事件（测试 / 内部转发）可能没有 type：只走原逻辑
            return False
        if not hasattr(event, "mouse") or not event.mouse:
            return False
        if self.disabled or self._state_blocking() or self._editing_cell is not None:
            return False
        if not (self._expandable and self._expand_on_row_click):
            return False
        # 仅当按下命中表格自身（外扩带是表格自绘区域）：子组件冒泡上来的
        # 按下（展开区内的子组件 / 滚动条）不得被误判成三角点击
        if getattr(event, "target", None) is not self:
            return False
        local_x, local_y = event.local_x, event.local_y
        if local_y < self._header_height:
            return False
        # 首列是内部选择 / 行序号列时，原逻辑优先处理该列的点击（行选择等），
        # 不得被三角外扩带抢走；这里保持同一优先级。
        clicked_col = self._get_col_at(local_x)
        if 0 <= clicked_col < len(self._columns):
            clicked = self._columns[clicked_col]
            if self._is_selection_column(clicked) or self._is_row_series_column(clicked):
                return False
        row_idx = self._get_row_idx_at_y(local_y)
        if row_idx < 0 or row_idx >= self._get_total_row_count():
            return False
        if self._get_row_data(row_idx) is None:
            return False
        hit_range = self._expand_caret_hit_range()
        if hit_range is None:
            return False
        left, right = hit_range
        if not (left <= local_x < right):
            return False
        self.toggle_row_expand_at(row_idx)
        event.stop_propagation()
        return True

    def _handle_mouse_down(self, event):
        """按下：先判展开三角外扩命中，未命中再走 events mixin 原逻辑。

        events mixin 只按首列左侧视觉带（``expand_caret_width``）判三角点击；
        这里先用 :meth:`_expand_caret_hit_range` 的 ≥24 命中带接管，其余交互
        （表头排序 / 列宽拖拽 / 行选择 / 单元格编辑）完全保持原路径。
        """
        if self._try_expand_caret_press(event):
            return
        super()._handle_mouse_down(event)

    def _render_expand_carets(self, context: IGraphicsContext) -> None:
        """首列左侧绘制展开指示三角（点击热区内切换，见 ``_expand_caret_geometry``）。

        与数据行一致裁剪到 body 矩形：可见行范围含 overscan 缓冲，且展开行改变
        行高后三角可能落在视口外，不裁剪会画到表格下方 / 表头上方。
        """
        if not self._expandable:
            return
        geometry = self._expand_caret_geometry()
        if geometry is None:
            return
        first_x, clip_left, clip_right = geometry
        # 手绘三角几何统一读 table metrics（默认值 = 迁移前字面量，零视觉变化）：
        # 三角 x 区间 = 首列左 + expand_column_padding … icon_size - padding，
        # 上下半高与展开态上边偏移来自 ``expand_caret_half_height`` /
        # ``expand_caret_top_offset``。
        metrics = table_metrics()
        padding = float(metrics["expand_column_padding"])
        icon_width = float(metrics["expand_icon_size"]) - padding
        caret_x0 = first_x + padding
        caret_x1 = caret_x0 + icon_width
        caret_mid_x = caret_x0 + icon_width / 2
        half_height = float(metrics["expand_caret_half_height"])
        top_offset = float(metrics["expand_caret_top_offset"])
        body = self._body_clip()
        start_row, end_row = self._get_visible_row_range()
        color = self._tokens()["muted"]
        expand_bg = self._tokens()["expand_icon_bg"]
        context.save_clip()
        context.clip_rect(clip_left, body[1], clip_right - clip_left, body[3])
        for row_idx in range(start_row, end_row + 1):
            if row_idx >= self._get_total_row_count():
                break
            row_y = self._header_height + self._get_row_y_position(row_idx) - self.scroll_offset
            base_h = self._get_row_base_height(row_idx)
            cy = row_y + base_h / 2
            expanded = self._is_row_expanded_at(row_idx)
            if expand_bg.a > 0:
                context.draw_rectangle(
                    Rect(
                        caret_x0 - 2.0,
                        cy - half_height - 2.0,
                        icon_width + 4.0,
                        (half_height + 2.0) * 2.0,
                    ),
                    fill_color=expand_bg,
                )
            if expanded:
                points = [
                    (caret_x0, cy - top_offset),
                    (caret_x1, cy - top_offset),
                    (caret_mid_x, cy + half_height),
                ]
            else:
                points = [
                    (caret_x0, cy - half_height),
                    (caret_x0, cy + half_height),
                    (caret_x1, cy),
                ]
            context.draw_polygon(points, fill_color=color)
        context.restore_clip()

    def unmount(self):
        """卸载时清理资源"""
        from ....theme import theme_manager

        theme_manager.remove_listener(self._on_theme_changed)
        self._reset_interaction_state()
        super().unmount()

    def on_mount(self):
        """挂载时注册主题切换监听（缓存失效 + 重布局重绘）

        B3-3：卸载期间收不到主题切换事件，``_body_font_cache``（正文字体）、
        文本测量缓存与内容宽缓存可能仍是旧主题快照。重挂载时按当前主题重建，
        否则“卸载 → 切 compact → 重挂载”后正文仍是旧字号（表头逐帧读主题，会与
        正文不一致）。缓存失效后挂载期切换仍由 ``_on_theme_changed`` 负责。
        """
        super().on_mount()
        self._reset_interaction_state()
        self._invalidate_theme_cache()
        self._invalidate_text_measure_cache()
        self._invalidate_content_cache()
        # 卸载期间字体/主题可能变化：自动换行与动态行高缓存一并失效
        self._invalidate_row_heights()
        from ....theme import theme_manager

        theme_manager.add_listener(self._on_theme_changed)

    def _on_theme_changed(self, theme_name: str):
        """主题切换：清空字体/列宽缓存、重应用档位几何并强制重布局重绘"""
        cast(Callable[[], Any], self._invalidate_theme_cache)()
        cast(Callable[[], Any], self._invalidate_text_measure_cache)()
        # 字体变化会改变 AUTO/MAX 内容宽：走统一内容失效链（VT9）
        self._invalidate_content_cache()
        # 字体 / 字号变化会影响自动换行与动态行高
        self._invalidate_row_heights()
        # 行高 / 表头高的默认值同样来自当前主题 metrics；未显式指定时
        # 跟随新主题重算（与 size setter 同一逻辑，P2-3）。
        if not (self._row_height_explicit and self._header_height_explicit):
            preset = table_metrics(self._size)
            self._applying_size_preset = True
            try:
                if not self._row_height_explicit:
                    self.row_height = float(preset["row_height"])
                if not self._header_height_explicit:
                    self.header_height = float(preset["header_height"])
            finally:
                self._applying_size_preset = False
        self.request_layout()
        self.request_repaint()

    # ===== VTable 风格公开接口 =====
