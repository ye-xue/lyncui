"""FloatingWindow 的纯几何：边界、缩放方向与屏幕边缘收敛。"""

from dataclasses import dataclass
from typing import Dict, Optional, Tuple


@dataclass(frozen=True)
class FloatingRect:
    """窗口客户区内的逻辑像素矩形（左上角 + 宽高）。"""

    x: float
    y: float
    width: float
    height: float


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(float(value), high))


def maximized_rect(
    container_width: float,
    container_height: float,
    margin: float,
) -> FloatingRect:
    """最大化时的可见几何：占满宿主客户区的可用区域（四周保留 ``margin``）。

    最大化是明确的临时布局状态：不受用户 ``min_width`` / ``max_width`` /
    ``min_height`` / ``max_height`` 限制；宿主缩小后只收敛到新的可用区域。
    """
    view_w, view_h = max(0.0, float(container_width)), max(0.0, float(container_height))
    outer = max(0.0, float(margin))
    inset_x = min(outer, view_w / 2.0)
    inset_y = min(outer, view_h / 2.0)
    return FloatingRect(
        inset_x,
        inset_y,
        max(0.0, view_w - 2.0 * inset_x),
        max(0.0, view_h - 2.0 * inset_y),
    )


def fit_bounds(
    x: float,
    y: float,
    width: float,
    height: float,
    *,
    min_width: float,
    min_height: float,
    max_width: float,
    max_height: float,
    container_width: float,
    container_height: float,
    margin: float,
    preferred_width: Optional[float] = None,
    preferred_height: Optional[float] = None,
) -> FloatingRect:
    """把可见几何收敛到客户区；``preferred_*`` 是用户意愿，不被可见收敛写回。

    客户区不足时先缩尺寸、再挪位；窗口恢复后调用方按用户意愿重新求值。
    宿主收缩时以原位置为输入，避免重复收敛改变用户几何。
    """
    view_w, view_h = max(0.0, float(container_width)), max(0.0, float(container_height))
    outer = max(0.0, float(margin))
    usable_w, usable_h = max(0.0, view_w - 2.0 * outer), max(0.0, view_h - 2.0 * outer)
    pref_w = float(preferred_width if preferred_width is not None else width)
    pref_h = float(preferred_height if preferred_height is not None else height)
    floor_w = min(max(0.0, float(min_width)), usable_w)
    floor_h = min(max(0.0, float(min_height)), usable_h)
    limit_w = min(float(max_width), usable_w)
    limit_h = min(float(max_height), usable_h)
    lo_w, hi_w = min(floor_w, limit_w), max(floor_w, limit_w)
    lo_h, hi_h = min(floor_h, limit_h), max(floor_h, limit_h)
    w = _clamp(pref_w, lo_w, hi_w)
    h = _clamp(pref_h, lo_h, hi_h)
    max_x, max_y = max(outer, view_w - outer - w), max(outer, view_h - outer - h)
    return FloatingRect(_clamp(x, outer, max_x), _clamp(y, outer, max_y), w, h)


@dataclass(frozen=True)
class ResizeEdges:
    """缩放的固定对边。"""

    left: bool = False
    right: bool = False
    top: bool = False
    bottom: bool = False


RESIZE_EDGES: Dict[str, ResizeEdges] = {
    "top": ResizeEdges(top=True),
    "bottom": ResizeEdges(bottom=True),
    "left": ResizeEdges(left=True),
    "right": ResizeEdges(right=True),
    "top_left": ResizeEdges(left=True, top=True),
    "top_right": ResizeEdges(right=True, top=True),
    "bottom_left": ResizeEdges(left=True, bottom=True),
    "bottom_right": ResizeEdges(right=True, bottom=True),
}


def resize_rect(
    start: FloatingRect,
    edges: ResizeEdges,
    *,
    dx: float,
    dy: float,
    bounds: Tuple[float, float, float, float],
    container_width: float,
    container_height: float,
    margin: float,
) -> FloatingRect:
    """以按下时的几何为基准，按边界和最小/最大尺寸钳制缩放。"""
    view_w, view_h = max(0.0, float(container_width)), max(0.0, float(container_height))
    outer = max(0.0, float(margin))
    usable_w, usable_h = max(0.0, view_w - 2.0 * outer), max(0.0, view_h - 2.0 * outer)
    floor_w, floor_h = min(max(0.0, float(bounds[0])), usable_w), min(max(0.0, float(bounds[1])), usable_h)
    limit_w, limit_h = min(float(bounds[2]), usable_w), min(float(bounds[3]), usable_h)
    lo_w, hi_w = min(floor_w, limit_w), max(floor_w, limit_w)
    lo_h, hi_h = min(floor_h, limit_h), max(floor_h, limit_h)
    x, y, w, h = start.x, start.y, start.width, start.height
    if edges.left:
        fixed_right = _clamp(x + w, outer + lo_w, view_w - outer)
        w = _clamp(w - dx, lo_w, min(hi_w, fixed_right - outer))
        x = fixed_right - w
    elif edges.right:
        x = _clamp(x, outer, view_w - outer)
        w = _clamp(w + dx, lo_w, min(hi_w, view_w - outer - x))
    if edges.top:
        fixed_bottom = _clamp(y + h, outer + lo_h, view_h - outer)
        h = _clamp(h - dy, lo_h, min(hi_h, fixed_bottom - outer))
        y = fixed_bottom - h
    elif edges.bottom:
        y = _clamp(y, outer, view_h - outer)
        h = _clamp(h + dy, lo_h, min(hi_h, view_h - outer - y))
    return FloatingRect(x, y, w, h)
