"""Cascader 级联选择：省市区 / 多级分类等逐级选择。

对齐 AntD ``Cascader``（options / value / change_on_select / display_render /
allow_clear / show_search / load_data / multiple / max_tag_count / expand_trigger /
separator / placement / status / field_names）。面板为 ``AnchoredPanel``（popover 层），
每级一列 ``ListView``；多选使用自绘复选框；懒加载支持同步与 awaitable。
"""

import asyncio
import inspect
from typing import Any, Callable, Coroutine, Dict, List, Optional, Sequence, Tuple, Union, cast

from ...core import Color, Rect
from ...core.background import run_in_background
from ...core.events import EventType
from ...core.logger import logger
from ...platform.rendering import IGraphicsContext
from ...platform.window import CursorType
from ...theme import theme_manager
from .._focus_ring import focus_ring_bounds, paint_focus_ring
from .._hit_area import contains_hit, expand_hit_rect
from .._metrics import cascader_metrics, resolve_component_tokens
from .._selection_controls import paint_checkbox
from ..core import BoxConstraints, Component
from ..display.icons import Close, Down, Right
from ..display.text import Text
from ..enums import CascaderExpandTrigger, ComponentSize, ScrollbarMode, ValidateStatus
from ..feedback._shadow import paint_shadow_group, shadow_group_bounds
from ..layouts.container import Container
from ..layouts.list_view import ListView
from ..layouts.row import Row
from ..overlay.anchored_panel import AnchoredPanel
from ..overlay.placement import OverlaySide
from ._chip import SelectionChip
from ._trigger import ThemeListenerMixin
from .input import Input

# 文本常量（几何 / 间距一律读 ``cascader_metrics()``）
_LOADING_TEXT = "加载中…"
_EMPTY_TEXT = "无数据"
_NO_RESULT_TEXT = "无匹配结果"

_FIELD_NAMES = ("label", "value", "children", "disabled")


class CascaderOption:
    """级联选项（children=None 表示未加载 / 无子级，配合 ``load_data`` 懒加载）。"""

    def __init__(
        self,
        value: Any = None,
        label: str = "",
        children: Optional[List["CascaderOption"]] = None,
        disabled: bool = False,
        is_leaf: Optional[bool] = None,
    ):
        self.value = value if value is not None else label
        self.label = str(label)
        self.children = children
        self.disabled = bool(disabled)
        self.is_leaf = is_leaf

    def __repr__(self) -> str:
        return f"CascaderOption(value={self.value!r}, label={self.label!r})"


def _normalize_options(
    raw: Sequence[Any],
    field_names: Optional[Dict[str, str]],
) -> List[CascaderOption]:
    names = {"label": "label", "value": "value", "children": "children", "disabled": "disabled"}
    if field_names:
        unknown = set(field_names) - set(_FIELD_NAMES)
        if unknown:
            raise ValueError(f"Cascader.field_names 含未知 key: {sorted(unknown)}")
        names.update(field_names)
    result: List[CascaderOption] = []
    for index, item in enumerate(raw):
        if isinstance(item, CascaderOption):
            result.append(item)
            continue
        if not isinstance(item, dict):
            raise ValueError(
                f"Cascader options[{index}] 只接受 dict / CascaderOption，收到 {type(item).__name__}"
            )
        label_key = names["label"]
        value_key = names["value"]
        children_key = names["children"]
        disabled_key = names["disabled"]
        if label_key not in item:
            raise ValueError(f"Cascader options[{index}] 缺少 label 键 {label_key!r}")
        label = item[label_key]
        value = item.get(value_key, label)
        raw_children = item.get(children_key)
        children = (
            _normalize_options(raw_children, field_names)
            if isinstance(raw_children, (list, tuple))
            else None
        )
        is_leaf = item.get("is_leaf")
        result.append(
            CascaderOption(
                value=value,
                label=str(label),
                children=children,
                disabled=bool(item.get(disabled_key, False)),
                is_leaf=None if is_leaf is None else bool(is_leaf),
            )
        )
    return result


class _CheckMark(Component):
    """多选复选框（16px 方块；checked 填充主色 + 对勾线）。"""

    def __init__(self, checked: bool, size: float, disabled: bool = False, **kwargs):
        super().__init__(**kwargs)
        self.checked = checked
        self.size = size
        self.disabled = disabled

    def get_preferred_size(self) -> Tuple[float, float]:
        return (self.size, self.size)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        self.width, self.height = constraints.constrain(self.size, self.size)
        return (self.width, self.height)

    def find_component_at(self, x: float, y: float):
        return None

    def render(self, context: IGraphicsContext):
        paint_checkbox(
            context,
            0.0,
            0.0,
            self.width,
            checked=self.checked,
            disabled=self.disabled,
        )


