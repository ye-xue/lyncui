"""
ClipRect 静态裁剪包装器

将子组件的渲染裁剪到自身边界内，超出部分不显示。
支持水平揭示动画（reveal 0.0 ~ 1.0）。

用法：
    ClipRect(child=long_scrollable_content)
    ClipRect(reveal=0.5, child=content)  # 左半部分揭示
"""

from typing import Optional

from ...platform.rendering import IGraphicsContext
from ..core import Component
from ._base import _SingleChildEffectBase


class ClipRect(_SingleChildEffectBase):
    """
    静态裁剪包装器

    将子组件的渲染裁剪到自身边界内，超出部分不显示。
    reveal 控制水平揭示比例（0.0 ~ 1.0），可配合 AnimatedProps 实现揭示动画。

    用法：
        ClipRect(child=long_scrollable_content)
        ClipRect(reveal=0.5, child=content)
    """

    # reveal 保留手写 property：setter 含 0.0~1.0 钳制
    _reveal: float

    def __init__(self, child: Optional[Component] = None, reveal: float = 1.0, **kwargs):
        """
        Args:
            child: 子组件
            reveal: 水平揭示比例（0.0 ~ 1.0，默认 1.0 完全显示）
        """
        super().__init__(child=child, **kwargs)
        # reveal setter 有钳制与相等性守卫（守卫会先读字段），super 后、setter 前初始化
        self._reveal = 1.0
        self.reveal = reveal

    @property
    def reveal(self) -> float:
        return self._reveal

    @reveal.setter
    def reveal(self, value: float):
        clamped = max(0.0, min(1.0, value))
        if self._reveal == clamped:
            return
        self._reveal = clamped
        self.request_repaint()

    def render(self, ctx: IGraphicsContext):
        if not self._child or self._reveal <= 0:
            return

        clip_w = self.width * self._reveal
        if clip_w < 1:
            return

        ctx.save_clip()
        ctx.clip_rect(0, 0, clip_w, self.height)
        self._child.paint(ctx)
        ctx.restore_clip()

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        """命中限制在裁剪矩形内（自身局部 (0,0,w,h)），裁剪区外不命中。

        与 render 的 clip_rect 语义一致：被裁剪掉的渲染内容同样不可命中；
        reveal < 1.0 时命中宽度按揭示比例收窄。
        """
        if not self.visible or not self.contains_point(x, y):
            return None
        if x >= self.width * self._reveal or self._reveal <= 0:
            return None
        if not self._child:
            return self
        child = self._child
        result = child.find_component_at(x - child.offset_x, y - child.offset_y)
        return result or self
