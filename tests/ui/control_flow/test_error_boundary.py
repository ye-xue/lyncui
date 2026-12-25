"""ErrorBoundary 组件测试

覆盖：effect 异常切 fallback、builder 异常、reset 恢复、错误状态信号、
嵌套边界最近优先、无边界时行为回归。
"""

import logging

from lyncui import create_effect, create_signal
from lyncui.ui import Column
from lyncui.ui.control_flow import ErrorBoundary
from lyncui.ui.display.text import Text


def _child_text(boundary):
    return boundary.children[0].text


def test_effect_error_shows_fallback():
    """子树 effect 抛异常 → 切换 fallback(e)"""
    trigger, set_trigger = create_signal(0)

    def make_child():
        def watch():
            value = trigger()
            if value >= 1:
                raise ValueError(f"boom-{value}")
            return None

        create_effect(watch)
        return Text(text="ok")

    b = ErrorBoundary(fallback=lambda e: Text(text=f"err:{e}"), child=make_child)
    b.mount()
    assert _child_text(b) == "ok"

    set_trigger(1)
    assert _child_text(b) == "err:boom-1"
    assert isinstance(b.error(), ValueError)
    assert "boom-1" in str(b.error())


def test_builder_error_shows_fallback():
    """child builder 构造期间异常 → 切换 fallback(e)"""

    def make_child():
        raise RuntimeError("build-fail")

    b = ErrorBoundary(fallback=lambda e: Text(text=f"err:{e}"), child=make_child)
    b.mount()

    assert _child_text(b) == "err:build-fail"
    assert isinstance(b.error(), RuntimeError)


def test_reset_recovers():
    """reset() 清空错误并重建 child"""
    trigger, set_trigger = create_signal(0)

    def make_child():
        def watch():
            if trigger():
                raise ValueError("boom")
            return None

        create_effect(watch)
        return Text(text="ok")

    b = ErrorBoundary(fallback=lambda e: Text(text=f"err:{e}"), child=make_child)
    b.mount()

    set_trigger(1)
    assert _child_text(b) == "err:boom"

    set_trigger(0)  # 修复触发条件
    b.reset()
    assert b.error() is None
    assert _child_text(b) == "ok"

    # 再次出错仍可切换
    set_trigger(1)
    assert _child_text(b) == "err:boom"


def test_error_state_is_signal():
    """错误状态是响应式信号：可订阅"""
    trigger, set_trigger = create_signal(False)

    def make_child():
        def watch():
            if trigger():
                raise ValueError("x")
            return None

        create_effect(watch)
        return Text(text="ok")

    b = ErrorBoundary(fallback=lambda e: Text(text="err"), child=make_child)
    b.mount()

    seen = []
    create_effect(lambda: seen.append(b.error()))
    assert seen == [None]

    set_trigger(True)
    assert seen[-1] is not None and isinstance(seen[-1], ValueError)


def test_nested_boundaries_nearest_first():
    """嵌套边界：内层异常由内层处理，外层不受影响"""
    inner_trigger, set_inner_trigger = create_signal(False)

    def inner_child():
        def watch():
            if inner_trigger():
                raise ValueError("inner-boom")
            return None

        create_effect(watch)
        return Text(text="inner-ok")

    inner = ErrorBoundary(fallback=lambda e: Text(text=f"inner-fb:{e}"), child=inner_child)
    outer = ErrorBoundary(
        fallback=lambda e: Text(text=f"outer-fb:{e}"),
        child=lambda: Column(children=[Text(text="outer-ok"), inner]),
    )
    outer.mount()
    assert inner.children[0].text == "inner-ok"

    set_inner_trigger(True)

    assert inner.children[0].text == "inner-fb:inner-boom"
    assert outer.error() is None, "外层不应收到内层已处理的异常"
    assert outer.children[0]._children[1] is inner, "外层子树保持"


def test_without_boundary_logs_and_continues(caplog):
    """无边界时行为回归：记录日志且不中断其他 effect"""
    bad, set_bad = create_signal(False)
    count, set_count = create_signal(0)
    good_runs = []

    def bad_effect():
        if bad():
            raise ValueError("unhandled")

    create_effect(bad_effect)
    create_effect(lambda: good_runs.append(count()))

    with caplog.at_level(logging.ERROR, logger="lyncui"):
        set_bad(True)
    set_count(1)

    assert good_runs == [0, 1], "单个 effect 异常不应中断其他 effect"
    assert any("Error executing effect" in r.message for r in caplog.records)


def test_fallback_none_hides_on_error():
    """fallback=None：出错时整体隐藏"""
    b = ErrorBoundary(child=lambda: Text(text="ok"))
    b.mount()
    assert _child_text(b) == "ok"

    b._handle_error(ValueError("x"))
    assert b.children == []
    assert b.visible is False


def test_child_must_return_component():
    """child 返回非 Component 抛 TypeError（防拼写错误静默失败）"""
    import pytest

    b = ErrorBoundary(child=lambda: "not a component")
    with pytest.raises(TypeError, match="Component"):
        b.mount()
