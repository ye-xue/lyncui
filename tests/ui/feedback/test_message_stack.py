"""Message v6 折叠堆叠 + 列表容器高度过渡（审计批次 3-B）。

antd v6 将 Message / Notification 重构为共享列表：Message 新增 stack 折叠形态
（仅当 ``stack=True``；v6 ``DEFAULT_STACK_CONFIG = false`` 默认不折叠），
列表容器高度在条目减少时过渡（``height calc(.3s*2) easeInOut .1s delay``）。

本仓实现约束（AGENTS §8.7 / ADR 0008）：

- 折叠 scale / clip / opacity 只写进条目绘制期 pose；
- 容器高度只在状态变化点一次性布局，绘制期按过渡高度裁剪揭示；
- 动画帧只 ``request_repaint()``，绝不 ``request_layout()``；
- 动效关闭（reduced / off）时条目同步落终值并保证仍能移除。
"""

import pytest

from lyncui.core.animation import AnimationFrame
from lyncui.core.events import EventType, MouseEvent, MouseInputEvent
from lyncui.theme import theme_manager
from lyncui.ui import Text, Window
from lyncui.ui.feedback.message import (
    MESSAGE_STACK_VISIBLE_COUNT,
    Message,
)
from lyncui.ui.motion import reset_motion_state, set_motion_tier
from tests.ui._layered import BASE_LAYER

_CONSTRAINTS = (800, 600)


def _frame(delta):
    return AnimationFrame(0.0, delta)


@pytest.fixture(autouse=True)
def _clean_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _make_window(headless_runner, *, stack=True, width=800, height=600):
    win = Window(width=width, height=height)
    runner = headless_runner(win)
    view = win.message.view
    view.stack = stack
    return win, runner, view


def _advance(win, runner, frames=30):
    for _ in range(frames):
        win.animation_manager._process_frame(1 / 60)
        runner.pump_frame()


def _open(win, count, **kwargs):
    for index in range(count):
        win.message.open(f"message-{index}", duration=0, **kwargs)


def _mouse(view, x, y, event_type=EventType.MOUSE_MOVE):
    event = MouseInputEvent(event_type, MouseEvent(x=x, y=y))
    event.current_target = view
    return event


