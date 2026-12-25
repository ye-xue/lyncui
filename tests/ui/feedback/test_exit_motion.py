"""Alert / Fullscreen 显隐离场（fade；审计 §2.3 / §5 批次3）。

覆盖：
- Alert 关闭 fade：绘制期 opacity，退场完成后 visible=False（完成清理走 on_settled）；
- Fullscreen 显隐 fade：入场淡入、退场淡出后再退出全屏 / visible=False（完成清理走
  on_settled，退场动画不实现 is_animation_paused）；
- 降级：无 animation_manager / 动效关闭（reduced / off）同步跳终值；
- 动画帧只 request_repaint，不再 global 重排；分层渲染退场帧只含浮层条目层。
"""

from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import AnimationFrame
from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.ui import Alert, BoxConstraints, Fullscreen, Text
from lyncui.ui.motion import reset_motion_state, set_motion_tier
from tests.ui._layered import BASE_LAYER, make_layered_window


class _MockRoot:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()
        self.hwnd = None
        self.parent = None
        self.offset_x = 0.0
        self.offset_y = 0.0
        self.enter_count = 0
        self.exit_count = 0

    def __bool__(self):
        return True

    def enter_fullscreen(self):
        self.enter_count += 1

    def exit_fullscreen(self):
        self.exit_count += 1


class _PreventedEvent:
    is_handled = True


@pytest.fixture(autouse=True)
def _reset_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _render(component) -> HeadlessGraphicsContext:
    ctx = HeadlessGraphicsContext()
    component.render(ctx)
    return ctx


def _method_calls(ctx: HeadlessGraphicsContext, method: str):
    return [c for c in ctx.calls if c["method"] == method]


# ==================== Alert ====================


def _mounted_alert(**kwargs) -> tuple:
    root = _MockRoot()
    alert = Alert(title="提示", closable=True, **kwargs)
    alert.parent = root
    alert.layout(BoxConstraints(0, 300, 0, 200))
    return alert, root


class TestAlertExitMotion:
    def test_close_fades_then_hides(self):
        alert, root = _mounted_alert()
        # 完全可见时保持既有绘制路径（不额外包 save/set_opacity）
        assert _method_calls(_render(alert), "set_opacity") == []

        alert._handle_close()
        motion = alert._close_motion
        assert motion.is_animating is True
        assert alert.visible is True
        root.animation_manager.register.assert_called_once_with(motion._ctrl)

        motion._ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        ctx = _render(alert)
        opacities = [c["opacity"] for c in _method_calls(ctx, "set_opacity")]
        assert len(opacities) == 1
        assert 0.0 < opacities[0] < 1.0
        assert len(_method_calls(ctx, "save")) == len(_method_calls(ctx, "restore"))

        motion._ctrl.on_animation_frame(AnimationFrame(0.1, 0.2))
        assert motion._ctrl.is_animation_active() is False
        assert alert.visible is False
        assert motion.progress == pytest.approx(0.0)

    def test_animation_frames_do_not_request_layout(self):
        alert, _root = _mounted_alert()
        alert.request_layout = MagicMock()
        alert._handle_close()
        motion = alert._close_motion
        motion._ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        assert not alert.request_layout.called
        motion._ctrl.on_animation_frame(AnimationFrame(0.1, 0.2))
        assert alert.visible is False
        assert alert.request_layout.call_count == 1

    def test_prevent_default_blocks_close(self):
        alert, root = _mounted_alert()
        alert._handle_close(_PreventedEvent())
        assert alert.visible is True
        assert alert._close_motion.is_animating is False
        root.animation_manager.register.assert_not_called()

    def test_unmount_disposes_motion(self):
        alert, root = _mounted_alert()
        alert._handle_close()
        ctrl = alert._close_motion._ctrl
        alert.on_unmount()
        assert ctrl.is_animation_active() is False
        root.animation_manager.unregister.assert_called_with(ctrl)

    def test_no_paused_protocol(self):
        alert, _root = _mounted_alert()
        alert._handle_close()
        assert alert._close_motion._ctrl.is_animation_paused() is False


class TestAlertExitDegrade:
    def test_no_animation_manager_hides_immediately(self):
        alert = Alert(title="提示", closable=True)
        alert.layout(BoxConstraints(0, 300, 0, 200))
        alert._handle_close()
        assert alert.visible is False
        assert alert._close_motion.is_animating is False

    def test_motion_off_hides_immediately(self):
        alert, root = _mounted_alert()
        set_motion_tier("off")
        alert._handle_close()
        assert alert.visible is False
        root.animation_manager.register.assert_not_called()


# ==================== Fullscreen ====================


def _mounted_fullscreen(**kwargs) -> tuple:
    root = _MockRoot()
    fs = Fullscreen(child=Text(text="全屏内容"), **kwargs)
    fs.parent = root
    fs.layout(BoxConstraints(0, 800, 0, 600))
    return fs, root


