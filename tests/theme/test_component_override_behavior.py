"""本轮新增或校正的组件 token 行为回归。

断言落在首选尺寸、布局矩形、最终绘制调用或 paint_bounds；不把
“resolver 能返回覆盖值”或“映射目标 key 存在”当作 token 已正确消费。
"""

from __future__ import annotations

import itertools
from typing import Any, Dict, List, Optional

import pytest

from tiny_gui.core import Color
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import (
    Badge,
    BoxConstraints,
    Button,
    Descriptions,
    DescriptionsItem,
    Input,
    InputNumber,
    Rate,
    Switch,
    Timeline,
)
from tiny_gui.ui._component_tokens import button_colors
from tiny_gui.ui.display.timeline import TimelineItem

from ..ui.display._spy_context import SpyContext

_seq = itertools.count()


@pytest.fixture
def switch_theme():
    original = theme_manager.current_theme.name

    def make(components: Optional[Dict[str, Any]] = None, **kwargs: Any) -> Theme:
        name = f"_token_behavior_{next(_seq)}"
        theme = Theme(SeedTokens(name=name, components=components, **kwargs))
        theme_manager.register(theme)
        theme_manager.set_theme(name)
        return theme

    yield make
    theme_manager.set_theme(original)


@pytest.fixture(autouse=True)
def _reset_motion():
    from tiny_gui.ui.motion import reset_motion_state

    reset_motion_state()
    yield
    reset_motion_state()


def _fill(theme: Theme, value: str) -> Color:
    return Color.from_hex(value)


def _draw(component: Any) -> SpyContext:
    ctx = SpyContext()
    component.render(ctx)
    return ctx


def _rects(ctx: SpyContext) -> List[Dict[str, Any]]:
    return [c for c in ctx.calls if c["method"] == "draw_rectangle"]


def _texts(ctx: SpyContext) -> List[Dict[str, Any]]:
    return [c for c in ctx.calls if c["method"] == "draw_text"]


def test_input_hover_active_background_priority_draw_and_theme_switch(switch_theme):
    light = switch_theme({"Input": {
        "bg": "#111111", "hover_bg": "#222222", "active_bg": "#333333",
        "border": "#444444", "border_hover": "#555555", "border_focus": "#666666",
        "text": "#777777",
    }})
    dark = switch_theme({"Input": {
        "bg": "#AAAAAA", "active_bg": "#BBBBBB", "border": "#CCCCCC",
        "text": "#DDDDDD",
    }})
    inp = Input(value="x")
    inp.layout(BoxConstraints.loose(200, 40))
    theme_manager.set_theme(light.name)
    cases = [
        (0.0, 0.0, "#111111", "#444444"),
        (1.0, 0.0, "#222222", "#555555"),
        (1.0, 1.0, "#333333", "#666666"),
        (0.0, 1.0, "#333333", "#666666"),
    ]
    for hover, focus, expected_bg, expected_border in cases:
        inp._hover_progress.snap_to(hover)
        inp._focus_progress.snap_to(focus)
        ctx = _draw(inp)
        rect = _rects(ctx)[-1]
        assert rect["fill"] == _fill(light, expected_bg), (hover, focus)
        assert rect["border"] == _fill(light, expected_border), (hover, focus)
        assert _texts(ctx)[0]["color"] == _fill(light, "#777777")

    # Switching to a theme that sets its own defaults must not keep stale tokens.
    theme_manager.set_theme(dark.name)
    inp._hover_progress.snap_to(1.0)
    inp._focus_progress.snap_to(1.0)
    ctx = _draw(inp)
    assert _rects(ctx)[-1]["fill"] == _fill(dark, "#BBBBBB")
    # Removing the override returns the derived default activeBg (= bg_container).
    plain = switch_theme()
    inp._hover_progress.snap_to(1.0)
    inp._focus_progress.snap_to(1.0)
    ctx = _draw(inp)
    assert _rects(ctx)[-1]["fill"] == plain.bg_container


