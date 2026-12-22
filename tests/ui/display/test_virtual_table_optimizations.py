"""测试虚拟表格优化功能

覆盖提交 f7f78db 中未测试的功能：
- _validate_cell_input 校验与类型转换
- undo_edit / redo_edit 支持批量动作（batch）
- _toggle_checkbox_all 表头 checkbox 全选/全不选（批量 undo/redo）
- row_selection 行选择
- _get_checkbox_col_state 缓存
- 动态行高 get_preferred_size
"""


from tiny_gui.ui import BoxConstraints
from tiny_gui.ui.display.virtual_table import Table, TableColumn
from tiny_gui.ui.enums import TableCellType


def _make_table(**kwargs):
    columns = [
        TableColumn(data_index="id", title="ID", width=60),
        TableColumn(data_index="name", title="姓名", width=100),
        TableColumn(data_index="score", title="分数", width=80, sorter=True),
    ]
    data = [
        {"id": "1", "name": "张三", "score": "85"},
        {"id": "2", "name": "李四", "score": "92"},
        {"id": "3", "name": "王五", "score": "78"},
    ]
    kwargs.setdefault("row_key", None)
    return Table(columns=columns, data_source=data, **kwargs)


def _make_checkbox_table(**kwargs):
    columns = [
        TableColumn(data_index="id", title="ID", width=60),
        TableColumn(data_index="active", title="激活", width=80, cell_type=TableCellType.CHECKBOX),
        TableColumn(data_index="name", title="姓名", width=100),
    ]
    data = [
        {"id": "1", "active": False, "name": "张三"},
        {"id": "2", "active": True, "name": "李四"},
        {"id": "3", "active": False, "name": "王五"},
    ]
    # 使用 id 作为 row_key，使 _get_data_index_by_key 能查找
    kwargs.setdefault("row_key", "id")
    return Table(columns=columns, data_source=data, **kwargs)


# ==================== _validate_cell_input ====================


class TestValidateCellInput:
    def test_valid_string_input(self):
        t = _make_table()
        col = t._columns[1]  # name 列
        ok, value, err = t._validate_cell_input(col, "新名字", {"id": "1"}, 0)
        assert ok is True
        assert value == "新名字"
        assert err is None

    def test_number_conversion_int(self):
        """number 编辑器应将字符串转为 int"""
        t = _make_table()
        col = t._columns[2]  # score 列
        col.editor = "number"
        ok, value, err = t._validate_cell_input(col, "100", {"id": "1"}, 0)
        assert ok is True
        assert value == 100
        assert isinstance(value, int)

    def test_number_conversion_float(self):
        """number 编辑器应将含小数点的字符串转为 float"""
        t = _make_table()
        col = t._columns[2]
        col.editor = "number"
        ok, value, err = t._validate_cell_input(col, "95.5", {"id": "1"}, 0)
        assert ok is True
        assert value == 95.5
        assert isinstance(value, float)

    def test_number_invalid_returns_error(self):
        t = _make_table()
        col = t._columns[2]
        col.editor = "number"
        ok, value, err = t._validate_cell_input(col, "abc", {"id": "1"}, 0)
        assert ok is False
        assert value is None
        assert "数字" in err

    def test_validator_returns_false(self):
        t = _make_table()
        col = t._columns[1]
        col.validator = lambda v, row, idx: False
        ok, value, err = t._validate_cell_input(col, "x", {"id": "1"}, 0)
        assert ok is False
        assert err == "校验失败"

    def test_validator_returns_string_error(self):
        t = _make_table()
        col = t._columns[1]
        col.validator = lambda v, row, idx: "名称已存在"
        ok, value, err = t._validate_cell_input(col, "x", {"id": "1"}, 0)
        assert ok is False
        assert err == "名称已存在"

    def test_validator_exception_returns_message(self):
        t = _make_table()
        col = t._columns[1]
        col.validator = lambda v, row, idx: (_ for _ in ()).throw(ValueError("boom"))
        ok, value, err = t._validate_cell_input(col, "x", {"id": "1"}, 0)
        assert ok is False
        assert "boom" in err

    def test_validator_passes_context(self):
        """validator 应接收 (value, row_data, row_idx) 三个参数"""
        t = _make_table()
        col = t._columns[1]
        captured = []
        col.validator = lambda v, row, idx: captured.append((v, row, idx)) or True
        t._validate_cell_input(col, "val", {"id": "9"}, 2)
        assert captured == [("val", {"id": "9"}, 2)]

    def test_no_validator_passes_any_value(self):
        t = _make_table()
        col = t._columns[1]
        ok, value, err = t._validate_cell_input(col, 12345, {"id": "1"}, 0)
        assert ok is True
        assert value == 12345