class TestFullscreenMotion:
    def test_enter_fades_in(self):
        fs, root = _mounted_fullscreen()
        fs.enter()
        assert fs.active is True
        motion = fs._screen_motion
        assert motion.is_animating is True
        root.animation_manager.register.assert_called_once_with(motion._ctrl)
        assert root.enter_count == 1

        motion._ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        ctx = _render(fs)
        opacities = [c["opacity"] for c in _method_calls(ctx, "set_opacity")]
        assert len(opacities) == 1
        assert 0.0 < opacities[0] < 1.0

        motion._ctrl.on_animation_frame(AnimationFrame(0.1, 0.2))
        assert fs.active is True
        assert motion.pose.opacity == pytest.approx(1.0)

    def test_exit_fades_out_then_hides_entry(self):
        fs, root = _mounted_fullscreen(active=True)
        # 构造期 active=True 时未挂载（无 root），入场为降级落位；退场仍走动画
        assert fs._screen_motion.pose.opacity == pytest.approx(1.0)
        fs.layout(BoxConstraints(0, 800, 0, 600))

        fs.exit()
        motion = fs._screen_motion
        assert motion.is_animating is True
        # 服务语义不变：active / 退出窗口全屏 / on_exit 即时生效
        assert fs.active is False
        assert root.exit_count == 1
        # 退场 fade 期间 visible 代理仍为 True（渲染收尾帧、避免布局塌缩）
        assert fs.visible is True
        fs.layout(BoxConstraints(0, 800, 0, 600))
        assert fs.width == 800 and fs.height == 600

        motion._ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        ctx = _render(fs)
        assert len(_method_calls(ctx, "set_opacity")) == 1

        motion._ctrl.on_animation_frame(AnimationFrame(0.1, 0.2))
        assert fs.visible is False
        fs.layout(BoxConstraints(0, 800, 0, 600))
        assert fs.width == 0 and fs.height == 0

    def test_exit_is_idempotent(self):
        fs, root = _mounted_fullscreen(active=True)
        fs.exit()
        fs.exit()  # 退场中重复调用不重复触发（on_exit 只触发一次）
        assert root.exit_count == 1
        fs._screen_motion._ctrl.on_animation_frame(AnimationFrame(0.0, 0.3))
        assert fs.active is False
        assert root.exit_count == 1

    def test_reenter_during_exit_reverses(self):
        fs, root = _mounted_fullscreen(active=True)
        fs.exit()
        assert root.exit_count == 1
        fs._screen_motion._ctrl.on_animation_frame(AnimationFrame(0.0, 0.05))
        fs.enter()  # 退场中反向：从当前进度续播
        assert fs.active is True
        fs._screen_motion._ctrl.on_animation_frame(AnimationFrame(0.05, 0.3))
        assert fs.active is True
        assert root.exit_count == 1
        assert fs._screen_motion.pose.opacity == pytest.approx(1.0)

    def test_animation_frames_do_not_request_layout(self):
        fs, _root = _mounted_fullscreen()
        fs.enter()
        fs.request_layout = MagicMock()
        fs._screen_motion._ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        assert not fs.request_layout.called

    def test_unmount_disposes_motion(self):
        fs, root = _mounted_fullscreen(active=True)
        fs.exit()
        ctrl = fs._screen_motion._ctrl
        fs.on_unmount()
        assert ctrl.is_animation_active() is False
        root.animation_manager.unregister.assert_called_with(ctrl)

    def test_no_paused_protocol(self):
        fs, _root = _mounted_fullscreen(active=True)
        fs.exit()
        assert fs._screen_motion._ctrl.is_animation_paused() is False


class TestFullscreenDegrade:
    def test_no_manager_sync_enter_and_exit(self):
        fs, root = _mounted_fullscreen()
        root.animation_manager = None  # 无 animation_manager：显隐同步落终值
        fs.enter()
        assert fs.active is True
        assert fs._screen_motion.is_animating is False
        fs.exit()
        assert fs.active is False
        assert root.exit_count == 1

    def test_motion_off_skips_fade(self):
        fs, root = _mounted_fullscreen()
        set_motion_tier("off")
        fs.enter()
        assert fs.active is True
        assert fs._screen_motion.is_animating is False
        root.animation_manager.register.assert_not_called()
        fs.exit()
        assert fs.active is False
        assert root.exit_count == 1

    def test_callbacks_order_preserved(self):
        calls = []
        fs = Fullscreen(
            on_enter=lambda: calls.append("enter"),
            on_exit=lambda: calls.append("exit"),
        )
        fs.enter()
        fs.exit()
        assert calls == ["enter", "exit"]


class TestFullscreenLayered:
    def test_fade_frames_only_repaint_entry_layer(self, headless_runner):
        win, runner, renderer = make_layered_window(headless_runner, child=Text(text="base"))
        fs = Fullscreen(child=Text(text="全屏"))
        win.add_child(fs)
        fs.show()  # 惰性 adopt 到 fullscreen 层 → 独立视觉组
        runner.pump_frame()
        renderer.reset_recording()
        all_dirty_before = renderer.all_dirty_calls

        for _ in range(10):
            win.animation_manager._process_frame(1 / 60)
            runner.pump_frame()

        assert runner.pump_frame() is not None
        assert renderer.frames
        assert all(BASE_LAYER not in frame for frame in renderer.frames)
        assert renderer.all_dirty_calls == all_dirty_before

        # 退场动画同样只重绘条目层（首帧允许结构变化，之后稳定帧不整窗重排）
        fs.exit()
        runner.pump_frame()
        renderer.reset_recording()
        all_dirty_before = renderer.all_dirty_calls
        for _ in range(8):
            win.animation_manager._process_frame(1 / 60)
            runner.pump_frame()
        assert renderer.frames
        assert all(BASE_LAYER not in frame for frame in renderer.frames)
        assert renderer.all_dirty_calls == all_dirty_before
