"""Button icon / block / href 测试。"""

import itertools

import pytest

import tiny_gui.platform as platform_module
from tiny_gui.core import Color
from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.theme import SeedTokens, Theme, theme_manager
from tiny_gui.ui import BoxConstraints, Button, ComponentSize, Icon, Window
from tiny_gui.ui._metrics import icon_metrics
from tiny_gui.ui.display.icons import Search
from tiny_gui.ui.enums import ButtonVariant

_theme_seq = itertools.count()


def _mount(button, width=400, height=160):
    win = Window(title="t", width=width, height=height, children=[button])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


class TestButtonIcon:
    def test_icon_slot_adds_child_and_width(self):
        plain = Button(text="搜索")
        with_icon = Button(text="搜索", icon=Search(size=14))
        assert with_icon.icon is not None
        assert with_icon.icon.parent is with_icon
        assert len(with_icon.children) == 1
        assert with_icon.get_preferred_size()[0] > plain.get_preferred_size()[0]

    def test_default_variant_icon_only_is_square(self):
        button = Button(text="", icon=Search(size=14))
        assert button.get_preferred_size() == (32, 32)

    def test_icon_replaced(self):
        old = Search(size=14)
        button = Button(text="搜索", icon=old)
        new = Search(size=16)
        button.icon = new
        assert button.icon is new
        assert old.parent is None
        assert new.parent is button

    def test_icon_rejected_non_component(self):
        try:
            Button(text="x", icon="not-a-component")
        except TypeError:
            pass
        else:  # pragma: no cover
            raise AssertionError("非 Component icon 应抛 TypeError")

    def test_icon_renders_without_error(self):
        button = Button(text="搜索", icon=Search(size=14))
        _, runner = _mount(button)
        try:
            ctx = runner.pump_frame()
            assert "搜索" in ctx.texts()
        finally:
            runner.teardown()

    def test_text_variant_icon_only_uses_square_control_box(self):
        """antd icon-only：无文字 + icon → controlHeight 方形，padding-inline=0。"""
        from unittest.mock import MagicMock

        from tiny_gui.theme import theme_manager

        icon = Search(size=14)
        button = Button(text="", icon=icon, variant="text")
        side = theme_manager.current_theme.height_default
        assert button.get_preferred_size() == (side, side)
        button.layout(BoxConstraints.loose(400, 160))
        assert (button.width, button.height) == (side, side)
        assert (icon.offset_x, icon.offset_y) == ((side - 14) / 2, (side - 14) / 2)

        button._hovered = True
        ctx = MagicMock()
        button.render(ctx)
        backgrounds = [
            call for call in ctx.draw_rectangle.call_args_list if call.kwargs.get("fill_color") is not None
        ]
        assert backgrounds
        assert backgrounds[0].args[0].width == side
        assert backgrounds[0].args[0].height == side

    def test_icon_only_sizes_follow_button_size(self):
        """icon-only 三档都是有效高度方形（24 / 32 / 40），与 text 变体无关。"""
        from tiny_gui.theme import theme_manager

        theme = theme_manager.current_theme
        expected = {
            ComponentSize.SMALL: theme.height_small,
            ComponentSize.MEDIUM: theme.height_default,
            ComponentSize.LARGE: theme.height_large,
        }
        for size, side in expected.items():
            button = Button(text="", icon=Search(size=14), variant="text", size=size)
            assert button.get_preferred_size() == (side, side)
            button.layout(BoxConstraints.loose(400, 160))
            assert (button.width, button.height) == (side, side)

    def test_icon_only_ignores_padding_and_explicit_height_squares(self):
        """icon-only 忽略 padding_x；显式 height 覆盖时宽高同步取 effective_height。"""
        button = Button(text="", icon=Search(size=14), variant="text", padding_x=30)
        assert button.get_preferred_size() == (32, 32)
        tall = Button(text="", icon=Search(size=14), variant="text", height=48)
        assert tall.get_preferred_size() == (48, 48)

    def test_icon_only_requires_empty_text(self):
        """有文字时不是 icon-only：text 变体仍走紧凑文字尺寸；清空文字后切换方形。"""
        button = Button(text="搜索", icon=Search(size=14), variant="text")
        width, height = button.get_preferred_size()
        assert height == button.effective_font_size + 4
        assert width != height
        button.text = ""
        assert button.get_preferred_size() == (32, 32)

    def test_text_variant_icon_with_text_keeps_gap(self):
        from tiny_gui.ui._metrics import button_metrics

        button = Button(text="搜索", icon=Search(size=14), variant="text")
        gap = int(button_metrics(button.size)["icon_gap"])
        assert button.get_preferred_size()[0] == 14 + gap + button._measure_text_width()

    def test_circle_icon_only_centers_icon(self):
        icon = Search(size=16)
        button = Button(text="", icon=icon, type="primary", shape="circle")
        button.layout(BoxConstraints.loose(400, 160))
        assert button.width == button.height
        assert icon.offset_x == (button.width - 16) / 2


