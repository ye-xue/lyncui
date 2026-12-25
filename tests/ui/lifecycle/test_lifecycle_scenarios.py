"""T1.5 生命周期回归场景。

覆盖：挂载→卸载→重挂载、运行期子树替换、控制流条件翻转 / 列表增删、
浮层 show→hide→dispose→re-show、窗口关闭统一卸载。

这些场景在 T1.1–T1.4 修复前至少有一个失败：
- 控制流重复存储（T1.3 前 ``all_children`` 含重复身份，resize/遍历双次）；
- ``unmount`` 异常阻断清理（T1.4 前子组件 ``on_unmount`` 抛错即跳过后续清理）；
- 运行期替换/浮层销毁生命周期不闭合（T1.2 前裸改 ``_children``）；
- 订阅不随行/分支释放（T1.1 前控制流 builder 内 memo 无 owner）。
"""

import pytest

from lyncui import create_memo, create_signal
from lyncui.ui import For, Show, Window
from lyncui.ui.control_flow import Match, Switch
from tests.ui.lifecycle.lifecycle_asserts import (
    LifecycleProbe,
    assert_no_orphan_subscriptions,
    assert_subtree_mounted,
    assert_subtree_unmounted,
    count_lifecycle,
)


def test_mount_unmount_remount_rebuilds_bindings():
    value, set_value = create_signal("v")
    child = LifecycleProbe("child")
    root = LifecycleProbe("root", children=[child])
    root.text = value

    root.mount()
    assert_subtree_mounted(root)
    assert_no_orphan_subscriptions(value, expected=1)
    assert count_lifecycle(root) == (1, 0)
    assert count_lifecycle(child) == (1, 0)

    set_value("v2")
    assert root.text == "v2"

    root.unmount()
    assert_subtree_unmounted(root)
    assert_no_orphan_subscriptions(value)
    assert count_lifecycle(root) == (1, 1)
    assert count_lifecycle(child) == (1, 1)

    set_value("v3")
    assert root.text == "v2", "卸载后不应继续响应"

    root.mount()
    assert_subtree_mounted(root)
    assert_no_orphan_subscriptions(value, expected=1)
    assert count_lifecycle(root) == (2, 1)
    assert count_lifecycle(child) == (2, 1)
    assert root.text == "v3", "remount 应同步最新值"

    set_value("v4")
    assert root.text == "v4", "remount 后绑定应继续响应"


def test_runtime_replace_child_unmounts_old_and_mounts_new():
    value, set_value = create_signal("bound")
    parent = LifecycleProbe("parent")
    old = LifecycleProbe("old")
    old.text = value
    parent.add_child(old)
    parent.mount()
    assert_no_orphan_subscriptions(value, expected=1)

    new = LifecycleProbe("new")
    parent.replace_child(old, new)

    assert count_lifecycle(old) == (1, 1)
    assert_subtree_unmounted(old)
    assert_no_orphan_subscriptions(value)
    set_value("ignored")
    assert old.text == "bound", "已卸载子树不应继续响应"

    assert count_lifecycle(new) == (1, 0)
    assert_subtree_mounted(parent)
    assert parent.children == [new]


def test_show_toggle_unmounts_and_rebuilds_branch():
    visible, set_visible = create_signal(True)
    created = []

    def build():
        probe = LifecycleProbe("branch")
        created.append(probe)
        return probe

    show = Show(when=visible, builder=build)
    show.mount()
    first = created[-1]
    assert count_lifecycle(first) == (1, 0)
    assert show.children == [first]

    set_visible(False)
    assert count_lifecycle(first) == (1, 1)
    assert_subtree_unmounted(first)
    assert show.children == []

    set_visible(True)
    second = created[-1]
    assert second is not first
    assert count_lifecycle(second) == (1, 0)
    assert show.children == [second]


def test_switch_branch_flip_unmounts_old_and_mounts_new():
    branch, set_branch = create_signal(0)
    made = {}

    def build(key):
        def _build():
            probe = LifecycleProbe(str(key))
            made[key] = probe
            return probe

        return _build

    switch = Switch(
        cases=[
            Match(when=create_memo(lambda: branch() == 0), builder=build(0)),
            Match(when=create_memo(lambda: branch() == 1), builder=build(1)),
        ]
    )
    switch.mount()
    first = made[0]
    assert count_lifecycle(first) == (1, 0)
    assert switch.children == [first]

    set_branch(1)
    assert count_lifecycle(first) == (1, 1)
    assert_subtree_unmounted(first)
    assert count_lifecycle(made[1]) == (1, 0)
    assert switch.children == [made[1]]


