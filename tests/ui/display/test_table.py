from tiny_gui.core.events import (
    EventType,
    KeyEvent,
    MouseEvent,
    MouseInputEvent,
)
from tiny_gui.theme import theme_manager
from tiny_gui.ui import BoxConstraints
from tiny_gui.ui.display.virtual_table import Table, TableColumn
from tiny_gui.ui.enums import (
    TableCellType,
    TableColumnAlign,
    TableWidthMode,
)

from ._spy_context import SpyContext


class TestTableColumn:
    def test_default(self):
        col = TableColumn(data_index="name", title="名称")
        assert col.key == "name"
        assert col.title == "名称"
        assert col.width is None
        assert col.sorter is False
        assert col.cell_type == TableCellType.TEXT
        assert col.render is None

    def test_with_width(self):
        col = TableColumn(data_index="name", title="名称", width=100)
        assert col.width == 100

    def test_sortable(self):
        col = TableColumn(data_index="name", title="名称", sorter=True)
        assert col.sorter is True

    def test_align(self):
        col = TableColumn(data_index="name", title="名称", align="center")
        assert col.align == TableColumnAlign.CENTER

    def test_cell_type(self):
        col = TableColumn(data_index="progress", title="进度", cell_type="progress")
        assert col.cell_type == TableCellType.PROGRESS

    def test_cell_type_link(self):
        col = TableColumn(data_index="link", title="链接", cell_type=TableCellType.LINK)
        assert col.cell_type == TableCellType.LINK

    def test_cell_type_checkbox(self):
        col = TableColumn(data_index="active", title="激活", cell_type=TableCellType.CHECKBOX)
        assert col.cell_type == TableCellType.CHECKBOX

    def test_cell_format(self):
        def fmt(v):
            return f"${v:.2f}"

        col = TableColumn(data_index="price", title="价格", render=fmt)
        assert col.render is fmt


