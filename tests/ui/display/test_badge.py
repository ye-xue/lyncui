import itertools

import pytest

from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import Badge, BoxConstraints, Text

_seq = itertools.count()


def _badge_theme(components):
    before = theme_manager.current_theme.name
    name = f"_badge_tokens_{next(_seq)}"
    theme_manager.register(Theme(SeedTokens(name=name, components=components)))
    theme_manager.set_theme(name)
    return before


class _BadgeAnimationRoot:
    _is_window = True

    def __init__(self):
        from unittest.mock import MagicMock

        self.animation_manager = MagicMock()
        self._is_window = True

    def __bool__(self):
        return True


def _frame(now, delta):
    from tiny_gui.core.animation import AnimationFrame

    return AnimationFrame(now, delta)


class TestBadge:
    def test_default(self):
        b = Badge()
        assert b.count == 0
        assert b.overflow_count == 99
        assert b.dot is False
        assert b.hidden is False

    def test_with_value(self):
        b = Badge(count=5)
        assert b.count == 5

    def test_max_overflow(self):
        b = Badge(count=100, overflow_count=99)
        display_text = b._get_display_text()
        assert display_text == "99+"

    def test_within_max(self):
        b = Badge(count=50, overflow_count=99)
        display_text = b._get_display_text()
        assert display_text == "50"

    def test_dot_mode(self):
        b = Badge(dot=True)
        display_text = b._get_display_text()
        assert display_text == ""

    def test_hidden(self):
        b = Badge(hidden=True)
        assert b.hidden is True

    def test_with_child(self):
        child = Text(text="消息")
        b = Badge(count=3, child=child)
        assert b.children is not None
        assert len(b.children) > 0

    def test_layout_with_child(self):
        child = Text(text="消息")
        b = Badge(count=3, child=child)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = b.layout(constraints)
        assert w > 0
        assert h > 0

    def test_layout_without_child(self):
        b = Badge(count=3)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = b.layout(constraints)
        assert w > 0
        assert h > 0

    def test_value_setter(self):
        b = Badge(count=0)
        b.count = 10
        assert b.count == 10

    def test_dot_setter(self):
        b = Badge(dot=False)
        b.dot = True
        assert b.dot is True

    def test_hidden_setter(self):
        b = Badge(hidden=False)
        b.hidden = True
        assert b.hidden is True


