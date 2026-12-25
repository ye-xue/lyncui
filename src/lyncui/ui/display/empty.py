"""空状态组件：图标 + 标题 + 描述 + 操作。"""

from typing import List, Optional, Tuple

from ...core import Rect
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._empty_state import EMPTY_DETAILS, EMPTY_GRAPHIC, EmptyImageSpec, draw_empty_graphic
from .._metrics import empty_metrics, resolve_component_tokens
from ..core import BoxConstraints, Component
from ..layouts import Column
from .icon import Icon
from .text import Text


class _EmptyGraphic(Component):
    """Empty 默认图形（矢量插画，可主题染色）。

    ``size=None`` 时随 ``empty_metrics()["icon_size"]`` 动态取值（紧凑 / 组件覆盖生效）。
    绘制几何与 ``ui._empty_state.draw_empty_graphic`` 同源（``draw_empty_state``
    的自绘面板使用同一函数），不再维护第二套比例常量（附录 D「空态通道统一」）。
    """

    _size: Optional[float]

    def __init__(self, size: Optional[float] = None, **kwargs):
        super().__init__(**kwargs)
        self._size = float(size) if size is not None else None

    @property
    def size(self) -> float:
        if self._size is not None:
            return self._size
        return float(empty_metrics()["icon_size"])

    @size.setter
    def size(self, value: Optional[float]):
        new_value = None if value is None else float(value)
        if self._size == new_value:
            return
        self._size = new_value
        self.request_layout()

    def get_preferred_size(self) -> Tuple[float, float]:
        side = self.size
        return (side, side)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        side = self.size
        self.width = max(constraints.min_width, min(side, constraints.max_width))
        self.height = max(constraints.min_height, min(side, constraints.max_height))
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        draw_empty_graphic(context, Rect(0, 0, self.width, self.height))


class Empty(Column):
    """居中的空状态提示，可放在 ListView / Tree / Container 中。

    用法::

        Empty()
        Empty(description="没有匹配结果", details="试试调整筛选条件")
        Empty(description="暂无数据", children=[Button(text="新建", type="primary")])
    """

    def __init__(
        self,
        description: str = "暂无数据",
        details: Optional[str] = EMPTY_DETAILS,
        image: EmptyImageSpec = EMPTY_GRAPHIC,
        children: Optional[List[Component]] = None,
        key=None,
        **kwargs,
    ):
        tokens = resolve_component_tokens("Empty")
        # 默认图形 = 共享矢量插画哨兵（与 draw_empty_state 同一实现）；
        # 显式传字符串 / Component / None 时按调用方意图绘制。
        self._image: EmptyImageSpec = image
        self._image_widget: Optional[Component] = None
        self._details = details
        self._description_widget = Text(
            text=description,
            font_size=int(tokens["description_font_size"]),
            color=tokens["description"],
            selectable=False,
        )
        self._details_widget: Optional[Text] = None

        parts: List[Component] = []
        self._rebuild_image_widget()
        image_widget: Optional[Component] = self._image_widget
        if image_widget is not None:
            parts.append(image_widget)
        parts.append(self._description_widget)
        if details:
            self._details_widget = Text(
                text=details,
                font_size=int(tokens["details_font_size"]),
                color=tokens["details"],
                selectable=False,
            )
            parts.append(self._details_widget)
        if children:
            parts.extend(children)

        super().__init__(
            children=parts,
            spacing=int(tokens["gap"]),
            padding=empty_metrics()["padding"],
            main_axis_align="center",
            main_axis_size="max",
            cross_axis_align="center",
            key=key,
            **kwargs,
        )

    # ==================== 内容属性 ====================

    @property
    def description(self) -> str:
        return str(self._description_widget.text)

    @description.setter
    def description(self, value: str):
        self._description_widget.text = value
        self.request_layout()

    @property
    def details(self) -> Optional[str]:
        """次级说明（原生扩展，非 AntD 参数）。"""
        return self._details

    @details.setter
    def details(self, value: Optional[str]):
        if self._details == value:
            return
        self._details = value
        tokens = resolve_component_tokens("Empty")
        if value:
            if self._details_widget is None:
                self._details_widget = Text(
                    text=value,
                    font_size=int(tokens["details_font_size"]),
                    color=tokens["details"],
                    selectable=False,
                )
                index = self._children.index(self._description_widget) + 1
                self.insert_child(index, self._details_widget)
            else:
                self._details_widget.text = value
        elif self._details_widget is not None:
            self.remove_child(self._details_widget)
            self._details_widget = None
        self.request_layout()

    @property
    def image(self) -> EmptyImageSpec:
        """空态图形：``EMPTY_GRAPHIC``（默认矢量插画）/ 字符串 / Component / None。"""
        return self._image

    @image.setter
    def image(self, value: EmptyImageSpec):
        if self._image is value or self._image == value:
            return
        self._image = value
        old = self._image_widget
        self._rebuild_image_widget()
        if old is not None:
            self.remove_child(old)
        if self._image_widget is not None:
            self.insert_child(0, self._image_widget)
        self.request_layout()

    def _rebuild_image_widget(self) -> None:
        tokens = resolve_component_tokens("Empty")
        if self._image is EMPTY_GRAPHIC:
            # 默认图形：与 draw_empty_state 共享的矢量插画（不再用 Emoji，F-DA-27）
            self._image_widget = _EmptyGraphic()
        elif self._image is None:
            self._image_widget = None
        elif isinstance(self._image, Component):
            self._image_widget = self._image
        else:
            self._image_widget = Icon(
                text=str(self._image),
                size=int(empty_metrics()["icon_size"]),
                color=tokens["graphic"],
            )

    # ==================== 主题 ====================

    def _apply_theme(self):
        tokens = resolve_component_tokens("Empty")
        self.spacing = int(tokens["gap"])
        # 容器内边距走 empty_metrics（compact 主题 16 → 12；组件覆盖同样生效）
        self.padding = empty_metrics()["padding"]
        if isinstance(self._image_widget, _EmptyGraphic):
            # 默认矢量图形：尺寸走 empty_metrics（切主题 / components 覆盖时重读）
            self._image_widget.size = float(empty_metrics()["icon_size"])
        elif isinstance(self._image_widget, Icon):
            # 图标尺寸来自 empty metrics（B3-11）：切主题 / components 覆盖时必须重读
            self._image_widget.size = float(empty_metrics()["icon_size"])
            self._image_widget.color = tokens["graphic"]
        self._description_widget.font_size = int(tokens["description_font_size"])
        self._description_widget.color = tokens["description"]
        if self._details_widget is not None:
            self._details_widget.font_size = int(tokens["details_font_size"])
            self._details_widget.color = tokens["details"]
        self.request_layout()
        self.request_repaint()

    def _on_theme_changed(self, theme_name: str):
        self._apply_theme()

    def on_mount(self):
        super().on_mount()
        theme_manager.add_listener(self._on_theme_changed)

    def on_unmount(self):
        theme_manager.remove_listener(self._on_theme_changed)
        super().on_unmount()


__all__ = ["Empty"]
