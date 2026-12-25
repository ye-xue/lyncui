"""
Background 背景填充包装组件

在子组件后方绘制背景矩形（支持圆角与可选描边），再渲染子组件。

用法：
    Background(color=theme_manager.current_theme.bg_container, child=box)          # 圆角默认取主题 border_radius
    Background(color=theme_manager.current_theme.bg_container, radius=0, child=box)  # 显式直角
"""


from typing import Optional

from ...core import Color, Rect
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from .._color import ColorLike
from ..attributes import color_attr, reactive_attr
from ..core import Component
from ._base import _SingleChildEffectBase


class Background(_SingleChildEffectBase):
    """
    背景填充包装组件

    在子组件矩形位置绘制背景（可同时带描边），子组件覆盖在背景之上。
    相比 Container，语义更纯粹：仅提供装饰层，不参与布局。

    用法：
        Background(color=theme_manager.current_theme.bg_container, child=box)          # 圆角默认取主题 border_radius
        Background(color=theme_manager.current_theme.bg_container, radius=0, child=box)  # 显式直角

    Args:
        child: 子组件
        color: 背景填充色
        radius: 圆角半径；None（默认）时取当前主题 ``border_radius``，显式 0 为直角
        border_color: 可选描边颜色
        border_width: 描边宽度（默认 0 不描边）
    """

    # ── 声明式属性（reactive_attr）──
    background_color: Optional[Color] = color_attr(default=None)
    radius: Optional[float] = reactive_attr(default=None, invalidates="repaint")
    border_color: Optional[Color] = color_attr(default=None)
    border_width = reactive_attr(default=0.0, invalidates="repaint")

    def __init__(
        self,
        child: Optional[Component] = None,
        color: Optional[ColorLike] = None,
        radius: Optional[float] = None,
        border_color: Optional[ColorLike] = None,
        border_width: float = 0.0,
        **kwargs,
    ):
        """
        Args:
            child: 子组件
            color: 背景填充色（支持 Signal/Memo getter）
            radius: 圆角半径（None 取当前主题 border_radius；显式 0 为直角；支持 Signal/Memo getter）
            border_color: 可选描边颜色（支持 Signal/Memo getter）
            border_width: 描边宽度（默认 0 不描边；支持 Signal/Memo getter）
        """
        super().__init__(child=child, **kwargs)
        self.background_color = color  # type: ignore[assignment]
        self.radius = radius
        self.border_color = border_color  # type: ignore[assignment]
        self.border_width = border_width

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
        if self.width > 0 and self.height > 0 and self.background_color is not None:
            ctx.draw_rectangle(
                Rect(0, 0, self.width, self.height),
                fill_color=self.background_color,
                border_color=self.border_color,
                border_width=self.border_width,
                radius=self.effective_radius,
            )
        if self._child:
            self._child.paint(ctx)
