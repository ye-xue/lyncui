"""
Border 描边包装组件

先渲染子组件，再在其矩形边缘绘制描边（支持圆角）。

使用边界（F-PRIM-16「边框 vs 阴影」）：
- **边框**表达结构边界与状态（1px 控件边框、聚焦/错误态），**阴影**表达抬升
  （浮层/卡片/下拉面板）；同一元素不要用「边框 + 阴影」重复表达同一语义。
- 圆角必须与内容表面一致：``radius=None`` 默认继承主题 ``border_radius``，
  自定义表面（如 Card / 浮层）请传与该表面相同的圆角，避免描边与内容错位。
- 描边是纯装饰，不改变布局/命中；需要「不可点击」提示用 Effects.Disabled 而非改边框色。

用法：
    Border(color=theme_manager.current_theme.primary, border_width=1.5, child=box)  # 圆角默认取主题 border_radius
    Border(color=theme_manager.current_theme.primary, border_width=1.5, radius=0, child=box)  # 显式直角
"""


from typing import Optional

from ...core import Color, Rect
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._color import ColorLike
from ..attributes import color_attr, reactive_attr
from ..core import Component
from ._base import _SingleChildEffectBase


class Border(_SingleChildEffectBase):
    """
    描边包装组件

    在子组件内容之上绘制矩形描边。适用于需要给任意内容加边框的场景。

    用法：
        Border(color=theme_manager.current_theme.border, border_width=1, child=box)  # 圆角默认取主题 border_radius
        Border(color=theme_manager.current_theme.border, border_width=1, radius=0, child=box)  # 显式直角

    Args:
        child: 子组件
        color: 描边颜色（None 时由调用方传入主题语义色）
        border_width: 描边宽度（逻辑像素）
        radius: 圆角半径；None（默认）时取当前主题 ``border_radius``，显式 0 为直角
    """

    # ── 声明式属性（reactive_attr）──
    border_color: Optional[Color] = color_attr(default=None)
    border_width = reactive_attr(default=1.0, invalidates="repaint")
    radius: Optional[float] = reactive_attr(default=None, invalidates="repaint")

    def __init__(
        self,
        child: Optional[Component] = None,
        color: Optional[ColorLike] = None,
        border_width: float = 1.0,
        radius: Optional[float] = None,
        **kwargs,
    ):
        """
        Args:
            child: 子组件
            color: 描边颜色（支持 Signal/Memo getter）
            border_width: 描边宽度（默认 1.0；支持 Signal/Memo getter）
            radius: 圆角半径（None 取当前主题 border_radius；显式 0 为直角；支持 Signal/Memo getter）
        """
        super().__init__(child=child, **kwargs)
        self.border_color = color  # type: ignore[assignment]
        self.border_width = border_width
        self.radius = radius

    @property
    def effective_radius(self) -> float:
        """最终生效圆角：未显式传入（``None``）时取当前主题 ``border_radius``。

        显式 ``0`` 仍为直角（具体值优先于主题默认，AGENTS §17）；主题在渲染期
        动态读取，主题切换后无需重建组件。
        """
        if self.radius is None:
            return float(theme_manager.current_theme.border_radius)
        return max(0.0, float(self.radius))

    def render(self, ctx: IGraphicsContext):
        if not self._child:
            return

        self._child.paint(ctx)

        if self.width > 0 and self.height > 0 and self.border_color is not None and self.border_width > 0:
            ctx.draw_rectangle(
                Rect(0, 0, self.width, self.height),
                border_color=self.border_color,
                border_width=self.border_width,
                radius=self.effective_radius,
            )