def test_for_add_remove_mounts_and_unmounts_rows():
    items, set_items = create_signal(["A", "B"])
    made = {}

    def build(item, index):
        probe = LifecycleProbe(item)
        made[item] = probe
        return probe

    for_comp = For(each=items, key=lambda item: item, builder=build)
    for_comp.mount()

    assert count_lifecycle(made["A"]) == (1, 0)
    assert count_lifecycle(made["B"]) == (1, 0)
    row_a = made["A"]

    set_items(["A", "C"])
    assert made["A"] is row_a, "key 未变应复用行实例"
    assert count_lifecycle(row_a) == (1, 0)
    assert count_lifecycle(made["B"]) == (1, 1)
    assert_subtree_unmounted(made["B"])
    assert count_lifecycle(made["C"]) == (1, 0)

    set_items([])
    assert count_lifecycle(row_a) == (1, 1)
    assert count_lifecycle(made["C"]) == (1, 1)
    assert for_comp.children == []


def test_for_row_churn_does_not_leak_subscriptions():
    """T1.1 回归：反复增删行后，builder 内 memo 的订阅数不随行数增长。"""
    source, _set_source = create_signal(0)
    items, set_items = create_signal(list(range(100)))

    def build(item, index):
        return LifecycleProbe(text=create_memo(lambda: f"{item}:{source()}"))

    for_comp = For(each=items, key=lambda item: item, builder=build)
    for_comp.mount()
    assert_no_orphan_subscriptions(source, expected=100)

    for round_no in range(10):
        set_items([round_no * 100 + i for i in range(100)])
        assert_no_orphan_subscriptions(source, expected=100)

    set_items([])
    assert_no_orphan_subscriptions(source)
    assert for_comp.children == []


def test_overlay_show_hide_dispose_and_reshow(headless_runner):
    win = Window(title="lifecycle", width=320, height=240)
    runner = headless_runner(win)
    runner.pump_frame()

    overlay = LifecycleProbe("overlay")
    win.show_overlay(overlay, layer="tooltip")
    assert win.overlays == (overlay,)
    assert overlay.visible is True
    assert count_lifecycle(overlay) == (1, 0)
    assert overlay._is_mounted

    win.overlay_host.release(overlay)
    assert overlay.visible is False
    assert win.overlays == ()
    assert count_lifecycle(overlay) == (1, 0), "hide 不销毁（保留状态与层）"

    win.overlay_host.dispose(overlay)
    assert count_lifecycle(overlay) == (1, 1)

    # O2.3：dispose 是终态，必须创建新实例
    with pytest.raises(RuntimeError):
        win.show_overlay(overlay, layer="tooltip")

    replacement = LifecycleProbe("overlay")
    win.show_overlay(replacement, layer="tooltip")
    assert replacement.visible is True
    assert win.overlays == (replacement,)
    assert count_lifecycle(replacement) == (1, 0)


def test_window_close_unmounts_content_and_overlays(headless_runner):
    content = LifecycleProbe("content")
    win = Window(title="lifecycle", width=320, height=240, child=content)
    runner = headless_runner(win)
    runner.pump_frame()

    overlay = LifecycleProbe("overlay")
    win.show_overlay(overlay, layer="tooltip")
    assert count_lifecycle(content) == (1, 0)
    assert count_lifecycle(overlay) == (1, 0)

    win.close()

    assert count_lifecycle(content) == (1, 1)
    assert count_lifecycle(overlay) == (1, 1)
    assert_subtree_unmounted(content)
    assert win.overlays == ()


def test_unmount_error_does_not_block_siblings():
    """T1.4 回归：单个子组件 on_unmount 抛错不得阻断兄弟卸载与清理段。"""

    class _Boom(LifecycleProbe):
        def on_unmount(self):
            super().on_unmount()
            raise RuntimeError("boom")

    boom = _Boom("boom")
    sibling = LifecycleProbe("sibling")
    root = LifecycleProbe("root", children=[boom, sibling])
    root.mount()

    root.unmount()  # T1.4 前会向调用方抛出 RuntimeError

    assert count_lifecycle(boom) == (1, 1)
    assert count_lifecycle(sibling) == (1, 1)
    assert_subtree_unmounted(root)


def test_orphan_subscription_assertion_detects_leak():
    value, _set_value = create_signal(1)
    probe = LifecycleProbe(text=value)
    probe.mount()

    with pytest.raises(AssertionError):
        assert_no_orphan_subscriptions(value)

    probe.unmount()
    assert_no_orphan_subscriptions(value)


def test_subtree_assertions_detect_state_mismatch():
    root = LifecycleProbe("root", children=[LifecycleProbe("child")])
    root.mount()

    with pytest.raises(AssertionError):
        assert_subtree_unmounted(root)

    root.unmount()
    with pytest.raises(AssertionError):
        assert_subtree_mounted(root)
