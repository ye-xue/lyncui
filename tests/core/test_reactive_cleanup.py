"""测试响应式组件的生命周期管理和清理机制"""

from lyncui import create_signal
from lyncui.ui import Button, Column, Text, Window


def test_reactive_cleanup():
    """测试响应式组件的清理机制"""
    count, set_count = create_signal(0)
    text_comp = Text(text=count)

    assert text_comp.text == 0

    set_count(1)
    assert text_comp.text == 1

    if hasattr(text_comp, "unmount"):
        text_comp.unmount()
        if hasattr(text_comp, "_reactive_bindings"):
            assert len(text_comp._reactive_bindings) == 0, "清理后订阅应为0"

    set_count(2)
    assert text_comp.text == 1, "unmount 后不应再更新"


def test_window_with_reactive_components():
    """测试 Window 中使用响应式组件"""
    count, set_count = create_signal(0)

    window = Window(
        title="响应式测试",
        width=400,
        height=300,
        children=[
            Column(padding=20, children=[Text(text=count), Button(text="+1", on_click=lambda e=None: set_count(count() + 1))])
        ],
    )

    assert window.title == "响应式测试"
    assert len(window.children) > 0

    column = window.children[0]
    assert len(column.children) == 2

    text_comp = column.children[0]
    if hasattr(text_comp, "_reactive_subscriptions"):
        assert len(text_comp._reactive_subscriptions) > 0, "应有响应式订阅"


def test_remount_restores_bindings():
    """【行为锁定】unmount 保留 getter，重新 mount 自动重建响应式绑定（绑定可重建语义）

    unmount 只清理订阅、保留属性绑定的 getter；再次 mount 时按保留的 getter
    重建订阅并同步最新值，同一实例可安全"移除→重新加入"组件树。
    """
    count, set_count = create_signal(0)
    comp = Text(text=count)
    comp.mount()
    assert comp.text == 0

    comp.unmount()
    set_count(1)
    assert comp.text == 0, "unmount 后订阅已清理，不再更新"

    comp.mount()
    assert comp.text == 1, "remount 后按保留的 getter 重建订阅并同步最新值"

    set_count(2)
    assert comp.text == 2, "remount 后继续响应数据变化"