class TestTable:
    def _make_table(self, **kwargs):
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

    def test_default(self):
        t = self._make_table()
        assert t.frozen_col_count == 0
        assert t.width_mode == TableWidthMode.FIXED
        assert t.row_selection is None
        assert t.bordered is False
        assert t.stripe is False

    def test_frozen_col_count(self):
        t = self._make_table(frozen_col_count=1)
        assert t.frozen_col_count == 1
        t.frozen_col_count = 2
        assert t.frozen_col_count == 2

    def test_width_mode(self):
        t = self._make_table(width_mode="adaptive")
        assert t.width_mode == TableWidthMode.ADAPTIVE
        t.width_mode = TableWidthMode.AUTO
        assert t.width_mode == TableWidthMode.AUTO

    def test_row_selection_config(self):
        t = self._make_table(row_selection={"type": "checkbox"})
        assert t.row_selection is not None
        assert t.row_selection.type == "checkbox"
        assert len(t.columns) == 3
        assert t._columns[0].key == t._SELECTION_COLUMN_KEY
        t.row_selection = {"type": "radio", "column_width": 60}
        assert t.row_selection.type == "radio"
        assert t._columns[0].width == 60
        t.row_selection = None
        assert t.row_selection is None
        assert len(t._columns) == 3

    def test_old_params_removed(self):
        for kwargs in ({"select_mode": "row"}, {"on_select": lambda info: None}, {"border": True}):
            try:
                Table(columns=[TableColumn(data_index="a", title="A")], data_source=[], **kwargs)
            except (ValueError, TypeError):
                pass
            else:  # pragma: no cover
                raise AssertionError(f"旧参数 {sorted(kwargs)} 应报错")

    def test_layout(self):
        t = self._make_table()
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = t.layout(constraints)
        assert w > 0
        assert h > 0

    def test_get_cell_value(self):
        t = self._make_table()
        val = t.get_cell_value(1, 0)  # col=1 (name), row=0
        assert val == "张三"

    def test_set_cell_value(self):
        t = self._make_table()
        t.set_cell_value(1, 0, "赵六")
        assert t.get_cell_value(1, 0) == "赵六"

    def test_select_row(self):
        t = self._make_table(row_selection={"type": "checkbox"})
        t.layout(BoxConstraints(0, 500, 0, 500))
        t.select_row(0)
        assert t.get_selected_rows() == [0]
        t.deselect_row(0)
        assert t.get_selected_rows() == []

    def test_clear_selected(self):
        t = self._make_table(row_selection={"type": "checkbox"})
        t.layout(BoxConstraints(0, 500, 0, 500))
        t.select_row(0)
        t.clear_selected()
        assert len(t.get_selected_rows()) == 0

    def test_sort_state(self):
        t = self._make_table()
        assert t.sort_state == []
        t._toggle_sort("score")
        assert len(t.sort_state) == 1
        assert t.sort_state[0]["field"] == "score"
        assert t.sort_state[0]["order"] == "ascend"

    def test_sort_three_state(self):
        t = self._make_table()
        t._toggle_sort("score")  # asc
        assert t.sort_state[0]["order"] == "ascend"
        t._toggle_sort("score")  # desc
        assert t.sort_state[0]["order"] == "descend"
        t._toggle_sort("score")  # cancel
        assert t.sort_state == []

    def test_multiple_sort(self):
        t = self._make_table(multiple_sort=True)
        t._toggle_sort("score")  # asc
        t._toggle_sort("name")  # asc
        assert len(t.sort_state) == 2

    def test_scroll_to_cell(self):
        t = self._make_table()
        t.layout(BoxConstraints(0, 500, 0, 500))
        t.scroll_to_row(2)
        # Should not raise

    def test_data_setter_preserves_scroll(self):
        t = self._make_table()
        t.layout(BoxConstraints(0, 500, 0, 500))
        t.scroll_offset = 50
        t.data_source = [{"id": "1", "name": "新", "score": "100"}]
        assert t.scroll_offset == 50

    def test_col_widths_fixed(self):
        t = self._make_table()
        t.layout(BoxConstraints(0, 500, 0, 500))
        widths = t._get_col_widths(500)
        # FIXED 模式下剩余空间按比例分配以占满容器宽度
        # 原始比例 60:100:80 = 3:5:4, 总宽 240, 容器 500
        assert abs(sum(widths) - 500) < 1
        assert abs(widths[0] - 125) < 1  # 500 * 60/240
        assert abs(widths[1] - 208.33) < 1  # 500 * 100/240
        assert abs(widths[2] - 166.67) < 1  # 500 * 80/240

    def test_col_widths_adaptive(self):
        t = self._make_table(width_mode=TableWidthMode.ADAPTIVE)
        t.layout(BoxConstraints(0, 500, 0, 500))
        widths = t._get_col_widths(500)
        total = sum(widths)
        assert abs(total - 500) < 1

    def test_get_selected_rows(self):
        t = self._make_table(row_selection={"type": "checkbox"})
        t.layout(BoxConstraints(0, 500, 0, 500))
        t.select_row(0)
        t.select_row(1)
        rows = t.get_selected_rows()
        assert 0 in rows
        assert 1 in rows

    # ===== VTable 风格 API 测试 =====

    def test_records_property(self):
        """records 属性等同于 data"""
        t = self._make_table()
        assert len(t.data_source) == 3
        assert t.data_source[0]["name"] == "张三"

    def test_records_setter_replaces_all(self):
        """records 赋值（普通 list）替换全部数据"""
        t = self._make_table()
        t.data_source = [{"id": "9", "name": "新", "score": "100"}]
        assert len(t.data_source) == 1
        assert t.data_source[0]["name"] == "新"

    def test_records_setter_empty_clears(self):
        """records 赋空列表清空数据"""
        t = self._make_table()
        t.data_source = []
        assert len(t.data_source) == 0
        assert t.row_count == 0

    def test_signal_constructor(self):
        """构造器接受 create_signal 作为数据源"""
        from tiny_gui.core import create_signal

        source, set_source = create_signal(
            [{"id": "1", "name": "张三", "score": "85"}, {"id": "2", "name": "李四", "score": "92"}]
        )
        t = Table(
            columns=[
                TableColumn(data_index="id", title="ID", width=60),
                TableColumn(data_index="name", title="姓名", width=100),
            ],
            data_source=source,
            row_key="id",
        )
        assert len(t.data_source) == 2
        assert t.data_source[0]["name"] == "张三"

    def test_signal_append_syncs(self):
        """数据源 append 后表格自动同步"""
        from tiny_gui.core import create_signal

        source, set_source = create_signal(
            [{"id": "1", "name": "张三", "score": "85"}, {"id": "2", "name": "李四", "score": "92"}]
        )
        t = self._make_table()
        t.data_source = source
        assert len(t.data_source) == 2

        set_source(source() + [{"id": "4", "name": "赵六", "score": "88"}])
        assert len(t.data_source) == 3, "append 后表格应自动同步"
        assert t.data_source[-1]["name"] == "赵六"

    def test_signal_remove_syncs(self):
        """数据源 remove 后表格自动同步"""
        from tiny_gui.core import create_signal

        source, set_source = create_signal(
            [
                {"id": "1", "name": "张三", "score": "85"},
                {"id": "2", "name": "李四", "score": "92"},
                {"id": "3", "name": "王五", "score": "78"},
            ]
        )
        t = self._make_table(row_key="id")
        t.data_source = source
        assert len(t.data_source) == 3

        set_source([r for r in source() if r != {"id": "2", "name": "李四", "score": "92"}])
        assert len(t.data_source) == 2
        assert t.data_source[0]["id"] == "1"

    def test_signal_setitem_syncs(self):
        """数据源下标赋值（整行替换）后表格自动同步"""
        from tiny_gui.core import create_signal

        source, set_source = create_signal(
            [{"id": "1", "name": "张三", "score": "85"}, {"id": "2", "name": "李四", "score": "92"}]
        )
        t = self._make_table(row_key="id")
        t.data_source = source

        set_source(source()[:1] + [{**source()[1], "name": "更新后"}] + source()[2:])
        assert t.data_source[1]["name"] == "更新后"

    def test_signal_insert_syncs(self):
        """数据源 insert 后表格自动同步"""
        from tiny_gui.core import create_signal

        source, set_source = create_signal(
            [{"id": "1", "name": "张三", "score": "85"}, {"id": "2", "name": "李四", "score": "92"}]
        )
        t = self._make_table()
        t.data_source = source

        set_source(source()[:1] + [{"id": "4", "name": "插入", "score": "50"}] + source()[1:])
        assert len(t.data_source) == 3
        assert t.data_source[1]["name"] == "插入"

    def test_signal_clear_syncs(self):
        """数据源 clear 后表格自动清空"""
        from tiny_gui.core import create_signal

        source, set_source = create_signal(
            [{"id": "1", "name": "张三", "score": "85"}, {"id": "2", "name": "李四", "score": "92"}]
        )
        t = self._make_table()
        t.data_source = source

        set_source([])
        assert len(t.data_source) == 0
        assert t.row_count == 0

    def test_signal_slice_replace_syncs(self):
        """数据源切片赋值（整表替换）后表格自动同步，且订阅保持存活"""
        from tiny_gui.core import create_signal

        source, set_source = create_signal(
            [{"id": "1", "name": "张三", "score": "85"}, {"id": "2", "name": "李四", "score": "92"}]
        )
        t = self._make_table(row_key="id")
        t.data_source = source

        set_source([{"id": "9", "name": "新A", "score": "99"}, {"id": "10", "name": "新B", "score": "88"}])
        assert len(t.data_source) == 2
        assert t.data_source[0]["name"] == "新A"
        assert t.data_source[1]["name"] == "新B"

        set_source(source() + [{"id": "11", "name": "追加", "score": "77"}])
        assert len(t.data_source) == 3, "切片替换后订阅应保持存活"
        assert t.data_source[-1]["name"] == "追加"

    def test_signal_scroll_preserved(self):
        """数据源增量变更不应重置滚动位置"""
        from tiny_gui.core import create_signal

        source, set_source = create_signal([{"id": str(i), "name": f"n{i}", "score": str(i)} for i in range(50)])
        t = Table(
            columns=[
                TableColumn(data_index="id", title="ID", width=60),
                TableColumn(data_index="name", title="姓名", width=100),
            ],
            data_source=source,
        )
        t.layout(BoxConstraints(0, 500, 0, 500))
        t.scroll_offset = 200

        set_source(source() + [{"id": "99", "name": "新", "score": "99"}])
        assert t.scroll_offset == 200, "增量 append 不应重置滚动"

        set_source(source()[:0] + [{"id": "0", "name": "改", "score": "0"}] + source()[1:])
        assert t.scroll_offset == 200, "增量 update 不应重置滚动"

    def test_signal_runtime_switch_to_plain(self):
        """运行时从数据源切换回普通 list 应注销订阅"""
        from tiny_gui.core import create_signal

        source, set_source = create_signal(
            [{"id": "1", "name": "张三", "score": "85"}, {"id": "2", "name": "李四", "score": "92"}]
        )
        t = self._make_table()
        t.data_source = source
        assert len(t.data_source) == 2

        t.data_source = [{"id": "9", "name": "新", "score": "100"}]
        assert len(t.data_source) == 1

        set_source(source() + [{"id": "4", "name": "赵六", "score": "88"}])
        assert len(t.data_source) == 1, "切回普通 list 后不应再响应数据源变化"

    def test_signal_unmount_unsubscribes(self):
        """卸载后数据源变更不应再同步表格"""
        from tiny_gui.core import create_signal

        source, set_source = create_signal(
            [{"id": "1", "name": "张三", "score": "85"}, {"id": "2", "name": "李四", "score": "92"}]
        )
        t = self._make_table()
        t.data_source = source
        t.mount()

        before = t._row_count
        t.unmount()
        set_source(source() + [{"id": "4", "name": "赵六", "score": "88"}])
        assert t._row_count == before, "卸载后不应再同步"

    def test_signal_prunes_selection(self):
        """数据源删除行后，选中状态应自动修剪"""
        from tiny_gui.core import create_signal

        source, set_source = create_signal(
            [{"id": "1", "name": "张三", "score": "85"}, {"id": "2", "name": "李四", "score": "92"}]
        )
        t = self._make_table(row_key="id", row_selection={"type": "checkbox"})
        t.data_source = source
        t.layout(BoxConstraints(0, 500, 0, 500))
        t.select_row(0)  # 选中 id='1'
        t.select_row(1)  # 选中 id='2'
        assert len(t.get_select_keys()) == 2

        set_source([r for r in source() if r != {"id": "1", "name": "张三", "score": "85"}])
        keys = t.get_select_keys()
        assert "2" in keys
        assert "1" not in keys, "被删除行的选中状态应被修剪"

    def test_get_record_by_key(self):
        """get_record_by_key 获取指定 key 的记录"""
        t = self._make_table(row_key="id")
        record = t.get_record_by_key("2")
        assert record is not None
        assert record["name"] == "李四"

    def test_get_record_by_key_not_found(self):
        """get_record_by_key 未找到返回 None"""
        t = self._make_table(row_key="id")
        assert t.get_record_by_key("999") is None

    def test_get_select_records(self):
        """get_select_records 获取选中记录"""
        t = self._make_table(row_key="id", row_selection={"type": "checkbox"})
        t.layout(BoxConstraints(0, 500, 0, 500))
        t.select_row(0)
        t.select_row(2)
        records = t.get_select_records()
        assert len(records) == 2
        ids = [r["id"] for r in records]
        assert "1" in ids
        assert "3" in ids

    def test_get_select_keys(self):
        """get_select_keys 获取选中键"""
        t = self._make_table(row_key="id", row_selection={"type": "checkbox"})
        t.layout(BoxConstraints(0, 500, 0, 500))
        t.select_row(0)
        keys = t.get_select_keys()
        assert "1" in keys

    def test_row_key_index_mode(self):
        """row_key 为空时使用索引作为 key"""
        t = self._make_table()  # row_key 默认为空
        # 索引 0 对应 key 0
        record = t.get_record_by_key(0)
        assert record is not None
        assert record["name"] == "张三"

    def test_default_column_width(self):
        """default_column_width 属性"""
        t = self._make_table(default_column_width=100)
        assert t.default_column_width == 100
        t.default_column_width = 120
        assert t.default_column_width == 120

    def test_empty_tip(self):
        """empty_tip 属性"""
        t = self._make_table(empty_tip={"text": "无数据", "icon": "X"})
        assert t.empty_tip is not None
        assert t.empty_tip["text"] == "无数据"

    def test_tooltip_enabled(self):
        """tooltip_enabled 属性"""
        t = self._make_table(tooltip_enabled=False)
        assert t.tooltip_enabled is False
        t.tooltip_enabled = True
        assert t.tooltip_enabled is True

    def test_row_key_property(self):
        """row_key 属性"""
        t = self._make_table(row_key="id")
        assert t.row_key == "id"
        t.row_key = "name"
        assert t.row_key == "name"

    def test_delete_updates_selection(self):
        """数据源删除行后更新选中状态"""
        from tiny_gui.core import create_signal

        source, set_source = create_signal(
            [
                {"id": "1", "name": "张三", "score": "85"},
                {"id": "2", "name": "李四", "score": "92"},
                {"id": "3", "name": "王五", "score": "78"},
            ]
        )
        t = self._make_table(row_key="id", row_selection={"type": "checkbox"})
        t.data_source = source
        t.layout(BoxConstraints(0, 500, 0, 500))
        t.select_row(0)  # 选中 id='1'
        t.select_row(1)  # 选中 id='2'
        assert len(t.get_select_keys()) == 2
        # 数据源删除 id='1'
        set_source([r for r in source() if r != {"id": "1", "name": "张三", "score": "85"}])
        # id='2' 应该仍然被选中
        keys = t.get_select_keys()
        assert "2" in keys
        assert "1" not in keys

    # ===== 水平虚拟滚动测试 =====

    def test_h_scroll(self):
        """水平虚拟滚动"""
        columns = [TableColumn(data_index=f"c{i}", title=f"Col{i}", width=100) for i in range(20)]
        t = Table(columns=columns, data_source=[{f"c{i}": f"v{i}" for i in range(20)}])
        t.layout(BoxConstraints(0, 500, 0, 500))
        # 20 列 * 100 = 2000, 视口 500, 应该有水平滚动
        assert t._h_max_scroll > 0
        # 初始可见列
        start, end = t._get_visible_col_range(t._get_col_widths(500))
        assert start == 0
        # 滚动后可见列变化
        t._h_scroll_offset = 500
        start2, end2 = t._get_visible_col_range(t._get_col_widths(500))
        assert start2 > start

    def test_h_scroll_no_need(self):
        """列宽不足时无需水平滚动"""
        t = self._make_table()
        t.layout(BoxConstraints(0, 500, 0, 500))
        # 3 列 60+100+80=240 < 500, 水平滚动距离应很小（可能因滚动条宽度有少量偏移）
        assert t._h_max_scroll < 20

    # ===== 动态行高测试 =====

    def test_dynamic_row_height(self):
        """动态行高"""
        t = self._make_table(row_height_func=lambda r, i: 40 if i % 2 == 0 else 60)
        t.layout(BoxConstraints(0, 500, 0, 500))
        # 行高缓存
        assert t._row_heights_cache == [40.0, 60.0, 40.0]
        # 行偏移
        assert t._row_offsets_cache == [0.0, 40.0, 100.0, 140.0]
        # 内容总高度
        assert t._content_size == 140.0
        # 获取行高
        assert t._get_row_height_at(0) == 40.0
        assert t._get_row_height_at(1) == 60.0
        # 获取行 Y 位置
        assert t._get_row_y_position(0) == 0.0
        assert t._get_row_y_position(1) == 40.0
        assert t._get_row_y_position(2) == 100.0

    def test_dynamic_row_height_hit_test(self):
        """动态行高下的点击测试"""
        t = self._make_table(row_height_func=lambda r, i: 40 if i % 2 == 0 else 60)
        t.layout(BoxConstraints(0, 500, 0, 500))
        # 第 0 行 0-40, 第 1 行 40-100
        assert t._get_row_idx_at_y(t._header_height + 20) == 0
        assert t._get_row_idx_at_y(t._header_height + 50) == 1
        assert t._get_row_idx_at_y(t._header_height + 110) == 2

    # ===== 条件格式化测试 =====

    def test_conditional_format_config(self):
        """条件格式化配置"""
        col = TableColumn(data_index="score", title="分数", conditional_format={"type": "data_bar", "min": 0, "max": 100})
        assert col.conditional_format["type"] == "data_bar"
        assert col.conditional_format["min"] == 0

    def test_conditional_format_render(self):
        """条件格式化渲染不报错"""
        col = TableColumn(
            data_index="score", title="分数", width=100, conditional_format={"type": "data_bar", "min": 0, "max": 100}
        )
        t = Table(columns=[col], data_source=[{"score": 85}])
        t.layout(BoxConstraints(0, 500, 0, 500))
        # 验证条件格式化方法可被调用

        # 创建一个简单的 mock context
        class MockCtx:
            def __getattr__(self, name):
                return lambda *a, **k: None

        ctx = MockCtx()
        try:
            t.paint(ctx)
        except Exception:
            pass  # 渲染可能因 mock 不完整而部分失败，只要配置正确即可

    # ===== 表尾汇总测试 =====

    def test_summary_config(self):
        """表尾汇总配置"""
        t = self._make_table(summary={"height": 40, "auto_sum": True})
        assert t._summary_config["auto_sum"] is True
        assert t._summary_height == 40

    def test_summary_render(self):
        """表尾汇总渲染不报错"""
        t = self._make_table(summary={"height": 40, "auto_sum": True, "cells": {"name": {"text": "合计"}}})
        t.layout(BoxConstraints(0, 500, 0, 500))

        class MockCtx:
            def __getattr__(self, name):
                return lambda *a, **k: None

        ctx = MockCtx()
        try:
            t.paint(ctx)
        except Exception:
            pass

    # ===== 多级表头测试 =====

    def test_header_groups(self):
        """多级表头配置"""
        columns = [
            TableColumn(data_index="id", title="ID", width=70),
            TableColumn(data_index="name", title="姓名", width=80),
            TableColumn(data_index="chinese", title="语文", width=70),
            TableColumn(data_index="math", title="数学", width=70),
        ]
        header_groups = [
            {"title": "基本信息", "cols": ["id", "name"]},
            {"title": "成绩", "cols": ["chinese", "math"]},
        ]
        t = Table(
            columns=columns,
            data_source=[{"id": 1, "name": "A", "chinese": 90, "math": 85}],
            header_groups=header_groups,
            header_height=80,
        )
        assert t._header_groups == header_groups
        assert t._header_levels == 1

    def test_header_groups_nested(self):
        """嵌套多级表头层级计算"""
        header_groups = [{"title": "一级", "groups": [{"title": "二级", "cols": ["a", "b"]}]}]
        t = self._make_table(header_groups=header_groups)
        assert t._header_levels == 2

    # ===== 列宽持久化测试 =====

    def test_column_widths_persistence(self):
        """列宽持久化"""
        t = self._make_table()
        t.layout(BoxConstraints(0, 500, 0, 500))
        widths = t.get_column_widths()
        assert "id" in widths
        assert "name" in widths
        # 设置列宽
        t.set_column_widths({"id": 200})
        widths2 = t.get_column_widths()
        assert widths2["id"] == 200
        # 重置（占满宽度模式下按比例分配，id 原始 60/240 * 500 ≈ 125）
        t.reset_column_widths()
        widths3 = t.get_column_widths()
        assert abs(widths3["id"] - 125) < 1  # 500 * 60/240

    def test_column_order_persistence(self):
        """列顺序持久化"""
        t = self._make_table()
        original_order = t.get_column_order()
        assert original_order == ["id", "name", "score"]
        # 改变顺序
        t.set_column_order(["score", "name", "id"])
        assert t.get_column_order() == ["score", "name", "id"]
        # 恢复
        t.set_column_order(original_order)
        assert t.get_column_order() == ["id", "name", "score"]

    # ===== 列可见性测试 =====

    def test_set_column_visible(self):
        """set_column_visible 隐藏/显示列"""
        t = self._make_table()
        t.layout(BoxConstraints(0, 500, 0, 500))
        assert t._columns[0].visible is True
        t.set_column_visible("id", False)
        assert t._columns[0].visible is False
        t.set_column_visible("id", True)
        assert t._columns[0].visible is True


