"""焦点环测试辅助（第一步：外环改为外侧描边后共用）。

焦点环由 ``ui/_focus_ring.py`` 绘制：矩形外扩 ``spread / 2``、``border_width = spread``
的外侧描边，色值 alpha == :data:`FOCUS_RING_ALPHA`；1px 实色边框单独一个通道。
本模块统一提供检测与几何断言，避免各测试文件各自复制一份实现。
"""

from typing import Any, Dict, List

from lyncui.core.graphics import Rect
from lyncui.ui._focus_ring import FOCUS_RING_ALPHA

__all__ = [
    "ring_calls",
    "ring_outer_bounds",
    "ring_visual_rect",
    "assert_ring_rect",
]


def ring_calls(calls: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """从 headless 绘制调用中取出焦点环外环（alpha == FOCUS_RING_ALPHA 的描边）。

    兼容旧式填充绘制（ring_alpha 的 fill）与新版外侧描边（ring_alpha 的 border），
    便于迁移期两套断言共存。
    """
    return [
        call
        for call in calls
        if call.get("method") == "draw_rectangle"
        and (
            (
                call.get("fill") is None
                and call.get("border") is not None
                and call["border"].a == FOCUS_RING_ALPHA
            )
            or (call.get("fill") is not None and call["fill"].a == FOCUS_RING_ALPHA)
        )
    ]


def ring_outer_bounds(call: Dict[str, Any]):
    """焦点环外环的**外边界**矩形（描边以路径为中心，两侧各展开 width / 2）。

    Returns:
        ``(x, y, width, height)``——与旧版“外扩 spread 的填充矩形”完全一致，
        调用方可以直接沿用原几何断言。
    """
    rect = call["rect"]
    half = float(call.get("border_width", 0.0)) / 2.0
    if call.get("fill") is not None:
        # 旧式填充：矩形本身就是外边界
        return (rect.x, rect.y, rect.width, rect.height)
    return (rect.x - half, rect.y - half, rect.width + half * 2.0, rect.height + half * 2.0)


def ring_visual_rect(call: Dict[str, Any]) -> Rect:
    """焦点环的**外边界** Rect（便于沿用旧版“外扩 spread”的几何断言）。"""
    x, y, width, height = ring_outer_bounds(call)
    return Rect(x, y, width, height)


def assert_ring_rect(call: Dict[str, Any], x: float, y: float, width: float, height: float) -> None:
    """断言焦点环外边界等于 ``(x, y, width, height)``（容忍浮点误差）。"""
    got = ring_outer_bounds(call)
    expected = (float(x), float(y), float(width), float(height))
    for actual, want in zip(got, expected):
        assert abs(actual - want) < 1e-6, f"ring bounds {got} != {expected}"
