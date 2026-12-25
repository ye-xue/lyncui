"""测试Text组件的缓存清除功能
验证 Text 组件在属性更新时是否正确清除缓存
"""

from lyncui import create_signal
from lyncui.ui.display.text import Text


def test_text_cache_clearing():
    """测试 Text 组件在 text 属性更新时清除 _measured_size"""
    text_value, set_text = create_signal("initial")
    comp = Text(text=text_value, font_size=16)

    comp._measured_size = (100, 50)
    assert comp._measured_size == (100, 50)

    set_text("updated")
    assert comp._measured_size is None, "text 变化时 _measured_size 应该被清除"


def test_font_size_cache_clearing():
    """测试 font_size 属性更新时的缓存清除"""
    comp = Text(text="test", font_size=16)
    comp._measured_size = (100, 50)
    assert comp._measured_size == (100, 50)

    comp.font_size = 20
    assert comp._measured_size is None, "font_size 变化时 _measured_size 应该被清除"


def test_type_change_clears_cache():
    """测试 type 属性更新时的缓存清除"""
    comp = Text(text="test", font_size=16)
    comp._measured_size = (100, 50)
    comp._lines = ["line1"]

    assert comp._measured_size == (100, 50)

    comp.text = "new text"
    assert comp._measured_size is None, "text 变化时 _measured_size 应被清除"


def test_non_cached_props_no_clearing():
    """测试不影响测量的属性不会清除缓存"""
    comp = Text(text="test", font_size=16)
    comp.custom_prop = "value"
    comp._measured_size = (100, 50)
    comp._lines = ["line1"]

    assert comp._measured_size == (100, 50)

    comp.custom_prop = "new_value"
    assert comp._measured_size == (100, 50), "custom_prop 变化时不应该清除 _measured_size"
