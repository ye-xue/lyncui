import pytest

from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Tree
from lyncui.ui._metrics import tree_metrics
from lyncui.ui.display.tree import TreeNode

from ._spy_context import SpyContext


class TestTreeNode:
    def test_default(self):
        node = TreeNode(title="根节点", key="root")
        assert node.title == "根节点"
        assert node.key == "root"
        assert node.children is None
        assert node.disabled is False
        assert not hasattr(node, "expanded")
        assert not hasattr(node, "selected")

    def test_with_children(self):
        child1 = TreeNode(title="子节点1", key="c1")
        child2 = TreeNode(title="子节点2", key="c2")
        parent = TreeNode(title="父节点", key="p", children=[child1, child2])
        assert len(parent.children) == 2

    def test_disabled(self):
        node = TreeNode(title="禁用", key="d", disabled=True)
        assert node.disabled is True


class TestTree:
    def test_default(self):
        t = Tree()
        assert t.indent is None
        assert t.effective_indent == tree_metrics()["indent"]
        assert t.selected_keys == []
        assert t.expanded_keys == []

    def test_with_tree_data(self):
        data = [
            TreeNode(title="节点1", key="1"),
            TreeNode(title="节点2", key="2"),
        ]
        t = Tree(tree_data=data)
        assert len(t._nodes) == 2

    def test_selected_keys_single(self):
        t = Tree(tree_data=[TreeNode(title="A", key="a"), TreeNode(title="B", key="b")])
        t.selected_keys = ["a"]
        assert t.selected_keys == ["a"]
        with pytest.raises(ValueError):
            t.selected_keys = ["a", "b"]

    def test_container_surface_uses_bg_and_radius(self):
        t = Tree(tree_data=[TreeNode(title="A", key="a")])
        t.layout(BoxConstraints(0, 300, 0, 200))
        ctx = SpyContext()
        t.render(ctx)
        rects = [c for c in ctx.calls if c["method"] == "draw_rectangle"]
        theme = theme_manager.current_theme
        assert rects[0]["fill"] == theme.bg_container
        assert rects[0]["radius"] == theme.border_radius

    def test_expanded_keys_multiple(self):
        t = Tree(
            tree_data=[
                TreeNode(title="A", key="a", children=[TreeNode(title="A1", key="a1")]),
                TreeNode(title="B", key="b", children=[TreeNode(title="B1", key="b1")]),
            ]
        )
        t.expanded_keys = ["a", "b"]
        assert t.expanded_keys == ["a", "b"]

    def test_unknown_key_rejected(self):
        t = Tree(tree_data=[TreeNode(title="A", key="a")])
        with pytest.raises(ValueError):
            t.selected_keys = ["nope"]

    def test_layout(self):
        data = [
            TreeNode(title="节点1", key="1"),
            TreeNode(title="节点2", key="2"),
        ]
        t = Tree(tree_data=data)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert w > 0
        assert h > 0

    def test_layout_empty(self):
        t = Tree()
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert w >= 0
        assert h >= 0

    def test_flatten_visible(self):
        child = TreeNode(title="子节点", key="1-1")
        parent = TreeNode(title="父节点", key="1", children=[child])
        t = Tree(tree_data=[parent])
        flat = t._flatten_visible_nodes(t._nodes, 0)
        assert len(flat) == 1
        t.expanded_keys = ["1"]
        flat = t._flatten_visible_nodes(t._nodes, 0)
        assert len(flat) == 2

    def test_tree_data_change_prunes_missing_keys(self):
        parent = TreeNode(title="父", key="p", children=[TreeNode(title="子", key="c")])
        t = Tree(tree_data=[parent], selected_keys=["c"], expanded_keys=["p", "c"])
        t.tree_data = [TreeNode(title="新", key="n")]
        assert t.selected_keys == []
        assert t.expanded_keys == []


class TestTreeMultiple:
    def _tree(self):
        data = [
            TreeNode(title="节点1", key="1"),
            TreeNode(title="节点2", key="2"),
            TreeNode(title="节点3", key="3"),
        ]
        t = Tree(tree_data=data, multiple=True)
        t.layout(BoxConstraints(0, 300, 0, 300))
        return t

    def _click(self, tree, x, y):
        from lyncui.core.events import EventType, MouseEvent, MouseInputEvent

        evt = MouseInputEvent(EventType.MOUSE_DOWN, MouseEvent(int(x), int(y)))
        evt.target = tree
        evt.current_target = tree
        tree._handle_mouse_down(evt)

    def test_multiple_selected_keys(self):
        t = self._tree()
        t.selected_keys = ["1", "2"]
        assert t.selected_keys == ["1", "2"]

    def test_single_mode_regression(self):
        t = Tree(tree_data=[TreeNode(title="A", key="a"), TreeNode(title="B", key="b")])
        assert t.multiple is False
        with pytest.raises(ValueError):
            t.selected_keys = ["a", "b"]

    def test_click_toggles(self):
        t = self._tree()
        row_h = t.effective_row_height
        self._click(t, 60, row_h * 0.5)
        assert t.selected_keys == ["1"]
        self._click(t, 60, row_h * 1.5)
        assert t.selected_keys == ["1", "2"]
        self._click(t, 60, row_h * 0.5)
        assert t.selected_keys == ["2"]

    def test_on_select_payload(self):
        calls = []
        t = self._tree()
        t.on_select = lambda keys, info: calls.append((keys, info["selected"]))
        row_h = t.effective_row_height
        self._click(t, 60, row_h * 0.5)
        self._click(t, 60, row_h * 0.5)
        assert calls == [(["1"], True), ([], False)]

    def test_switch_to_single_trims(self):
        t = self._tree()
        t.selected_keys = ["1", "2", "3"]
        t.multiple = False
        assert t.selected_keys == ["1"]

    def test_click_does_not_expand_with_arrow_zone(self):
        data = [TreeNode(title="父", key="p", children=[TreeNode(title="子", key="c")])]
        t = Tree(tree_data=data, multiple=True)
        t.layout(BoxConstraints(0, 300, 0, 300))
        row_h = t.effective_row_height
        self._click(t, 5, row_h * 0.5)  # 箭头区
        assert t.expanded_keys == ["p"]
        assert t.selected_keys == []
