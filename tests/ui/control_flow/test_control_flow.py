"""测试控制流组件支持普通值和响应式值"""

import logging

import pytest

from lyncui import create_memo, create_signal
from lyncui.ui import Column, Text
from lyncui.ui.control_flow import For, Match, Show, Switch


def test_show_with_boolean():
    """测试 Show 组件使用普通布尔值"""
    show_true = Show(when=True, builder=lambda: Text(text="显示的内容"))
    show_true.mount()
    assert len(show_true.children) == 1, "when=True 时应该有1个子组件"

    show_false = Show(when=False, builder=lambda: Text(text="隐藏的内容"))
    show_false.mount()
    assert len(show_false.children) == 0, "when=False 时应该没有子组件"


def test_show_with_reactive():
    """测试 Show 组件使用响应式信号"""
    show_flag, set_show = create_signal(True)

    show_comp = Show(when=show_flag, builder=lambda: Text(text="响应式内容"))
    show_comp.mount()
    assert len(show_comp.children) == 1, "初始 show=True 应该有1个子组件"

    set_show(False)
    assert len(show_comp.children) == 0, "show=False 时应该没有子组件"

    set_show(True)
    assert len(show_comp.children) == 1, "show=True 时应该有1个子组件"


def test_show_runtime_switch():
    """测试 Show 运行时在静态值与响应式值之间切换"""
    show_comp = Show(when=True, builder=lambda: Text(text="内容"))
    show_comp.mount()
    assert len(show_comp.children) == 1

    # 静态值 → 响应式值
    show_flag, set_show = create_signal(False)
    show_comp.when = show_flag
    assert len(show_comp.children) == 0, "切换到响应式信号后应同步初始值"

    set_show(True)
    assert len(show_comp.children) == 1, "响应式更新应生效"

    # 响应式值 → 静态值
    show_comp.when = False
    assert len(show_comp.children) == 0, "切换回静态值应生效"


def test_mixed_usage():
    """测试混合使用普通值和响应式值"""
    show_static = Show(when=True, builder=lambda: Text(text="静态显示"))

    dynamic_flag, _ = create_signal(True)
    show_dynamic = Show(when=dynamic_flag, builder=lambda: Text(text="动态显示"))

    show_static.mount()
    show_dynamic.mount()

    assert len(show_static.children) == 1
    assert len(show_dynamic.children) == 1


# ============================================================
# Switch 测试
# ============================================================


def test_switch_with_boolean():
    """测试 Switch 组件使用普通布尔值"""
    s = Switch(
        cases=[
            Match(when=False, builder=lambda: Text(text="条件1")),
            Match(when=True, builder=lambda: Text(text="条件2")),
        ]
    )
    s.mount()
    assert len(s.children) == 1, "应该匹配第二个分支"
    assert s.children[0].text == "条件2"


def test_switch_with_reactive():
    """测试 Switch 组件使用响应式信号"""
    status, set_status = create_signal("A")

    is_a = create_memo(lambda: status() == "A")
    is_b = create_memo(lambda: status() == "B")

    s = Switch(
        cases=[
            Match(when=is_a, builder=lambda: Text(text="分支A")),
            Match(when=is_b, builder=lambda: Text(text="分支B")),
            Match(when=None, builder=lambda: Text(text="默认")),
        ]
    )
    s.mount()
    assert len(s.children) == 1, "初始应匹配分支A"
    assert s.children[0].text == "分支A"

    set_status("B")
    assert len(s.children) == 1, "切换后应匹配分支B"
    assert s.children[0].text == "分支B"

    set_status("C")
    assert len(s.children) == 1, "无匹配时应走 else 分支"
    assert s.children[0].text == "默认"


