import pytest

from tiny_gui.theme import theme_manager
from tiny_gui.ui import BoxConstraints, Component, Icon, Rate, Svg, Window

from ..display._spy_context import SpyContext


class TestRate:
    def test_default(self):
        r = Rate()
        assert r.value == 0
        assert r.count == 5
        assert r.allow_half is False
        assert r.read_only is False

    def test_with_value(self):
        r = Rate(value=3)
        assert r.value == 3

    def test_max_count(self):
        r = Rate(count=10)
        assert r.count == 10

    def test_allow_half(self):
        r = Rate(allow_half=True)
        assert r.allow_half is True

    def test_readonly(self):
        r = Rate(read_only=True)
        assert r.read_only is True

    def test_default_star_size(self):
        r = Rate()
        # None = 使用 size 档位默认值（DEFAULT 档 = metrics star_size）
        assert r.star_size is None
        assert r.effective_star_size == 20

    def test_size_tiers(self):
        assert Rate(size="small").get_preferred_size()[1] == 15
        assert Rate().get_preferred_size()[1] == 20
        assert Rate(size="large").get_preferred_size()[1] == 25

    def test_gap_is_uniform(self):
        # antd Rate：星间距固定 marginXS = 8
        for size in ("small", "medium", "large"):
            assert Rate(size=size).effective_gap == 8

    def test_custom_star_size_overrides_size(self):
        r = Rate(size="large", star_size=32)
        assert r.effective_star_size == 32

    def test_custom_star_size(self):
        r = Rate(star_size=24)
        assert r.star_size == 24

    def test_layout(self):
        r = Rate()
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = r.layout(constraints)
        assert w > 0
        assert h > 0

    def test_layout_with_value(self):
        r = Rate(value=4)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = r.layout(constraints)
        assert w > 0
        assert h > 0


class TestRateDisabledRendering:
    """禁用态对齐 antd：只禁用交互，保留填充/空星颜色对比，分值可辨识"""

    def _draw_texts(self, rate):
        ctx = SpyContext()
        rate.render(ctx)
        return ctx, [c for c in ctx.calls if c["method"] == "draw_text"]

    def test_disabled_keeps_active_and_void_contrast(self):
        theme = theme_manager.current_theme
        _ctx, calls = self._draw_texts(Rate(value=3, disabled=True))
        assert len(calls) == 5
        assert all(c["color"] == theme.yellow for c in calls[:3])
        assert all(c["color"] == theme.fill_secondary for c in calls[3:])
        # 回归：禁用态曾把填充星与空星统一成 fill，导致五颗星同色无法分辨
        assert len({c["color"] for c in calls}) == 2

    def test_disabled_colors_match_enabled(self):
        _ctx, enabled = self._draw_texts(Rate(value=3))
        _ctx, disabled = self._draw_texts(Rate(value=3, disabled=True))
        assert [c["color"] for c in disabled] == [c["color"] for c in enabled]

    def test_disabled_half_star_preserved(self):
        theme = theme_manager.current_theme
        ctx, calls = self._draw_texts(Rate(value=2.5, allow_half=True, disabled=True))
        # 2 颗填充 + 1 颗半星（void 底 + 裁剪后的 active 覆盖）+ 2 颗空星
        assert [c["color"] for c in calls] == [
            theme.yellow,
            theme.yellow,
            theme.fill_secondary,
            theme.yellow,
            theme.fill_secondary,
            theme.fill_secondary,
        ]
        clips = [c for c in ctx.calls if c["method"] == "clip_rect"]
        assert len(clips) == 1
        assert clips[0]["w"] == Rate(value=2.5, allow_half=True).effective_star_size / 2


