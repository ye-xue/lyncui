"""Descriptions 描述列表：详情页 / 抽屉的标准字段化展示。

对齐 AntD ``Descriptions``（items / bordered / column / size / layout / colon），
支持跨列（``span``）与响应式列数（``column`` 传 dict 时按 ``MediaQuery`` 断点取值）。
标签 / 内容为字符串时包装为 ``Text``（标签走 secondary 语义色）；为组件时直接挂载。
"""

from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from ...core import Color, Rect
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._metrics import descriptions_metrics, resolve_component_tokens
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ComponentSize, DescriptionsLayout
from ..media_query import MediaQuery
from .text import Text

_BREAKPOINT_ORDER = ("xs", "sm", "md", "lg", "xl")

#: 文本种类 → descriptions metrics 字号 key（显式映射，避免动态拼接 key 无法被死 key 测试发现）
_FONT_SIZE_KEYS = {
    "title": "title_font_size",
    "label": "label_font_size",
    "content": "content_font_size",
}

_STYLE_KEYS = {
    "color",
    "font_size",
    "strong",
    "wrap",
    "ellipsis",
    "line_height",
    "type",
    "size",
    "max_width",
}


class DescriptionsItem:
    """描述列表数据项。

    Args:
        key: 唯一标识（必填）
        label: 标签（字符串或组件）
        children: 内容（字符串 / 组件 / None）
        span: 跨列数（超出当前行剩余列时钳制）
        label_style: 单项标签样式（仅 Text 支持的 key）
        content_style: 单项内容样式（仅 Text 支持的 key）
    """

    def __init__(
        self,
        key: str,
        label: Union[str, Component] = "",
        children: Optional[Union[str, Component]] = None,
        span: int = 1,
        label_style: Optional[Dict[str, Any]] = None,
        content_style: Optional[Dict[str, Any]] = None,
    ):
        if not key:
            raise ValueError("DescriptionsItem 必须提供非空 key")
        if isinstance(span, bool) or not isinstance(span, int) or span < 1:
            raise ValueError(f"DescriptionsItem.span 必须是 >= 1 的整数，收到 {span!r}")
        self.key = key
        self.label = label
        self.children = children
        self.span = span
        self.label_style = _validate_style("label_style", label_style)
        self.content_style = _validate_style("content_style", content_style)


