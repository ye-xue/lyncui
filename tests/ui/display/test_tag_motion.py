"""Tag 状态颜色过渡（审计批次 1，P2）。

覆盖：
- 整 tag hover / checked 颜色 0.2s（theme.duration_base）绘制期过渡；
- 关闭图标 color 0.2s 过渡 + 关闭圆底淡入；
- 无 animation_manager / 动效关闭直接落终值；
- 动画帧只 request_repaint，不 request_layout。
"""

from unittest.mock import MagicMock

import pytest

from tiny_gui.core.animation import AnimationFrame
from tiny_gui.theme import theme_manager
from tiny_gui.ui import BoxConstraints, Tag, Window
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


def _mounted_tag(**kwargs) -> tuple:
    root = _MockRoot()
    tag = Tag(text="标签", **kwargs)
    tag.parent = root
    tag.layout(BoxConstraints(0, 200, 0, 100))
    return tag, root


def _render(tag) -> SpyContext:
    ctx = SpyContext()
    tag.render(ctx)
    return ctx


def _method_calls(ctx: SpyContext, method: str):
    return [c for c in ctx.calls if c["method"] == method]


def _last_text_color(ctx: SpyContext):
    texts = _method_calls(ctx, "draw_text")
    assert texts
    return texts[-1]["color"]


class TestTagStateTransition:
    def test_checkable_hover_registers_and_completes(self):
        tag, root = _mounted_tag(checkable=True)
        _render(tag)
        root.animation_manager.register.assert_not_called()

        tag._hovered = True
        _render(tag)
        root.animation_manager.register.assert_called_with(tag._hover_motion._ctrl)
        motion = tag._hover_motion
        motion._ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        assert 0.0 < motion.value < 1.0

        motion._ctrl.on_animation_frame(AnimationFrame(0.1, 0.2))
        assert motion.value == pytest.approx(1.0)
        theme = theme_manager.current_theme
        ctx = _render(tag)
        # checkable 未选中 hover：底色 → colorFillSecondary，文字 → colorPrimary
        fills = [c["fill"] for c in _method_calls(ctx, "draw_rectangle")]
        assert theme.fill_secondary in fills
        assert _last_text_color(ctx) == theme.primary

    def test_checked_toggle_transitions_body_colors(self):
        tag, root = _mounted_tag(checkable=True)
        _render(tag)
        tag.checked = True
        _render(tag)
        root.animation_manager.register.assert_called_with(tag._checked_motion._ctrl)
        tag._checked_motion._ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        assert 0.0 < tag._checked_motion.value < 1.0
        tag._checked_motion._ctrl.on_animation_frame(AnimationFrame(0.1, 0.2))
        assert tag._checked_motion.value == pytest.approx(1.0)
        theme = theme_manager.current_theme
        ctx = _render(tag)
        fills = [c["fill"] for c in _method_calls(ctx, "draw_rectangle")]
        # 中性 tag 选中 = solid：底色 colorFill、文字 colorWhiteText
        assert theme.fill in fills
        assert _last_text_color(ctx) == theme.white

    def test_animation_frames_never_request_layout(self):
        tag, _root = _mounted_tag(checkable=True)
        _render(tag)
        tag._hovered = True
        _render(tag)
        tag.request_layout = MagicMock()
        tag.request_repaint = MagicMock()
        for _ in range(20):
            tag._hover_motion._ctrl.on_animation_frame(AnimationFrame(0.0, 1 / 60))
        assert tag.request_repaint.called
        assert not tag.request_layout.called

    def test_no_manager_snaps(self):
        tag = Tag(text="标签", checkable=True)
        tag.layout(BoxConstraints(0, 200, 0, 100))
        _render(tag)
        tag._hovered = True
        ctx = _render(tag)
        theme = theme_manager.current_theme
        fills = [c["fill"] for c in _method_calls(ctx, "draw_rectangle")]
        assert theme.fill_secondary in fills

    def test_motion_off_snaps(self):
        tag, root = _mounted_tag(checkable=True)
        _render(tag)
        set_motion_tier("off")
        tag._hovered = True
        _render(tag)
        assert tag._hover_motion.value == pytest.approx(1.0)
        root.animation_manager.register.assert_not_called()


class TestTagCloseIconTransition:
    def test_close_icon_color_transitions_to_text(self, headless_runner):
        theme = theme_manager.current_theme
        tag = Tag(text="标签", closable=True)
        win = Window(title="t", width=200, height=100, child=tag)
        runner = headless_runner(win)
        runner.pump_frame()

        runner.pump_frame()
        # antd：关闭图标默认 colorIcon(text_tertiary)
        assert tag._close_button is not None
        assert tag._close_button._icon.color == theme.text_tertiary

        tag._close_hovered = True
        tag.request_repaint()
        runner.pump_frame()  # render 同步目标并启动 0.2s 过渡
        assert tag._close_motion.is_animating is True
        for _ in range(30):
            win.animation_manager._process_frame(1 / 60)

        ctx = runner.pump_frame()
        # hover 只变色到 colorTextHeading(text)，不画彩色圆底
        assert tag._close_button._icon.color == theme.text
        close_radius = tag.effective_close_size // 2
        circles = [c for c in _method_calls(ctx, "draw_rectangle") if c["radius"] == close_radius]
        assert not circles
        assert win._needs_layout is False

    def test_close_icon_target_snaps_without_manager(self):
        tag = Tag(text="标签", closable=True)
        tag._close_hovered = True
        tag._sync_motion_targets()
        # 无 animation_manager：直接落终值，不注册动画
        assert tag._close_motion.value == pytest.approx(1.0)
        assert tag._close_motion.is_animating is False

    def test_close_hover_motion_off_snaps(self):
        tag, root = _mounted_tag(closable=True)
        set_motion_tier("off")
        tag._close_hovered = True
        tag._sync_motion_targets()
        assert tag._close_motion.value == pytest.approx(1.0)
        root.animation_manager.register.assert_not_called()

    def test_unmount_unregisters_motion_controllers(self):
        tag, root = _mounted_tag(checkable=True)
        _render(tag)
        tag._hovered = True
        _render(tag)
        tag.on_unmount()
        root.animation_manager.unregister.assert_any_call(tag._hover_motion._ctrl)
        assert tag._hover_motion.is_animating is False