class TestRateCustomIcon:
    """character 组件模板（antd ``character={<HeartOutlined/>}`` 语义）。"""

    @staticmethod
    def _draw_texts(ctx: SpyContext):
        return [c for c in ctx.calls if c["method"] == "draw_text"]

    @staticmethod
    def _layout(rate: Rate) -> Rate:
        rate.layout(BoxConstraints(0, 500, 0, 500))
        return rate

    def test_component_character_builds_one_copy_per_star(self):
        template = Icon(text="♥")
        rate = Rate(value=3, character=template)

        assert rate.character is template
        assert len(rate._children) == 10
        assert len(rate._character_widgets) == 5
        assert len(rate._character_backdrops) == 5
        assert all(isinstance(widget, Icon) for widget in rate._character_widgets)
        assert len({id(widget) for widget in rate._children}) == 10
        # 模板本身不被偷走 / 挂载
        assert template.parent is None
        assert template._is_mounted is False

    def test_preferred_size_is_independent_of_character(self):
        text_rate = Rate(value=3)
        icon_rate = Rate(value=3, character=Icon(text="♥"))
        assert icon_rate.get_preferred_size() == text_rate.get_preferred_size()

    def test_icon_layout_fills_star_cells(self):
        rate = Rate(character=Icon(text="♥"))
        self._layout(rate)

        star_size = rate.effective_star_size
        step_w = star_size + rate.effective_gap
        for widgets in (rate._character_widgets, rate._character_backdrops):
            for index, widget in enumerate(widgets):
                assert widget.width == star_size
                assert widget.height == star_size
                assert widget.size == star_size
                assert widget.offset_x == pytest.approx(index * step_w)
                assert widget.offset_y == pytest.approx(0)

    def test_icon_size_follows_star_size_changes(self):
        rate = Rate(character=Icon(text="♥"), star_size=24)
        self._layout(rate)
        assert all(widget.size == 24 for widget in rate._character_widgets)

        rate.star_size = 32
        self._layout(rate)
        assert all(widget.size == 32 for widget in rate._character_widgets)

    def test_icon_render_tints_active_and_void_stars(self):
        theme = theme_manager.current_theme
        rate = self._layout(Rate(value=3, character=Icon(text="♥")))

        ctx = SpyContext()
        rate.render(ctx)
        calls = self._draw_texts(ctx)
        assert [c["text"] for c in calls] == ["♥"] * 5
        assert [c["color"] for c in calls] == [theme.yellow] * 3 + [theme.fill_secondary] * 2

    def test_icon_half_star_uses_same_clip_and_color_sequence(self):
        theme = theme_manager.current_theme
        rate = self._layout(Rate(value=2.5, allow_half=True, character=Icon(text="♥")))

        ctx = SpyContext()
        rate.render(ctx)
        assert [c["color"] for c in self._draw_texts(ctx)] == [
            theme.yellow,
            theme.yellow,
            theme.fill_secondary,
            theme.yellow,
            theme.fill_secondary,
            theme.fill_secondary,
        ]
        clips = [c for c in ctx.calls if c["method"] == "clip_rect"]
        assert len(clips) == 1
        assert clips[0]["w"] == rate.effective_star_size / 2

    def test_half_star_second_render_does_not_rewrite_colors(self):
        """半星底图与星色层分离：第二帧不得交替写色（否则空闲时逐帧重绘）。"""
        rate = self._layout(Rate(value=2.5, allow_half=True, character=Icon(text="♥")))
        rate.render(SpyContext())

        unchanged = []
        original_tint = rate._tint_character

        def spy_tint(widget, color):
            unchanged.append(widget.color == color)
            original_tint(widget, color)

        rate._tint_character = spy_tint  # type: ignore[method-assign]
        rate.render(SpyContext())

        assert unchanged
        assert all(unchanged)

    def test_runtime_switch_between_text_and_component(self):
        rate = Rate(value=2)
        self._layout(rate)
        ctx = SpyContext()
        rate.render(ctx)
        assert [c["text"] for c in self._draw_texts(ctx)] == ["★"] * 5

        rate.character = Icon(text="♥")
        assert rate._children
        self._layout(rate)
        ctx = SpyContext()
        rate.render(ctx)
        assert [c["text"] for c in self._draw_texts(ctx)] == ["♥"] * 5

        rate.character = "★"
        assert rate._children == []
        ctx = SpyContext()
        rate.render(ctx)
        assert [c["text"] for c in self._draw_texts(ctx)] == ["★"] * 5

    def test_count_change_rebuilds_icon_copies(self):
        rate = Rate(character=Icon(text="♥"), count=3)
        assert len(rate._children) == 6

        rate.count = 7
        assert len(rate._children) == 14
        assert len(rate._character_widgets) == 7
        assert len(rate._character_backdrops) == 7

    def test_svg_character_is_centered_in_star_cell(self):
        svg = Svg(svg='<svg viewBox="0 0 48 24"><path d="M0 0 L48 0 L48 24 Z"/></svg>')
        rate = self._layout(Rate(character=svg))

        widget = rate._character_widgets[0]
        assert widget.width == pytest.approx(rate.effective_star_size)
        assert widget.height == pytest.approx(rate.effective_star_size / 2)
        assert widget.offset_y == pytest.approx(rate.effective_star_size / 4)
        assert rate._character_backdrops[0].width == widget.width

    def test_parented_template_is_rejected(self):
        owner = Component()
        template = Icon(text="♥")
        owner.add_child(template)

        with pytest.raises(ValueError, match="未挂载"):
            Rate(character=template)

    def test_clickable_template_is_rejected(self):
        with pytest.raises(ValueError, match="on_click"):
            Rate(character=Icon(text="♥", on_click=lambda event: None))

    def test_non_str_non_component_character_is_rejected(self):
        with pytest.raises(TypeError, match="character"):
            Rate(character=123)  # type: ignore[arg-type]

    def test_mounts_in_window_and_survives_runtime_switch(self, headless_runner):
        rate = Rate(value=2, character=Icon(text="♥"))
        window = Window(title="Rate", width=320, height=160, child=rate)
        runner = headless_runner(window)
        runner.pump_frame()

        assert len(rate._children) == 10
        assert all(widget._is_mounted for widget in rate._character_widgets)
        assert all(widget._is_mounted for widget in rate._character_backdrops)

        rate.character = Icon(text="★")
        runner.pump_frame()
        assert len(rate._children) == 10
        assert all(widget._is_mounted for widget in rate._character_widgets)
