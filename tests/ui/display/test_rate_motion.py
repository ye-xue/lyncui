"""Rate hover 缩放 / 星色过渡（审计批次 2，P1）。

覆盖：
- hover 星 scale(1.1) + 星色 0.2s（theme.duration_base）绘制期过渡；
- 半星裁剪静态渲染保持既有颜色序列（未削弱既有断言语义）；
- 动效关闭 / 无 animation_manager 直接落终值；
- 动画帧只 request_repaint，绝不 request_layout；paint_bounds 覆盖缩放外扩。
"""

import itertools
from unittest.mock import MagicMock

import pytest

from tiny_gui.core import Color
from tiny_gui.core.animation import AnimationFrame
from tiny_gui.theme import theme_manager
from tiny_gui.ui import BoxConstraints, Rate
from tiny_gui.ui.motion import reset_motion_state, set_motion_tier

from ._spy_context import SpyContext

_seq = itertools.count()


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


def _render(rate) -> SpyContext:
    ctx = SpyContext()
    rate.render(ctx)
    return ctx


def _text_colors(ctx: SpyContext):
    return [call["color"] for call in _method_calls(ctx, "draw_text")]


def _make_rate(**kwargs):
    root = _MockRoot()
    rate = Rate(**kwargs)
    rate.parent = root
    rate.layout(BoxConstraints(0, 500, 0, 500))
    return rate, root


class TestStarColorTransition:
    def test_value_change_registers_and_interpolates(self):
        rate, root = _make_rate(value=0)
        _render(rate)
        root.animation_manager.register.assert_not_called()

        rate.value = 3
        _render(rate)
        motion = rate._star_motions[0]
        root.animation_manager.register.assert_any_call(motion._ctrl)
        motion._ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        assert 0.0 < motion.value < 1.0

        ctx = _render(rate)
        theme = theme_manager.current_theme
        first = _text_colors(ctx)[0]
        assert first != theme.fill_secondary
        assert first != theme.yellow

        for index in range(rate.count):
            rate._star_motions[index]._ctrl.on_animation_frame(AnimationFrame(0.0, 0.2))
        assert rate._star_motions[0].value == pytest.approx(1.0)
        colors = _text_colors(_render(rate))
        assert colors[:3] == [theme.yellow] * 3
        assert colors[3:] == [theme.fill_secondary] * 2

    def test_hover_registers_star_colors(self):
        rate, root = _make_rate(value=0)
        _render(rate)
        rate._hovered_value = 2.0
        _render(rate)
        root.animation_manager.register.assert_any_call(rate._star_motions[0]._ctrl)
        root.animation_manager.register.assert_any_call(rate._star_motions[1]._ctrl)
        # 第 3 颗星及之后保持未选中目标
        assert rate._star_motions[2].target == pytest.approx(0.0)

    def test_hover_out_fades_back_to_void(self):
        rate, _root = _make_rate(value=3)
        for motion in rate._star_motions:
            motion.snap_to(motion.target)
        theme = theme_manager.current_theme
        assert _text_colors(_render(rate))[:3] == [theme.yellow] * 3
        rate._hovered_value = 5.0
        _render(rate)
        # 先让悬停色铺满（目标 1.0 完成），再移出观察淡出
        for motion in rate._star_motions:
            motion.snap_to(motion.target)
        rate._hovered_value = -1
        _render(rate)
        assert rate._star_motions[0].target == pytest.approx(1.0)  # value=3 仍选中
        assert rate._star_motions[3].target == pytest.approx(0.0)
        rate._star_motions[3]._ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        assert 0.0 < rate._star_motions[3].value < 1.0

    def test_half_star_static_colors_unchanged(self):
        # 半星静态渲染沿用「void 底 + active 裁剪叠加」，不得被颜色过渡削弱
        rate = Rate(value=2.5, allow_half=True)
        rate.layout(BoxConstraints(0, 500, 0, 500))
        theme = theme_manager.current_theme
        ctx = _render(rate)
        assert _text_colors(ctx) == [
            theme.yellow,
            theme.yellow,
            theme.fill_secondary,
            theme.yellow,
            theme.fill_secondary,
            theme.fill_secondary,
        ]
        clips = _method_calls(ctx, "clip_rect")
        assert clips and clips[0]["w"] == pytest.approx(rate.effective_star_size / 2)

    def test_half_star_overlay_transitions_from_void(self):
        rate, _root = _make_rate(value=0, allow_half=True)
        rate.value = 2.5
        _render(rate)
        # 第 3 颗（索引 2）为半星：目标 1.0，进度中途裁剪叠加色应介于两色之间
        rate._star_motions[2]._ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        assert 0.0 < rate._star_motions[2].value < 1.0
        theme = theme_manager.current_theme
        ctx = _render(rate)
        calls = _method_calls(ctx, "draw_text")
        # 半星：先画 void 底，再画裁剪内的过渡色
        assert calls[2]["color"] == theme.fill_secondary
        assert calls[3]["color"] != theme.fill_secondary
        assert calls[3]["color"] != theme.yellow


