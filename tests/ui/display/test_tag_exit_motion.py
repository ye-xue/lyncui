"""Tag 关闭离场（fade + clip；审计 §2.1 / §5 批次3）。

覆盖：
- 关闭时绘制期 fade + 纵向 clip（不逐帧 layout），退场完成后才 visible=False；
- 完成清理走 ``on_settled``（无动画环境 / 动效关闭同步落终值）；
- 退场动画不实现 ``is_animation_paused``；动画帧只 request_repaint；
- 用户重新显示时离场进度复位；on_unmount 注销 controller。
"""

from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import AnimationFrame
from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.ui import BoxConstraints, Tag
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

    def __bool__(self):
        return True


class _PreventedEvent:
    is_handled = True


@pytest.fixture(autouse=True)
def _reset_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _mounted_tag(**kwargs) -> tuple:
    root = _MockRoot()
    tag = Tag(text="标签", closable=True, **kwargs)
    tag.parent = root
    tag.layout(BoxConstraints(0, 200, 0, 100))
    return tag, root


def _render(tag: Tag) -> HeadlessGraphicsContext:
    ctx = HeadlessGraphicsContext()
    tag.render(ctx)
    return ctx


def _method_calls(ctx: HeadlessGraphicsContext, method: str):
    return [c for c in ctx.calls if c["method"] == method]


class TestTagExitMotion:
    def test_close_fades_and_clips_during_exit(self):
        tag, root = _mounted_tag()
        # 首帧正常渲染：完全可见路径不额外包 save / set_opacity（不改变既有绘制调用）
        assert _method_calls(_render(tag), "set_opacity") == []

        tag._handle_close()
        motion = tag._exit_motion
        assert motion.is_animating is True
        assert tag.visible is True  # 退场期间仍可见（visible 代理语义）
        root.animation_manager.register.assert_called_once_with(motion._ctrl)

        motion._ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        pose = motion.pose
        assert 0.0 < pose.opacity < 1.0
        assert 0.0 < pose.clip < 1.0

        ctx = _render(tag)
        opacities = [c["opacity"] for c in _method_calls(ctx, "set_opacity")]
        assert opacities == [pytest.approx(pose.opacity)]
        clips = _method_calls(ctx, "clip_rect")
        assert len(clips) == 1
        assert clips[0]["h"] == pytest.approx(tag.height * pose.clip)
        # save / restore 与 save_clip / restore_clip 成对
        assert len(_method_calls(ctx, "save")) == len(_method_calls(ctx, "restore"))
        assert len(_method_calls(ctx, "save_clip")) == len(
            _method_calls(ctx, "restore_clip")
        )

    def test_exit_settles_then_hides(self):
        tag, _root = _mounted_tag()
        tag._handle_close()
        ctrl = tag._exit_motion._ctrl
        ctrl.on_animation_frame(AnimationFrame(0.0, 0.3))  # duration_base = 0.2s
        assert ctrl.is_animation_active() is False
        assert tag.visible is False
        assert tag._exit_motion.progress == pytest.approx(0.0)

    def test_animation_frames_do_not_request_layout(self):
        tag, _root = _mounted_tag()
        tag.request_layout = MagicMock()
        tag._handle_close()
        ctrl = tag._exit_motion._ctrl
        ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        assert not tag.request_layout.called
        # 收尾帧才做一次性隐藏布局（退场本身不逐帧布局）
        ctrl.on_animation_frame(AnimationFrame(0.1, 0.2))
        assert tag.visible is False
        assert tag.request_layout.call_count == 1

    def test_reopen_resets_exit_pose(self):
        tag, _root = _mounted_tag()
        tag._handle_close()
        tag._exit_motion._ctrl.on_animation_frame(AnimationFrame(0.0, 0.3))
        assert tag.visible is False
        assert tag._exit_motion.progress == pytest.approx(0.0)

        tag.visible = True
        ctx = _render(tag)
        assert tag._exit_motion.progress == pytest.approx(1.0)
        assert _method_calls(ctx, "set_opacity") == []

    def test_unmount_disposes_exit_motion(self):
        tag, root = _mounted_tag()
        tag._handle_close()
        ctrl = tag._exit_motion._ctrl
        tag.on_unmount()
        assert ctrl.is_animation_active() is False
        root.animation_manager.unregister.assert_called_with(ctrl)

    def test_not_paused_protocol(self):
        tag, _root = _mounted_tag()
        tag._handle_close()
        ctrl = tag._exit_motion._ctrl
        # 退场动画不得实现暂停协议（依赖 on_settled 清理）
        assert ctrl.is_animation_paused() is False


class TestTagExitDegrade:
    def test_no_animation_manager_hides_immediately(self):
        tag = Tag(text="标签", closable=True)
        tag.layout(BoxConstraints(0, 200, 0, 100))
        tag._handle_close()
        assert tag.visible is False
        assert tag._exit_motion.is_animating is False

    def test_motion_off_hides_immediately(self):
        tag, root = _mounted_tag()
        set_motion_tier("off")
        tag._handle_close()
        assert tag.visible is False
        assert tag._exit_motion.is_animating is False
        root.animation_manager.register.assert_not_called()

    def test_motion_reduced_hides_immediately(self):
        tag, root = _mounted_tag()
        set_motion_tier("reduced")
        tag._handle_close()
        assert tag.visible is False
        root.animation_manager.register.assert_not_called()

    def test_prevent_default_blocks_exit(self):
        tag, root = _mounted_tag()
        tag._handle_close(_PreventedEvent())
        assert tag.visible is True
        assert tag._exit_motion.is_animating is False
        root.animation_manager.register.assert_not_called()

    def test_close_when_already_hidden_is_noop(self):
        tag = Tag(text="标签", closable=True)
        tag.layout(BoxConstraints(0, 200, 0, 100))
        tag._handle_close()
        assert tag.visible is False
        tag._handle_close()  # 幂等：不重复启动/报错
        assert tag.visible is False


class TestTagExitLayered:
    def test_exit_frames_repaint_base_layer_without_global_relayout(self, headless_runner):
        tag = Tag(text="标签", closable=True)
        win, runner, renderer = make_layered_window(headless_runner, child=tag)
        runner.pump_frame()
        renderer.reset_recording()
        all_dirty_before = renderer.all_dirty_calls

        tag._handle_close()
        for _ in range(3):
            win.animation_manager._process_frame(0.02)
            runner.pump_frame()

        assert tag._exit_motion.is_animating is True
        assert renderer.frames
        assert all(frame == [BASE_LAYER] for frame in renderer.frames)
        assert renderer.all_dirty_calls == all_dirty_before

        # 收尾：退场完成 → visible=False（一次结构性布局，之后不再有动画帧）
        for _ in range(20):
            win.animation_manager._process_frame(0.02)
            if not tag._exit_motion.is_animating:
                break
        assert tag.visible is False
        runner.pump_frame()
