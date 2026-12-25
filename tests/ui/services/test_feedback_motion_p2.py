"""Message / Notification 服务在动效关闭（reduced / off）下的清理语义（批次 3-B）。

任务红线：动效关闭时条目仍必须能移除；依赖完成回调的清理必须走
``on_end`` / ``complete_immediately`` 路径。服务层验证：

- ``reduced`` / ``off`` 下打开即终值（不注册动画帧）；
- ``destroy`` 立即移除条目并触发一次 ``on_close``；
- 队列 / 上限（Message max_count）与折叠堆叠语义不被破坏；
- 视图层 stack 折叠目标直接落位（无动画）。
"""

import pytest

from lyncui.ui import Window
from lyncui.ui.motion import reset_motion_state, set_motion_tier


@pytest.fixture(autouse=True)
def _clean_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _make_window(headless_runner, width=400, height=300):
    win = Window(width=width, height=height)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


@pytest.mark.parametrize("tier", ["reduced", "off"])
class TestMessageServiceMotionDisabled:
    def test_destroy_removes_item_and_calls_on_close(self, headless_runner, tier):
        set_motion_tier(tier)
        win, runner = _make_window(headless_runner)
        closed = []
        win.message.open("内容", duration=0, on_close=lambda: closed.append(True))
        runner.pump_frame()
        view = win.message.view
        assert len(view.items) == 1

        win.message.destroy()
        assert view.items == []
        assert closed == [True]
        assert win.animation_manager.has_active_animations() is False

    def test_open_is_final_without_animation_frames(self, headless_runner, tier):
        set_motion_tier(tier)
        win, runner = _make_window(headless_runner)
        win.message.open("第一条", duration=0)
        win.message.open("第二条", duration=0)
        runner.pump_frame()
        view = win.message.view
        for item in view.items:
            assert item.motion is not None
            assert item.motion.value == item.motion.target  # 直接终值
        assert win.animation_manager.has_active_animations() is False

    def test_max_count_eviction_still_cleans_up(self, headless_runner, tier):
        set_motion_tier(tier)
        win, runner = _make_window(headless_runner)
        win.message.max_count = 1
        closed = []
        win.message.open("旧", duration=0, on_close=lambda: closed.append(True))
        runner.pump_frame()
        win.message.open("新", duration=0)
        runner.pump_frame()
        assert len(win.message.active_messages) == 1
        assert win.message.active_messages[0].content == "新"
        assert closed == [True]


@pytest.mark.parametrize("tier", ["reduced", "off"])
class TestNotificationServiceMotionDisabled:
    def test_destroy_removes_item_and_calls_on_close(self, headless_runner, tier):
        set_motion_tier(tier)
        win, runner = _make_window(headless_runner)
        closed = []
        item = win.notification.info("标题", duration=0, on_close=lambda: closed.append(True))
        runner.pump_frame()
        view = win.notification.view
        assert view.items == [item]

        win.notification.destroy(item)
        runner.pump_frame()
        assert view.items == []
        assert closed == [True]
        assert win.animation_manager.has_active_animations() is False

    def test_stack_fold_targets_snap_under_disabled_motion(self, headless_runner, tier):
        set_motion_tier(tier)
        win, runner = _make_window(headless_runner)
        for index in range(4):
            win.notification.info(str(index), duration=0)
        runner.pump_frame()
        view = win.notification.view
        for item in view.items:
            assert item.motion.value == item.motion.target
        # 最新一条完整可见，其余按 antd v6 折叠（scale 0.06/层 / 非首条 clip 一半）
        newest = view.items[-1].motion.value
        assert newest.scale == 1.0
        assert newest.clip == 0.0
        assert view.items[-2].motion.value.scale == pytest.approx(0.94)
        assert view.items[-2].motion.value.clip == pytest.approx(0.5)
        assert win.animation_manager.has_active_animations() is False


class TestMessageServiceStackMode:
    def test_stack_view_configuration_preserves_queue_semantics(self, headless_runner):
        win, runner = _make_window(headless_runner)
        view = win.message.view
        view.stack = True
        for index in range(3):
            win.message.open(f"m{index}", duration=0)
        runner.pump_frame()
        for _ in range(20):
            win.animation_manager._process_frame(1 / 60)
            runner.pump_frame()
        # 队列 / 上限语义未变：三条都在 active_messages，视图条目都在
        assert len(win.message.active_messages) == 3
        assert len(view.items) == 3
        # 首条完整、非首条单层扁平占位（不缩放）
        assert view.items[-1].motion.value.scale == 1.0
        assert view.items[-2].motion.value.scale == pytest.approx(1.0)
        assert view.items[-2].motion.value.clip == pytest.approx(0.5)

        win.message.destroy()
        for _ in range(40):
            win.animation_manager._process_frame(1 / 60)
            runner.pump_frame()
        assert view.items == []
        assert win.message.active_messages == []