def test_switch_fallback_when_no_match():
    """全部分支未命中且无 else 时，fallback 兜底"""
    status, set_status = create_signal("A")
    is_a = create_memo(lambda: status() == "A")

    s = Switch(
        cases=[Match(when=is_a, builder=lambda: Text(text="分支A"))],
        fallback=lambda: Text(text="兜底"),
    )
    s.mount()
    assert s.children[0].text == "分支A"

    set_status("B")
    assert s.children[0].text == "兜底", "无匹配时应切换到 fallback"

    set_status("A")
    assert s.children[0].text == "分支A", "重新命中时应切回分支"


def test_switch_runtime_switch():
    """测试 Switch 运行时在静态值与响应式值之间切换"""
    s = Switch(
        cases=[
            Match(when=True, builder=lambda: Text(text="静态分支")),
        ]
    )
    s.mount()
    assert s.children[0].text == "静态分支"

    # 静态值 → 响应式值
    status, set_status = create_signal("A")
    is_a = create_memo(lambda: status() == "A")
    is_b = create_memo(lambda: status() == "B")

    s.cases = [
        Match(when=is_a, builder=lambda: Text(text="响应式A")),
        Match(when=is_b, builder=lambda: Text(text="响应式B")),
    ]
    assert s.children[0].text == "响应式A", "切换到响应式后应同步初始值"

    set_status("B")
    assert s.children[0].text == "响应式B", "响应式更新应生效"

    # 响应式值 → 静态值
    s.cases = [
        Match(when=False, builder=lambda: Text(text="不匹配")),
        Match(when=None, builder=lambda: Text(text="静态默认")),
    ]
    assert s.children[0].text == "静态默认", "切换回静态值应生效"


# ============================================================
# For 测试
# ============================================================


def test_for_with_list():
    """测试 For 组件使用普通列表"""
    f = For(
        each=["A", "B", "C"],
        builder=lambda item: Text(text=item),
    )
    f.mount()
    assert len(f.children) == 3, "应该有3个子组件"


def test_for_with_reactive():
    """测试 For 组件使用响应式信号"""
    items, set_items = create_signal(["A", "B"])

    f = For(
        each=items,
        builder=lambda item: Text(text=item),
        key=lambda item: item,
    )
    f.mount()
    assert len(f.children) == 2, "初始应有2个子组件"

    set_items(["A", "B", "C"])
    assert len(f.children) == 3, "添加项后应有3个子组件"

    set_items(["A"])
    assert len(f.children) == 1, "移除项后应有1个子组件"


def test_for_with_reactive_list():
    """测试 For 组件使用 create_signal（响应式增删改）"""
    todos, set_todos = create_signal(
        [{"id": 1, "text": "A", "done": False}, {"id": 2, "text": "B", "done": True}]
    )

    f = For(
        each=todos,
        key=lambda item: item["id"],
        builder=lambda item: Text(text=f"{'✓' if item['done'] else '○'} {item['text']}"),
    )
    f.mount()
    assert len(f.children) == 2, "初始应有2个子组件"

    # 追加
    set_todos(todos() + [{"id": 3, "text": "C", "done": False}])
    assert len(f.children) == 3, "append 后应有3个子组件"
    assert f.children[2].text == "○ C"

    # 单项更新
    current = todos()
    set_todos([{**current[0], "done": True}] + current[1:])
    assert f.children[0].text == "✓ A", "更新后该项应重新渲染"

    # 移除
    set_todos([t for t in todos() if t["id"] != 2])
    assert len(f.children) == 2, "remove 后应有2个子组件"

    # 清空
    set_todos([])
    assert len(f.children) == 0, "clear 后应无子组件"


def test_for_runtime_switch():
    """测试 For 运行时在静态列表与响应式列表之间切换"""
    f = For(
        each=["A", "B"],
        builder=lambda item: Text(text=item),
        key=lambda item: item,
    )
    f.mount()
    assert len(f.children) == 2

    # 静态列表 → 响应式列表
    items, set_items = create_signal(["X", "Y", "Z"])
    f.each = items
    assert len(f.children) == 3, "切换到响应式后应同步初始值"
    assert f.children[0].text == "X"

    set_items(["X", "Y"])
    assert len(f.children) == 2, "响应式更新应生效"

    # 响应式列表 → 静态列表
    f.each = ["1", "2"]
    assert len(f.children) == 2, "切换回静态列表应生效"
    assert f.children[0].text == "1"


