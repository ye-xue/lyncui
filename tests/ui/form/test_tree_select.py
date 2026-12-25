"""TreeSelect 树选择测试。"""

import pytest

from lyncui.core.events import EventType, KeyEvent, KeyInputEvent
from lyncui.ui import BoxConstraints, Padding, TreeSelect, Window
from lyncui.ui._metrics import tree_select_metrics
from lyncui.ui.display.tree import TreeNode
from lyncui.ui.enums import ValidateStatus

DATA = [
    TreeNode(
        title="根",
        key="root",
        children=[
            TreeNode(title="子A", key="a"),
            TreeNode(title="子B", key="b"),
        ],
    ),
    TreeNode(title="独立", key="solo"),
]


def _make(headless_runner, ts, *, width=500, height=400, x=0, y=0):
    holder = Padding(padding=(x, y, 0, 0), child=ts)
    window = Window(title="ts", width=width, height=height, children=[holder])
    runner = headless_runner(window)
    runner.pump_frame()
    return window, runner


def _center(widget):
    ax, ay = widget.get_absolute_position()
    return int(ax + widget.width / 2), int(ay + widget.height / 2)


def _open(ts, runner):
    ts.open = True
    runner.pump_frame()


class TestTreeSelectDefaults:
    def test_defaults(self):
        ts = TreeSelect(tree_data=DATA)
        assert ts.multiple is False
        assert ts.checkable is False
        assert ts.value is None
        assert ts.placeholder == "请选择"
        assert ts._value_text.text == "请选择"

    def test_single_display(self):
        ts = TreeSelect(tree_data=DATA, value="a")
        assert ts._value_text.text == "子A"

    def test_unknown_value_display(self):
        ts = TreeSelect(tree_data=DATA, value="missing")
        assert ts._value_text.text == "missing"

    def test_invalid_multiple_value(self):
        with pytest.raises(ValueError):
            TreeSelect(tree_data=DATA, multiple=True, value="a")

    def test_checkable_implies_multi_value(self):
        ts = TreeSelect(tree_data=DATA, checkable=True, value=["a"])
        assert ts.value == ["a"]


class TestTreeSelectOpenAndSelect:
    def test_open_shows_tree(self, headless_runner):
        ts = TreeSelect(tree_data=DATA, default_expand_all=True)
        window, runner = _make(headless_runner, ts, x=20, y=20)
        _open(ts, runner)
        assert ts._is_open is True
        assert ts._tree.parent is ts._panel
        assert [n.key for n, _ in ts._visible_nodes()] == ["root", "a", "b", "solo"]

    def test_click_leaf_selects_and_closes(self, headless_runner):
        changes = []
        ts = TreeSelect(
            tree_data=DATA,
            default_expand_all=True,
            on_change=lambda v, nodes: changes.append((v, [n.key for n in nodes])),
        )
        window, runner = _make(headless_runner, ts, x=20, y=20)
        _open(ts, runner)
        tree = ts._tree
        row_h = tree.effective_row_height
        tx, ty = tree.get_absolute_position()
        # 子A 位于第 2 行
        runner.click(int(tx + 80), int(ty + row_h * 1.5))
        runner.pump_frame()
        assert ts.value == "a"
        assert ts._is_open is False
        assert changes[-1] == ("a", ["a"])
        assert ts._value_text.text == "子A"

    def test_outside_click_closes(self, headless_runner):
        ts = TreeSelect(tree_data=DATA)
        window, runner = _make(headless_runner, ts, x=20, y=20)
        _open(ts, runner)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 490, 390)
        runner.pump_frame()
        assert ts._is_open is False

    def test_escape_closes(self, headless_runner):
        ts = TreeSelect(tree_data=DATA)
        window, runner = _make(headless_runner, ts, x=20, y=20)
        _open(ts, runner)
        runner.dispatch_key(EventType.KEY_DOWN, 27)
        runner.pump_frame()
        assert ts._is_open is False

    def test_controlled_open(self, headless_runner):
        changes = []
        ts = TreeSelect(tree_data=DATA, open=False, on_open_change=changes.append)
        window, runner = _make(headless_runner, ts, x=20, y=20)
        x, y = _center(ts)
        runner.click(x, y)
        runner.pump_frame()
        assert ts._is_open is False
        assert changes == [True]
        ts.open = True
        runner.pump_frame()
        assert ts._is_open is True

    def test_disabled(self, headless_runner):
        ts = TreeSelect(tree_data=DATA, disabled=True)
        window, runner = _make(headless_runner, ts, x=20, y=20)
        x, y = _center(ts)
        runner.click(x, y)
        runner.pump_frame()
        assert ts._is_open is False


class TestTreeSelectMultiple:
    def test_tags_and_hidden(self):
        ts = TreeSelect(
            tree_data=DATA,
            multiple=True,
            max_tag_count=2,
            value=["a", "b", "solo"],
        )
        assert len(ts._tag_widgets) == 2
        assert ts._hidden_tags == 1
        assert ts._more_text.text == "+1"

    def test_click_toggles(self, headless_runner):
        changes = []
        ts = TreeSelect(
            tree_data=DATA,
            multiple=True,
            default_expand_all=True,
            on_change=lambda v, nodes: changes.append(v),
        )
        window, runner = _make(headless_runner, ts, x=20, y=20)
        _open(ts, runner)
        tree = ts._tree
        row_h = tree.effective_row_height
        tx, ty = tree.get_absolute_position()
        runner.click(int(tx + 80), int(ty + row_h * 1.5))  # 子A
        runner.pump_frame()
        runner.click(int(tx + 80), int(ty + row_h * 2.5))  # 子B
        runner.pump_frame()
        assert ts.value == ["a", "b"]
        assert changes == [["a"], ["a", "b"]]
        assert ts._is_open is True

    def test_clear_value(self):
        ts = TreeSelect(tree_data=DATA, multiple=True, allow_clear=True, value=["a"])
        ts._handle_clear_click()
        assert ts.value == []
        assert ts._tree.selected_keys == []