class TestButtonBlock:
    def test_icon_only_block_fills_width(self):
        button = Button(text="", icon=Search(size=14), variant="text", block=True)
        _, runner = _mount(button, width=420)
        try:
            assert button.width == 420
            assert button.height == 32
        finally:
            runner.teardown()

    def test_block_fills_constraint_width(self):
        button = Button(text="保存", block=True)
        _, runner = _mount(button, width=420)
        try:
            assert button.width == 420
        finally:
            runner.teardown()

    def test_non_block_uses_content_width(self):
        button = Button(text="保存")
        _, runner = _mount(button, width=420)
        try:
            assert button.width < 420
        finally:
            runner.teardown()


class TestButtonHref:
    def test_href_uses_link_style(self):
        button = Button(text="文档", href="https://example.com")
        assert button.href == "https://example.com"
        assert button.effective_variant is ButtonVariant.LINK
        assert button.effective_color_token.value == "primary"

    def test_href_click_opens_url(self, monkeypatch):
        calls = []

        class FakeSystem:
            def open_url(self, url):
                calls.append(url)
                return True

        monkeypatch.setattr(platform_module, "get_system", lambda: FakeSystem())
        button = Button(text="文档", href="https://example.com")
        _, runner = _mount(button)
        try:
            x, y = button.get_absolute_position()
            runner.click(int(x + button.width / 2), int(y + button.height / 2))
            assert calls == ["https://example.com"]
        finally:
            runner.teardown()

    def test_href_not_opened_when_disabled(self, monkeypatch):
        calls = []

        class FakeSystem:
            def open_url(self, url):
                calls.append(url)
                return True

        monkeypatch.setattr(platform_module, "get_system", lambda: FakeSystem())
        button = Button(text="文档", href="https://example.com", disabled=True)
        _, runner = _mount(button)
        try:
            button._handle_href_click(None)
            assert calls == []
        finally:
            runner.teardown()

    def test_href_with_custom_icon_and_size(self):
        button = Button(text="下载", href="https://example.com", icon=Search(size=12), size=ComponentSize.SMALL)
        assert button.size is ComponentSize.SMALL
        assert button.icon is not None


