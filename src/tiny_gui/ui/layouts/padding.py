"""
Padding 布局组件
"""

from typing import Optional, Tuple, Union

from ...platform.rendering import IGraphicsContext
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ._insets import deflate_constraints, inflate_size, normalize_insets
from ._overflow import children_paint_bounds, paint_children


class Padding(Component):
    """内边距容器（Flutter Padding）

    在子组件周围添加内边距。
    Example:
        Padding(padding=20, child=Text(text="Hello"))

        Padding(padding=(10, 20, 10, 20), child=Button(text="按钮"))
    """

    # 四边内边距字段（构造器经 setter 写入，显式注解供 mypy 推断）
    padding_left: float
    padding_top: float
    padding_right: float
    padding_bottom: float
    # 默认不裁剪：子组件溢出 padding 外仍绘制；需要裁到自身布局矩形时显式传 True。
    clip_content = reactive_attr(default=False, invalidates="repaint")

    def __init__(
        self,
        padding: Union[int, Tuple[int, int, int, int]] = 0,
        child: Optional[Component] = None,
        clip_content: bool = False,
        key=None,
    ):
        """初始化 Padding。

        Args:
            padding: 内边距。传入 int 表示四边均匀，传入 tuple (left,top,right,bottom) 分别指定。
            child: 子组件。
            clip_content: 是否裁剪超出自身布局矩形的子组件绘制，默认 False 不裁剪。
            key: 组件标识键。
        """
        super().__init__(key=key)

        self.clip_content = bool(clip_content)
        self.padding = padding  # type: ignore[assignment]

        if child:
            self.add_child(child)

    @property
    def padding(self) -> Tuple[float, float, float, float]:
        return (self.padding_left, self.padding_top, self.padding_right, self.padding_bottom)

    @padding.setter
    def padding(self, value: Union[int, Tuple[int, int, int, int]]):
        insets = normalize_insets(value)
        current = (
            getattr(self, "padding_left", None),
            getattr(self, "padding_top", None),
            getattr(self, "padding_right", None),
            getattr(self, "padding_bottom", None),
        )
        if current == insets:
            return
        self.padding_left, self.padding_top, self.padding_right, self.padding_bottom = insets
        self.request_layout()

    @property
    def padding_horizontal(self) -> float:
        return self.padding_left + self.padding_right

    @property
    def padding_vertical(self) -> float:
        return self.padding_top + self.padding_bottom

    def get_preferred_size(self) -> Tuple[float, float]:
        if self._children and self._children[0].visible:
            child_w, child_h = self._children[0].get_preferred_size()
            return inflate_size(child_w, child_h, self.padding)
        return inflate_size(0.0, 0.0, self.padding)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        padding = self.padding
        if not self._children or not self._children[0].visible:
            # 子组件隐藏时视为空容器：仅保留自身内边距
            return constraints.constrain(*inflate_size(0.0, 0.0, padding))

        child = self._children[0]

        child_constraints = deflate_constraints(constraints, padding)

        child_width, child_height = child.layout(child_constraints)

        child.set_bounds_internal(self.padding_left, self.padding_top, child_width, child_height)

        self.width, self.height = inflate_size(child_width, child_height, padding)

        return constraints.constrain(self.width, self.height)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：不裁剪时并入可见子组件的外溢绘制（AGENTS §18）。"""
        if self.clip_content:
            return super().paint_bounds()
        return children_paint_bounds(self._children, self.width, self.height)

    def render(self, context: IGraphicsContext):
        paint_children(self, context)
