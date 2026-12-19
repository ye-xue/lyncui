"""布局容器溢出策略共享助手（方案 B：默认不裁，需要时再裁）。

约定的裁剪矩形是容器自身局部坐标的布局矩形 ``(0, 0, width, height)``：

- ``clip_content=False``（默认）：子组件在布局矩形外的绘制照常进行（点击光晕、
  焦点环、角标、阴影等），本容器的 ``paint_bounds()`` 并入可见子组件的绘制边界，
  供视口剔除与分层脏区保守使用；
- ``clip_content=True``：只裁剪子组件的绘制（不裁剪容器自身的背景 / 边框 / 阴影），
  本容器的 ``paint_bounds()`` 只需布局矩形并集自身装饰边界。

命中不随裁剪或外溢扩大：组件的命中仍由各自的 ``find_component_at`` 决定。
"""

from typing import Iterable, Tuple

Bounds = Tuple[float, float, float, float]


def union_paint_bounds(a: Bounds, b: Bounds) -> Bounds:
    """两个 ``(x, y, w, h)`` 绘制边界的保守外包矩形。"""
    ax0, ay0, aw, ah = a
    bx0, by0, bw, bh = b
    x0 = min(ax0, bx0)
    y0 = min(ay0, by0)
    x1 = max(ax0 + aw, bx0 + bw)
    y1 = max(ay0 + ah, by0 + bh)
    return (x0, y0, x1 - x0, y1 - y0)


def children_paint_bounds(children: Iterable[object], width: float, height: float) -> Bounds:
    """容器布局矩形 ∪ 可见子组件的绘制边界（含子组件 offset）。"""
    x0, y0 = 0.0, 0.0
    x1, y1 = float(width), float(height)
    for child in children:
        if not getattr(child, "visible", True):
            continue
        bx, by, bw, bh = child.paint_bounds()  # type: ignore[attr-defined]
        cx0 = float(child.offset_x) + bx  # type: ignore[attr-defined]
        cy0 = float(child.offset_y) + by  # type: ignore[attr-defined]
        x0 = min(x0, cx0)
        y0 = min(y0, cy0)
        x1 = max(x1, cx0 + bw)
        y1 = max(y1, cy0 + bh)
    return (x0, y0, x1 - x0, y1 - y0)


def paint_children(owner, context) -> None:
    """按 ``owner.clip_content`` 绘制全部直接子组件。

    ``clip_content=True`` 时把子组件绘制裁到 ``(0, 0, width, height)``；默认不裁剪。
    ``save_clip`` / ``restore_clip`` 成对（异常路径也在 ``finally`` 中恢复裁剪栈）。
    """
    clip = bool(getattr(owner, "clip_content", False))
    if clip:
        context.save_clip()
        context.clip_rect(0, 0, owner.width, owner.height)
    try:
        for child in owner._children:
            child.paint(context)
    finally:
        if clip:
            context.restore_clip()


__all__ = ["union_paint_bounds", "children_paint_bounds", "paint_children"]