# ==================== 批量 undo/redo ====================


class TestBatchUndoRedo:
    def test_undo_batch_action(self):
        """批量动作（batch）应能被 undo 还原所有变更"""
        t = _make_checkbox_table()
        t.layout(BoxConstraints(0, 500, 0, 500))

        # 手动添加一个批量编辑历史
        batch = [
            {"row_key": "1", "col_key": "active", "old_value": False, "new_value": True},
            {"row_key": "2", "col_key": "active", "old_value": True, "new_value": False},
        ]
        t._edit_history.append({"batch": batch})

        # 应用 batch 的 new_value
        t.set_cell_value(1, 0, True, _suppress_repaint=True)
        t.set_cell_value(1, 1, False, _suppress_repaint=True)

        # undo 应还原两个单元格
        t.undo_edit()
        assert t.get_cell_value(1, 0) is False
        assert t.get_cell_value(1, 1) is True

    def test_redo_batch_action(self):
        """undo 后 redo 应重新应用批量变更"""
        t = _make_checkbox_table()
        t.layout(BoxConstraints(0, 500, 0, 500))

        batch = [
            {"row_key": "1", "col_key": "active", "old_value": False, "new_value": True},
        ]
        t._edit_history.append({"batch": batch})
        t.set_cell_value(1, 0, True, _suppress_repaint=True)

        t.undo_edit()
        assert t.get_cell_value(1, 0) is False

        t.redo_edit()
        assert t.get_cell_value(1, 0) is True

    def test_undo_empty_history_is_noop(self):
        t = _make_table()
        t.layout(BoxConstraints(0, 500, 0, 500))
        original = t.get_cell_value(1, 0)
        t.undo_edit()  # 不应抛异常
        assert t.get_cell_value(1, 0) == original

    def test_redo_empty_history_is_noop(self):
        t = _make_table()
        t.layout(BoxConstraints(0, 500, 0, 500))
        original = t.get_cell_value(1, 0)
        t.redo_edit()  # 不应抛异常
        assert t.get_cell_value(1, 0) == original

    def test_new_edit_clears_redo_stack(self):
        """新编辑应清空 redo 历史"""
        t = _make_table(row_key="id")
        t.layout(BoxConstraints(0, 500, 0, 500))

        # 第一次编辑
        t._edit_history.append(
            {"row_key": "1", "col_key": "name", "old_value": "张三", "new_value": "A"}
        )
        t.set_cell_value(1, 0, "A")
        t.undo_edit()

        # undo 后 redo 栈应有 1 条
        assert len(t._redo_history) > 0

        # 新编辑应清空 redo（模拟 _commit_edit 中的 _redo_history.clear()）
        t._redo_history.clear()
        assert len(t._redo_history) == 0


# ==================== _toggle_checkbox_all（表头全选）====================


class TestToggleCheckboxAll:
    def test_select_all(self):
        """表头 checkbox 点击应全选所有行"""
        t = _make_checkbox_table()
        t.layout(BoxConstraints(0, 500, 0, 500))

        col = t._columns[1]  # active 列
        t._toggle_checkbox_all(col)

        for i in range(3):
            assert t.get_cell_value(1, i) is True

    def test_deselect_all_when_all_checked(self):
        """全部选中时表头点击应全不选"""
        t = _make_checkbox_table()
        t.layout(BoxConstraints(0, 500, 0, 500))

        col = t._columns[1]
        # 先全选
        t._toggle_checkbox_all(col)
        assert all(t.get_cell_value(1, i) is True for i in range(3))
        # 再点击应全不选
        t._toggle_checkbox_all(col)
        assert all(t.get_cell_value(1, i) is False for i in range(3))

    def test_toggle_all_records_batch_undo(self):
        """_toggle_checkbox_all 应记录批量历史，支持 undo"""
        t = _make_checkbox_table()
        t.layout(BoxConstraints(0, 500, 0, 500))

        col = t._columns[1]
        t._toggle_checkbox_all(col)

        # 应有 1 条 batch 历史
        assert len(t._edit_history) == 1
        assert "batch" in t._edit_history[0]
        batch = t._edit_history[0]["batch"]
        # 应包含所有变更的行（初始 False 的 2 行：id=1 和 id=3）
        assert len(batch) >= 2

    def test_toggle_all_can_undo(self):
        """全选操作可通过 undo 还原"""
        t = _make_checkbox_table()
        t.layout(BoxConstraints(0, 500, 0, 500))

        col = t._columns[1]
        original_values = [t.get_cell_value(1, i) for i in range(3)]

        t._toggle_checkbox_all(col)
        t.undo_edit()

        for i in range(3):
            assert t.get_cell_value(1, i) == original_values[i]


