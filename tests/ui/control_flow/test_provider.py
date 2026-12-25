"""Provider 上下文提供组件测试

覆盖：on_mount / 各类 builder 读取 context、嵌套 Provider 内层优先、
晚到重建（Show/Switch/For）、响应式 value、动态 add_child 继承、
Overlay 浮层子树继承、无 Provider 回落 default、参数校验。
"""

import pytest

from lyncui import create_context, create_memo, create_signal, use_context
from lyncui.ui import Column, Overlay, Text, Window
from lyncui.ui.control_flow import (
    For,
    Match,
    Provider,
    Show,
    Switch,
)


class ContextProbe(Text):
    """context 探针：on_mount（setup 阶段）捕获注入值到 capture 回调"""

    def __init__(self, ctx, capture, text="probe", **kwargs):
        super().__init__(text=text, **kwargs)
        self._ctx = ctx
        self._capture = capture

    def on_mount(self):
        super().on_mount()
        self._capture(use_context(self._ctx))


def test_provider_value_to_class_component_on_mount():
    """类组件 on_mount 内读取 Provider 注入值（builder 构建探针）"""
    Theme = create_context("light")
    seen = {}

    Provider(
        context=Theme,
        value="dark",
        child=lambda: ContextProbe(Theme, lambda v: seen.__setitem__("v", v)),
    ).mount()
    assert seen["v"] == "dark"


def test_use_context_default_without_provider():
    """无 Provider：返回 create_context 的 default"""
    Theme = create_context("light")
    seen = {}

    ContextProbe(Theme, lambda v: seen.__setitem__("v", v)).mount()
    assert seen["v"] == "light"


def test_provider_value_to_prebuilt_class_component():
    """预先构造的类组件实例挂载到 Provider：on_mount 内读取注入值"""
    Theme = create_context("light")

    class Probe(Text):
        def __init__(self, ctx, **kwargs):
            super().__init__(text="probe", **kwargs)
            self.ctx = ctx
            self.seen = None

        def on_mount(self):
            super().on_mount()
            self.seen = use_context(self.ctx)

    probe = Probe(Theme)
    Provider(context=Theme, value="dark", child=lambda: probe).mount()
    assert probe.seen == "dark"


def test_nested_provider_inner_wins():
    """嵌套 Provider：内层覆盖外层（各自读到最近值）"""
    Theme = create_context("light")
    middle_seen = {}
    leaf_seen = {}

    class Middle(Provider):
        """中间层：先读取外层注入值，再向子树提供内层值"""

        def on_mount(self):
            middle_seen["v"] = use_context(Theme)
            super().on_mount()

    Provider(
        context=Theme,
        value="outer",
        child=lambda: Middle(
            context=Theme,
            value="inner",
            child=lambda: ContextProbe(
                Theme, lambda v: leaf_seen.__setitem__("v", v), text="leaf"
            ),
        ),
    ).mount()
    assert middle_seen["v"] == "outer"
    assert leaf_seen["v"] == "inner"


def test_show_late_rebuild_reads_context():
    """Show 晚到重建（mount 后 when 翻转）：builder 仍读到 context"""
    Theme = create_context("light")
    show, set_show = create_signal(False)
    seen = []

    show_comp = Show(when=show, builder=lambda: ContextProbe(Theme, seen.append))
    Provider(context=Theme, value="dark", child=lambda: show_comp).mount()
    assert seen == [], "初始 when=False 不应构建"

    set_show(True)  # 脱离 mount 遍历的晚到重建
    assert seen == ["dark"]


def test_for_builder_reads_context():
    """For 每行 builder 读到 context；晚到数据新增同样正确"""
    Theme = create_context("light")
    items, set_items = create_signal([1, 2, 3])
    seen = []

    for_comp = For(
        each=items,
        builder=lambda item: ContextProbe(
            Theme, lambda v: seen.append((item, v)), text=str(item)
        ),
    )
    Provider(context=Theme, value="dark", child=lambda: for_comp).mount()
    assert seen == [(1, "dark"), (2, "dark"), (3, "dark")]

    seen.clear()
    set_items([1, 2, 3, 4])  # 晚到新增第 4 项
    assert seen == [(4, "dark")]


