"""遮罩圆角解析（Effects.Disabled / Loading 遮罩共享）。

遮罩必须贴合被覆盖内容的形状：圆角子组件（Button / Card / Console 等）上画直角
遮罩会把表面切成生硬直角块（F-PR-06）。优先继承子组件实际圆角
（``effective_border_radius`` → ``border_radius``），都没有时回退主题
``border_radius``。
"""

from typing import Optional

from ..theme import theme_manager
from .core import Component


def resolve_mask_radius(child: Optional[Component]) -> float:
    """解析单个被覆盖子组件对应的遮罩圆角。

    Args:
        child: 被遮罩的子组件；None（无单子组件 / 多子组件）时回退主题圆角。

    Returns:
        遮罩圆角半径（逻辑像素，>= 0）。
    """
    if child is not None:
        effective = getattr(child, "effective_border_radius", None)
        if isinstance(effective, (int, float)) and not isinstance(effective, bool):
            return max(0.0, float(effective))
        radius = getattr(child, "border_radius", None)
        if isinstance(radius, (int, float)) and not isinstance(radius, bool):
            return max(0.0, float(radius))
    return float(theme_manager.current_theme.border_radius)