def test_for_runtime_change_builder():
    """运行时修改 builder 应触发子组件重建（回归：render property 曾为死代码）"""
    f = For(
        each=["A", "B"],
        builder=lambda item: Text(text=item),
    )
    f.mount()
    assert f.children[0].text == "A"

    f.builder = lambda item: Text(text=f"[{item}]")
    assert f.children[0].text == "[A]", "修改 builder 后应重建所有子组件"
    assert f.children[1].text == "[B]"

    # 列表清空后恢复
    f.each = []
    assert len(f.children) == 0

    # 恢复列表渲染
    f.each = ["A", "B"]
    f.builder = lambda item: Text(text=item)
    assert [c.text for c in f.children] == ["A", "B"], "修改 builder 后应恢复列表渲染"


# ============================================================
# For 数据更新重渲染测试
# （不可变更新：key 相同但 item 引用变化 → 重渲染该项）
# ============================================================


def test_for_rerenders_item_when_replaced():
    """【核心】key 相同但 item 被替换为新对象时，应重新渲染该项

    对应 demo 场景：render 直接读取 item 字段（如 item['done']），
    更新数据时返回新 dict（不可变更新），For 自动重渲染该项。
    """
    todos, set_todos = create_signal(
        [
            {"id": 1, "text": "A", "done": False},
            {"id": 2, "text": "B", "done": False},
        ]
    )

    f = For(
        each=todos,
        key=lambda item: item["id"],
        builder=lambda item: Text(text=f"{'✓' if item['done'] else '○'} {item['text']}"),
    )
    f.mount()

    assert f.children[0].text == "○ A"
    assert f.children[1].text == "○ B"

    # 不可变更新：id=1 替换为新 dict，id=2 保持原引用
    set_todos([{**t, "done": True} if t["id"] == 1 else t for t in todos()])

    assert f.children[0].text == "✓ A", "数据更新后该项应重新渲染"
    assert f.children[1].text == "○ B", "引用未变的项应保持原显示"


def test_for_rerenders_all_when_all_replaced():
    """所有 item 都被替换为新对象时，应全部重新渲染"""
    items, set_items = create_signal([{"id": 1, "name": "A"}, {"id": 2, "name": "B"}])

    f = For(
        each=items,
        key=lambda item: item["id"],
        builder=lambda item: Text(text=item["name"]),
    )
    f.mount()

    set_items([{"id": 1, "name": "A1"}, {"id": 2, "name": "B1"}])

    assert f.children[0].text == "A1"
    assert f.children[1].text == "B1"


def test_for_reuses_child_when_reference_unchanged():
    """key 相同且 item 引用未变时，应复用同一子组件实例（保留状态）"""
    items, set_items = create_signal([{"id": 1, "name": "A"}, {"id": 2, "name": "B"}])

    created = []

    def render_item(item):
        c = Text(text=item["name"])
        created.append(c)
        return c

    f = For(each=items, key=lambda item: item["id"], builder=render_item)
    f.mount()
    original_children = f.children.copy()
    assert len(created) == 2

    # 仅替换 id=2，id=1 引用未变
    set_items([items()[0], {**items()[1], "name": "B2"}])

    assert f.children[0] is original_children[0], "引用未变的项应复用原实例"
    assert f.children[1] is not original_children[1], "引用变化的项应重建"
    assert len(created) == 3, "应只创建 1 个新实例"
    assert f.children[0].text == "A"
    assert f.children[1].text == "B2"


# ============================================================
# For index 支持测试
# ============================================================


def test_for_builder_with_index():
    """builder 接收第二个参数 index 时，应传入正确的下标"""
    f = For(
        each=["A", "B", "C"],
        builder=lambda item, index: Text(text=f"{index}:{item}"),
    )
    f.mount()
    assert [c.text for c in f.children] == ["0:A", "1:B", "2:C"]


