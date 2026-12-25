"""测试控制流组件在切换时是否正确清理子组件"""

from lyncui import Component, create_memo, create_signal
from lyncui.ui.control_flow import For, Match, Show, Switch
from lyncui.ui.display.text import Text


class _TestComponent(Component):
    """用于测试的组件，记录生命周期调用"""

    def __init__(self, name="Test"):
        super().__init__()
        self.name = name
        self.cleanup_count = 0
        self.mount_count = 0
        self.unmount_count = 0

    def on_mount(self):
        self.mount_count += 1

    def on_unmount(self):
        self.unmount_count += 1

    def unmount(self):
        self.cleanup_count += 1
        super().unmount()


def test_show_cleanup():
    """测试 Show 组件切换时的清理"""
    show_flag, set_show = create_signal(True)

    # builder 模式：每次显示都调用 builder 构造新实例。
    # 这里用闭包持有固定实例，便于测试跟踪其 cleanup/unmount 计数。
    child = _TestComponent(name="Child1")

    def build_child():
        return child

    show_comp = Show(when=show_flag, builder=build_child)

    show_comp.mount()
    mounted_child = show_comp.children[0] if show_comp.children else None

    set_show(False)
    if mounted_child:
        assert mounted_child.cleanup_count == 1, "应该清理1次"
        assert mounted_child.unmount_count == 1, "应该卸载1次"
    assert len(show_comp.children) == 0, "应该没有子组件"

    set_show(True)
    assert len(show_comp.children) == 1, "应该有1个子组件"


def test_switch_cleanup():
    """测试 Switch 组件切换时的清理"""
    status, set_status = create_signal("A")

    case_a = _TestComponent(name="CaseA")
    case_b = _TestComponent(name="CaseB")
    case_default = _TestComponent(name="Default")

    switch_comp = Switch(
        cases=[
            Match(when=create_memo(lambda: status() == "A"), builder=lambda: case_a),
            Match(when=create_memo(lambda: status() == "B"), builder=lambda: case_b),
            Match(when=None, builder=lambda: case_default),
        ]
    )

    switch_comp.mount()

    set_status("B")
    assert case_a.cleanup_count == 1, "CaseA 应该清理1次"
    assert len(switch_comp.children) == 1, "应该有1个子组件"

    set_status("C")
    assert case_b.cleanup_count == 1, "CaseB 应该清理1次"
    assert len(switch_comp.children) == 1, "应该有1个子组件"


def test_for_cleanup():
    """测试 For 组件移除项时的清理"""
    items, set_items = create_signal(["item1", "item2", "item3"])

    created_items = []

    def render_item(item):
        c = _TestComponent(name=item)
        created_items.append(c)
        return c

    for_comp = For(each=items, builder=render_item, key=lambda item: item)

    for_comp.mount()

    set_items(["item1", "item3"])
    removed = [c for c in created_items if c.name == "item2"]
    if removed:
        assert removed[0].cleanup_count == 1, "item2 应该清理1次"
    assert len(for_comp.children) == 2, "应该有2个子组件"

    set_items([])
    for c in created_items:
        assert c.cleanup_count == 1, f"{c.name} 应该清理1次"
    assert len(for_comp.children) == 0, "应该没有子组件"


def test_for_rerender_unmounts_old_child():
    """数据更新重渲染时，被替换的旧子组件应正确卸载清理"""
    items, set_items = create_signal([{"id": 1, "name": "A"}, {"id": 2, "name": "B"}])

    created = []

    def render_item(item):
        c = _TestComponent(name=item["name"])
        created.append(c)
        return c

    f = For(each=items, key=lambda item: item["id"], builder=render_item)
    f.mount()

    old_first = created[0]
    second = created[1]

    # 替换 id=1（新对象），id=2 引用未变
    set_items([{**items()[0], "name": "A1"}, items()[1]])

    assert old_first.cleanup_count == 1, "被替换的旧子组件应卸载清理 1 次"
    assert second.cleanup_count == 0, "引用未变的子组件不应被卸载"
    assert len(created) == 3, "应只创建 1 个新实例"


def test_reactive_subscription_cleanup():
    """测试响应式订阅在组件清理时是否正确取消"""
    text_signal, set_text = create_signal("初始文本")

    text_comp = Text(text=text_signal, font_size=16)

    subscription_count = len(text_comp._reactive_bindings)
    assert subscription_count > 0, "应该有响应式订阅"

    set_text("更新后的文本")
    assert text_comp.text == "更新后的文本", "组件应该响应 Signal 变化"

    text_comp.unmount()
    assert len(text_comp._reactive_bindings) == 0, "订阅应该被清理"

    old_value = text_comp.text
    set_text("新的文本")
    assert text_comp.text == old_value, "清理后组件不应再响应 Signal"


# ============================================================
# For 重复 key 边界测试
# （回归：重复 key 曾导致旧子组件双重卸载、后续更新产生永不卸载的孤儿）
# ============================================================


def test_for_duplicate_key_unmounts_exactly_once():
    """重复 key：不同 item 同 key 时旧子组件只卸载一次；全部移除后无孤儿泄漏"""
    items, set_items = create_signal([{"id": 1, "name": "A"}])

    created = []

    def render_item(item):
        c = _TestComponent(name=item["name"])
        created.append(c)
        return c

    f = For(each=items, key=lambda item: item["id"], builder=render_item)
    f.mount()
    old = created[0]

    # 两个不同 item 使用相同 key=1：不得对 old 双重卸载
    set_items([{"id": 1, "name": "A1"}, {"id": 1, "name": "A2"}])
    assert old.cleanup_count == 1, "旧子组件应恰好卸载一次"

    # 全部移除：所有子组件（含重复 key 产生的）都必须被卸载
    set_items([])
    assert len(created) == 3
    for c in created:
        assert c.cleanup_count == 1, f"{c.name} 应恰好清理一次（无孤儿泄漏）"
    assert len(f.children) == 0, "应无残留子组件"


def test_for_same_item_twice_creates_two_children():
    """同一 item 出现两次应渲染两个独立实例；移除一个时恰好卸载一个"""
    item = {"id": 1, "name": "A"}
    items, set_items = create_signal([item, item])

    created = []

    def render_item(x):
        c = _TestComponent(name=x["name"])
        created.append(c)
        return c

    f = For(each=items, key=lambda x: x["id"], builder=render_item)
    f.mount()
    assert len(created) == 2, "同一 item 出现两次应创建两个独立实例"
    assert created[0] is not created[1], "不应复用同一实例渲染两个槽位"
    assert len(f.children) == 2

    set_items([item])
    counts = sorted(c.cleanup_count for c in created)
    assert counts == [0, 1], "应恰好卸载其中一个实例"
    assert len(f.children) == 1