class TestHoverScale:
    def test_hover_scale_registers_and_interpolates(self):
        rate, root = _make_rate(value=2)
        _render(rate)
        rate._hovered_value = 2.0
        _render(rate)
        root.animation_manager.register.assert_any_call(rate._hover_scale._ctrl)
        rate._hover_scale._ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
        assert 0.0 < rate._hover_scale.value < 1.0

        ctx = _render(rate)
        scales = _method_calls(ctx, "scale")
        assert scales
        sx, sy = scales[0]["sx"], scales[0]["sy"]
        assert 1.0 < sx < 1.1 and sx == pytest.approx(sy)

        rate._hover_scale._ctrl.on_animation_frame(AnimationFrame(0.1, 0.2))
        assert rate._hover_scale.value == pytest.approx(1.0)
        ctx = _render(rate)
        scales = _method_calls(ctx, "scale")
        assert scales and scales[0]["sx"] == pytest.approx(1.1)

    def test_hovered_star_is_the_one_scaled(self):
        rate, _root = _make_rate(value=0)
        _render(rate)
        rate._hovered_value = 3.0
        _render(rate)
        rate._hover_scale.snap_to(1.0)
        ctx = _render(rate)
        # 第一颗星（索引 0）不缩放，悬停星（索引 2）缩放
        scales = _method_calls(ctx, "scale")
        assert len(scales) == 1
        assert scales[0]["sx"] == pytest.approx(1.1)

    def test_read_only_does_not_scale(self):
        rate, _root = _make_rate(value=3, read_only=True)
        rate._hovered_value = 4.0
        ctx = _render(rate)
        assert _method_calls(ctx, "scale") == []

    def test_animation_frames_never_request_layout(self):
        rate, _root = _make_rate(value=0)
        _render(rate)
        rate._hovered_value = 3.0
        _render(rate)
        rate.request_layout = MagicMock()
        rate.request_repaint = MagicMock()
        for _ in range(20):
            rate._hover_scale._ctrl.on_animation_frame(AnimationFrame(0.0, 1 / 60))
            for motion in rate._star_motions:
                motion._ctrl.on_animation_frame(AnimationFrame(0.0, 1 / 60))
        assert rate.request_repaint.called
        assert not rate.request_layout.called

    def test_no_manager_snaps(self):
        rate = Rate(value=2)
        rate.layout(BoxConstraints(0, 500, 0, 500))
        rate._hovered_value = 2.0
        ctx = _render(rate)
        assert rate._hover_scale.value == pytest.approx(1.0)
        assert _method_calls(ctx, "scale")
        theme = theme_manager.current_theme
        assert _text_colors(ctx)[:2] == [theme.yellow, theme.yellow]

    def test_motion_off_snaps_and_does_not_register(self):
        rate, root = _make_rate(value=0)
        _render(rate)
        set_motion_tier("off")
        rate._hovered_value = 2.0
        _render(rate)
        assert rate._hover_scale.value == pytest.approx(1.0)
        assert rate._star_motions[0].value == pytest.approx(1.0)
        root.animation_manager.register.assert_not_called()