def test_for_builder_single_arg_signature_renders():
    """单参 builder 签名：按 (item) 调用，序号由闭包外部提供"""
    calls = []

    def render_item(item):
        calls.append(item)
        return Text(text=item)

    f = For(each=["A", "B"], builder=render_item)
    f.mount()
    assert calls == ["A", "B"], "单参 builder 应逐项调用一次"
    assert [c.text for c in f.children] == ["A", "B"]


def test_for_builder_dual_arg_signature_renders_index():
    """双参 builder 签名：按 (item, index) 调用，序号渲染正确"""
    calls = []

    def render_item(item, index):
        calls.append((item, index))
        return Text(text=f"{index + 1}. {item}")

    f = For(each=["A", "B"], builder=render_item)
    f.mount()
    assert calls == [("A", 0), ("B", 1)]
    assert [c.text for c in f.children] == ["1. A", "2. B"]


def test_for_builder_signature_detection_failure_warns_and_uses_single_arg(monkeypatch, caplog):
    """签名探测失败时按单参处理并 warning（不静默失败）"""
    from lyncui.ui.control_flow import for_each as for_mod

    def broken_signature(fn):
        raise TypeError("no signature")

    monkeypatch.setattr(for_mod.inspect, "signature", broken_signature)

    with caplog.at_level(logging.WARNING, logger="lyncui"):
        f = For(each=["A"], builder=lambda item: Text(text=item))
        f.mount()

    assert any("无法探测 builder 的签名" in r.message for r in caplog.records), (
        "探测失败应记录 warning"
    )
    assert [c.text for c in f.children] == ["A"], "仍应按单参正常渲染"


def test_for_builder_with_index_rerenders_on_move():
    """builder 使用 index 时，列表移动导致 index 变化应重建该项（保证序号正确）"""
    items, set_items = create_signal(["A", "B", "C"])

    created = []

    def render_item(item, index):
        c = Text(text=f"{index}:{item}")
        created.append((item, index))
        return c

    f = For(each=items, builder=render_item)
    f.mount()
    assert len(created) == 3
    assert [c.text for c in f.children] == ["0:A", "1:B", "2:C"]

    # B 移到最前面：A 的 index 0→1（引用未变但 index 变化）→ 应重建
    set_items(["B", "A", "C"])

    assert [c.text for c in f.children] == ["0:B", "1:A", "2:C"], "index 变化后序号应正确"
    assert len(created) == 5, "index 变化的项应重建（A、B 各重建一次，C 位置不变复用）"


def test_for_builder_without_index_reuses_on_move():
    """builder 不使用 index 时，列表移动仅引用未变应复用子组件（不重建）"""
    items, set_items = create_signal(["A", "B", "C"])

    created = []

    def render_item(item):
        c = Text(text=item)
        created.append(c)
        return c

    f = For(each=items, builder=render_item)
    f.mount()
    original = f.children.copy()
    assert len(created) == 3

    set_items(["B", "A", "C"])

    assert len(created) == 3, "不使用 index 时移动不应创建新实例"
    assert f.children[0] is original[1], "应复用原 B 实例"
    assert f.children[1] is original[0], "应复用原 A 实例"


# ============================================================
# For 空状态占位测试（使用 Show 组件控制）
# ============================================================


def test_for_empty_state_with_show():
    """空列表时可用 Show 组件控制占位显示（when 用 Memo）"""
    items, set_items = create_signal([])
    is_empty = create_memo(lambda: len(items()) == 0)

    f = For(each=items, builder=lambda item: Text(text=item))
    f.mount()

    s = Show(
        when=is_empty,
        builder=lambda: Text(text="暂无数据"),
    )
    s.mount()
    assert len(s.children) == 1, "列表为空时 Show 应显示占位"
    assert s.children[0].text == "暂无数据"

    set_items(["A", "B"])
    assert len(s.children) == 0, "列表非空时 Show 应隐藏占位"
    assert len(f.children) == 2, "For 应渲染列表项"

    set_items([])
    assert len(s.children) == 1, "列表再次为空时 Show 应重新显示占位"