class _CascaderPanel(AnchoredPanel):
    """级联面板：多列 ListView / 搜索结果列 / 搜索框。"""

    default_layer = None

    def __init__(self, cascader: "Cascader"):
        super().__init__(
            cascader,
            anchor=cascader,
            preferred_side=cascader.placement,
            gap=4.0,
            dismiss_on_outside_click=True,
            consume_outside_press=False,
        )
        self._cascader = cascader
        self._columns: List[ListView] = []
        self._search_input: Optional[Input] = None
        self._column_options: List[List[List[CascaderOption]]] = []
        self._column_rows: List[List[Container]] = []
        self._focus_col = 0
        self._focus_row = 0
        self._hover_row: Optional[Container] = None

    def _on_overlay_outside_press(self, x: float, y: float):
        self._cascader._request_open(False)

    # ==================== 构建 ====================

    def _clear_columns(self) -> None:
        for column in self._columns:
            if column.parent is self:
                self.remove_child(column)
        self._columns = []
        self._column_options = []
        self._column_rows = []
        self._hover_row = None

    def _ensure_search_input(self):
        if self._search_input is None:
            # borderless：面板内搜索行不加独立边框，与 Select / Tree 的下拉搜索保持一致
            self._search_input = Input(
                placeholder="搜索",
                size="small",
                variant="borderless",
                allow_clear=True,
                on_change=self._cascader._handle_search_change,
            )
            self._search_input.on(EventType.KEY_DOWN, self._cascader._handle_search_key)
        if self._search_input.parent is not self:
            self.add_child(self._search_input)
        return self._search_input

    def _make_row(
        self,
        option: CascaderOption,
        column_index: int,
        path: List[CascaderOption],
        checked: bool,
        show_checkbox: bool,
        is_active: bool,
    ) -> Container:
        cascader = self._cascader
        t = theme_manager.current_theme
        tokens = resolve_component_tokens("Cascader")
        metrics = cascader_metrics(cascader.size)
        row_padding_x = metrics["row_padding_x"]
        row_gap = metrics["row_gap"]
        row_h = float(metrics["item_height"])
        option_pad_y = metrics["option_padding_y"]
        font_size = metrics["font_size"]
        is_selected = checked if cascader.multiple else is_active
        if option.disabled:
            label_color = tokens["option_disabled_text"]
        elif is_selected:
            label_color = tokens["option_selected_color"]
        else:
            label_color = tokens["option_text"]
        row_children: List[Component] = []
        if show_checkbox:
            row_children.append(
                _CheckMark(
                    checked=checked,
                    size=float(metrics["checkbox_size"]),
                    disabled=option.disabled,
                )
            )
        row_children.append(
            Text(
                text=option.label,
                font_size=font_size,
                color=label_color,
                selectable=False,
                strong=is_selected,
            )
        )

        has_children = bool(option.children) or (
            option.children is None
            and option.is_leaf is not True
            and cascader.load_data is not None
        )
        if has_children:
            row_children.append(
                Right(size=float(metrics["icon_size"]), color=tokens["option_arrow"])
            )

        base_bg = tokens["option_selected_bg"] if is_selected else None
        if option.disabled:
            base_bg = None

        row = Container(
            width=int(metrics["menu_width"]),
            height=int(row_h),
            color=base_bg,
            border_radius=t.border_radius_sm,
            padding=(row_padding_x, option_pad_y, row_padding_x, option_pad_y),
            child=Row(
                children=row_children,
                spacing=row_gap,
                main_axis_size="min",
                cross_axis_align="center",
            ),
        )

        def on_enter(event):
            if option.disabled:
                row.set_cursor(CursorType.NO)
                return
            if base_bg is None:
                row.bg_color = tokens["option_hover_bg"]
            self._hover_row = row
            if cascader.expand_trigger == CascaderExpandTrigger.HOVER and has_children:
                cascader._expand_path(path)

        def on_leave(event):
            if row is self._hover_row:
                self._hover_row = None
            row.bg_color = base_bg
            row.set_cursor(CursorType.ARROW)

        def on_click(event):
            cascader._handle_option_click(option, path)

        row.on(EventType.MOUSE_ENTER, on_enter)
        row.on(EventType.MOUSE_LEAVE, on_leave)
        row.on(EventType.MOUSE_CLICK, on_click)
        setattr(row, "_cascader_base_bg", base_bg)
        return row

    def _make_plain_row(self, text: str) -> Container:
        """占位行（无数据 / 无匹配 / 加载中）：不可点、无悬停反馈。"""
        tokens = resolve_component_tokens("Cascader")
        t = theme_manager.current_theme
        metrics = cascader_metrics(self._cascader.size)
        return Container(
            width=int(metrics["menu_width"]),
            height=int(metrics["item_height"]),
            border_radius=t.border_radius_sm,
            padding=(metrics["row_padding_x"], 0, metrics["row_padding_x"], 0),
            child=Text(
                text=text,
                font_size=metrics["font_size"],
                color=tokens["empty_text"],
                selectable=False,
                ellipsis=True,
            ),
        )

    def _make_search_row(self, path: List[CascaderOption]) -> Container:
        """搜索结果行：完整路径文案 + 悬停高亮 + 点击即选中（对齐 antd 搜索下拉）。"""
        cascader = self._cascader
        t = theme_manager.current_theme
        tokens = resolve_component_tokens("Cascader")
        metrics = cascader_metrics(cascader.size)
        label = cascader.separator.join(opt.label for opt in path)
        checked = cascader.multiple and cascader._is_multi_checked(path)
        row_children: List[Component] = []
        if cascader.multiple:
            row_children.append(
                _CheckMark(
                    checked=cascader._is_multi_checked(path),
                    size=float(metrics["checkbox_size"]),
                )
            )
        row_children.append(
            Text(
                text=label,
                font_size=metrics["font_size"],
                color=tokens["option_selected_color"] if checked else tokens["option_text"],
                selectable=False,
                ellipsis=True,
                strong=checked,
            )
        )
        base_bg = tokens["option_selected_bg"] if checked else None
        row = Container(
            width=int(metrics["menu_width"]),
            height=int(metrics["item_height"]),
            color=base_bg,
            border_radius=t.border_radius_sm,
            padding=(
                metrics["row_padding_x"],
                metrics["option_padding_y"],
                metrics["row_padding_x"],
                metrics["option_padding_y"],
            ),
            child=Row(
                children=row_children,
                spacing=metrics["row_gap"],
                main_axis_size="min",
                cross_axis_align="center",
            ),
        )

        def on_enter(event):
            if base_bg is None:
                row.bg_color = tokens["option_hover_bg"]
            row.set_cursor(CursorType.HAND)
            self._hover_row = row

        def on_leave(event):
            row.bg_color = base_bg
            row.set_cursor(CursorType.ARROW)
            if row is self._hover_row:
                self._hover_row = None

        def on_click(event):
            cascader._select_search_path(path)

        row.on(EventType.MOUSE_ENTER, on_enter)
        row.on(EventType.MOUSE_LEAVE, on_leave)
        row.on(EventType.MOUSE_CLICK, on_click)
        setattr(row, "_cascader_base_bg", base_bg)
        return row

    def _build_column(self, options: List[CascaderOption], column_index: int, path: List[CascaderOption]) -> None:
        cascader = self._cascader
        rows: List[Container] = []
        column_paths: List[List[CascaderOption]] = []
        if not options and cascader._loading_column != column_index:
            rows.append(self._make_plain_row(_EMPTY_TEXT))
            column_paths.append([])
        for option in options:
            option_path = path + [option]
            checked = cascader._is_multi_checked(option_path)
            expandable = bool(option.children) or (
                option.children is None
                and option.is_leaf is not True
                and cascader.load_data is not None
            )
            show_checkbox = cascader.multiple and (cascader.change_on_select or not expandable)
            is_active = (
                column_index < len(cascader._active_path)
                and cascader._active_path[column_index] is option
            )
            rows.append(
                self._make_row(option, column_index, option_path, checked, show_checkbox, is_active)
            )
            column_paths.append(option_path)
        if cascader._loading_column == column_index:
            rows.append(self._make_plain_row(_LOADING_TEXT))
            column_paths.append([])

        list_view = ListView(
            children=cast(List[Component], list(rows)),
            spacing=0,
            padding=0,
            scrollbar_mode=ScrollbarMode.THUMB_ONLY,
        )
        self.add_child(list_view)
        self._columns.append(list_view)
        self._column_rows.append(rows)
        self._column_options.append(column_paths)

    def _build_search_results(self, query: str) -> None:
        cascader = self._cascader
        matches = cascader._search_matches(query)
        rows: List[Container] = []
        column_paths: List[List[CascaderOption]] = []
        if not matches:
            rows.append(self._make_plain_row(_NO_RESULT_TEXT))
            column_paths.append([])
        for path in matches:
            rows.append(self._make_search_row(path))
            column_paths.append(list(path))
        list_view = ListView(
            children=cast(List[Component], list(rows)),
            spacing=0,
            padding=0,
            scrollbar_mode=ScrollbarMode.THUMB_ONLY,
        )
        # 必须挂进面板子树：面板 render 只是手动 paint 各列，命中测试仍走 children，
        # 漏加会导致搜索结果"可见但点不动"
        # 搜索结果列同样是真实子组件：不入 _children 会被命中测试遍历不到，
        # 搜索项点击 / 悬停完全无响应（P1）。
        self.add_child(list_view)
        self._columns.append(list_view)
        self._column_rows.append(rows)
        self._column_options.append(column_paths)

    def clear_search(self) -> None:
        """清空搜索词（关闭面板时调用，避免下次打开残留旧关键字）。"""
        if self._search_input is not None:
            self._search_input.value = ""

    def _rebuild(self) -> None:
        cascader = self._cascader
        self._clear_columns()
        if not cascader._is_open:
            return
        if cascader.show_search:
            self._ensure_search_input()
        elif self._search_input is not None and self._search_input.parent is self:
            self.remove_child(self._search_input)

        if cascader.show_search and cascader._search_text:
            self._build_search_results(cascader._search_text)
        else:
            columns = cascader._navigation_columns()
            for index, options in enumerate(columns):
                prefix = cascader._navigation_path(index)
                self._build_column(options, index, prefix)

        if self._columns:
            self._focus_col = min(self._focus_col, len(self._columns) - 1)
            rows = self._column_rows[self._focus_col] if self._column_rows else []
            self._focus_row = min(self._focus_row, max(0, len(rows) - 1))
        self.request_layout()

    def _apply_focus_highlight(self) -> None:
        tokens = resolve_component_tokens("Cascader")
        for col_index, rows in enumerate(self._column_rows):
            for row_index, row in enumerate(rows):
                base = getattr(row, "_cascader_base_bg", None)
                if col_index == self._focus_col and row_index == self._focus_row:
                    row.bg_color = tokens["option_hover_bg"]
                else:
                    row.bg_color = base
        self.request_repaint()

    # ==================== 布局 / 渲染 ====================

    def _content_height(self) -> float:
        metrics = cascader_metrics(self._cascader.size)
        panel_padding = metrics["panel_padding"]
        max_rows = 1
        for options in self._column_options:
            max_rows = max(max_rows, len(options))
        return min(
            float(metrics["max_height"]),
            max_rows * float(metrics["item_height"]) + panel_padding * 2,
        )

    def _search_height(self) -> float:
        if self._search_input is None or self._search_input.parent is not self:
            return 0.0
        metrics = cascader_metrics(self._cascader.size)
        # 搜索框高 = 控件高度 - 面板上下内边距（默认 32 - 4*2 = 24）
        return float(metrics["height"]) - float(metrics["panel_padding"]) * 2

    def get_preferred_size(self) -> Tuple[float, float]:
        metrics = cascader_metrics(self._cascader.size)
        panel_padding = metrics["panel_padding"]
        search_gap = metrics["search_gap"]
        width = len(self._columns) * float(metrics["menu_width"]) + panel_padding * 2
        height = self._content_height() + (self._search_height() + search_gap if self._search_height() else 0.0)
        return (width, height)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        metrics = cascader_metrics(self._cascader.size)
        panel_padding = metrics["panel_padding"]
        search_gap = metrics["search_gap"]
        menu_w = float(metrics["menu_width"])
        search_h = self._search_height()
        body_h = self._content_height()
        column_count = max(1, len(self._columns))
        # 窄窗口：列宽收紧到可用宽度均分，避免面板被钳制后列内容溢出背景
        if constraints.max_width != float("inf"):
            available = max(0.0, float(constraints.max_width) - 2 * panel_padding)
            menu_w = min(menu_w, available / column_count)
        width = column_count * menu_w + panel_padding * 2
        height = body_h + (search_h + search_gap if search_h else 0.0)
        self.width, self.height = constraints.constrain(width, height)

        y = float(panel_padding)
        if self._search_input is not None and self._search_input.parent is self:
            input_w = max(10.0, self.width - panel_padding * 2)
            self._search_input.layout(BoxConstraints(0, input_w, 0, search_h))
            self._search_input.set_bounds_internal(panel_padding, y, input_w, search_h)
            y += search_h + search_gap

        column_h = max(1.0, self.height - y - panel_padding)
        x = float(panel_padding)
        for column in self._columns:
            column.layout(BoxConstraints.tight(menu_w, column_h))
            column.set_bounds_internal(x, y, menu_w, column_h)
            x += menu_w
        return (self.width, self.height)

    def _render_content(self, context: IGraphicsContext):
        t = theme_manager.current_theme
        tokens = resolve_component_tokens("Cascader")
        metrics = cascader_metrics(self._cascader.size)
        panel_padding = metrics["panel_padding"]
        radius = t.border_radius_lg
        # 浮层语言 = bg_elevated + 次级阴影 + 表面圆角（不再用 1px 描边表达层级）
        paint_shadow_group(context, Rect(0, 0, self.width, self.height), radius)
        context.draw_rectangle(
            Rect(0, 0, self.width, self.height),
            fill_color=tokens["panel_bg"],
            border_color=None,
            border_width=0,
            radius=radius,
        )
        # 列之间的功能分隔线保留（表达分栏，不表达层级）
        menu_w = float(metrics["menu_width"])
        x = panel_padding + menu_w
        for _ in range(max(0, len(self._columns) - 1)):
            context.draw_line(
                x, panel_padding, x, self.height - panel_padding, tokens["panel_divider"], 1
            )
            x += menu_w
        if self._search_input is not None and self._search_input.parent is self:
            self._search_input.paint(context)
        for column in self._columns:
            column.paint(context)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：pose 绘制范围 ∪ 次级阴影外扩（AGENTS §18）。"""
        left, top, width, height = super().paint_bounds()
        sx, sy, sw, sh = shadow_group_bounds(self.width, self.height)
        right = max(left + width, sx + sw)
        bottom = max(top + height, sy + sh)
        left = min(left, sx)
        top = min(top, sy)
        return (left, top, right - left, bottom - top)


class Cascader(ThemeListenerMixin):
    """级联选择。

    用法::

        Cascader(options=[{"value": "zj", "label": "浙江", "children": [...]}])
        Cascader(multiple=True, max_tag_count=2, options=..., value=[["zj", "hz"]])
    """

    GAP = 4

    def __init__(
        self,
        options: Sequence[Any] = (),
        value: Optional[Union[List[Any], List[List[Any]]]] = None,
        on_change: Optional[Callable[[Any, List[CascaderOption]], None]] = None,
        change_on_select: bool = False,
        display_render: Optional[Callable[[List[str], List[CascaderOption]], str]] = None,
        allow_clear: bool = False,
        show_search: bool = False,
        filter_option: Optional[Callable[[str, CascaderOption], bool]] = None,
        load_data: Optional[Callable[[List[CascaderOption]], Any]] = None,
        multiple: bool = False,
        max_tag_count: Optional[int] = None,
        expand_trigger: Union[CascaderExpandTrigger, str] = CascaderExpandTrigger.CLICK,
        separator: str = "/",
        placement: Union[OverlaySide, str] = OverlaySide.BOTTOM,
        open: Optional[bool] = None,
        on_open_change: Optional[Callable[[bool], None]] = None,
        placeholder: str = "请选择",
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        status: Optional[Union[ValidateStatus, str]] = None,
        disabled: bool = False,
        field_names: Optional[Dict[str, str]] = None,
        **kwargs,
    ):
        super().__init__(disabled=disabled, **kwargs)

        self._raw_options: Sequence[Any] = ()
        self._field_names = dict(field_names) if field_names else None
        self._options: List[CascaderOption] = []
        self._value: Any = None
        self._on_change = on_change
        self._change_on_select = bool(change_on_select)
        self._display_render = display_render
        self._allow_clear = bool(allow_clear)
        self._show_search = bool(show_search)
        self._filter_option = filter_option
        self._load_data = load_data
        self._multiple = bool(multiple)
        if max_tag_count is not None and (
            isinstance(max_tag_count, bool) or not isinstance(max_tag_count, int) or max_tag_count < 1
        ):
            raise ValueError(f"Cascader.max_tag_count 必须是 >= 1 的整数或 None，收到 {max_tag_count!r}")
        self._max_tag_count = max_tag_count
        self._expand_trigger: CascaderExpandTrigger = self.convert_enum(
            expand_trigger, CascaderExpandTrigger
        )
        self._separator = str(separator)
        self._placement = OverlaySide.coerce(placement)
        self._open_setting: Optional[bool] = None
        self._controlled_open = open is not None
        self._is_open = False
        self._on_open_change = on_open_change
        self._placeholder = str(placeholder)
        self._size: ComponentSize = self.convert_enum(size, ComponentSize)
        self._status: Optional[ValidateStatus] = None
        self._status = self.convert_enum(status, ValidateStatus) if status is not None else None

        self._active_path: List[CascaderOption] = []
        self._multi_values: List[List[Any]] = []
        self._search_text = ""
        self._loading_column: Optional[int] = None
        self._loading_option: Optional[CascaderOption] = None
        self._hovered = False
        self._panel: Optional[_CascaderPanel] = None
        self._escape_registered = False
        self._pending_generation = 0

        self._value_text: Optional[Text] = None
        self._tag_widgets: List[SelectionChip] = []
        self._more_text: Optional[Text] = None
        self._hidden_tags = 0
        trigger_tokens = resolve_component_tokens("Cascader")
        self._arrow_icon = Down(
            size=float(cascader_metrics(self._size)["icon_size"]),
            color=trigger_tokens["arrow"],
        )
        self._clear_icon = Close(
            size=float(cascader_metrics(self._size)["icon_size"]),
            color=trigger_tokens["clear_icon"],
        )
        self._clear_icon.visible = False
        self._clear_icon.on_click = self._handle_clear_click

        self.options = list(options)
        self._value = self._normalize_value(value)

        self.on(EventType.MOUSE_ENTER, self._handle_mouse_enter)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        self.on(EventType.MOUSE_CLICK, self._handle_trigger_click, capture=True)
        self.on(EventType.KEY_DOWN, self._handle_key_down)
        # 焦点变化：只重绘焦点环（绘制期属性，不触发布局；P1-6）
        self.on(EventType.FOCUS_IN, self._on_focus_repaint)
        self.on(EventType.FOCUS_OUT, self._on_focus_repaint)
        self._sync_trigger()
        if open is not None:
            self.open = open

    # ==================== 属性 ====================

    @property
    def disabled(self) -> bool:
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool):
        normalized = bool(value)
        if self._disabled == normalized:
            return
        self._disabled = normalized
        # 构造期 super().__init__ 尚未建立子组件：构造末尾 _sync_trigger 兜底
        if getattr(self, "_tag_widgets", None) is not None:
            self._sync_trigger()
        self.request_repaint()

    @property
    def options(self) -> List[CascaderOption]:
        return self._options

    @options.setter
    def options(self, value: Sequence[Any]):
        self._raw_options = list(value)
        self._options = _normalize_options(self._raw_options, self._field_names)
        if self._value is not None and self._resolve_value_paths() == []:
            self._value = [] if self._multiple else None
        self._active_path = []
        self._multi_values = (
            [list(path) for path in (self._value or [])] if self._multiple else []
        )
        self._rebuild_panel()
        self._sync_trigger()

    @property
    def value(self):
        return self._value

    @value.setter
    def value(self, new_value):
        normalized = self._normalize_value(new_value)
        if self._value == normalized:
            return
        self._value = normalized
        if self._multiple:
            self._multi_values = [list(path) for path in (normalized or [])]
        self._active_path = []
        self._sync_trigger()
        self._rebuild_panel()

    @property
    def on_change(self):
        return self._on_change

    @on_change.setter
    def on_change(self, value):
        self._on_change = value

    @property
    def change_on_select(self) -> bool:
        return self._change_on_select

    @change_on_select.setter
    def change_on_select(self, value: bool):
        value = bool(value)
        if self._change_on_select == value:
            return
        self._change_on_select = value
        self._rebuild_panel()

    @property
    def display_render(self):
        return self._display_render

    @display_render.setter
    def display_render(self, value):
        self._display_render = value
        self._sync_trigger()
        self.request_layout()

    @property
    def allow_clear(self) -> bool:
        return self._allow_clear

    @allow_clear.setter
    def allow_clear(self, value: bool):
        self._allow_clear = bool(value)
        self._sync_clear_visibility()
        self.request_layout()

    @property
    def show_search(self) -> bool:
        return self._show_search

    @show_search.setter
    def show_search(self, value: bool):
        self._show_search = bool(value)
        self._rebuild_panel()

    @property
    def filter_option(self):
        return self._filter_option

    @filter_option.setter
    def filter_option(self, value):
        self._filter_option = value
        self._rebuild_panel()

    @property
    def load_data(self):
        return self._load_data

    @load_data.setter
    def load_data(self, value):
        self._load_data = value

    @property
    def multiple(self) -> bool:
        return self._multiple

    @multiple.setter
    def multiple(self, value: bool):
        value = bool(value)
        if self._multiple == value:
            return
        self._multiple = value
        self._multi_values = [list(path) for path in (self._value or [])] if value and self._value else []
        self._value = [] if value else None
        self._sync_trigger()
        self._rebuild_panel()

    @property
    def max_tag_count(self) -> Optional[int]:
        return self._max_tag_count

    @max_tag_count.setter
    def max_tag_count(self, value: Optional[int]):
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int) or value < 1
        ):
            raise ValueError(f"Cascader.max_tag_count 必须是 >= 1 的整数或 None，收到 {value!r}")
        self._max_tag_count = value
        self._sync_trigger()
        self.request_layout()

    @property
    def expand_trigger(self) -> CascaderExpandTrigger:
        return self._expand_trigger

    @expand_trigger.setter
    def expand_trigger(self, value: Union[CascaderExpandTrigger, str]):
        converted = self.convert_enum(value, CascaderExpandTrigger)
        if self._expand_trigger == converted:
            return
        self._expand_trigger = converted

    @property
    def separator(self) -> str:
        return self._separator

    @separator.setter
    def separator(self, value: str):
        value = str(value)
        if self._separator == value:
            return
        self._separator = value
        self._sync_trigger()
        self._rebuild_panel()

    @property
    def placement(self) -> OverlaySide:
        return self._placement

    @placement.setter
    def placement(self, value: Union[OverlaySide, str]):
        converted = OverlaySide.coerce(value)
        if self._placement == converted:
            return
        self._placement = converted
        if self._panel is not None:
            self._panel.overlay_placement = self._make_placement()
            if self._is_open:
                self._panel.open_panel()

    @property
    def open(self) -> bool:
        return self._open_setting if self._open_setting is not None else self._is_open

    @open.setter
    def open(self, value: bool):
        if self._controlled_open:
            self._open_setting = bool(value)
        self._set_open(bool(value), notify=False)

    @property
    def on_open_change(self):
        return self._on_open_change

    @on_open_change.setter
    def on_open_change(self, value):
        self._on_open_change = value

    @property
    def placeholder(self) -> str:
        return self._placeholder

    @placeholder.setter
    def placeholder(self, value: str):
        self._placeholder = str(value)
        self._sync_trigger()
        self.request_layout()

    @property
    def size(self) -> ComponentSize:
        return self._size

    @size.setter
    def size(self, value: Union[ComponentSize, str]):
        converted = self.convert_enum(value, ComponentSize)
        if self._size == converted:
            return
        self._size = converted
        self._sync_trigger()
        self._rebuild_panel()
        self.request_layout()

    @property
    def status(self) -> Optional[ValidateStatus]:
        return self._status

    @status.setter
    def status(self, value: Optional[Union[ValidateStatus, str]]):
        converted = self.convert_enum(value, ValidateStatus) if value is not None else None
        if self._status == converted:
            return
        self._status = converted
        self.request_repaint()

    @property
    def field_names(self) -> Optional[Dict[str, str]]:
        return dict(self._field_names) if self._field_names else None

    @field_names.setter
    def field_names(self, value: Optional[Dict[str, str]]):
        normalized = dict(value) if value else None
        if self._field_names == normalized:
            return
        self._field_names = normalized
        self.options = list(self._raw_options)

    # ==================== 值解析 ====================

    def _normalize_value(self, value):
        if value is None:
            return [] if self._multiple else None
        if not isinstance(value, (list, tuple)):
            raise ValueError(f"Cascader.value 必须是列表（单选路径 / 多选路径列表），收到 {type(value).__name__}")
        normalized = [list(path) if isinstance(path, (list, tuple)) else path for path in value]
        if self._multiple:
            if normalized and not all(isinstance(path, list) for path in normalized):
                raise ValueError("Cascader(multiple=True) 的 value 必须是路径列表（List[List]）")
            return normalized
        if normalized and isinstance(normalized[0], list):
            raise ValueError("Cascader(multiple=False) 的 value 必须是单一路径（List）")
        return normalized

    def _resolve_path_values(self, values: Sequence[Any]) -> List[CascaderOption]:
        options = self._options
        path: List[CascaderOption] = []
        for value in values:
            match = next((opt for opt in options if opt.value == value), None)
            if match is None:
                return []
            path.append(match)
            options = match.children or []
        return path

    def _resolve_value_paths(self) -> List[List[CascaderOption]]:
        if self._multiple:
            paths = [self._resolve_path_values(path) for path in (self._value or [])]
            return [path for path in paths if path]
        path = self._resolve_path_values(self._value or [])
        return [path] if path else []

    def _path_values(self, path: List[CascaderOption]) -> List[Any]:
        return [opt.value for opt in path]

    def _is_multi_checked(self, option_path: List[CascaderOption]) -> bool:
        values = self._path_values(option_path)
        return any(existing == values for existing in self._multi_values)

    def _navigation_path(self, index: int) -> List[CascaderOption]:
        if len(self._active_path) < index:
            return list(self._active_path)
        return list(self._active_path[:index])

    def _navigation_columns(self) -> List[List[CascaderOption]]:
        columns: List[List[CascaderOption]] = [self._options]
        for option in self._active_path:
            if option.children:
                columns.append(option.children)
            else:
                break
        if self._loading_column is not None and self._loading_column >= len(columns):
            columns.append([])
        return columns

    def _selected_options(self) -> List[CascaderOption]:
        if self._multiple:
            options: List[CascaderOption] = []
            for path in self._resolve_value_paths():
                options.extend(path)
            return options
        paths = self._resolve_value_paths()
        return paths[0] if paths else []

    # ==================== 触发与选择 ====================

    def _make_placement(self):
        from ..overlay.placement import OverlayPlacement

        return OverlayPlacement(
            anchor=self,
            preferred_side=self._placement,
            offset=(0.0, float(self.GAP)) if self._placement in (OverlaySide.TOP, OverlaySide.BOTTOM) else (float(self.GAP), 0.0),
            margin=4.0,
            cross_axis_align="start",
        )

    def _request_open(self, value: bool):
        if self.disabled and value:
            return
        if self._open_setting is not None:
            if value != self._is_open and self._on_open_change is not None:
                self._on_open_change(value)
            return
        self._set_open(value, notify=True)

    def _set_open(self, value: bool, notify: bool = True):
        if self._is_open == value:
            return
        self._is_open = value
        if value:
            if not self._active_path:
                paths = self._resolve_value_paths()
                if paths:
                    self._active_path = list(paths[-1])
            if self._panel is None:
                self._panel = _CascaderPanel(self)
            self._panel.overlay_placement = self._make_placement()
            self._panel._rebuild()
            self._panel.open_panel()
            self._register_escape()
        else:
            self._pending_generation += 1
            self._loading_column = None
            self._loading_option = None
            self._search_text = ""
            if self._panel is not None:
                # 先播退场（settled 后宿主 release）；关闭期间保留最后一帧
                # 列内容供收尾帧渲染，清空/重建留到下次打开前。
                self._panel.close()
                self._panel.clear_search()
            self._unregister_escape()
        if notify and self._on_open_change is not None:
            self._on_open_change(value)
        self.request_repaint()

    def _rebuild_panel(self):
        if self._panel is not None and self._is_open:
            self._panel._rebuild()

    def _register_escape(self):
        if self._escape_registered:
            return
        window = self.get_root_window()
        if window is None:
            return
        window.on(EventType.KEY_DOWN, self._handle_escape, capture=True)
        host = getattr(window, "overlay_host", None)
        if host is not None:
            host.on(EventType.KEY_DOWN, self._handle_escape)
        self._escape_registered = True

    def _unregister_escape(self):
        if not self._escape_registered:
            return
        window = self.get_root_window()
        if window is not None:
            window.off(EventType.KEY_DOWN, self._handle_escape, capture=True)
            host = getattr(window, "overlay_host", None)
            if host is not None:
                host.off(EventType.KEY_DOWN, self._handle_escape)
        self._escape_registered = False

    def _handle_escape(self, event):
        key = getattr(event, "key", None)
        if key is not None and key.key_name == "Escape" and self._is_open:
            self._request_open(False)
            event.stop_propagation()

    def _handle_mouse_enter(self, event):
        self._hovered = True
        self._sync_clear_visibility()
        if not self.disabled:
            self.set_cursor(CursorType.HAND)
        self.request_repaint()

    def _handle_mouse_leave(self, event):
        self._hovered = False
        self._sync_clear_visibility()
        self.set_cursor(CursorType.ARROW)
        self.request_repaint()

    def _is_from_panel(self, event) -> bool:
        node = getattr(event, "target", None)
        while node is not None:
            if node is self._panel:
                return True
            node = getattr(node, "parent", None) or getattr(node, "_logical_parent", None)
        return False

    def _handle_trigger_click(self, event):
        if self.disabled:
            return
        if self._is_from_panel(event):
            return
        self.request_focus()
        node = getattr(event, "target", None)
        while node is not None and node is not self:
            if node is self._clear_icon:
                return
            node = getattr(node, "parent", None)
        self._request_open(not self._is_open)

    def _handle_clear_click(self, event=None):
        self._clear_value()
        if event is not None:
            event.stop_propagation()

    def _clear_value(self):
        if self._multiple:
            if not self._value:
                return
            self._value = []
            self._multi_values = []
        else:
            if self._value is None:
                return
            self._value = None
        self._active_path = []
        self._sync_trigger()
        self._rebuild_panel()
        if self._on_change is not None:
            self._on_change(None, [])

    def _sync_clear_visibility(self):
        has_value = bool(self._value) if self._multiple else self._value is not None
        self._clear_icon.visible = bool(self._allow_clear and self._hovered and has_value and not self.disabled)
        self.request_layout()

    def _handle_option_click(self, option: CascaderOption, path: List[CascaderOption]):
        if option.disabled:
            return
        self._active_path = list(path)
        has_loaded_children = bool(option.children)
        needs_load = (
            option.children is None
            and option.is_leaf is not True
            and self._load_data is not None
        )
        if needs_load:
            self._start_load(option)
            return
        values = self._path_values(path)
        if has_loaded_children:
            if self._change_on_select:
                if self._multiple:
                    self._toggle_multi_path(values)
                else:
                    self._commit_single(values)
            self._rebuild_panel()
            return
        if self._multiple:
            self._toggle_multi_path(values)
            self._rebuild_panel()
            return
        is_leaf = option.is_leaf if option.is_leaf is not None else True
        if is_leaf or self._change_on_select:
            self._commit_single(values)
        if is_leaf:
            self._request_open(False)
        else:
            self._rebuild_panel()

    def _toggle_multi_path(self, values: List[Any]):
        if any(existing == values for existing in self._multi_values):
            self._multi_values = [path for path in self._multi_values if path != values]
        else:
            self._multi_values = self._multi_values + [list(values)]
        self._value = [list(path) for path in self._multi_values]
        self._sync_trigger()
        if self._on_change is not None:
            self._on_change(self._value, self._selected_options())

    def _commit_single(self, values: List[Any]):
        self._value = list(values)
        self._sync_trigger()
        if self._on_change is not None:
            self._on_change(self.value, self._selected_options())

    def _expand_path(self, path: List[CascaderOption]):
        if self._active_path[: len(path)] == list(path):
            return
        self._active_path = list(path)
        self._rebuild_panel()

    # ==================== 搜索 ====================

    def _handle_search_change(self, value: str):
        self._search_text = str(value or "")
        if self._panel is not None:
            # 新关键字重新从第一项开始高亮（antd 每次过滤都重置活动项）
            self._panel._focus_row = 0
        self._rebuild_panel()

    def _handle_search_key(self, event):
        key = getattr(event, "key", None)
        if key is None:
            return
        name = key.key_name
        if name == "Escape":
            self._request_open(False)
            event.stop_propagation()
            return
        panel = self._panel
        if panel is None or not self._search_text:
            return
        rows = panel._column_rows[panel._focus_col] if panel._column_rows else []
        paths = panel._column_options[panel._focus_col] if panel._column_options else []
        if name in ("ArrowDown", "ArrowUp") and rows:
            step = 1 if name == "ArrowDown" else -1
            panel._focus_row = (panel._focus_row + step) % len(rows)
            panel._apply_focus_highlight()
            event.stop_propagation()
        elif name == "Enter" and 0 <= panel._focus_row < len(paths) and paths[panel._focus_row]:
            self._select_search_path(paths[panel._focus_row])
            event.stop_propagation()

    def _search_matches(self, query: str) -> List[List[CascaderOption]]:
        query_lower = query.lower()
        results: List[List[CascaderOption]] = []

        def matches(option: CascaderOption) -> bool:
            if self._filter_option is not None:
                return bool(self._filter_option(query, option))
            return query_lower in option.label.lower()

        def walk(options: List[CascaderOption], prefix: List[CascaderOption]):
            for option in options:
                if option.disabled:
                    continue
                path = prefix + [option]
                if matches(option) and (option.children is None or option.is_leaf is True or not option.children):
                    results.append(path)
                if option.children:
                    walk(option.children, path)

        walk(self._options, [])
        return results

    def _select_search_path(self, path: List[CascaderOption]):
        self._active_path = list(path)
        if self._multiple:
            self._toggle_multi_path(self._path_values(path))
            self._rebuild_panel()
            return
        self._commit_single(self._path_values(path))
        self._request_open(False)

    # ==================== 懒加载 ====================

    def _start_load(self, option: CascaderOption):
        if self._load_data is None:
            return
        self._loading_column = len(self._active_path)
        self._loading_option = option
        self._rebuild_panel()
        self._pending_generation += 1
        generation = self._pending_generation
        selected = list(self._active_path)

        def apply(children) -> None:
            if generation != self._pending_generation:
                return
            options = _normalize_options(children or [], self._field_names)
            option.children = options
            self._loading_column = None
            self._loading_option = None
            self._rebuild_panel()

        def failed(exc: BaseException) -> None:
            if generation != self._pending_generation:
                return
            logger.error("[Cascader] load_data 失败: %s", exc)
            self._loading_column = None
            self._loading_option = None
            self._rebuild_panel()

        try:
            result = self._load_data(selected)
        except Exception as exc:  # noqa: BLE001 - 加载失败允许重试
            failed(exc)
            return
        if not inspect.isawaitable(result):
            apply(result)
            return

        window = self.get_root_window()
        loop = getattr(window, "event_loop", None) if window is not None else None

        coroutine = cast(Coroutine[Any, Any, Any], result)

        def worker() -> Any:
            return asyncio.run(coroutine)

        if loop is None:
            try:
                apply(asyncio.run(coroutine))
            except Exception as exc:  # noqa: BLE001
                failed(exc)
            return
        run_in_background(worker, on_complete=apply, on_error=failed, event_loop=loop)

    # ==================== 键盘 ====================

    def _handle_key_down(self, event):
        if event.target is not self and not self._is_open:
            return
        key = getattr(event, "key", None)
        if key is None:
            return
        name = key.key_name
        if self._is_from_panel(event) and event.target is not self:
            # 面板内部（搜索框）自行处理按键；只保留 ESC 关闭
            if name == "Escape":
                self._request_open(False)
                event.stop_propagation()
            return
        if not self._is_open:
            if name in ("Enter", "Space", "ArrowDown"):
                self._request_open(True)
                event.stop_propagation()
            return
        panel = self._panel
        if panel is None:
            return
        if name == "Escape":
            self._request_open(False)
            event.stop_propagation()
            return
        rows = panel._column_rows[panel._focus_col] if panel._column_rows else []
        if name in ("ArrowDown", "ArrowUp"):
            if not rows:
                return
            step = 1 if name == "ArrowDown" else -1
            index = (panel._focus_row + step) % len(rows)
            panel._focus_row = index
            panel._apply_focus_highlight()
            event.stop_propagation()
        elif name == "ArrowRight":
            options = panel._column_options[panel._focus_col]
            if 0 <= panel._focus_row < len(options) and options[panel._focus_row]:
                option = options[panel._focus_row][-1]
                has_children = bool(option.children)
                self._handle_option_click(option, options[panel._focus_row])
                # 叶子节点点击后会关闭面板：回到当前列，不得把 focus_col 推进到 -1
                panel = self._panel
                if panel is not None:
                    if has_children:
                        panel._focus_col = min(panel._focus_col + 1, len(panel._column_rows) - 1)
                        panel._focus_row = 0
                    else:
                        panel._focus_col = max(0, panel._focus_col)
                    panel._apply_focus_highlight()
            event.stop_propagation()
        elif name == "ArrowLeft":
            if panel._focus_col > 0:
                self._active_path = self._active_path[: panel._focus_col]
                self._rebuild_panel()
                panel._focus_col = max(0, panel._focus_col - 1)
                panel._focus_row = 0
                panel._apply_focus_highlight()
            event.stop_propagation()
        elif name == "Enter":
            options = panel._column_options[panel._focus_col]
            if 0 <= panel._focus_row < len(options) and options[panel._focus_row]:
                self._handle_option_click(options[panel._focus_row][-1], options[panel._focus_row])
            event.stop_propagation()

    # ==================== 触发区渲染 ====================

    def _display_text(self) -> str:
        paths = self._resolve_value_paths()
        if not paths:
            return ""
        path = paths[0]
        labels = [opt.label for opt in path]
        if self._display_render is not None:
            return str(self._display_render(labels, path))
        return self.separator.join(labels)

    def _sync_trigger(self) -> None:
        for widget in self._tag_widgets:
            if widget.parent is self:
                self.remove_child(widget)
        self._tag_widgets = []
        if self._value_text is not None and self._value_text.parent is self:
            self.remove_child(self._value_text)
        self._value_text = None
        if self._more_text is not None and self._more_text.parent is self:
            self.remove_child(self._more_text)
        self._more_text = None
        self._hidden_tags = 0

        tokens = resolve_component_tokens("Cascader")
        metrics = cascader_metrics(self._size)
        paths = self._resolve_value_paths()
        if self._multiple and paths:
            for index, path in enumerate(paths):
                if self._max_tag_count is not None and index >= self._max_tag_count:
                    self._hidden_tags = len(paths) - self._max_tag_count
                    break
                tag = SelectionChip(text=self._format_tag(path))
                self._tag_widgets.append(tag)
                self.add_child(tag)
            # +N 占位始终创建（空文本隐藏），窄宽度下由 layout 计算实际隐藏项
            self._more_text = Text(
                text="", font_size=metrics["font_size"], color=tokens["more_text"]
            )
            self._more_text.visible = bool(self._hidden_tags)
            if self._hidden_tags:
                self._more_text.text = f"+{self._hidden_tags}"
            self.add_child(self._more_text)
        else:
            display = self._display_text()
            self._value_text = Text(
                text=display or self._placeholder,
                font_size=metrics["font_size"],
                color=(tokens["text"] if not self.disabled else tokens["disabled_text"])
                if display
                else tokens["placeholder"],
                ellipsis=True,
                selectable=False,
            )
            self.add_child(self._value_text)

        if self._arrow_icon.parent is not self:
            self.add_child(self._arrow_icon)
        if self._clear_icon.parent is not self:
            self.add_child(self._clear_icon)
        self._arrow_icon.size = float(metrics["icon_size"])
        self._clear_icon.size = float(metrics["icon_size"])
        self._arrow_icon.color = tokens["arrow"]
        self._clear_icon.color = tokens["clear_icon"]
        self._sync_clear_visibility()
        self.request_layout()

    def _format_tag(self, path: List[CascaderOption]) -> str:
        labels = [opt.label for opt in path]
        if self._display_render is not None:
            return str(self._display_render(labels, path))
        return self.separator.join(labels)

    def _effective_border_color(self):
        t = theme_manager.current_theme
        tokens = resolve_component_tokens("Cascader")
        if self.disabled:
            return tokens["disabled_border"]
        if self._status == ValidateStatus.ERROR:
            return t.error
        if self._status == ValidateStatus.WARNING:
            return t.warning
        if self._is_open:
            return tokens["selector_border_active"]
        if self._hovered:
            return tokens["selector_border_hover"]
        return tokens["selector_border"]

    def get_preferred_size(self) -> Tuple[float, float]:
        metrics = cascader_metrics(self._size)
        return (float(metrics["trigger_width"]), float(metrics["height"]))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        metrics = cascader_metrics(self._size)
        height = float(metrics["height"])
        pad_x = float(metrics["padding_x"])
        finite = constraints.max_width != float("inf") and constraints.max_width > 0
        width = float(constraints.max_width) if finite else float(metrics["trigger_width"])

        right = width - pad_x
        icon_size = float(metrics["icon_size"])
        arrow_w = icon_size
        self._arrow_icon.layout(BoxConstraints(0, arrow_w, 0, arrow_w))
        arrow_x = right - arrow_w
        self._arrow_icon.set_bounds_internal(
            arrow_x, (height - self._arrow_icon.height) / 2, arrow_w, arrow_w
        )
        right = arrow_x - metrics["icon_gap"]

        if self._clear_icon.visible:
            clear_w = icon_size
            self._clear_icon.layout(BoxConstraints(0, clear_w, 0, clear_w))
            self._clear_icon.set_bounds_internal(
                right - clear_w, (height - self._clear_icon.height) / 2, clear_w, clear_w
            )
            right -= clear_w + metrics["icon_gap"]
        else:
            self._clear_icon.set_bounds_internal(0, 0, 0, 0)

        content_w = max(1.0, right - pad_x)
        tag_gap = metrics["tag_gap"]
        if self._tag_widgets:
            sizes: List[Tuple[SelectionChip, float, float]] = []
            for tag in self._tag_widgets:
                tw, th = tag.layout(BoxConstraints(0, content_w, 0, float("inf")))
                sizes.append((tag, tw, th))
            hidden = self._hidden_tags
            placed = 0
            for _ in range(2):
                more_w = 0.0
                if self._more_text is not None:
                    text = f"+{hidden}" if hidden else ""
                    if self._more_text.text != text:
                        self._more_text.text = text
                    self._more_text.layout(BoxConstraints(0, content_w, 0, float("inf")))
                    more_w = self._more_text.width + tag_gap
                placed = 0
                x = pad_x
                for _tag, tw, _th in sizes:
                    if x + tw + more_w > pad_x + content_w:
                        break
                    placed += 1
                    x += tw + tag_gap
                new_hidden = self._hidden_tags + (len(sizes) - placed)
                if new_hidden == hidden:
                    break
                hidden = new_hidden
            self._hidden_tags = hidden

            x = pad_x
            for index, (tag, tw, th) in enumerate(sizes):
                if index < placed:
                    tag.visible = True
                    tag.set_bounds_internal(x, (height - th) / 2, tw, th)
                    x += tw + tag_gap
                else:
                    tag.visible = False
                    tag.set_bounds_internal(0, 0, 0, 0)
            if self._more_text is not None:
                self._more_text.visible = bool(hidden)
                if hidden:
                    more_w = self._more_text.width
                    more_x = min(x, max(pad_x, pad_x + content_w - more_w))
                    self._more_text.set_bounds_internal(
                        more_x,
                        (height - self._more_text.height) / 2,
                        more_w,
                        self._more_text.height,
                    )
                else:
                    self._more_text.set_bounds_internal(0, 0, 0, 0)
        elif self._value_text is not None:
            tw, th = self._value_text.layout(BoxConstraints(0, content_w, 0, float("inf")))
            self._value_text.set_bounds_internal(pad_x, (height - th) / 2, min(tw, content_w), th)

        self.width, self.height = constraints.constrain(width, height)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        t = theme_manager.current_theme
        tokens = resolve_component_tokens("Cascader")
        bg = tokens["disabled_bg"] if self.disabled else tokens["selector_bg"]
        context.draw_rectangle(
            Rect(0, 0, self.width, self.height),
            fill_color=bg,
            border_color=self._effective_border_color(),
            border_width=theme_manager.current_theme.line_width,
            radius=t.border_radius,
        )
        if self._value_text is not None:
            self._value_text.paint(context)
        for tag in self._tag_widgets:
            tag.paint(context)
        if self._more_text is not None:
            self._more_text.paint(context)
        self._arrow_icon.paint(context)
        if self._clear_icon.visible:
            self._clear_icon.paint(context)
        # focus-visible：统一焦点环（1px 语义色边框 + 2px 10% 外环，绘制期属性）。
        # 最后绘制，不改变子内容布局；颜色保留 error / warning 语义（P1-6）。
        if self._focus_visible():
            t = theme_manager.current_theme
            paint_focus_ring(
                context,
                Rect(0, 0, self.width, self.height),
                radius=t.border_radius,
                color=self._focus_ring_color(),
                border_width=t.line_width,
            )

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环在布局矩形外绘制，保守外扩（视觉外扩不扩大命中，AGENTS §18）。"""
        return focus_ring_bounds(self.width, self.height)

    def _clear_hit_rect(self) -> Tuple[float, float, float, float]:
        """清空件命中矩形：视觉 12 以中心为基准外扩到 ≥24×24（视觉 / 布局不变）。

        调用方先判 ``_clear_icon.visible``（隐藏时 bounds 为 0×0，外扩矩形无意义）。
        """
        icon = self._clear_icon
        return expand_hit_rect(icon.offset_x, icon.offset_y, icon.width, icon.height)

    def find_component_at(self, x: float, y: float):
        if self.disabled:
            return None
        # 清空件热区 ≥24×24（AGENTS §18）：视觉矩形保持不变，命中矩形外扩；
        # 先于子组件默认命中判定，命中后事件仍派发给清空图标（复用既有清空回调链）。
        icon = self._clear_icon
        if (
            icon.visible
            and icon.width > 0
            and icon.height > 0
            and self.contains_point(x, y)
            and contains_hit(self._clear_hit_rect(), x, y)
        ):
            return icon
        return super().find_component_at(x, y)

    # ==================== 焦点（FocusManager / focus-visible） ====================

    def _on_focus_repaint(self, event) -> None:
        """焦点变化：只重绘（焦点环是绘制期属性，不触发布局）。"""
        self.request_repaint()

    def _focus_visible(self) -> bool:
        """聚焦且 focus-visible 时返回 True；无 FocusManager 时安全返回 False。"""
        window = self.get_root_window()
        manager = getattr(window, "focus_manager", None) if window is not None else None
        if manager is None:
            return False
        return bool(manager.has_focus(self) and manager.is_focus_visible())

    def _focus_ring_color(self) -> Color:
        """焦点环颜色：error / warning 保留语义色，其余用组件选中边框 token。"""
        t = theme_manager.current_theme
        if self._status == ValidateStatus.ERROR:
            return t.error
        if self._status == ValidateStatus.WARNING:
            return t.warning
        return cast(Color, resolve_component_tokens("Cascader")["selector_border_active"])

    # ==================== 主题 / 生命周期 ====================

    def _on_theme_changed(self, theme_name: str) -> None:
        self._sync_trigger()
        self._rebuild_panel()
        self.request_layout()
        self.request_repaint()

    def on_mount(self):
        super().on_mount()
        window = self.get_root_window()
        if window is not None:
            window.focus_manager.register(self)
        if self._is_open:
            self._rebuild_panel()
            if self._panel is not None:
                self._panel.open_panel()
            self._register_escape()

    def on_unmount(self):
        self._unregister_escape()
        window = self.get_root_window()
        if window is not None:
            window.focus_manager.unregister(self)
        if self._panel is not None:
            if window is not None:
                window.overlay_host.dispose(self._panel)
            self._panel = None
        super().on_unmount()


__all__ = ["Cascader", "CascaderOption"]
