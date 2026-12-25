"""Input addonBefore / addonAfter 测试。"""

from lyncui.platform.headless import HeadlessRunner
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Input, Text, Window
from lyncui.ui._metrics import input_tokens


def _mount(child, width=500, height=140):
    win = Window(title="t", width=width, height=height, children=[child])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


class TestInputAddons:
    def test_string_addons_render_and_reserve_width(self):
        plain = Input(value="example")
        with_addons = Input(value="example", addon_before="https://", addon_after=".com")
        assert with_addons.addon_before == "https://"
        assert with_addons.addon_after == ".com"
        assert with_addons.get_preferred_size()[0] > plain.get_preferred_size()[0]

        _, runner = _mount(with_addons)
        try:
            ctx = runner.pump_frame()
            assert "https://" in ctx.texts()
            assert ".com" in ctx.texts()
            assert "example" in ctx.texts()
            assert with_addons._text_left() > with_addons._addon_left_w
            assert with_addons._text_right() <= with_addons._core_right()
        finally:
            runner.teardown()

    def test_component_addons_are_children(self):
        before = Text(text="金额")
        after = Text(text="元")
        inp = Input(value="100", addon_before=before, addon_after=after)
        _, runner = _mount(inp)
        try:
            assert inp.addon_before is before
            assert inp.addon_after is after
            assert before.parent is inp
            assert after.parent is inp
            ctx = runner.pump_frame()
            assert "金额" in ctx.texts()
            assert "元" in ctx.texts()
        finally:
            runner.teardown()

    def test_addon_replaced_unmounts_old(self):
        old = Text(text="旧")
        inp = Input(addon_before=old)
        new = Text(text="新")
        inp.addon_before = new
        assert inp.addon_before is new
        assert old.parent is None
        assert new.parent is inp

    def test_addon_click_does_not_move_cursor(self):
        inp = Input(value="abcdef", addon_before="https://")
        _, runner = _mount(inp)
        try:
            inp.cursor_pos = 6

            class FakeMouse:
                x = 5
                y = 10
                button = "left"
                shift = False

            class FakeEvent:
                mouse = FakeMouse()
                local_x = 5
                local_y = 10

                def stop_propagation(self):
                    pass

            inp._handle_mouse_down(FakeEvent())
            assert inp.cursor_pos == 6
        finally:
            runner.teardown()

    def test_addon_rejected_non_str_component(self):
        try:
            Input(addon_before=123)
        except TypeError:
            pass
        else:  # pragma: no cover
            raise AssertionError("非法 addon 类型应抛 TypeError")

    def test_addon_geometry_and_colors_follow_antd_tokens(self):
        """antd Input addon：paddingInline 11、addonBg = colorFillAlter(quaternary)。"""
        inp = Input(value="x", addon_before="https://")
        tokens = input_tokens(inp.size)
        assert inp._addon_pad_x == 11
        assert tokens["addon_bg"] == theme_manager.current_theme.fill_quaternary

    def test_clear_icon_size_and_color(self):
        """antd allowClear：fontSizeIcon(12) + colorTextQuaternary。"""
        inp = Input(value="abc", allow_clear=True)
        inp.layout(BoxConstraints.tight(300, 32))
        assert inp._clear_btn_rect() is not None
        assert inp._clear_btn_rect()[2] == 12
        assert input_tokens(inp.size)["clear_icon"] == theme_manager.current_theme.text_quaternary

    def test_addon_cleared(self):
        inp = Input(value="x", addon_before="A")
        inp.addon_before = None
        assert inp.addon_before is None
        assert inp._addon_before_component is None
