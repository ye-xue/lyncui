"""Table 树形数据行测试（T10）。"""

import copy

import pytest

from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.ui import Table, Window
from tiny_gui.ui._metrics import table_metrics
from tiny_gui.ui.display.virtual_table import TableColumn

from ._spy_context import SpyContext

TREE = [
    {
        "key": "a",
        "name": "父A",
        "children": [
            {"key": "a1", "name": "子A1"},
            {"key": "a2", "name": "子A2"},
        ],
    },
    {"key": "b", "name": "父B", "children": [{"key": "b1", "name": "子B1"}]},
    {"key": "c", "name": "叶子C"},
]

FLAT = [{"key": "1", "name": "A"}, {"key": "2", "name": "B"}]


def _table(data=None, **kwargs):
    cols = [TableColumn(data_index="name", title="名称", width=200)]
    source = copy.deepcopy(list(data if data is not None else TREE))
    return Table(columns=cols, data_source=source, **kwargs)


def _mount(table):
    win = Window(title="t", width=600, height=400, child=table)
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


class TestTreeRecognition:
    def test_flat_data_unchanged(self):
        t = _table(FLAT)
        assert t._tree_active is False
        assert t._get_total_row_count() == 2
        assert t._tree_depth == []

    def test_tree_detected(self):
        t = _table()
        assert t._tree_active is True
        assert [r["name"] for r in t._tree_flat] == ["父A", "父B", "叶子C"]
        assert t._tree_depth == [0, 0, 0]

    def test_default_expand_all(self):
        t = _table(default_expand_all_rows=True)
        assert [r["key"] for r in t._tree_flat] == ["a", "a1", "a2", "b", "b1", "c"]
        assert t._tree_depth == [0, 1, 1, 0, 1, 0]

    def test_default_expanded_keys(self):
        t = _table(default_expanded_row_keys=["b"])
        assert [r["key"] for r in t._tree_flat] == ["a", "b", "b1", "c"]

    def test_controlled_expanded_keys(self):
        t = _table(tree_expanded_row_keys={"a"})
        assert [r["key"] for r in t._tree_flat] == ["a", "a1", "a2", "b", "c"]
        t.tree_expanded_row_keys = {"b"}
        assert [r["key"] for r in t._tree_flat] == ["a", "b", "b1", "c"]

    def test_missing_row_key(self):
        with pytest.raises(ValueError):
            _table([{"name": "无 key", "children": [{"key": "x", "name": "子"}]}])

    def test_duplicate_row_key(self):
        with pytest.raises(ValueError):
            _table(
                [
                    {"key": "x", "name": "A", "children": [{"key": "x", "name": "子"}]},
                ]
            )

    def test_row_builder_conflict(self):
        t = _table()
        with pytest.raises(ValueError):
            t.row_builder = lambda i: {"key": i}

    def test_custom_children_column(self):
        data = [{"key": "p", "name": "父", "kids": [{"key": "c", "name": "子"}]}]
        t = _table(data, children_column_name="kids")
        t._tree_expanded_keys.add("p")
        t._refresh_tree_view()
        assert [r["key"] for r in t._tree_flat] == ["p", "c"]


class TestTreeExpand:
    def test_toggle_by_arrow_index(self):
        t = _table()
        _mount(t)
        assert t._tree_toggle_expand(0) is True
        assert [r["key"] for r in t._tree_flat] == ["a", "a1", "a2", "b", "c"]
        assert t._tree_toggle_expand(0) is True
        assert [r["key"] for r in t._tree_flat] == ["a", "b", "c"]

    def test_leaf_cannot_expand(self):
        t = _table()
        assert t._tree_toggle_expand(2) is False

    def test_on_tree_expand_callback(self):
        calls = []
        t = _table(on_tree_expand=lambda keys, record, expanded: calls.append((record["key"], expanded)))
        t._tree_toggle_expand(0)
        assert calls == [("a", True)]
        assert t.tree_expanded_row_keys == {"a"}

    def test_expand_col_index(self):
        t = _table()
        assert t._tree_expand_col_index() == 0
        t.row_selection = {"type": "checkbox"}
        assert t._tree_expand_col_index() == 1

    def test_arrow_click_toggles(self):
        t = _table()
        _win, runner = _mount(t)
        from tiny_gui.core.events import EventType

        ax, ay = t.get_absolute_position()
        runner.dispatch_mouse(
            EventType.MOUSE_DOWN,
            int(ax + table_metrics()["expand_column_padding"] + 2),
            int(ay + t.header_height + 5),
        )
        assert t.tree_expanded_row_keys == {"a"}

    def test_row_click_expands_when_enabled(self):
        t = _table(tree_expand_on_row_click=True)
        _win, runner = _mount(t)
        from tiny_gui.core.events import EventType

        ax, ay = t.get_absolute_position()
        runner.dispatch_mouse(EventType.MOUSE_DOWN, int(ax + 80), int(ay + t.header_height + 5))
        assert t.tree_expanded_row_keys == {"a"}


