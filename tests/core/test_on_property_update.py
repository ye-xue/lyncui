"""测试组件的响应式属性绑定

验证响应式属性通过 setattr 正确更新
"""

from lyncui import create_signal
from lyncui.ui.display.text import Text


def test_on_property_update_hook():
    """测试响应式属性绑定正确更新组件属性"""
    count, set_count = create_signal(0)
    text_comp = Text(text=count, font_size=24)

    assert text_comp.text == 0

    set_count(5)
    assert text_comp.text == 5

    assert text_comp._measured_size is None, "Text 组件的测量缓存应该被清除"
    assert text_comp._lines == [], "Text 组件的行缓存应该被清除"


def test_custom_component_override():
    """测试自定义组件的属性更新"""

    class CustomText(Text):
        def __init__(self, **kwargs):
            self.update_log = []
            super().__init__(**kwargs)

        @property
        def text(self):
            return self._text if hasattr(self, "_text") else ""

        @text.setter
        def text(self, value):
            if hasattr(self, "update_log"):
                self.update_log.append(
                    {"prop": "text", "old": self._text if hasattr(self, "_text") else None, "new": value}
                )
            Text.text.fset(self, value)

    value, set_value = create_signal("initial")
    custom = CustomText(text=value)

    assert custom.text == "initial"
    assert len(custom.update_log) > 0

    custom.update_log.clear()
    set_value("updated")

    assert custom.text == "updated"
    assert len(custom.update_log) == 1
    assert custom.update_log[0]["prop"] == "text"
