"""控制流子组件存储去重回归。

控制流组件（Show / Switch / For / Index / Visible / Provider /
ErrorBoundary）统一以 ``_children`` 作为唯一存储，``all_children``
不得包含重复身份，窗口 resize 通知不得对同一子组件调用两次。
"""

import pytest

from lyncui.core.context import create_context
from lyncui.ui import (
    ErrorBoundary,
    For,
    Index,
    Provider,
    Show,
    Text,
    Visible,
)
from lyncui.ui.control_flow import Match, Switch


class ResizeProbe(Text):
    """记录 resize 通知次数的叶子组件。"""

    def __init__(self, text=""):
        super().__init__(text=text)
        self.resize_count = 0

    def on_window_resize(self, new_width, new_height, old_width, old_height):
        self.resize_count += 1


def _notify_resize(component, args=(800, 600, 640, 480)):
    component.on_window_resize(*args)
    for child in component.all_children:
        _notify_resize(child, args)


def _all_descendants(component):
    for child in component.all_children:
        yield child
        yield from _all_descendants(child)


def _show():
    return Show(when=True, builder=lambda: ResizeProbe("show"))


def _switch():
    return Switch(cases=[Match(when=True, builder=lambda: ResizeProbe("switch"))])


def _for():
    return For(each=["a", "b"], builder=lambda item: ResizeProbe(item))


def _index():
    return Index(each=["a", "b"], builder=lambda item: ResizeProbe("index"))


def _visible():
    return Visible(when=True, children=[ResizeProbe("v1"), ResizeProbe("v2")])


def _provider():
    return Provider(
        context=create_context("ctrl-storage"),
        value=1,
        child=lambda: ResizeProbe("provider"),
    )


def _error_boundary():
    return ErrorBoundary(child=lambda: ResizeProbe("boundary"))


@pytest.mark.parametrize(
    "factory",
    [_show, _switch, _for, _index, _visible, _provider, _error_boundary],
    ids=["show", "switch", "for", "index", "visible", "provider", "boundary"],
)
def test_all_children_have_no_duplicate_identity(factory):
    control = factory()
    control.mount()

    children = control.all_children
    assert children, "控制流组件应至少包含一个子组件"
    assert len({id(child) for child in children}) == len(children)


@pytest.mark.parametrize(
    "factory",
    [_show, _switch, _for, _index, _visible, _provider, _error_boundary],
    ids=["show", "switch", "for", "index", "visible", "provider", "boundary"],
)
def test_resize_notified_once_per_child(factory):
    control = factory()
    control.mount()

    probes = [child for child in _all_descendants(control) if isinstance(child, ResizeProbe)]
    assert len(probes) == len({id(probe) for probe in probes})
    assert probes

    _notify_resize(control)

    for probe in probes:
        assert probe.resize_count == 1


def test_control_flow_children_only_stored_in_children():
    """子组件只存在于 ``_children``，``virtual_children`` 不再重复暴露。"""
    show = _show()
    show.mount()
    assert show.virtual_children == []
    assert len(show.children) == 1
