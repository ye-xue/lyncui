"""Show 的 fallback / keyed 扩展测试

覆盖：fallback 切换与销毁清理、keyed 传值、keyed 值变化重建、
非 keyed 回归（仅真假翻转重建）。
"""

import pytest

from lyncui import Component, create_signal
from lyncui.ui.control_flow import Show
from lyncui.ui.display.text import Text


class _Probe(Component):
    """记录生命周期调用的探针组件"""

    def __init__(self, label="probe"):
        super().__init__()
        self.label = label
        self.unmount_count = 0

    def unmount(self):
        self.unmount_count += 1
        super().unmount()


def _child_texts(show_comp: Show):
    return [child.text for child in show_comp.children]


def test_show_fallback_shown_when_false():
    """when=False 且提供 fallback 时显示 fallback，而不是整体隐藏"""
    flag, set_flag = create_signal(True)

    s = Show(
        when=flag,
        builder=lambda: Text(text="主内容"),
        fallback=lambda: Text(text="占位"),
    )
    s.mount()
    assert _child_texts(s) == ["主内容"]
    assert s.visible is True

    set_flag(False)
    assert _child_texts(s) == ["占位"], "条件为假时应显示 fallback"
    assert s.visible is True, "有 fallback 时 Show 仍可见"


def test_show_fallback_destroyed_when_back_to_true():
    """切回真值时 fallback 子组件必须卸载清理"""
    flag, set_flag = create_signal(False)
    probe = _Probe()

    s = Show(
        when=flag,
        builder=lambda: Text(text="主内容"),
        fallback=lambda: probe,
    )
    s.mount()
    assert s.children == [probe]

    set_flag(True)
    assert probe.unmount_count == 1, "切换分支时 fallback 旧子组件应卸载一次"
    assert _child_texts(s) == ["主内容"]

    set_flag(False)
    assert s.children[0] is probe, "builder 返回同一实例，重新挂载后仍是它"
    assert probe.unmount_count == 1, "复用同一实例重新挂载不重复卸载计数"


def test_show_fallback_none_keeps_hiding_behavior():
    """未提供 fallback 时保持旧行为：条件为假整体隐藏且销毁子组件"""
    flag, set_flag = create_signal(True)

    s = Show(when=flag, builder=lambda: Text(text="内容"))
    s.mount()
    assert s.visible is True

    set_flag(False)
    assert s.visible is False
    assert s.children == []


def test_show_fallback_must_return_component():
    """fallback 返回非 Component 时应立即抛 TypeError"""
    s = Show(when=False, builder=lambda: Text(text="x"), fallback=lambda: "nope")
    with pytest.raises(TypeError, match="Component"):
        s.mount()


def test_show_fallback_must_be_callable():
    """fallback 误传 Component 实例时应抛 TypeError"""
    with pytest.raises(TypeError, match="fallback"):
        Show(when=True, builder=lambda: Text(text="x"), fallback=Text(text="y"))


def test_show_keyed_passes_value_to_builder():
    """keyed=True 时 builder 收到 when 的当前值"""
    user, set_user = create_signal({"name": "Alice"})

    s = Show(
        when=user,
        keyed=True,
        builder=lambda u: Text(text=f"你好，{u['name']}"),
    )
    s.mount()
    assert _child_texts(s) == ["你好，Alice"]

    set_user({"name": "Bob"})
    assert _child_texts(s) == ["你好，Bob"], "keyed：值变化即使仍为真也应重建传值"


def test_show_keyed_rebuilds_on_truthy_value_change():
    """keyed=True 时 when 值变化（truthy → truthy）重建子组件"""
    count, set_count = create_signal(1)
    built = []

    def build(value):
        built.append(value)
        return Text(text=str(value))

    s = Show(when=count, keyed=True, builder=build)
    s.mount()
    assert _child_texts(s) == ["1"]

    set_count(2)
    assert _child_texts(s) == ["2"]
    assert built == [1, 2], "keyed：每次值变化都应重建"


def test_show_non_keyed_preserves_child_between_truthy_values():
    """keyed=False（默认）时 truthy → truthy 不重建，保留子组件实例"""
    count, set_count = create_signal(1)

    s = Show(when=count, builder=lambda: Text(text="内容"))
    s.mount()
    child = s.children[0]

    set_count(2)
    assert s.children[0] is child, "非 keyed 只关心真假翻转，不应重建"

    set_count(0)
    assert s.children == [], "假值时销毁"

    set_count(3)
    assert s.children[0] is not child, "重新显示应重建"


def test_show_keyed_static_value_passed():
    """keyed=True 且 when 为静态值时，挂载时把静态值传给 builder"""
    s = Show(when=42, keyed=True, builder=lambda v: Text(text=f"v={v}"))
    s.mount()
    assert _child_texts(s) == ["v=42"]


def test_show_keyed_setter_rebuilds_while_visible():
    """运行期切换 keyed 立即按新语义重建当前主分支"""
    value, set_value = create_signal({"n": 1})
    built = []

    def build_no_arg():
        built.append("noarg")
        return Text(text="noarg")

    def build_value(v):
        built.append("value")
        return Text(text=f"v={v['n']}")

    s = Show(when=value, builder=build_no_arg)
    s.mount()
    assert _child_texts(s) == ["noarg"]

    # keyed=True + 无参 builder：无参调用（Solid `child.length > 0` 语义），仍立即重建
    s.keyed = True
    assert built == ["noarg", "noarg"]

    s.builder = build_value
    assert _child_texts(s) == ["v=1"]
    assert built == ["noarg", "noarg", "value"]


def test_show_fallback_setter_swaps_visible_fallback():
    """运行期替换 fallback 立即生效（当前显示 fallback 分支时）"""
    s = Show(
        when=False,
        builder=lambda: Text(text="主"),
        fallback=lambda: Text(text="旧占位"),
    )
    s.mount()
    assert _child_texts(s) == ["旧占位"]

    s.fallback = lambda: Text(text="新占位")
    assert _child_texts(s) == ["新占位"]
