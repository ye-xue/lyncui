"""FloatingWindow: in-window non-modal floating panels and their gesture boundaries."""

from unittest.mock import MagicMock

import pytest

from tiny_gui.core import create_signal
from tiny_gui.core.events import EventType
from tiny_gui.platform.window import CursorType
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import Button, Column, FloatingWindow, Input, OverlayPlacement, Row, Text, Window
from tiny_gui.ui.feedback._floating_geometry import (
    RESIZE_EDGES,
    FloatingRect,
    fit_bounds,
    maximized_rect,
    resize_rect,
)
from tiny_gui.ui.feedback._shadow import shadow_group_bounds
from tiny_gui.ui.motion import reset_motion_state, set_motion_tier


@pytest.fixture(autouse=True)
def _no_animation():
    reset_motion_state()
    set_motion_tier("off")
    yield
    reset_motion_state()


@pytest.fixture
def restore_theme():
    original = theme_manager.current_theme.name
    yield
    theme_manager.set_theme(original)


def _window(headless_runner, floating, *, width=800, height=600, page=None):
    window = Window(width=width, height=height)
    if page is not None:
        window.add_child(page)
    else:
        window.add_child(Text("PAGE"))
    # 直接挂到 Window 与 add_child 的参数式声明都受支持；默认经 Window 添加，
    # 公开 show_overlay 另行覆盖命令式路径。
    window.add_child(floating)
    runner = headless_runner(window)
    runner.pump_frame()
    runner.pump_frame()
    return window, runner


def _rect(call):
    rect = call.get("rect")
    return None if rect is None else (rect.x, rect.y, rect.width, rect.height)


def _at(floating, x, y):
    return int(floating.offset_x + x), int(floating.offset_y + y)


class TestCreateAndOwnership:
    def test_defaults_constructor_and_export(self):
        floating = FloatingWindow()
        assert floating.default_layer == "popover"
        assert floating.title == ""
        assert floating.child is None and floating.footer is None and floating.extra is None
        assert floating.closable is True and floating.movable is True and floating.resizable is True
        assert floating.keyboard is True and floating.open is False
        assert floating.visible is False and floating.disabled is False
        assert floating.bounds == (None, None, None, None)
        assert floating.min_width is None and floating.max_height is None
        assert floating.geometry == (0.0, 0.0, 0.0, 0.0)

    def test_constructor_kwargs_reach_properties_and_reject_unknown(self):
        title, positions = "设置", []
        floating = FloatingWindow(
            title=title, movable=False, resizable=False, keyboard=False, closable=False,
            padding=14, header_height=40, border_radius=10, min_width=200, max_width=260,
            min_height=140, max_height=250, margin=5, disabled=True,
            on_geometry_change=lambda *bounds: positions.append(bounds),
            on_close=lambda event: positions.append(event),
        )
        assert floating.title == title
        assert not floating.closable and not floating.movable and not floating.resizable
        assert not floating.keyboard and floating.disabled
        assert (floating.padding, floating.header_height, floating.border_radius) == (14.0, 40.0, 10.0)
        assert (floating.min_width, floating.max_width) == (200.0, 260.0)
        assert (floating.min_height, floating.max_height, floating.margin) == (140.0, 250.0, 5.0)
        assert floating.effective_max_width == 260.0
        with pytest.raises(ValueError):
            FloatingWindow(unknown_on_callback=lambda event: None)

    @pytest.mark.parametrize("value", [-1, float("inf"), float("nan"), "12"])
    def test_invalid_measure_rejected(self, value):
        with pytest.raises(ValueError):
            FloatingWindow(padding=value)

    @pytest.mark.parametrize("kw", [
        {"bounds": (10, None, 300, 200)}, {"bounds": (10, 20, 300)},
        {"min_width": 100, "max_width": 80}, {"min_height": 100, "max_height": 80},
    ])
    def test_invalid_bounds_rejected(self, kw):
        with pytest.raises(ValueError):
            FloatingWindow(**kw)

    def test_min_max_setters_reject_and_rollback(self):
        floating = FloatingWindow(min_width=200, max_width=300)
        with pytest.raises(ValueError):
            floating.min_width = 400
        assert floating.min_width == 200.0 and floating.max_width == 300.0
        floating.min_width = None
        assert floating.effective_min_width > 0 and floating.min_width is None

    def test_declarative_signal_lazy_adopt_hide_retains_and_show_front(self, headless_runner):
        state, set_open = create_signal(False)
        f = FloatingWindow(title="检查器", open=state, bounds=(50, 60, 300, 180))
        other = FloatingWindow(title="其它", bounds=(40, 40, 200, 160), open=True)
        win, runner = _window(headless_runner, other, page=Row(children=[Text("PAGE"), f]))
        assert f.visible is False and win.overlay_host.layer_for(f) is None
        set_open(True)
        runner.pump_frame()
        assert f.visible and win.overlays[-1] is f and win.overlay_host.layer_for(f).name == "popover"
        assert win.overlay_host._get_entry(f).barrier is False
        assert win.overlay_host._get_entry(f).focus_trap is False
        assert win.overlay_host._get_entry(f).dismiss_on_outside_click is False
        f2 = FloatingWindow(open=True, bounds=(80, 80, 180, 140))
        front = win.show_overlay(f2)
        runner.pump_frame()
        assert win.overlays[-1] is f2
        f.show()
        assert win.overlays[-1] is f  # already visible: show only raises existing entry
        front.to_front()
        assert win.overlays[-1] is f2
        win.show_overlay(f).to_front()
        assert win.overlays[-1] is f
        f.hide()
        assert f.visible is False and win.overlay_host.contains(f)
        assert f.parent is not None and win.overlays[-1] is f
        set_open(False)
        assert f.visible is False
        set_open(True)
        runner.pump_frame()
        assert f.visible and f.geometry == (50.0, 60.0, 300.0, 180.0)

    def test_command_handle_close_retains_and_dispose_is_terminal(self, headless_runner):
        owner = Text("OWNER")
        f = FloatingWindow(title="命令式", bounds=(45, 55, 280, 200), movable=False, resizable=False)
        win, runner = _window(headless_runner, Text("CONTENT"), page=owner)
        handle = win.show_overlay(f, owner=owner)
        runner.pump_frame()
        assert handle.is_open and handle.is_adopted and f in win.overlays
        handle.close()
        assert not handle.is_open and not handle.is_adopted
        assert not win.overlay_host.contains(f)
        assert f.geometry == (45.0, 55.0, 280.0, 200.0)
        f.show()
        runner.pump_frame()
        assert f.visible and win.overlays[-1] is f
        assert f.geometry == (45.0, 55.0, 280.0, 200.0)
        handle.dispose()
        assert not win.overlay_host.contains(f) and not f.visible
        with pytest.raises(RuntimeError):
            win.show_overlay(f)

    def test_owner_unmount_disposes_floating(self, headless_runner):
        page = Text("PAGE")
        content = Text("CONTENT")
        f = FloatingWindow(open=True)
        win = Window(width=800, height=600)
        win.add_child(content)
        win.add_child(page)
        runner = headless_runner(win)
        runner.pump_frame()
        win.show_overlay(f, layer="popover", owner=page)
        assert win.overlay_host.contains(f) and f.logical_parent is page
        win.remove_child(page)
        assert not win.overlay_host.contains(f) and not f.visible
        assert content in win.overlay_host.base_layer._children

    def test_no_extra_window_or_mask_and_layer_presets_untouched(self, headless_runner):
        f = FloatingWindow(title="T", bounds=(50, 55, 260, 160), open=True)
        win, runner = _window(headless_runner, f)
        assert len(win.overlays) == 1
        assert win.overlay_host.layer_for(f).name == "popover"
        assert runner.headless_window is not f
        assert f.geometry == (50.0, 55.0, 260.0, 160.0)
        assert win.overlays == (f,)
        assert "set_position" not in [c.get("method") for c in runner.headless_window.calls if c.get("method") in {"set_position", "begin_drag"}]


