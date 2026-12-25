"""Dialog / Modal 共享遮罩基座（B3）

两类组件 UX 不同（Dialog 自带面板/按钮，Modal 只有遮罩 + 任意 child），但
**遮罩绘制、居中布局、面板命中计算**完全相同，统一收敛到这里：

- ``render_mask``：按动画进度缩放遮罩 alpha（主题 bg_mask 或自定义 mask_opacity）；
- ``layout_centered_panel``：浮层模式铺满约束并把面板居中；inline 模式 shrink-wrap；
- ``point_in_panel``：局部点是否落在面板矩形内（遮罩命中判定的唯一来源）。

遮罩按下的**策略**（是否消费事件、关闭开关、``on_click_mask`` 回调）语义不同，
保留在各自组件中，不在本模块合并。
"""

from typing import Optional, Tuple

from ...core import Color, Rect
from ...platform.rendering import IGraphicsContext
from ...theme import theme_manager
from ..core import BoxConstraints, Component


def render_mask(
    context: IGraphicsContext,
    width: float,
    height: float,
    mask_color: Color,
    progress: float,
    mask_opacity: Optional[float] = None,
) -> None:
    """绘制全窗遮罩：alpha 随动画进度缩放。

    ``mask_opacity`` 为 None 时使用 ``mask_color`` 自带 alpha（主题 bg_mask）；
    显式传入时按 ``mask_opacity * 255`` 覆盖颜色的 alpha。
    """
    if progress <= 0:
        return
    if mask_opacity is None:
        alpha = int(mask_color.a * progress)
    else:
        alpha = int(mask_opacity * 255 * progress)
    context.draw_rectangle(
        Rect(0, 0, width, height), fill_color=mask_color.with_alpha(alpha)
    )


def layout_centered_panel(
    container: Component, constraints: BoxConstraints, *, inline: bool = False
) -> Tuple[float, float]:
    """布局遮罩内的面板并返回容器尺寸。

    - ``inline=False``：容器铺满父约束，面板按内容尺寸居中（窗口 resize 后重新居中）；
    - ``inline=True``：容器 shrink-wrap 面板（内联 Dialog 无遮罩，参与正常布局）。
    """
    if inline:
        child_w, child_h = container.layout(
            BoxConstraints.loose(constraints.max_width, constraints.max_height)
        )
        width, height = constraints.constrain(child_w, child_h)
        container.set_bounds_internal(0, 0, child_w, child_h)
        return (width, height)

    width, height = constraints.constrain(constraints.max_width, constraints.max_height)
    # 内容安全边距：居中面板与窗口边缘至少留 spacing_lg(24)，窄窗不贴边（§4.5）
    margin = float(theme_manager.current_theme.spacing_lg)
    inner_w = max(0.0, width - margin * 2.0)
    inner_h = max(0.0, height - margin * 2.0)
    child_w, child_h = container.layout(BoxConstraints.loose(inner_w, inner_h))
    container.set_bounds_internal(
        max(0.0, (width - child_w) / 2.0),
        max(0.0, (height - child_h) / 2.0),
        child_w,
        child_h,
    )
    return (width, height)


def point_in_panel(panel: Optional[Component], x: float, y: float) -> bool:
    """点 ``(x, y)``（相对遮罩容器）是否落在面板矩形内。"""
    if panel is None:
        return False
    local_x = x - panel.offset_x
    local_y = y - panel.offset_y
    return 0 <= local_x <= panel.width and 0 <= local_y <= panel.height


__all__ = ["layout_centered_panel", "point_in_panel", "render_mask"]
