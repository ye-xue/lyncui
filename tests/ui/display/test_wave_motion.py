"""Button 点击光晕（antd Wave；审计 §3.7 / §5 批次3）。

antd v5 / v6 的 Wave 是**与控件同尺寸的透明覆盖层 + ``box-shadow`` spread
0 → 6px + opacity 0.2 → 0**（``components/_util/wave/style.ts``），视觉上是
沿控件边框向外扩张的一圈光晕，不是从命中点扩散的实心圆。

覆盖：
- ``WaveController``：扩散段（0.4s `ease_out_circ`）+ 淡出段（2s）、逐帧
  ``request_repaint``、controller 结束自动注销、``on_unmount`` 清理；
- 降级：动效关闭（reduced / off）/ 无 ``animation_manager`` 直接不播放；
- Button 接入：默认 ``wave=True``、仅 solid / filled 播放、text/link/outline/dashed
  不播放、``wave=False`` / disabled / loading 不播放；
- 触发时机对齐 antd：合成 ``MOUSE_CLICK`` 才播放（按下后拖出再松手不播放）；
- 光晕颜色对齐 antd ``getTargetWaveColor``：边框 > 背景 > 文字，跳过纯白 / 全透明；
- 动画帧只 ``request_repaint``，绝不 ``request_layout``（AGENTS §8.7）；
- 光晕在布局矩形外绘制 → ``paint_bounds()`` 必须外扩（AGENTS §18）。
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from lyncui.core import Color
from lyncui.core.animation import AnimationFrame
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Button, Window
from lyncui.ui._wave import WAVE_MAX_ALPHA, WAVE_SPREAD
from lyncui.ui.motion import reset_motion_state, set_motion_tier

from ._spy_context import SpyContext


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


class _MouseLikeEvent:
    """最小鼠标事件桩（handler 直调路径；无 window 派发上下文）。"""

    def __init__(self, x=2.0, y=2.0, target=None):
        self.mouse = SimpleNamespace(x=x, y=y)
        self.local_x = x
        self.local_y = y
        self.current_target = target
        self.target = target


@pytest.fixture(autouse=True)
def _reset_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _mounted_button(**kwargs) -> tuple:
    root = _MockRoot()
    button = Button(text="x", **kwargs)
    button.parent = root
    button.layout(BoxConstraints(0, 200, 0, 100))
    return button, root


def _render(button) -> SpyContext:
    ctx = SpyContext()
    button.render(ctx)
    return ctx


def _glow_rings(ctx: SpyContext):
    """render 中的光晕环：无填充、带边框的半透明圆角矩形。"""
    return [
        c
        for c in ctx.calls
        if c["method"] == "draw_rectangle"
        and c["fill"] is None
        and c["border"] is not None
        and c["border"].a < 255
    ]


def _method_calls(ctx: SpyContext, method: str):
    return [c for c in ctx.calls if c["method"] == method]


def _trigger(button: Button) -> bool:
    return button._trigger_wave(_MouseLikeEvent(target=button))


class TestWaveVariantGate:
    def test_default_wave_property(self):
        button = Button(text="x")
        assert button.wave is True
        button.wave = False
        assert button.wave is False

    def test_only_solid_class_variants_play(self):
        cases = [
            ({"type": "primary"}, True),  # SOLID
            ({"type": "default", "variant": "solid"}, True),
            ({"type": "primary", "variant": "filled"}, True),
            ({"type": "default"}, False),  # OUTLINED
            ({"type": "text"}, False),
            ({"type": "link"}, False),
            ({"variant": "dashed"}, False),
        ]
        for kwargs, expected in cases:
            button, root = _mounted_button(**kwargs)
            assert _trigger(button) is expected, kwargs
            if not expected:
                root.animation_manager.register.assert_not_called()

    def test_wave_false_does_not_play(self):
        button, root = _mounted_button(type="primary", wave=False)
        assert _trigger(button) is False
        assert button._wave_controller.pulses == ()
        root.animation_manager.register.assert_not_called()

    def test_disabled_and_loading_do_not_play(self):
        button, root = _mounted_button(type="primary")
        button.disabled = True
        button._handle_click(_MouseLikeEvent(target=button))
        assert button._wave_controller.pulses == ()
        button.disabled = False
        button.loading = True
        button._handle_click(_MouseLikeEvent(target=button))
        assert button._wave_controller.pulses == ()
        # loading 自身会注册入场过渡 controller；这里只断言没有波纹 controller
        registered = [c.args[0] for c in root.animation_manager.register.call_args_list]
        assert all(ctrl is not button._wave_controller for ctrl in registered)


class TestWaveTriggerTiming:
    def test_mouse_down_alone_does_not_play(self):
        """antd 在 click 播放：按下不播放，避免拖出松手也出现光晕。"""
        button, _root = _mounted_button(type="primary")
        button._handle_mouse_down(_MouseLikeEvent(target=button))
        assert button._pressed is True
        assert button._wave_controller.pulses == ()

    def test_click_plays_wave(self):
        button, root = _mounted_button(type="primary")
        button._handle_click(_MouseLikeEvent(target=button))
        assert len(button._wave_controller.pulses) == 1
        ctrl = button._wave_controller.pulses[0].controller
        root.animation_manager.register.assert_called_once_with(ctrl)


class TestWaveColor:
    def test_solid_primary_uses_border_color(self):
        """antd 顺序：border-top-color 优先（solid 主色按钮的边框=主色）。"""
        button, _root = _mounted_button(type="primary")
        bg, border, _text = button._get_state_colors()
        assert border is not None
        assert button._wave_color() == border

    def test_skips_pure_white_and_transparent(self):
        """纯白与全透明都不是有效 wave 色（antd isValidWaveColor）。"""
        assert Button._is_valid_wave_color(Color(255, 255, 255, 255)) is False
        assert Button._is_valid_wave_color(Color(0, 0, 0, 0)) is False
        assert Button._is_valid_wave_color(None) is False
        assert Button._is_valid_wave_color(Color(22, 119, 255, 255)) is True

    def test_falls_back_to_primary_when_no_valid_color(self):
        button, _root = _mounted_button(type="primary")

        def _none_colors():
            return (Color(255, 255, 255, 255), None, Color(255, 255, 255, 255))

        button._get_state_colors = _none_colors  # type: ignore[assignment]
        assert button._wave_color() == theme_manager.current_theme.primary


class TestWaveAnimation:
    def test_trigger_registers_controller(self):
        button, root = _mounted_button(type="primary")
        assert _trigger(button) is True
        assert len(button._wave_controller.pulses) == 1
        ctrl = button._wave_controller.pulses[0].controller
        root.animation_manager.register.assert_called_once_with(ctrl)

    def test_paints_outward_ring_not_filled_circle(self):
        """antd 覆盖层背景 transparent：只画边框环，不填充控件矩形内部。"""
        button, _root = _mounted_button(type="primary")
        _trigger(button)
        # antd 起始为 box-shadow spread 0（首帧尚无可见光晕），推进一帧后出现
        ctrl = button._wave_controller.pulses[0].controller
        ctrl.on_animation_frame(AnimationFrame(0.0, 0.05))
        ctx = _render(button)
        # 不再使用 clip_path（旧实现把实心圆裁到按钮圆角内）
        assert _method_calls(ctx, "clip_path") == []
        assert _method_calls(ctx, "save_clip") == []
        # 不再画圆
        assert _method_calls(ctx, "draw_ellipse") == []

        rings = _glow_rings(ctx)
        assert len(rings) == 1
        ring = rings[0]
        assert ring["fill"] is None
        assert ring["border_width"] > 0
        # 环整体位于控件边框之外（路径中心外扩 spread/2，描边再向两侧各半）
        assert ring["rect"].x <= 0
        assert ring["rect"].y <= 0
        assert ring["rect"].width >= button.width
        # 颜色不超过 antd 的不透明度上限
        assert 0 < ring["border"].a <= int(round(WAVE_MAX_ALPHA * 255))

    def test_spread_grows_to_antd_six_pixels_and_alpha_fades(self):
        button, _root = _mounted_button(type="primary")
        _trigger(button)
        ctrl = button._wave_controller.pulses[0].controller

        ctrl.on_animation_frame(AnimationFrame(0.0, 0.05))
        first = _glow_rings(_render(button))[0]
        ctrl.on_animation_frame(AnimationFrame(0.05, 0.15))
        second = _glow_rings(_render(button))[0]

        # 外扩环随进度变宽（外缘半径增长）
        assert second["border_width"] > first["border_width"]
        assert second["rect"].width > first["rect"].width
        # 不透明度单调下降
        assert second["border"].a < first["border"].a

    def test_spread_capped_at_antd_six_pixels(self):
        button, _root = _mounted_button(type="primary")
        _trigger(button)
        pulse = button._wave_controller.pulses[0]
        ctrl = pulse.controller
        # 走完扩散段（0.4s）但仍在淡出段内
        ctrl.on_animation_frame(AnimationFrame(0.0, 0.5))
        assert pulse.spread == pytest.approx(WAVE_SPREAD)
        ring = _glow_rings(_render(button))[0]
        assert ring["border_width"] == pytest.approx(WAVE_SPREAD)

    def test_frame_invalidates_only_repaint(self):
        button, _root = _mounted_button(type="primary")
        _trigger(button)
        button.request_repaint = MagicMock()
        button.request_layout = MagicMock()
        ctrl = button._wave_controller.pulses[0].controller
        for _ in range(10):
            ctrl.on_animation_frame(AnimationFrame(0.0, 1 / 60))
        assert button.request_repaint.called
        assert not button.request_layout.called

    def test_controller_auto_unregisters_on_finish(self):
        button, root = _mounted_button(type="primary")
        _trigger(button)
        ctrl = button._wave_controller.pulses[0].controller
        # 整段时长 = max(扩散 0.4s, 淡出 2s)：走完 2s 后自然结束
        ctrl.on_animation_frame(AnimationFrame(0.0, 2.5))
        assert button._wave_controller.pulses == ()
        assert ctrl.is_animation_active() is False
        root.animation_manager.unregister.assert_called_once_with(ctrl)
        # 收尾帧后不再绘制光晕
        assert _glow_rings(_render(button)) == []

    def test_fade_outlasts_spread_period(self):
        """antd：扩散 0.4s、淡出 2s —— 扩散走完时仍在淡出中。"""
        button, _root = _mounted_button(type="primary")
        _trigger(button)
        pulse = button._wave_controller.pulses[0]
        ctrl = pulse.controller
        ctrl.on_animation_frame(AnimationFrame(0.0, 0.4))
        assert pulse.spread_progress == pytest.approx(1.0)
        assert 0.0 < pulse.fade_progress < 1.0
        assert button._wave_controller.is_animating is True

    def test_multiple_concurrent_waves(self):
        button, root = _mounted_button(type="primary")
        assert _trigger(button) is True
        assert _trigger(button) is True
        assert len(button._wave_controller.pulses) == 2
        assert root.animation_manager.register.call_count == 2

    def test_unmount_disposes_active_waves(self):
        button, root = _mounted_button(type="primary")
        _trigger(button)
        ctrl = button._wave_controller.pulses[0].controller
        button.on_unmount()
        assert button._wave_controller.pulses == ()
        assert ctrl.is_animation_active() is False
        root.animation_manager.unregister.assert_called_with(ctrl)


class TestWavePaintBounds:
    def test_idle_button_bounds_match_focus_ring(self):
        button, _root = _mounted_button(type="primary")
        assert button.paint_bounds() == (-2.0, -2.0, button.width + 4.0, button.height + 4.0)

    def test_active_wave_expands_bounds_outside_layout_rect(self):
        button, _root = _mounted_button(type="primary")
        _trigger(button)
        left, top, width, height = button.paint_bounds()
        # 光晕在布局矩形外最多 WAVE_SPREAD
        assert left <= -WAVE_SPREAD
        assert top <= -WAVE_SPREAD
        assert left + width >= button.width + WAVE_SPREAD
        assert top + height >= button.height + WAVE_SPREAD


class TestWaveDegrade:
    def test_motion_off_does_not_play(self):
        button, root = _mounted_button(type="primary")
        set_motion_tier("off")
        assert _trigger(button) is False
        assert button._wave_controller.pulses == ()
        root.animation_manager.register.assert_not_called()

    def test_motion_reduced_does_not_play(self):
        button, root = _mounted_button(type="primary")
        set_motion_tier("reduced")
        assert _trigger(button) is False
        root.animation_manager.register.assert_not_called()

    def test_no_animation_manager_does_not_play(self):
        button = Button(text="x", type="primary")
        button.layout(BoxConstraints(0, 200, 0, 100))
        assert _trigger(button) is False
        assert button._wave_controller.pulses == ()


class TestWaveHeadless:
    @staticmethod
    def _dispatch(win, button, event_type, dx=2, dy=2):
        from lyncui.core.events import MouseEvent, MouseInputEvent

        ax, ay = button.get_absolute_position()
        win.handle_event(MouseInputEvent(event_type, MouseEvent(int(ax + dx), int(ay + dy))))

    def _click(self, win, button):
        from lyncui.core.events import EventType

        self._dispatch(win, button, EventType.MOUSE_DOWN)
        self._dispatch(win, button, EventType.MOUSE_UP)

    def test_primary_button_click_plays_wave_through_frame_loop(self, headless_runner):
        button = Button(text="提交", type="primary")
        win = Window(title="t", width=240, height=120, child=button)
        runner = headless_runner(win)
        runner.pump_frame()
        assert win.animation_manager.get_active_count() == 0

        self._click(win, button)
        assert button._wave_controller.is_animating is True
        assert win.animation_manager.has_active_animations() is True

        ctx = runner.pump_frame()  # 首帧：光晕从边框开始外扩
        assert button._wave_controller.pulses != ()
        assert ctx is not None

        for _ in range(200):
            win.animation_manager._process_frame(1 / 60)
            if not button._wave_controller.is_animating:
                break
        assert button._wave_controller.pulses == ()
        assert win.animation_manager.get_active_count() == 0
        runner.pump_frame()
        assert win._needs_layout is False

    def test_mousedown_without_release_does_not_play(self, headless_runner):
        from lyncui.core.events import EventType

        button = Button(text="提交", type="primary")
        win = Window(title="t", width=240, height=120, child=button)
        runner = headless_runner(win)
        runner.pump_frame()

        self._dispatch(win, button, EventType.MOUSE_DOWN)
        assert button._wave_controller.pulses == ()
        assert win.animation_manager.get_active_count() == 0

    def test_text_button_click_does_not_play(self, headless_runner):
        button = Button(text="文字", type="text")
        win = Window(title="t", width=240, height=120, child=button)
        runner = headless_runner(win)
        runner.pump_frame()
        self._click(win, button)
        assert button._wave_controller.pulses == ()
        assert win.animation_manager.get_active_count() == 0

    def test_layered_wave_frames_only_repaint_base_layer_without_relayout(self, headless_runner):
        from tests.ui._layered import BASE_LAYER, make_layered_window

        button = Button(text="提交", type="primary")
        win, runner, renderer = make_layered_window(headless_runner, child=button)
        runner.pump_frame()
        renderer.reset_recording()
        all_dirty_before = renderer.all_dirty_calls

        self._click(win, button)
        for _ in range(200):
            runner.pump_frame()
            win.animation_manager._process_frame(1 / 60)
            if not win.animation_manager.has_active_animations():
                break

        assert renderer.frames
        assert all(frame == [BASE_LAYER] for frame in renderer.frames)
        assert renderer.all_dirty_calls == all_dirty_before