class TestLayoutPaintingAndTheme:
    def test_center_uses_theme_intent_and_host_constraints(self, headless_runner):
        f = FloatingWindow(title="居中")
        win, runner = _window(headless_runner, f, width=800, height=600)
        assert f not in win.overlays
        f.show()
        runner.pump_frame()
        g = f.geometry
        assert g == (160.0, 140.0, 480.0, 320.0)
        assert (f.offset_x, f.offset_y, f.width, f.height) == g
        assert win.overlays == (f,)
        assert f.bounds == (None, None, None, None)

    def test_small_host_shrinks_first_then_restores_saved_intent(self, headless_runner):
        f = FloatingWindow(open=True, bounds=(64, 72, 440, 300), min_width=180, min_height=120)
        win, runner = _window(headless_runner, f)
        assert f.geometry == (64.0, 72.0, 440.0, 300.0)
        runner.resize(260, 210)
        runner.pump_frame()
        x, y, w, h = f.geometry
        assert w == 244.0 and h == 194.0
        assert (x, y) == (8.0, 8.0)
        assert f.bounds == (64.0, 72.0, 440.0, 300.0)
        runner.resize(800, 600)
        runner.pump_frame()
        assert f.geometry == (64.0, 72.0, 440.0, 300.0)

    def test_finite_min_max_and_dpi_logical(self, headless_runner):
        f = FloatingWindow(open=True, bounds=(80, 90, 500, 40), min_width=180, max_width=320, min_height=160, max_height=280)
        win, runner = _window(headless_runner, f)
        assert f.geometry == (80.0, 90.0, 320.0, 160.0)
        runner.set_dpi_scale(1.5)
        runner.pump_frame()
        assert f.geometry == (80.0, 90.0, 320.0, 160.0)
        assert (win.width, win.height) == (800, 600)

    @pytest.mark.parametrize("layer", [None, "modal", "tooltip"])
    def test_only_nonmodal_popover_layer_allowed(self, layer):
        with pytest.raises(ValueError, match="popover"):
            FloatingWindow(layer=layer)

    def test_two_floating_entries_are_independent_and_do_not_block_wheel_or_hits(self, headless_runner):
        f1 = FloatingWindow(title="ONE", child=Text("FIRST"), open=True, bounds=(30, 30, 280, 170))
        f2 = FloatingWindow(title="TWO", child=Text("SECOND"), open=True, bounds=(100, 90, 260, 160))
        win, runner = _window(headless_runner, f1)
        win.add_child(f2)
        f2.show()
        runner.pump_frame()
        assert win.overlays == (f1, f2)
        assert win.find_component_at(200, 120) is f2
        assert win.find_component_at(55, 45) is f1
        assert win.find_component_at(500, 500) is win
        f1.show()
        assert win.overlays == (f2, f1)
        assert win.find_component_at(55, 45) is f1
        assert set(runner.context.texts()) == {"PAGE", "ONE", "FIRST", "TWO", "SECOND"}

    def test_title_child_extra_footer_and_content_clip(self, headless_runner):
        body = Input(placeholder="b")
        footer = Input(placeholder="foot")
        extra = Button(text="extra")
        f = FloatingWindow(title="TITLE", child=body, footer=footer, extra=extra, open=True, bounds=(80, 60, 360, 220))
        win, runner = _window(headless_runner, f)
        assert f.geometry == (80.0, 60.0, 360.0, 220.0)
        assert 0.0 < body.width <= f._content_rect()[2]
        assert footer.height > 0.0 and footer.offset_y > body.offset_y
        cx, cy, cw, ch = f._content_rect()
        assert (body.offset_x, body.offset_y, body.width) == (cx, cy, body.width)
        assert ch > 0.0
        assert extra.offset_x + extra.width <= f._close_button_rect()[0]
        assert extra.offset_y >= 0.0
        ctx = runner.pump_frame()
        assert {"PAGE", "TITLE", "b", "foot", "extra"} <= set(ctx.texts())
        clips = [(c["x"], c["y"], c["w"], c["h"]) for c in ctx.calls if c["method"] == "clip_rect"]
        assert (cx, cy, cw, ch) in clips
        # Outside the content viewport a child hit is masked even though it could fit the panel.
        assert body.find_component_at(200.0, 1.0) is body
        assert f.find_component_at(cx + cw + 1.0, cy + 1.0) is f
        assert ctx.clip_stack_depth == 0
        assert win.find_component_at(900, 900) is None

    def test_empty_title_retains_drag_header(self, headless_runner):
        f = FloatingWindow(open=True, bounds=(50, 50, 240, 150))
        win, runner = _window(headless_runner, f)
        runner.move_mouse(90, 60)
        assert runner.headless_window._cursor is CursorType.MOVE
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 90, 60)
        runner.move_mouse(120, 80)
        assert f.is_moving and f.geometry[:2] == (80.0, 70.0)

    def test_paint_bounds_surface_border_and_radius(self, headless_runner):
        f = FloatingWindow(title="T", open=True, bounds=(90, 80, 290, 190))
        win, runner = _window(headless_runner, f)
        ctx = runner.pump_frame()
        surface_rect = (0.0, 0.0, f.width, f.height)
        surfaces = [c for c in ctx.calls if c["method"] == "draw_rectangle" and _rect(c) == surface_rect and c.get("border") is not None]
        assert surfaces and surfaces[-1]["border_width"] == 1.0
        assert f.paint_bounds() == shadow_group_bounds(f.width, f.height, group="secondary")
        assert f._allows_subtree_culling is False
        assert ctx.clip_stack_depth == 0

    def test_theme_switch_recolors_existing_window_without_resizing(self, headless_runner, restore_theme):
        name = "_test_floating_dark"
        theme_manager.register(Theme(SeedTokens(name=name, is_dark=True)))
        f = FloatingWindow(title="T", open=True, bounds=(60, 60, 300, 170))
        win, runner = _window(headless_runner, f)
        def surface_fill():
            ctx = runner.pump_frame()
            surface_rect = (0.0, 0.0, f.width, f.height)
            return next(c["fill"] for c in ctx.calls if c["method"] == "draw_rectangle" and _rect(c) == surface_rect and c["fill"] is not None)
        light = surface_fill()
        original = f.geometry
        theme_manager.set_theme(name)
        runner.pump_frame()
        dark = surface_fill()
        assert dark != light and f.geometry == original
        assert dark == theme_manager.current_theme.bg_elevated

    def test_motion_is_draw_time_only_and_respects_tier(self, layered_window, headless_runner):
        reset_motion_state()
        set_motion_tier("full")
        f = FloatingWindow(title="T", child=Text("BODY"), bounds=(80, 70, 320, 180))
        win, runner, renderer = layered_window(children=[], width=800, height=600)
        win.add_child(f)
        f.show()
        runner.pump_frame()
        handle = win.overlay_host._get_entry(f)
        assert not handle.barrier and not handle.focus_trap
        f.hide()
        runner.pump_frame()
        renderer.reset_recording()
        f.request_layout = MagicMock(wraps=f.request_layout)
        for _ in range(4):
            win.animation_manager._process_frame(1 / 60)
            runner.pump_frame()
        assert f.visible is True and f._motion.is_animating
        assert f.request_layout.call_count == 0
        assert any(frame == [f] for frame in renderer.frames)
        assert renderer.all_dirty_calls == 0
        while f._motion.is_animating:
            win.animation_manager._process_frame(1 / 60)
            runner.pump_frame()
        assert f.visible is False and win.overlay_host.contains(f) and f.parent is not None
        assert f.geometry == (80.0, 70.0, 320.0, 180.0)
        set_motion_tier("reduced")
        f.show()
        runner.pump_frame()
        assert f.visible and not f._motion.is_animating
        assert win.animation_manager._animatables == []


    def test_close_button_matches_modal_geometry_and_theme_sizes(self, headless_runner, restore_theme):
        from tiny_gui.ui import Modal
        from tiny_gui.ui._metrics import floating_window_metrics, modal_metrics

        floating = FloatingWindow(title="T", open=True, bounds=(60, 60, 320, 200))
        modal = Modal(title="M", content="C")
        win, runner = _window(headless_runner, floating)
        fb, mb = floating._button, modal._close_button
        assert fb is not None and mb is not None
        assert fb.size == mb.size == 16.0
        assert fb.box_size == mb.box_size == float(theme_manager.current_theme.height_default) == 32.0
        assert fb.get_preferred_size() == mb.get_preferred_size() == (32, 32)
        assert fb.effective_radius == mb.effective_radius
        for key in ("color", "hover_color", "active_color", "hover_background", "active_background"):
            assert getattr(fb, key) == getattr(mb, key), key
        assert floating._close_button_rect()[2] == fb.width == 32.0
        assert mb.get_preferred_size() == fb.get_preferred_size() == (32, 32)
        compact = "_test_floating_modal_compact_close"
        theme_manager.register(Theme(SeedTokens(name=compact, compact=True)))
        theme_manager.set_theme(compact)
        runner.pump_frame()
        d_modal, d_float = modal_metrics(), floating_window_metrics()
        assert d_float["close_box_size"] == d_modal["close_box_size"] == theme_manager.current_theme.height_default
        compact_modal = Modal(title="M2", content="C")
        assert fb.size == compact_modal._close_button.size == 16.0
        assert fb.box_size == compact_modal._close_button.box_size