def test_button_solid_text_roles_optional_none_and_non_solid_isolation(switch_theme):
    first = switch_theme({"Button": {
        "solid_text_color": "#111111", "primary_solid_text_color": "#222222",
        "danger_solid_text_color": "#333333", "text": "#444444",
        "bg": "#555555", "border": "#666666",
    }})
    for role, expected in (("default", "#111111"), ("primary", "#222222"), ("danger", "#333333")):
        assert button_colors(first, role, "solid").text == _fill(first, expected)
        # Hover / active keep the role text; disabled keeps the existing disabled text semantic.
        for state in ("hover", "active"):
            assert button_colors(first, role, "solid", state=state).text == _fill(first, expected)
    # Existing semantic: primary role solid disabled keeps its role text.
    outlined = button_colors(first, "default", "outlined")
    assert outlined.text == _fill(first, "#444444")
    assert button_colors(first, "default", "outlined", state="hover").text == first.primary_hover
    assert button_colors(first, "danger", "filled").text == _fill(first, "#444444")
    ctx = _draw(Button(text="P", type="primary"))
    dark_theme = switch_theme({"Button": {
        "solid_text_color": "#123456", "primary_solid_text_color": "#654321",
        "danger_solid_text_color": "#ABCDEF",
    }})
    ctx = _draw(Button(text="P", type="primary"))
    assert _texts(ctx)[0]["color"] == _fill(dark_theme, "#654321")
    assert button_colors(dark_theme, "default", "solid").text == _fill(dark_theme, "#123456")
    assert button_colors(dark_theme, "danger", "solid").text == _fill(dark_theme, "#ABCDEF")

    reset = switch_theme({"Button": {
        "solid_text_color": None, "primary_solid_text_color": None,
        "danger_solid_text_color": "#A12345", "link_hover_bg": None,
    }})
    assert reset.components["Button"]["solid_text_color"] is None
    assert button_colors(reset, "default", "solid").text == reset.text
    assert button_colors(reset, "primary", "solid").text == reset.text_light_solid
    assert button_colors(reset, "danger", "solid").text == _fill(reset, "#A12345")
    assert button_colors(reset, "primary", "link", state="hover").bg is None


def test_timeline_size_border_and_color_overrides_reach_layout_and_draw(switch_theme):
    base = Timeline(items=[
        TimelineItem(title="a", content="body", timestamp="t"),
        TimelineItem(title="b"),
    ])
    base_h = base.get_preferred_size()[1]
    theme = switch_theme({"Timeline": {
        "item_padding_bottom": 10, "dot_border_width": 2,
        "tail": "#112233", "line_width": 3, "dot": "#AABBCC", "dot_radius": 11,
    }})
    changed = Timeline(items=[
        TimelineItem(title="a", content="body", timestamp="t"),
        TimelineItem(title="b"),
    ])
    changed_h = changed.get_preferred_size()[1]
    assert changed_h > base_h
    changed.layout(BoxConstraints.loose(500, 500))
    ctx = _draw(changed)
    lines = [c for c in ctx.calls if c["method"] == "draw_line"]
    assert lines and lines[0]["color"] == _fill(theme, "#112233") and lines[0]["width"] == 3
    ellipses = [c["rect"] for c in ctx.calls if c["method"] == "draw_ellipse"]
    assert len(ellipses) == 4
    outer, inner = ellipses[:2]
    assert outer.width == pytest.approx(22.0)
    assert inner.width == pytest.approx(18.0)


@pytest.mark.parametrize("border_width, inner_diameter", [(0, None), (1, 22 - 2), (2, 22 - 4), (6, 22 - 12), (99, 0.0)])
def test_timeline_dot_border_bounds_do_not_go_negative(switch_theme, border_width, inner_diameter):
    theme = switch_theme({"Timeline": {
        "dot_radius": 11, "dot_border_width": border_width,
        "dot": "#123456", "tail": "#ABCDEF",
    }})
    timeline = Timeline(items=[TimelineItem(title="only")])
    timeline.layout(BoxConstraints.loose(500, 500))
    ctx = _draw(timeline)
    ellipses = [c["rect"] for c in ctx.calls if c["method"] == "draw_ellipse"]
    if inner_diameter is None:
        assert len(ellipses) == 1
        assert ellipses[0].width == pytest.approx(22.0)
    else:
        assert len(ellipses) == 2
        outer, inner = ellipses
        assert outer.width == pytest.approx(22.0)
        assert inner.width == pytest.approx(inner_diameter)
        assert inner.width >= 0.0
        assert inner.height == pytest.approx(inner_diameter)
        if inner_diameter == 0.0:
            # Outer remains visible, using tail color when the inner core disappears.
            assert [c["fill"] for c in ctx.calls if c["method"] == "draw_ellipse"][0] == _fill(theme, "#ABCDEF")