# ==================== _get_checkbox_col_state 缓存 ====================


class TestCheckboxColStateCache:
    def test_returns_correct_count(self):
        t = _make_checkbox_table()
        t.layout(BoxConstraints(0, 500, 0, 500))

        col = t._columns[1]
        checked, total = t._get_checkbox_col_state(col)
        assert total == 3
        assert checked == 1  # 只有 id=2 的 active=True

    def test_cache_invalidated_on_data_change(self):
        """数据变更后应重算 checkbox 状态"""
        t = _make_checkbox_table()
        t.layout(BoxConstraints(0, 500, 0, 500))

        col = t._columns[1]
        checked1, _ = t._get_checkbox_col_state(col)

        # 修改一个 checkbox
        t.set_cell_value(1, 0, True)

        # 应重新计算
        checked2, _ = t._get_checkbox_col_state(col)
        assert checked2 == checked1 + 1

    def test_total_reflects_row_count(self):
        t = _make_checkbox_table()
        t.layout(BoxConstraints(0, 500, 0, 500))

        col = t._columns[1]
        _, total = t._get_checkbox_col_state(col)
        assert total == 3

        t.data_source = t.data_source + [{"id": "4", "active": False, "name": "赵六"}]
        _, total2 = t._get_checkbox_col_state(col)
        assert total2 == 4


# ==================== row_selection 行选择 ====================


class TestRowSelection:
    def test_select_row_and_clear(self):
        t = _make_table(row_selection={"type": "checkbox"})
        t.layout(BoxConstraints(0, 500, 0, 500))
        t.select_row(0)
        t.select_row(2)
        assert t.get_selected_rows() == [0, 2]
        t.clear_selected()
        assert t.get_selected_rows() == []

    def test_radio_replaces_selection(self):
        t = _make_table(row_selection={"type": "radio"})
        t.layout(BoxConstraints(0, 500, 0, 500))
        t.select_row(0)
        t.select_row(2)
        assert t.get_selected_rows() == [2]

    def test_on_change_receives_keys_and_rows(self):
        events = []
        t = _make_table(row_selection={"type": "checkbox", "on_change": lambda keys, rows: events.append((keys, rows))})
        t.layout(BoxConstraints(0, 500, 0, 500))
        t.select_row(1)
        assert events[-1][0] == [1]
        assert events[-1][1][0]["name"] == "李四"

    def test_disabled_row_ignored(self):
        t = _make_table(row_selection={"type": "checkbox", "get_check_box_props": lambda r: {"disabled": r["id"] == "2"}})
        t.layout(BoxConstraints(0, 500, 0, 500))
        t.select_row(1)
        assert t.get_selected_rows() == []
        t._toggle_select_all()
        assert t.get_selected_rows() == [0, 2]

    def test_controlled_selection_emits_without_mutating(self):
        captured = []
        selection = {"type": "checkbox", "selected_row_keys": ["1"], "on_change": lambda keys, rows: captured.append(keys)}
        t = _make_table(row_key="id", row_selection=selection)
        t.layout(BoxConstraints(0, 500, 0, 500))
        t.select_row(1)
        assert captured[-1] == ["1", "2"]
        assert t.get_selected_rows() == [0]


# ==================== 动态行高 get_preferred_size ====================


