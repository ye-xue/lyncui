"""Modal / ModalMask 动效升级（审计批次1 P0）：zoom+fade、token 时长、antd 曲线、降级。"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import AnimationFrame, Curves
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Modal, ModalMask, Text
from lyncui.ui.motion import reset_motion_state, set_motion_tier


class _MockRoot:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()
        self.timer_manager = MagicMock()
        self.focus_manager = MagicMock()
        self.wm = MagicMock()

    def __bool__(self):
        return True


@pytest.fixture(autouse=True)
def _clean_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _drive(ctrl, total: float, step: float = 1 / 60) -> None:
    elapsed = 0.0
    while elapsed < total and ctrl.is_animation_active():
        ctrl.on_animation_frame(AnimationFrame(timestamp=elapsed, delta_time=step))
        elapsed += step


class TestMaskTimeline:
    """antd Modal 遮罩与面板是两条时间线（es/style/motion/fade.js + modal/style/index.js）。"""

    def test_mask_progress_leads_panel(self):
        """遮罩用 motionDurationMid(0.2s)，面板用 motionDurationSlow(0.3s)。"""
        root = _MockRoot()
        dialog = Modal(title="t", content="c")
        dialog.parent = root
        dialog.show()
        dialog._anim_ctrl.on_animation_frame(AnimationFrame(timestamp=0.0, delta_time=0.0))
        assert dialog._mask_progress() == pytest.approx(0.0)
        # 遮罩进度始终不落后于面板进度（同比例换算 + 夹取）
        for _ in range(6):
            _drive(dialog._anim_ctrl, 0.02)
            panel = float(dialog._anim_tween.value)
            mask = dialog._mask_progress()
            assert 0.0 <= mask <= 1.0
            assert mask >= min(1.0, panel)
        # 面板走完 1/3 时长后遮罩应已到位
        _drive(dialog._anim_ctrl, 0.3)
        assert dialog._mask_progress() == pytest.approx(1.0)

    def test_mask_progress_never_exceeds_one(self):
        root = _MockRoot()
        dialog = Modal(title="t", content="c")
        dialog.parent = root
        dialog.show()
        _drive(dialog._anim_ctrl, dialog._anim_ctrl.duration + 0.01)
        assert dialog._mask_progress() <= 1.0

    def test_mask_progress_when_motion_off_follows_panel(self):
        """动效关闭时两者都落在终值，不因比例换算而卡在中间。"""
        set_motion_tier("off")
        root = _MockRoot()
        dialog = Modal(title="t", content="c")
        dialog.parent = root
        dialog.show()
        assert dialog._mask_progress() == pytest.approx(1.0)


class TestDurationAndCurves:
    def test_modal_uses_theme_duration_token(self):
        root = _MockRoot()
        dialog = Modal(title="t", content="c")
        dialog.parent = root
        dialog.show()
        assert dialog._anim_ctrl.duration == pytest.approx(theme_manager.current_theme.duration_slow)

    def test_enter_and_leave_curves(self):
        root = _MockRoot()
        dialog = Modal(title="t", content="c")
        dialog.parent = root
        dialog.show()
        assert dialog._anim_curved._curve is Curves.ease_out_circ
        _drive(dialog._anim_ctrl, dialog._anim_ctrl.duration + 0.01)
        dialog.hide()
        assert dialog._anim_curved._curve is Curves.ease_in_out_circ

    def test_duration_read_dynamically_on_start(self):
        """主题切换后新动画使用新时长（启动期读取，非构造器快照）。"""
        root = _MockRoot()
        dialog = Modal(title="t", content="c")
        dialog.parent = root
        theme = theme_manager.current_theme
        original = theme.duration_slow
        theme.duration_slow = 0.42
        try:
            dialog.show()
            assert dialog._anim_ctrl.duration == pytest.approx(0.42)
        finally:
            theme.duration_slow = original


class TestZoom:
    def test_zoom_scale_animates_from_antd_start(self):
        root = _MockRoot()
        dialog = Modal(title="t", content="c")
        dialog.parent = root
        assert dialog._anim_scale == 1.0  # 初始已完成态
        dialog.show()
        assert dialog._anim_scale == pytest.approx(0.2)
        dialog._anim_ctrl.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.2))
        assert 0.2 <= dialog._anim_scale < 1.0
        _drive(dialog._anim_ctrl, 0.2)
        assert dialog._anim_scale == pytest.approx(1.0)

    def test_zoom_applied_in_render(self):
        dialog = Modal(title="t", content="c", child=Text("body"))
        dialog.show()  # 无窗口：跳变终值
        dialog.width, dialog.height = 400, 300
        dialog.layout(BoxConstraints.loose(400, 300))
        dialog._anim_tween = SimpleNamespace(value=0.5)
        ctx = MagicMock()
        dialog.render(ctx)
        scale = 0.2 + (1.0 - 0.2) * 0.5
        ctx.scale.assert_called_once_with(scale, scale)
        assert ctx.save.called and ctx.restore.called

    def test_mask_component_has_no_zoom(self):
        mask = ModalMask(child=Text("x"))
        assert mask._anim_scale == 1.0

    def test_hit_test_inverse_transform_during_zoom(self):
        """入场缩放期间命中点逆变换回布局坐标（视觉与命中同源）。"""
        dialog = Modal(title="t", content="c", child=Text("body"))
        dialog.show()
        dialog.layout(BoxConstraints.loose(400, 300))
        container = dialog._modal_container
        assert container is not None
        # 面板左边缘内侧 2px 的布局坐标（未缩放时命中面板）
        layout_point = (container.offset_x + 2.0, container.offset_y + 2.0)
        assert dialog.find_component_at(*layout_point) is not dialog
        # 半程缩放 0.6：该布局点的视觉位置更靠近中心；逆变换后仍应命中面板
        dialog._anim_tween = SimpleNamespace(value=0.5)
        cx, cy = dialog._panel_center()
        scale = 0.6
        visual_point = (
            cx + (layout_point[0] - cx) * scale,
            cy + (layout_point[1] - cy) * scale,
        )
        hit = dialog.find_component_at(*visual_point)
        assert hit is not None and hit is not dialog


class TestMotionOff:
    def test_show_jumps_when_motion_off(self):
        set_motion_tier("off")
        settled = []
        root = _MockRoot()
        dialog = Modal(title="t", content="c", after_open_change=lambda value: settled.append(value))
        dialog.parent = root
        dialog.show()
        assert dialog._anim_tween.value == pytest.approx(1.0)
        assert dialog._anim_ctrl.is_animation_active() is False
        assert dialog.visible is True
        assert settled == [True]
        root.animation_manager.register.assert_not_called()

    def test_hide_jumps_when_motion_off(self):
        set_motion_tier("off")
        settled = []
        root = _MockRoot()
        dialog = Modal(title="t", content="c", after_open_change=lambda value: settled.append(value))
        dialog.parent = root
        dialog.show()
        dialog.hide()
        assert dialog._anim_tween.value == pytest.approx(0.0)
        assert dialog.visible is False
        assert settled == [True, False]

    def test_no_window_jumps_and_settles(self):
        settled = []
        mask = ModalMask(after_open_change=lambda value: settled.append(value))
        mask.show()
        assert mask._anim_tween.value == pytest.approx(1.0)
        mask.hide()
        assert mask._anim_tween.value == pytest.approx(0.0)
        assert settled == [True, False]
