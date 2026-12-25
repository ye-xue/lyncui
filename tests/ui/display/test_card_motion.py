"""Card hoverable 阴影 / 边框过渡（审计批次 2，P1）。

覆盖：
- hover 阴影透明度 + 下移偏移、边框色 0.2s（theme.duration_base）绘制期过渡；
- 动效关闭 / 无 animation_manager / 首次同步直接落终值（不注册动画）；
- 动画帧只 request_repaint，绝不 request_layout；
- paint_bounds 覆盖过渡期阴影外扩。
"""

from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import AnimationFrame
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Card, Text
from lyncui.ui._component_tokens import surface_colors
from lyncui.ui.motion import reset_motion_state, set_motion_tier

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


def _render(card) -> SpyContext:
    ctx = SpyContext()
    card.render(ctx)
    return ctx


def _method_calls(ctx: SpyContext, method: str):
    return [c for c in ctx.calls if c["method"] == method]


def _make_card(**kwargs):
    root = _MockRoot()
    card = Card(child=Text(text="内容"), **kwargs)
    card.parent = root
    card.layout(BoxConstraints.tight(200, 100))
    return card, root


def _shadow_calls(ctx: SpyContext):
    theme = theme_manager.current_theme
    return [
        call
        for call in _method_calls(ctx, "draw_rectangle")
        if call["fill"] is not None
        and call["fill"].a < theme.shadow_light_color.a + 1
        and call["fill"].a > 0
        and call["fill"].r == theme.shadow_light_color.r
        and call["fill"].g == theme.shadow_light_color.g
        and call["fill"].b == theme.shadow_light_color.b
    ]


def _hover_border_calls(ctx: SpyContext):
    """只保留 hover 过渡边框（Card 根 Container 自身的常态边框不算）。"""
    base = theme_manager.current_theme.border_secondary
    return [
        call
        for call in _method_calls(ctx, "draw_rectangle")
        if call["border"] is not None and call["fill"] is None and call["border"] != base
    ]


class TestHoverTransition:
    def test_hover_registers_and_interpolates(self):
        card, root = _make_card(hoverable=True)
        _render(card)
        root.animation_manager.register.assert_not_called()

        card._hovered = True
        card.request_repaint = MagicMock()
        _render(card)
        root.animation_manager.register.assert_called_with(card._hover_motion._ctrl)
        assert card._hover_motion.is_animating is True

        ctrl = card._hover_motion._ctrl
        ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        assert 0.0 < card._hover_motion.value < 1.0
        assert card.request_repaint.called

        ctx = _render(card)
        theme = theme_manager.current_theme
        shadows = _shadow_calls(ctx)
        assert shadows, "过渡中应绘制部分透明阴影"
        assert shadows[0]["fill"].a < theme.shadow_light_color.a

        ctrl.on_animation_frame(AnimationFrame(0.1, 0.2))
        assert card._hover_motion.value == pytest.approx(1.0)
        ctx = _render(card)
        theme = theme_manager.current_theme
        full_shadow = [
            call
            for call in _shadow_calls(ctx)
            if call["fill"].r == theme.shadow_light_color.r
        ]
        assert full_shadow
        borders = _hover_border_calls(ctx)
        assert borders and borders[-1]["border"] == surface_colors(theme).border_hover

    def test_hover_out_reverses_to_no_shadow(self):
        card, _root = _make_card(hoverable=True)
        card._hovered = True
        _render(card)
        card._hover_motion.snap_to(1.0)
        assert _shadow_calls(_render(card))

        card._hovered = False
        _render(card)
        assert card._hover_motion.target == pytest.approx(0.0)
        card._hover_motion._ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        cards_shadows = _shadow_calls(_render(card))
        assert cards_shadows and cards_shadows[0]["fill"].a < theme_manager.current_theme.shadow_light_color.a
        card._hover_motion._ctrl.on_animation_frame(AnimationFrame(0.1, 0.2))
        assert card._hover_motion.value == pytest.approx(0.0)
        ctx = _render(card)
        assert _shadow_calls(ctx) == []
        assert _hover_border_calls(ctx) == []

    def test_animation_frames_never_request_layout(self):
        card, _root = _make_card(hoverable=True)
        _render(card)
        card._hovered = True
        _render(card)
        card.request_layout = MagicMock()
        card.request_repaint = MagicMock()
        for _ in range(20):
            card._hover_motion._ctrl.on_animation_frame(AnimationFrame(0.0, 1 / 60))
        assert card.request_repaint.called
        assert not card.request_layout.called

    def test_no_manager_snaps_to_full_hover(self):
        card = Card(child=Text(text="x"), hoverable=True)
        card.layout(BoxConstraints.tight(200, 100))
        card._hovered = True
        ctx = _render(card)
        theme = theme_manager.current_theme
        assert card._hover_motion.value == pytest.approx(1.0)
        assert any(
            call["fill"] is not None
            and call["fill"].r == theme.shadow_light_color.r
            and call["fill"].g == theme.shadow_light_color.g
            and call["fill"].b == theme.shadow_light_color.b
            for call in _method_calls(ctx, "draw_rectangle")
        )

    def test_motion_off_snaps_and_does_not_register(self):
        card, root = _make_card(hoverable=True)
        _render(card)
        set_motion_tier("off")
        card._hovered = True
        _render(card)
        assert card._hover_motion.value == pytest.approx(1.0)
        root.animation_manager.register.assert_not_called()

    def test_loading_blocks_hover_transition(self):
        card, _root = _make_card(hoverable=True, loading=True)
        card._hovered = True
        _render(card)
        assert card._hover_motion.target == pytest.approx(0.0)

    def test_unmount_stops_transition(self):
        card, root = _make_card(hoverable=True)
        _render(card)
        card._hovered = True
        _render(card)
        assert card._hover_motion.is_animating is True
        card.on_unmount()
        root.animation_manager.unregister.assert_called_with(card._hover_motion._ctrl)
        assert card._hover_motion.is_animating is False


class TestPaintBounds:
    def test_bounds_cover_hover_shadow_offset(self):
        card = Card(child=Text(text="x"), hoverable=True)
        card.layout(BoxConstraints.tight(200, 100))
        theme = theme_manager.current_theme
        spread = float(theme.shadow_light_blur) / 2  # CSS blur 语义：外侧 = blur / 2
        offset = float(theme.shadow_light_offset_y)
        x, y, w, h = card.paint_bounds()
        assert x <= -spread
        assert y <= 0.0
        assert w >= card.width + spread * 2
        assert h >= card.height + spread * 2 + offset


class TestLayeredHoverFrames:
    def test_hover_transition_repaints_base_layer_only(self, layered_window):
        from tests.ui._layered import BASE_LAYER

        win, runner, renderer = layered_window(child=Card(child=Text(text="x"), hoverable=True))
        runner.pump_frame()
        # 通过窗口组件树定位 Card
        stack = [win.overlay_host]
        card = None
        while stack:
            node = stack.pop()
            if isinstance(node, Card):
                card = node
                break
            stack.extend(node.all_children)
        assert card is not None

        card._hovered = True
        card.request_repaint()
        runner.pump_frame()  # 渲染帧同步目标并启动动画
        assert card._hover_motion.is_animating is True

        renderer.reset_recording()
        for _ in range(2):
            win.animation_manager._process_frame(1 / 60)
        runner.pump_frame()
        assert renderer.frames
        for frame in renderer.frames:
            assert frame in ([], [BASE_LAYER])
        assert renderer.all_dirty_calls == 0
