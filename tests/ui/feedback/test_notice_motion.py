"""Message / Notification 共享动效基座（审计批次 3-B）。

覆盖 ``_notice_motion.py`` 的三块共享能力：

- ``NoticeMotion``：时长在启动期读 ``motion_duration("base")``（antd
  ``motionDurationMid``），可中断 ``move_to``，动效关闭 / 无窗口同步落终值并
  触发完成回调；
- ``stack_fold_pose``：v6 折叠堆叠的单条目 scale / clip / opacity 推导；
- ``NoticeListHeight``：v6 列表容器高度过渡（``2 × slow`` + ``base`` 延迟），
  只在条目减少时过渡、绘制期值驱动、动画帧绝不 request_layout。
"""

from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import AnimationFrame, Curves
from lyncui.theme import theme_manager
from lyncui.ui.feedback._notice_motion import (
    NOTICE_MOTION_OFFSET,
    STACK_VISIBLE_COUNT,
    NoticeListHeight,
    NoticeMotion,
    NoticePose,
    StackFoldPose,
    stack_fold_pose,
)
from lyncui.ui.motion import motion_duration, reset_motion_state, set_motion_tier


class _Root:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()

    def __bool__(self):
        return True


class _Owner:
    """最小 owner 桩：提供 request_repaint / request_layout / get_root_window。"""

    def __init__(self, root=None):
        self.parent = root
        self.repaints = 0
        self.layouts = 0

    def get_root_window(self):
        root = self.parent
        return root if root is not None and getattr(root, "_is_window", False) else None

    def request_repaint(self):
        self.repaints += 1

    def request_layout(self):
        self.layouts += 1


@pytest.fixture(autouse=True)
def _clean_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _frame(controller, total, step=1 / 60):
    elapsed = 0.0
    while elapsed < total and controller.is_animation_active():
        controller.on_animation_frame(AnimationFrame(elapsed, step))
        elapsed += step


class TestNoticeMotionTokens:
    def test_duration_read_at_start_from_base_token(self):
        root = _Root()
        owner = _Owner(root)
        motion = NoticeMotion(owner, NoticePose(0.0, 0.0))
        motion.move_to(NoticePose(0.0, 120.0))
        # antd Message/Notification 条目 transition 用 motionDurationMid(0.2s)
        assert motion.controller.duration == pytest.approx(motion_duration("base"))
        assert motion.controller.duration == pytest.approx(theme_manager.current_theme.duration_base)
        root.animation_manager.register.assert_called_once_with(motion.controller)
        assert motion.is_animating is True

    def test_duration_not_snapshotted_in_constructor(self):
        root = _Root()
        owner = _Owner(root)
        motion = NoticeMotion(owner, NoticePose(0.0, 0.0))
        theme = theme_manager.current_theme
        original = theme.duration_base
        theme.duration_base = 0.42
        try:
            motion.move_to(NoticePose(0.0, 100.0))
            assert motion.controller.duration == pytest.approx(0.42)
        finally:
            theme.duration_base = original

    def test_curve_is_antd_motion_ease_in_out(self):
        assert NoticeMotion.CURVE is Curves.ease_in_out_cubic
        assert NoticeMotion.DURATION_TOKEN == "base"
        assert NoticeMotion.DISTANCE == NOTICE_MOTION_OFFSET == 64.0

    def test_move_is_interruptible_from_current_pose(self):
        owner = _Owner(_Root())
        motion = NoticeMotion(owner, NoticePose(0.0, 0.0))
        motion.move_to(NoticePose(0.0, 100.0))
        _frame(motion.controller, 0.15)
        halfway = motion.value.y
        assert 0.0 < halfway < 100.0
        motion.move_to(NoticePose(0.0, -40.0))
        # 从当前值续播，不跳变回起点 / 目标
        assert motion.value.y == pytest.approx(halfway)
        _frame(motion.controller, 0.4)
        assert motion.value.y == pytest.approx(-40.0)

    def test_completion_callback_fires_on_natural_end(self):
        owner = _Owner(_Root())
        finished = []
        motion = NoticeMotion(owner, NoticePose(0.0, 0.0))
        motion.move_to(NoticePose(0.0, 100.0), on_complete=lambda: finished.append(True))
        _frame(motion.controller, 0.35)
        assert finished == [True]