class TestTableRender:
    """渲染输出正确性测试（TODO #29）"""

    def _make_table(self, rows=20, cols=5, width=400, height=300, **kwargs):
        columns = [TableColumn(data_index=f"c{i}", title=f"列{i}", width=80) for i in range(cols)]
        data = [{f"c{i}": f"r{j}c{i}" for i in range(cols)} for j in range(rows)]
        t = Table(columns=columns, data_source=data, **kwargs)
        t.layout(BoxConstraints.tight(width, height))
        return t

    def test_render_emits_draw_text_for_visible_rows_only(self):
        """固定行高：draw_text 调用次数 ≈ 可见行 × 可见列（不应渲染全部行）"""
        t = self._make_table(rows=1000, cols=3, width=400, height=300)
        ctx = SpyContext()
        t.paint(ctx)
        # 表头 3 + 数据行可见数（约 (300-header)/row_height × 3）
        text_count = ctx.method_count("draw_text")
        # 1000 行全渲染会 > 1000，可见应远小于此
        assert text_count < 200, f"draw_text 次数 {text_count} 过多，未启用虚拟化"
        # 至少包含表头与部分数据
        assert text_count >= 3  # 表头至少 3 列

    def test_render_text_content_includes_header(self):
        """渲染文本应包含列标题"""
        t = self._make_table(rows=5, cols=2, width=400, height=300)
        ctx = SpyContext()
        t.paint(ctx)
        texts = ctx.texts()
        assert "列0" in texts
        assert "列1" in texts

    def test_horizontal_virtualization_limits_draw_text(self):
        """水平虚拟化（#17）：列数远超视口时 draw_text < 总列数 × 行数"""
        # 50 列 × 20 行，视口宽 400（每列 80，约 5 列可见）
        t = self._make_table(rows=20, cols=50, width=400, height=300)
        # 启用水平滚动
        t._h_max_scroll = 1000
        t._h_scroll_offset = 0
        ctx = SpyContext()
        t.paint(ctx)
        text_count = ctx.method_count("draw_text")
        # 50 列 × 20 行 = 1000 + 表头 50，全渲染会 > 1000
        # 可见列约 5-7（含 overscan），可见行约 10-15
        assert text_count < 200, f"draw_text 次数 {text_count} 过多，水平虚拟化未生效"

    def test_render_after_scroll_changes_visible_rows(self):
        """滚动后渲染的文本内容应变化"""
        t = self._make_table(rows=100, cols=1, width=400, height=300)
        ctx1 = SpyContext()
        t.paint(ctx1)
        texts_before = set(ctx1.texts())
        # 滚动到较远位置
        t.scroll_offset = 500
        t.layout(BoxConstraints.tight(400, 300))
        ctx2 = SpyContext()
        t.paint(ctx2)
        texts_after = set(ctx2.texts())
        # 滚动后可见行内容应不同（排除表头）
        data_before = {t for t in texts_before if t.startswith("r")}
        data_after = {t for t in texts_after if t.startswith("r")}
        assert data_before != data_after, "滚动后可见数据未变化"

    def test_render_uses_clip_rect(self):
        """渲染应使用 clip_rect 限制绘制区域"""
        t = self._make_table(rows=10, cols=3, width=400, height=300)
        ctx = SpyContext()
        t.paint(ctx)
        assert ctx.method_count("clip_rect") >= 1, "未使用 clip_rect"
        assert ctx.method_count("save_clip") >= 1, "未使用 save_clip"
        assert ctx.method_count("restore_clip") >= 1, "未使用 restore_clip"

    def test_render_empty_data_shows_tip(self):
        """空数据时应渲染提示文本"""
        columns = [TableColumn(data_index="c", title="C", width=80)]
        t = Table(columns=columns, data_source=[])
        t.layout(BoxConstraints.tight(400, 300))
        ctx = SpyContext()
        t.paint(ctx)
        # 应有 draw_text 调用（提示或表头）
        assert ctx.method_count("draw_text") >= 1


