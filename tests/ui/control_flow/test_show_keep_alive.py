"""``Show(keep_alive=True)`` 契约（A3）

- 条件切换不销毁子实例（身份不变）；
- 隐藏时布局收缩为 0，恢复后 bounds 与隐藏前一致；
- ``keep_alive=True`` 与 ``fallback`` 互斥（构造期与运行时都报错）；
- 卸载仍销毁子树并清理 owner。
"""

import pytest

from lyncui.ui import BoxConstraints, Container, Show


def _show(when=True, keep_alive=True):
    return Show(
        when=when,
        keep_alive=keep_alive,
        builder=lambda: Container(width=60, height=40),
    )


def test_when_toggle_keeps_child_identity():
    show = _show()
    show.mount()
    child = show.children[0]

    show.when = False
    assert show.children == [child]
    assert child.visible is False

    show.when = True
    assert show.children == [child]
    assert child.visible is True


def test_hidden_collapses_layout_and_restores_bounds():
    show = _show()
    show.mount()
    constraints = BoxConstraints(0, 500, 0, 400)

    assert show.layout(constraints) == (60, 40)
    child = show.children[0]
    bounds = (child.offset_x, child.offset_y, child.width, child.height)

    show.when = False
    assert show.layout(constraints) == (0, 0)

    show.when = True
    assert show.layout(constraints) == (60, 40)
    assert (child.offset_x, child.offset_y, child.width, child.height) == bounds


def test_initial_false_builds_hidden_and_reuses_on_show():
    show = _show(when=False)
    show.mount()
    assert len(show.children) == 1
    child = show.children[0]
    assert child.visible is False

    show.when = True
    assert show.children == [child]
    assert child.visible is True


def test_keep_alive_with_fallback_rejected_at_construction():
    with pytest.raises(ValueError):
        Show(
            when=True,
            keep_alive=True,
            fallback=lambda: Container(width=1, height=1),
            builder=lambda: Container(),
        )


def test_keep_alive_and_fallback_runtime_conflicts_rejected():
    with_fallback = Show(when=True, builder=lambda: Container(), fallback=lambda: Container())
    with pytest.raises(ValueError):
        with_fallback.keep_alive = True

    keep_alive_show = _show()
    with pytest.raises(ValueError):
        keep_alive_show.fallback = lambda: Container()


def test_default_still_destroys_child():
    show = _show(keep_alive=False)
    show.mount()
    assert len(show.children) == 1

    show.when = False
    assert show.children == []


def test_unmount_destroys_kept_subtree_and_owner():
    show = _show()
    show.mount()
    show.when = False
    assert show.children

    show.unmount()
    assert show.children == []
    assert show._child_owner is None
