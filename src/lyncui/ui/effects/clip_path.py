"""
ClipPath 任意形状裁剪包装器

将子组件的渲染裁剪到任意路径形状内，路径由 builder 回调在渲染阶段
通过 ctx.create_path() 构建（路径对象绑定渲染上下文，只能在渲染时创建）。

用法：
    def round_clip(ctx, path):
        path.add_rect(Rect(0, 0, 120, 60), radius=12)

    ClipPath(builder=round_clip, child=image)
"""

from typing import Callable, Optional

from ...platform.rendering import IGraphicsContext
from ..attributes import reactive_attr
from ..core import Component
from ._base import _SingleChildEffectBase


class ClipPath(_SingleChildEffectBase):
    """
    任意形状裁剪包装器

    将子组件的渲染裁剪到 builder 构建的路径形状内，超出路径的部分不显示。

    用法：
        ClipPath(builder=lambda ctx, path: path.add_ellipse(Rect(0, 0, 80, 80)), child=avatar)

    Args:
        builder: 路径构建回调，签名 builder(ctx: IGraphicsContext, path: Path) -> None。
                 在每次渲染时调用，用于构建裁剪路径（局部坐标系）。
        child: 子组件
    """

    # ── 声明式属性（reactive_attr）──
    builder: Optional[Callable] = reactive_attr(default=None, invalidates="repaint")

    def __init__(self, builder: Optional[Callable] = None, child: Optional[Component] = None, **kwargs):
        """
        Args:
            builder: 路径构建回调，签名 (ctx, path)，在渲染时构建裁剪路径
            child: 子组件
        """
        super().__init__(child=child, **kwargs)
        self.builder = builder

    def render(self, ctx: IGraphicsContext):
        if not self._child:
            return

        if not self.builder:
            # 未提供 builder 时退化为普通容器，子组件照常渲染（无裁剪）
            self._child.paint(ctx)
            return

        path = ctx.create_path()
        try:
            self.builder(ctx, path)
            ctx.save_clip()
            ctx.clip_path(path)
            self._child.paint(ctx)
            ctx.restore_clip()
        finally:
            path.dispose()

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        """命中限制在自身矩形内。

        渲染层暂无 point-in-path 判定，无法做路径形状的精确命中；
        与 ClipRect 一致，命中边界为组件自身矩形。
        """
        if not self.visible or not self.contains_point(x, y):
            return None
        if not self._child:
            return self
        child = self._child
        result = child.find_component_at(x - child.offset_x, y - child.offset_y)
        return result or self
