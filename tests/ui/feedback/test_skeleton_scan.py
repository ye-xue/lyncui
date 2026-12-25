"""Skeleton active 扫光（antd v6 渐变扫光；审计 §2.1 / §5 批次3）。

覆盖：
- 1.4s 循环高亮带平移（渐变带按进度从左向右扫过），替代原透明度脉冲；
- 高亮带 clip 到占位块圆角，绘制期实现（动画帧不触发布局）；
- active 开关保留；动效关闭 / 无 animation_manager 时静态（不注册动画）；
- 隐藏暂停协议：不可见时保留注册但不推进、不驱动帧，重新可见后从当前进度续播；
- 逐帧 request_repaint；on_unmount 注销。
"""

from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import AnimationFrame, Curves
from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.theme import theme_manager
from lyncui.ui import (
    BoxConstraints,
    Skeleton,
    SkeletonButton,
    Window,
)
from lyncui.ui.motion import reset_motion_state, set_motion_tier
from tests.ui._layered import BASE_LAYER, make_layered_window

_SCAN_DURATION = 1.4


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


def _mounted_skeleton(**kwargs) -> tuple:
    root = _MockRoot()
    sk = Skeleton(**kwargs)
    sk.parent = root
    sk.on_mount()
    sk.layout(BoxConstraints(0, 300, 0, 300))
    return sk, root


def _render(component) -> HeadlessGraphicsContext:
    ctx = HeadlessGraphicsContext()
    component.render(ctx)
    return ctx


def _gradients(ctx: HeadlessGraphicsContext):
    return [c for c in ctx.calls if c["method"] == "draw_gradient_rect"]


def _set_progress(sk, progress: float) -> None:
    """直接设置扫光相位（跳过帧推进，便于断言不同进度的绘制结果）。"""
    ctrl = sk._scan_ctrl
    assert ctrl is not None
    ctrl._direction = 1
    ctrl._elapsed = float(progress) * ctrl.duration


class TestSkeletonScanRendering:
    def test_active_draws_clipped_gradient_band(self):
        sk, _root = _mounted_skeleton(active=True, paragraph=False)
        _set_progress(sk, 0.3)
        ctx = _render(sk)

        gradients = _gradients(ctx)
        assert len(gradients) == 1
        assert [c["method"] for c in ctx.calls].count("clip_path") >= 1
        assert ctx.method_count("save_clip") == ctx.method_count("restore_clip")
        # antd Skeleton 动画 timing-function = ease
        assert sk._scan_curve._curve is Curves.ease
        # 高亮带颜色来自主题派生（基色向 fill 加深），不是硬编码十六进制
        colors = gradients[0]["colors"]
        assert len(colors) == 3
        assert colors[0].a == 0 and colors[2].a == 0 and colors[1].a > 0

    def test_band_moves_with_progress(self):
        sk, _root = _mounted_skeleton(active=True, paragraph=False)
        _set_progress(sk, 0.2)
        x1 = _gradients(_render(sk))[0]["rect"].x
        _set_progress(sk, 0.6)
        x2 = _gradients(_render(sk))[0]["rect"].x
        assert x2 > x1

    def test_band_offscreen_at_loop_boundary(self):
        sk, _root = _mounted_skeleton(active=True, paragraph=False)
        _set_progress(sk, 0.0)  # 相位 0：带完全在块左侧外部
        assert _gradients(_render(sk)) == []

    def test_inactive_renders_static_block_only(self):
        sk, _root = _mounted_skeleton(active=False, paragraph=False)
        sk.layout(BoxConstraints(0, 300, 0, 300))
        ctx = _render(sk)
        assert _gradients(ctx) == []
        rects = [c for c in ctx.calls if c["method"] == "draw_rectangle"]
        assert len(rects) == 1
        assert rects[0]["fill"] == theme_manager.current_theme.fill_secondary

    def test_active_off_stops_band(self):
        sk, _root = _mounted_skeleton(active=True, paragraph=False)
        _set_progress(sk, 0.3)
        assert _gradients(_render(sk))
        sk.active = False
        assert _gradients(_render(sk)) == []

    def test_skeleton_part_scan(self):
        root = _MockRoot()
        part = SkeletonButton(active=True)
        part.parent = root
        part.on_mount()
        part.layout(BoxConstraints(0, 200, 0, 200))
        _set_progress(part, 0.4)
        ctx = _render(part)
        assert len(_gradients(ctx)) == 1


