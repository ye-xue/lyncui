"""响应式节点所有权闭环（TODO T1.1 / ADR 0001）

覆盖两条主路径：
- 控制流 builder 内创建的 memo / effect 随行/分支销毁；
- 组件 lifecycle owner 销毁后，remount 按 compute_fn 重建 memo。
"""

import gc
import weakref

import pytest

from lyncui import create_effect, create_memo, create_signal
from lyncui.ui import Text
from lyncui.ui.control_flow import For, Show


class _Probe:
    """被 compute_fn 闭包捕获的探针，用 weakref 判断闭包是否可回收"""


def test_for_builder_memo_released_after_row_removal():
    """行删除后，builder 内创建的 memo 不再被源 signal 强引用（可回收）"""
    items, set_items = create_signal([{"id": 1}, {"id": 2}])
    counter, _set_counter = create_signal(0)
    refs = []

    def build(item):
        probe = _Probe()
        refs.append(weakref.ref(probe))
        return Text(text=create_memo(lambda: (probe, counter())[1]))

    f = For(each=items, key=lambda item: item["id"], builder=build)
    f.mount()
    assert len(refs) == 2

    set_items([])
    gc.collect()
    assert all(ref() is None for ref in refs), "行删除后 memo 闭包应可回收"


def test_for_builder_effect_released_on_row_removal():
    """行删除后，builder 内创建的 effect 不再响应信号"""
    items, set_items = create_signal([1, 2])
    tick, set_tick = create_signal(0)
    seen = []

    def build(item):
        create_effect(lambda: seen.append((item, tick())))
        return Text(text=str(item))

    f = For(each=items, builder=build)
    f.mount()
    set_tick(1)
    assert (1, 1) in seen and (2, 1) in seen

    set_items([])
    before = len(seen)
    set_tick(2)
    assert len(seen) == before, "行删除后 builder 内 effect 应已销毁"


def test_signal_subscriber_count_bounded_across_row_churn():
    """反复增删行后，源 signal 的订阅者数量不随轮次增长"""
    items, set_items = create_signal([])
    counter, _set_counter = create_signal(0)
    node = counter._signal_node  # type: ignore[attr-defined]

    f = For(each=items, builder=lambda item: Text(text=create_memo(lambda: counter())))
    f.mount()
    assert len(node._owned) == 0

    for _round in range(10):
        set_items([{"i": n} for n in range(20)])
        assert len(node._owned) == 20
        set_items([])
        assert len(node._owned) == 0, "行删除后 memo 订阅应全部解除"


def test_show_builder_memo_released_on_hide():
    """Show 分支隐藏后，builder 内创建的 memo 闭包应可回收"""
    visible, set_visible = create_signal(True)
    counter, _set_counter = create_signal(0)
    refs = []

    def build():
        probe = _Probe()
        refs.append(weakref.ref(probe))
        return Text(text=create_memo(lambda: (probe, counter())[1]))

    s = Show(when=visible, builder=build)
    s.mount()
    assert len(refs) == 1

    set_visible(False)
    gc.collect()
    assert refs[0]() is None, "分支隐藏后 memo 闭包应可回收"


def test_on_mount_memo_survives_unmount_remount():
    """on_mount 中创建的 memo 在 unmount → remount 后仍随源信号更新"""

    class Probe(Text):
        def on_mount(self):
            self.memo = create_memo(lambda: counter())
            self.text = self.memo

    counter, set_counter = create_signal(0)
    p = Probe()
    p.mount()
    assert p.text == 0

    set_counter(1)
    assert p.text == 1

    p.unmount()
    set_counter(2)
    assert p.text == 1, "unmount 后订阅已清理"

    p.mount()
    assert p.text == 2, "remount 后应按 compute_fn 重建 memo 并同步最新值"
    set_counter(3)
    assert p.text == 3, "remount 后继续响应源信号"


def test_disposed_memo_read_raises_instead_of_freezing():
    """已 dispose 的 memo 直接读取时报错（不静默返回冻结值）"""
    from lyncui.core.reactive import create_owner, owner_scope

    counter, _set_counter = create_signal(0)
    owner = create_owner()
    with owner_scope(owner):
        memo = create_memo(lambda: counter())
    assert memo() == 0

    owner.dispose()
    with pytest.raises(RuntimeError, match="已随其 owner 销毁"):
        memo()
