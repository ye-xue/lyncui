"""Button icon / block / href 测试。"""

import tiny_gui.platform as platform_module
from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.ui import BoxConstraints, Button, ComponentSize, Window
from tiny_gui.ui.display.icons import Search
from tiny_gui.ui.enums import ButtonVariant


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
