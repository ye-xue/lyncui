"""回归测试：组件自有 effect 的 detached 所有权模型

背景（P0 缺陷）：bind()/Component.create_effect 创建的 effect 会注册为
"当前执行中 effect" 的 child（SolidJS 嵌套语义）。For/Switch 等控制流
组件重跑时 ``_dispose_children()`` 会把上一轮在 owner 上下文中构建、但本轮
被**复用**的子组件订阅级联销毁，产生"可见但永不更新"的僵尸组件。

修复后：框架入口（bind / Component.create_effect / 控制流订阅）以
``detached=True`` 创建 effect，所有权归组件自身（unmount 统一清理）；
用户级嵌套 ``create_effect`` 仍保持级联语义（见最后一个测试）。
"""

from lyncui import Component, create_effect, create_memo, create_signal
from lyncui.ui.control_flow import For, Match, Switch
from lyncui.ui.display.text import Text


def test_for_reused_child_binding_survives_second_update():
    """第二次列表更新后，被复用子组件的响应式绑定必须仍然有效"""
    items, set_items = create_signal([{"id": 1, "text": "A"}, {"id": 2, "text": "B"}])
    counter, set_counter = create_signal(0)
    label = create_memo(lambda: f"n={counter()}")

    f = For(each=items, key=lambda item: item["id"], builder=lambda item: Text(text=label))
    f.mount()

    # 第一次更新：id=1 换新对象 → 旧子组件卸载、新子组件在 each 绑定
    # effect 的执行上下文中重建（修复前其订阅会注册为该 effect 的 child）
    set_items([{"id": 1, "text": "A1"}, items()[1]])
    rebuilt = f._item_map[1]
    assert rebuilt.text == "n=0"

    # 第二次更新：id=1 引用未变 → 复用；id=2 换新对象保证信号确实变化
    set_items([items()[0], {"id": 2, "text": "B2"}])
    assert f._item_map[1] is rebuilt, "引用未变的子组件应被复用"

    set_counter(1)
    assert rebuilt.text == "n=1", "复用子组件的响应式绑定不得被级联销毁"


def test_for_replaced_child_subscription_cleaned():
    """被替换的旧子组件订阅必须被清理（不再响应信号）"""
    items, set_items = create_signal([{"id": 1, "text": "A"}])
    counter, set_counter = create_signal(0)
    label = create_memo(lambda: f"n={counter()}")

    f = For(each=items, key=lambda item: item["id"], builder=lambda item: Text(text=label))
    f.mount()
    old = f._item_map[1]

    set_items([{"id": 1, "text": "A1"}])
    assert f._item_map[1] is not old, "换新对象应重建子组件"

    set_counter(1)
    assert old.text == "n=0", "被替换子组件已卸载，订阅应已清理"


def test_for_reused_child_on_mount_effect_survives():
    """复用子组件 on_mount 中创建的生命周期 effect 不得被级联销毁"""
    counter, set_counter = create_signal(0)
    items, set_items = create_signal([{"id": 1, "text": "A"}])

    class Probe(Text):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.seen = []

        def on_mount(self):
            self.create_effect(lambda: self.seen.append(counter()))

    f = For(each=items, key=lambda item: item["id"], builder=lambda item: Probe(text=item["text"]))
    f.mount()
    probe = f._item_map[1]
    assert probe.seen == [0]

    # 第一步：换新对象重建（在 effect 上下文中 mount，on_mount effect 于
    # 上下文内创建）；第二步：引用未变复用
    set_items([{"id": 1, "text": "A1"}])
    probe2 = f._item_map[1]
    assert probe2 is not probe

    set_items([items()[0], {"id": 2, "text": "B"}])
    assert f._item_map[1] is probe2, "引用未变的子组件应被复用"

    set_counter(1)
    assert probe2.seen == [0, 1], "复用子组件 on_mount 的生命周期 effect 不得被级联销毁"
    assert probe.seen == [0], "已卸载子组件的 effect 应已清理"


def test_switch_memoized_builder_binding_survives_rerun():
    """Switch 分支未变（builder 返回缓存实例）时，保留子组件的订阅必须存活

    builder 首次调用发生在 update_branch effect 的执行上下文中
    （memo 惰性构造），修复前其实例的属性订阅会注册为该 effect 的 child，
    条件信号再次变化（分支未变、实例保留）时被级联销毁。
    """
    flag, set_flag = create_signal(1)
    counter, set_counter = create_signal(0)
    label = create_memo(lambda: f"n={counter()}")

    memo = {}

    def build():
        if "w" not in memo:
            memo["w"] = Text(text=label)
        return memo["w"]

    s = Switch(cases=[Match(when=flag, builder=build)])
    s.mount()
    child = s.children[0]

    set_flag(2)  # 仍为 truthy：update_branch 重跑但实例保留
    assert s.children[0] is child, "分支未变时应保留同一实例"

    set_counter(1)
    assert child.text == "n=1", "分支未变时保留的子组件，其订阅不得被级联销毁"


def test_bind_applies_initial_value_once():
    """绑定时初始值应只应用一次（由 effect 首跑完成，不做额外预赋值）"""
    count, set_count = create_signal(0)
    applied = []

    class Probe(Component):
        @property
        def text(self):
            return self._text

        @text.setter
        def text(self, value):
            applied.append(value)
            self._text = value

    probe = Probe()
    probe.text = count
    assert applied == [0], "绑定时初始值应只应用一次"

    set_count(1)
    assert applied == [0, 1]


def test_user_nested_effect_still_cascades():
    """用户级嵌套 create_effect 保持 SolidJS 级联语义（detached 不得过度扩散）"""
    trigger, set_trigger = create_signal(0)
    tick, set_tick = create_signal(0)
    inner_runs = []

    def outer():
        trigger()
        # 在外层执行上下文中创建内层 effect → 注册为外层 child，
        # 外层重跑时级联销毁重建
        create_effect(lambda: inner_runs.append(tick()))

    dispose_outer = create_effect(outer)
    assert len(inner_runs) == 1

    set_trigger(1)  # 外层重跑：旧内层级联清理，新内层首跑
    assert len(inner_runs) == 2, "外层重跑应级联清理旧内层并重建新内层"

    set_tick(1)
    assert len(inner_runs) == 3, "只有当前内层订阅 tick"

    dispose_outer()
    set_tick(2)
    assert len(inner_runs) == 3, "外层 dispose 应级联清理内层"
