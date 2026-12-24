"""FloatingWindow: in-window non-modal floating panels and their gesture boundaries."""

from unittest.mock import MagicMock

import pytest

from tiny_gui.core import create_signal
from tiny_gui.core.events import EventType
from tiny_gui.platform.window import CursorType
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import Button, FloatingWindow, Input, OverlayPlacement, Row, Text, Window
from tiny_gui.ui.feedback._floating_geometry import (
    RESIZE_EDGES,
    FloatingRect,
    fit_bounds,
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

    def test_fixed_placement_rejects_anchor_and_resolve(self):
        with pytest.raises(ValueError):
            OverlayPlacement(anchor=Text("a"), fixed=True)
        with pytest.raises(RuntimeError):
            OverlayPlacement(anchor=None, fixed=True).resolve((200, 150), (800, 600))