class TestBadgeStatusSize:
    @staticmethod
    def _painted(component, ctx_spy=None):
        from tests.ui.display._spy_context import SpyContext

        ctx = ctx_spy or SpyContext()
        component.render(ctx)
        return ctx

    def test_status_size_drives_preferred_layout_dot_text_ring_and_bounds(self):
        before = _badge_theme({"Badge": {"status_size": 30}})
        try:
            badge = Badge(status="processing", text="")
            pref_w, pref_h = badge.get_preferred_size()
            assert pref_h >= 30.0
            badge.layout(BoxConstraints.loose(500, 500))
            assert badge.height == pref_h
            ctx = self._painted(badge)
            dots = [
                call for call in ctx.calls
                if call["method"] == "draw_rectangle" and call["fill"] is not None
            ]
            assert len(dots) == 1
            assert dots[0]["rect"].width == pytest.approx(30.0)
            assert dots[0]["rect"].height == pytest.approx(30.0)
            assert dots[0]["radius"] == pytest.approx(15.0)
            # status text starts after dot + gap, vertically centered in the actual layout.
            text = next(c for c in ctx.calls if c["method"] == "draw_text")
            assert text["rect"].x == pytest.approx(30.0 + theme_manager.current_theme.spacing_xs)

            bx, by, bw, bh = badge.paint_bounds()
            dot_rect = dots[0]["rect"]
            assert bx <= dot_rect.x
            assert by <= dot_rect.y
            assert bx + bw >= dot_rect.x + dot_rect.width
            assert by + bh >= dot_rect.y + dot_rect.height

            # Enable the breathing ring and check its painted rectangle remains inside paint_bounds.
            badge.parent = _BadgeAnimationRoot()  # type: ignore[assignment]
            badge._is_mounted = True
            badge._start_processing_animation()
            badge._processing_ctrl.on_animation_frame(_frame(0.0, 0.2))
            ctx = self._painted(badge)
            ring = next(
                call for call in ctx.calls
                if call["method"] == "draw_arc" and call["color"] is not None
            )
            ring_rect = ring["rect"]
            bx, by, bw, bh = badge.paint_bounds()
            assert bx <= ring_rect.x + 1e-6
            assert by <= ring_rect.y + 1e-6
            assert bx + bw >= ring_rect.x + ring_rect.width - 1e-6
            assert by + bh >= ring_rect.y + ring_rect.height - 1e-6
            # outer extent uses status_size * 2.4, not 6 * 2.4
            assert bw >= 30.0 * 2.4 - 1e-6
        finally:
            theme_manager.set_theme(before)

    def test_constrained_parent_cannot_hide_status_dot_or_ring_from_bounds(self):
        before = _badge_theme({"Badge": {"status_size": 30}})
        try:
            badge = Badge(status="processing", text="")
            badge.layout(BoxConstraints.tight(12, 12))
            assert (badge.width, badge.height) == (12.0, 12.0)
            badge.parent = _BadgeAnimationRoot()  # type: ignore[assignment]
            badge._is_mounted = True
            badge._start_processing_animation()
            badge._processing_ctrl.on_animation_frame(_frame(0.0, 0.2))
            ctx = self._painted(badge)
            dot = next(c["rect"] for c in ctx.calls if c["method"] == "draw_rectangle")
            assert (dot.width, dot.height) == (30.0, 30.0)
            ring = next(c["rect"] for c in ctx.calls if c["method"] == "draw_arc")
            assert ring.width > badge.width and ring.height > badge.height
            bx, by, bw, bh = badge.paint_bounds()
            assert bx <= dot.x and by <= dot.y
            assert bx + bw >= dot.x + dot.width and by + bh >= dot.y + dot.height
            assert bx <= ring.x + 1e-6 and by <= ring.y + 1e-6
            assert bx + bw >= ring.x + ring.width - 1e-6
            assert by + bh >= ring.y + ring.height - 1e-6
            assert by <= -18.0  # at least beyond the clipped 0..12 box
            assert by + bh >= 30.0
        finally:
            theme_manager.set_theme(before)

    def test_dot_size_override_does_not_resize_status_dot(self):
        before = _badge_theme({"Badge": {"dot_size": 22}})
        try:
            status = Badge(status="success", text="")
            status.layout(BoxConstraints.loose(500, 500))
            ctx = self._painted(status)
            dot = next(c["rect"] for c in ctx.calls if c["method"] == "draw_rectangle")
            assert dot.width == pytest.approx(6.0)
            assert status.get_preferred_size()[1] == pytest.approx(
                max(float(status.effective_font_size), 6.0)
                + status._badge_padding * 2
            )
            count = Badge(dot=True)
            count.layout(BoxConstraints.loose(500, 500))
            ctx = self._painted(count)
            ell = next(c["rect"] for c in ctx.calls if c["method"] == "draw_ellipse")
            assert ell.width == pytest.approx(22.0)
        finally:
            theme_manager.set_theme(before)

    def test_status_size_draw_refreshes_after_theme_switch(self):
        first = _badge_theme({"Badge": {"status_size": 12, "bg": "#112233"}})
        try:
            badge = Badge(status="success", text="")
            badge.layout(BoxConstraints.loose(500, 500))
            ctx = self._painted(badge)
            assert next(c["rect"] for c in ctx.calls if c["method"] == "draw_rectangle").width == 12.0
            second = _badge_theme({"Badge": {"status_size": 18}})
            try:
                # Same component instance resolves tokens again on next layout/render.
                badge.layout(BoxConstraints.loose(500, 500))
                ctx = self._painted(badge)
                assert next(c["rect"] for c in ctx.calls if c["method"] == "draw_rectangle").width == 18.0
                assert badge.paint_bounds()[2] >= 18.0
            finally:
                theme_manager.set_theme(second)
        finally:
            theme_manager.set_theme(first)