class TestSkeletonScanLoop:
    def test_loop_keeps_running_after_full_cycle(self):
        sk, root = _mounted_skeleton(active=True)
        ctrl = sk._scan_ctrl
        root.animation_manager.register.assert_called_once_with(ctrl)
        ctrl.on_animation_frame(AnimationFrame(0.0, _SCAN_DURATION + 0.1))
        assert ctrl.is_animation_active() is True  # repeat(0)：无限循环
        assert 0.0 <= sk._scan_progress() <= 1.0

    def test_frame_invalidates_only_repaint(self):
        sk, _root = _mounted_skeleton(active=True)
        sk.request_repaint = MagicMock()
        sk.request_layout = MagicMock()
        for _ in range(10):
            sk._scan_ctrl.on_animation_frame(AnimationFrame(0.0, 1 / 60))
        assert sk.request_repaint.called
        assert not sk.request_layout.called

    def test_unmount_unregisters(self):
        sk, root = _mounted_skeleton(active=True)
        ctrl = sk._scan_ctrl
        sk.on_unmount()
        assert sk._scan_attached is False
        root.animation_manager.unregister.assert_called_with(ctrl)
        assert ctrl.is_animation_active() is False


class TestSkeletonScanDegrade:
    def test_motion_off_is_static(self):
        root = _MockRoot()
        set_motion_tier("off")
        sk = Skeleton(active=True)
        sk.parent = root
        sk.on_mount()
        sk.layout(BoxConstraints(0, 300, 0, 300))
        assert sk._scan_attached is False
        root.animation_manager.register.assert_not_called()
        assert _gradients(_render(sk)) == []

    def test_no_animation_manager_is_static(self):
        sk = Skeleton(active=True)
        sk.on_mount()
        sk.layout(BoxConstraints(0, 300, 0, 300))
        assert sk._scan_attached is False
        assert _gradients(_render(sk)) == []

    def test_active_toggle_without_manager_keeps_working(self):
        sk = Skeleton()
        sk.active = True
        assert sk._scan_attached is False
        sk.active = False
        assert sk._scan_attached is False


class TestSkeletonScanPauseProtocol:
    def test_hidden_skeleton_pauses_and_resumes(self, headless_runner):
        sk = Skeleton(active=True)
        win = Window(title="t", width=300, height=300, child=sk)
        runner = headless_runner(win)
        runner.pump_frame()
        assert win.animation_manager.has_active_animations() is True
        assert sk._scan_ctrl.is_animation_active() is True

        sk.visible = False
        # 暂停项不计入活跃动画：隐藏期间帧循环保持空闲
        assert win.animation_manager.has_active_animations() is False
        assert win.animation_manager.get_active_count() == 0
        # 保留注册（不剪枝），但帧推进不改变扫光相位
        assert sk._scan_ctrl.is_animation_active() is True
        before = sk._scan_progress()
        win.animation_manager._process_frame(1 / 60)
        assert sk._scan_progress() == before

        sk.visible = True
        win.animation_manager._process_frame(1 / 60)
        assert sk._scan_progress() != before

    def test_layered_scan_frames_only_repaint_base_layer(self, headless_runner):
        sk = Skeleton(active=True)
        win, runner, renderer = make_layered_window(headless_runner, child=sk)
        runner.pump_frame()
        renderer.reset_recording()
        all_dirty_before = renderer.all_dirty_calls

        for _ in range(10):
            runner.pump_frame()
            win.animation_manager._process_frame(1 / 60)

        assert renderer.frames
        assert all(frame == [BASE_LAYER] for frame in renderer.frames)
        assert renderer.all_dirty_calls == all_dirty_before