def test_descriptions_spacing_title_bg_overrides_reach_preferred_size_and_paint(switch_theme):
    first_theme = switch_theme({"Descriptions": {
        "title_margin_bottom": 31, "item_padding_bottom": 19, "label_gap": 27,
        "label_bg": "#123456",
    }})
    d = Descriptions(title="T", bordered=True, layout="vertical",
                     items=[DescriptionsItem(key="a", label="L", children="C")])
    pref = d.get_preferred_size()
    d.layout(BoxConstraints.loose(400, 500))
    ctx = _draw(d)
    title = next(c for c in _texts(ctx) if c["text"] == "T")
    label = next(c for c in _texts(ctx) if c["text"] == "L:")
    content = next(c for c in _texts(ctx) if c["text"] == "C")
    # Descendants store offsets relative to the component root; SpyContext records local command
    # rects only when painted directly by their parent. Derive positions from layout bounds.
    title_y = d._title_text.offset_y
    label_widget = d._cells[0]["label"]
    content_widget = d._cells[0]["content"]
    label_y = label_widget.offset_y
    content_y = content_widget.offset_y
    assert title["rect"].y == 0.0 and label["rect"].y == 0.0
    assert title_y == 0.0
    label_top = d._title_text.height + 31
    assert label_y >= label_top
    assert content_y - (label_y + label_widget.height) == pytest.approx(19)
    assert pref[1] >= content_y + content["font"].size
    assert _fill(first_theme, "#123456") in [c["fill"] for c in _rects(ctx)]
    h = Descriptions(items=[DescriptionsItem(key="a", label="L", children="C")])
    h.layout(BoxConstraints.loose(400, 500))
    ctx = _draw(h)
    lw = h._cells[0]["label"]
    cw = h._cells[0]["content"]
    assert cw.offset_x - (lw.offset_x + lw.width) == pytest.approx(27)


def test_switch_geometry_paint_and_handle_shadow_partial(switch_theme):
    theme = switch_theme({"Switch": {
        "width": 51, "height": 27, "thumb_size": 22, "track_padding": 3,
        "thumb": "#F1F2F3", "track_checked": "#123456", "handle_shadow": "#AA2233",
    }})
    sw = Switch(checked=True)
    sw.layout(BoxConstraints.loose(300, 100))
    assert (sw.width, sw.height, sw.effective_thumb_size) == (51.0, 27.0, 22)
    ctx = _draw(sw)
    rects = _rects(ctx)
    track = rects[0]
    assert track["fill"] == _fill(theme, "#123456") and track["rect"].width == 51
    # Shadow is painted with the override color (partial token: offsets/blur stay theme-derived).
    ellipses = [c for c in ctx.calls if c["method"] == "draw_ellipse"]
    assert len(ellipses) == 4
    # Shadow layers are intentionally alpha-divided to avoid stacking to opaque; RGB must match override.
    assert all((c["fill"].r, c["fill"].g, c["fill"].b) == (0xAA, 0x22, 0x33) for c in ellipses)
    thumb = rects[-1]
    assert thumb["fill"] == _fill(theme, "#F1F2F3")
    assert thumb["rect"].x == pytest.approx(51 - 3 - 22)
    assert thumb["rect"].y == pytest.approx((27 - 27) / 2 + 3)
    # A no-override theme restores the theme shadow color instead of keeping the override.
    plain = switch_theme()
    ctx = _draw(sw)
    default_layers = [c["fill"] for c in ctx.calls if c["method"] == "draw_ellipse"]
    assert len(default_layers) == 4
    assert all((c.r, c.g, c.b) == (plain.shadow_light_color.r, plain.shadow_light_color.g, plain.shadow_light_color.b) for c in default_layers)


def test_rate_geometry_draw_and_bounds_with_all_token_overrides(switch_theme):
    theme = switch_theme({"Rate": {
        "star_size": 28, "star": "#123456", "hover_scale_percent": 200, "gap": 11,
    }})
    rate = Rate(value=2, count=3)
    assert rate.get_preferred_size() == (3 * (28 + 11) - 11, 28.0)
    assert rate.layout(BoxConstraints.loose(500, 500)) == (106.0, 28.0)
    ctx = _draw(rate)
    assert [c["font"].size for c in _texts(ctx)] == [28, 28, 28]
    assert _texts(ctx)[0]["color"] == _fill(theme, "#123456")
    rate._hover_scale.snap_to(1.0)
    rate._hovered_value = 2.0
    ctx = _draw(rate)
    assert [c for c in ctx.calls if c["method"] == "scale"][0]["sx"] == pytest.approx(2.0)
    bx, by, bw, bh = rate.paint_bounds()
    assert bx <= -14.0 and by <= -14.0
    assert bw >= 106.0 + 28.0 - 1e-6


