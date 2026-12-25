"""测试响应式标识功能

验证 Signal 和 Memo getter 是否被正确识别为响应式（is_reactive）
"""

from lyncui import create_memo, create_signal
from lyncui.core import is_reactive


def test_signal_identifier():
    """测试 Signal getter 的标识"""
    count, set_count = create_signal(0)

    assert is_reactive(count), "Signal getter 应该被识别为响应式"


def test_memo_identifier():
    """测试 Memo getter 的标识"""
    count, set_count = create_signal(5)
    double = create_memo(lambda: count() * 2)

    assert is_reactive(double), "Memo getter 应该被识别为响应式"


def test_non_reactive_values():
    """测试非响应式值的判断"""
    test_values = [
        ("字符串", "hello"),
        ("整数", 123),
        ("浮点数", 3.14),
        ("列表", [1, 2, 3]),
        ("字典", {"key": "value"}),
        ("普通函数", lambda: 1),
        ("None", None),
    ]

    for name, value in test_values:
        assert not is_reactive(value), f"{name} 不应该被识别为响应式"


def test_component_with_reactive_props():
    """测试组件中使用响应式标识"""

    count, set_count = create_signal(42)
    message = create_memo(lambda: f"Count is {count()}")

    assert is_reactive(count)
    assert is_reactive(message)

    static_text = "Hello"
    assert not is_reactive(static_text)