class TestMessageStackPoses:
    def test_stack_is_opt_in_by_default(self):
        # antd v6 Message DEFAULT_STACK_CONFIG = false
        assert Message().stack is False

    def test_stack_default_off_keeps_vertical_flow(self, headless_runner):
        win, runner, view = _make_window(headless_runner, stack=False)
        _open(win, 3)
        _advance(win, runner)
        items = view.items
        ys = [item.motion.value.y for item in items]
        # 创建序越晚越靠近窗口边缘（TOP：y 更小）
        assert ys[0] > ys[1] > ys[2]
        for item in items:
            assert item.motion.value.scale == 1.0
            assert item.motion.value.clip == 0.0
            assert item.motion.value.opacity == 1.0

    def test_stack_fold_poses_follow_v6_message_shape(self, headless_runner):
        win, runner, view = _make_window(headless_runner)
        _open(win, 3)
        _advance(win, runner)
        items = view.items
        front = items[-1]
        first_fold = items[-2]
        second_fold = items[-3]
        peek = float(theme_manager.current_theme.spacing_xxs)

        # 首条完整可见
        assert front.motion.value.scale == 1.0
        assert front.motion.value.clip == 0.0
        assert front.motion.value.opacity == 1.0
        # 非首条为单层扁平占位：不缩放、裁掉一半；第二条只剩状态（opacity 0）
        assert first_fold.motion.value.scale == pytest.approx(1.0)
        assert first_fold.motion.value.clip == pytest.approx(0.5)
        assert first_fold.motion.value.opacity == 1.0
        assert second_fold.motion.value.scale == pytest.approx(1.0)
        assert second_fold.motion.value.opacity == 0.0
        assert second_fold.motion.value.y == pytest.approx(front.motion.value.y + 2 * peek)
        assert first_fold.motion.value.y == pytest.approx(front.motion.value.y + peek)

    def test_layers_beyond_visible_count_fold_away(self, headless_runner):
        win, runner, view = _make_window(headless_runner)
        _open(win, MESSAGE_STACK_VISIBLE_COUNT + 2)
        _advance(win, runner)
        items = view.items
        hidden = items[: len(items) - MESSAGE_STACK_VISIBLE_COUNT]
        assert len(hidden) == 2
        assert all(item.motion.value.opacity == 0.0 for item in hidden)

    def test_bottom_position_folds_toward_upper_side(self, headless_runner):
        win, runner, view = _make_window(headless_runner)
        view.position = "bottom"
        _open(win, 2)
        _advance(win, runner)
        front, folded = view.items[-1], view.items[-2]
        peek = float(theme_manager.current_theme.spacing_xxs)
        assert folded.motion.value.y == pytest.approx(front.motion.value.y - peek)

    def test_unfold_when_front_removed(self, headless_runner):
        win, runner, view = _make_window(headless_runner)
        _open(win, 3)
        _advance(win, runner)
        front = view.items[-1]
        win.message.destroy(front)
        _advance(win, runner)
        assert front not in view.items
        new_front = view.items[-1]
        assert new_front.motion.value.scale == 1.0
        assert new_front.motion.value.clip == 0.0
        assert new_front.motion.value.opacity == 1.0

    def test_folded_layers_are_not_interactive(self, headless_runner):
        win, runner, view = _make_window(headless_runner)
        _open(win, 3)
        _advance(win, runner)
        front = view.items[-1]
        folded = view.items[-2]
        peek = float(theme_manager.current_theme.spacing_xxs)
        x = front.msg_offset_x + front.msg_width / 2
        # 首条下边缘外 1px：折叠层露出的堆叠边缘，不属于首条
        strip_y = front.motion.value.y + front.msg_height + min(1.0, peek / 2)
        assert view.find_component_at(x, strip_y) is None
        # 首条本体仍可命中 / 悬停（命中到条目内子组件属于既有契约）
        front_y = front.motion.value.y + front.msg_height / 2
        assert view.find_component_at(x, front_y) is not None
        view._handle_mouse_move(_mouse(view, x, front_y))
        assert view.hovered_item is front
        assert view._stack_index(folded) > 0


class TestMessageStackHeightTransition:
    def test_increase_snaps_and_decrease_transitions(self, headless_runner):
        win, runner, view = _make_window(headless_runner)
        _open(win, 2)
        runner.pump_frame()
        expanded = view.height_displayed
        assert expanded == pytest.approx(view.height)

        # 关闭首条：一次性布局立即落到目标高度，绘制期高度开始过渡（延迟 + 2×slow）
        front = view.items[-1]
        win.message.destroy(front)
        runner.pump_frame()
        assert view.height == pytest.approx(view.get_preferred_size()[1])  # 布局已落终值
        target = view._height.target
        assert target < expanded
        assert view.height_displayed == pytest.approx(expanded)  # 绘制期仍为旧高度（延迟期）
        assert view._height.is_animating is True

        # 延迟 base 内不收缩，之后逐帧过渡到目标
        view._height.controller.on_animation_frame(_frame(0.2))
        assert view.height_displayed == pytest.approx(expanded)
        view._height.controller.on_animation_frame(_frame(0.3))
        assert target < view.height_displayed < expanded
        _advance(win, runner, 40)
        assert view.height_displayed == pytest.approx(view._height.target)

    def test_animation_frames_do_not_request_layout(self, headless_runner, monkeypatch):
        win, runner, view = _make_window(headless_runner)
        _open(win, 2)
        _advance(win, runner)
        front = view.items[-1]
        win.message.destroy(front)
        runner.pump_frame()  # 状态变化：条目级布局
        layouts = []
        repaints = []
        monkeypatch.setattr(view, "request_layout", lambda: layouts.append(1))
        monkeypatch.setattr(view, "request_repaint", lambda: repaints.append(1))
        # 只推进 10 帧（< 退场 0.3s）：期间没有完成移除等状态变化，不得触发布局
        for _ in range(10):
            win.animation_manager._process_frame(1 / 60)
            runner.pump_frame()
        assert repaints  # 高度过渡逐帧请求重绘
        assert layouts == []  # 动画帧不触发布局

    def test_no_content_snaps_height_without_frames(self, headless_runner):
        win, runner, view = _make_window(headless_runner)
        _open(win, 2)
        _advance(win, runner)
        win.message.destroy()
        _advance(win, runner, 40)
        assert view.items == []
        assert view.height_displayed == 0.0
        assert win.animation_manager.has_active_animations() is False