def test_badge_override_sizes_are_independent_and_refresh(switch_theme):
    theme = switch_theme({"Badge": {"dot_size": 22, "status_size": 30, "bg": "#234567", "font_size": 17}})
    status = Badge(status="success", text="")
    status.layout(BoxConstraints.loose(500, 500))
    assert status.get_preferred_size()[1] >= 30.0
    ctx = _draw(status)
    dot = next(c for c in _rects(ctx))
    assert dot["rect"].width == pytest.approx(30.0)
    assert dot["fill"] == theme.success
    count_dot = Badge(dot=True)
    count_dot.layout(BoxConstraints.loose(500, 500))
    ctx = _draw(count_dot)
    ell = next(c for c in ctx.calls if c["method"] == "draw_ellipse")
    assert ell["rect"].width == pytest.approx(22.0)
    assert ell["fill"] == _fill(theme, "#234567")


def test_button_only_icon_metadata_and_no_text_boundaries(switch_theme):
    theme = switch_theme({"Button": {"only_icon_size": 0}})
    from tiny_gui.ui import Icon

    icon = Icon(text="I")
    button = Button(text="", icon=icon)
    button.layout(BoxConstraints.loose(300, 100))
    assert icon.size == theme.font_size_base + 2 == 16
    _draw(button)
    # 0 is a valid explicit Icon size and must not be mistaken for "unspecified".
    icon.size = 0
    button.layout(BoxConstraints.loose(300, 100))
    assert icon._size == 0.0 and icon.size == 0.0
    switch_theme({"Button": {"only_icon_size": 24}})
    button.layout(BoxConstraints.loose(300, 100))
    _draw(button)
    assert icon.size == 0.0
    # Reading size from a non-Icon Component cannot break layout.


def test_input_number_control_and_input_inherited_behavior(switch_theme):
    theme = switch_theme({
        "InputNumber": {"control_width": 188, "stepper_width": 29},
        "Input": {"font_size": 19, "padding_x": 21, "padding_y": 9, "border_hover": "#445566"},
    })
    num = InputNumber(value=7)
    assert num.get_preferred_size()[0] == 188.0
    num.layout(BoxConstraints.loose(300, 100))
    assert num._input.effective_font_size == 19
    assert num._input.effective_padding_x == 21
    assert num._input.effective_padding_y == 9
    num._input._hover_progress.snap_to(1.0)
    num._input._focus_progress.snap_to(1.0)
    ctx = _draw(num)
    assert _rects(ctx)[-1]["fill"] == theme.bg_container
    assert _rects(ctx)[-1]["border"] == theme.primary


def test_input_ring_radius_and_addon_override_behavior(switch_theme):
    theme = switch_theme({"Input": {
        "border_radius": 13, "padding_x": 23, "padding_y": 5, "addon_bg": "#121212",
        "ring_error": "#AA1122", "ring_spread": 7, "ring_alpha": 80, "font_size": 21,
    }})
    inp = Input(placeholder="p", status="error")
    inp.layout(BoxConstraints.loose(250, 100))
    assert inp.effective_font_size == 21
    assert inp.effective_padding_x == 23 and inp.effective_padding_y == 5
    inp._focus_progress.snap_to(1.0)
    ctx = _draw(inp)
    rects = _rects(ctx)
    assert rects[0]["fill"] is not None and rects[0]["fill"].r == _fill(theme, "#AA1122").r
    assert rects[0]["radius"] == pytest.approx(inp.border_radius + 7)


def test_input_optional_none_resets_color_fields(switch_theme):
    first = switch_theme({"Input": {"hover_bg": None, "active_bg": None, "bg": "#123456", "ring_error": None}})
    inp = Input(value="x")
    assert inp._status is None
    inp.layout(BoxConstraints.loose(200, 40))
    inp._hover_progress.snap_to(1.0)
    inp._focus_progress.snap_to(1.0)
    ctx = _draw(inp)
    assert _rects(ctx)[-1]["fill"] == first.bg_container
    # A normalized field still accepts valid literal overrides.
    second = switch_theme({"Input": {"hover_bg": "#AABBCC", "active_bg": "#CCBBAA"}})
    inp._hover_progress.snap_to(1.0)
    inp._focus_progress.snap_to(2.0)
    ctx = _draw(inp)
    assert _rects(ctx)[-1]["fill"] == _fill(second, "#CCBBAA")