class TestPaintBoundsAndLifecycle:
    def test_paint_bounds_cover_hover_scale(self):
        rate = Rate()
        rate.layout(BoxConstraints(0, 500, 0, 500))
        x, y, w, h = rate.paint_bounds()
        assert x < 0 and y < 0
        assert w > rate.width and h > rate.height

    @pytest.mark.parametrize("percent, expected_scale", [(200, 2.0), (110, 1.1), (80, 1.0), (0, 1.0)])
    def test_paint_bounds_match_drawn_hover_scale(self, percent, expected_scale):
        from tiny_gui.theme import SeedTokens, Theme

        original = theme_manager.current_theme.name
        name = f"_rate_bounds_{next(_seq)}"
        theme_manager.register(
            Theme(SeedTokens(name=name, components={"Rate": {"hover_scale_percent": percent}}))
        )
        try:
            theme_manager.set_theme(name)
            rate, _root = _make_rate(value=2, count=3)
            rate._hovered_value = 3.0
            ctx = _render(rate)  # starts the animation, or snaps if no animation tick is required
            rate._hover_scale.snap_to(1.0)
            ctx = _render(rate)
            scales = _method_calls(ctx, "scale")
            if expected_scale == 1.0:
                assert scales == []
                bx, by, bw, bh = rate.paint_bounds()
                assert bx <= 0 and by <= 0
                assert bx + bw >= rate.width and by + bh >= rate.height
                return
            assert len(scales) == 1
            assert scales[0]["sx"] == pytest.approx(expected_scale)
            assert scales[0]["sy"] == pytest.approx(expected_scale)

            star_rect = next(
                call["rect"] for call in _method_calls(ctx, "draw_text")
                if call["text"] == rate.character
            )
            # The hovered star is index 2: apply the exact transform from the render trace.
            cx = star_rect.x + star_rect.width / 2.0
            cy = star_rect.y + star_rect.height / 2.0
            sx = scales[0]["sx"]
            sy = scales[0]["sy"]
            scaled_left = cx + (star_rect.x - cx) * sx
            scaled_top = cy + (star_rect.y - cy) * sy
            scaled_right = cx + (star_rect.x + star_rect.width - cx) * sx
            scaled_bottom = cy + (star_rect.y + star_rect.height - cy) * sy
            bx, by, bw, bh = rate.paint_bounds()
            assert bx <= scaled_left + 1e-6
            assert by <= scaled_top + 1e-6
            assert bx + bw >= scaled_right - 1e-6
            assert by + bh >= scaled_bottom - 1e-6
        finally:
            theme_manager.set_theme(original)

    def test_200_percent_advancing_frames_only_repaint_and_never_resize(self):
        from tiny_gui.core.animation import AnimationFrame
        from tiny_gui.theme import SeedTokens, Theme

        original = theme_manager.current_theme.name
        name = f"_rate_frames_{next(_seq)}"
        theme_manager.register(
            Theme(SeedTokens(name=name, components={"Rate": {"hover_scale_percent": 200}}))
        )
        try:
            theme_manager.set_theme(name)
            rate, _root = _make_rate(value=2, count=3)
            _render(rate)
            before = ((rate.width, rate.height), rate.get_preferred_size())
            rate._hovered_value = 3.0
            _render(rate)
            rate.request_layout = MagicMock()
            rate.request_repaint = MagicMock()
            rate._hover_scale._ctrl.on_animation_frame(AnimationFrame(0.0, 0.1))
            assert 0.0 < rate._hover_scale.value < 1.0
            assert rate.request_repaint.called
            assert not rate.request_layout.called
            ctx = _render(rate)
            scales = _method_calls(ctx, "scale")
            assert scales and 1.0 < scales[0]["sx"] < 2.0
            assert ((rate.width, rate.height), rate.get_preferred_size()) == before
            # The hit region remains the layout rectangle expanded to >=24x24, independent of scale.
            assert rate.find_component_at(rate.width - 0.5, rate.height - 0.5) is rate
            assert rate.find_component_at(rate.width + 60.0, 0.0) is None
            before_hit = rate.find_component_at(rate.width + 2.0, rate.height / 2.0)
            rate._hover_scale._ctrl.on_animation_frame(AnimationFrame(0.1, 0.2))
            assert rate._hover_scale.value == pytest.approx(1.0)
            assert rate.find_component_at(rate.width + 2.0, rate.height / 2.0) is before_hit
        finally:
            theme_manager.set_theme(original)

    def test_rate_star_size_and_hover_scale_overrides_reach_layout_and_draw(self):
        from tiny_gui.theme import SeedTokens, Theme

        original = theme_manager.current_theme.name
        name = f"_rate_layout_{next(_seq)}"
        theme_manager.register(Theme(SeedTokens(name=name, components={"Rate": {
            "star_size": 28, "hover_scale_percent": 200, "gap": 11,
            "star": "#123456",
        }})))
        try:
            theme_manager.set_theme(name)
            rate = Rate(value=2, count=3)
            pref = rate.get_preferred_size()
            assert pref == (3 * (28 + 11) - 11, 28.0)
            assert rate.layout(BoxConstraints.loose(500, 500)) == pref
            rate._hover_scale.snap_to(1.0)
            rate._hovered_value = 2.0
            ctx = SpyContext()
            rate.render(ctx)
            texts = _method_calls(ctx, "draw_text")
            assert [t["font"].size for t in texts] == [28, 28, 28]
            assert texts[0]["color"] == Color.from_hex("#123456")
            assert _method_calls(ctx, "scale")[0]["sx"] == pytest.approx(2.0)
            bx, by, bw, bh = rate.paint_bounds()
            assert bx <= -(28 * 1.0) / 2 and bw >= rate.width + 28 - 1e-6
        finally:
            theme_manager.set_theme(original)

    def test_count_change_rebuilds_motions(self):
        rate, _root = _make_rate(value=2, count=3)
        assert len(rate._star_motions) == 3
        rate.count = 6
        assert len(rate._star_motions) == 6
        assert len(rate._motion_values) == 7  # hover scale + 6 stars
        rate._hovered_value = 5.0
        _render(rate)
        assert rate._star_motions[4].target == pytest.approx(1.0)

    def test_unmount_stops_all_controllers(self):
        rate, root = _make_rate(value=0)
        _render(rate)
        rate._hovered_value = 3.0
        _render(rate)
        assert rate._hover_scale.is_animating is True
        rate.on_unmount()
        root.animation_manager.unregister.assert_any_call(rate._hover_scale._ctrl)
        assert rate._hover_scale.is_animating is False
        for motion in rate._star_motions:
            assert motion.is_animating is False


class TestLayeredHoverFrames:
    def test_hover_transition_repaints_base_layer_only(self, layered_window):
        from tests.ui._layered import BASE_LAYER

        rate = Rate(value=2)
        win, runner, renderer = layered_window(child=rate, width=400, height=200)
        runner.pump_frame()

        rate._hovered_value = 5.0
        rate.request_repaint()
        runner.pump_frame()
        assert rate._hover_scale.is_animating is True

        renderer.reset_recording()
        for _ in range(2):
            win.animation_manager._process_frame(1 / 60)
        runner.pump_frame()
        assert renderer.frames
        for frame in renderer.frames:
            assert frame in ([], [BASE_LAYER])
        assert renderer.all_dirty_calls == 0
