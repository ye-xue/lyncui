from tiny_gui.core import Color
from tiny_gui.theme import generate_palette, theme_manager
from tiny_gui.ui import BoxConstraints, Tag
from tiny_gui.ui.enums import ButtonColor, TagVariant

from ._spy_context import SpyContext


class TestTag:
    def test_default(self):
        t = Tag()
        assert t.text == ""
        assert t.color is None
        assert t.variant == TagVariant.FILLED
        assert t.closable is False

    def test_with_text(self):
        t = Tag(text="标签")
        assert t.text == "标签"

    def test_color_enum(self):
        t = Tag(text="主要", color=ButtonColor.PRIMARY)
        assert t.color == ButtonColor.PRIMARY

    def test_color_string(self):
        t = Tag(text="成功", color="success")
        assert t.color == ButtonColor.SUCCESS

    def test_closable(self):
        t = Tag(text="可关闭", closable=True)
        assert t.closable is True

    def test_variant_setter(self):
        t = Tag(text="x", variant="outlined")
        assert t.variant == TagVariant.OUTLINED
        t.variant = TagVariant.SOLID
        assert t.variant == TagVariant.SOLID

    def test_custom_font_size(self):
        t = Tag(text="标签", font_size=14)
        assert t.font_size == 14

    def test_layout(self):
        t = Tag(text="测试标签")
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert w > 0
        assert h > 0

    def test_closable_layout(self):
        t = Tag(text="可关闭", closable=True)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert w > 0
        assert h > 0

    def test_text_setter(self):
        t = Tag(text="旧文本")
        t.text = "新文本"
        assert t.text == "新文本"

    def test_all_colors_all_variants_have_colors(self):
        for color in (None, "default", "primary", "danger", "success", "warning", "info"):
            for variant in ("filled", "outlined", "solid"):
                t = Tag(text="x", color=color, variant=variant)
                colors = t._get_colors()
                assert colors["bg"] is not None
                assert colors["border"] is not None
                assert colors["text"] is not None

    def test_on_close_receives_event_and_is_replaceable(self):
        calls = []
        t = Tag(text="x", closable=True, on_close=lambda e: calls.append(e is not None))
        t._handle_close(None)
        t.on_close = lambda e: calls.append("replaced")
        t._handle_close(None)
        assert calls == [False, "replaced"]


class TestTagVariants:
    def test_neutral_tag_is_not_primary(self):
        """D03/AntD：无 color 的标签是中性色，不再默认蓝色。"""
        t = Tag(text="x")
        colors = t._get_colors()
        theme = theme_manager.current_theme
        assert colors["text"] == theme.text
        assert colors["bg"] != theme.primary_bg

    def test_filled_primary_colors(self):
        t = Tag(text="x", color="primary")
        colors = t._get_colors()
        theme = theme_manager.current_theme
        assert colors["bg"] == theme.primary_bg
        # antd filled Tag：borderColor transparent
        assert colors["border"].a == 0
        assert colors["text"] == theme.primary

    def test_outlined_primary_colors(self):
        t = Tag(text="x", color="primary", variant="outlined")
        colors = t._get_colors()
        theme = theme_manager.current_theme
        # antd outlined：色板 1 档底色 + X3 边框
        assert colors["bg"] == theme.primary_bg
        assert colors["border"] == theme.primary_border
        assert colors["text"] == theme.primary

    def test_solid_primary_colors(self):
        t = Tag(text="x", color="primary", variant="solid")
        colors = t._get_colors()
        theme = theme_manager.current_theme
        assert colors["bg"] == theme.primary
        assert colors["text"] == theme.text_light_solid

    def test_custom_color_filled_uses_antd_palette(self):
        c = Color.from_hex("#123456")
        theme = theme_manager.current_theme
        palette = generate_palette(c.to_hex(), is_dark=theme.is_dark)
        t = Tag(text="x", color=c)
        colors = t._get_colors()
        assert colors["bg"] == palette[1]
        # antd filled tag：边框透明
        assert colors["border"].a == 0
        assert colors["text"] == c

    def test_custom_color_solid_text_is_white(self):
        """修复：自定义 color 的实底标签文字必须是白色，不能被基色覆盖。"""
        t = Tag(text="x", color=Color.from_hex("#123456"), variant="solid")
        colors = t._get_colors()
        assert colors["text"] == theme_manager.current_theme.text_light_solid

    def test_close_hover_bg(self):
        theme = theme_manager.current_theme
        t = Tag(text="x", color="primary", closable=True, variant="filled")
        assert t._get_close_hover_bg() == theme.primary
        t_solid = Tag(text="x", color="primary", closable=True, variant="solid")
        assert t_solid._get_close_hover_bg() == theme.primary_active

    def test_checkable_unchecked_renders_transparent(self):
        """antd CheckableTag：未选中态无底色 / 无边框。"""
        t = Tag(text="x", checkable=True)
        t.layout(BoxConstraints.tight(80, 22))
        ctx = SpyContext()
        t.render(ctx)
        rects = [c for c in ctx.calls if c["method"] == "draw_rectangle"]
        assert rects
        assert rects[0]["fill"].a == 0
        assert rects[0]["border"].a == 0

    def test_checkable_checked_hover_uses_primary_hover(self):
        """antd checkable-checked:hover = colorPrimaryHover。"""
        theme = theme_manager.current_theme
        t = Tag(text="x", checkable=True, checked=True)
        assert t._checked_hover_bg(theme) == theme.primary_hover


class TestTagRender:
    def test_closable_hover_render_no_crash(self, headless_runner):
        from tiny_gui.ui import Window

        t = Tag(text="可关闭", closable=True)
        win = Window(title="T", width=200, height=80, child=t)
        runner = headless_runner(win)
        assert runner.pump_frame() is not None

        t._close_hovered = True
        assert runner.pump_frame() is not None
        t._close_hovered = False
        t._close_pressed = True
        assert runner.pump_frame() is not None

    def test_solid_tag_render_no_crash(self, headless_runner):
        from tiny_gui.ui import Window

        win = Window(title="T", width=200, height=80, child=Tag(text="实底", color="primary", variant="solid"))
        runner = headless_runner(win)
        assert runner.pump_frame() is not None