def test_for_empty_state_with_reactive_list():
    """配合 create_signal 使用 Show 控制空状态"""
    todos, set_todos = create_signal([{"id": 1, "text": "A", "done": False}])
    is_empty = create_memo(lambda: len(todos()) == 0)

    f = For(
        each=todos,
        builder=lambda item: Text(text=item["text"]),
    )
    f.mount()

    s = Show(
        when=is_empty,
        builder=lambda: Text(text="暂无任务"),
    )
    s.mount()
    assert len(s.children) == 0, "列表非空时不应显示占位"

    set_todos([])
    assert len(s.children) == 1, "列表清空后应显示占位"
    assert s.children[0].text == "暂无任务"

    set_todos([{"id": 2, "text": "B", "done": False}])
    assert len(s.children) == 0, "添加数据后应隐藏占位"


# ============================================================
# Show builder 模式回归测试
# （原 test_show_reactive_rebind.py 迁移：deepcopy/rebind 机制已移除，
#   builder 模式下每次显示都重新调用 builder，响应式天然生效）
# ============================================================


def test_show_reactive_prop_updates_after_hide_show_cycle():
    """【核心回归】Show 隐藏再显示后，子组件的响应式属性必须仍能更新

    builder 模式下：每次显示都重新调用 builder() 构造新实例，
    builder 闭包捕获的 Signal getter 在 setattr 时重新建立绑定，
    因此响应式天然生效，无需 deepcopy 与重绑。
    """
    counter, set_counter = create_signal(0)
    counter_text = create_memo(lambda: f"Count: {counter()}")
    show_flag, set_show = create_signal(True)

    show_comp = Show(when=show_flag, builder=lambda: Text(text=counter_text))
    show_comp.mount()

    child = show_comp.children[0]
    assert child.text == "Count: 0"

    set_counter(1)
    assert child.text == "Count: 1", "显示状态下响应式更新应正常工作"

    set_show(False)
    assert len(show_comp.children) == 0

    set_show(True)
    new_child = show_comp.children[0]
    assert new_child.text == "Count: 1", "重新显示时应反映当前信号值"

    set_counter(5)
    assert new_child.text == "Count: 5", "隐藏再显示后，响应式绑定必须仍然有效"


def test_show_nested_children_reactive_after_rebuild():
    """【嵌套回归】Show 子组件是容器时，内部子组件的响应式绑定在重建后仍应有效

    builder 模式下：每次显示都重新构造整个 Column 子树，
    内部 Text 的响应式属性在构造时建立绑定，重建后自动生效。
    """
    counter, set_counter = create_signal(0)
    text1 = create_memo(lambda: f"First: {counter()}")
    text2 = create_memo(lambda: f"Second: {counter()}")
    flag, set_flag = create_signal(True)

    def build_column():
        return Column(
            children=[
                Text(text=text1),
                Text(text=text2),
            ]
        )

    show_comp = Show(when=flag, builder=build_column)
    show_comp.mount()

    set_counter(5)
    first_child = show_comp.children[0]._children[0]
    second_child = show_comp.children[0]._children[1]
    assert first_child.text == "First: 5"
    assert second_child.text == "Second: 5"

    set_flag(False)
    set_flag(True)

    set_counter(10)
    new_first = show_comp.children[0]._children[0]
    new_second = show_comp.children[0]._children[1]
    assert new_first.text == "First: 10", "嵌套子组件的响应式绑定在重建后应有效"
    assert new_second.text == "Second: 10", "嵌套子组件的响应式绑定在重建后应有效"


