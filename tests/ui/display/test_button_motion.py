"""Button 状态过渡（审计批次 1，P1/P0）。

覆盖：
- hover / pressed 状态色 0.2s（theme.duration_base）绘制期过渡；
- 无 animation_manager / 动效关闭直接落终值；
- loading 图标 0.3s 入场（占位宽度增长 + opacity 淡入），首帧静态；
- 动画帧只 request_repaint，绝不 request_layout。
"""

import logging
from unittest.mock import MagicMock

import pytest

from tiny_gui.core.animation import AnimationFrame
from tiny_gui.theme import theme_manager
from tiny_gui.ui import BoxConstraints, Button, Window
from tiny_gui.ui.motion import reset_motion_state, set_motion_tier

from ._spy_context import SpyContext


class _MockRoot:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()
        self.hwnd = None

    def __bool__(self):
        return True


@pytest.fixture(autouse=True)
def _reset_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _method_calls(ctx: SpyContext, method: str):
    return [c for c in ctx.calls if c["method"] == method]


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


class TestStateColorTransition:
    def test_hover_registers_and_interpolates(self):
        button, root = _mounted_button()
        _render(button)  # 初始化过渡：首帧直接落位、不注册
        root.animation_manager.register.assert_not_called()

        button._hovered = True
        button.request_repaint = MagicMock()
        _render(button)
        root.animation_manager.register.assert_called_with(button._color_transition._ctrl)

        ctrl = button._color_transition._ctrl
        ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        assert button.request_repaint.called
        _bg, border, _text = button._color_transition._current
        theme = theme_manager.current_theme
        assert border is not None
        assert border != theme.border
        assert border != theme.primary_hover

        ctrl.on_animation_frame(AnimationFrame(0.1, 0.2))
        assert button._color_transition._current == button._get_state_colors()

    def test_animation_frames_never_request_layout(self):
        button, _root = _mounted_button()
        _render(button)
        button._hovered = True
        _render(button)
        button.request_layout = MagicMock()

        for _ in range(20):
            button._color_transition._ctrl.on_animation_frame(AnimationFrame(0.0, 1 / 60))
        assert not button.request_layout.called

    def test_no_manager_snaps(self):
        button = Button(text="x")
        button.layout(BoxConstraints(0, 200, 0, 100))
        _render(button)
        button._hovered = True
        _render(button)
        assert button._color_transition._current == button._get_state_colors()

    def test_motion_off_snaps(self):
        button, root = _mounted_button()
        _render(button)
        set_motion_tier("off")
        button._hovered = True
        _render(button)
        assert button._color_transition._current == button._get_state_colors()
        root.animation_manager.register.assert_not_called()

    def test_text_variant_hover_bg_fades_in(self):
        button, _root = _mounted_button(type="primary", variant="text")
        _render(button)
        button._hovered = True
        _render(button)
        button._color_transition._ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        bg, _, _ = button._color_transition._current
        assert bg is not None
        theme = theme_manager.current_theme
        assert 0 < bg.a <= theme.primary_bg_hover.a

    def test_transparent_begin_continues_into_next_transition(self, caplog):
        """回归：文字按钮 hover 起步（bg a=0）后立即按下，续播不得触发插值除零。"""
        button, _root = _mounted_button(type="primary", variant="text")
        _render(button)

        with caplog.at_level(logging.WARNING, logger="tiny_gui"):
            button._hovered = True
            _render(button)
            bg, _, _ = button._color_transition._current
            assert bg is not None and bg.a == 0

            button._pressed = True
            _render(button)  # 以 a=0 为 begin 从进度 0 续播到 active

        assert [r for r in caplog.records if r.levelno >= logging.ERROR] == []

        button._color_transition._ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        bg, _, _ = button._color_transition._current
        assert bg is not None and bg.a > 0


class TestLoadingIconTransition:
    def test_loading_registers_motion_and_finishes(self):
        button, root = _mounted_button()
        assert button._loading_motion.value == pytest.approx(0.0)

        button.loading = True
        root.animation_manager.register.assert_called_with(button._loading_motion._ctrl)
        assert button._loading_motion.is_animating is True

        ctrl = button._loading_motion._ctrl
        ctrl.on_animation_frame(AnimationFrame(0.0, 0.15))
        assert 0.0 < button._loading_motion.value < 1.0
        ctrl.on_animation_frame(AnimationFrame(0.15, 0.2))
        assert button._loading_motion.value == pytest.approx(1.0)
        assert button._loading_motion.is_animating is False

        button.loading = False
        assert button._loading_motion.value == pytest.approx(0.0)

    def test_loading_first_frame_is_static(self):
        # 构造即 loading：首帧直接落位（progress=1），不注册动画
        button, root = _mounted_button(loading=True)
        assert button._loading_motion.value == pytest.approx(1.0)
        root.animation_manager.register.assert_not_called()

    def test_loading_width_and_opacity_are_draw_time(self):
        button, _root = _mounted_button()
        button.loading = True
        button.layout(BoxConstraints(0, 200, 0, 100))

        button._loading_motion.snap_to(0.0)
        ctx0 = _render(button)
        text0 = [c for c in _method_calls(ctx0, "draw_text") if c["text"] == "x"][0]
        x0 = text0["rect"].x

        button._loading_motion.snap_to(0.5)
        ctx1 = _render(button)
        text1 = [c for c in _method_calls(ctx1, "draw_text") if c["text"] == "x"][0]
        x1 = text1["rect"].x
        # 占位宽度按进度增长：文字右移让出 loading 图标位置
        assert x1 > x0
        opacities = [c["opacity"] for c in _method_calls(ctx1, "set_opacity")]
        # 外层 0.65（Button loading 整体 opacityLoading）+ 内层 0.5（图标入场进度）
        assert opacities == [pytest.approx(0.65), pytest.approx(0.5)]


class TestHeadlessButtonMotion:
    def test_hover_transition_completes_on_frame_pump(self, headless_runner):
        theme = theme_manager.current_theme
        button = Button(text="x")
        win = Window(title="t", width=200, height=100, child=button)
        runner = headless_runner(win)
        runner.pump_frame()

        bx, by = button.get_absolute_position()
        runner.move_mouse(int(bx + 4), int(by + 4))
        runner.pump_frame()  # render 同步目标并启动 0.2s 过渡
        ctrl = button._color_transition._ctrl
        assert ctrl.is_running is True

        for _ in range(30):
            win.animation_manager._process_frame(1 / 60)
        ctx = runner.pump_frame()
        rects = _method_calls(ctx, "draw_rectangle")
        assert any(c["border"] == theme.primary_hover for c in rects)
        assert win._needs_layout is False