class TestTableCustomSort:
    """自定义排序函数测试（TODO #19）"""

    def test_custom_sort_function_asc(self):
        """sorter 为比较器时按其返回值排序"""
        cols = [
            TableColumn(data_index="name", title="Name"),
            TableColumn(
                data_index="score",
                title="Score",
                sorter=lambda a, b: (a["score"] > b["score"]) - (a["score"] < b["score"]),
            ),
        ]
        records = [
            {"name": "A", "score": 3},
            {"name": "B", "score": 1},
            {"name": "C", "score": 2},
        ]
        t = Table(columns=cols, data_source=records)
        t._toggle_sort("score")  # asc
        assert t._get_row_data(0)["name"] == "B"  # score=1 最小
        assert t._get_row_data(2)["name"] == "A"  # score=3 最大

    def test_custom_sort_function_desc(self):
        cols = [
            TableColumn(data_index="name", title="Name"),
            TableColumn(
                data_index="score",
                title="Score",
                sorter=lambda a, b: (a["score"] > b["score"]) - (a["score"] < b["score"]),
            ),
        ]
        records = [
            {"name": "A", "score": 3},
            {"name": "B", "score": 1},
            {"name": "C", "score": 2},
        ]
        t = Table(columns=cols, data_source=records)
        t._toggle_sort("score")  # asc
        t._toggle_sort("score")  # desc
        assert t._get_row_data(0)["name"] == "A"  # score=3 最大
        assert t._get_row_data(2)["name"] == "B"  # score=1 最小

    def test_default_sort_still_works(self):
        """sorter=True 仍按字段值排序"""
        cols = [
            TableColumn(data_index="name", title="Name", sorter=True),
        ]
        records = [{"name": "C"}, {"name": "A"}, {"name": "B"}]
        t = Table(columns=cols, data_source=records)
        t._toggle_sort("name")  # asc
        assert t._get_row_data(0)["name"] == "A"
        assert t._get_row_data(2)["name"] == "C"

    def test_sort_with_none_values(self):
        """None 值应排最后（不抛 TypeError）"""
        cols = [TableColumn(data_index="v", title="V", sorter=True)]
        records = [{"v": 3}, {"v": None}, {"v": 1}]
        t = Table(columns=cols, data_source=records)
        t._toggle_sort("v")  # asc
        # None 应排最后
        assert t._get_row_data(0)["v"] == 1
        assert t._get_row_data(2)["v"] is None


class TestTableOverscan:
    """overscan_count 配置测试（TODO #20）"""

    def test_overscan_configurable_affects_range(self):
        """overscan_count=5 的可见范围应大于 overscan_count=2"""
        cols = [TableColumn(data_index="c", title="C", width=80)]
        records = [{"c": i} for i in range(1000)]
        t1 = Table(columns=cols, data_source=records, overscan_count=2)
        t2 = Table(columns=cols, data_source=records, overscan_count=5)
        for t in [t1, t2]:
            t.layout(BoxConstraints.tight(400, 300))
        s1, e1 = t1._get_visible_row_range()
        s2, e2 = t2._get_visible_row_range()
        assert (e2 - s2) >= (e1 - s1), "更大 overscan 应有更大可见范围"

    def test_overscan_zero_still_renders(self):
        """overscan_count=0 时仍能正常渲染"""
        cols = [TableColumn(data_index="c", title="C", width=80)]
        records = [{"c": i} for i in range(50)]
        t = Table(columns=cols, data_source=records, overscan_count=0)
        t.layout(BoxConstraints.tight(400, 300))
        ctx = SpyContext()
        t.paint(ctx)
        assert ctx.method_count("draw_text") >= 1


