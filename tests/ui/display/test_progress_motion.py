"""Progress 确定态 percent 绘制期过渡（审计批次 1，P0）。

覆盖：
- percent 变化启动 0.3s / ease_in_out_circ 的绘制期 Tween；
- 首帧 / 无 animation_manager / 动效关闭直接落终值（不注册动画）；
- 动画帧只 request_repaint，绝无 request_layout；
- line / circle / dashboard 均按插值 percent 绘制。
"""

from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import AnimationFrame
from lyncui.ui import BoxConstraints, Progress
from lyncui.ui.motion import reset_motion_state, set_motion_tier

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


def _method_calls(ctx: SpyContext, method: str):
    return [c for c in ctx.calls if c["method"] == method]


def _mounted_progress(percent: float = 0) -> tuple:
    root = _MockRoot()
    progress = Progress(percent=percent, show_info=False)
    progress.parent = root
    return progress, root


class TestPercentTransition:
    def test_percent_change_registers_and_interpolates(self):
        progress, root = _mounted_progress(0)
        progress.request_repaint = MagicMock()

        progress.percent = 80
        root.animation_manager.register.assert_called_with(progress._percent_ctrl)
        tween = progress._percent_tween
        assert tween is not None
        assert progress._display_percent == pytest.approx(0.0)

        progress._percent_ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        assert 0.0 < progress._display_percent < 80.0
        assert progress.request_repaint.called

        progress._percent_ctrl.on_animation_frame(AnimationFrame(0.1, 0.3))
        assert progress._display_percent == pytest.approx(80.0)
        assert progress._percent_tween is None

    def test_animation_frames_never_request_layout(self):
        progress, _root = _mounted_progress(0)
        progress.request_layout = MagicMock()
        progress.request_repaint = MagicMock()
        progress.percent = 100

        for _ in range(20):
            progress._percent_ctrl.on_animation_frame(AnimationFrame(0.0, 1 / 60))
        assert progress.request_repaint.call_count == 20
        assert not progress.request_layout.called

    def test_first_value_snaps_without_animation(self):
        # 构造时 percent=50 且未挂载：直接落位（首帧无动画）
        progress = Progress(percent=50, show_info=False)
        assert progress._display_percent == pytest.approx(50.0)
        progress.parent = _MockRoot()
        progress.layout(BoxConstraints(0, 400, 0, 100))
        ctx = SpyContext()
        progress.render(ctx)
        fills = [c for c in _method_calls(ctx, "draw_rectangle") if c["fill"] is not None]
        assert fills[-1]["rect"].width == pytest.approx(progress.width * 0.5)

    def test_no_manager_snaps_to_target(self):
        progress = Progress(percent=0, show_info=False)
        progress.percent = 60
        assert progress._display_percent == pytest.approx(60.0)
        assert progress._percent_tween is None

    def test_motion_off_snaps_to_target(self):
        progress, root = _mounted_progress(0)
        set_motion_tier("off")
        progress.percent = 60
        assert progress._display_percent == pytest.approx(60.0)
        assert progress._percent_tween is None
        root.animation_manager.register.assert_not_called()

    def test_unmount_unregisters(self):
        progress, root = _mounted_progress(0)
        progress.percent = 50
        progress.on_unmount()
        root.animation_manager.unregister.assert_called_with(progress._percent_ctrl)
        assert progress._percent_tween is None

    def test_indeterminate_ignores_percent_transition(self):
        progress, root = _mounted_progress(0)
        progress.indeterminate = True
        progress.percent = 70
        assert progress._display_percent == pytest.approx(70.0)
        assert progress._percent_tween is None
        root.animation_manager.register.assert_not_called()


class TestInterpolatedRendering:
    def test_line_fill_uses_display_percent(self):
        progress = Progress(percent=100, show_info=False)
        progress.layout(BoxConstraints(0, 400, 0, 100))
        progress._display_percent = 40.0
        ctx = SpyContext()
        progress.render(ctx)
        fills = [c for c in _method_calls(ctx, "draw_rectangle") if c["fill"] is not None]
        assert len(fills) == 2  # track + fill
        assert fills[-1]["rect"].width == pytest.approx(progress.width * 0.4)

    def test_circle_arc_uses_display_percent(self):
        progress = Progress(percent=100, type="circle", show_info=False)
        progress.layout(BoxConstraints(0, 400, 0, 400))
        progress._display_percent = 25.0
        ctx = SpyContext()
        progress.render(ctx)
        arcs = _method_calls(ctx, "draw_arc")
        assert arcs and arcs[0]["sweep_angle"] == pytest.approx(90.0)

    def test_dashboard_arc_uses_display_percent(self):
        progress = Progress(percent=100, type="dashboard", show_info=False)
        progress.layout(BoxConstraints(0, 400, 0, 400))
        progress._display_percent = 50.0
        ctx = SpyContext()
        progress.render(ctx)
        arcs = _method_calls(ctx, "draw_arc")
        assert len(arcs) == 2
        assert arcs[1]["sweep_angle"] == pytest.approx(270 * 0.5)
