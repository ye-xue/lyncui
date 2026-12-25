"""通用 appear / leave 基元：``ui/_presence.py`` 的 ``Presence``（审计批次 3）。

覆盖：
- 目标可见性 / 实际存在性分离（退场期间 ``is_present`` 仍为 True）；
- 可中断（退场途中 show 从当前 pose 续播，且丢弃退场完成回调）；
- 退场完成回调恰好一次（构造期 + 单次回调叠加）；
- 无窗口 / 动效关闭 / 零时长：同步落终值并立即回调（零动画帧）；
- 收尾回调幂等、``dispose`` 丢弃未完成回调、不实现暂停协议。

说明：本基元由 MenuPanel / ContextMenu 首用（见 tests/ui/navigation/
test_menu_panel_exit_motion.py），仅为灯下黑覆盖放在 navigation 目录。
"""

from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import AnimationFrame
from lyncui.ui import Text
from lyncui.ui._presence import Presence
from lyncui.ui.motion import reset_motion_state, set_motion_tier
from lyncui.ui.overlay._motion import VISIBLE_POSE, OverlayPose


class _MockRoot:
    """最小根窗口桩：只提供 animation_manager（Presence → OverlayMotion 需要）。"""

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


def _mounted(text: str = "x"):
    """把 owner 挂到 mock 根窗口下（可解析 animation_manager → 走动画路径）。"""
    owner = Text(text)
    owner.parent = _MockRoot()
    return owner


def _advance(presence: Presence, seconds: float = 1 / 60) -> None:
    """推进一帧（等价 AnimationManager 对 controller 的推进 + listener 通知）。"""
    presence.animation_controller.on_animation_frame(
        AnimationFrame(timestamp=0.0, delta_time=seconds)
    )


class TestPresenceState:
    def test_initial_hidden_state(self):
        presence = Presence(_mounted(), hidden=OverlayPose(opacity=0.0, scale=0.8))
        assert presence.present is False
        assert presence.is_present is False
        assert presence.is_leaving is False
        assert presence.is_animating is False
        assert presence.progress == pytest.approx(0.0)
        assert presence.pose.opacity == pytest.approx(0.0)
        assert presence.pose.scale == pytest.approx(0.8)

    def test_show_animates_and_settles(self):
        presence = Presence(_mounted(), hidden=OverlayPose(opacity=0.0, scale=0.8), duration="fast")
        assert presence.show() is True
        assert presence.present is True
        assert presence.is_present is True

        _advance(presence, 0.05)  # 0.1s 动画过半
        assert 0.0 < presence.progress < 1.0
        assert 0.0 < presence.pose.opacity < 1.0
        assert 0.8 < presence.pose.scale < 1.0

        _advance(presence, 0.1)  # 收尾帧
        assert presence.progress == pytest.approx(1.0)
        assert presence.pose == VISIBLE_POSE
        assert presence.is_animating is False

    def test_show_when_already_present_is_noop(self):
        presence = Presence(_mounted(), duration="fast")
        presence.show()
        _advance(presence, 0.2)
        assert presence.show() is False
        assert presence.progress == pytest.approx(1.0)