class TestButtonOnlyIconSize:
    """onlyIconSize：显式图标尺寸 > 按钮 token > 图标主题默认。"""

    @staticmethod
    def _theme(components=None, *, compact=False):
        name = f"_button_only_icon_{next(_theme_seq)}"
        theme_manager.register(
            Theme(SeedTokens(name=name, compact=compact, components=components))
        )
        theme_manager.set_theme(name)
        return theme_manager.current_theme

    @staticmethod
    def _draw(button):
        from ._spy_context import SpyContext

        button.layout(BoxConstraints.loose(400, 160))
        ctx = SpyContext()
        button.render(ctx)
        return ctx

    @staticmethod
    def _icon_font_size(ctx):
        texts = [call for call in ctx.calls if call["method"] == "draw_text" and call["text"] == "I"]
        assert len(texts) >= 1
        return texts[0]["font"].size

    @pytest.fixture(autouse=True)
    def _restore_theme(self):
        original = theme_manager.current_theme.name
        try:
            yield
        finally:
            theme_manager.set_theme(original)

    def test_default_icon_only_is_square_and_keeps_icon_default_draw_size(self):
        self._theme()
        icon = Icon(text="I")
        button = Button(text="", icon=icon)
        assert button.get_preferred_size() == (32, 32)
        ctx = self._draw(button)
        assert icon.size == icon_metrics()["size"] == 16
        assert self._icon_font_size(ctx) == 16
        assert (button.width, button.height) == (32, 32)

    def test_override_24_matches_preferred_layout_paint_and_bounds(self):
        self._theme({"Button": {"only_icon_size": 24}})
        icon = Icon(text="I")
        button = Button(text="", icon=icon)
        ctx = self._draw(button)
        assert button.get_preferred_size() == (32, 32)
        assert self._icon_font_size(ctx) == 24
        assert icon.width == icon.height == icon.size == 24
        assert (icon.offset_x, icon.offset_y) == ((32 - 24) / 2, (32 - 24) / 2)
        px, py, pw, ph = button.paint_bounds()
        assert px <= icon.offset_x and py <= icon.offset_y
        assert px + pw >= icon.offset_x + icon.width
        assert py + ph >= icon.offset_y + icon.height
        # repeat layout/render and check no cumulative drift.
        ctx = self._draw(button)
        assert self._icon_font_size(ctx) == 24
        assert (icon.offset_x, icon.offset_y) == (4, 4)

    def test_text_button_does_not_apply_only_icon_size(self):
        self._theme({"Button": {"only_icon_size": 24}})
        with_text = Icon(text="I")
        plain_icon = Icon(text="J")
        button = Button(text="A", icon=with_text)
        plain = Button(text="A", icon=plain_icon)
        self._draw(button)
        self._draw(plain)
        assert with_text.size == plain_icon.size == 16
        assert with_text.width == plain_icon.width == 16
        # clearing the text enters icon-only mode without mutating explicit icon sizes
        button.text = ""
        ctx = self._draw(button)
        assert with_text.size == 24
        assert self._icon_font_size(ctx) == 24
        assert button.get_preferred_size() == (32, 32)
        # restoring text releases only the inherited size
        button.text = "A"
        self._draw(button)
        assert with_text.size == 16

    def test_explicit_icon_size_beats_token_and_persists_across_mode_change(self):
        self._theme({"Button": {"only_icon_size": 24}})
        for explicit in (20, 0):
            icon = Icon(text="I", size=explicit)
            button = Button(text="", icon=icon)
            assert button.get_preferred_size() == (32, 32)
            ctx = self._draw(button)
            assert icon.size == explicit
            assert icon.width == explicit
            assert self._icon_font_size(ctx) == explicit
            button.text = "A"
            self._draw(button)
            assert icon.size == explicit
            assert icon.has_explicit_size

    def test_compact_and_theme_switch_refresh_without_freezing(self):
        self._theme(compact=True)
        icon = Icon(text="I")
        button = Button(text="", icon=icon)
        self._draw(button)
        assert icon.size == 14 and icon.width == 14
        assert self._icon_font_size(self._draw(button)) == 14

        self._theme({"Button": {"only_icon_size": 24}})
        assert self._icon_font_size(self._draw(button)) == 24
        assert icon.width == 24

        self._theme({"Button": {"only_icon_size": 0}})
        assert self._icon_font_size(self._draw(button)) == 16
        assert icon.width == 16

        explicit = Icon(text="I", size=20)
        pinned = Button(text="", icon=explicit)
        self._theme({"Button": {"only_icon_size": 24}})
        assert self._icon_font_size(self._draw(pinned)) == 20
        assert explicit.size == 20

    def test_replacing_icon_releases_previous_inherited_size(self):
        self._theme({"Button": {"only_icon_size": 24}})
        first = Icon(text="I")
        replacement = Icon(text="I")
        button = Button(text="", icon=first)
        self._draw(button)
        assert first.size == 24
        button.icon = replacement
        self._draw(button)
        assert first.size == 16
        assert replacement.size == 24

    def test_icon_gap_override_changes_layout_and_draw_gap(self):
        """iconGap via Button schema: measured width, child bounds and paint use the same value."""
        self._theme({"Button": {"icon_gap": 17, "font_size": 20, "font_weight": 700}})
        icon = Icon(text="I", size=16)
        button = Button(text="W", icon=icon)
        pref = button.layout(BoxConstraints.loose(400, 160))
        ctx = self._draw(button)
        text = next(c for c in ctx.calls if c["method"] == "draw_text" and c["text"] == "W")
        # The layout constrained the icon-prefixed composition, so the icon is centered with it.
        assert pref == (button.width, button.height)
        assert button.width > 16 + 17 + 20
        assert icon.offset_x >= 15.0
        assert icon.offset_y == (32 - 16) / 2
        assert text["rect"].x == pytest.approx(icon.offset_x + 16 + 17)
        assert text["rect"].y == pytest.approx((32 - text["font"].size) / 2)
        assert icon.width == 16
        # Focus-ring reserve extends the paint bounds beyond the layout box; bounds stay conservative.
        bx, by, bw, bh = button.paint_bounds()
        assert bx <= 0.0 and by <= 0.0
        assert bx + bw >= button.width and by + bh >= 32.0


