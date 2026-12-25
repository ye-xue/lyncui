"""
Opacity 静态透明度包装器

对子组件应用统一的透明度，子组件渲染代码无需任何修改。

用法：
    Opacity(opacity=0.4, child=Button(text="已禁用"))
"""

from typing import Optional, cast

from ...platform.rendering import IGraphicsContext
from ..core import Component
from ._base import _SingleChildEffectBase


class Opacity(_SingleChildEffectBase):
    """
    静态透明度包装器

    对子组件应用统一的透明度，子组件渲染代码无需任何修改。

    用法：
        Opacity(opacity=0.4, child=Button(text="已禁用"))
    """

    _opacity: float

    @property
    def opacity(self):
        return self._opacity

    @opacity.setter
    def opacity(self, value):
        clamped = max(0.0, min(1.0, value))
        if self._opacity == clamped:
            return
        self._opacity = clamped
        self.request_repaint()

    def __init__(self, opacity: float = 1.0, child: Optional[Component] = None, **kwargs):
        """
        Args:
            opacity: 透明度值（0.0 ~ 1.0）
            child: 子组件
        """
        super().__init__(child=child, **kwargs)
        # opacity setter 有钳制与相等性守卫（守卫会先读字段），super 后、setter 前初始化
        self._opacity = 1.0
        self.opacity = opacity

    def render(self, ctx: IGraphicsContext):
        if not self._child or self.opacity <= 0:
            return

        if self.opacity < 1.0:
            ctx.set_opacity(self.opacity)
        self._child.paint(ctx)

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        """透明度为 0 的组件不可见也不可命中（与 render 跳过子树一致）。

        命中点相对 Opacity 的局部坐标，随子组件自身尺寸传递。
        """
        if not self.visible or self.opacity <= 0:
            return None
        return cast(Optional[Component], super().find_component_at(x, y))
