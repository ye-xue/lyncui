"""T1.5 生命周期回归断言工具（供后续任务复用）。

组件生命周期以 ``_is_mounted`` 为准；计数组件使用 :class:`LifecycleProbe`
（挂载 / 卸载次数），订阅泄漏用 :func:`assert_no_orphan_subscriptions` 检查
signal 的 owner 集合。

用法::

    probe = LifecycleProbe("content")
    parent.mount()
    assert_subtree_mounted(parent)
    assert count_lifecycle(probe) == (1, 0)

    parent.unmount()
    assert_subtree_unmounted(parent)
    assert count_lifecycle(probe) == (1, 1)
"""

from typing import Callable, List, Optional, Tuple

from lyncui.ui import Component, Text

__all__ = [
    "LifecycleProbe",
    "assert_no_orphan_subscriptions",
    "assert_subtree_mounted",
    "assert_subtree_unmounted",
    "count_lifecycle",
]


class LifecycleProbe(Text):
    """记录 mount / unmount 次数的最小组件，可挂任意子树。"""

    def __init__(self, text="probe", children: Optional[List[Component]] = None):
        super().__init__(text=text)
        for child in children or []:
            self.add_child(child)
        self.mount_count = 0
        self.unmount_count = 0

    def on_mount(self):
        self.mount_count += 1

    def on_unmount(self):
        self.unmount_count += 1


def count_lifecycle(comp: Component) -> Tuple[int, int]:
    """返回 ``(mount 次数, unmount 次数)``；组件须为 :class:`LifecycleProbe`。"""
    try:
        return int(comp.mount_count), int(comp.unmount_count)  # type: ignore[attr-defined]
    except AttributeError as e:
        raise TypeError(f"{type(comp).__name__} 未记录生命周期计数，请使用 LifecycleProbe") from e


def assert_subtree_mounted(comp: Component) -> None:
    """断言组件及其全部后代均处于已挂载状态。"""
    assert comp._is_mounted, f"{type(comp).__name__} 未挂载"
    for child in comp.all_children:
        assert_subtree_mounted(child)


def assert_subtree_unmounted(comp: Component) -> None:
    """断言组件及其全部后代均处于未挂载状态。"""
    assert not comp._is_mounted, f"{type(comp).__name__} 仍处于挂载状态"
    for child in comp.all_children:
        assert_subtree_unmounted(child)


def assert_no_orphan_subscriptions(signal: Callable, expected: int = 0) -> None:
    """断言 signal 的订阅 owner 数量为 ``expected``（默认 0 = 无泄漏）。"""
    node = getattr(signal, "_signal_node", None)
    assert node is not None, "需要 create_signal 返回的 getter"
    assert len(node._owned) == expected, (
        f"signal 订阅数 {len(node._owned)} != {expected}（可能存在未清理的绑定/effect）"
    )