class TestButtonPaletteOverrides:
    """Button palette tokens reach the final paint call and are not overwritten by theme switches."""

    @staticmethod
    def _theme(components, *, name_suffix="0"):
        name = f"_button_palette_{next(_theme_seq)}_{name_suffix}"
        theme_manager.register(Theme(SeedTokens(name=name, components=components)))
        theme_manager.set_theme(name)

    @pytest.fixture(autouse=True)
    def _restore_theme(self):
        original = theme_manager.current_theme.name
        try:
            yield
        finally:
            theme_manager.set_theme(original)

    def test_button_default_palette_overrides_reach_render(self):
        from ._spy_context import SpyContext as _Spy
        raw = {
            "bg": "#101112", "bg_hover": "#111213", "bg_active": "#121314",
            "border": "#202122", "border_hover": "#212223", "border_active": "#222324",
            "text": "#303132", "text_hover": "#313233", "text_active": "#323334",
        }
        self._theme({"Button": raw})
        button = Button(text="Label")
        button.layout(BoxConstraints.loose(200, 100))
        button._hovered = True
        button._pressed = True
        ctx = _Spy()
        button.render(ctx)
        assert ctx.calls
        rect = next(c for c in ctx.calls if c["method"] == "draw_rectangle")
        text = next(c for c in ctx.calls if c["method"] == "draw_text")
        assert rect["fill"] == Color.from_hex(raw["bg_active"])
        assert rect["border"] == Color.from_hex(raw["border_active"])
        assert text["color"] == Color.from_hex(raw["text_active"])
        button._pressed = False
        ctx = _Spy()
        button.render(ctx)
        assert next(c for c in ctx.calls if c["method"] == "draw_rectangle")["fill"] == Color.from_hex(raw["bg_hover"])
        assert next(c for c in ctx.calls if c["method"] == "draw_text")["color"] == Color.from_hex(raw["text_hover"])
        # Another normal theme resolves default palette, not cached custom paint.
        first = theme_manager.current_theme.name
        second = f"_button_palette_plain_{next(_theme_seq)}"
        theme_manager.register(Theme(SeedTokens(name=second)))
        button._hovered = False
        theme_manager.set_theme(second)
        ctx = _Spy()
        button.render(ctx)
        assert next(c for c in ctx.calls if c["method"] == "draw_rectangle")["fill"] == theme_manager.current_theme.bg_container
        assert Color.from_hex(raw["bg"]) != theme_manager.current_theme.bg_container
        assert first != second

    def test_solid_text_colors_are_role_scoped_and_reset_by_none(self):
        from tiny_gui.ui._component_tokens import button_colors

        from ._spy_context import SpyContext

        raw = {
            "solid_text_color": "#111111", "primary_solid_text_color": "#222222",
            "danger_solid_text_color": "#333333", "text": "#444444",
            "bg": "#555555", "border": "#666666",
        }
        self._theme({"Button": raw})
        theme = theme_manager.current_theme
        assert button_colors(theme, "default", "solid").text == Color.from_hex("#111111")
        assert button_colors(theme, "primary", "solid").text == Color.from_hex("#222222")
        assert button_colors(theme, "danger", "solid").text == Color.from_hex("#333333")
        # Non-solid variants are not touched by solid text tokens.
        outlined = button_colors(theme, "default", "outlined")
        assert outlined.text == Color.from_hex("#444444")
        assert button_colors(theme, "default", "outlined", state="hover").text == theme.primary_hover
        assert button_colors(theme, "default", "outlined", state="active").text == theme.primary_active
        # The palette's general state overrides (not solid-specific) reach filled too.
        assert button_colors(theme, "primary", "filled").text == Color.from_hex("#444444")
        # default solid only reads its own token, not the primary / danger token.
        only_default = f"_button_palette_default_only_{next(_theme_seq)}"
        theme_manager.register(Theme(SeedTokens(name=only_default, components={"Button": {"solid_text_color": "#121212", "primary_solid_text_color": "#343434", "danger_solid_text_color": "#565656"}})))
        theme_manager.set_theme(only_default)
        theme = theme_manager.current_theme
        assert button_colors(theme, "default", "solid").text == Color.from_hex("#121212")
        assert button_colors(theme, "primary", "solid").text == Color.from_hex("#343434")
        assert button_colors(theme, "danger", "solid").text == Color.from_hex("#565656")
        # Explicit primary solid text reaches draw_text; switching theme keeps an explicit override
        # when it is redefined on the other theme, and removes it when the other theme has no override.
        primary = Button(text="P", type="primary")
        primary.layout(BoxConstraints.loose(200, 100))
        ctx = SpyContext()
        primary.render(ctx)
        assert next(c for c in ctx.calls if c["method"] == "draw_text")["color"] == Color.from_hex("#343434")
        other = f"_button_palette_other_{next(_theme_seq)}"
        theme_manager.register(Theme(SeedTokens(name=other, components={"Button": {
            "solid_text_color": "#AA0000", "primary_solid_text_color": "#00AA00",
            "danger_solid_text_color": "#0000AA",
        }})))
        theme_manager.set_theme(other)
        ctx = SpyContext()
        primary.render(ctx)
        assert next(c for c in ctx.calls if c["method"] == "draw_text")["color"] == Color.from_hex("#00AA00")
        # Explicit None restores derived role defaults, never wipes a role or turns text transparent.
        reset = f"_button_palette_reset_{next(_theme_seq)}"
        theme_manager.register(Theme(SeedTokens(name=reset, components={"Button": {
            "solid_text_color": None, "primary_solid_text_color": None,
            "danger_solid_text_color": "#A12345", "link_hover_bg": None,
        }})))
        theme_manager.set_theme(reset)
        theme = theme_manager.current_theme
        assert theme.components["Button"]["solid_text_color"] is None
        assert button_colors(theme, "default", "solid").text == theme.text_light_solid
        assert button_colors(theme, "primary", "solid").text == theme.text_light_solid
        assert button_colors(theme, "danger", "solid").text == Color.from_hex("#A12345")
        assert button_colors(theme, "primary", "link", state="hover").bg is None

    def test_link_and_text_hover_tokens_reach_paint_and_optional_none_resets(self):
        from tiny_gui.ui.motion import reset_motion_state, set_motion_tier

        from ._spy_context import SpyContext

        set_motion_tier("off")
        try:
            self._theme({"Button": {"link_hover_bg": "#123456", "bg_hover": "#654321"}})
            link = Button(text="L", variant="link")
            text = Button(text="T", variant="text")
            for button in (link, text):
                button.layout(BoxConstraints.loose(200, 100))
                button._hovered = True
                ctx = SpyContext()
                button.render(ctx)
                fills = [c["fill"] for c in ctx.calls if c["method"] == "draw_rectangle"]
                assert fills and len(fills) >= 1
            assert fills[-1] == Color.from_hex("#654321")
            ctx = SpyContext()
            link.render(ctx)
            assert next(c for c in ctx.calls if c["method"] == "draw_rectangle")["fill"] == Color.from_hex("#123456")
            reset = f"_button_palette_link_none_{next(_theme_seq)}"
            theme_manager.register(Theme(SeedTokens(name=reset, components={"Button": {"link_hover_bg": None, "bg_hover": None}})))
            theme_manager.set_theme(reset)
            ctx = SpyContext()
            link.render(ctx)
            assert not [c for c in ctx.calls if c["method"] == "draw_rectangle"]
            ctx = SpyContext()
            text.render(ctx)
            assert next(c for c in ctx.calls if c["method"] == "draw_rectangle")["fill"] == theme_manager.current_theme.fill_tertiary
        finally:
            reset_motion_state()

    def test_button_padding_override_changes_layout_and_bounds(self):
        from ._spy_context import SpyContext

        self._theme({"Button": {"padding_x": 33}})
        button = Button(text="A", padding_x=5)
        own = button.get_preferred_size()[0]
        button.layout(BoxConstraints.loose(300, 100))
        assert button.width == own
        self._theme({"Button": {"padding_x": 33}}, name_suffix="pad")
        plain = Button(text="A")
        w = plain.layout(BoxConstraints.loose(300, 100))[0]
        assert (w, plain.width, plain.height) == (plain.get_preferred_size()[0], w, 32)
        assert w > own
        ctx = SpyContext()
        plain.render(ctx)
        rect = next(c for c in ctx.calls if c["method"] == "draw_rectangle")["rect"]
        assert (rect.x, rect.width) == (0.0, w)
        assert plain.paint_bounds()[2] >= w

    def test_button_font_size_override_reaches_preferred_size_and_draw(self):
        from ._spy_context import SpyContext

        self._theme({"Button": {"font_size": 24}})
        button = Button(text="A")
        pref = button.get_preferred_size()
        button.layout(BoxConstraints.loose(400, 100))
        ctx = SpyContext()
        button.render(ctx)
        assert next(c for c in ctx.calls if c["method"] == "draw_text")["font"].size == 24
        assert button.effective_font_size == 24
        assert pref[1] == 32

    def test_button_weight_override_reaches_measure_and_draw(self):
        from tiny_gui.ui._metrics import button_tokens

        from ._spy_context import SpyContext

        self._theme({"Button": {"font_weight": 700}})
        button = Button(text="Weight")
        button.layout(BoxConstraints.loose(300, 100))
        ctx = SpyContext()
        button.render(ctx)
        assert button_tokens()["font_weight"] == 700
        assert next(c for c in ctx.calls if c["method"] == "draw_text")["font"].weight == 700