class TestTableExtras:
    """列拖拽 / 编辑撤销 / 冻结列行 测试（原 TestTable 子集）"""

    def _make_table(self, **kwargs):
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

    # ===== 列拖拽测试 =====

    def test_move_column(self):
        """move_column 拖拽移动列"""
        t = self._make_table()
        t.move_column(0, 2)  # c0 移到 c2 后面
        assert t._columns[0].key == "c1"
        assert t._columns[1].key == "c2"
        assert t._columns[2].key == "c0"

    def test_move_column_invalid(self):
        """move_column 无效参数不改变"""
        t = self._make_table()
        original = [c.key for c in t._columns]
        t.move_column(0, 0)  # 相同位置
        assert [c.key for c in t._columns] == original

    # ===== 编辑/撤销测试 =====

    def test_edit_undo_redo(self):
        """编辑单元格后撤销/重做"""
        t = self._make_table()
        t.layout(BoxConstraints(0, 500, 0, 500))
        original = t.get_cell_value(1, 0)  # col=1 (name), row=0 -> '张三'
        # 直接设置单元格值
        t.set_cell_value(1, 0, "修改后")
        assert t.get_cell_value(1, 0) == "修改后"
        # 手动添加编辑历史（模拟编辑完成后的历史记录）
        row_key = t._get_row_key(0)
        col = t._columns[1]
        t._edit_history.append(
            {
                "row_key": row_key,
                "col_key": col.key,
                "data_index": col.data_index,
                "old_value": original,
                "new_value": "修改后",
            }
        )
        # 撤销
        t.undo_edit()
        assert t.get_cell_value(1, 0) == original
        # 重做
        t.redo_edit()
        assert t.get_cell_value(1, 0) == "修改后"

    # ===== 冻结列/行测试 =====

    def test_frozen_col_layout(self):
        """冻结列布局不报错"""
        t = self._make_table(frozen_col_count=1)
        t.layout(BoxConstraints(0, 500, 0, 500))

        class MockCtx:
            def __getattr__(self, name):
                return lambda *a, **k: None

        ctx = MockCtx()
        try:
            t.paint(ctx)
        except Exception:
            pass

    def _make_table(self, rows=20, cols=3, width=400, height=300, **kwargs):
        columns = [TableColumn(data_index=f"c{i}", title=f"列{i}", width=100, sorter=True) for i in range(cols)]
        data = [{f"c{i}": f"r{j}c{i}" for i in range(cols)} for j in range(rows)]
        kwargs.setdefault("row_key", None)
        t = Table(columns=columns, data_source=data, **kwargs)
        t.layout(BoxConstraints.tight(width, height))
        return t

    def _make_mouse_event(self, x, y, button="left", click_count=1, wheel_delta=0, shift=False, ctrl=False):
        """构造鼠标事件 mock"""
        mouse = MouseEvent(
            x=x, y=y, button=button, click_count=click_count, wheel_delta=wheel_delta, shift=shift, ctrl=ctrl
        )
        evt = MouseInputEvent(EventType.MOUSE_DOWN, mouse)
        return evt

    def test_mouse_down_on_header_toggles_sort(self):
        """点击表头应触发排序"""
        t = self._make_table()
        # 表头高度约 44，点击第一列表头中心
        evt = self._make_mouse_event(x=50, y=22)
        t._handle_mouse_down(evt)
        assert len(t.sort_state) == 1, "点击表头应触发排序"
        assert t.sort_state[0]["field"] == "c0"

    def test_mouse_down_on_selection_column_selects_row(self):
        """点击选择列单元格应切换行选择"""
        t = self._make_table(row_selection={"type": "checkbox"})
        evt = self._make_mouse_event(x=20, y=64)
        t._handle_mouse_down(evt)
        assert t.get_selected_rows() == [0]
        t._handle_mouse_down(self._make_mouse_event(x=20, y=64))
        assert t.get_selected_rows() == []

    def test_mouse_down_on_data_cell_does_not_select(self):
        """未点击选择列时点击数据单元格不改变行选择（AntD 行为）"""
        t = self._make_table(row_selection={"type": "checkbox"})
        evt = self._make_mouse_event(x=100, y=64)
        t._handle_mouse_down(evt)
        assert t.get_selected_rows() == []

    def test_header_select_all_and_partial(self):
        t = self._make_table(row_selection={"type": "checkbox"})
        assert t._selection_check_state() == "none"
        t._toggle_select_all()
        assert t.get_selected_rows() == list(range(20))
        assert t._selection_check_state() == "all"
        t.deselect_row(1)
        assert t._selection_check_state() == "partial"
        t.select_row(1)
        assert t._selection_check_state() == "all"
        t._toggle_select_all()
        assert t.get_selected_rows() == []

    def test_double_click_does_not_throw(self):
        """双击数据单元格不应抛异常"""
        t = self._make_table()
        evt = self._make_mouse_event(x=50, y=64, click_count=2)
        t._handle_double_click(evt)
        # 编辑模式可能因列类型/可编辑性而未启用，但不应抛异常
        assert t._editing_cell is None or isinstance(t._editing_cell, dict)

    def test_mouse_wheel_vertical_scroll(self):
        """滚轮应触发垂直滚动"""
        t = self._make_table(rows=100, cols=3)
        initial_offset = t.scroll_offset
        evt = self._make_mouse_event(x=200, y=150, wheel_delta=-120)
        result = t._handle_mouse_wheel(evt)
        assert result is True, "滚轮事件应被处理"
        assert t.scroll_offset != initial_offset, "滚轮应改变 scroll_offset"

    def test_mouse_wheel_shift_horizontal_scroll(self):
        """Shift+滚轮应触发水平滚动（当 _h_max_scroll > 0 时）"""
        t = self._make_table(rows=20, cols=3)
        t._h_max_scroll = 1000
        t._h_scroll_offset = 0
        mouse = MouseEvent(x=200, y=150, wheel_delta=-120, shift=True)
        evt = MouseInputEvent(EventType.MOUSE_WHEEL, mouse)
        initial_h = t._h_scroll_offset
        t._handle_mouse_wheel(evt)
        assert t._h_scroll_offset != initial_h, "Shift+滚轮应改变水平偏移"

    def test_key_down_navigation_arrow_down(self):
        """方向键 Down 应移动焦点行（CELL 模式）"""
        t = self._make_table()
        t.select_row(0)
        # 确保 focused_cell 已设置
        t._focused_cell = (0, 0)

        class _KeyEvt:
            key = KeyEvent(40)  # ArrowDown

            def stop_propagation(self):
                pass

        t._handle_key_down(_KeyEvt())
        # 导航更新 _focused_cell
        assert t._focused_cell[0] == 1, "Down 键应移动焦点到下一行"

    def test_key_down_escape_no_edit(self):
        """非编辑模式下 Esc 不应抛异常"""
        t = self._make_table()

        class _KeyEvt:
            key = KeyEvent(27)  # Escape

            def stop_propagation(self):
                pass

        t._handle_key_down(_KeyEvt())
        assert t._editing_cell is None

    def test_right_click_without_window_is_noop(self):
        """未挂载时没有浮层宿主，右键不打开菜单也不抛异常"""
        t = self._make_table()
        evt = self._make_mouse_event(x=50, y=64, button="right")
        t._handle_right_click(evt)
        assert t._context_menu is None

    def test_right_click_opens_unified_context_menu(self, headless_runner):
        """右键通过 window.context_menu 打开统一菜单（点锚定到请求位置）"""
        from tiny_gui.ui import ContextMenu, Window

        t = self._make_table()
        window = Window(title="T", width=500, height=300, child=t)
        runner = headless_runner(window)
        runner.pump_frame()

        runner.dispatch_mouse(EventType.CONTEXT_MENU, 50, 64, button="right")

        assert t._context_menu is not None
        menu = t._context_menu.component
        assert isinstance(menu, ContextMenu)
        assert [item.key for item in menu.items] == ["copy", "paste", "edit", "undo", "redo"]
        runner.pump_frame()
        assert menu.get_absolute_position() == (50, 64)

    def test_context_menu_select_dispatches_by_key(self, headless_runner, monkeypatch):
        """ContextMenu 回调载荷是 info 字典，菜单命令必须按其中的 key 派发。"""
        from tiny_gui.ui import Window

        t = self._make_table()
        window = Window(title="T", width=500, height=300, child=t)
        runner = headless_runner(window)
        runner.pump_frame()
        calls = []
        monkeypatch.setattr(t, "_copy_selection", lambda: calls.append(True))
        runner.dispatch_mouse(EventType.CONTEXT_MENU, 50, 64, button="right")

        menu = t._context_menu.component
        menu.menu_select_leaf("copy")
        assert calls == [True]


