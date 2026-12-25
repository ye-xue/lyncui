"""测试组件自动响应式订阅功能"""

from lyncui import create_memo, create_signal
from lyncui.ui.display.text import Text


def test_component_auto_subscription():
    """测试组件在初始化时自动订阅响应式属性"""
    text_signal, set_text = create_signal("初始文本")
    text_comp = Text(text=text_signal)

    assert text_comp.text == "初始文本"

    set_text("新文本")
    assert text_comp.text == "新文本"


def test_component_multiple_reactive_props():
    """测试组件同时订阅多个响应式属性"""
    text_signal, set_text = create_signal("Hello")
    max_width_signal, set_max_width = create_signal(200)

    text_comp = Text(text=text_signal, max_width=max_width_signal)

    assert text_comp.text == "Hello"
    assert text_comp.max_width == 200

    set_text("World")
    assert text_comp.text == "World"

    set_max_width(300)
    assert text_comp.max_width == 300


def test_component_mixed_reactive_static():
    """测试组件混合使用响应式和静态值"""
    text_signal, set_text = create_signal("响应式文本")
    text_comp = Text(text=text_signal, font_size=16)

    assert text_comp.text == "响应式文本"
    assert text_comp.font_size == 16

    set_text("更新后的文本")
    assert text_comp.text == "更新后的文本"
    assert text_comp.font_size == 16


def test_component_cleanup():
    """测试组件销毁时清理订阅"""
    text_signal, set_text = create_signal("测试文本")
    text_comp = Text(text=text_signal)

    assert len(text_comp._reactive_bindings) > 0

    text_comp.unmount()
    assert len(text_comp._reactive_bindings) == 0

    old_value = text_comp.text
    set_text("新文本")
    assert text_comp.text == old_value, "清理后组件不应再响应 Signal 变化"


def test_memo_subscription():
    """测试组件订阅 Memo"""
    first_name, set_first = create_signal("张")
    last_name, set_last = create_signal("三")
    full_name = create_memo(lambda: f"{first_name()} {last_name()}")

    text_comp = Text(text=full_name)
    assert text_comp.text == "张 三"

    set_first("李")
    assert text_comp.text == "李 三"

    set_last("四")
    assert text_comp.text == "李 四"