class TestNoticeMotionDegradation:
    def test_no_root_window_snaps_and_completes(self):
        owner = _Owner(None)
        finished = []
        motion = NoticeMotion(owner, NoticePose(0.0, 0.0))
        motion.move_to(NoticePose(0.0, 100.0), on_complete=lambda: finished.append(True))
        assert motion.value == NoticePose(0.0, 100.0)
        assert finished == [True]
        assert motion.is_animating is False

    @pytest.mark.parametrize("tier", ["reduced", "off"])
    def test_motion_disabled_snaps_and_completes(self, tier):
        root = _Root()
        owner = _Owner(root)
        set_motion_tier(tier)
        finished = []
        motion = NoticeMotion(owner, NoticePose(0.0, 0.0))
        motion.move_to(NoticePose(0.0, 100.0, opacity=0.0), on_complete=lambda: finished.append(True))
        assert motion.value == NoticePose(0.0, 100.0, opacity=0.0)
        assert finished == [True]
        root.animation_manager.register.assert_not_called()

    def test_exit_animation_does_not_implement_pause_protocol(self):
        """退场依赖 on_end 清理：NoticeMotion 不得实现 is_animation_paused。"""
        assert not hasattr(NoticeMotion, "is_animation_paused")
        owner = _Owner(_Root())
        motion = NoticeMotion(owner, NoticePose(0.0, 0.0))
        assert not hasattr(motion, "is_animation_paused")

    def test_dispose_unregisters_and_clears_callback(self):
        root = _Root()
        owner = _Owner(root)
        finished = []
        motion = NoticeMotion(owner, NoticePose(0.0, 0.0))
        motion.move_to(NoticePose(0.0, 100.0), on_complete=lambda: finished.append(True))
        motion.dispose()
        assert motion.is_animating is False
        root.animation_manager.unregister.assert_called_once_with(motion.controller)
        assert finished == []


class TestStackFoldPose:
    def test_expanded_returns_visible_pose(self):
        assert stack_fold_pose(3, collapsed=False) == StackFoldPose()

    def test_front_layer_is_fully_visible(self):
        fold = stack_fold_pose(0, collapsed=True)
        assert fold == StackFoldPose(opacity=1.0, scale=1.0, clip=0.0)

    def test_notification_scale_step_matches_antd_v6(self):
        # antd v6：--notification-scale: calc(1 - min(index, 2) * 0.06)
        assert stack_fold_pose(1, collapsed=True).scale == pytest.approx(0.94)
        assert stack_fold_pose(2, collapsed=True).scale == pytest.approx(0.88)
        assert stack_fold_pose(9, collapsed=True).scale == pytest.approx(0.88)

    def test_non_front_layers_clip_half(self):
        for index in (1, 2, 3):
            assert stack_fold_pose(index, collapsed=True).clip == pytest.approx(0.5)

    def test_layers_beyond_visible_count_hidden(self):
        assert stack_fold_pose(STACK_VISIBLE_COUNT - 1, collapsed=True).opacity == 1.0
        assert stack_fold_pose(STACK_VISIBLE_COUNT, collapsed=True).opacity == 0.0
        assert stack_fold_pose(10, collapsed=True).opacity == 0.0

    def test_custom_message_scale_step(self):
        # Message 采用审计建议的近似 0.05 衰减
        assert stack_fold_pose(1, collapsed=True, scale_step=0.05).scale == pytest.approx(0.95)
        assert stack_fold_pose(2, collapsed=True, scale_step=0.05).scale == pytest.approx(0.90)

    def test_visible_count_override(self):
        pose = stack_fold_pose(1, collapsed=True, visible_count=2)
        assert pose.opacity == 1.0
        assert stack_fold_pose(2, collapsed=True, visible_count=2).opacity == 0.0