class TestPresenceHide:
    def _shown(self, **kwargs) -> Presence:
        presence = Presence(_mounted(), duration="fast", **kwargs)
        presence.show()
        _advance(presence, 0.2)
        assert presence.progress == pytest.approx(1.0)
        return presence

    def test_hide_animates_then_calls_exit_done_once(self):
        presence = self._shown()
        exited = []
        assert presence.hide(lambda: exited.append(1)) is True
        # 退场期间：目标已不可见，但实际仍存在（继续挂载 / 绘制收尾帧）
        assert presence.present is False
        assert presence.is_present is True
        assert presence.is_leaving is True
        assert exited == []

        _advance(presence, 0.04)
        assert 0.0 < presence.progress < 1.0
        assert exited == []

        _advance(presence, 0.1)
        assert presence.progress == pytest.approx(0.0)
        assert presence.is_present is False
        assert presence.is_leaving is False
        assert exited == [1]

    def test_hide_never_shown_calls_exit_done_synchronously(self):
        presence = Presence(_mounted(), duration="fast")
        exited = []
        assert presence.hide(lambda: exited.append(1)) is False
        assert exited == [1]
        assert presence.is_present is False

    def test_hide_idempotent_keeps_first_callback(self):
        presence = self._shown()
        first, second = [], []
        assert presence.hide(lambda: first.append(1)) is True
        assert presence.hide(lambda: second.append(2)) is True
        _advance(presence, 0.2)
        assert first == [1]
        assert second == []

    def test_constructor_exit_done_plus_per_hide_callback(self):
        seen = []
        presence = Presence(
            _mounted(), duration="fast", on_exit_done=lambda: seen.append("ctor")
        )
        presence.show()
        _advance(presence, 0.2)
        presence.hide(lambda: seen.append("hide"))
        _advance(presence, 0.2)
        assert seen == ["ctor", "hide"]

    def test_show_interrupts_leave_and_discards_exit_callback(self):
        presence = self._shown()
        exited = []
        presence.hide(lambda: exited.append(1))
        _advance(presence, 0.03)
        mid = presence.progress
        assert 0.0 < mid < 1.0

        # 退场途中重新显示：从中断进度续播，且不得执行移除回调
        assert presence.show() is True
        assert presence.is_leaving is False
        assert presence.present is True
        assert presence.progress == pytest.approx(mid, abs=0.05)

        _advance(presence, 0.2)
        assert presence.progress == pytest.approx(1.0)
        assert exited == []

    def test_snap_present_does_not_fire_callbacks(self):
        presence = Presence(_mounted(), duration="fast")
        exited = []
        presence.show()
        _advance(presence, 0.2)
        presence.hide(lambda: exited.append(1))
        presence.snap_present(False)
        assert presence.is_present is False
        assert presence.progress == pytest.approx(0.0)
        assert exited == []

    def test_dispose_discards_pending_exit_callback(self):
        presence = self._shown()
        exited = []
        presence.hide(lambda: exited.append(1))
        presence.dispose()
        # dispose 后即使再推进帧也不得触发清理回调
        presence.animation_controller.on_animation_frame(
            AnimationFrame(timestamp=0.0, delta_time=1.0)
        )
        assert exited == []
        assert presence.is_present is False
        # 幂等
        presence.dispose()


class TestPresenceFallback:
    def test_unmounted_owner_snaps_and_calls_back_synchronously(self):
        presence = Presence(Text("no-root"), duration="fast")
        settled = []
        assert presence.show() is False  # 无 animation_manager：直接落显示态
        assert presence.progress == pytest.approx(1.0)
        assert presence.hide(lambda: settled.append(1)) is False
        assert settled == [1]
        assert presence.progress == pytest.approx(0.0)

    def test_motion_off_snaps_synchronously(self):
        set_motion_tier("off")
        presence = Presence(_mounted(), duration="fast")
        assert presence.show() is False
        assert presence.progress == pytest.approx(1.0)
        assert presence.hide() is False
        assert presence.progress == pytest.approx(0.0)

    def test_zero_duration_snaps_synchronously(self):
        presence = Presence(_mounted(), duration=0.0)
        assert presence.show() is False
        assert presence.hide() is False
        assert presence.progress == pytest.approx(0.0)

    def test_reduced_tier_after_show_snaps_next_transition(self):
        presence = Presence(_mounted(), duration="fast")
        presence.show()
        _advance(presence, 0.2)
        set_motion_tier("reduced")
        assert presence.hide() is False  # reduced：同步落终值
        assert presence.progress == pytest.approx(0.0)


class TestPresenceContract:
    def test_does_not_implement_animation_pause_protocol(self):
        """退场动画依赖完成回调清理，禁止实现 is_animation_paused（GUIDE §5.1）。"""
        assert not hasattr(Presence, "is_animation_paused")

    def test_pose_custom_hidden_components(self):
        presence = Presence(
            _mounted(),
            hidden=OverlayPose(opacity=0.2, scale=0.9, dx=4.0, dy=-6.0, clip=0.5),
            duration="fast",
        )
        assert presence.pose.opacity == pytest.approx(0.2)
        assert presence.pose.scale == pytest.approx(0.9)
        assert presence.pose.dx == pytest.approx(4.0)
        assert presence.pose.dy == pytest.approx(-6.0)
        assert presence.pose.clip == pytest.approx(0.5)
