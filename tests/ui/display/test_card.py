from lyncui.ui import BoxConstraints, Card, CardVariant, Text


class TestCardHeaderGeometry:
    def test_header_height_uses_line_height_and_seed_padding(self):
        """antd `headerHeight = fontSizeLG × lineHeightLG + padding × 2`。

        `padding` 是 seed padding(16)，不是横向 `headerPadding`(24)；早期实现用
        「字号 + 上下 header_padding」把头部高度算成 64（正确 56）。
        """
        from lyncui.theme import theme_manager
        from lyncui.ui._metrics import card_metrics

        theme = theme_manager.current_theme
        card = Card(title="标题")
        card.layout(BoxConstraints.tight(300, 200))
        expected = theme.font_size_lg * (theme.line_height_lg / theme.font_size_lg) + (
            card_metrics()["header_vertical_pad"] * 2
        )
        assert card._get_header_height() == expected
        assert expected == 56

    def test_subtitle_adds_one_line_and_gap(self):
        from lyncui.ui._metrics import card_metrics

        title_only = Card(title="标题")
        with_sub = Card(title="标题", subtitle="副标题")
        for card in (title_only, with_sub):
            card.layout(BoxConstraints.tight(300, 200))
        metrics = card_metrics()
        assert with_sub._get_header_height() == (
            title_only._get_header_height() + metrics["subtitle_font_size"] + metrics["header_gap"]
        )

    def test_compact_header_tightens_with_padding(self):
        from lyncui.theme import SeedTokens, Theme, theme_manager
        from lyncui.ui._metrics import card_metrics

        original = theme_manager.current_theme.name
        theme_manager.register(Theme(SeedTokens(name="_card_compact_header", compact=True)))
        theme_manager.set_theme("_card_compact_header")
        try:
            card = Card(title="标题")
            card.layout(BoxConstraints.tight(300, 200))
            theme = theme_manager.current_theme
            expected = theme.font_size_lg * (theme.line_height_lg / theme.font_size_lg) + (
                card_metrics()["header_vertical_pad"] * 2
            )
            assert card._get_header_height() == expected
            assert card_metrics()["header_vertical_pad"] < 16
        finally:
            theme_manager.set_theme(original)


class TestCard:
    def test_default(self):
        c = Card()
        assert c.title == ""
        assert c.subtitle == ""
        assert c.variant is CardVariant.OUTLINED

    def test_with_header(self):
        c = Card(title="卡片标题")
        assert c.title == "卡片标题"

    def test_with_sub_header(self):
        c = Card(title="标题", subtitle="副标题")
        assert c.subtitle == "副标题"

    def test_with_child(self):
        child = Text(text="内容")
        c = Card(title="标题", child=child)
        assert len(c.children) > 0

    def test_borderless_variant(self):
        c = Card(variant="borderless")
        assert c.variant is CardVariant.BORDERLESS
        assert c._root.border_width == 0

    def test_layout_with_child(self):
        child = Text(text="内容")
        c = Card(title="标题", child=child, padding=0)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = c.layout(constraints)
        assert w > 0
        assert h > 0

    def test_layout_without_child(self):
        c = Card(title="标题")
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = c.layout(constraints)
        assert w > 0
        assert h > 0

    def test_header_setter(self):
        c = Card(title="旧标题")
        c.title = "新标题"
        assert c.title == "新标题"

    def test_variant_setter(self):
        c = Card()
        c.variant = "borderless"
        assert c.variant is CardVariant.BORDERLESS
        assert c._root.border_width == 0
        c.variant = "outlined"
        assert c._root.border_width == 1

    def test_old_shadow_param_removed(self):
        try:
            Card(shadow=False)
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("Card shadow 已移除，应抛 ValueError")


class TestCardThemeSnapshot:
    """主题快照收口（T4.4）：构造后/卸载期间切主题，挂载后颜色仍正确。"""

    @staticmethod
    def _register_theme():
        from lyncui.theme import SeedTokens, Theme, theme_manager

        name = "_card_theme_test"
        theme_manager.register(
            Theme(SeedTokens(name=name, is_dark=True, color_bg_base="#101010", color_text_base="#FFFFFF"))
        )
        return name

    def test_mount_after_theme_switch_uses_new_theme(self):
        from lyncui.theme import theme_manager

        c = Card(title="标题")
        name = self._register_theme()
        original = theme_manager.current_theme.name
        try:
            theme_manager.set_theme(name)
            c.mount()
            assert c._root.bg_color == theme_manager.current_theme.bg_container
        finally:
            c.unmount()
            theme_manager.set_theme(original)

    def test_mounted_theme_switch_rebuilds_colors(self):
        from lyncui.theme import theme_manager

        c = Card(title="标题")
        c.mount()
        original = theme_manager.current_theme.name
        name = self._register_theme()
        try:
            theme_manager.set_theme(name)
            assert c._root.bg_color == theme_manager.current_theme.bg_container
            theme_manager.set_theme(original)
            assert c._root.bg_color == theme_manager.current_theme.bg_container
        finally:
            c.unmount()
            theme_manager.set_theme(original)

    def test_remount_after_unmounted_theme_switch_uses_new_theme(self):
        from lyncui.theme import theme_manager

        c = Card(title="标题")
        c.mount()
        c.unmount()
        original = theme_manager.current_theme.name
        name = self._register_theme()
        try:
            theme_manager.set_theme(name)
            c.mount()
            assert c._root.bg_color == theme_manager.current_theme.bg_container
        finally:
            c.unmount()
            theme_manager.set_theme(original)


class TestCardVariantRendering:
    def test_outlined_draws_border_borderless_does_not(self):
        from ._spy_context import SpyContext

        outlined = Card(child=Text("x"))
        outlined.layout(BoxConstraints.tight(200, 120))
        ctx = SpyContext()
        outlined.render(ctx)
        assert outlined._root.border_width == 1
        assert ctx.calls

        borderless = Card(child=Text("x"), variant="borderless")
        borderless.layout(BoxConstraints.tight(200, 120))
        assert borderless._root.border_width == 0

    def test_hoverable_hover_draws_shadow(self):
        from lyncui.theme import theme_manager

        from ._spy_context import SpyContext

        card = Card(child=Text("x"), hoverable=True)
        card.layout(BoxConstraints.tight(200, 120))
        card._hovered = True
        ctx = SpyContext()
        card.render(ctx)
        theme = theme_manager.current_theme
        shadow_calls = [
            call
            for call in ctx.calls
            if call["method"] == "draw_rectangle"
            and call.get("fill") is not None
            and call["fill"].r == theme.shadow_light_color.r
            and call["fill"].g == theme.shadow_light_color.g
            and call["fill"].b == theme.shadow_light_color.b
            and call["fill"].a > 0
        ]
        assert shadow_calls, "hoverable 悬停应绘制 light 档主题阴影"
        # 成组软阴影：多层外扩圆角矩形，单层 alpha 为整档颜色均分
        assert len(shadow_calls) == 8
        assert shadow_calls[0]["fill"].a < theme.shadow_light_color.a
        assert shadow_calls[0]["radius"] > card.effective_border_radius
        assert card.effective_border_radius == theme.border_radius_lg
        # 不再使用「实心 medium 偏移矩形」假阴影
        assert not any(call.get("fill") == theme.shadow_medium_color for call in ctx.calls)
