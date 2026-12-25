"""统一浮层 pose 基座：OverlayPose / OverlayMotion（审计批次 0）。"""

from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import AnimationFrame
from lyncui.ui import Text
from lyncui.ui.motion import reset_motion_state, set_motion_tier
from lyncui.ui.overlay._motion import VISIBLE_POSE, OverlayMotion, OverlayPose


class _MockRoot:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()

    def __bool__(self):
        return True


@pytest.fixture(autouse=True)
def _clean_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _progress_to(motion: OverlayMotion, seconds: float) -> None:
    """推进 OverlayMotion 的 controller（一次帧推进到位）。"""
    motion._ctrl.on_animation_frame(AnimationFrame(timestamp=0.0, delta_time=seconds))


class TestOverlayPose:
    def test_visible_pose_defaults(self):
        pose = VISIBLE_POSE
        assert (pose.opacity, pose.scale, pose.dx, pose.dy, pose.clip) == (1.0, 1.0, 0.0, 0.0, 1.0)

    def test_blend_endpoints(self):
        hidden = OverlayPose(opacity=0.0, scale=0.8, dy=8.0)
        shown = OverlayPose()
        assert hidden.blend(shown, 0.0) == hidden
        assert hidden.blend(shown, 1.0) == shown

    def test_blend_midpoint(self):
        hidden = OverlayPose(opacity=0.0, scale=0.8, dy=8.0)
        mid = hidden.blend(OverlayPose(), 0.5)
        assert mid.opacity == pytest.approx(0.5)
        assert mid.scale == pytest.approx(0.9)
        assert mid.dy == pytest.approx(4.0)

    def test_blend_clamps(self):
        hidden = OverlayPose(opacity=0.0)
        shown = OverlayPose()
        assert hidden.blend(shown, -1.0) == hidden
        assert hidden.blend(shown, 2.0) == shown


class TestOverlayMotion:
    def _make(self, **kwargs):
        owner = Text("x")
        owner.parent = _MockRoot()
        motif = OverlayMotion(owner, hidden=OverlayPose(opacity=0.0, scale=0.8, dy=8.0), **kwargs)
        return owner, motif

    def test_initial_hidden(self):
        _owner, motion = self._make()
        assert motion.is_open is False
        assert motion.visible is False
        assert motion.pose.opacity == 0.0

    def test_show_animates_and_settles(self):
        _owner, motion = self._make()
        settled = []
        motion._on_settled = lambda is_open: settled.append(is_open)
        started = motion.set_open(True)
        assert started is True
        assert motion.is_animating is True
        assert motion.visible is True  # 入场帧期间可见

        _progress_to(motion, 0.1)
        assert 0.0 < motion.pose.opacity < 1.0
        assert 0.8 < motion.pose.scale < 1.0

        _progress_to(motion, 0.2)
        assert motion.progress == pytest.approx(1.0)
        assert motion.pose == VISIBLE_POSE
        assert settled == [True]

    def test_hide_animates_and_settles(self):
        owner, motion = self._make()
        owner.parent.animation_manager.reset_mock()
        motion.snap(True)
        settled = []
        motion._on_settled = lambda is_open: settled.append(is_open)
        assert motion.set_open(False) is True
        assert motion.visible is True  # 退场帧仍可见（保证收尾帧渲染）
        _progress_to(motion, 0.2)
        assert motion.progress == pytest.approx(0.0)
        assert motion.visible is False
        assert settled == [False]

    def test_interruptible_reverse(self):
        _owner, motion = self._make()
        motion.set_open(True)
        _progress_to(motion, 0.1)
        mid = motion.progress
        assert 0.0 < mid < 1.0
        motion.set_open(False)
        _progress_to(motion, 0.01)
        # 从当前进度继续向下，不跳回 1
        assert motion.progress < mid
        assert motion.progress > 0.5

    def test_unmounted_owner_snaps_and_settles(self):
        owner = Text("x")  # 无根窗口
        settled = []
        motion = OverlayMotion(
            owner,
            hidden=OverlayPose(opacity=0.0, scale=0.8),
            on_settled=lambda is_open: settled.append(is_open),
        )
        assert motion.set_open(True) is False
        assert motion.progress == 1.0
        assert motion.is_animating is False
        assert settled == [True]

    def test_motion_off_snaps_and_settles(self):
        set_motion_tier("off")
        _owner, motion = self._make()
        settled = []
        motion._on_settled = lambda is_open: settled.append(is_open)
        assert motion.set_open(True) is False
        assert motion.progress == 1.0
        assert settled == [True]

    def test_snap(self):
        _owner, motion = self._make()
        motion.snap(True)
        assert motion.progress == 1.0
        assert motion.pose == VISIBLE_POSE
        assert motion.is_animating is False

    def test_dispose_unregisters(self):
        owner, motion = self._make()
        motion.set_open(True)
        motion.dispose()
        assert motion.is_animating is False
        owner.parent.animation_manager.unregister.assert_called_with(motion._ctrl)
