"""测试 Component.unmount() 方法及响应式订阅清理"""

from lyncui import create_signal
from lyncui.ui.core import Component
from lyncui.ui.display.text import Text


def test_unmount_method_exists():
    """测试 unmount 方法是否存在"""
    comp = Component()
    assert hasattr(comp, "unmount")
    assert hasattr(comp, "mount")
    comp.unmount()  # 不应抛异常


def test_reactive_subscription_cleanup():
    """测试响应式订阅的清理"""
    count, set_count = create_signal(0)
    text_comp = Text(text=count)

    assert text_comp.text == 0

    set_count(1)
    assert text_comp.text == 1

    text_comp.unmount()

    if hasattr(text_comp, "_reactive_bindings"):
        assert len(text_comp._reactive_bindings) == 0, "响应式订阅应被清理"

    set_count(2)
    assert text_comp.text == 1, "unmount 后不应再更新"