class TestPointerAndFocus:
    def test_title_move_capture_within_and_outside_client_frame(self, headless_runner):
        moved = []
        f = FloatingWindow(title="T", open=True, bounds=(50, 60, 300, 180), on_geometry_change=lambda *r: moved.append(r))
        win, runner = _window(headless_runner, f)
        runner.move_mouse(80, 70)
        assert runner.headless_window._cursor is CursorType.MOVE
        win._needs_layout = False
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 80, 70)
        assert f.is_moving and win.focus_manager.has_mouse_capture(f)
        runner.move_mouse(140, 110)
        runner.pump_frame()
        assert f.geometry == (110.0, 100.0, 300.0, 180.0)
        assert (f.offset_x, f.offset_y) == (110.0, 100.0)
        assert moved == [(110.0, 100.0, 300.0, 180.0)]
        assert win._needs_layout is False
        assert runner.pump_frame().texts().count("T") == 1
        runner.dispatch_mouse(EventType.MOUSE_UP, 140, 110)
        assert not f.is_moving and win.focus_manager.get_mouse_capture() is None
        assert runner.headless_window._cursor is CursorType.ARROW
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 140, 110)
        runner.move_mouse(-300, -400)
        assert f.geometry == (8.0, 8.0, 300.0, 180.0)
        assert win.focus_manager.has_mouse_capture(f)
        runner.dispatch_mouse(EventType.MOUSE_UP, -300, -400)
        assert not f.is_moving and win.focus_manager.get_mouse_capture() is None

    def test_title_button_and_children_do_not_start_move_and_overlap_wins(self, headless_runner):
        hits = []
        extra = Button(text="E", on_click=lambda e: hits.append("e"))
        f = FloatingWindow(title="T", extra=extra, child=Button(text="B", on_click=lambda e: hits.append("b")), open=True, bounds=(60, 60, 320, 200))
        win, runner = _window(headless_runner, f)
        for button, expected in ((extra, "e"), (f.child, "b")):
            x, y = _at(f, button.offset_x + 3, button.offset_y + 3)
            runner.click(x, y)
            assert hits[-1] == expected and not f.is_moving
        x, y = _at(f, *f._close_button_rect()[:2])
        # In the close area a mouse down is owned by CloseButton, not resize/title.
        runner.dispatch_mouse(EventType.MOUSE_DOWN, x + 2, y + 2)
        assert not f.is_moving and not f.is_resizing
        runner.dispatch_mouse(EventType.MOUSE_UP, x + 2, y + 2)
        assert not f.visible and win.overlay_host.contains(f)
        f.show()
        assert f.visible and win.overlays[-1] is f

    @pytest.mark.parametrize("edge,cursor,delta,expected", [
        ("top", CursorType.SIZE_NS, (0, -15), (50.0, 45.0, 300.0, 195.0)),
        ("bottom", CursorType.SIZE_NS, (0, 24), (50.0, 60.0, 300.0, 204.0)),
        ("left", CursorType.SIZE_WE, (-20, 0), (30.0, 60.0, 320.0, 180.0)),
        ("right", CursorType.SIZE_WE, (20, 0), (50.0, 60.0, 320.0, 180.0)),
        ("top_left", CursorType.SIZE_NWSE, (-10, 15), (40.0, 75.0, 310.0, 165.0)),
        ("bottom_right", CursorType.SIZE_NWSE, (20, 30), (50.0, 60.0, 320.0, 210.0)),
        ("top_right", CursorType.SIZE_NESW, (20, -15), (50.0, 45.0, 320.0, 195.0)),
        ("bottom_left", CursorType.SIZE_NESW, (-15, 20), (35.0, 60.0, 315.0, 200.0)),
    ])
    def test_eight_resize_edges_and_cursors(self, headless_runner, edge, cursor, delta, expected):
        f = FloatingWindow(title="T", open=True, bounds=(50, 60, 300, 180), min_width=120, min_height=110)
        win, runner = _window(headless_runner, f)
        gx, gy, gw, gh = f.geometry
        rx = gx + gw / 2.0 if edge in ("top", "bottom") else (gx + 2.0 if "left" in edge else gx + gw - 2.0)
        ry = gy + gh / 2.0 if edge in ("left", "right") else (gy + 2.0 if "top" in edge else gy + gh - 2.0)
        start = (int(rx), int(ry))
        runner.move_mouse(*start)
        assert runner.headless_window._cursor is cursor, edge
        runner.dispatch_mouse(EventType.MOUSE_DOWN, *start)
        assert f.is_resizing and f._gesture_edge == edge and win.focus_manager.has_mouse_capture(f)
        runner.move_mouse(start[0] + delta[0], start[1] + delta[1])
        assert f.geometry == pytest.approx(expected)
        runner.dispatch_mouse(EventType.MOUSE_UP, start[0] + delta[0], start[1] + delta[1])
        assert not f.is_resizing and win.focus_manager.get_mouse_capture() is None
        assert runner.headless_window._cursor is CursorType.ARROW

    def test_geometry_changes_reflow_content_and_hit_after_move(self, headless_runner):
        body = Button(text="B")
        footer = Input(placeholder="F")
        f = FloatingWindow(title="T", child=body, footer=footer, open=True, bounds=(60, 70, 320, 220))
        win, runner = _window(headless_runner, f)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 375, 285)
        runner.move_mouse(455, 375)
        assert f.geometry == (60.0, 70.0, 400.0, 310.0)
        runner.pump_frame()
        assert (body.offset_x, body.offset_y) == (16.0, 44.0)
        assert footer.offset_y > 200.0 and win.find_component_at(100, 340) is footer
        assert win.find_component_at(420, 340) is f  # outside the Input's own hit box, inside panel
        runner.dispatch_mouse(EventType.MOUSE_UP, 455, 375)
        assert not f.is_resizing
        runner.pump_frame()
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 84, 86)
        runner.move_mouse(103, 97)
        assert f.geometry == (79.0, 81.0, 400.0, 310.0)
        f._layout_children(f._geometry)
        assert body.get_absolute_position() == (f.offset_x + body.offset_x, f.offset_y + body.offset_y)
        assert win.find_component_at(win.find_component_at(95, 110).x, 110).width > 0

    def test_edges_are_clamped_without_shifting_opposite_edge(self, headless_runner):
        f = FloatingWindow(title="T", open=True, bounds=(80, 80, 300, 180), min_width=160, max_width=360, min_height=120, max_height=240)
        win, runner = _window(headless_runner, f)
        runner.move_mouse(379, 170)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 379, 170)
        runner.move_mouse(700, 170)
        assert f.geometry == (80.0, 80.0, 360.0, 180.0)
        runner.move_mouse(20, 170)
        assert f.geometry == (80.0, 80.0, 160.0, 180.0)
        runner.dispatch_mouse(EventType.MOUSE_UP, 20, 170)
        runner.pump_frame()
        runner.move_mouse(120, 90)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 120, 90)
        runner.move_mouse(450, 450)
        assert f.geometry == (410.0, 412.0, 160.0, 180.0)
        assert f.offset_x + f.width <= 780.0 and f.offset_y + f.height <= 592.0
        runner.dispatch_mouse(EventType.MOUSE_UP, 450, 450)

    def test_movable_resizable_closable_keyboard_flags(self, headless_runner):
        f = FloatingWindow(title="T", child=Input(), movable=False, resizable=False, closable=False, open=True, bounds=(60, 60, 300, 180))
        win, runner = _window(headless_runner, f)
        runner.move_mouse(90, 66)
        assert runner.headless_window._cursor is CursorType.ARROW
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 90, 66)
        runner.move_mouse(109, 84)
        assert not f.is_moving and f.geometry == (60.0, 60.0, 300.0, 180.0)
        runner.move_mouse(359, 239)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 359, 239)
        assert not f.is_resizing
        assert f._button is None
        f.keyboard = False
        f.child.request_focus()
        runner.dispatch_key(EventType.KEY_DOWN, 27)
        assert f.visible and f.child.focused
        f.keyboard = True
        runner.dispatch_key(EventType.KEY_DOWN, 27)
        assert not f.visible and not f.child.focused

    def test_close_callback_live_and_prevent_default(self, headless_runner):
        f = FloatingWindow(title="T", keyboard=True, open=True, bounds=(60, 60, 300, 180), closable=True)
        win, runner = _window(headless_runner, f)
        calls = []

        def veto(event):
            calls.append(event)
            event.prevent_default()

        f.on_close = veto
        cx, cy, cs = f._close_button_rect()
        runner.click(int(f.offset_x + cx + cs / 2), int(f.offset_y + cy + cs / 2))
        assert len(calls) == 1 and f.visible and win.overlay_host.contains(f)
        f.on_close = lambda event: calls.append(event)
        runner.click(int(f.offset_x + cx + cs / 2), int(f.offset_y + cy + cs / 2))
        assert len(calls) == 2 and not f.visible and win.overlay_host.contains(f)
        f.show()
        # ESC outside our focused subtree does not close this floating window.
        outside = Button(text="OUT")
        win.add_child(outside)
        runner.pump_frame()
        outside.request_focus()
        runner.dispatch_key(EventType.KEY_DOWN, 27)
        assert f.visible

    def test_focus_not_stolen_and_esc_focus_scope_and_tab_escape(self, headless_runner):
        inp = Input(placeholder="in")
        f = FloatingWindow(title="T", child=inp, open=True, bounds=(60, 70, 320, 180))
        outside = Input(placeholder="outside")
        win, runner = _window(headless_runner, f, page=outside)
        assert win.focus_manager.get_focused() is None
        outside.set_focus()
        assert outside.focused and not inp.focused and f.visible
        target = win.find_component_at(90, 140)
        assert target is inp
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 90, 140)
        runner.dispatch_mouse(EventType.MOUSE_UP, 90, 140)
        assert inp.focused and win.focus_manager.get_focused() is inp and f.visible
        order = win.focus_manager.focus_order()
        assert outside in order and inp in order and f._button in order
        assert win.overlay_host.focus_scope_root() is None
        assert win.overlay_host._get_entry(f).focus_trap is False
        runner.dispatch_key(EventType.KEY_DOWN, 9)
        assert win.focus_manager.get_focused() is f._button and f.visible
        outside.set_focus()
        runner.dispatch_key(EventType.KEY_DOWN, 27)
        assert f.visible and outside.focused
        inp.set_focus()
        runner.dispatch_key(EventType.KEY_DOWN, 27)
        assert not f.visible and win.focus_manager.get_focused() is None

    def test_hide_disable_unmount_and_capture_loss_cleanup(self, headless_runner):
        f = FloatingWindow(title="T", child=Text("BODY"), open=True, bounds=(60, 60, 320, 180))
        win, runner = _window(headless_runner, f)
        # hide terminates gesture, leaves geometry, doesn't destroy instance/content.
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 90, 68)
        runner.move_mouse(100, 79)
        expected = f.geometry
        f.hide()
        assert not f.is_moving and win.focus_manager.get_mouse_capture() is None
        assert runner.headless_window._cursor is CursorType.ARROW
        assert not f.visible and win.overlay_host.contains(f)
        f.show()
        runner.pump_frame()
        assert f.geometry == expected
        f.disabled = True
        runner.move_mouse(_at(f, 10, 10)[0], _at(f, 10, 10)[1])
        assert runner.headless_window._cursor is CursorType.ARROW
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 100, 100)
        assert not f.is_moving and win.focus_manager.get_mouse_capture() is None
        f.disabled = False
        runner.pump_frame()
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 100, 100)
        assert f.is_moving
        f.disabled = True
        assert not f.is_moving and win.focus_manager.get_mouse_capture() is None
        f.disabled = False
        runner.pump_frame()
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 100, 100)
        win.overlay_host.dispose(f)
        assert not win.overlay_host.contains(f) and win.focus_manager.get_mouse_capture() is None
        assert not win.overlay_host.contains(f) and runner.headless_window._cursor is CursorType.ARROW

    def test_capture_replaced_by_other_component_ends_gesture(self, headless_runner):
        f = FloatingWindow(title="T", open=True, bounds=(60, 60, 300, 180))
        win, runner = _window(headless_runner, f)
        other = Button(text="OTHER")
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 104, 75)
        assert f.is_moving
        win.focus_manager.request_mouse_capture(other)
        assert not f.is_moving and win.focus_manager.has_mouse_capture(other)
        assert runner.headless_window._cursor is CursorType.ARROW
        assert win.overlay_host.contains(f)

    def test_clicking_other_window_brings_it_front_nonmodal(self, headless_runner):
        f1 = FloatingWindow(title="LEFT", child=Button(text="B1"), open=True, bounds=(30, 30, 250, 170))
        f2 = FloatingWindow(title="RIGHT", child=Button(text="B2"), open=True, bounds=(180, 80, 250, 170))
        win, runner = _window(headless_runner, f1)
        win.add_child(f2)
        f2.show()
        runner.pump_frame()
        assert win.overlays == (f1, f2)
        button = f1.child
        hits = []
        button.on_click = lambda event: hits.append("clicked")
        bx = int(f1.offset_x + button.offset_x + button.width / 2)
        by = int(f1.offset_y + button.offset_y + button.height / 2)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, bx, by)
        assert win.overlays == (f2, f1)
        runner.dispatch_mouse(EventType.MOUSE_UP, bx, by)
        assert hits == ["clicked"]