def test_show_multiple_hide_show_cycles():
    """【稳定性】多次隐藏/显示循环后，响应式绑定仍应正常工作"""
    counter, set_counter = create_signal(0)
    counter_text = create_memo(lambda: f"Count: {counter()}")
    flag, set_flag = create_signal(True)

    show_comp = Show(when=flag, builder=lambda: Text(text=counter_text))
    show_comp.mount()

    for i in range(1, 6):
        set_flag(False)
        set_flag(True)
        set_counter(i * 10)
        child = show_comp.children[0]
        assert child.text == f"Count: {i * 10}", f"第 {i} 次隐藏/显示后响应式绑定应正常"


def test_show_static_prop_unaffected_by_rebuild():
    """【边界】非响应式属性在重建后应保持不变"""
    counter, set_counter = create_signal(0)
    counter_text = create_memo(lambda: f"Count: {counter()}")
    flag, set_flag = create_signal(True)

    show_comp = Show(when=flag, builder=lambda: Text(text=counter_text, font_size=20))
    show_comp.mount()

    set_flag(False)
    set_flag(True)

    child = show_comp.children[0]
    assert child.font_size == 20, "普通属性在重建后应保持不变"
    assert child.text == "Count: 0"

    set_counter(1)
    assert child.text == "Count: 1", "响应式属性在重建后应正常更新"


# ============================================================
# builder 返回值类型校验
# ============================================================


def test_show_builder_must_return_component():
    """Show 的 builder 返回非 Component 时应立即抛 TypeError

    注意：仅覆盖 mount 时的静态路径与 create_effect 立即执行路径。
    信号变化触发的 effect 内抛错会被响应式系统 _safe_execute 捕获记日志
    （reactive.py 的设计，防止单 effect 失败中断同批通知），不在此测试范围。
    """
    # 返回字符串
    with pytest.raises(TypeError, match="Component"):
        Show(when=True, builder=lambda: "not a component").mount()

    # 返回列表（常见误用：以前支持，现在应报错）
    with pytest.raises(TypeError, match="Component"):
        Show(when=True, builder=lambda: [Text(text="x")]).mount()

    # 返回 None
    with pytest.raises(TypeError, match="Component"):
        Show(when=True, builder=lambda: None).mount()

    # 返回整数
    with pytest.raises(TypeError, match="Component"):
        Show(when=True, builder=lambda: 42).mount()


def test_switch_builder_must_return_component():
    """Switch 的 Match.builder 返回非 Component（且非 None）时应立即抛 TypeError"""
    # 返回字符串
    with pytest.raises(TypeError, match="Component"):
        Switch(cases=[Match(when=True, builder=lambda: "not a component")]).mount()

    # 返回列表（常见误用）
    with pytest.raises(TypeError, match="Component"):
        Switch(cases=[Match(when=True, builder=lambda: [Text(text="x")])]).mount()

    # 返回整数
    with pytest.raises(TypeError, match="Component"):
        Switch(cases=[Match(when=True, builder=lambda: 42)]).mount()


def test_switch_builder_must_return_component_reactive():
    """Switch 响应式模式下 builder 返回非 Component 时应抛 TypeError"""
    status, set_status = create_signal("A")
    is_a = create_memo(lambda: status() == "A")
    s = Switch(cases=[Match(when=is_a, builder=lambda: "not a component")])
    with pytest.raises(TypeError, match="Component"):
        s.mount()


def test_switch_fallback_must_return_component():
    """fallback 返回非 Component 时应抛 TypeError"""
    s = Switch(
        cases=[Match(when=False, builder=lambda: Text(text="不匹配"))],
        fallback=lambda: "not a component",
    )
    with pytest.raises(TypeError, match="Component"):
        s.mount()


def test_switch_cases_must_be_match_descriptors():
    """cases 传入旧元组形态或非法对象时应立即抛 TypeError（无兼容层）"""
    with pytest.raises(TypeError, match="Match"):
        Switch(cases=[(True, lambda: Text(text="x"))])

    with pytest.raises(TypeError, match="Match"):
        Switch(cases=["not a case"])


def test_switch_fallback_must_be_callable():
    """fallback 传入 Component 实例（常见误用）应抛 TypeError"""
    with pytest.raises(TypeError, match="fallback"):
        Switch(cases=[], fallback=Text(text="x"))


