"""P1-A 基础设施测试：统一焦点环（``ui/_focus_ring.py``）与命中区工具（``ui/_hit_area.py``）。

对应审计 §4.3（无统一焦点环基础设施）与 §4.4（命中 <24），为后续组件接入提供
唯一实现与回归基线。
"""

from unittest.mock import MagicMock

from lyncui.core.graphics import Rect
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Component, Window
from lyncui.ui._focus_ring import (
    FOCUS_RING_ALPHA,
    FOCUS_RING_SPREAD,
    FocusableMixin,
    focus_ring_bounds,
    paint_focus_ring,
)
from lyncui.ui._hit_area import HIT_MIN_SIZE, contains_hit, expand_hit_rect, hit_slack

# ==================== 焦点环 ====================


def test_focus_ring_bounds_expands_for_paint_bounds():
    assert focus_ring_bounds(100, 40) == (
        -FOCUS_RING_SPREAD,
        -FOCUS_RING_SPREAD,
        100 + FOCUS_RING_SPREAD * 2,
        40 + FOCUS_RING_SPREAD * 2,
    )


def test_paint_focus_ring_outer_glow_uses_primary_token():
    ctx = MagicMock()
    rect = Rect(0, 0, 80, 32)
    paint_focus_ring(ctx, rect, radius=4, border_width=1)

    theme = theme_manager.current_theme
    # 外环：外侧 2px 描边、半径 +1（描边中心路径），alpha 10%
    glow_call = ctx.draw_rectangle.call_args_list[0]
    glow = glow_call.kwargs
    assert glow["fill_color"] is None
    assert glow["border_color"].a == FOCUS_RING_ALPHA
    assert glow["border_color"].r == theme.primary.r
    assert glow["border_color"].g == theme.primary.g
    assert glow["border_color"].b == theme.primary.b
    assert glow["border_width"] == FOCUS_RING_SPREAD
    assert glow["radius"] == 4 + FOCUS_RING_SPREAD / 2
    # 路径外扩 spread/2；外边界仍是 -2..82（与旧版填充环一致）
    assert glow_call.args[0] == Rect(-1, -1, 82, 34)

    # 1px 实色边框
    border_call = ctx.draw_rectangle.call_args_list[1]
    border = border_call.kwargs
    assert border["fill_color"] is None
    assert border["border_color"] == theme.primary
    assert border["border_width"] == 1
    assert border_call.args[0] == rect


def test_paint_focus_ring_accepts_status_color():
    ctx = MagicMock()
    paint_focus_ring(ctx, Rect(0, 0, 10, 10), color=theme_manager.current_theme.error)
    assert ctx.draw_rectangle.call_args.kwargs["border_color"].r == theme_manager.current_theme.error.r


class _FocusBox(FocusableMixin, Component):
    """最小可聚焦组件：验证注册 / 焦点环绘制。"""

    def __init__(self):
        super().__init__()
        self._init_focusable()

    def layout(self, constraints):
        self.width, self.height = constraints.constrain(40, 24)
        return (self.width, self.height)

    def render(self, context):
        self.paint_focus_ring(context, Rect(0, 0, self.width, self.height), radius=4.0, border_width=1.0)

    def paint_bounds(self):
        return focus_ring_bounds(self.width, self.height)


def test_focusable_mixin_registers_and_paints_ring_only_when_focused(headless_runner):
    box = _FocusBox()
    window = Window(title="T", width=200, height=120, child=box)
    headless_runner(window)

    assert box in window.focus_manager._focusable_components

    ctx = MagicMock()
    box.render(ctx)
    assert ctx.draw_rectangle.call_count == 0

    window.focus_manager.request_focus(box)
    ctx = MagicMock()
    box.render(ctx)
    # 2px 外环填充 + 1px 实色边框
    assert ctx.draw_rectangle.call_count == 2

    window.focus_manager.clear_focus()
    ctx = MagicMock()
    box.render(ctx)
    assert ctx.draw_rectangle.call_count == 0


def test_focus_change_triggers_repaint_on_target_phase(headless_runner):
    """F-FOCUS-01 回归：FocusManager 以 AT_TARGET 派发，焦点回调必须能触发重绘。"""
    box = _FocusBox()
    window = Window(title="T", width=200, height=120, child=box)
    headless_runner(window)

    calls = []
    original = box.request_repaint

    def _spy():
        calls.append(1)
        return original()

    box.request_repaint = _spy  # type: ignore[method-assign]
    window.focus_manager.request_focus(box)
    window.focus_manager.clear_focus()

    assert len(calls) >= 2


# ==================== 命中区 ====================


def test_expand_hit_rect_centers_small_visual_at_24():
    # 10×10 视觉在 (100, 50) → 外扩到 24×24，中心不变
    x, y, w, h = expand_hit_rect(100, 50, 10, 10)
    assert (w, h) == (HIT_MIN_SIZE, HIT_MIN_SIZE)
    assert (x + w / 2, y + h / 2) == (105, 55)


def test_expand_hit_rect_keeps_compliant_visual():
    assert expand_hit_rect(3, 4, 32, 24) == (3, 4, 32, 24)
    # 仅一个方向不足时只外扩该方向
    x, y, w, h = expand_hit_rect(0, 0, 40, 16)
    assert (x, y, w, h) == (0, -4, 40, 24)


def test_contains_hit_boundaries():
    rect = (0.0, 0.0, 24.0, 24.0)
    assert contains_hit(rect, 0, 0)
    assert contains_hit(rect, 23.9, 23.9)
    assert not contains_hit(rect, 24, 10)
    assert not contains_hit(rect, 10, -0.1)
    # 负局部坐标不被截断
    assert not contains_hit(expand_hit_rect(0, 0, 10, 10), -8, -8)
    assert contains_hit(expand_hit_rect(0, 0, 10, 10), -6, -6)


def test_hit_slack():
    assert hit_slack(10) == (HIT_MIN_SIZE - 10) / 2
    assert hit_slack(24) == 0
    assert hit_slack(40) == 0


# ==================== 组件头文件尺寸约束 ====================


def test_layout_not_affected_by_hit_expansion():
    """外扩命中不得反向挤压布局（仅几何纯函数）。"""
    rect = expand_hit_rect(0, 0, 16, 16)
    assert rect[2] == HIT_MIN_SIZE
    constraint = BoxConstraints.tight(16, 16)
    assert constraint.max_width == 16
