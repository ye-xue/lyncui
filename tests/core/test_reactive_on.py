"""测试 SolidJS 风格的 on() 监听包装器"""

import pytest

from lyncui import (
    Component,
    create_effect,
    create_memo,
    create_signal,
    on,
)
from lyncui.core import batch
from lyncui.ui.display.text import Text


def test_on_immediate_first_run():
    """即时模式:首轮执行一次,之后每次变化触发,回调收到 (input, prev_input, prev_value)"""
    count, set_count = create_signal(0)
    calls = []

    create_effect(on(count, lambda v, prev, pv: calls.append((v, prev, pv))))
    assert calls == [(0, None, None)]

    set_count(5)
    assert calls == [(0, None, None), (5, 0, None)]

    set_count(9)
    assert calls == [(0, None, None), (5, 0, None), (9, 5, None)]


def test_on_prev_value_chain():
    """prev_value 是上次 fn 的返回值"""
    count, set_count = create_signal(1)
    calls = []

    def fn(value, prev_input, prev_value):
        calls.append((value, prev_input, prev_value))
        return value * 10

    create_effect(on(count, fn))

    set_count(2)
    assert calls == [(1, None, None), (2, 1, 10)]

    set_count(3)
    assert calls == [(1, None, None), (2, 1, 10), (3, 2, 20)]


def test_on_defer_lazy():
    """defer=True:首轮只记录初始值不回调;第二次触发时 prev_input 为创建时初始值"""
    count, set_count = create_signal(0)
    calls = []

    create_effect(on(count, lambda v, prev, pv: calls.append((v, prev, pv)), defer=True))
    assert calls == [], "defer 首轮不应回调"

    set_count(7)
    assert calls == [(7, 0, None)]

    set_count(9)
    assert calls == [(7, 0, None), (9, 7, None)]


def test_on_multi_source():
    """多源:任一变化触发,input / prev_input 为列表"""
    a, set_a = create_signal(1)
    b, set_b = create_signal("x")
    calls = []

    create_effect(on([a, b], lambda vals, prevs, pv: calls.append((vals, prevs, pv))))
    assert calls == [([1, "x"], None, None)]

    set_a(10)
    assert calls == [([1, "x"], None, None), ([10, "x"], [1, "x"], None)]

    set_b("y")
    assert calls[-1] == ([10, "y"], [10, "x"], None)


def test_on_tuple_deps():
    """元组形式的多源依赖与列表等价"""
    a, set_a = create_signal(1)
    b, set_b = create_signal(2)
    calls = []

    create_effect(on((a, b), lambda vals, prevs, pv: calls.append(vals)))

    set_b(20)
    assert calls == [[1, 2], [1, 20]]


def test_on_narrows_dependencies():
    """依赖收窄:fn 内部读取的其他信号不建立依赖"""
    count, set_count = create_signal(0)
    other, set_other = create_signal("x")
    calls = []

    create_effect(on(count, lambda v, prev, pv: calls.append((v, other()))))

    set_other("y")
    assert calls == [(0, "x")], "fn 内部读取不应建立依赖"

    set_count(1)
    assert calls == [(0, "x"), (1, "y")]


def test_on_cleanup_fn():
    """fn 返回清理函数:重跑前执行,stop 时执行,之后不再触发"""
    count, set_count = create_signal(0)
    calls = []

    def fn(value, prev_input, prev_value):
        calls.append(value)

        def cleanup():
            calls.append("cleanup")

        return cleanup

    stop = create_effect(on(count, fn))
    assert calls == [0]

    set_count(1)
    assert calls == [0, "cleanup", 1]

    stop()
    assert calls == [0, "cleanup", 1, "cleanup"]

    set_count(2)
    assert calls == [0, "cleanup", 1, "cleanup"], "stop 后不应再触发"


def test_on_batch_coalescing():
    """batch 内多次写入只触发一次"""
    count, set_count = create_signal(0)
    calls = []

    create_effect(on(count, lambda v, prev, pv: calls.append(v)))

    with batch():
        set_count(1)
        set_count(2)

    assert calls == [0, 2]