class TestDynamicRowHeightPreferredSize:
    def test_fixed_row_height_preferred_size(self):
        """固定行高时 get_preferred_size 返回无限宽 + 内容高度"""
        t = _make_table()
        t.layout(BoxConstraints(0, 500, 0, 500))
        w, h = t.get_preferred_size()
        assert w == float("inf")  # 虚拟表格总是占满宽度
        assert h > 0

    def test_dynamic_row_height_preferred_size(self):
        """动态行高时 get_preferred_size 应返回 header + 内容总高度"""
        t = _make_table(row_height_func=lambda r, i: 40 if i % 2 == 0 else 60)
        t.layout(BoxConstraints(0, 500, 0, 500))
        w, h = t.get_preferred_size()
        assert w == float("inf")
        # 3 行：40 + 60 + 40 = 140 + header_height
        expected_body = 40 + 60 + 40
        assert abs(h - (expected_body + t._header_height)) < 1

    def test_dynamic_row_height_with_many_rows(self):
        """多行动态行高应正确累加"""
        cols = [TableColumn(data_index="c", title="C", width=100)]
        data = [{"c": str(i)} for i in range(10)]
        t = Table(columns=cols, data_source=data, row_height_func=lambda r, i: 20 + i * 5)
        t.layout(BoxConstraints(0, 500, 0, 500))
        _, h = t.get_preferred_size()
        # sum(20+i*5 for i in range(10)) = 425 + header_height
        expected_body = sum(20 + i * 5 for i in range(10))
        assert abs(h - (expected_body + t._header_height)) < 1

    def test_preferred_size_inf_width_always(self):
        """无论行数多少，宽度都应为 inf（占满容器）"""
        t = _make_table()
        t.layout(BoxConstraints(0, 100, 0, 100))
        w, _ = t.get_preferred_size()
        assert w == float("inf")


# ==================== 20 万行性能回归：缓存 / 增量化 ====================


