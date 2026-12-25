from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Switch

from ..display._spy_context import SpyContext


class TestSwitch:
    def test_default(self):
        s = Switch()
        assert s.checked is False
        assert s.text == ""
        assert s.enabled is True

    def test_with_value(self):
        s = Switch(checked=True)
        assert s.checked is True

    def test_with_label(self):
        s = Switch(text="开关")
        assert s.text == "开关"

    def test_active_text(self):
        s = Switch(checked_children="开")
        assert s.checked_children == "开"

    def test_inactive_text(self):
        s = Switch(un_checked_children="关")
        assert s.un_checked_children == "关"

    def test_disabled(self):
        s = Switch(disabled=True)
        assert s.enabled is False

    def test_custom_thumb_size(self):
        s = Switch(thumb_size=16)
        assert s.thumb_size == 16

    def test_custom_font_size(self):
        s = Switch(font_size=14)
        assert s.font_size == 14

    def test_layout(self):
        s = Switch(text="开关")
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = s.layout(constraints)
        assert w > 0
        assert h > 0

    def test_layout_on(self):
        s = Switch(checked=True)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = s.layout(constraints)
        assert w > 0
        assert h > 0

    def test_loading_icon_color_follows_state(self):
        """antd：关闭态 rgba(0,0,0,.65)，开启态 switchColor(primary)。"""
        theme = theme_manager.current_theme
        s = Switch(loading=True)
        s.layout(BoxConstraints(0, 100, 0, 100))
        s.render(SpyContext())
        assert s._loading_icon is not None
        assert s._loading_icon.color == theme.black.with_alpha(
            int(round(255 * theme.opacity_loading))
        )

        s.checked = True
        s.render(SpyContext())
        assert s._loading_icon.color == theme.primary