def test_on_equal_value_no_trigger():
    """等值写入不触发(信号层 is/== 短路)"""
    count, set_count = create_signal(5)
    items, set_items = create_signal([1, 2])
    calls = []
    list_calls = []

    create_effect(on(count, lambda v, prev, pv: calls.append(v)))
    create_effect(on(items, lambda v, prev, pv: list_calls.append(v)))

    set_count(5)  # is + == 短路
    set_items([1, 2])  # == 内容相等短路

    assert calls == [5]
    assert list_calls == [[1, 2]]


def test_on_memo_source():
    """memo 作为依赖源"""
    count, set_count = create_signal(2)
    double = create_memo(lambda: count() * 2)
    calls = []

    create_effect(on(double, lambda v, prev, pv: calls.append((v, prev))))
    assert calls == [(4, None)]

    set_count(3)
    assert calls == [(4, None), (6, 4)]


def test_on_with_component_lifecycle():
    """组件内 create_effect(on(...)):unmount 后自动停止"""
    count, set_count = create_signal(0)
    calls = []

    comp = Text(text="hello")
    comp.create_effect(on(count, lambda v, prev, pv: calls.append(v), defer=True))
    assert calls == []

    set_count(1)
    assert calls == [1]

    comp.unmount()
    set_count(2)
    assert calls == [1], "unmount 后不应再触发"


def test_on_component_unmount_cleanup_fn():
    """组件 unmount 时也执行 on 回调返回的清理函数"""
    count, set_count = create_signal(0)
    calls = []

    def fn(value, prev_input, prev_value):
        calls.append(value)

        def cleanup():
            calls.append("cleanup")

        return cleanup

    comp = Text(text="hello")
    comp.create_effect(on(count, fn, defer=True))

    set_count(1)
    assert calls == [1]

    comp.unmount()
    assert calls == [1, "cleanup"], "unmount 应执行 pending 的清理函数"


def test_on_type_errors():
    """dep 或 fn 非可调用抛 TypeError"""
    count, _ = create_signal(0)

    with pytest.raises(TypeError):
        on(123, lambda v, prev, pv: None)  # type: ignore[arg-type]

    with pytest.raises(TypeError):
        on(count, "not callable")  # type: ignore[arg-type]


def test_on_with_create_memo():
    """on 也可用于 create_memo"""
    count, set_count = create_signal(1)
    calls = []

    derived = create_memo(
        on(count, lambda v, prev, pv: calls.append((v, prev, pv)) or v * 10)
    )
    assert derived() == 10
    assert calls == [(1, None, None)]

    set_count(2)
    assert derived() == 20
    assert calls == [(1, None, None), (2, 1, 10)]


def test_on_standalone_call():
    """包装函数脱离 effect 单独调用:直通执行并维护 prev 状态"""
    count, set_count = create_signal(0)
    calls = []

    wrapped = on(count, lambda v, prev, pv: calls.append((v, prev, pv)))

    wrapped()
    set_count(5)
    wrapped()

    assert calls == [(0, None, None), (5, 0, None)]


def test_on_owner_nesting_default():
    """默认(非 detached)在 effect 内创建的 on 监听遵循 SolidJS 嵌套语义:
    父 effect 重跑时旧内层监听被级联清理,不再触发"""
    outer, set_outer = create_signal(0)
    inner, set_inner = create_signal(0)
    calls = []

    def outer_fn():
        # 条件创建:仅当 outer == 1 时创建内层 on 监听
        if outer() == 1:
            create_effect(on(inner, lambda v, prev, pv: calls.append(v), defer=True))

    create_effect(outer_fn)
    assert calls == []

    set_outer(1)  # 外层重跑:创建内层监听
    set_inner(5)
    assert calls == [5]

    set_outer(2)  # 外层重跑:旧内层监听被级联清理,且条件不满足不再重建
    set_inner(6)
    assert calls == [5], "父 effect 重跑后旧的内层监听应被级联清理"


def test_on_component_isinstance():
    """Component 子类同样可以使用 create_effect(on(...))"""
    count, set_count = create_signal(0)
    calls = []

    class MyComponent(Component):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.create_effect(on(count, lambda v, prev, pv: calls.append(v), defer=True))

    comp = MyComponent()
    assert calls == []

    set_count(3)
    assert calls == [3]

    comp.unmount()
    set_count(4)
    assert calls == [3], "unmount 后不应再触发"
