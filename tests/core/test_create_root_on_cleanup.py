"""create_root / on_cleanup 测试

覆盖：root 作用域隔离与 dispose 级联清理 / on_cleanup 在 effect 重跑、
memo 重算、create_root dispose、组件卸载时触发 / 无 owner 时报错。
"""

import logging

import pytest

from lyncui import Component, create_effect, create_memo, create_signal
from lyncui.core import create_root, on_cleanup


def test_create_root_returns_disposer_and_isolates():
    """create_root 内创建的 effect 归属 root；dispose 级联清理"""
    count, set_count = create_signal(0)
    runs = []

    def setup():
        create_effect(lambda: runs.append(count()))

    dispose = create_root(setup)
    assert runs == [0]

    set_count(1)
    assert runs == [0, 1]

    dispose()
    set_count(2)
    assert runs == [0, 1], "dispose 后 root 内 effect 应停止"


def test_create_root_isolates_from_outer_effect():
    """在 effect 内 create_root：root 不注册为外层 effect 的 child（作用域隔离）"""
    trigger, set_trigger = create_signal(0)
    inner_runs = []

    def outer():
        trigger()
        create_root(lambda: create_effect(lambda: inner_runs.append("inner")))

    dispose_outer = create_effect(outer)
    assert inner_runs == ["inner"]

    set_trigger(1)  # 外层重跑（不级联销毁 detached root 内的 effect）
    assert inner_runs == ["inner", "inner"], "root 内 effect 应独立重建"

    set_trigger(2)
    assert len(inner_runs) == 3, "root 内 effect 不受外层重跑级联影响"

    dispose_outer()
    set_trigger(3)
    assert len(inner_runs) == 3, "外层 dispose 不应影响 root（root 需自行 dispose）"


def test_create_root_nested_dispose_cascade():
    """嵌套 create_root：dispose 外层级联清理内层"""
    log = []

    def setup():
        create_root(lambda: create_effect(lambda: log.append("inner-effect")))
        on_cleanup(lambda: log.append("outer-cleanup"))

    dispose = create_root(setup)
    assert log == ["inner-effect"]

    dispose()
    assert "outer-cleanup" in log
    assert log.count("outer-cleanup") == 1


def test_on_cleanup_in_effect_runs_on_rerun_and_dispose():
    """effect 内 on_cleanup：重跑前执行一次，dispose 时再执行一次"""
    count, set_count = create_signal(0)
    cleanups = []

    dispose = create_effect(
        lambda: (count(), on_cleanup(lambda c=count(): cleanups.append(c)))
    )
    assert cleanups == []

    set_count(1)
    assert cleanups == [0], "重跑前应执行上一轮注册的 cleanup"

    set_count(2)
    assert cleanups == [0, 1]

    dispose()
    assert cleanups == [0, 1, 2], "dispose 应执行当前轮 cleanup"


def test_on_cleanup_in_memo_runs_on_recompute():
    """memo 内 on_cleanup：重算前执行"""
    count, set_count = create_signal(0)
    cleanups = []

    double = create_memo(
        lambda: (on_cleanup(lambda c=count(): cleanups.append(c)), count() * 2)[1]
    )
    assert double() == 0
    assert cleanups == []

    set_count(1)
    assert double() == 2, "依赖变化后重算"
    assert cleanups == [0], "重算前应执行上一轮 cleanup"


def test_on_cleanup_in_create_root_runs_on_dispose():
    """create_root 内 on_cleanup：dispose 时执行"""
    cleanups = []
    dispose = create_root(lambda: on_cleanup(lambda: cleanups.append("root-cleanup")))
    assert cleanups == []

    dispose()
    assert cleanups == ["root-cleanup"]


def test_on_cleanup_without_owner_raises():
    """无 owner 上下文调用 on_cleanup 抛 RuntimeError（显式失败优于静默泄漏）"""
    with pytest.raises(RuntimeError, match="on_cleanup"):
        on_cleanup(lambda: None)


def test_on_cleanup_in_component_mount_runs_on_unmount():
    """组件 on_mount 内 on_cleanup：卸载时执行；重新 mount 后重新注册"""
    cleanups = []

    class Probe(Component):
        def on_mount(self):
            on_cleanup(lambda: cleanups.append("unmounted"))

    probe = Probe()
    probe.mount()
    assert cleanups == []

    probe.unmount()
    assert cleanups == ["unmounted"]

    probe.mount()
    probe.unmount()
    assert cleanups == ["unmounted", "unmounted"], "重新挂载应重新注册生命周期清理"


def test_on_cleanup_error_does_not_block_others(caplog):
    """单个 cleanup 抛错：记录日志且不中断其余 cleanup"""
    cleanups = []

    def setup():
        on_cleanup(lambda: (_ for _ in ()).throw(ValueError("boom")))
        on_cleanup(lambda: cleanups.append("second"))

    dispose = create_root(setup)
    with caplog.at_level(logging.ERROR, logger="lyncui"):
        dispose()

    assert cleanups == ["second"], "失败 cleanup 不应阻断后续清理"
    assert any("Error in cleanup" in r.message for r in caplog.records)
