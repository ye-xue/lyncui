"""Empty 组件与 ListView / Tree 空状态接入测试。"""

from lyncui.ui import Button, Empty, ListView, Text, Tree, TreeNode, Window


def _mount(headless_runner, child, width=400, height=300):
    window = Window(title="T", width=width, height=height, child=child)
    runner = headless_runner(window)
    ctx = runner.pump_frame()
    return runner, ctx


def test_empty_state_renders_icon_text_and_description(headless_runner):
    _runner, ctx = _mount(
        headless_runner,
        Empty(description="没有数据", details="试试调整筛选条件"),
    )
    texts = ctx.texts()
    assert "没有数据" in texts
    assert "试试调整筛选条件" in texts


def test_list_view_shows_empty_state_without_children(headless_runner):
    empty = Empty(description="列表为空")
    list_view = ListView(empty=empty)
    _runner, ctx = _mount(headless_runner, list_view)

    assert empty.visible is True
    assert "列表为空" in ctx.texts()
    assert list_view.max_scroll == 0


def test_list_view_hides_empty_state_with_children(headless_runner):
    empty = Empty(description="列表为空")
    list_view = ListView(children=[Text(text="内容")], empty=empty)
    _runner, ctx = _mount(headless_runner, list_view)

    assert empty.visible is False
    assert "内容" in ctx.texts()


def test_list_view_empty_action_is_clickable(headless_runner):
    clicks = []
    action = Button(text="新建", on_click=lambda e=None: clicks.append(1))
    list_view = ListView(empty=Empty(description="列表为空", children=[action]))
    runner, _ctx = _mount(headless_runner, list_view)

    x, y = action.get_absolute_position()
    runner.click(int(x + action.width / 2), int(y + action.height / 2))

    assert clicks == [1]


def test_tree_shows_empty_state_without_nodes(headless_runner):
    empty = Empty(description="树为空")
    tree = Tree(tree_data=[], empty=empty)
    _runner, ctx = _mount(headless_runner, tree)

    assert empty.visible is True
    assert "树为空" in ctx.texts()


def test_tree_hides_empty_state_with_nodes(headless_runner):
    empty = Empty(description="树为空")
    tree = Tree(tree_data=[TreeNode("根节点", "root")], empty=empty)
    _runner, ctx = _mount(headless_runner, tree)

    assert empty.visible is False
    assert "根节点" in ctx.texts()