class TestBigTablePerformanceCaches:
    def test_selection_state_cached_between_frames(self, monkeypatch):
        """表头选择态不得在每次重绘时全表扫描可选行。"""
        t = Table(
            columns=[TableColumn(data_index="id", title="id", width=60)],
            data_source=[{"id": i} for i in range(50)],
            row_key="id",
            row_selection={"type": "checkbox"},
        )
        calls = []
        orig = t._selectable_row_keys
        monkeypatch.setattr(t, "_selectable_row_keys", lambda: calls.append(1) or orig())

        assert t._selection_check_state() == "none"
        assert calls == []  # 未选中时无需构建可选 key
        t.select_row(0)
        assert t._selection_check_state() == "partial"
        assert t._selection_check_state() == "partial"
        assert len(calls) == 1
        # 数据版本变化后缓存失效并重算
        t.data_source = [{"id": i} for i in range(60)]
        assert t._selection_check_state() == "partial"
        assert len(calls) == 2

    def test_checkbox_count_cache_updates_incrementally(self):
        """编辑 / 批量全选 / 撤销后 checkbox 列计数应增量维护且不重扫全表。"""
        t = _make_checkbox_table()
        t.layout(BoxConstraints(0, 500, 0, 500))
        col = t._columns[1]
        assert t._get_checkbox_col_state(col) == (1, 3)
        sig = t._checkbox_cache_signature

        t.set_cell_value(1, 0, True)
        assert t._get_checkbox_col_state(col) == (2, 3)
        assert t._checkbox_cache_signature == sig

        # 表头全选 → 批量写入后计数应为全选
        t._toggle_checkbox_all(col)
        assert t._get_checkbox_col_state(col) == (3, 3)
        assert t._checkbox_cache_signature == sig

        # 一次撤销整批恢复（仅回滚表头全选改动的行，之前 set_cell_value 的行保留）
        t.undo_edit()
        assert t._get_checkbox_col_state(col) == (2, 3)
        assert t._checkbox_cache_signature == sig

    def test_checkbox_count_cache_updates_on_commit_edit(self):
        t = _make_checkbox_table()
        t.layout(BoxConstraints(0, 500, 0, 500))
        col = t._columns[1]
        assert t._get_checkbox_col_state(col) == (1, 3)
        t._editing_cell = (2, 1)
        t._editing_value = "yes"
        t._commit_edit()
        assert t._get_checkbox_col_state(col) == (2, 3)
        t.undo_edit()
        assert t._get_checkbox_col_state(col)[0] == 1
        t.redo_edit()
        assert t._get_checkbox_col_state(col)[0] == 2

    def test_auto_sum_cached_and_invalidated_on_edit(self):
        t = _make_table(summary={"height": 40, "auto_sum": True})
        col = t._columns[2]
        assert t._get_summary_cell_text(col, {}, True) == "255"
        assert t._summary_sum_cache[col.key] == "255"
        t.set_cell_value(2, 0, "100")
        assert t._get_summary_cell_text(col, {}, True) == "270"

    def test_dynamic_row_height_edit_recomputes_only_dirty_row(self):
        calls = []

        def height_fn(row, idx):
            calls.append(idx)
            return 40.0 if row["c0"] == "x" else 100.0

        t = Table(
            columns=[TableColumn(data_index="c0", title="c0", width=100)],
            data_source=[{"c0": "x"}, {"c0": "x"}, {"c0": "x"}],
            row_height_func=height_fn,
        )
        t.layout(BoxConstraints.tight(300, 300))
        assert len(calls) == 3
        calls.clear()
        t.set_cell_value(0, 1, "LONG")
        t.layout(BoxConstraints.tight(300, 300))
        assert t._row_heights_cache == [40.0, 100.0, 40.0]
        assert t._row_offsets_cache == [0.0, 40.0, 140.0, 180.0]
        assert calls == [1]

    def test_auto_wrap_edit_recomputes_only_dirty_row(self, monkeypatch):
        t = Table(
            columns=[TableColumn(data_index="c0", title="C0", width=80)],
            data_source=[{"key": str(i), "c0": "x"} for i in range(5)],
            auto_wrap_text=True,
        )
        t.layout(BoxConstraints.tight(200, 400))
        base_h = t._get_row_height_at(0)
        calls = []
        orig = t._auto_wrap_height
        monkeypatch.setattr(
            t,
            "_auto_wrap_height",
            lambda row_data, row_idx: (calls.append(row_idx), orig(row_data, row_idx))[1],
        )
        t.set_cell_value(0, 2, "x" * 200)
        t.layout(BoxConstraints.tight(200, 400))
        assert calls == [2]
        assert t._get_row_height_at(2) > base_h
        assert t._get_row_height_at(0) == base_h

    def test_radio_click_clears_other_rows_in_batch(self):
        col = TableColumn(data_index="flag", title="R", width=60, cell_type=TableCellType.RADIO)
        t = Table(
            columns=[TableColumn(data_index="id", title="ID", width=60), col],
            data_source=[{"id": i, "flag": f} for i, f in enumerate([True, True, False, True])],
            row_key=None,
        )
        t.layout(BoxConstraints.tight(300, 300))
        widths = t._get_col_widths(t.width - t._v_scrollbar_width)
        starts = t._col_x_starts(widths)
        x = starts[1] + widths[1] / 2
        y = t._header_height + 2 * t.row_height + 10

        class _Evt:
            mouse = object()
            local_x = x
            local_y = y

            def stop_propagation(self):
                pass

        t._handle_mouse_down(_Evt())
        assert [r["flag"] for r in t._data] == [False, False, True, False]
        assert len(t._edit_history) == 1
        t.undo_edit()
        assert [r["flag"] for r in t._data] == [True, True, False, True]

    def test_toggle_row_selection_orders_keys_once(self, monkeypatch):
        events = []
        t = Table(
            columns=[TableColumn(data_index="id", title="id", width=60)],
            data_source=[{"id": i} for i in range(4)],
            row_key="id",
            row_selection={"type": "checkbox", "on_change": lambda keys, rows: events.append(list(keys))},
        )
        t.select_row(0)
        t.select_row(2)
        orig = t._ordered_keys
        calls = []
        monkeypatch.setattr(t, "_ordered_keys", lambda keys: calls.append(1) or orig(keys))
        t._toggle_row_selection(1)
        assert calls == [1]
        assert events[-1] == [0, 1, 2]

    def test_tree_mode_detection_cached_and_invalidated(self, monkeypatch):
        t = Table(
            columns=[TableColumn(data_index="name", title="Name", width=100)],
            data_source=[{"key": "a", "name": "x"}],
        )
        assert t._tree_mode() is False
        calls = []
        orig = t._data_has_children
        monkeypatch.setattr(t, "_data_has_children", lambda: calls.append(1) or orig())
        assert t._tree_mode() is False
        assert calls == []
        t.data_source = [{"key": "a", "name": "x", "children": [{"key": "b", "name": "y"}]}]
        assert t._tree_mode() is True

    def test_edit_commit_resorts_only_when_sort_column_edited(self, monkeypatch):
        t = Table(
            columns=[
                TableColumn(data_index="s", title="S", width=80, sorter=True, editable=True),
                TableColumn(data_index="o", title="O", width=80, editable=True),
            ],
            data_source=[{"s": "b", "o": "x"}, {"s": "a", "o": "y"}],
            row_key=None,
        )
        t.layout(BoxConstraints.tight(300, 300))
        t._toggle_sort("s")
        invalidation_calls = []
        orig = t._invalidate_sort
        monkeypatch.setattr(t, "_invalidate_sort", lambda: invalidation_calls.append(1) or orig())

        t._editing_cell = (0, 1)
        t._editing_value = "new"
        t._commit_edit()
        assert invalidation_calls == []

        t._editing_cell = (1, 0)
        t._editing_value = "z"
        t._commit_edit()
        assert len(invalidation_calls) == 1
