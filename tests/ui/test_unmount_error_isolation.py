"""T1.4：unmount 异常隔离与清理段保证。

策略：子组件 ``unmount`` / 自身 ``on_unmount`` 抛出的异常记录日志后继续，
不向调用方传播；绑定 / lifecycle owner / effect / 动画停止一定执行。
"""

from lyncui import create_signal
from lyncui.ui import Text


class _UnmountBoom(Text):
    def __init__(self, text="boom"):
        super().__init__(text=text)
        self.unmounted = False

    def on_unmount(self):
        self.unmounted = True
        raise RuntimeError(f"boom:{self.text}")


class _Probe(Text):
    def __init__(self, text="probe"):
        super().__init__(text=text)
        self.unmounted = False

    def on_unmount(self):
        self.unmounted = True


class _EffectParent(Text):
    """带属性绑定 / effect / 动画停止钩子的父组件"""

    def __init__(self, text="parent", children=None):
        super().__init__(text=text)
        for child in children or []:
            self.add_child(child)
        self.events = []
        self.stop_calls = 0

    def on_mount(self):
        def effect():
            return lambda: self.events.append("effect")

        self.create_effect(effect)

    def _stop_animation(self):
        self.stop_calls += 1


def test_child_unmount_error_does_not_block_parent_cleanup():
    value, _set_value = create_signal("bound")
    boom = _UnmountBoom()
    parent = _EffectParent(text=value, children=[boom])

    parent.mount()
    assert boom._is_mounted
    assert "text" in parent._reactive_bindings

    parent.unmount()

    assert boom.unmounted and not boom._is_mounted
    assert not parent._is_mounted
    assert parent.events == ["effect"]
    assert parent.stop_calls == 1
    assert parent._reactive_bindings == {}
    assert "text" in parent._detached_bindings


def test_sibling_unmount_continues_after_error():
    boom = _UnmountBoom("first")
    probe = _Probe("second")
    parent = Text(text="p")
    parent.add_child(boom)
    parent.add_child(probe)

    parent.mount()
    parent.unmount()

    assert boom.unmounted and probe.unmounted
    assert not parent._is_mounted


def test_parent_on_unmount_error_still_cleans_up():
    class _BoomParent(_EffectParent):
        def on_unmount(self):
            raise RuntimeError("parent boom")

    child = _Probe()
    parent = _BoomParent(children=[child])
    parent.mount()

    parent.unmount()

    assert child.unmounted
    assert not parent._is_mounted
    assert parent.events == ["effect"]
    assert parent.stop_calls == 1
    assert parent._reactive_bindings == {}


def test_repeated_unmount_after_error_stays_consistent():
    boom = _UnmountBoom()
    parent = _EffectParent(children=[boom])
    parent.mount()
    parent.unmount()
    parent.unmount()

    assert not parent._is_mounted
    assert boom.unmounted
    assert parent._reactive_bindings == {}