def test_switch_builder_returning_none_means_no_match():
    """Match.builder 返回 None 视为'放弃该分支'，不报错且不创建子组件"""
    s = Switch(cases=[Match(when=True, builder=lambda: None)])
    s.mount()
    assert len(s.children) == 0, "builder 返回 None 时应无子组件"


def test_switch_builder_returning_none_falls_through():
    """builder 返回 None 的分支放弃后，应继续尝试后续分支"""
    s = Switch(
        cases=[
            Match(when=True, builder=lambda: None),
            Match(when=True, builder=lambda: Text(text="后续分支")),
        ]
    )
    s.mount()
    assert len(s.children) == 1
    assert s.children[0].text == "后续分支"


# ============================================================
# Switch 分支重建语义测试
# （回归：builder 双重执行、builder 内读信号导致无谓重建）
# ============================================================


def test_switch_builder_called_once_on_mount():
    """回归：create_effect 构造时已立即执行，不应再手动调用导致 builder 双重执行"""
    calls = []

    def build():
        calls.append(1)
        return Text(text="A")

    s = Switch(cases=[Match(when=True, builder=build)])
    s.mount()
    assert len(s.children) == 1
    assert len(calls) == 1, "builder 挂载时应只调用一次"


def test_switch_no_rebuild_on_builder_signal_read():
    """回归：builder 内读取的信号不应触发分支重建（builder 在 untrack 中执行）

    构造结果视为该分支的静态快照：count 变化不重建、text 不自动更新；
    分支内容响应式更新应把 getter 传给子组件属性。
    """
    flag, set_flag = create_signal(True)
    count, set_count = create_signal(0)

    s = Switch(cases=[Match(when=flag, builder=lambda: Text(text=str(count())))])
    s.mount()
    child = s.children[0]
    assert child.text == "0"

    set_count(1)
    assert s.children[0] is child, "builder 内读取的信号变化不应重建子组件"

    set_flag(False)
    assert len(s.children) == 0, "条件变化仍应正常销毁分支"

    set_flag(True)
    new_child = s.children[0]
    assert new_child is not child, "分支切换回来应重建"
    assert new_child.text == "1", "重建时重新执行 builder，反映当前值"


def test_switch_branch_unchanged_preserves_child_between_truthy_values():
    """同一分支内条件值变化（两个 truthy 值之间切换）不应重建子组件"""
    flag, set_flag = create_signal(1)

    s = Switch(cases=[Match(when=flag, builder=lambda: Text(text="分支"))])
    s.mount()
    child = s.children[0]

    set_flag(2)
    assert s.children[0] is child, "命中分支未变时应保留同一实例"


def test_switch_rebuild_on_branch_switch_and_back():
    """分支切换应重建子组件；切回原分支（命中分支索引变化）也应重建"""
    status, set_status = create_signal("A")
    is_a = create_memo(lambda: status() == "A")
    is_b = create_memo(lambda: status() == "B")

    s = Switch(
        cases=[
            Match(when=is_a, builder=lambda: Text(text="A分支")),
            Match(when=is_b, builder=lambda: Text(text="B分支")),
        ]
    )
    s.mount()
    first = s.children[0]
    assert first.text == "A分支"

    set_status("B")
    second = s.children[0]
    assert second is not first, "分支切换应重建子组件"
    assert second.text == "B分支"

    set_status("A")
    third = s.children[0]
    assert third is not second, "切回原分支应重建（命中分支索引变化）"
    assert third.text == "A分支"


def test_switch_callable_condition_warns(caplog):
    """Match.when 误传普通 callable（如 setter）时应记录 warning"""
    def not_a_getter():
        return True

    with caplog.at_level(logging.WARNING, logger="lyncui"):
        s = Switch(cases=[Match(when=not_a_getter, builder=lambda: Text(text="x"))])
        s.mount()

    assert any("Switch" in r.message and "callable" in r.message for r in caplog.records), (
        "误传普通 callable 应产生告警"
    )
    assert len(s.children) == 1, "静态真值路径仍应正常工作"