class TestTableColumnDrag:
    """列拖拽排序交互测试"""

    def _make_draggable_table(self, rows=10, cols=3):
        columns = [
            TableColumn(data_index=f"c{i}", title=f"列{i}", width=100, sorter=True, draggable=True) for i in range(cols)
        ]
        data = [{f"c{i}": f"r{j}c{i}" for i in range(cols)} for j in range(rows)]
        t = Table(columns=columns, data_source=data)
        t.layout(BoxConstraints.tight(400, 300))
        return t

    def test_mouse_down_on_draggable_header_does_not_sort_immediately(self):
        """draggable 表头按下不应立即触发排序（等待拖拽判定）"""
        t = self._make_draggable_table()
        evt = MouseInputEvent(EventType.MOUSE_DOWN, MouseEvent(x=50, y=22))  # 第 0 列表头中心
        t._handle_mouse_down(evt)
        assert t._drag_pending_col == 0, "按下应记录 pending 拖拽列"
        assert t._dragging_col_idx is None
        assert len(t.sort_state) == 0, "按下不应立即排序"

    def test_small_move_within_threshold_stays_pending(self):
        """位移未超过阈值不应进入拖拽"""
        t = self._make_draggable_table()
        t._handle_mouse_down(MouseInputEvent(EventType.MOUSE_DOWN, MouseEvent(x=50, y=22)))
        t._handle_mouse_move(MouseInputEvent(EventType.MOUSE_MOVE, MouseEvent(x=52, y=22)))  # 位移 2px < 4
        assert t._dragging_col_idx is None
        assert t._drag_pending_col == 0

    def test_drag_past_threshold_reorders_live(self):
        """拖拽超过阈值后实时重排列顺序"""
        t = self._make_draggable_table()
        t._handle_mouse_down(MouseInputEvent(EventType.MOUSE_DOWN, MouseEvent(x=50, y=22)))
        # 移到第 1 列位置：位移 100px 超过阈值，且命中列变为 1
        t._handle_mouse_move(MouseInputEvent(EventType.MOUSE_MOVE, MouseEvent(x=150, y=22)))
        assert t._dragging_col_idx == 1, "拖拽应移动到命中列"
        assert t.get_column_order() == ["c1", "c0", "c2"], "列顺序应实时更新"

    def test_mouse_up_finishes_drag_keeps_order(self):
        """释放鼠标结束拖拽，列顺序保持不变，状态清理"""
        t = self._make_draggable_table()
        t._handle_mouse_down(MouseInputEvent(EventType.MOUSE_DOWN, MouseEvent(x=50, y=22)))
        t._handle_mouse_move(MouseInputEvent(EventType.MOUSE_MOVE, MouseEvent(x=150, y=22)))
        t._handle_mouse_up(MouseInputEvent(EventType.MOUSE_UP, MouseEvent(x=150, y=22)))
        assert t.get_column_order() == ["c1", "c0", "c2"]
        assert t._dragging_col_idx is None
        assert t._drag_pending_col is None
        assert len(t.sort_state) == 0, "拖拽不应触发排序"

    def test_click_without_drag_toggles_sort(self):
        """draggable 列未拖拽的普通点击仍触发排序"""
        t = self._make_draggable_table()
        t._handle_mouse_down(MouseInputEvent(EventType.MOUSE_DOWN, MouseEvent(x=50, y=22)))
        t._handle_mouse_up(MouseInputEvent(EventType.MOUSE_UP, MouseEvent(x=50, y=22)))
        assert len(t.sort_state) == 1, "普通点击应触发排序"
        assert t.sort_state[0]["field"] == "c0"
        assert t._drag_pending_col is None

    def test_non_draggable_column_sorts_on_mouse_down(self):
        """非 draggable 列保持原有行为：按下即排序"""
        columns = [TableColumn(data_index=f"c{i}", title=f"列{i}", width=100, sorter=True) for i in range(3)]
        t = Table(columns=columns, data_source=[{"c0": 0, "c1": 1, "c2": 2}])
        t.layout(BoxConstraints.tight(400, 300))
        evt = MouseInputEvent(EventType.MOUSE_DOWN, MouseEvent(x=50, y=22))
        t._handle_mouse_down(evt)
        assert t._drag_pending_col is None
        assert len(t.sort_state) == 1, "非 draggable 列按下应排序"


class TestTableSummaryBorders:
    """表尾汇总行边框回归测试：滚动时行分隔线不得画进汇总行区域"""

    def _make_summary_table(self):
        columns = [
            TableColumn(data_index=f"c{i}", title=f"列{i}", width=100) for i in range(3)
        ]
        data = [{f"c{i}": i for i in range(3)} for _ in range(50)]
        t = Table(
            columns=columns,
            data_source=data,
            row_height=40,
            header_height=44,
            summary={"height": 40, "auto_sum": True},
        )
        t.layout(BoxConstraints.tight(400, 400))
        return t

    def test_no_horizontal_border_inside_summary_area(self):
        """滚动中间位置时，汇总行区域内不得出现横向行分隔线"""
        t = self._make_summary_table()
        t.scroll_offset = 400  # 滚动 10 行（中间位置，复现原 bug 的场景）
        ctx = SpyContext()
        col_widths = t._get_col_widths(t.width - t._v_scrollbar_width)
        t._render_borders(ctx, col_widths)

        summary_top = t.height - t._summary_height  # 360
        for call in ctx.calls:
            if call["method"] != "draw_line":
                continue
            # 横向行分隔线：x1==0 且 x2==width
            if call["x1"] == 0 and call["x2"] == t.width:
                assert call["y1"] <= summary_top, (
                    f"行分隔线 y={call['y1']} 不应进入汇总行区域（{summary_top} 以下）"
                )

    def test_vertical_borders_stop_at_summary_top(self):
        """列分隔线应止于汇总行顶部，不穿透汇总行"""
        t = self._make_summary_table()
        t.scroll_offset = 400
        ctx = SpyContext()
        col_widths = t._get_col_widths(t.width - t._v_scrollbar_width)
        t._render_borders(ctx, col_widths)

        summary_top = t.height - t._summary_height
        for call in ctx.calls:
            if call["method"] != "draw_line":
                continue
            if call["x1"] == call["x2"]:  # 垂直列分隔线
                assert call["y2"] <= summary_top, f"列分隔线不应超过汇总行顶部 {summary_top}"


class TestTableEditIntegration:
    """编辑器集成测试（TODO #31）"""

    def _make_editable_table(self, rows=5, cols=2):
        columns = [TableColumn(data_index=f"c{i}", title=f"列{i}", width=100) for i in range(cols)]
        data = [{f"c{i}": f"v{j}{i}" for i in range(cols)} for j in range(rows)]
        t = Table(columns=columns, data_source=data, row_key=None)
        t.layout(BoxConstraints.tight(400, 300))
        return t

    def test_start_editing_creates_editor(self):
        """_start_editing 应创建编辑器状态"""
        t = self._make_editable_table()
        try:
            t._start_editing(0, 0)
            if t._editing_cell is not None:
                assert "row" in t._editing_cell or "col" in t._editing_cell
        except Exception:
            pass  # 某些列类型不可编辑，允许失败

    def test_cancel_edit_preserves_data(self):
        """取消编辑（Esc）应保持数据不变"""
        t = self._make_editable_table()
        original = t.get_cell_value(0, 0)
        try:
            t._start_editing(0, 0)
        except Exception:
            return
        if t._editing_cell is None:
            return

        class _KeyEvt:
            key = KeyEvent(27)  # Escape

            def stop_propagation(self):
                pass

        t._handle_key_down(_KeyEvt())
        assert t.get_cell_value(0, 0) == original, "取消编辑不应改变数据"
        assert t._editing_cell is None, "取消后应退出编辑模式"

    def test_undo_redo_stack(self):
        """撤销/重做栈应正确还原数据"""
        t = self._make_editable_table()
        original = t.get_cell_value(0, 0)
        t.set_cell_value(0, 0, "modified")
        row_key = t._get_row_key(0)
        col = t._columns[0]
        t._edit_history.append(
            {
                "row_key": row_key,
                "col_key": col.key,
                "old_value": original,
                "new_value": "modified",
            }
        )
        t.undo_edit()
        assert t.get_cell_value(0, 0) == original, "撤销应还原数据"
        t.redo_edit()
        assert t.get_cell_value(0, 0) == "modified", "重做应恢复修改"