class TestGeometryModel:
    def test_fit_bounds_scales_adapter_and_honors_small_view(self):
        rect = fit_bounds(100, 80, 320, 220, min_width=180, min_height=130, max_width=360, max_height=320,
                          container_width=250, container_height=210, margin=8)
        assert rect == FloatingRect(8.0, 8.0, 234.0, 194.0)
        ultra = fit_bounds(0, 0, 320, 220, min_width=180, min_height=130, max_width=360, max_height=320,
                           container_width=100, container_height=80, margin=8)
        assert ultra == FloatingRect(8.0, 8.0, 84.0, 64.0)

    @pytest.mark.parametrize("dx,dy,expected", [(500, 500, (60, 50, 240, 190)), (-500, -500, (60, 50, 180, 130))])
    def test_bottom_right_clamps_to_min_and_max(self, dx, dy, expected):
        rect = resize_rect(FloatingRect(60, 50, 240, 190), RESIZE_EDGES["bottom_right"],
                           dx=dx, dy=dy, bounds=(180, 130, 240, 190),
                           container_width=500, container_height=400, margin=8)
        assert rect == FloatingRect(*expected)

    def test_geometry_model_restore_uses_user_intent_after_host_shrinks(self):
        rect = maximized_rect(800, 600, 8)
        assert rect == FloatingRect(8.0, 8.0, 784.0, 584.0)
        assert maximized_rect(100, 80, 8) == FloatingRect(8.0, 8.0, 84.0, 64.0)
        assert maximized_rect(10, 6, 8) == FloatingRect(5.0, 3.0, 0.0, 0.0)

    def test_fixed_placement_rejects_anchor_and_resolve(self):
        with pytest.raises(ValueError):
            OverlayPlacement(anchor=Text("a"), fixed=True)
        with pytest.raises(RuntimeError):
            OverlayPlacement(anchor=None, fixed=True).resolve((200, 150), (800, 600))