class TestMessageStackLayeredRendering:
    def test_stable_frames_only_repaint_message_layer(self, layered_window):
        win, runner, renderer = layered_window(child=Text("base"))
        runner.pump_frame()
        view = win.message.view
        view.stack = True
        _open(win, 3)
        runner.pump_frame()
        _advance(win, runner, 20)

        renderer.reset_recording()
        win.message.destroy(view.items[-1])
        runner.pump_frame()  # 状态变化帧：只重绘消息条目层
        marked_all_before = renderer.all_dirty_calls
        for _ in range(30):
            runner.pump_frame()
            win.animation_manager._process_frame(1 / 60)

        frames = [frame for frame in renderer.frames if frame]
        assert frames
        assert all(frame == [view] for frame in frames)
        assert renderer.frames[0] == [view]
        # 动画稳定帧不整窗标脏、不含 BASE_LAYER（条目减少只重排消息条目）
        assert renderer.all_dirty_calls == marked_all_before
        assert all(BASE_LAYER not in frame for frame in renderer.frames)


class TestMessageStackDegradation:
    @pytest.mark.parametrize("tier", ["reduced", "off"])
    def test_close_removes_item_when_motion_disabled(self, headless_runner, tier):
        set_motion_tier(tier)
        win, runner, view = _make_window(headless_runner)
        closed = []
        _open(win, 2)
        runner.pump_frame()
        front = view.items[-1]
        front.on_close = lambda: closed.append(True)
        win.message.destroy(front)
        assert front not in view.items  # 同步落终值，条目仍能移除
        assert closed == [True]
        runner.pump_frame()
        assert view.height_displayed == pytest.approx(view.get_preferred_size()[1])
        assert win.animation_manager.has_active_animations() is False

    def test_open_is_immediate_when_motion_off(self, headless_runner):
        set_motion_tier("off")
        win, runner, view = _make_window(headless_runner)
        _open(win, 2)
        runner.pump_frame()
        for item in view.items:
            assert item.motion.value == item.motion.target
        # 折叠目标的 scale/clip/opacity 直接落位
        assert view.items[-2].motion.value.scale == pytest.approx(1.0)
        assert view.items[-2].motion.value.clip == pytest.approx(0.5)

    def test_runtime_finish_all_completes_exit_cleanup(self, headless_runner):
        """运行中切到 reduced/off 的终值落位：退场 on_end 清理仍执行。"""
        win, runner, view = _make_window(headless_runner)
        closed = []
        _open(win, 2)
        _advance(win, runner)
        front = view.items[-1]
        front.on_close = lambda: closed.append(True)
        win.message.destroy(front)
        runner.pump_frame()
        assert front in view.items and front.closing
        assert win.animation_manager.has_active_animations() is True

        win.animation_manager.finish_all()  # 等价 set_motion_tier("reduced")
        runner.pump_frame()
        assert front not in view.items
        assert closed == [True]
        assert win.animation_manager.has_active_animations() is False
