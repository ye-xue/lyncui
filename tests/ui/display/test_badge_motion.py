"""Badge 数字 zoom + processing 呼吸环（审计批次 2，P1）。

覆盖：
- 数字 / 圆点出现、离场 zoom（0.3s easeOutBack，clamp=False 保留回弹）；
- 离场动画期间按离场前形态绘制（count 归零不显示 "0"）；
- 动效关闭 / 无 animation_manager 直接落终值；
- 动画帧只 request_repaint，绝不 request_layout；
- processing 呼吸环 1.2s 循环：直接 Animatable 逐帧失效、隐藏暂停协议（白名单）、
  reduced/off 时静态状态点；
- 分层渲染帧只含 BASE_LAYER、mark_all_layers_dirty 不增加。
"""

from typing import List
from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import AnimationFrame
from lyncui.ui import Badge, BoxConstraints, Window
from lyncui.ui.motion import reset_motion_state, set_motion_tier
from tests.ui._layered import BASE_LAYER, make_layered_window

from ._spy_context import SpyContext


class _MockRoot:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()
        self.hwnd = None

    def __bool__(self):
        return True


@pytest.fixture(autouse=True)
def _reset_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _method_calls(ctx, method: str):
    return [c for c in ctx.calls if c["method"] == method]


def _make_badge(**kwargs):
    root = _MockRoot()
    badge = Badge(**kwargs)
    badge.parent = root
    badge.layout(BoxConstraints.tight(24, 24))
    return badge, root


def _render_spy(badge) -> SpyContext:
    ctx = SpyContext()
    badge.render(ctx)
    return ctx


class TestZoomTransition:
    def test_appearance_registers_and_interpolates(self):
        badge, root = _make_badge(count=0)
        _render_spy(badge)
        root.animation_manager.register.assert_not_called()

        badge.count = 5
        _render_spy(badge)
        root.animation_manager.register.assert_called_with(badge._zoom_ctrl)
        assert badge._zoom_value == pytest.approx(0.0)

        badge._zoom_ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        assert 0.0 < badge._zoom_value < 1.0
        ctx = _render_spy(badge)
        opacities = [c["opacity"] for c in _method_calls(ctx, "set_opacity")]
        assert opacities and 0.0 < opacities[-1] < 1.0
        assert _method_calls(ctx, "scale")

        badge._zoom_ctrl.on_animation_frame(AnimationFrame(0.1, 0.2))
        assert badge._zoom_tween is None
        assert badge._zoom_value == pytest.approx(1.0)
        # 动画完成后按 1:1 绘制（无 transform / opacity 包装）
        ctx = _render_spy(badge)
        assert _method_calls(ctx, "set_opacity") == []

    def test_appearance_overshoots_with_clamp_false(self):
        badge, _root = _make_badge(count=0)
        _render_spy(badge)
        badge.count = 5
        _render_spy(badge)
        # 0.24s / 0.3s → curve(0.8) ≈ 1.11（ease_out_back 回弹），clamp=False 保留越界
        badge._zoom_ctrl.on_animation_frame(AnimationFrame(0.0, 0.24))
        assert badge._zoom_value > 1.0

    def test_leave_uses_previous_text_until_finished(self):
        badge, _root = _make_badge(count=5)
        _render_spy(badge)
        assert badge._zoom_value == pytest.approx(1.0)

        badge.count = 0
        _render_spy(badge)
        assert badge._zoom_visible is False
        assert badge._last_visible_text == "5"
        badge._zoom_ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        assert 0.0 < badge._zoom_value < 1.0
        ctx = _render_spy(badge)
        assert "5" in ctx.texts()
        assert "0" not in ctx.texts()

        badge._zoom_ctrl.on_animation_frame(AnimationFrame(0.1, 0.2))
        assert badge._zoom_value == pytest.approx(0.0)
        ctx = _render_spy(badge)
        assert _method_calls(ctx, "draw_text") == []
        assert _method_calls(ctx, "draw_ellipse") == []

    def test_hidden_does_not_animate(self):
        badge, _root = _make_badge(count=0, hidden=True)
        badge.count = 5
        ctx = _render_spy(badge)
        assert badge._zoom_visible is False
        assert _method_calls(ctx, "draw_ellipse") == []

    def test_animation_frames_never_request_layout(self):
        badge, _root = _make_badge(count=0)
        _render_spy(badge)
        badge.count = 5
        _render_spy(badge)
        badge.request_layout = MagicMock()
        badge.request_repaint = MagicMock()
        for _ in range(20):
            badge._zoom_ctrl.on_animation_frame(AnimationFrame(0.0, 1 / 60))
        assert badge.request_repaint.called
        assert not badge.request_layout.called

    def test_no_manager_snaps(self):
        badge = Badge(count=0)
        badge.layout(BoxConstraints.tight(24, 24))
        badge.count = 5
        ctx = _render_spy(badge)
        assert badge._zoom_value == pytest.approx(1.0)
        assert badge._zoom_tween is None
        assert _method_calls(ctx, "draw_ellipse")

    def test_motion_off_snaps_and_does_not_register(self):
        badge, root = _make_badge(count=0)
        _render_spy(badge)
        set_motion_tier("off")
        badge.count = 5
        _render_spy(badge)
        assert badge._zoom_value == pytest.approx(1.0)
        root.animation_manager.register.assert_not_called()

    def test_unmount_stops_zoom(self):
        badge, root = _make_badge(count=0)
        _render_spy(badge)
        badge.count = 5
        _render_spy(badge)
        assert badge._zoom_ctrl.is_animation_active() is True
        badge.on_unmount()
        root.animation_manager.unregister.assert_called_with(badge._zoom_ctrl)
        assert badge._zoom_tween is None

    def test_paint_bounds_cover_zoom_overshoot(self):
        badge = Badge(count=5)
        badge.width, badge.height = 24.0, 24.0
        x0, y0, w, h = badge.paint_bounds()
        assert y0 < 0.0
        assert x0 + w > 24.0


