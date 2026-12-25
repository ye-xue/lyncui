"""Index 组件测试（Solid Index 语义：按索引复用）

覆盖：item 响应式 getter 绑定 / 长度增删只增删对应行 / 移动不重建行 /
单参 builder / unmount 清理 / 返回值校验。
"""

import pytest

from lyncui import create_signal
from lyncui.ui import BoxConstraints, Column, Row
from lyncui.ui.control_flow import Index
from lyncui.ui.display.text import Text


def test_index_initial_render_with_item_binding():
    """item getter 可直接绑定组件属性；列表变化时行内容原地更新"""
    items, set_items = create_signal(["A", "B", "C"])
    created = []

    def render(item, index):
        created.append(index)
        return Row(children=[Text(text=item), Text(text=f"@{index}")])

    f = Index(each=items, builder=render)
    f.mount()

    assert [c._children[0].text for c in f.children] == ["A", "B", "C"]
    assert created == [0, 1, 2]

    # 索引 0 的内容变为 X：行不重建，文本原地更新
    row0 = f.children[0]
    set_items(["X", "B", "C"])
    assert f.children[0] is row0, "按索引复用：行实例不重建"
    assert row0._children[0].text == "X"
    assert created == [0, 1, 2], "内容变化不应重新调用 builder"


def test_index_length_change_creates_and_destroys_rows():
    """长度变化：只新增/销毁对应索引的行，其余行复用"""
    items, set_items = create_signal(["A", "B", "C"])
    f = Index(each=items, builder=lambda item, index: Text(text=item))
    f.mount()
    originals = list(f.children)

    set_items(["A", "B"])
    assert len(f.children) == 2
    assert f.children == originals[:2], "缩减只销毁末尾行"

    set_items(["A", "B", "C", "D"])
    assert len(f.children) == 4
    assert f.children[:2] == originals[:2], "扩展保留既有行"
    assert f.children[2].text == "C"


def test_index_move_does_not_rebuild_rows():
    """移动（仅顺序变化）：行实例按索引复用，内容原地更新（与 For keyed 的差异）"""
    items, set_items = create_signal(["A", "B", "C"])
    f = Index(each=items, builder=lambda item, index: Text(text=item))
    f.mount()
    originals = list(f.children)

    set_items(["B", "A", "C"])

    assert f.children == originals, "Index：移动不重建行（索引语义不变）"
    assert [c.text for c in f.children] == ["B", "A", "C"]


def test_index_single_arg_builder():
    """单参 builder：只接收 item getter"""
    items, set_items = create_signal(["1", "2"])
    f = Index(each=items, builder=lambda item: Text(text=item))
    f.mount()

    assert [c.text for c in f.children] == ["1", "2"]
    set_items(["3", "4"])
    assert [c.text for c in f.children] == ["3", "4"]


def test_index_static_list_renders_once():
    """静态列表：mount 时渲染一次"""
    f = Index(each=["A", "B"], builder=lambda item, index: Text(text=item))
    f.mount()
    assert [c.text for c in f.children] == ["A", "B"]


def test_index_each_callable_warns(caplog):
    """each 误传普通 callable 时 warning"""
    import logging

    def fake_setter(value):
        pass

    with caplog.at_level(logging.WARNING, logger="lyncui"):
        Index(each=fake_setter, builder=lambda item: Text(text="x"))

    assert any("Index" in r.message and "callable" in r.message for r in caplog.records)


def test_index_builder_must_return_component():
    """builder 返回非 Component 抛 TypeError"""
    f = Index(each=["A"], builder=lambda item, index: "not a component")
    with pytest.raises(TypeError, match="Component"):
        f.mount()


def test_index_unmount_clears_rows():
    """unmount 销毁全部行"""
    items, set_items = create_signal(["A", "B"])
    f = Index(each=items, builder=lambda item, index: Text(text=item))
    f.mount()
    assert len(f.children) == 2

    f.unmount()
    assert f.children == []

    set_items(["A", "B", "C"])
    assert f.children == [], "卸载后不应再重建行"


def test_index_layout_and_builder_update():
    """layout 垂直堆叠；运行期替换 builder 重建行"""
    items, _ = create_signal(["A", "B"])
    f = Index(each=items, builder=lambda item, index: Text(text=item))
    f.mount()
    w, h = f.layout(BoxConstraints(0, 500, 0, 500))
    assert w > 0 and h > 0

    f.builder = lambda item, index: Text(text=f"[{item()}]")
    assert [c.text for c in f.children] == ["[A]", "[B]"]


def test_index_composes_in_column():
    """Index 可作为 Column 子组件参与布局"""
    items, _ = create_signal(["A", "B"])
    col = Column(children=[Index(each=items, builder=lambda item, index: Text(text=item))])
    col.mount()
    col.layout(BoxConstraints(0, 500, 0, 500))
    assert col._children[0].width > 0
