"""测试组件默认尺寸"""

from lyncui.theme import theme_manager
from lyncui.ui import Button


def test_button_default_height():
    btn = Button(text="默认按钮")
    # effective_xxx 从当前主题动态解析默认值（§17）
    assert btn.effective_height == theme_manager.current_theme.height_default
    # font_size 默认 None（哨兵），通过 effective_font_size 取默认值（§17）
    assert btn.font_size is None
    assert btn.effective_font_size == theme_manager.current_theme.font_size_base


def test_button_custom_font_size():
    btn = Button(text="测试", font_size=20)
    assert btn.font_size == 20


def test_button_layout():
    btn = Button(text="测试")
    from lyncui.ui import BoxConstraints

    constraints = BoxConstraints(0, 500, 0, 500)
    w, h = btn.layout(constraints)
    assert w > 0
    assert h > 0