def _mount(headless_runner, badge):
    win = Window(title="t", width=300, height=200, children=[badge])
    runner = headless_runner(win)
    return win, runner


def _find(widget, cls):
    stack = [widget]
    while stack:
        node = stack.pop()
        if isinstance(node, cls):
            return node
        stack.extend(node.all_children)
    return None


class TestProcessingRing:
    def test_processing_registers_animatable_and_draws_ring(self, headless_runner):
        badge = Badge(status="processing")
        win, runner = _mount(headless_runner, badge)
        try:
            runner.pump_frame()
            badge = _find(win, Badge)
            assert badge._processing_active is True
            assert win.animation_manager.has_active_animations() is True

            ctx = runner.pump_frame()
            assert ctx.find_calls("draw_arc"), "processing 应绘制呼吸环"
            assert ctx.find_calls("draw_rectangle"), "processing 仍绘制状态点"
        finally:
            runner.teardown()

    def test_processing_advances_and_repaints(self, headless_runner):
        badge = Badge(status="processing")
        win, runner = _mount(headless_runner, badge)
        try:
            runner.pump_frame()
            badge = _find(win, Badge)
            before = badge._processing_curved.value

            repaints: List[int] = []
            request_repaint = badge.request_repaint
            badge.request_repaint = lambda: (repaints.append(1), request_repaint())[1]
            for _ in range(10):
                win.animation_manager._process_frame(1 / 60)
            assert repaints, "直接 Animatable 必须逐帧 request_repaint（AGENTS §8.5）"
            assert badge._processing_curved.value != before
        finally:
            runner.teardown()

    def test_processing_pauses_when_hidden_and_resumes(self, headless_runner):
        badge = Badge(status="processing")
        win, runner = _mount(headless_runner, badge)
        try:
            runner.pump_frame()
            badge = _find(win, Badge)
            assert badge.is_animation_paused() is False
            assert win.animation_manager.has_active_animations() is True

            badge.visible = False
            assert badge.is_animation_paused() is True
            assert win.animation_manager.has_active_animations() is False
            progress_before = badge._processing_curved.value
            for _ in range(3):
                win.animation_manager._process_frame(1 / 60)
            assert badge._processing_curved.value == pytest.approx(progress_before)

            badge.visible = True
            assert badge.is_animation_paused() is False
            assert win.animation_manager.has_active_animations() is True
            win.animation_manager._process_frame(1 / 60)
            assert badge._processing_curved.value != progress_before
        finally:
            runner.teardown()

    def test_status_change_stops_processing(self, headless_runner):
        badge = Badge(status="processing")
        win, runner = _mount(headless_runner, badge)
        try:
            runner.pump_frame()
            badge = _find(win, Badge)
            badge.status = "success"
            assert badge._processing_active is False
            assert win.animation_manager.has_active_animations() is False
            ctx = runner.pump_frame()
            assert not ctx.find_calls("draw_arc")
        finally:
            runner.teardown()

    def test_motion_off_renders_static_dot(self, headless_runner):
        badge = Badge(status="processing")
        win, runner = _mount(headless_runner, badge)
        try:
            set_motion_tier("off")
            runner.pump_frame()
            badge = _find(win, Badge)
            assert badge._processing_active is False
            assert win.animation_manager.has_active_animations() is False
            ctx = runner.pump_frame()
            assert ctx.find_calls("draw_rectangle")
            assert not ctx.find_calls("draw_arc")
        finally:
            runner.teardown()

    def test_runtime_motion_off_finishes_loop(self, headless_runner):
        badge = Badge(status="processing")
        win, runner = _mount(headless_runner, badge)
        try:
            runner.pump_frame()
            badge = _find(win, Badge)
            assert badge._processing_active is True
            set_motion_tier("off")
            assert badge._processing_active is False
            assert win.animation_manager.has_active_animations() is False
        finally:
            runner.teardown()
            set_motion_tier(None)

    def test_paint_bounds_cover_breathing_ring(self):
        badge = Badge(status="processing")
        badge.layout(BoxConstraints.tight(60, 24))
        x, y, w, h = badge.paint_bounds()
        assert x < 0.0
        assert w > badge.width


class TestLayeredBadgeFrames:
    def test_zoom_transition_repaints_base_layer_only(self, headless_runner):
        badge = Badge(count=0)
        win, runner, renderer = make_layered_window(
            headless_runner, children=[badge], width=300, height=200
        )
        runner.pump_frame()
        badge.count = 5
        badge.request_repaint()
        runner.pump_frame()
        assert badge._zoom_ctrl.is_animation_active() is True

        renderer.reset_recording()
        for _ in range(2):
            win.animation_manager._process_frame(1 / 60)
        runner.pump_frame()
        assert renderer.frames
        for frame in renderer.frames:
            assert frame in ([], [BASE_LAYER])
        assert renderer.all_dirty_calls == 0