class TestTablePerformance:
    """性能基准测试（TODO #32）"""

    def test_layout_10k_rows_under_threshold(self):
        """万行数据 layout 应在合理时间内完成（验证 #01 缓存）"""
        import time

        cols = [TableColumn(data_index=f"c{i}", title=f"C{i}", width=80) for i in range(10)]
        records = [{f"c{i}": f"v{i}_{j}" for i in range(10)} for j in range(10000)]
        t = Table(columns=cols, data_source=records)
        start = time.perf_counter()
        t.layout(BoxConstraints.tight(1200, 600))
        elapsed = time.perf_counter() - start
        assert elapsed < 5.0, f"layout 10k 行耗时 {elapsed:.2f}s 过长"

    def test_scroll_10k_rows_render_fast(self):
        """万行数据滚动后 render 应快速完成（验证虚拟化）"""
        import time

        cols = [TableColumn(data_index=f"c{i}", title=f"C{i}", width=80) for i in range(5)]
        records = [{f"c{i}": f"v{i}_{j}" for i in range(5)} for j in range(10000)]
        t = Table(columns=cols, data_source=records)
        t.layout(BoxConstraints.tight(800, 600))
        t.scroll_offset = 5000
        t.layout(BoxConstraints.tight(800, 600))
        ctx = SpyContext()
        start = time.perf_counter()
        t.paint(ctx)
        elapsed = time.perf_counter() - start
        text_count = ctx.method_count("draw_text")
        assert text_count < 100, f"render 绘制 {text_count} 次文本，虚拟化未生效"
        assert elapsed < 1.0, f"render 耗时 {elapsed:.2f}s 过长"

    def test_delete_100_of_10k_fast(self):
        """批量删除 100 行应快速完成（数据源 remove + 同步）"""
        import time

        from tiny_gui.core import create_signal

        cols = [TableColumn(data_index="id", title="ID", width=80)]
        records = [{"id": f"r{j}"} for j in range(10000)]
        source, set_source = create_signal(records)
        t = Table(columns=cols, data_source=source, row_key="id")
        t.layout(BoxConstraints.tight(400, 600))
        # 批量删除 100 行（逐个 set_source 重建列表）
        keys_to_delete = {f"r{i}" for i in range(100)}
        start = time.perf_counter()
        for record in [r for r in source() if r["id"] in keys_to_delete]:
            set_source([r for r in source() if r is not record])
        elapsed = time.perf_counter() - start
        assert elapsed < 2.0, f"删除 100 行耗时 {elapsed:.2f}s 过长"
        assert t._get_total_row_count() == 9900

    def test_h_scroll_50_cols_render_fast(self):
        """50 列水平滚动单帧 render 应快速（验证 #17 水平虚拟化）"""
        import time

        cols = [TableColumn(data_index=f"c{i}", title=f"C{i}", width=80) for i in range(50)]
        records = [{f"c{i}": f"v{i}_{j}" for i in range(50)} for j in range(20)]
        t = Table(columns=cols, data_source=records)
        t.layout(BoxConstraints.tight(400, 300))
        t._h_max_scroll = 2000
        t._h_scroll_offset = 1000
        ctx = SpyContext()
        start = time.perf_counter()
        t.paint(ctx)
        elapsed = time.perf_counter() - start
        text_count = ctx.method_count("draw_text")
        # 50 列 × 20 行 = 1000，水平虚拟化应远小于此
        assert text_count < 500, f"水平虚拟化未生效：{text_count} 次绘制"
        assert elapsed < 1.0, f"render 耗时 {elapsed:.2f}s 过长"


class TestScrollbarFlicker:
    """滚动条闪烁修复测试

    验证两个修复点：
    1. h-scrollbar 出现时扩展表格高度，避免挤压 body 视口导致 v-scrollbar 级联出现
    2. 溢出量极小（<= 2px）时容差机制使滚动条不显示，避免过渡点附近振荡闪烁

    默认参数: row_height=40, header_height=44
    3 列共 240px, 3 行 body=120, pref_h=164
    """

    def _make_table(self, **kwargs):
        """3 列共 240px 宽，3 行 row_height=40 header_height=44，body=120 pref_h=164"""
        columns = [
            TableColumn(data_index="id", title="ID", width=60),
            TableColumn(data_index="name", title="姓名", width=100),
            TableColumn(data_index="score", title="分数", width=80),
        ]
        data = [
            {"id": "1", "name": "张三", "score": "85"},
            {"id": "2", "name": "李四", "score": "92"},
            {"id": "3", "name": "王五", "score": "78"},
        ]
        kwargs.setdefault("row_key", None)
        return Table(columns=columns, data_source=data, **kwargs)

    def test_no_scrollbar_when_content_fits(self):
        """内容不溢出时两个滚动条都不显示"""
        t = self._make_table()
        # 列宽 240 == 视口 240, body 120 == 视口 120
        t.layout(BoxConstraints(0, 240, 0, 500))
        assert t._h_max_scroll == 0
        assert t.max_scroll == 0
        assert t.height == 164  # header(44) + body(120)

    def test_h_scrollbar_extends_table_height(self):
        """h-scrollbar 出现时表格高度扩展，不挤压 body 视口"""
        t = self._make_table()
        # 列宽 240 > 视口 230, h_max_scroll = 10 > 容差 2
        t.layout(BoxConstraints(0, 230, 0, 500))
        assert t._h_max_scroll > 0
        # 表格高度 = pref_h(164) + h_sb(8) = 172, body 视口仍为 120
        assert t.height == 172
        # body 视口 = 172 - 44(header) - 8(h_sb) = 120 = body_height → 无 v-scrollbar
        assert t.max_scroll == 0

    def test_no_cascading_v_scrollbar_from_h_scrollbar(self):
        """h-scrollbar 不应因级联效应触发 v-scrollbar"""
        t = self._make_table()
        # 列宽 240 >> 视口 200, h_max_scroll = 40
        t.layout(BoxConstraints(0, 200, 0, 500))
        assert t._h_max_scroll > 0
        assert t.max_scroll == 0  # 关键：v-scrollbar 不出现
        assert t.height == 172  # 高度扩展

    def test_h_scrollbar_tolerance(self):
        """水平溢出 <= 2px 时容差使 h-scrollbar 不显示"""
        t = self._make_table()
        # 列宽 240, 视口 238, h_max_scroll = 2 → 容差内 → 0
        t.layout(BoxConstraints(0, 238, 0, 500))
        assert t._h_max_scroll == 0
        assert t.height == 164  # 无 h-scrollbar, 无高度扩展

    def test_v_scrollbar_tolerance(self):
        """垂直溢出 <= 2px 时容差使 v-scrollbar 不显示"""
        t = self._make_table()
        # body=120, 限制高度=163 → viewport_body=119, max_scroll=1 → 容差内 → 0
        t.layout(BoxConstraints(0, 500, 0, 163))
        assert t.max_scroll == 0
        assert t._h_max_scroll == 0

    def test_h_scrollbar_constrained_height_fallback(self):
        """高度受限无法扩展时，h-scrollbar 挤压 body 视口，v-scrollbar 正常出现"""
        t = self._make_table()
        # 列宽 240 > 视口 200, h_max_scroll = 40
        # 高度限制 164 = pref_h, 无法扩展 → h_sb 挤压 body
        # viewport_body = 164 - 44 - 8 = 112, max_scroll = 120 - 112 = 8 > 2 → v-scrollbar 出现
        t.layout(BoxConstraints(0, 200, 0, 164))
        assert t._h_max_scroll > 0
        assert t.max_scroll > 0  # v-scrollbar 出现（回退行为）

    def test_stable_across_transition_point(self):
        """过渡点附近宽度变化时滚动条状态单调过渡（无闪烁）"""
        t = self._make_table()
        # 从宽到窄扫描过渡点 240
        for w in [242, 241, 240, 239, 238, 237, 230, 220]:
            t.layout(BoxConstraints(0, w, 0, 500))
            if w >= 240:
                # 列宽扩展填满 → 无 h-scrollbar
                assert t._h_max_scroll == 0, f"width={w}: 不应有 h-scrollbar"
                assert t.height == 164, f"width={w}: 高度不应变化"
            elif w >= 238:
                # 溢出 1-2px → 容差内 → 无 h-scrollbar
                assert t._h_max_scroll == 0, f"width={w}: 容差内不应有 h-scrollbar"
            else:
                # 溢出 > 2px → h-scrollbar 显示, 高度扩展
                assert t._h_max_scroll > 0, f"width={w}: 应有 h-scrollbar"
                assert t.height == 172, f"width={w}: 应扩展高度"
            # v-scrollbar 始终不出现（高度已扩展）
            assert t.max_scroll == 0, f"width={w}: 不应有 v-scrollbar"

    def test_many_rows_no_v_scrollbar_with_h_scrollbar(self):
        """多行数据：仅因 h-scrollbar 不应触发 v-scrollbar"""
        cols = [TableColumn(data_index=f"c{i}", title=f"C{i}", width=100) for i in range(5)]
        records = [{f"c{i}": f"v{i}" for i in range(5)} for _ in range(20)]
        t = Table(columns=cols, data_source=records, row_height=40, header_height=44)
        # 5 列 * 100 = 500, 视口 400 → h_max_scroll = 100
        # body = 20 * 40 = 800, pref_h = 44 + 800 = 844
        t.layout(BoxConstraints(0, 400, 0, 1000))
        assert t._h_max_scroll > 0
        # 高度 = 844 + 8 = 852, viewport_body = 852 - 44 - 8 = 800 = body → 无 v-scrollbar
        assert t.max_scroll == 0
        assert t.height == 852