class TestTreeSort:
    def test_recursive_sort(self):
        t = _table(default_expand_all_rows=True)
        t._sort_states = [("name", "descend")]
        t._apply_sort()
        names = [r["name"] for r in t._tree_flat]
        # 兄弟层递归排序：父B > 父A > 叶子C；子层 A2 > A1
        assert names == ["父B", "子B1", "父A", "子A2", "子A1", "叶子C"]


class TestTreeSelection:
    def test_check_strictly_true_independent(self):
        t = _table(default_expand_all_rows=True)
        t.row_selection = {"type": "checkbox", "check_strictly": True}
        t._toggle_row_selection(1)  # 子A1
        assert t.get_select_keys() == ["a1"]

    def test_check_strictly_false_cascade(self):
        t = _table(default_expand_all_rows=True)
        t.row_selection = {"type": "checkbox", "check_strictly": False}
        t._toggle_row_selection(0)  # 父A
        assert set(t.get_select_keys()) == {"a", "a1", "a2"}

        t._toggle_row_selection(0)
        assert t.get_select_keys() == []

    def test_check_strictly_false_parent_auto_checked(self):
        t = _table(default_expand_all_rows=True)
        t.row_selection = {"type": "checkbox", "check_strictly": False}
        t._toggle_row_selection(1)  # 子A1
        t._toggle_row_selection(2)  # 子A2 → 父 A 全选
        assert set(t.get_select_keys()) == {"a", "a1", "a2"}

    def test_half_checked_state(self):
        t = _table(default_expand_all_rows=True)
        t.row_selection = {"type": "checkbox", "check_strictly": False}
        t._toggle_row_selection(1)  # 仅子A1
        assert t._tree_half_checked() == {"a"}
        assert "a" not in t._selected_keys

    def test_disabled_half_checked_row_uses_disabled_colors(self):
        """禁用父行半选时不再画主色块：底色 / 标记走 Checkbox 禁用 token。"""
        from tiny_gui.theme import theme_manager

        t = _table(default_expand_all_rows=True)
        t.row_selection = {
            "type": "checkbox",
            "check_strictly": False,
            "get_check_box_props": lambda record: {"disabled": record["key"] == "a"},
        }
        t._toggle_row_selection(1)  # 仅子A1 → 父A 半选
        assert "a" in t._tree_half_checked()

        theme = theme_manager.current_theme
        ctx = SpyContext()
        t._render_selection_cell(ctx, 0, 0, 0, 32, 40)
        rects = [call for call in ctx.calls if call["method"] == "draw_rectangle"]
        lines = [call for call in ctx.calls if call["method"] == "draw_line"]
        assert rects[0]["fill"] == theme.fill_tertiary
        assert lines and all(line["color"] == theme.text_disabled for line in lines)

    def test_select_all_includes_collapsed_children(self):
        t = _table()  # 全部折叠
        t.row_selection = {"type": "checkbox"}
        t._toggle_select_all()
        assert set(t.get_select_keys()) == {"a", "a1", "a2", "b", "b1", "c"}

    def test_collapsed_children_stay_selected(self):
        t = _table(tree_expanded_row_keys={"a"})
        t.row_selection = {"type": "checkbox"}
        t._toggle_select_all()
        t._tree_toggle_expand(0)  # 收起
        assert set(t.get_select_keys()) == {"a", "a1", "a2", "b", "b1", "c"}
        t._tree_toggle_expand(0)  # 再展开仍选中
        assert set(t.get_select_keys()) == {"a", "a1", "a2", "b", "b1", "c"}


class TestTreeRenderAndMore:
    def test_metrics(self):
        metrics = table_metrics()
        # F-TB-18：tree_indent 15 → 16（4px 网格）
        assert metrics["tree_indent"] == 16
        assert metrics["expand_icon_size"] == 12
        assert metrics["expand_column_padding"] == 4

    def test_indent_size_validation(self):
        t = _table(indent_size=20)
        assert t.indent_size == 20
        with pytest.raises(ValueError):
            t.indent_size = -1

    def test_render_with_frozen_and_expandable(self):
        t = _table(
            default_expand_all_rows=True,
            frozen_col_count=1,
            expandable=True,
            expand_render=lambda rec, idx: None,
        )
        _mount(t)
        # 树箭头与详情展开共存：树展开状态独立
        t._tree_toggle_expand(0)
        assert "a" not in t.tree_expanded_row_keys
        t.toggle_row_expand("a")
        assert t.expanded_row_keys == {"a"}

    def test_set_cell_value_writes_record(self):
        t = _table(default_expand_all_rows=True)
        t.set_cell_value(0, 1, "新值")
        assert t._tree_flat[1]["name"] == "新值"
        assert t.get_record_by_key("a1")["name"] == "新值"

    def test_records_by_key_across_collapse(self):
        t = _table()
        assert t.get_record_by_key("a1")["name"] == "子A1"
        t._tree_toggle_expand(0)
        assert t.get_record_by_key("a1")["name"] == "子A1"