class TestNoticeListHeight:
    def test_initial_value_and_grow_snap(self):
        owner = _Owner(_Root())
        height = NoticeListHeight(owner, initial=10.0)
        assert height.value == 10.0
        assert height.sync(40.0) == 40.0
        assert height.value == 40.0
        assert height.is_animating is False  # v6 只在 -decrease 过渡

    def test_shrink_uses_v6_timing_and_curve(self):
        root = _Root()
        owner = _Owner(root)
        height = NoticeListHeight(owner, initial=100.0)
        height.sync(40.0)
        assert height.is_animating is True
        # v6: height calc(motionDurationSlow * 2) motionEaseInOut motionDurationMid
        delay = motion_duration("base")
        span = motion_duration("slow") * 2
        assert height.controller.duration == pytest.approx(delay + span)
        assert height._delay == pytest.approx(delay)
        assert height._span == pytest.approx(span)
        assert height.CURVE is Curves.ease_in_out_cubic
        root.animation_manager.register.assert_called_once_with(height.controller)

    def test_shrink_delay_then_ease(self):
        owner = _Owner(_Root())
        height = NoticeListHeight(owner, initial=100.0)
        height.sync(40.0)
        controller = height.controller
        controller.on_animation_frame(AnimationFrame(0.0, 0.2))  # 延迟期内
        assert height.value == pytest.approx(100.0)
        controller.on_animation_frame(AnimationFrame(0.2, 0.3))
        assert 40.0 < height.value < 100.0
        controller.on_animation_frame(AnimationFrame(0.5, 0.3))
        assert height.value == pytest.approx(40.0)
        assert height.is_animating is False

    def test_shrink_retarget_from_current_value(self):
        owner = _Owner(_Root())
        height = NoticeListHeight(owner, initial=100.0)
        height.sync(60.0)
        height.controller.on_animation_frame(AnimationFrame(0.0, 0.5))
        mid = height.value
        assert 60.0 < mid < 100.0
        height.sync(30.0)
        assert height.value == pytest.approx(mid)  # 中断续播
        _frame(height.controller, 1.0)
        assert height.value == pytest.approx(30.0)

    @pytest.mark.parametrize("tier", ["reduced", "off"])
    def test_motion_off_snaps(self, tier):
        root = _Root()
        owner = _Owner(root)
        set_motion_tier(tier)
        height = NoticeListHeight(owner, initial=100.0)
        assert height.sync(40.0) == 40.0
        assert height.is_animating is False
        root.animation_manager.register.assert_not_called()

    def test_no_window_snaps(self):
        owner = _Owner(None)
        height = NoticeListHeight(owner, initial=100.0)
        assert height.sync(40.0) == 40.0
        assert height.is_animating is False

    def test_frames_repaint_never_layout(self):
        owner = _Owner(_Root())
        height = NoticeListHeight(owner, initial=100.0)
        height.sync(10.0)
        owner.repaints = 0
        owner.layouts = 0
        _frame(height.controller, 1.0)
        assert owner.repaints > 0
        assert owner.layouts == 0

    def test_dispose_stops_and_unregisters(self):
        root = _Root()
        owner = _Owner(root)
        height = NoticeListHeight(owner, initial=100.0)
        height.sync(10.0)
        height.dispose()
        assert height.is_animating is False
        root.animation_manager.unregister.assert_called_once_with(height.controller)

    def test_snap_helper(self):
        owner = _Owner(_Root())
        height = NoticeListHeight(owner, initial=100.0)
        height.snap(12.0)
        assert height.value == 12.0
        assert height.target == 12.0