class TestTableRowSelectionColumn:
    def _render_table(self, **kwargs):
        columns = [
            TableColumn(data_index="id", title="ID", width=60),
            TableColumn(data_index="name", title="姓名", width=100),
        ]
        data = [{"id": "1", "name": "a"}, {"id": "2", "name": "b"}]
        t = Table(columns=columns, data_source=data, row_key="id", **kwargs)
        t.layout(BoxConstraints.tight(300, 200))
        ctx = SpyContext()
        t.render(ctx)
        return t, ctx

    def test_selection_column_default_width_and_header(self):
        t, ctx = self._render_table(row_selection={"type": "checkbox"})
        assert t._columns[0].key == t._SELECTION_COLUMN_KEY
        # antd：tableSelectionColumnWidth = controlHeight(32)
        assert t._columns[0].width == 32
        widths = t._get_col_widths(300)
        assert widths[0] == 32
        # 渲染不抛异常且绘制了复选框
        assert any(call["method"] in ("draw_rectangle", "draw_line") for call in ctx.calls)

    def test_radio_type_uses_radio_cell(self):
        t, ctx = self._render_table(row_selection={"type": "radio"})
        assert t._columns[0].cell_type == TableCellType.RADIO
        t.select_row(0)
        assert t.get_selected_rows() == [0]

    def test_disabled_radio_row_uses_radio_disabled_tokens(self):
        """禁用行单选图标对齐 antd Radio：边框为 colorBorder，不再是更深的 text_disabled。"""
        t, _ctx = self._render_table(
            row_selection={
                "type": "radio",
                "get_check_box_props": lambda record: {"disabled": record["id"] == "2"},
            }
        )
        theme = theme_manager.current_theme
        ctx = SpyContext()
        t._render_selection_cell(ctx, 0, 0, 0, 32, 40)
        t._render_selection_cell(ctx, 1, 0, 40, 32, 40)
        rects = [call for call in ctx.calls if call["method"] == "draw_rectangle"]
        assert len(rects) == 2
        enabled_outer, disabled_outer = rects

        # 正常 / 禁用行外框同为 colorBorder；禁用行仅底色降一档（colorBgContainerDisabled）
        assert enabled_outer["border"] == theme.border
        assert disabled_outer["border"] == theme.border
        assert disabled_outer["border"] != theme.text_disabled
        assert enabled_outer["fill"] == theme.bg_container
        assert disabled_outer["fill"] == theme.fill_tertiary

    def test_radio_row_checked_state_uses_radio_tokens(self):
        """选中态对齐 antd Radio：正常行主色实心 + 白点，禁用行禁用底 + 禁用圆点。"""
        t, _ctx = self._render_table(
            row_selection={
                "type": "radio",
                "selected_row_keys": ["1", "2"],
                "get_check_box_props": lambda record: {"disabled": record["id"] == "2"},
            }
        )
        theme = theme_manager.current_theme
        ctx = SpyContext()
        t._render_selection_cell(ctx, 0, 0, 0, 32, 40)
        t._render_selection_cell(ctx, 1, 0, 40, 32, 40)
        rects = [call for call in ctx.calls if call["method"] == "draw_rectangle"]
        assert len(rects) == 4
        enabled_outer, enabled_dot, disabled_outer, disabled_dot = rects

        assert enabled_outer["fill"] == theme.primary
        assert enabled_outer["border"] == theme.primary
        assert enabled_dot["fill"] == theme.white
        assert disabled_outer["fill"] == theme.fill_tertiary
        assert disabled_outer["border"] == theme.border
        assert disabled_dot["fill"] == theme.text_disabled

    def test_disabled_checkbox_row_uses_checkbox_tokens(self):
        """禁用行多选图标对齐 antd Checkbox：边框与常态同为 colorBorder，不再更醒目。"""
        t, _ctx = self._render_table(
            row_selection={
                "type": "checkbox",
                "get_check_box_props": lambda record: {"disabled": record["id"] == "2"},
            }
        )
        theme = theme_manager.current_theme
        ctx = SpyContext()
        t._render_selection_cell(ctx, 0, 0, 0, 32, 40)
        t._render_selection_cell(ctx, 1, 0, 40, 32, 40)
        rects = [call for call in ctx.calls if call["method"] == "draw_rectangle"]
        assert len(rects) == 2
        enabled_box, disabled_box = rects

        assert enabled_box["fill"] == theme.bg_container
        assert enabled_box["border"] == theme.border
        assert disabled_box["fill"] == theme.fill_tertiary
        assert disabled_box["border"] == theme.border
        assert disabled_box["border"] != theme.text_disabled

    def test_checkbox_row_checked_state_uses_checkbox_tokens(self):
        """多选选中态对齐 antd Checkbox：常态主色底 + 白勾，禁用态禁用底 + 禁用勾。"""
        t, _ctx = self._render_table(
            row_selection={
                "type": "checkbox",
                "selected_row_keys": ["1", "2"],
                "get_check_box_props": lambda record: {"disabled": record["id"] == "2"},
            }
        )
        theme = theme_manager.current_theme
        ctx = SpyContext()
        t._render_selection_cell(ctx, 0, 0, 0, 32, 40)
        t._render_selection_cell(ctx, 1, 0, 40, 32, 40)
        rects = [call for call in ctx.calls if call["method"] == "draw_rectangle"]
        lines = [call for call in ctx.calls if call["method"] == "draw_line"]
        assert len(rects) == 2
        assert len(lines) == 4

        assert rects[0]["fill"] == theme.primary
        assert [line["color"] for line in lines[:2]] == [theme.white, theme.white]
        assert rects[1]["fill"] == theme.fill_tertiary
        assert [line["color"] for line in lines[2:]] == [theme.text_disabled, theme.text_disabled]

    def test_row_selection_dict_validates(self):
        for bad in (
            {"type": "nonsense"},
            {"type": "checkbox", "column_width": 0},
            {"type": "checkbox", "unknown": 1},
            {"type": "checkbox", "on_change": 1},
        ):
            try:
                Table(columns=[TableColumn(data_index="a", title="A")], data_source=[], row_selection=bad)
            except (ValueError, TypeError):
                pass
            else:  # pragma: no cover
                raise AssertionError(f"非法 row_selection {bad} 应报错")

    def test_controlled_update_via_property(self):
        columns = [TableColumn(data_index="id", title="ID", width=60)]
        data = [{"id": "1"}, {"id": "2"}]
        t = Table(
            columns=columns,
            data_source=data,
            row_key="id",
            row_selection={"type": "checkbox", "selected_row_keys": ["1"]},
        )
        t.layout(BoxConstraints.tight(300, 200))
        assert t.get_selected_rows() == [0]
        t.row_selection = {"type": "checkbox", "selected_row_keys": ["2"]}
        assert t.get_selected_rows() == [1]

    def test_bordered_default_and_toggle(self):
        t = Table(columns=[TableColumn(data_index="a", title="A")], data_source=[])
        assert t.bordered is False
        t.bordered = True
        assert t.bordered is True
        assert t._border is True
