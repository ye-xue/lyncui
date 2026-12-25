"""Notification v6 对齐（审计批次 3-B）：卡片尺寸起点位移 + 列表高度过渡 + 降级。

- 起点位移按卡片宽/高（左右边缘按宽度、上下按高度），不再是固定 64px
  （v6 共享列表 ``notificationMotionOffset = 64`` 只保留给 Message）；
- 列表容器高度在条目减少时过渡（``2 × slow`` + ``base`` 延迟），增加立即落值；
- stack 折叠复用 ``_notice_motion.stack_fold_pose``（antd v6：scale 0.06/层、
  非首条 clip 一半、超出可见层 opacity 0）；
- 动画帧只 request_repaint，分层渲染稳定帧只含通知条目层；
- reduced / off 时退场同步落终值且条目仍能移除。
"""

import pytest

from lyncui.core.animation import AnimationFrame
from lyncui.core.events import EventType, MouseEvent, MouseInputEvent
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Notification, NotificationItem, Text, Window
from lyncui.ui._metrics import notification_metrics
from lyncui.ui.enums import NotificationPosition
from lyncui.ui.feedback._notice_motion import NOTICE_MOTION_OFFSET
from lyncui.ui.motion import reset_motion_state, set_motion_tier
from tests.ui._layered import BASE_LAYER

_CONSTRAINTS = BoxConstraints(0, 800, 0, 600)


@pytest.fixture(autouse=True)
def _clean_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _make_view(headless_runner, **kwargs):
    win = Window(width=800, height=600)
    runner = headless_runner(win)
    view = Notification(**kwargs)
    win.show_overlay(view, layer="notification")
    view.layout(_CONSTRAINTS)
    return win, runner, view


def _step(view, seconds):
    for item in view.items:
        if item.motion is not None:
            item.motion.controller.on_animation_frame(AnimationFrame(seconds, seconds))
    view.layout(_CONSTRAINTS)


def _mouse(view, x, y):
    event = MouseInputEvent(EventType.MOUSE_MOVE, MouseEvent(x=x, y=y))
    event.current_target = view
    return event


class TestNotificationSlideOffset:
    @pytest.mark.parametrize(
        "placement",
        [
            NotificationPosition.TOP_LEFT,
            NotificationPosition.BOTTOM_LEFT,
            NotificationPosition.TOP_RIGHT,
            NotificationPosition.BOTTOM_RIGHT,
        ],
    )
    def test_horizontal_edges_slide_by_motion_offset(self, headless_runner, placement):
        """antd v6：入场位移固定 ``notificationMotionOffset = 64``，与卡片宽无关。"""
        win, _runner, view = _make_view(headless_runner, placement=placement)
        item = NotificationItem("标题", "描述")
        view.add_item(item)
        view.layout(_CONSTRAINTS)
        target = item.motion.target
        assert view.width == notification_metrics()["width"]
        sign = -1 if view._left else 1
        assert item.motion.value.x == pytest.approx(target.x + sign * NOTICE_MOTION_OFFSET)

    @pytest.mark.parametrize("placement", [NotificationPosition.TOP, NotificationPosition.BOTTOM])
    def test_vertical_edges_slide_by_motion_offset(self, headless_runner, placement):
        win, _runner, view = _make_view(headless_runner, placement=placement)
        item = NotificationItem("标题", "带描述的通知卡片高度明显大于固定 64")
        view.add_item(item)
        view.layout(_CONSTRAINTS)
        target = item.motion.target
        assert view._get_item_height(item) > 0
        sign = -1 if view._top else 1
        assert item.motion.value.y == pytest.approx(target.y + sign * NOTICE_MOTION_OFFSET)

    def test_slide_offset_uses_both_axes_for_direction(self):
        top_right = Notification(placement="top-right")
        assert top_right._slide_offset(384.0, 90.0) == (64.0, 0.0)
        top_left = Notification(placement="top-left")
        assert top_left._slide_offset(384.0, 90.0) == (-64.0, 0.0)
        top = Notification(placement="top")
        assert top._slide_offset(384.0, 90.0) == (0.0, -64.0)
        bottom = Notification(placement="bottom")
        assert bottom._slide_offset(384.0, 90.0) == (0.0, 64.0)