class TestMaximizeAndRestore:
    def _button(self, floating, maximum=False):
        return floating._maximize_button if maximum else floating._button

    def _button_center(self, floating, button):
        return (
            int(floating.offset_x + button.offset_x + button.width / 2.0),
            int(floating.offset_y + button.offset_y + button.height / 2.0),
        )

    def test_defaults_are_configurable_and_initialized(self):
        floating = FloatingWindow()
        assert floating.maximizable is True and floating.double_click_maximize is True
        assert floating.maximized is False
        assert floating._maximize_button is not None and floating._button is not None
        custom = FloatingWindow(maximizable=False, double_click_maximize=False)
        assert custom.maximizable is False and custom.double_click_maximize is False
        assert custom._maximize_button is None

    def test_maximize_and_restore_programmatically_preserve_bounds_and_notify(self, headless_runner):
        changes = []
        f = FloatingWindow(
            title="T", open=True, bounds=(50, 60, 300, 180),
            min_width=260, max_width=340, min_height=180, max_height=220,
            on_geometry_change=lambda *rect: changes.append(rect),
        )
        win, runner = _window(headless_runner, f)
        assert not f.maximized and f.geometry == (50.0, 60.0, 300.0, 180.0)
        f.maximize()
        assert f.maximized
        # 最大化覆盖宿主可用区域（四周保留 margin），可用区域超过用户 max_* 约束。
        assert f.geometry == (8.0, 8.0, 784.0, 584.0)
        assert (f.offset_x, f.offset_y, f.width, f.height) == f.geometry
        assert changes == [(8.0, 8.0, 784.0, 584.0)]
        assert f.bounds == (50.0, 60.0, 300.0, 180.0)
        assert win.overlays == (f,) and not f._motion.is_animating
        runner.pump_frame()
        assert (f.width, f.height) == (784.0, 584.0)
        assert f.child is None and f._content_rect()[2] > 300.0
        f.maximize()  # idempotent
        assert changes == [(8.0, 8.0, 784.0, 584.0)]
        f.restore()
        assert not f.maximized and f.geometry == (50.0, 60.0, 300.0, 180.0)
        assert f.bounds == (50.0, 60.0, 300.0, 180.0)
        assert changes == [(8.0, 8.0, 784.0, 584.0), (50.0, 60.0, 300.0, 180.0)]
        runner.pump_frame()
        assert (f.offset_x, f.offset_y, f.width, f.height) == f.geometry
        f.restore()  # idempotent
        assert len(changes) == 2

    def test_maximize_with_centered_intent_restores_center(self, headless_runner):
        f = FloatingWindow(open=True)
        win, runner = _window(headless_runner, f)
        assert f.geometry == (160.0, 140.0, 480.0, 320.0)
        f.maximize()
        runner.pump_frame()
        assert f.geometry == (8.0, 8.0, 784.0, 584.0) and f.bounds == (None, None, None, None)
        f.restore()
        assert f.geometry == (160.0, 140.0, 480.0, 320.0)
        f.maximize()
        runner.resize(520, 430)
        runner.pump_frame()
        assert f.maximized and f.geometry == (8.0, 8.0, 504.0, 414.0)
        runner.resize(800, 600)
        runner.pump_frame()
        # 宿主缩小不会把最大化布局写回 bounds；空间恢复后仍是最大化。
        assert f.maximized and f.geometry == (8.0, 8.0, 784.0, 584.0)
        f.restore()
        assert f.geometry == (160.0, 140.0, 480.0, 320.0)

    def test_restore_after_host_shrink_preserves_user_intent(self, headless_runner):
        f = FloatingWindow(open=True, bounds=(64, 72, 440, 300), min_width=180, min_height=120)
        win, runner = _window(headless_runner, f)
        f.maximize()
        runner.pump_frame()
        runner.resize(260, 210)
        runner.pump_frame()
        assert f.geometry == (8.0, 8.0, 244.0, 194.0)
        f.restore()
        runner.pump_frame()
        assert f.geometry == (8.0, 8.0, 244.0, 194.0)
        assert f.bounds == (64.0, 72.0, 440.0, 300.0)
        runner.resize(800, 600)
        runner.pump_frame()
        assert f.geometry == (64.0, 72.0, 440.0, 300.0)

    def test_margin_and_dpi_use_logical_geometry(self, headless_runner):
        f = FloatingWindow(open=True, bounds=(50, 60, 300, 180), margin=20)
        win, runner = _window(headless_runner, f)
        f.maximize()
        assert f.geometry == (20.0, 20.0, 760.0, 560.0)
        runner.set_dpi_scale(1.5)
        runner.pump_frame()
        assert f.geometry == (20.0, 20.0, 760.0, 560.0)
        assert (win.width, win.height) == (800, 600)
        f.restore()
        assert f.geometry == (50.0, 60.0, 300.0, 180.0)

    def test_geometry_change_refits_content_and_hits_after_maximize(self, headless_runner):
        body = Button(text="B")
        footer = Input(placeholder="F")
        f = FloatingWindow(title="T", child=body, footer=footer, open=True, bounds=(60, 70, 320, 220))
        win, runner = _window(headless_runner, f)
        f.maximize()
        runner.pump_frame()
        assert f.geometry == (8.0, 8.0, 784.0, 584.0)
        assert f._content_rect()[2] == f.width - 2.0 * f.effective_padding > 320.0
        assert footer.width > 100.0 and footer.width <= f.effective_max_width
        assert footer.offset_x + footer.width <= f._content_rect()[2] + f.effective_padding
        assert win.find_component_at(int(f.offset_x + footer.offset_x + footer.width - 2), int(f.offset_y + footer.offset_y + 4)) is footer
        assert runner.pump_frame().texts().count("T") == 1
        f.restore()
        runner.pump_frame()
        assert f.geometry == (60.0, 70.0, 320.0, 220.0)
        assert (body.offset_x, body.offset_y) == (16.0, 44.0)

    def test_button_clicks_toggle_and_update_icon(self, headless_runner):
        from tiny_gui.ui.display.icons import Block, Border
        f = FloatingWindow(title="T", open=True, bounds=(50, 60, 300, 180))
        win, runner = _window(headless_runner, f)
        button = self._button(f, maximum=True)
        assert button is not None and button._icon.svg == Border(size=16).svg
        x, y = self._button_center(f, button)
        runner.click(x, y)
        assert f.maximized and f.geometry == (8.0, 8.0, 784.0, 584.0)
        assert button._icon.svg == Block(size=16).svg
        runner.pump_frame()
        x, y = self._button_center(f, button)
        assert win.find_component_at(x, y) is button
        runner.click(x, y)
        assert not f.maximized and f.geometry == (50.0, 60.0, 300.0, 180.0)
        assert button._icon.svg == Border(size=16).svg
        runner.pump_frame()
        assert f._maximize_button is button and button._icon.svg == Border(size=16).svg

    def test_hover_cursor_is_not_overwritten_by_shell_handoff(self, headless_runner):
        inp = Input(placeholder="type")
        btn = Button(text="OK")
        f = FloatingWindow(title="T", child=Column(children=[inp, btn]), open=True, bounds=(60, 60, 320, 200))
        win, runner = _window(headless_runner, f)
        ix, iy = inp.get_absolute_position()
        bx, by = btn.get_absolute_position()
        assert (int(f.offset_x + 4), int(f.offset_y + 20)) == (64, 80)
        runner.move_mouse(100, 75)
        assert runner.headless_window._cursor is CursorType.MOVE
        # 从拖动手柄直接进入子控件：ENTER 设置的手型 / I 型光标不能被外壳的捕获清理覆盖。
        runner.move_mouse(int(ix + 20), int(iy + 10))
        assert inp._hovered and runner.headless_window._cursor is CursorType.IBEAM
        runner.move_mouse(int(ix + 30), int(iy + 12))
        assert runner.headless_window._cursor is CursorType.IBEAM
        runner.move_mouse(int(bx + 10), int(by + 10))
        assert btn._hovered and runner.headless_window._cursor is CursorType.HAND
        runner.move_mouse(100, 75)
        assert runner.headless_window._cursor is CursorType.MOVE and f._hover_cursor is CursorType.MOVE
        runner.move_mouse(int(ix + 20), int(iy + 10))
        assert runner.headless_window._cursor is CursorType.IBEAM
        # 离开控件进入普通正文是箭头，不是旧拖动光标；再进入标题恢复移动光标。
        runner.move_mouse(100, 200)
        assert runner.headless_window._cursor is CursorType.ARROW
        runner.move_mouse(100, 75)
        assert runner.headless_window._cursor is CursorType.MOVE
        f.maximize()
        runner.pump_frame()
        # 最大化时按钮仍为手型，空白控件栏与边缘不再提示移动 / 缩放。
        max_btn = f._maximize_button
        assert max_btn is not None
        x, y = self._button_center(f, max_btn)
        runner.move_mouse(x, y)
        assert runner.headless_window._cursor is CursorType.HAND
        runner.move_mouse(250, 30)
        assert runner.headless_window._cursor is CursorType.ARROW
        runner.move_mouse(10, 10)
        assert runner.headless_window._cursor is CursorType.ARROW

    def test_maximize_button_hover_and_cursor_follow_relocated_button(self, headless_runner):
        f = FloatingWindow(title="T", open=True, bounds=(50, 60, 300, 180))
        win, runner = _window(headless_runner, f)
        button = f._maximize_button
        assert button is not None
        x, y = self._button_center(f, button)
        runner.move_mouse(x, y)
        assert button._hovered and runner.headless_window._cursor is CursorType.HAND
        runner.click(x, y)
        assert f.maximized and not button._hovered and runner.headless_window._cursor is CursorType.ARROW
        # 同坐标的真实指针移动必须重新命中并点亮已迁移的同一按钮（悬停追踪不能按
        # 对象身份短路成“还在同一组件”，否则新位置没有 ENTER、始终没有手型）。
        nx, ny = self._button_center(f, button)
        assert (nx, ny) != (x, y)
        assert win.find_component_at(nx, ny) is button
        runner.move_mouse(nx, ny)
        assert button._hovered and runner.headless_window._cursor is CursorType.HAND
        runner.click(nx, ny)
        assert not f.maximized and not button._hovered and runner.headless_window._cursor is CursorType.ARROW
        rx, ry = self._button_center(f, button)
        assert (rx, ry) == (x, y)
        runner.move_mouse(rx, ry)
        assert button._hovered and runner.headless_window._cursor is CursorType.HAND
        # 键盘激活后指针仍悬停在同一位置：按钮保持可用，下一次真实移动仍可命中它。
        button.request_focus()
        runner.press_key(13)
        assert f.maximized and runner.headless_window._cursor is CursorType.ARROW
        runner.move_mouse(*self._button_center(f, button))
        assert button._hovered and runner.headless_window._cursor is CursorType.HAND

    def test_title_double_click_toggles_without_moving_and_keeps_drag_and_click(self, headless_runner):
        f = FloatingWindow(title="T", open=True, bounds=(50, 60, 300, 180))
        win, runner = _window(headless_runner, f)
        runner.move_mouse(100, 75)
        assert runner.headless_window._cursor is CursorType.MOVE
        runner.double_click(100, 75)
        assert f.maximized and f.geometry == (8.0, 8.0, 784.0, 584.0)
        assert not f.is_moving and win.focus_manager.get_mouse_capture() is None
        # 标题栏双击已消费：不冒泡给父容器的便捷回调。
        parent_hits = []
        f.on_double_click = lambda event: parent_hits.append(event)
        runner.move_mouse(60, 20)
        runner.pump_frame()
        runner.double_click(60, 20)
        assert not f.maximized and f.geometry == (50.0, 60.0, 300.0, 180.0)
        assert parent_hits == []
        f.on_double_click = None
        runner.pump_frame()
        # 切换到最大化后标题栏位于新几何的顶部；快速再次双击当前可见标题栏仍独立生效，
        # 不因上一组双击的合成计数残留而被误吞成三击。
        # 这里指针按真实操作移动到当前可见的标题栏位置：先最大化后的顶部，再还原后的标题栏。
        for expected in (True, False, True, False):
            # 切到最大化后，空白控制栏随新几何移动到宿主顶部；还原时原位置重新可见。
            # 指针每次移到当前实际可见的控制栏内再双击。
            x, y = (100, 30) if f.maximized else (100, 75)
            assert win.find_component_at(x, y) is f
            runner.move_mouse(x, y)
            runner.double_click(x, y)
            assert f.maximized is expected and f.geometry == ((8.0, 8.0, 784.0, 584.0) if expected else (50.0, 60.0, 300.0, 180.0))
            runner.pump_frame()
        # 单个 click 不会最大化；真正的拖动仍更新几何，结束后双击语义不受影响。
        runner.click(100, 75)
        assert not f.maximized
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 100, 75)
        runner.move_mouse(125, 95)
        assert f.is_moving and f.geometry == (75.0, 80.0, 300.0, 180.0)
        runner.dispatch_mouse(EventType.MOUSE_UP, 125, 95)
        assert not f.maximized and f.geometry == (75.0, 80.0, 300.0, 180.0)
        runner.pump_frame()
        runner.move_mouse(100, 100)
        runner.double_click(100, 100)
        assert f.maximized and f.geometry == (8.0, 8.0, 784.0, 584.0)
        runner.pump_frame()
        runner.move_mouse(100, 28)
        runner.double_click(100, 28)
        assert not f.maximized and f.geometry == (75.0, 80.0, 300.0, 180.0)

    def test_button_and_double_click_are_independently_configurable(self, headless_runner):
        button_only = FloatingWindow(title="B", open=True, bounds=(50, 60, 300, 180), double_click_maximize=False)
        win, runner = _window(headless_runner, button_only)
        runner.move_mouse(100, 75)
        runner.double_click(100, 75)
        assert not button_only.maximized and button_only.geometry == (50.0, 60.0, 300.0, 180.0)
        button = self._button(button_only, maximum=True)
        assert button is not None
        runner.move_mouse(*self._button_center(button_only, button))
        runner.click(*self._button_center(button_only, button))
        assert button_only.maximized
        runner.move_mouse(100, 28)
        runner.double_click(100, 28)
        assert button_only.maximized
        button_only.toggle_maximize()
        assert not button_only.maximized

        dbl_only = FloatingWindow(title="D", open=True, bounds=(50, 60, 300, 180), maximizable=False)
        win2, runner2 = _window(headless_runner, dbl_only)
        assert dbl_only._maximize_button is None and dbl_only._button is not None
        assert not dbl_only.maximizable and dbl_only.double_click_maximize is True
        with pytest.raises(AttributeError):
            dbl_only.maximized = True  # type: ignore[misc]
        # maximizable=False 关闭功能：按钮隐藏，双击与程序化调用都不可最大化。
        dbl_only.maximize()
        dbl_only.toggle_maximize()
        assert not dbl_only.maximized and dbl_only.geometry == (50.0, 60.0, 300.0, 180.0)
        runner2.pump_frame()
        runner2.move_mouse(100, 75)
        runner2.double_click(100, 75)
        assert not dbl_only.maximized
        dbl_only.restore()  # idempotent while already normal
        assert not dbl_only.maximized
        assert bool(dbl_only.maximizable) is False and bool(dbl_only.double_click_maximize) is True

    def test_runtime_configuration_and_closable_interaction(self, headless_runner):
        extra = Button(text="E")
        f = FloatingWindow(title="T", extra=extra, open=True, bounds=(20, 60, 420, 180))
        win, runner = _window(headless_runner, f)
        mx_rect, close_rect = f._maximize_button_rect(), f._close_button_rect()
        assert mx_rect[0] + mx_rect[2] < close_rect[0] and extra.offset_x + extra.width <= mx_rect[0]
        assert f._maximize_button.width == 32.0 and extra.offset_x > 0.0
        f.double_click_maximize = False
        runner.pump_frame()
        runner.move_mouse(100, 75)
        runner.double_click(100, 75)
        assert not f.maximized
        f.double_click_maximize = True
        runner.pump_frame()
        runner.move_mouse(100, 75)
        runner.double_click(100, 75)
        assert f.maximized
        f.maximizable = False
        runner.pump_frame()
        # 关闭功能：隐藏按钮并先还原已最大化窗口；此后双击也不再切换。
        assert not f.maximized and f._maximize_button is None and f.geometry == (20.0, 60.0, 420.0, 180.0)
        runner.move_mouse(100, 75)
        runner.double_click(100, 75)
        assert not f.maximized
        f.maximize()
        f.toggle_maximize()
        assert not f.maximized
        f.maximizable = True
        f.double_click_maximize = False
        runner.pump_frame()
        assert f._maximize_button is not None
        runner.move_mouse(100, 75)
        runner.double_click(100, 75)
        assert not f.maximized
        # 双击关闭时，按钮本身仍可切换；再点还原。
        button = f._maximize_button
        runner.move_mouse(*self._button_center(f, button))
        runner.click(*self._button_center(f, button))
        assert f.maximized and f.geometry == (8.0, 8.0, 784.0, 584.0)
        runner.pump_frame()
        f.maximizable = False
        removed = f._maximize_button
        assert removed is None
        runner.pump_frame()
        assert f._maximize_button is None
        assert f._button in win.focus_manager.focus_order()
        f.maximizable = True
        runner.pump_frame()
        button = f._maximize_button
        assert button is not None and button in win.focus_manager.focus_order()
        runner.move_mouse(*self._button_center(f, button))
        runner.click(*self._button_center(f, button))
        assert f.maximized and f.geometry == (8.0, 8.0, 784.0, 584.0)
        runner.pump_frame()
        # 运行期关闭最大化：先还原已最大化窗口，再移除按钮并同步注销焦点注册。
        f.maximizable = False
        assert not f.maximized and f._maximize_button is None and f.geometry == (20.0, 60.0, 420.0, 180.0)
        assert button not in win.focus_manager.focus_order()
        assert f._button is not None and f._button in win.focus_manager.focus_order()
        runner.pump_frame()
        assert f._maximize_button is None and not f.maximized
        f.maximizable = True
        runner.pump_frame()
        rebuilt = f._maximize_button
        assert rebuilt is not None and rebuilt is not button
        assert rebuilt in win.focus_manager.focus_order()
        assert rebuilt._icon.svg == button._icon.svg
        # 双击仍关闭时按钮可最大化 / 还原；程序化切换同样可用。
        runner.move_mouse(*self._button_center(f, rebuilt))
        runner.click(*self._button_center(f, rebuilt))
        assert f.maximized and f.geometry == (8.0, 8.0, 784.0, 584.0)
        runner.move_mouse(*self._button_center(f, rebuilt))
        runner.click(*self._button_center(f, rebuilt))
        assert not f.maximized and f.geometry == (20.0, 60.0, 420.0, 180.0)
        f.toggle_maximize()
        assert f.maximized and f.geometry == (8.0, 8.0, 784.0, 584.0)
        f.maximize()  # already maximized: no change and no extra callback
        f.restore()
        assert not f.maximized and f.geometry == (20.0, 60.0, 420.0, 180.0)
        # 关闭按钮仍是最右端且单独生效；关闭件隐藏时最大化按钮占据其槽位。
        f.closable = False
        runner.pump_frame()
        assert f._button is None and f._maximize_button is not None
        runner.move_mouse(*self._button_center(f, f._maximize_button))
        runner.click(*self._button_center(f, f._maximize_button))
        assert f.maximized
        runner.pump_frame()
        f.closable = True
        runner.pump_frame()
        assert f._button is not None and f._maximize_button is not None
        assert f._maximize_button_rect()[0] > 0.0
        rebuilt_again = f._maximize_button
        runner.move_mouse(*self._button_center(f, rebuilt_again))
        runner.click(*self._button_center(f, rebuilt_again))
        assert not f.maximized

    def test_title_extra_content_and_buttons_do_not_double_click_toggle(self, headless_runner):
        extra_hits = []
        extra = Button(text="E", on_click=lambda event: extra_hits.append(event.mouse.click_count))
        child = Button(text="BODY")
        f = FloatingWindow(title="T", extra=extra, child=child, open=True, bounds=(50, 60, 320, 200))
        win, runner = _window(headless_runner, f)
        for target in (extra, child):
            bx, by = _at(f, target.offset_x + 4, target.offset_y + 4)
            runner.move_mouse(bx, by)
            runner.double_click(bx, by)
            assert not f.maximized and f.geometry == (50.0, 60.0, 320.0, 200.0), target
        assert extra_hits == [1, 1]
        # 空白标题区域：双击切换；按钮上的双击不作为标题栏双击。
        runner.pump_frame()
        runner.move_mouse(100, 80)
        runner.double_click(100, 80)
        assert f.maximized and f.geometry == (8.0, 8.0, 784.0, 584.0)
        runner.pump_frame()
        max_button = f._maximize_button
        assert max_button is not None
        mx, my = self._button_center(f, max_button)
        runner.move_mouse(mx, my)
        runner.click(mx, my)
        assert not f.maximized and f.geometry == (50.0, 60.0, 320.0, 200.0)
        # 快速连点最大化按钮：多次命中按钮的新位置，每次都只切换一次（不丢步、不误触发标题栏）。
        runner.pump_frame()
        for expected in (True, False, True, False):
            b = f._maximize_button
            assert b is not None
            bx, by = self._button_center(f, b)
            runner.move_mouse(bx, by)
            assert win.find_component_at(bx, by) is b
            runner.click(bx, by)
            assert f.maximized is expected
            runner.pump_frame()
        # 双击按钮本身：第一次点击切换，第二次指针已在原坐标的新布局位置（正文区），不切换标题栏。
        b = f._maximize_button
        assert b is not None
        runner.pump_frame()
        bx, by = self._button_center(f, b)
        runner.move_mouse(bx, by)
        assert win.find_component_at(bx, by) is b
        runner.double_click(bx, by)
        assert f.maximized and f.geometry == (8.0, 8.0, 784.0, 584.0)
        # 指针未移动时在按钮的旧位置，已不在按钮/标题栏；下一击也只算新目标第 1 击。
        runner.click(bx, by)
        assert f.maximized
        # 移动指针到当前可见的还原按钮再真实双击，可切换且不误认正文 / 标题栏。
        runner.pump_frame()
        bx, by = self._button_center(f, b)
        runner.move_mouse(bx, by)
        assert win.find_component_at(bx, by) is b
        runner.double_click(bx, by)
        assert not f.maximized and f.geometry == (50.0, 60.0, 320.0, 200.0)

    def test_maximize_preserves_focus_content_and_other_windows(self, headless_runner):
        typed = []
        inp = Input(placeholder="keep", on_change=lambda value: typed.append(value))
        f1 = FloatingWindow(title="ONE", child=inp, open=True, bounds=(40, 70, 320, 190))
        f2 = FloatingWindow(title="TWO", child=Button(text="SECOND"), open=True, bounds=(430, 160, 260, 160))
        win = Window(width=800, height=600)
        win.add_child(Text("PAGE"))
        win.add_child(f1)
        win.add_child(f2)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.move_mouse(100, 130)
        runner.click(100, 130)
        assert inp.focused and win.focus_manager.get_focused() is inp
        before = f2.geometry
        # 用实际最大化按钮触发：输入焦点保持；另一个浮窗的状态 / 位置不受影响。
        button = f1._maximize_button
        assert button is not None
        runner.move_mouse(*self._button_center(f1, button))
        runner.click(*self._button_center(f1, button))
        assert f1.geometry == (8.0, 8.0, 784.0, 584.0) and f1.maximized
        runner.pump_frame()
        assert inp.parent is f1 and inp.focused and win.focus_manager.get_focused() is inp
        inp.value = ""
        runner.dispatch_char("x")
        assert inp.value == "x" and typed == ["x"]
        assert f2.geometry == before and win.overlay_host.contains(f2) and not f2.maximized
        # 本窗口置顶后键盘仍在原输入框；其他浮窗可独立最大化并保持自身还原点。
        assert win.overlays == (f2, f1)
        f2.maximize()
        runner.pump_frame()
        assert f2.geometry == (8.0, 8.0, 784.0, 584.0) and f1.maximized
        f2.restore()
        assert f2.geometry == before and f1.maximized
        # 后出现的另一浮窗未被关闭，仍保留自身状态；它当前被最大化的 f1 覆盖，
        # 因此不要求其按钮可命中；还原 f1 后即可正常悬停 / 交互。
        assert win.overlay_host.contains(f2) and not f2.maximized
        runner.move_mouse(100, 75)
        assert inp._hovered and runner.headless_window._cursor is CursorType.IBEAM
        runner.pump_frame()
        f1.restore()
        assert f1.geometry == (40.0, 70.0, 320.0, 190.0) and inp.value == "x"
        assert f2.geometry == before and not f2.maximized
        runner.pump_frame()
        f2_button = f2.child
        assert isinstance(f2_button, Button)
        runner.move_mouse(*self._button_center(f2, f2_button))
        assert f2_button._hovered and runner.headless_window._cursor is CursorType.HAND

    def test_title_double_click_respects_disabled_movable_resizable(self, headless_runner):
        f = FloatingWindow(title="T", open=True, bounds=(50, 60, 300, 180), movable=False, resizable=False)
        win, runner = _window(headless_runner, f)
        runner.move_mouse(100, 75)
        assert runner.headless_window._cursor is CursorType.ARROW
        runner.double_click(100, 75)
        assert f.maximized and f.geometry == (8.0, 8.0, 784.0, 584.0)
        f.disabled = True
        f.restore()
        assert not f.maximized and f.geometry == (50.0, 60.0, 300.0, 180.0)
        runner.pump_frame()
        runner.move_mouse(100, 75)
        runner.double_click(100, 75)
        assert not f.maximized
        f.disabled = False
        runner.pump_frame()
        runner.move_mouse(100, 75)
        runner.double_click(100, 75)
        assert f.maximized

    def test_maximized_disables_move_and_resize_and_finishes_active_gesture(self, headless_runner):
        f = FloatingWindow(title="T", open=True, bounds=(50, 60, 300, 180), min_width=120, min_height=110)
        win, runner = _window(headless_runner, f)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 100, 75)
        runner.move_mouse(130, 90)
        assert f.is_moving and f.geometry == (80.0, 75.0, 300.0, 180.0)
        f.maximize()
        assert f.maximized and not f.is_moving and win.focus_manager.get_mouse_capture() is None
        assert runner.headless_window._cursor is CursorType.ARROW
        runner.move_mouse(30, 30)
        assert runner.headless_window._cursor is CursorType.ARROW
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 100, 95)
        assert not f.is_moving and not f.is_resizing
        runner.move_mouse(180, 150)
        runner.dispatch_mouse(EventType.MOUSE_UP, 180, 150)
        assert f.geometry == (8.0, 8.0, 784.0, 584.0)
        runner.move_mouse(15, 15)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 15, 15)
        assert not f.is_resizing and win.focus_manager.get_mouse_capture() is None
        runner.move_mouse(100, 100)
        runner.dispatch_mouse(EventType.MOUSE_UP, 100, 100)
        assert f.geometry == (8.0, 8.0, 784.0, 584.0)
        f.restore()
        runner.pump_frame()
        # 还原后控制栏内部恢复移动光标（边缘缩放带优先命中）。
        runner.move_mouse(120, 100)
        assert runner.headless_window._cursor is CursorType.MOVE

    def test_maximize_button_focus_hover_keyboard_disable(self, headless_runner):
        f = FloatingWindow(title="T", open=True, bounds=(50, 60, 300, 180))
        win, runner = _window(headless_runner, f)
        button = self._button(f, maximum=True)
        assert button is not None and button not in [win.focus_manager.get_focused()]
        x, y = self._button_center(f, button)
        runner.move_mouse(x, y)
        assert button._hovered and runner.headless_window._cursor is CursorType.HAND
        runner.click(x, y)
        assert f.maximized
        f.disabled = True
        assert not button._hovered and not button._pressed and runner.headless_window._cursor is CursorType.ARROW
        f.disabled = False
        runner.pump_frame()
        x2, y2 = self._button_center(f, button)
        runner.move_mouse(100, 28)
        runner.move_mouse(x2, y2)
        assert button._hovered and runner.headless_window._cursor is CursorType.HAND
        button.request_focus()
        assert win.focus_manager.get_focused() is button
        runner.press_key(13)  # Enter restores
        assert not f.maximized
        runner.press_key(32)  # Space maximizes
        assert f.maximized
        runner.press_key(27)  # ESC still closes when focus inside
        assert not f.visible
        f.show()
        runner.pump_frame()
        assert f.visible and f.maximized and f.geometry == (8.0, 8.0, 784.0, 584.0)

    def test_hide_show_retains_maximized_and_explicit_bounds_exits(self, headless_runner):
        moved = []
        f = FloatingWindow(title="T", open=True, bounds=(50, 60, 300, 180), on_geometry_change=lambda *rect: moved.append(rect))
        win, runner = _window(headless_runner, f)
        f.maximize()
        assert moved == [(8.0, 8.0, 784.0, 584.0)]
        f.hide()
        assert f.maximized and not f.visible
        f.show()
        runner.pump_frame()
        assert f.maximized and f.geometry == (8.0, 8.0, 784.0, 584.0)
        assert moved == [(8.0, 8.0, 784.0, 584.0)]
        f.bounds = (80, 90, 340, 200)
        assert not f.maximized and f.geometry == (80.0, 90.0, 340.0, 200.0)
        assert moved == [(8.0, 8.0, 784.0, 584.0), (80.0, 90.0, 340.0, 200.0)]
        f.maximize()
        runner.pump_frame()
        f.bounds = (80, 90, 340, 200)  # same as saved intent still exits maximized
        assert not f.maximized and f.geometry == (80.0, 90.0, 340.0, 200.0)
        assert f.bounds == (80.0, 90.0, 340.0, 200.0)

    def test_maximize_works_when_not_yet_adopted_and_uses_theme_margin(self, headless_runner, restore_theme):
        name = "_test_floating_maximize_theme"
        theme_manager.register(Theme(SeedTokens(
            name=name,
            components={"FloatingWindow": {"margin": 24}},
        )))
        f = FloatingWindow(title="T", open=True, bounds=(50, 60, 300, 180))
        # 在挂载 / 采用之前也能切换；实际几何由首次布局按当前主题解析。
        f.maximize()
        assert f.maximized
        theme_manager.set_theme(name)
        win, runner = _window(headless_runner, f)
        assert f.geometry == (24.0, 24.0, 752.0, 552.0)
        f.restore()
        assert f.geometry == (50.0, 60.0, 300.0, 180.0)

    def test_maximized_geometry_is_logical_and_windows_only_not_native(self, headless_runner):
        f = FloatingWindow(title="T", open=True, bounds=(50, 60, 300, 180))
        win, runner = _window(headless_runner, f)
        f.maximize()
        runner.pump_frame()
        assert not runner.headless_window.is_maximized()
        assert not win.is_maximized()
        # 最大化不改写原生窗口尺寸，也不新增第二个浮层条目或原生弹出窗口。
        assert len(win.overlays) == 1
        assert "maximize" not in [c.get("method") for c in runner.headless_window.calls]

    def test_theme_override_colors_and_geometry_of_controls_live(self, headless_runner, restore_theme):
        from tiny_gui.core import Color
        from tiny_gui.ui._component_tokens import COLOR_SCHEMAS
        name = "_test_floating_control_theme"
        colors = {}
        for key in COLOR_SCHEMAS["FloatingWindow"]:
            colors[key] = "#123456" if "control" in key else "#654321"
        theme_manager.register(Theme(SeedTokens(
            name=name,
            components={"FloatingWindow": {**colors, "close_box_size": 36, "close_size": 18, "close_gap": 12}},
        )))
        f = FloatingWindow(title="T", open=True, bounds=(50, 60, 360, 180))
        win, runner = _window(headless_runner, f)
        theme_manager.set_theme(name)
        runner.pump_frame()
        control = f._maximize_button
        assert control is not None and control.width == 36.0 and control.size == 18.0
        assert control.color == Color.from_hex("#123456")
        assert control.hover_color == Color.from_hex("#123456")
        assert control.active_color == Color.from_hex("#123456")
        assert control.hover_background == Color.from_hex("#123456")
        assert control.active_background == Color.from_hex("#123456")
        # The maximize button stays adjacent left of the close button, with extra ending before it.
        assert f._maximize_button_rect() == (360.0 - 12.0 - 36.0 * 2.0 - 12.0, (44.0 - 36.0) / 2.0, 36.0)
        assert control.offset_x == f._maximize_button_rect()[0]
        # Restore a clean light theme before later tests need a known palette.
        theme_manager.set_theme("light")
