"""通用 CloseButton 回归：默认样式 / 布局 / 命中 / 焦点 / 键盘 / 禁用 / 主题。"""

import pytest

from tests.ui._focus_ring_helpers import ring_calls, ring_visual_rect
from tiny_gui.core import Color
from tiny_gui.core.events import EventType
from tiny_gui.theme import theme_manager
from tiny_gui.ui import BoxConstraints, CloseButton, Container, Window
from tiny_gui.ui._focus_ring import FOCUS_RING_SPREAD
from tiny_gui.ui._hit_area import HIT_MIN_SIZE
from tiny_gui.ui._metrics import icon_metrics


def _mount(headless_runner, button, width=200, height=100):
    window = Window(title="t", width=width, height=height, child=button)
    runner = headless_runner(window)
    runner.pump_frame()
    return runner, window


def _fills(ctx):
    return [c["fill"] for c in ctx.find_calls("draw_rectangle") if c.get("fill") is not None]


class TestCloseButtonDefaults:
    def test_defaults_follow_theme_aliases(self):
        theme = theme_manager.current_theme
        button = CloseButton()
        assert button.size is None
        assert button.box_size is None
        assert button.effective_size == float(icon_metrics()["size"])
        assert button.effective_box_size == button.effective_size
        assert button.effective_color == theme.text_tertiary
        assert button.effective_hover_color == theme.text_secondary
        assert button.effective_active_color == theme.text
        assert button.effective_radius == float(theme.border_radius_sm)
        assert button.background is None
        assert button.hover_background is None
        assert button.active_background is None
        assert button.focusable is True

    def test_style_params_are_normalized_and_exposed(self):
        button = CloseButton(
            size=16,
            box_size=32,
            color="#112233",
            hover_color="#445566",
            active_color="#778899",
            disabled_color="#aabbcc",
            background="#010203",
            hover_background="#040506",
            active_background="#070809",
            radius=4,
            focusable=False,
        )
        assert button.size == 16.0
        assert button.box_size == 32.0
        assert button.color == Color.from_hex("#112233")
        assert button.hover_color == Color.from_hex("#445566")
        assert button.active_color == Color.from_hex("#778899")
        assert button.disabled_color == Color.from_hex("#aabbcc")
        assert button.background == Color.from_hex("#010203")
        assert button.hover_background == Color.from_hex("#040506")
        assert button.active_background == Color.from_hex("#070809")
        assert button.radius == 4.0
        assert button.focusable is False

    def test_invalid_color_is_rejected_at_assignment(self):
        button = CloseButton()
        with pytest.raises(ValueError):
            button.color = "not-a-color"

    def test_default_colors_follow_theme_switch(self):
        button = CloseButton(size=14)
        original = theme_manager.current_theme.name
        other = "dark" if original != "dark" else "light"
        try:
            before = button.effective_color
            theme_manager.set_theme(other)
            assert button.effective_color != before
        finally:
            theme_manager.set_theme(original)


class TestCloseButtonLayoutAndHit:
    def test_icon_is_centered_inside_box(self):
        button = CloseButton(size=16, box_size=32)
        assert button.get_preferred_size() == (32.0, 32.0)
        w, h = button.layout(BoxConstraints(0, 200, 0, 100))
        assert (w, h) == (32.0, 32.0)
        assert (button.width, button.height) == (32.0, 32.0)
        assert (button._icon.width, button._icon.height) == (16.0, 16.0)
        assert (button._icon.offset_x, button._icon.offset_y) == (8.0, 8.0)

    def test_hit_rect_expands_visual_to_24_centered(self):
        button = CloseButton(size=14)
        button.layout(BoxConstraints(0, 100, 0, 100))
        hx, hy, hw, hh = button._hit_rect()
        assert (hw, hh) == (HIT_MIN_SIZE, HIT_MIN_SIZE)
        assert hx == (14 - HIT_MIN_SIZE) / 2
        assert hy == (14 - HIT_MIN_SIZE) / 2
        assert button.find_component_at(-5, 7) is button
        assert button.find_component_at(18, 7) is button
        assert button.find_component_at(-6, 7) is None
        assert button.find_component_at(19, 7) is None
        assert button.find_component_at(7, -6) is None

    def test_box_already_at_least_24_is_not_expanded(self):
        button = CloseButton(size=16, box_size=32)
        button.layout(BoxConstraints(0, 100, 0, 100))
        assert button._hit_rect() == (0.0, 0.0, 32.0, 32.0)

    def test_hidden_button_is_not_hit(self):
        button = CloseButton(size=14)
        button.layout(BoxConstraints(0, 100, 0, 100))
        button.visible = False
        assert button.find_component_at(7, 7) is None