class TestNotificationFoldReuse:
    def test_stack_fold_poses_match_antd_notification(self, headless_runner):
        _win, _runner, view = _make_view(headless_runner)
        for index in range(4):
            view.add_item(NotificationItem(str(index), "Tall" if index % 2 else ""))
        view.layout(_CONSTRAINTS)
        targets = [item.motion.target for item in view.items]
        # Notification._active_items 以「新 → 旧」排列；view.items 是创建序（旧 → 新）。
        newest = targets[-1]
        assert newest.scale == pytest.approx(1.0)
        assert newest.clip == 0.0
        assert targets[-2].scale == pytest.approx(0.94)
        assert targets[-2].clip == pytest.approx(0.5)
        assert targets[-3].scale == pytest.approx(0.88)
        assert targets[-3].clip == pytest.approx(0.5)
        # antd v6 默认折叠可见 3 层，其余 opacity 0（仍保留状态）
        assert targets[0].opacity == 0.0
        assert len(view._layouts) == 4  # layout 已生成绘制/命中几何快照

    def test_expanded_stack_restores_full_pose(self, headless_runner):
        _win, _runner, view = _make_view(headless_runner)
        for index in range(4):
            view.add_item(NotificationItem(str(index)))
        view.layout(_CONSTRAINTS)
        view._set_hovered(True)
        view.layout(_CONSTRAINTS)
        for item in view.items:
            assert item.motion.target.scale == 1.0
            assert item.motion.target.clip == 0.0
            assert item.motion.target.opacity == 1.0


class TestNotificationHeightTransition:
    def test_decrease_transitions_height_with_v6_timing(self, headless_runner):
        _win, _runner, view = _make_view(headless_runner)
        for index in range(4):
            view.add_item(NotificationItem(str(index)))
        view.layout(_CONSTRAINTS)
        _step(view, 0.3)
        view._set_hovered(True)
        view.layout(_CONSTRAINTS)
        _step(view, 0.3)
        expanded = view._group_height
        view._set_hovered(False)
        view.layout(_CONSTRAINTS)
        target = view._height.target
        assert target < expanded
        assert view._height.is_animating
        # v6：2×slow 时长 + base 延迟
        assert view._height._span == pytest.approx(theme_manager.current_theme.duration_slow * 2)
        assert view._height._delay == pytest.approx(theme_manager.current_theme.duration_base)
        controller = view._height.controller
        controller.on_animation_frame(AnimationFrame(0.0, 0.2))
        assert view._height.value == pytest.approx(expanded)
        controller.on_animation_frame(AnimationFrame(0.2, 0.3))
        assert target < view._height.value < expanded
        controller.on_animation_frame(AnimationFrame(0.5, 0.3))
        assert view._height.value == pytest.approx(target)

    def test_layer_frames_only_notification_layer(self, layered_window):
        win, runner, renderer = layered_window(child=Text("base"))
        runner.pump_frame()
        for index in range(4):
            win.notification.info(f"n{index}", duration=0)
        runner.pump_frame()
        for _ in range(25):
            runner.pump_frame()
            win.animation_manager._process_frame(1 / 60)
        view = win.notification.view
        view._set_hovered(True)
        runner.pump_frame()
        for _ in range(20):
            runner.pump_frame()
            win.animation_manager._process_frame(1 / 60)

        renderer.reset_recording()
        all_dirty_before = renderer.all_dirty_calls
        view._set_hovered(False)
        runner.pump_frame()  # 状态变化帧：条目级布局
        for _ in range(20):
            runner.pump_frame()
            win.animation_manager._process_frame(1 / 60)

        frames = [frame for frame in renderer.frames if frame]
        assert frames
        assert all(frame == [view] for frame in frames)
        assert renderer.frames[0] == [view]
        assert renderer.all_dirty_calls == all_dirty_before
        assert all(BASE_LAYER not in frame for frame in renderer.frames)


class TestNotificationDegradation:
    @pytest.mark.parametrize("tier", ["reduced", "off"])
    def test_close_removes_item_when_motion_disabled(self, headless_runner, tier):
        set_motion_tier(tier)
        _win, _runner, view = _make_view(headless_runner)
        closed = []
        item = NotificationItem("标题", on_close=lambda: closed.append(True))
        view.add_item(item)
        view.layout(_CONSTRAINTS)
        view.close_item(item)
        assert item not in view.items  # 同步落终值（依赖 on_end 的清理仍执行）
        assert closed == [True]
        assert view._height.is_animating is False

    def test_open_is_immediate_when_motion_off(self, headless_runner):
        set_motion_tier("off")
        win, runner, _view = _make_view(headless_runner)
        win.notification.info("标题", duration=0)
        runner.pump_frame()
        view = win.notification.view
        for item in view.items:
            assert item.motion.value == item.motion.target
        assert view._height.is_animating is False

    def test_runtime_finish_all_completes_exit_cleanup(self, headless_runner):
        """运行中切到 reduced/off 的终值落位：退场 on_end 清理仍执行。"""
        win, _runner, view = _make_view(headless_runner)
        closed = []
        item = NotificationItem("标题", on_close=lambda: closed.append(True))
        view.add_item(item)
        view.layout(_CONSTRAINTS)
        view.close_item(item)
        assert item in view.items and item.closing
        assert win.animation_manager.has_active_animations() is True

        win.animation_manager.finish_all()  # 等价 set_motion_tier("reduced")
        assert item not in view.items
        assert closed == [True]
        assert win.animation_manager.has_active_animations() is False