def test_switch_late_branch_reads_context():
    """Switch 分支晚到切换：新分支 builder 仍读到 context"""
    Theme = create_context("light")
    mode, set_mode = create_signal("a")
    seen = []

    switch_comp = Switch(
        cases=[
            Match(
                when=create_memo(lambda: mode() == "a"),
                builder=lambda: ContextProbe(Theme, lambda v: seen.append(("a", v)), text="a"),
            ),
            Match(
                when=create_memo(lambda: mode() == "b"),
                builder=lambda: ContextProbe(Theme, lambda v: seen.append(("b", v)), text="b"),
            ),
        ],
    )
    Provider(context=Theme, value="dark", child=lambda: switch_comp).mount()
    assert seen == [("a", "dark")]

    seen.clear()
    set_mode("b")
    assert seen == [("b", "dark")]


def test_provider_value_update_visible_to_new_reads():
    """value 赋值更新：节点同步，后续 use_context（晚到重建）读到新值"""
    Theme = create_context("light")
    show, set_show = create_signal(False)
    reads = []

    provider = Provider(
        context=Theme,
        value="dark",
        child=lambda: Show(when=show, builder=lambda: ContextProbe(Theme, reads.append)),
    )
    provider.mount()
    assert reads == []

    set_show(True)
    assert reads == ["dark"]

    provider.value = "light"
    set_show(False)
    set_show(True)
    assert reads[-1] == "light", "value 更新后新读取应看到新值"


def test_provider_reactive_value_via_binding():
    """value 传 Signal getter：绑定更新写回节点（新读取生效）"""
    Theme = create_context("light")
    theme, set_theme = create_signal("dark")
    show, set_show = create_signal(False)
    reads = []

    Provider(
        context=Theme,
        value=theme,  # 响应式 getter：由包装 setter 自动绑定
        child=lambda: Show(when=show, builder=lambda: ContextProbe(Theme, reads.append)),
    ).mount()

    set_show(True)
    assert reads == ["dark"]

    set_theme("light")
    set_show(False)
    set_show(True)
    assert reads[-1] == "light"


def test_add_child_inherits_context():
    """运行期动态 add_child：新子树继承父组件 context"""
    Theme = create_context("light")
    seen = {}

    column = Column(children=[])
    Provider(context=Theme, value="dark", child=lambda: column).mount()

    column.add_child(ContextProbe(Theme, lambda v: seen.__setitem__("v", v)))  # 挂载传播：子组件立即挂载
    assert seen["v"] == "dark"


def test_portal_child_reads_context():
    """Overlay 浮层子树（挂载到命名层）继承 context"""
    window = Window(title="provider-test", width=200, height=200)
    Theme = create_context("light")
    seen = {}

    portal = Overlay(child=ContextProbe(Theme, lambda v: seen.__setitem__("v", v)), layer="modal")
    provider = Provider(context=Theme, value="dark", child=lambda: portal)
    window.add_child(provider)
    provider.mount()

    assert window.overlay_host.contains(portal.child)
    assert seen["v"] == "dark"


def test_provider_child_none_hides():
    """child=None：Provider 不显示（尺寸 0）"""
    provider = Provider(context=create_context())
    provider.mount()

    assert provider.visible is False
    assert provider.children == []


def test_provider_invalid_context_raises():
    """context 必须是 create_context 令牌"""
    with pytest.raises(TypeError, match="create_context"):
        Provider(context="not-a-context")  # type: ignore[arg-type]


def test_provider_child_setter_rebuilds_with_context():
    """child setter 切换 builder：新子树仍读到 context"""
    Theme = create_context("light")
    seen = []

    provider = Provider(
        context=Theme,
        value="dark",
        child=lambda: ContextProbe(Theme, lambda v: seen.append(("a", v)), text="a"),
    )
    provider.mount()
    assert seen == [("a", "dark")]

    seen.clear()
    provider.child = lambda: ContextProbe(Theme, lambda v: seen.append(("b", v)), text="b")
    assert seen == [("b", "dark")]
