"""命中区工具：视觉矩形与命中矩形分离（GUIDE_design §3.3 / §3.8、AGENTS §18）。

审计 §4.4（F-DA-12 / F-NAV-03 / F-DB-02 / F-DB-03 / F-DB-04 等 20+ 处）指出：
关闭 / 清空 / 步进 / 箭头 / 圆点 / 文字按钮等热区普遍 <24×24（最小 10×10）。
规范要求「可点击件最小命中 24×24（视觉 12/16 + 外扩 slack）」，并**不得**因外扩
命中而反向挤压布局。

统一做法：组件保留视觉矩形 ``_icon_rect()`` 用于绘制，命中用
:func:`expand_hit_rect` 把视觉矩形**以中心为基准**外扩到至少 ``min_size``，
再用 :func:`contains_hit` 判定；负局部坐标先守卫再换算（不得 ``int()`` 向零截断）。
"""

from typing import Tuple

#: 可点击件最小命中边（逻辑像素，GUIDE_design §3.3）
HIT_MIN_SIZE = 24.0


def expand_hit_rect(
    x: float,
    y: float,
    width: float,
    height: float,
    min_size: float = HIT_MIN_SIZE,
) -> Tuple[float, float, float, float]:
    """把视觉矩形以中心为基准外扩到至少 ``min_size × min_size`` 的命中矩形。

    Args:
        x: 视觉矩形左上角 x（局部坐标）。
        y: 视觉矩形左上角 y（局部坐标）。
        width: 视觉宽度。
        height: 视觉高度。
        min_size: 最小命中边长（默认 :data:`HIT_MIN_SIZE` = 24）。

    Returns:
        ``(x, y, width, height)`` 命中矩形；视觉已达标时原样返回。
    """
    min_edge = float(min_size)
    if width >= min_edge and height >= min_edge:
        return (float(x), float(y), float(width), float(height))
    target_w = max(float(width), min_edge)
    target_h = max(float(height), min_edge)
    return (
        float(x) - (target_w - float(width)) / 2.0,
        float(y) - (target_h - float(height)) / 2.0,
        target_w,
        target_h,
    )


def contains_hit(rect: Tuple[float, float, float, float], x: float, y: float) -> bool:
    """判断局部坐标 ``(x, y)`` 是否落在命中矩形内（含左/上边界，不含右/下边界）。

    负坐标不做取整截断（AGENTS §18 命中守卫）。
    """
    rx, ry, rw, rh = rect
    return rx <= x < rx + rw and ry <= y < ry + rh


def hit_slack(visual_size: float, min_size: float = HIT_MIN_SIZE) -> float:
    """视觉边长需要向两侧各外扩的 slack（未达标时为正，达标为 0）。"""
    return max(0.0, (float(min_size) - float(visual_size)) / 2.0)


__all__ = ["HIT_MIN_SIZE", "contains_hit", "expand_hit_rect", "hit_slack"]