class TestTreeSelectCheckable:
    def test_check_cascade(self):
        ts = TreeSelect(tree_data=DATA, checkable=True, default_expand_all=True)
        root = DATA[0]
        ts._tree._toggle_check(root, None)
        assert set(ts.value) == {"root", "a", "b"}
        assert ts._tree.checked_keys == ["root", "a", "b"]

    def test_label_click_toggles_check(self):
        ts = TreeSelect(tree_data=DATA, checkable=True, default_expand_all=True)
        node = DATA[0].children[0]
        ts._handle_tree_select([node.key], {"node": node, "selected": True, "event": None})
        assert ts.value == ["a"]


class TestTreeSelectExpand:
    def test_default_expand_all(self):
        ts = TreeSelect(tree_data=DATA, default_expand_all=True)
        assert ts._tree.expanded_keys == ["root"]

    def test_default_expanded_keys(self):
        ts = TreeSelect(tree_data=DATA, default_expanded_keys=["root"])
        assert ts._tree.expanded_keys == ["root"]

    def test_controlled_expanded(self, headless_runner):
        ts = TreeSelect(tree_data=DATA, expanded_keys=[], on_expand=lambda keys: None)
        window, runner = _make(headless_runner, ts, x=20, y=20)
        _open(ts, runner)
        tree = ts._tree
        tx, ty = tree.get_absolute_position()
        runner.click(int(tx + 5), int(ty + tree.effective_row_height * 0.5))  # 箭头
        runner.pump_frame()
        # 受控：父级未更新时吸附回空
        assert ts._tree.expanded_keys == []


class TestTreeSelectSearch:
    def test_search_filters(self, headless_runner):
        ts = TreeSelect(tree_data=DATA, show_search=True, default_expand_all=True)
        window, runner = _make(headless_runner, ts, x=20, y=20)
        _open(ts, runner)
        ts._tree.search_value = "子B"
        runner.pump_frame()
        keys = [n.key for n, _ in ts._visible_nodes()]
        assert keys == ["root", "b"]

    def test_search_input_exists(self):
        ts = TreeSelect(tree_data=DATA, show_search=True)
        assert ts._tree._search_input is not None


class TestTreeSelectLazy:
    def test_sync_load(self):
        loaded = []

        def load(node):
            loaded.append(node.key)
            return [TreeNode(title="懒子级", key=f"{node.key}-c")]

        ts = TreeSelect(
            tree_data=[TreeNode(title="懒根", key="lazy")], load_data=load
        )
        node = ts._tree.tree_data[0]
        ts._tree._start_load(node)
        assert loaded == ["lazy"]
        assert ts._tree.tree_data[0].children[0].title == "懒子级"


class TestTreeSelectKeyboard:
    def test_arrow_down_opens(self, headless_runner):
        ts = TreeSelect(tree_data=DATA, default_expand_all=True)
        window, runner = _make(headless_runner, ts, x=20, y=20)
        evt = KeyInputEvent(EventType.KEY_DOWN, KeyEvent(40))
        evt.target = ts
        evt.current_target = ts
        ts._handle_key_down(evt)
        runner.pump_frame()
        assert ts._is_open is True

    def test_navigation_and_enter(self, headless_runner):
        ts = TreeSelect(tree_data=DATA, default_expand_all=True)
        window, runner = _make(headless_runner, ts, x=20, y=20)
        _open(ts, runner)
        ts._highlight_index(1)  # 子A
        evt = KeyInputEvent(EventType.KEY_DOWN, KeyEvent(13))
        evt.target = ts
        evt.current_target = ts
        ts._handle_key_down(evt)
        assert ts.value == "a"
        assert ts._is_open is False

    def test_arrow_left_collapses(self, headless_runner):
        ts = TreeSelect(tree_data=DATA, default_expand_all=True)
        window, runner = _make(headless_runner, ts, x=20, y=20)
        _open(ts, runner)
        ts._highlight_index(0)  # 根
        evt = KeyInputEvent(EventType.KEY_DOWN, KeyEvent(37))
        evt.target = ts
        evt.current_target = ts
        ts._handle_key_down(evt)
        assert ts._tree.expanded_keys == []


class TestTreeSelectMisc:
    def test_layout_height(self):
        ts = TreeSelect(tree_data=DATA, size="large")
        w, h = ts.layout(BoxConstraints(0, 300, 0, 300))
        assert w == 300
        assert h == 40

    def test_status(self):
        ts = TreeSelect(tree_data=DATA, status="error")
        assert ts.status == ValidateStatus.ERROR

    def test_metrics(self):
        metrics = tree_select_metrics()
        assert metrics["max_height"] == 320
        assert metrics["min_width"] == 200

    def test_tree_data_update(self):
        ts = TreeSelect(tree_data=DATA, value="a")
        ts.tree_data = [TreeNode(title="新", key="new")]
        assert ts._tree.tree_data[0].key == "new"

    def test_unmount_disposes_panel(self, headless_runner):
        ts = TreeSelect(tree_data=DATA)
        window, runner = _make(headless_runner, ts, x=20, y=20)
        _open(ts, runner)
        panel = ts._panel
        ts.parent.remove_child(ts)
        runner.pump_frame()
        assert ts._panel is None
        assert panel not in window.overlays

    def test_theme_change(self):
        ts = TreeSelect(tree_data=DATA)
        ts._on_theme_changed("light")
        assert ts._value_text is not None
