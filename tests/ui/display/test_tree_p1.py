"""Tree P1：checkable / 搜索 / 异步加载测试。"""

import time

from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.ui import InputVariant, Tree, TreeNode, Window
from tiny_gui.ui._metrics import tree_metrics


def _nodes():
    return [
        TreeNode("水果", "fruit", children=[TreeNode("苹果", "apple"), TreeNode("香蕉", "banana")]),
        TreeNode("蔬菜", "veg", children=[TreeNode("白菜", "cabbage")]),
    ]


def _mount(tree, width=420, height=320):
    win = Window(title="t", width=width, height=height, children=[tree])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


class TestTreeCheckable:
    def test_parent_check_selects_descendants(self):
        checks = []
        tree = Tree(tree_data=_nodes(), checkable=True, on_check=lambda keys, info: checks.append((list(keys), info)))
        _, runner = _mount(tree)
        try:
            runner.click(27, int(tree._search_height + tree.effective_row_height / 2))
            assert set(tree.checked_keys) == {"fruit", "apple", "banana"}
            assert checks[-1][1]["node"].key == "fruit"
            assert checks[-1][1]["checked"] is True
        finally:
            runner.teardown()

    def test_parent_uncheck_removes_descendants(self):
        tree = Tree(tree_data=_nodes(), checkable=True)
        _, runner = _mount(tree)
        try:
            tree.checked_keys = ["fruit", "apple", "banana"]
            runner.click(27, int(tree._search_height + tree.effective_row_height / 2))
            assert tree.checked_keys == []
        finally:
            runner.teardown()

    def test_partial_state(self):
        tree = Tree(tree_data=_nodes(), checkable=True)
        tree.checked_keys = ["apple"]
        parent = tree.tree_data[0]
        assert tree._node_check_state(parent) is None
        assert tree._node_check_state(parent.children[0]) is True
        assert tree._node_check_state(parent.children[1]) is False

    def test_checked_keys_expands_parent(self):
        tree = Tree(tree_data=_nodes(), checkable=True, checked_keys=["fruit"])
        assert set(tree.checked_keys) == {"fruit", "apple", "banana"}

    def test_unknown_checked_key_rejected(self):
        tree = Tree(tree_data=_nodes(), checkable=True)
        try:
            tree.checked_keys = ["ghost"]
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("未知 checked key 应抛 ValueError")


class TestTreeSearch:
    def test_search_filters_with_ancestors(self):
        tree = Tree(tree_data=_nodes(), show_search=True)
        _, runner = _mount(tree)
        try:
            assert tree._search_height > 0
            tree.search_value = "苹果"
            runner.pump_frame()
            visible = [node.key for node, _ in tree._visible_nodes()]
            assert visible == ["fruit", "apple"]
        finally:
            runner.teardown()

    def test_search_case_insensitive_and_clear(self):
        tree = Tree(tree_data=[TreeNode("Alpha", "a"), TreeNode("Beta", "b")], show_search=True)
        tree.search_value = "alpha"
        assert [n.key for n, _ in tree._visible_nodes()] == ["a"]
        tree.search_value = ""
        assert [n.key for n, _ in tree._visible_nodes()] == ["a", "b"]

    def test_search_input_created(self):
        tree = Tree(tree_data=_nodes(), show_search=True)
        _, runner = _mount(tree)
        try:
            assert tree._search_input is not None
            assert tree._search_input.parent is tree
            ctx = runner.pump_frame()
            assert "搜索" in ctx.texts()
        finally:
            runner.teardown()

    def test_search_bar_spans_full_row_width(self):
        """回归：搜索栏曾预留 scrollbar_width，右缘比行底色内缩 8px；且不应自带边框。"""
        tree = Tree(tree_data=_nodes(), show_search=True, selected_keys=["fruit"])
        _, runner = _mount(tree)
        try:
            ctx = runner.pump_frame()
            search_input = tree._search_input
            assert search_input.variant == InputVariant.BORDERLESS
            assert search_input.offset_x == 0
            assert search_input.width == tree.width
            row_rects = [r for r in ctx.rects() if abs(r.height - tree.effective_row_height) < 0.01]
            assert row_rects, "选中行应有底色矩形"
            # antd：高亮是 node-content-wrapper（switcher 之后，随内容宽度 + paddingInline）
            wrapper = row_rects[0]
            metrics = tree_metrics()
            assert wrapper.x == tree.effective_row_height + metrics["text_gap"]
            assert wrapper.x + wrapper.width <= tree.width
        finally:
            runner.teardown()

    def test_selected_band_geometry_antd(self):
        """回归：选中首项时高亮曾从 x=8 起画，压住箭头 / 勾选框。

        antd 结构：indent → switcher(24) + margin 4 → checkbox(16) + margin 4 →
        node-content-wrapper（自带 paddingInline 8 + 圆角，随内容宽度收缩）。
        """
        tree = Tree(
            tree_data=[TreeNode("水果", "fruit", children=[TreeNode("苹果", "apple")])],
            selected_keys=["fruit"],
            checkable=True,
            expanded_keys=["fruit"],
        )
        _, runner = _mount(tree)
        try:
            ctx = runner.pump_frame()
            metrics = tree_metrics()
            row_rects = [r for r in ctx.rects() if abs(r.height - tree.effective_row_height) < 0.01]
            assert row_rects, "选中行应有底色矩形"
            band = row_rects[0]
            slot = tree.effective_row_height
            expected_x = slot + metrics["text_gap"] + metrics["checkbox_size"] + metrics["checkbox_gap"]
            assert band.x == expected_x, "高亮必须从 checkbox 之后开始，不能盖住箭头/勾选框"
            pad = metrics["highlight_inset_x"]
            text = next(c for c in ctx.calls if c["method"] == "draw_text" and c["text"] == "水果")
            pad_x = metrics["highlight_inset_x"]
            assert text["rect"].x == expected_x + pad_x
            assert band.width == text["rect"].x - expected_x + text["rect"].width + pad
            # 勾选框在 switcher 槽之后、高亮之前
            boxes = [
                r
                for r in ctx.rects()
                if abs(r.width - metrics["checkbox_size"]) < 0.01
                and abs(r.height - metrics["checkbox_size"]) < 0.01
            ]
            assert boxes and boxes[0].x == slot + metrics["text_gap"]
            assert boxes[0].x + boxes[0].width <= band.x
        finally:
            runner.teardown()

    def test_tree_select_panel_uses_block_node(self):
        """antd TreeSelect 下拉内 content wrapper 为 flex:auto（铺满剩余行宽）。"""
        from tiny_gui.ui import TreeSelect

        select = TreeSelect(tree_data=_nodes())
        assert select._tree.block_node is True
        tree = Tree(tree_data=_nodes(), selected_keys=["fruit"], block_node=True)
        _, runner = _mount(tree)
        try:
            ctx = runner.pump_frame()
            band = next(
                r
                for r in ctx.rects()
                if abs(r.height - tree.effective_row_height) < 0.01
            )
            assert band.x + band.width == tree.width
        finally:
            runner.teardown()


