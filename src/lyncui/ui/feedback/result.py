"""Result 结果页：操作完成 / 异常 / HTTP 状态的标准展示。

对齐 AntD ``Result``：状态图标（success / error / info / warning）、HTTP 状态码
（403 / 404 / 500 显示大字状态码）、标题 / 副标题、操作区（extra）与额外内容（children）。
"""

from typing import List, Optional, Sequence, Tuple, Union

from ...core import Rect
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._component_tokens import result_colors
from .._metrics import result_metrics
from ..core import BoxConstraints, Component
from ..display.icon import Icon
from ..display.icons import CheckCircle, CloseCircle, ExclamationCircle, InfoCircle
from ..display.text import Text
from ..enums import ResultStatus
from ..layouts.row import Row

_FALLBACK_WIDTH = 600.0
_HTTP_STATUSES = (ResultStatus.HTTP_403, ResultStatus.HTTP_404, ResultStatus.HTTP_500)

_STATUS_ICONS = {
    ResultStatus.SUCCESS: CheckCircle,
    ResultStatus.ERROR: CloseCircle,
    ResultStatus.INFO: InfoCircle,
    ResultStatus.WARNING: ExclamationCircle,
}


class Result(Component):
    """结果页。

    用法::

        Result(status="success", title="提交成功", sub_title="工单已进入处理队列")
        Result(status="404", extra=Button(text="返回首页"))
        Result(status="warning", title="权限不足", children=[Text(text="请联系管理员")])
    """

    def __init__(
        self,
        status: Union[ResultStatus, str] = ResultStatus.INFO,
        title: Union[str, Component] = "",
        sub_title: Union[str, Component] = "",
        icon: Optional[Union[str, Component]] = None,
        extra: Optional[Union[Component, Sequence[Component]]] = None,
        children: Optional[List[Component]] = None,
        **kwargs,
    ):
        """
        Args:
            status: 状态（success / error / info / warning / 403 / 404 / 500）
            title: 标题（字符串或组件）
            sub_title: 副标题（字符串或组件）
            icon: 自定义图标（字符串为字形，或组件）；覆盖默认图标 / 状态码
            extra: 操作区（单个组件或组件序列，居中横排）
            children: 额外内容（操作区下方，左对齐撑满可用宽度）
        """
        super().__init__(**kwargs)

        self._status = ResultStatus.INFO
        self._title: Union[str, Component] = ""
        self._sub_title: Union[str, Component] = ""
        self._icon: Optional[Union[str, Component]] = None
        self._extra: Optional[Union[Component, Sequence[Component]]] = None
        self._items: List[Component] = []

        self._managed: List[Component] = []
        self._icon_widget: Optional[Component] = None
        self._title_widget: Optional[Component] = None
        self._sub_title_widget: Optional[Component] = None
        self._extra_widget: Optional[Component] = None
        self._content_rect: Optional[Tuple[float, float, float, float]] = None

        self.status = self.convert_enum(status, ResultStatus)
        self.title = title
        self.sub_title = sub_title
        self.icon = icon
        self.extra = extra
        self._items = list(children or [])
        self._rebuild()

    # ==================== 属性 ====================

    @property
    def status(self) -> ResultStatus:
        return self._status

    @status.setter
    def status(self, value: Union[ResultStatus, str]):
        converted = self.convert_enum(value, ResultStatus)
        if self._status == converted:
            return
        self._status = converted
        self._rebuild()

    @property
    def title(self) -> Union[str, Component]:
        return self._title

    @title.setter
    def title(self, value: Union[str, Component]):
        if self._title is value or self._title == value:
            return
        self._title = value
        self._rebuild()

    @property
    def sub_title(self) -> Union[str, Component]:
        return self._sub_title

    @sub_title.setter
    def sub_title(self, value: Union[str, Component]):
        if self._sub_title is value or self._sub_title == value:
            return
        self._sub_title = value
        self._rebuild()

    @property
    def icon(self) -> Optional[Union[str, Component]]:
        return self._icon

    @icon.setter
    def icon(self, value: Optional[Union[str, Component]]):
        if self._icon is value or self._icon == value:
            return
        self._icon = value
        self._rebuild()

    @property
    def extra(self) -> Optional[Union[Component, Sequence[Component]]]:
        return self._extra

    @extra.setter
    def extra(self, value: Optional[Union[Component, Sequence[Component]]]):
        if self._extra is value:
            return
        self._extra = value
        self._rebuild()

    @property
    def content_children(self) -> List[Component]:
        """``children`` 构造参数的内容区（基类 ``children`` 返回全部管理子组件，含图标等）。"""
        return list(self._items)

    @content_children.setter
    def content_children(self, value: Sequence[Component]):
        self._items = list(value)
        self._rebuild()

    # ==================== 构建 ====================

    def _detach_managed(self) -> None:
        for widget in self._managed:
            if widget.parent is self:
                self.remove_child(widget)
        self._managed = []
        self._icon_widget = None
        self._title_widget = None
        self._sub_title_widget = None
        self._extra_widget = None

    def _build_icon(self) -> Optional[Component]:
        metrics = result_metrics()
        colors = result_colors(theme_manager.current_theme, self._status)
        custom = self._icon
        if custom is not None:
            if isinstance(custom, Component):
                return custom
            return Icon(text=str(custom), size=float(metrics["icon_size"]), color=colors.icon_color)
        if self._status in _HTTP_STATUSES:
            return Text(
                text=self._status.value,
                font_size=metrics["title_font_size"],
                color=colors.icon_color,
            )
        factory = _STATUS_ICONS[self._status]
        return factory(size=float(metrics["icon_size"]), color=colors.icon_color)

    def _build_extra(self) -> Optional[Component]:
        extra = self._extra
        if extra is None:
            return None
        if isinstance(extra, Component):
            return extra
        items = list(extra)
        if not items:
            return None
        return Row(children=items, spacing=result_metrics()["extra_gap"], main_axis_size="min")

    def _rebuild(self) -> None:
        self._detach_managed()
        metrics = result_metrics()

        self._icon_widget = self._build_icon()
        if self._icon_widget is not None:
            self._managed.append(self._icon_widget)

        title = self._title
        if isinstance(title, Component):
            self._title_widget = title
        elif title:
            self._title_widget = Text(text=str(title), font_size=metrics["title_font_size"])
        if self._title_widget is not None:
            self._managed.append(self._title_widget)

        sub_title = self._sub_title
        if isinstance(sub_title, Component):
            self._sub_title_widget = sub_title
        elif sub_title:
            self._sub_title_widget = Text(
                text=str(sub_title), font_size=metrics["sub_title_font_size"], type="tertiary"
            )
        if self._sub_title_widget is not None:
            self._managed.append(self._sub_title_widget)

        self._extra_widget = self._build_extra()
        if self._extra_widget is not None:
            self._managed.append(self._extra_widget)

        for child in self._items:
            self._managed.append(child)

        for widget in self._managed:
            self.add_child(widget)
        self.request_layout()

    # ==================== 主题 ====================

    def _on_theme_changed(self, theme_name: str):
        self._rebuild()
        self.request_repaint()

    def on_mount(self):
        super().on_mount()
        theme_manager.add_listener(self._on_theme_changed)

    def on_unmount(self):
        theme_manager.remove_listener(self._on_theme_changed)
        super().on_unmount()

    # ==================== 布局 ====================

    def get_preferred_size(self) -> Tuple[float, float]:
        return (_FALLBACK_WIDTH, self.height)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        metrics = result_metrics()
        pad_v = float(metrics["padding_v"])
        pad_h = float(metrics["padding_h"])
        gap = float(metrics["gap"])
        icon_title_gap = float(metrics["icon_title_gap"])
        extra_margin = float(metrics["extra_margin"])
        content_gap = float(metrics["content_gap"])
        content_pad_v = float(metrics["content_padding_v"])
        content_pad_h = float(metrics["content_padding_h"])
        self._content_rect = None

        finite = constraints.max_width != float("inf") and constraints.max_width > 0
        avail = float(constraints.max_width) if finite else _FALLBACK_WIDTH
        content_w = max(1.0, avail - 2 * pad_h)

        y = pad_v
        has_content = False

        def _center(widget: Component) -> Tuple[float, float]:
            return widget.layout(BoxConstraints(0, content_w, 0, float("inf")))

        if self._icon_widget is not None:
            w, h = _center(self._icon_widget)
            self._icon_widget.set_bounds_internal((avail - w) / 2, y, w, h)
            y += h + icon_title_gap
            has_content = True

        if self._title_widget is not None:
            w, h = _center(self._title_widget)
            self._title_widget.set_bounds_internal((avail - w) / 2, y, w, h)
            y += h + gap
            has_content = True

        if self._sub_title_widget is not None:
            w, h = _center(self._sub_title_widget)
            self._sub_title_widget.set_bounds_internal((avail - w) / 2, y, w, h)
            y += h + (extra_margin if (self._extra_widget or self._items) else 0.0)
            has_content = True

        if self._extra_widget is not None:
            w, h = self._extra_widget.layout(BoxConstraints(0, content_w, 0, float("inf")))
            self._extra_widget.set_bounds_internal((avail - w) / 2, y, w, h)
            y += h + (content_gap if self._items else 0.0)
            has_content = True

        if self._items:
            block_x = pad_h
            block_w = max(1.0, avail - 2 * pad_h)
            inner_w = max(1.0, block_w - 2 * content_pad_h)
            block_y = y
            inner_y = block_y + content_pad_v
            for index, child in enumerate(self._items):
                _, child_h = child.layout(
                    BoxConstraints(
                        min_width=inner_w,
                        max_width=inner_w,
                        min_height=0,
                        max_height=float("inf"),
                    )
                )
                child.set_bounds_internal(
                    block_x + content_pad_h, inner_y, inner_w, max(child_h, 0.0)
                )
                inner_y += max(child_h, 0.0)
                if index < len(self._items) - 1:
                    inner_y += gap
            block_h = max(0.0, inner_y - block_y) + content_pad_v
            self._content_rect = (block_x, block_y, block_w, block_h)
            y += block_h
            has_content = True

        if has_content:
            y += pad_v
        else:
            y = 0.0
        self.width, self.height = constraints.constrain(avail, y)
        return (self.width, self.height)

    # ==================== 渲染 ====================

    def render(self, context: IGraphicsContext):
        if self._content_rect is not None:
            x, y, w, h = self._content_rect
            context.draw_rectangle(
                Rect(x, y, w, h),
                fill_color=theme_manager.current_theme.fill_quaternary,
                border_color=None,
                border_width=0,
            )
        for widget in self._managed:
            widget.paint(context)

    # ==================== 命中 ====================

    def find_component_at(self, x: float, y: float):
        """自身不参与命中；操作区 / 内容子组件正常可交互。"""
        if not self.visible or not self.contains_point(x, y):
            return None
        for child in reversed(self._managed):
            if not child.visible:
                continue
            result = child.find_component_at(x - child.offset_x, y - child.offset_y)
            if result is not None:
                return result
        return None


__all__ = ["Result"]