def _validate_style(name: str, style: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if style is None:
        return None
    unknown = set(style) - _STYLE_KEYS
    if unknown:
        raise ValueError(
            f"Descriptions {name} 含不支持的 key: {sorted(unknown)}；可用: {sorted(_STYLE_KEYS)}"
        )
    return dict(style)


class Descriptions(Component):
    """描述列表。

    用法::

        Descriptions(items=[
            DescriptionsItem("name", "姓名", "张三"),
            DescriptionsItem("phone", "电话", "13800000000"),
        ])
        Descriptions(bordered=True, column={"xs": 1, "md": 2}, title="用户信息", extra=Button(text="编辑"))
    """

    bordered = reactive_attr(default=False, invalidates="layout")
    layout_mode = reactive_attr(
        default=DescriptionsLayout.HORIZONTAL, invalidates="layout", enum=DescriptionsLayout
    )

    def __init__(
        self,
        items: Sequence[DescriptionsItem] = (),
        title: str = "",
        extra: Optional[Component] = None,
        bordered: bool = False,
        column: Union[int, Dict[str, int]] = 3,
        size: Union[ComponentSize, str] = ComponentSize.MEDIUM,
        layout: Union[DescriptionsLayout, str] = DescriptionsLayout.HORIZONTAL,
        colon: bool = True,
        label_style: Optional[Dict[str, Any]] = None,
        content_style: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        """
        Args:
            items: 数据项序列（``DescriptionsItem``）
            title: 标题
            extra: 右上角操作组件
            bordered: 带边框表格样式
            column: 列数；dict 按断点取（xs/sm/md/lg/xl）
            size: 三档（small / medium / large）
            layout: horizontal（标签在左）/ vertical（标签在上）
            colon: 字符串标签后是否加冒号
            label_style: 全局标签样式（仅 Text 支持的 key）
            content_style: 全局内容样式（仅 Text 支持的 key）
        """
        super().__init__(**kwargs)

        self._items: List[DescriptionsItem] = []
        self._title = ""
        self._extra: Optional[Component] = None
        # 仅本组件生成的 Text：kind -> token 颜色 key。显式 color 不在这里，
        # 用户在 label_style / content_style / 单项样式中的颜色始终优先于主题。
        self._auto_colors: Dict[Text, Optional[str]] = {}
        self._column: Union[int, Dict[str, int]] = 3
        self._size = ComponentSize.MEDIUM
        self._colon = True
        self._label_style = _validate_style("label_style", label_style)
        self._content_style = _validate_style("content_style", content_style)

        self._managed: List[Component] = []
        self._title_text: Optional[Text] = None
        self._texts: List[Tuple[Text, str]] = []
        self._cells: List[Dict[str, Any]] = []
        # 本组件创建的 Text（重建时只卸载它们，用户组件按引用保留）
        self._owned: List[Text] = []
        self._user_children: List[Component] = []
        self._extra_child: Optional[Component] = None
        self._bands: List[Tuple[float, float, float, float, Color]] = []
        self._cell_rects: List[Tuple[float, float, float, float]] = []
        self._filler_rects: List[Tuple[float, float, float, float]] = []

        self.bordered = bordered
        self.layout_mode = self.convert_enum(layout, DescriptionsLayout)
        self.size = self.convert_enum(size, ComponentSize)
        self.column = column
        self.colon = colon
        self.title = title
        self.extra = extra
        self.items = list(items)

    # ==================== 属性 ====================

    @property
    def items(self) -> List[DescriptionsItem]:
        return list(self._items)

    @items.setter
    def items(self, value: Sequence[DescriptionsItem]):
        seen = set()
        for item in value:
            if not isinstance(item, DescriptionsItem):
                raise ValueError(
                    f"Descriptions.items 只接受 DescriptionsItem，收到 {type(item).__name__}"
                )
            if item.key in seen:
                raise ValueError(f"DescriptionsItem key 重复: {item.key!r}")
            seen.add(item.key)
        self._items = list(value)
        self._rebuild()

    @property
    def title(self) -> str:
        return self._title

    @title.setter
    def title(self, value: str):
        value = str(value or "")
        if self._title == value:
            return
        self._title = value
        # 只更新标题文本，不重建整表：重建会卸载用户提供的 label/content 组件
        self._apply_title()
        self.request_layout()

    @property
    def extra(self) -> Optional[Component]:
        return self._extra

    @extra.setter
    def extra(self, value: Optional[Component]):
        if self._extra is value:
            return
        self._extra = value
        self._rebuild()

    @property
    def column(self) -> Union[int, Dict[str, int]]:
        return self._column

    @column.setter
    def column(self, value: Union[int, Dict[str, int]]):
        if isinstance(value, bool):
            raise ValueError(f"Descriptions.column 必须是整数或断点 dict，收到 {value!r}")
        if isinstance(value, int):
            if value < 1:
                raise ValueError(f"Descriptions.column 必须 >= 1，收到 {value!r}")
            normalized: Union[int, Dict[str, int]] = value
        elif isinstance(value, dict):
            unknown = set(value) - set(_BREAKPOINT_ORDER)
            if unknown:
                raise ValueError(
                    f"Descriptions.column 含未知断点 key: {sorted(unknown)}；"
                    f"可用: {list(_BREAKPOINT_ORDER)}"
                )
            for bp, cols in value.items():
                if isinstance(cols, bool) or not isinstance(cols, int) or cols < 1:
                    raise ValueError(
                        f"Descriptions.column[{bp!r}] 必须是 >= 1 的整数，收到 {cols!r}"
                    )
            normalized = dict(value)
        else:
            raise ValueError(f"Descriptions.column 必须是整数或断点 dict，收到 {type(value).__name__}")
        if self._column == normalized:
            return
        self._column = normalized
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
        self._apply_text_sizes()
        self.request_layout()

    @property
    def colon(self) -> bool:
        return self._colon

    @colon.setter
    def colon(self, value: bool):
        value = bool(value)
        if self._colon == value:
            return
        self._colon = value
        # 只改标签文本，避免卸载用户内容组件
        self._apply_colon()
        self.request_layout()

    @property
    def label_style(self) -> Optional[Dict[str, Any]]:
        return self._label_style

    @label_style.setter
    def label_style(self, value: Optional[Dict[str, Any]]):
        value = _validate_style("label_style", value)
        if self._label_style == value:
            return
        self._label_style = value
        self._rebuild()

    @property
    def content_style(self) -> Optional[Dict[str, Any]]:
        return self._content_style

    @content_style.setter
    def content_style(self, value: Optional[Dict[str, Any]]):
        value = _validate_style("content_style", value)
        if self._content_style == value:
            return
        self._content_style = value
        self._rebuild()

    # ==================== 子组件构建 ====================

    def _remove_owned(self) -> None:
        """卸载本组件创建的 Text（用户提供的组件保留在树上）。"""
        for widget in self._owned:
            if widget.parent is self:
                self.remove_child(widget)
        self._owned = []
        self._texts = []
        self._auto_colors = {}
        self._title_text = None

    def _make_text(
        self, value: str, kind: str, styles: Tuple[Optional[Dict[str, Any]], ...]
    ) -> Text:
        metrics = descriptions_metrics(self._size)
        tokens = resolve_component_tokens("Descriptions", self._size)
        color_key = "label_color" if kind == "label" else "content_color"
        managed_color: Optional[str] = color_key
        kwargs: Dict[str, Any] = {
            "wrap": True,
            "font_size": metrics[_FONT_SIZE_KEYS[kind]],
            "color": tokens[color_key],
        }
        if kind == "label":
            # 保留语义 type 标注（颜色仍由 label_color token 决定）
            kwargs["type"] = "secondary"
        for style in styles:
            if style:
                kwargs.update(style)
                if "color" in style:
                    # None 也是显式的「恢复默认正文色」意图，不能再套 token 色。
                    managed_color = None
        widget = Text(text=value, **kwargs)
        if managed_color is not None:
            self._auto_colors[widget] = managed_color
        self._texts.append((widget, kind))
        self._owned.append(widget)
        self.add_child(widget)
        return widget

    def _attach_user(self, component: Component) -> Component:
        """挂载用户组件一次：重复 rebuild 不重复 add、不卸载已挂载组件。"""
        if component not in self._user_children:
            self.add_child(component)
            self._user_children.append(component)
        return component

    def _rebuild(self) -> None:
        # 只重建本组件创建的文本；仍被 items 引用的用户组件保持挂载，
        # 避免 label_style / content_style / items 变化卸载用户内容（交互状态丢失）
        self._remove_owned()
        self._managed = []
        self._cells = []

        new_user: List[Component] = []
        for item in self._items:
            if isinstance(item.label, Component):
                new_user.append(item.label)
            if isinstance(item.children, Component):
                new_user.append(item.children)
        for component in list(self._user_children):
            if component not in new_user:
                if component.parent is self:
                    self.remove_child(component)
                self._user_children.remove(component)

        extra = self._extra
        if self._extra_child is not None and self._extra_child is not extra:
            if self._extra_child.parent is self:
                self.remove_child(self._extra_child)
            self._extra_child = None
        if extra is not None and self._extra_child is None:
            self.add_child(extra)
            self._extra_child = extra

        self._apply_title()
        if extra is not None:
            self._managed.append(extra)

        for item in self._items:
            label = item.label
            if isinstance(label, Component):
                label_widget: Optional[Component] = self._attach_user(label)
            else:
                label_widget = self._make_text(
                    self._label_text(str(label)), "label", (self._label_style, item.label_style)
                )
            content = item.children
            if content is None:
                content_widget: Optional[Component] = None
            elif isinstance(content, Component):
                content_widget = self._attach_user(content)
            else:
                content_widget = self._make_text(
                    str(content), "content", (self._content_style, item.content_style)
                )
            for widget in (label_widget, content_widget):
                if widget is not None:
                    self._managed.append(widget)
            self._cells.append(
                {
                    "item": item,
                    "label": label_widget,
                    "content": content_widget,
                }
            )

        self.request_layout()

    def _apply_text_sizes(self) -> None:
        metrics = descriptions_metrics(self._size)
        for widget, kind in self._texts:
            widget.font_size = metrics[_FONT_SIZE_KEYS[kind]]

    def _label_text(self, label: str) -> str:
        return label + ":" if self._colon and label else label

    def _apply_title(self) -> None:
        """按当前 title 增量创建 / 更新 / 移除标题文本（不重建整表）。"""
        metrics = descriptions_metrics(self._size)
        if not self._title:
            widget = self._title_text
            if widget is not None:
                self._title_text = None
                if widget.parent is self:
                    self.remove_child(widget)
                self._texts = [entry for entry in self._texts if entry[0] is not widget]
                self._owned = [item for item in self._owned if item is not widget]
                self._auto_colors.pop(widget, None)
                if widget in self._managed:
                    self._managed.remove(widget)
            return
        if self._title_text is None:
            tokens = resolve_component_tokens("Descriptions", self._size)
            self._title_text = Text(
                text=self._title,
                font_size=metrics["title_font_size"],
                color=tokens["title_color"],
                strong=True,
            )
            self._texts.append((self._title_text, "title"))
            self._owned.append(self._title_text)
            self._auto_colors[self._title_text] = "title_color"
            # 标题始终先绘制（_managed 顺序即绘制顺序）
            self._managed.insert(0, self._title_text)
            self.add_child(self._title_text)
        else:
            self._title_text.text = self._title

    def _apply_colon(self) -> None:
        """冒号开关只改字符串标签文本，不重建整表。"""
        for cell in self._cells:
            item: DescriptionsItem = cell["item"]
            widget = cell["label"]
            if isinstance(item.label, str) and isinstance(widget, Text):
                widget.text = self._label_text(item.label)

    # ==================== 主题 ====================

    def _on_theme_changed(self, theme_name: str):
        self._apply_text_colors()
        self._apply_text_sizes()
        # 自动文字色已刷新；label_bg 在布局阶段解析，主题切换须重新布局才能刷新表头 / 标签底。
        # 仅重绘的失效通知不会触发该路径，这里保持 layout 失效契约。
        self.request_layout()
        self.request_repaint()

    def _apply_text_colors(self) -> None:
        """主题切换时刷新内部 Text 的自动颜色；显式颜色 / 用户组件不触碰。"""
        tokens = resolve_component_tokens("Descriptions", self._size)
        for widget, color_key in list(self._auto_colors.items()):
            if widget in self._owned and color_key is not None:
                widget.color = tokens[color_key]

    def on_mount(self):
        super().on_mount()
        # 幂等：重复 mount（未配对 unmount）不应重复注册主题监听
        theme_manager.remove_listener(self._on_theme_changed)
        theme_manager.add_listener(self._on_theme_changed)

    def on_unmount(self):
        theme_manager.remove_listener(self._on_theme_changed)
        super().on_unmount()

    # ==================== 布局 ====================

    def _effective_column(self) -> int:
        if isinstance(self._column, int):
            return self._column
        breakpoint = MediaQuery.of(self).breakpoint
        index = _BREAKPOINT_ORDER.index(breakpoint)
        for key in reversed(_BREAKPOINT_ORDER[: index + 1]):
            if key in self._column:
                return self._column[key]
        return 3

    def _group_rows(self, cols: int) -> List[List[Tuple[DescriptionsItem, int, int]]]:
        rows: List[List[Tuple[DescriptionsItem, int, int]]] = []
        current: List[Tuple[DescriptionsItem, int, int]] = []
        used = 0
        for cell in self._cells:
            item: DescriptionsItem = cell["item"]
            span = min(item.span, cols)
            if used + span > cols and current:
                rows.append(current)
                current, used = [], 0
            current.append((item, used, span))
            used += span
        if current:
            rows.append(current)
        return rows

    @staticmethod
    def _preferred_of(widget: Optional[Component]) -> Tuple[float, float]:
        """子组件首选尺寸（inf 归一为 0，避免无界值传播到自身尺寸）。"""
        if widget is None:
            return (0.0, 0.0)
        width, height = widget.get_preferred_size()
        if width == float("inf"):
            width = 0.0
        if height == float("inf"):
            height = 0.0
        return (float(width), float(height))

    def get_preferred_size(self) -> Tuple[float, float]:
        """按内容测量首选尺寸：无魔法宽度，也不依赖上一次 layout 的高度。"""
        if not self._cells and self._title_text is None and self._extra is None:
            return (0.0, 0.0)

        metrics = descriptions_metrics(self._size)
        tokens = resolve_component_tokens("Descriptions", self._size)
        pad_h = float(metrics["padding_h"])
        pad_v = float(metrics["padding_v"])
        label_gap = float(metrics["label_gap"])
        row_gap = float(metrics["row_gap"])
        title_margin_bottom = float(tokens["title_margin_bottom"])

        cols = self._effective_column()
        horizontal = self.layout_mode == DescriptionsLayout.HORIZONTAL
        theme = theme_manager.current_theme
        vertical_gap = float(tokens["item_padding_bottom"])

        # 宽度：每个单元格「标签 + 间距 + 内容」按跨度折算到单列，取最宽者
        max_cell_w = 0.0
        for cell in self._cells:
            item: DescriptionsItem = cell["item"]
            label_w = self._preferred_of(cell["label"])[0]
            content_w = self._preferred_of(cell["content"])[0]
            span = max(1, min(item.span, cols))
            need = label_w + label_gap + content_w if horizontal else max(label_w, content_w)
            max_cell_w = max(max_cell_w, need / span)
        width = (max_cell_w + 2 * pad_h) * cols

        title_w, title_h = self._preferred_of(self._title_text)
        extra_w, extra_h = self._preferred_of(self._extra)
        header_gap = float(theme.spacing_sm) if (title_w and extra_w) else 0.0
        width = max(width, title_w + header_gap + extra_w, float(self.preferred_width or 0.0))

        # 高度：按内容单行高度分组累加（忽略换行，换行在 layout 中按实际宽度再算）
        header_h = max(title_h, extra_h)
        height = header_h
        if header_h > 0 and self._cells:
            height += title_margin_bottom

        cells_by_key = {cell["item"].key: cell for cell in self._cells}
        rows = self._group_rows(cols)
        for row in rows:
            row_h = 0.0
            for item, _col_start, _span in row:
                cell = cells_by_key[item.key]
                label_h = self._preferred_of(cell["label"])[1]
                content_h = self._preferred_of(cell["content"])[1]
                if horizontal:
                    inner = max(label_h, content_h)
                else:
                    inner = label_h + content_h
                    if cell["label"] is not None and cell["content"] is not None:
                        inner += vertical_gap
                row_h = max(row_h, 2 * pad_v + inner)
            height += row_h
        if rows:
            height += row_gap * (len(rows) - 1)

        return (float(width), float(height))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        t = theme_manager.current_theme
        metrics = descriptions_metrics(self._size)
        tokens = resolve_component_tokens("Descriptions", self._size)
        title_margin_bottom = float(tokens["title_margin_bottom"])
        item_padding_bottom = float(tokens["item_padding_bottom"])
        pad_v = float(metrics["padding_v"])
        pad_h = float(metrics["padding_h"])
        label_gap = float(metrics["label_gap"])
        label_min_width = float(metrics["label_min_width"])
        label_reserve = float(metrics["label_reserve"])

        finite = constraints.max_width != float("inf") and constraints.max_width > 0
        if finite:
            avail = float(constraints.max_width)
        else:
            # 无界宽度：按内容固有宽度收敛（不写死 600），用户显式 preferred_width 优先
            avail = max(self.get_preferred_size()[0], float(self.preferred_width or 0.0), 1.0)
        cols = self._effective_column()
        col_w = avail / cols

        self._bands = []
        self._cell_rects = []
        self._filler_rects = []
        items_by_key = {cell["item"].key: cell for cell in self._cells}

        y = 0.0
        # ---- 标题 / extra ----
        header_h = 0.0
        title_w = 0.0
        header_gap = float(t.spacing_sm)
        extra_w = 0.0
        extra_h = 0.0
        if self._extra is not None:
            # Row 等容器默认 main_axis_size=MAX，宽松约束下会返回整行宽度；
            # 按首选宽度测量，才能右对齐落位而不压住左侧标题。
            pref_w = float(self._extra.get_preferred_size()[0])
            extra_w = min(pref_w, avail) if pref_w > 0 else avail
            _, extra_h = self._extra.layout(BoxConstraints(0, extra_w, 0, float("inf")))
            header_h = max(header_h, extra_h)
        if self._title_text is not None:
            title_avail = avail
            if self._extra is not None:
                title_avail = max(1.0, avail - extra_w - header_gap)
            title_w, title_h = self._title_text.layout(BoxConstraints(0, title_avail, 0, float("inf")))
            header_h = max(header_h, title_h)
        if header_h > 0:
            if self._title_text is not None:
                self._title_text.set_bounds_internal(0, y, title_w, self._title_text.height)
            if self._extra is not None:
                self._extra.set_bounds_internal(
                    avail - extra_w, y + (header_h - extra_h) / 2, extra_w, extra_h
                )
            y += header_h
            if self._cells:
                y += title_margin_bottom

        # ---- 行分组与列标签宽度（horizontal）----
        rows = self._group_rows(cols)
        label_widths = [0.0] * cols
        if self.layout_mode == DescriptionsLayout.HORIZONTAL:
            for row in rows:
                for item, col_start, span in row:
                    cell = items_by_key[item.key]
                    label = cell["label"]
                    if label is None:
                        continue
                    natural_w = label.get_preferred_size()[0]
                    cell_w = col_w * span
                    max_label = max(label_min_width, cell_w - 2 * pad_h - label_reserve)
                    label_widths[col_start] = max(
                        label_widths[col_start], min(natural_w, max_label)
                    )

        # ---- 逐行布局 ----
        total_h = y
        row_gap = float(metrics["row_gap"])
        for row_index, row in enumerate(rows):
            row_y = y
            row_h = 0.0
            placed: List[Tuple[Component, float, float, float, float]] = []
            row_cells: List[Tuple[float, float]] = []
            row_bands: List[Tuple[float, float, float, Any]] = []
            for item, col_start, span in row:
                cell = items_by_key[item.key]
                cell_x = col_start * col_w
                cell_w = col_w * span
                label = cell["label"]
                content = cell["content"]

                if self.layout_mode == DescriptionsLayout.HORIZONTAL:
                    label_w = min(label_widths[col_start], max(1.0, cell_w - 2 * pad_h - label_min_width))
                    label_h = 0.0
                    if label is not None:
                        _, label_h = label.layout(
                            BoxConstraints(0, max(1.0, label_w), 0, float("inf"))
                        )
                    content_x = pad_h + label_w + label_gap
                    content_avail = max(1.0, cell_w - content_x - pad_h)
                    content_h = 0.0
                    if content is not None:
                        _, content_h = content.layout(
                            BoxConstraints(0, content_avail, 0, float("inf"))
                        )
                    cell_h = 2 * pad_v + max(label_h, content_h)
                    if label is not None:
                        placed.append(
                            (label, cell_x + pad_h, row_y + pad_v, label_w, label_h)
                        )
                    if content is not None:
                        placed.append(
                            (content, cell_x + content_x, row_y + pad_v, content_avail, content_h)
                        )
                    if self.bordered:
                        row_bands.append((cell_x, pad_h + label_w + label_gap, 0.0, tokens["label_bg"]))
                else:
                    inner_w = max(1.0, cell_w - 2 * pad_h)
                    label_h = 0.0
                    if label is not None:
                        _, label_h = label.layout(BoxConstraints(0, inner_w, 0, float("inf")))
                    content_h = 0.0
                    if content is not None:
                        _, content_h = content.layout(BoxConstraints(0, inner_w, 0, float("inf")))
                    gap = item_padding_bottom if (label is not None and content is not None) else 0.0
                    cell_h = 2 * pad_v + label_h + gap + content_h
                    if label is not None:
                        placed.append((label, cell_x + pad_h, row_y + pad_v, inner_w, label_h))
                    if content is not None:
                        placed.append(
                            (
                                content,
                                cell_x + pad_h,
                                row_y + pad_v + label_h + gap,
                                inner_w,
                                content_h,
                            )
                        )
                    if self.bordered and label is not None:
                        # 标签带只覆盖标签区，下边界停在内容起始位置，避免压住内容文字
                        row_bands.append(
                            (cell_x, cell_w, pad_v + label_h + gap, tokens["label_bg"])
                        )

                row_h = max(row_h, cell_h)
                row_cells.append((cell_x, cell_w))

            # 行高统一：所有单元以行高为准重新落位（内容顶对齐）
            for widget, wx, wy, ww, wh in placed:
                widget.set_bounds_internal(wx, wy, ww, wh)
            for cell_x, cell_w in row_cells:
                self._cell_rects.append((cell_x, row_y, cell_w, row_h))
            for band_x, band_w, band_h, token in row_bands:
                self._bands.append((band_x, row_y, band_w, band_h if band_h > 0 else row_h, token))
            if self.bordered:
                # 行不满时补齐空单元格，保持表格外框闭合（对齐 AntD bordered）
                used_cols = sum(span for _item, _col_start, span in row)
                if used_cols < cols:
                    filler_x = used_cols * col_w
                    self._filler_rects.append((filler_x, row_y, avail - filler_x, row_h))
            y = row_y + row_h
            if row_index < len(rows) - 1:
                y += row_gap
            total_h = y

        self.width, self.height = constraints.constrain(avail, total_h)
        return (self.width, self.height)

    # ==================== 渲染 ====================

    def render(self, context: IGraphicsContext):
        t = theme_manager.current_theme
        # 紧高度（如固定卡片内）时行数可能超出布局矩形：裁剪到自身范围，
        # 避免压住相邻组件（红线 2：越界绘制必须有边界）
        context.save_clip()
        context.clip_rect(0, 0, max(0.0, self.width), max(0.0, self.height))
        try:
            if self.bordered:
                for x, y, w, h in (*self._cell_rects, *self._filler_rects):
                    context.draw_rectangle(
                        Rect(x, y, w, h),
                        fill_color=t.bg_container,
                        # antd：bordered 边框 = colorSplit（border_secondary），圆角 borderRadiusLG
                        border_color=t.border_secondary,
                        border_width=theme_manager.current_theme.line_width,
                        radius=float(t.border_radius_lg),
                    )
                for x, y, w, h, band_color in self._bands:
                    context.draw_rectangle(Rect(x, y, w, h), fill_color=band_color)

            if self._title_text is not None:
                self._title_text.paint(context)
            if self._extra is not None:
                self._extra.paint(context)
            for widget in self._managed:
                if widget in (self._title_text, self._extra):
                    continue
                widget.paint(context)
        finally:
            context.restore_clip()


__all__ = ["Descriptions", "DescriptionsItem"]