class TestCloseButtonInteraction:
    def test_focus_registration_ring_and_keyboard_activation(self, headless_runner):
        events = []
        button = CloseButton(size=14, on_click=events.append)
        runner, window = _mount(headless_runner, button)
        try:
            assert button in window.focus_manager._focusable_components
            assert ring_calls(runner.pump_frame().calls) == []

            window.focus_manager.request_focus(button)
            rings = ring_calls(runner.pump_frame().calls)
            assert len(rings) == 1
            bounds = ring_visual_rect(rings[0])
            assert bounds.x == -FOCUS_RING_SPREAD
            assert bounds.width == button.width + FOCUS_RING_SPREAD * 2

            runner.press_key(13)  # Enter
            runner.press_key(32)  # Space
            assert len(events) == 2
            assert all(event.type == EventType.MOUSE_CLICK for event in events)

            window.focus_manager.clear_focus()
            assert ring_calls(runner.pump_frame().calls) == []
        finally:
            runner.teardown()
        assert button not in window.focus_manager._focusable_components

    def test_focusable_false_skips_focus_and_keyboard_only(self, headless_runner):
        events = []
        button = CloseButton(size=14, focusable=False, on_click=events.append)
        runner, window = _mount(headless_runner, button)
        try:
            assert button not in window.focus_manager._focusable_components
            window.focus_manager.request_focus(button)
            runner.press_key(13)
            assert events == []

            runner.click(7, 7)
            assert len(events) == 1
        finally:
            runner.teardown()

    def test_hover_pressed_click_and_leave_visuals(self, headless_runner):
        events = []
        base = Color.from_hex("#010101")
        hover_bg = Color.from_hex("#020202")
        active_bg = Color.from_hex("#030303")
        base_icon = Color.from_hex("#111111")
        hover_icon = Color.from_hex("#222222")
        active_icon = Color.from_hex("#333333")
        button = CloseButton(
            size=16,
            color=base_icon,
            hover_color=hover_icon,
            active_color=active_icon,
            background=base,
            hover_background=hover_bg,
            active_background=active_bg,
            on_click=events.append,
        )
        runner, window = _mount(headless_runner, button)
        try:
            ctx = runner.pump_frame()
            assert base in _fills(ctx)
            assert button._icon.color == base_icon

            runner.move_mouse(8, 8)
            assert button._hovered is True
            ctx = runner.pump_frame()
            assert hover_bg in _fills(ctx)
            assert button._icon.color == hover_icon

            runner.dispatch_mouse(EventType.MOUSE_DOWN, 8, 8)
            assert button._pressed is True
            ctx = runner.pump_frame()
            assert active_bg in _fills(ctx)
            assert button._icon.color == active_icon

            runner.dispatch_mouse(EventType.MOUSE_UP, 8, 8)
            assert button._pressed is False
            assert len(events) == 1
            assert events[0].type == EventType.MOUSE_CLICK

            runner.move_mouse(80, 60)
            assert button._hovered is False
            ctx = runner.pump_frame()
            assert button._icon.color == base_icon
            assert base in _fills(ctx)
        finally:
            runner.teardown()

    def test_click_outside_expanded_hit_area_does_not_trigger(self, headless_runner):
        events = []
        button = CloseButton(size=14, on_click=events.append)
        runner, _window = _mount(headless_runner, button)
        try:
            runner.click(7, 7)
            assert len(events) == 1
            runner.click(30, 7)
            assert len(events) == 1
        finally:
            runner.teardown()

    def test_disabled_self_and_owner_block_interaction(self, headless_runner):
        events = []
        owner = Container()
        button = CloseButton(size=16, owner=owner, on_click=events.append)
        runner, _window = _mount(headless_runner, button)
        try:
            owner.disabled = True
            assert button.find_component_at(8, 8) is None
            runner.click(8, 8)
            runner.press_key(13)
            assert events == []

            owner.disabled = False
            runner.click(8, 8)
            assert len(events) == 1

            button.disabled = True
            assert button.find_component_at(8, 8) is None
            runner.click(8, 8)
            assert len(events) == 1
        finally:
            runner.teardown()

    def test_disabled_keeps_base_surface_and_uses_disabled_icon_color(self):
        base_bg = Color.from_hex("#010101")
        disabled_color = Color.from_hex("#777777")
        button = CloseButton(
            size=16,
            color="#111111",
            hover_color="#222222",
            active_color="#333333",
            disabled_color=disabled_color,
            background=base_bg,
            hover_background="#020202",
            active_background="#030303",
        )
        button._hovered = True
        button._pressed = True
        button.disabled = True
        background, icon_color = button._resolve_visual()
        assert background == base_bg
        assert icon_color == disabled_color