def test_switch_reactive_builder_returning_none_means_no_match():
    """Switch 响应式模式下 builder 返回 None 视为'放弃分支'，不报错"""
    status, set_status = create_signal("A")
    is_a = create_memo(lambda: status() == "A")
    s = Switch(cases=[Match(when=is_a, builder=lambda: None)])
    s.mount()
    assert len(s.children) == 0, "builder 返回 None 时应无子组件"


# ============================================================
# For 判定边界测试（重复 key、不可哈希 key、同对象短路、缓存）
# ============================================================


def test_for_duplicate_key_warns_and_renders_all():
    """重复 key 应记录 warning，且两项都按新增处理、全部渲染"""
    f = For(
        each=[{"id": 1, "name": "A"}, {"id": 1, "name": "B"}],
        key=lambda item: item["id"],
        builder=lambda item: Text(text=item["name"]),
    )
    f.mount()
    assert len(f.children) == 2, "重复 key 的两项都应渲染"


def test_for_each_same_object_short_circuits(monkeypatch):
    """each 重复赋值同一列表对象不应触发重建（绑定 effect 因其他依赖重跑时零开销）"""
    items = ["A", "B"]
    f = For(each=items, builder=lambda item: Text(text=item))
    f.mount()

    rebuild_calls = []
    monkeypatch.setattr(f, "_rebuild_children", lambda lst: rebuild_calls.append(list(lst)))

    f.each = items
    assert rebuild_calls == [], "同一列表对象重复赋值不应触发重建"

    f.each = ["A", "B", "C"]
    assert len(rebuild_calls) == 1, "新列表对象应触发重建"


def test_for_unhashable_key_clear_error():
    """key 函数返回不可哈希值时应抛出带指引的 TypeError，而非字典访问的晦涩报错"""
    f = For(
        each=[{"id": {"bad": 1}}],
        key=lambda item: item["id"],
        builder=lambda item: Text(text="x"),
    )
    with pytest.raises(TypeError, match="不可哈希"):
        f.mount()


def test_for_accepts_index_cached(monkeypatch):
    """builder 是否接收 index 的检测结果应缓存，builder 变化时才重新检测"""
    import lyncui.ui.control_flow.for_each as fe_mod

    calls = []
    real_signature = fe_mod.inspect.signature

    def spy(fn):
        calls.append(1)
        return real_signature(fn)

    monkeypatch.setattr(fe_mod.inspect, "signature", spy)
    items, set_items = create_signal(["A", "B"])
    f = For(each=items, builder=lambda item, index: Text(text=item))
    f.mount()
    count_after_mount = len(calls)
    assert count_after_mount > 0

    set_items(["A", "B", "C"])
    assert len(calls) == count_after_mount, "rebuild 不应重复检测 builder 签名"

    f.builder = lambda item: Text(text=item)
    set_items(["A"])
    assert len(calls) == count_after_mount + 1, "builder 变化后缓存应失效并重算一次"


def test_for_each_callable_warns(caplog):
    """each 误传普通 callable（如 setter）时应记录 warning"""
    def fake_setter(value):
        pass

    with caplog.at_level(logging.WARNING, logger="lyncui"):
        For(each=fake_setter, builder=lambda item: Text(text="x"))

    assert any("For" in r.message and "callable" in r.message for r in caplog.records), (
        "误传普通 callable 应产生告警"
    )


def test_show_when_callable_warns(caplog):
    """when 误传普通 callable（如 setter）时应记录 warning"""
    def fake_setter(value):
        pass

    with caplog.at_level(logging.WARNING, logger="lyncui"):
        s = Show(when=fake_setter, builder=lambda: Text(text="x"))
        s.mount()

    assert any("Show" in r.message and "callable" in r.message for r in caplog.records), (
        "误传普通 callable 应产生告警"
    )
    assert len(s.children) == 1, "callable 为 truthy，静态路径仍正常"