class TestTreeSearchHitArea:
    """搜索栏不属于行区域（回归：int() 向零取整把栏内负偏移误算成行 0）。"""

    def _tree(self):
        return Tree(tree_data=_nodes(), show_search=True, expanded_keys=["fruit", "veg"])

    def test_click_lower_half_of_search_input_does_not_select(self):
        tree = self._tree()
        _, runner = _mount(tree)
        try:
            lower_y = int(tree._search_input.offset_y + tree._search_input.height - 2)
            runner.click(27, lower_y)
            assert tree.selected_keys == []
            assert tree._search_input.focused is True
        finally:
            runner.teardown()

    def test_click_search_bar_padding_does_not_select(self):
        tree = self._tree()
        _, runner = _mount(tree)
        try:
            runner.click(27, int(tree._search_height) - 2)
            assert tree.selected_keys == []
        finally:
            runner.teardown()

    def test_hover_in_search_bar_has_no_row_highlight(self):
        tree = self._tree()
        _, runner = _mount(tree)
        try:
            runner.move_mouse(27, int(tree._search_height) - 2)
            assert tree._hovered_node is None
        finally:
            runner.teardown()

    def test_click_first_row_still_selects(self):
        tree = self._tree()
        _, runner = _mount(tree)
        try:
            runner.click(27, int(tree._search_height + tree.effective_row_height / 2))
            assert tree.selected_keys == ["fruit"]
        finally:
            runner.teardown()


class TestTreeLoadData:
    def test_sync_list_load(self):
        node = TreeNode("动态", "dynamic")
        tree = Tree(tree_data=[node], load_data=lambda n: [TreeNode("子1", "c1"), TreeNode("子2", "c2")])
        _, runner = _mount(tree)
        try:
            assert tree._visible_nodes() == [(node, 0)]
            tree._start_load(node)
            runner.pump_frame()
            assert [child.key for child in node.children] == ["c1", "c2"]
            assert "dynamic" in tree.expanded_keys
            assert [n.key for n, _ in tree._visible_nodes()] == ["dynamic", "c1", "c2"]
        finally:
            runner.teardown()

    def test_awaitable_load(self):
        node = TreeNode("异步", "async")

        async def loader(n):
            return [TreeNode("异步子", "async-child")]

        tree = Tree(tree_data=[node], load_data=loader)
        win, runner = _mount(tree)
        try:
            tree._start_load(node)
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline and node.key in tree._loading_keys:
                win.event_loop.process_events()
                time.sleep(0.01)
            runner.pump_frame()
            assert [child.key for child in node.children] == ["async-child"]
            assert "async" in tree.expanded_keys
        finally:
            runner.teardown()

    def test_load_error_clears_loading(self):
        node = TreeNode("失败", "fail")

        def loader(n):
            raise RuntimeError("boom")

        tree = Tree(tree_data=[node], load_data=loader)
        tree._start_load(node)
        assert node.key not in tree._loading_keys
