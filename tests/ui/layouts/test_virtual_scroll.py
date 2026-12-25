"""
测试虚拟滚动功能：Table
"""

from lyncui.ui import (
    BoxConstraints,
    Component,
    ScrollbarMode,
    ScrollPhysics,
    Table,
)
from lyncui.ui.display.virtual_table import TableColumn


class _FixedChild(Component):
    def __init__(self, width=50, height=30, name=""):
        super().__init__()
        self._pref_w = width
        self._pref_h = height
        self.name = name

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints):
        w = max(constraints.min_width, min(self._pref_w, constraints.max_width))
        h = max(constraints.min_height, min(self._pref_h, constraints.max_height))
        self.width = w
        self.height = h
        return (w, h)


# ============================================================
# Table
# ============================================================
class TestTable:
    def test_with_data(self):
        columns = [
            TableColumn(data_index="name", title="姓名", width=120),
            TableColumn(data_index="age", title="年龄", width=80),
        ]
        data = [{"name": f"用户{i}", "age": str(20 + i % 30)} for i in range(100)]

        table = Table(columns=columns, data_source=data, scrollbar_mode="never")
        table.layout(BoxConstraints(0, 400, 0, 400))

        assert table.max_scroll > 0

    def test_with_row_builder(self):
        columns = [
            TableColumn(data_index="name", title="姓名", width=120),
            TableColumn(data_index="age", title="年龄", width=80),
        ]

        table = Table(
            columns=columns,
            row_count=1000,
            row_builder=lambda i: {"name": f"用户{i}", "age": str(20 + i % 30)},
            scrollbar_mode="never",
        )
        table.layout(BoxConstraints(0, 400, 0, 400))

        assert table.max_scroll > 0

    def test_max_scroll(self):
        columns = [TableColumn(data_index="name", title="姓名", width=120)]
        data = [{"name": f"用户{i}"} for i in range(100)]

        table = Table(columns=columns, data_source=data, scrollbar_mode="never")
        table.layout(BoxConstraints(0, 400, 0, 400))

        expected_total = 100 * table._row_height
        expected_max = max(0, expected_total - (400 - table._header_height))
        assert table.max_scroll == expected_max

    def test_scroll_offset_clamped(self):
        columns = [TableColumn(data_index="name", title="姓名", width=120)]
        data = [{"name": f"用户{i}"} for i in range(100)]

        table = Table(columns=columns, data_source=data, scrollbar_mode="never")
        table.layout(BoxConstraints(0, 400, 0, 400))

        table.scroll_offset = 99999
        table.layout(BoxConstraints(0, 400, 0, 400))
        assert table.scroll_offset <= table.max_scroll

    def test_data_setter_preserves_scroll(self):
        columns = [TableColumn(data_index="name", title="姓名", width=120)]
        data = [{"name": f"用户{i}"} for i in range(100)]

        table = Table(columns=columns, data_source=data, scrollbar_mode="never")
        table.layout(BoxConstraints(0, 400, 0, 400))

        table.scroll_offset = 500
        table.data_source = [{"name": f"新用户{i}"} for i in range(50)]
        assert table.scroll_offset == 500

    def test_empty_data(self):
        columns = [TableColumn(data_index="name", title="姓名", width=120)]
        table = Table(columns=columns, data_source=[], scrollbar_mode="never")
        table.layout(BoxConstraints(0, 400, 0, 400))

        assert table.max_scroll == 0


# ============================================================
# VirtualScrollContainer 基类测试（通过 Table）
# ============================================================
class TestVirtualScrollContainerBase:
    def test_default_scroll_state(self):
        """基类默认滚动状态应为零。"""
        columns = [TableColumn(data_index="name", title="姓名", width=120)]
        table = Table(columns=columns, data_source=[], scrollbar_mode="never")
        assert table.scroll_offset == 0
        assert table.max_scroll == 0

    def test_physics_property(self):
        """physics 属性应可读写。"""
        columns = [TableColumn(data_index="name", title="姓名", width=120)]
        table = Table(
            columns=columns,
            data_source=[{"name": "a"}],
            physics=ScrollPhysics.CLAMPING,
            scrollbar_mode="never",
        )
        assert table.physics == ScrollPhysics.CLAMPING
        table.physics = "clamping"
        assert table.physics == ScrollPhysics.CLAMPING

    def test_scrollbar_mode_property(self):
        """scrollbar_mode 属性应可读写。"""
        columns = [TableColumn(data_index="name", title="姓名", width=120)]
        table = Table(
            columns=columns,
            data_source=[{"name": "a"}],
            scrollbar_mode=ScrollbarMode.THUMB_ONLY,
        )
        assert table.scrollbar_mode == ScrollbarMode.THUMB_ONLY
        table.scrollbar_mode = "never"
        assert table.scrollbar_mode == ScrollbarMode.NEVER

    def test_clamp_scroll_offset(self):
        """CLAMPING 模式下 scroll_offset 应被限制在 [0, max_scroll]。"""
        columns = [TableColumn(data_index="name", title="姓名", width=120)]
        data = [{"name": f"用户{i}"} for i in range(100)]
        table = Table(
            columns=columns,
            data_source=data,
            physics=ScrollPhysics.CLAMPING,
            scrollbar_mode="never",
        )
        table.layout(BoxConstraints(0, 400, 0, 400))
        table.scroll_offset = 99999
        table.layout(BoxConstraints(0, 400, 0, 400))
        assert table.scroll_offset == table.max_scroll

    def test_scrollbar_created_by_default(self):
        """默认 scrollbar_mode=THUMB_ONLY 时应创建 scrollbar。"""
        columns = [TableColumn(data_index="name", title="姓名", width=120)]
        table = Table(columns=columns, data_source=[{"name": "a"}])
        assert table.scrollbar is not None

    def test_no_scrollbar_when_never(self):
        """scrollbar_mode=NEVER 时不应创建 scrollbar。"""
        columns = [TableColumn(data_index="name", title="姓名", width=120)]
        table = Table(
            columns=columns,
            data_source=[{"name": "a"}],
            scrollbar_mode="never",
        )
        assert table.scrollbar is None

    def test_inheritance_chain(self):
        """Table 应继承 _VirtualScrollContainer。"""
        from lyncui.ui.layouts._virtual_scroll_container import _VirtualScrollContainer

        assert issubclass(Table, _VirtualScrollContainer)


# ============================================================
# Table 优化测试
# ============================================================
class TestTableOptimizations:
    def test_visible_row_range(self):
        """可见行范围应正确计算。"""
        columns = [TableColumn(data_index="name", title="姓名", width=120)]
        data = [{"name": f"用户{i}"} for i in range(1000)]
        table = Table(columns=columns, data_source=data, scrollbar_mode="never")
        table.layout(BoxConstraints(0, 400, 0, 400))

        start, end = table._get_visible_row_range()
        assert start >= 0
        assert end < 1000
        assert end > start

    def test_visible_row_range_with_scroll(self):
        """滚动后可见行范围应偏移。"""
        columns = [TableColumn(data_index="name", title="姓名", width=120)]
        data = [{"name": f"用户{i}"} for i in range(1000)]
        table = Table(columns=columns, data_source=data, scrollbar_mode="never")
        table.layout(BoxConstraints(0, 400, 0, 400))

        start1, end1 = table._get_visible_row_range()
        table.scroll_offset = 2000
        table.layout(BoxConstraints(0, 400, 0, 400))
        start2, end2 = table._get_visible_row_range()

        assert start2 > start1

    def test_row_builder_lazy(self):
        """row_builder 模式应延迟构建数据。"""
        build_count = 0
        columns = [TableColumn(data_index="name", title="姓名", width=120)]

        def builder(i):
            nonlocal build_count
            build_count += 1
            return {"name": f"用户{i}"}

        table = Table(
            columns=columns,
            row_count=10000,
            row_builder=builder,
            scrollbar_mode="never",
        )
        table.layout(BoxConstraints(0, 400, 0, 400))

        # row_builder 仅在渲染可见行时调用，不应调用 10000 次
        assert build_count < 10000

    def test_data_change_preserves_scroll(self):
        """data 变化应保留滚动偏移。"""
        columns = [TableColumn(data_index="name", title="姓名", width=120)]
        data = [{"name": f"用户{i}"} for i in range(100)]
        table = Table(columns=columns, data_source=data, scrollbar_mode="never")
        table.layout(BoxConstraints(0, 400, 0, 400))

        table.scroll_offset = 500
        table.data_source = [{"name": f"新用户{i}"} for i in range(50)]
        assert table.scroll_offset == 500

    def test_col_widths_calculation(self):
        """列宽应正确计算。"""
        columns = [
            TableColumn(data_index="a", title="A", width=100),
            TableColumn(data_index="b", title="B", width=200),
            TableColumn(data_index="c", title="C"),  # 未指定宽度
        ]
        table = Table(columns=columns, data_source=[{"a": "1", "b": "2", "c": "3"}], scrollbar_mode="never")
        table.layout(BoxConstraints(0, 600, 0, 400))

        widths = table._get_col_widths(600)
        assert widths[0] == 100
        assert widths[1] == 200
        assert widths[2] > 0  # 自动分配

    def test_get_row_data_with_builder(self):
        """row_builder 应正确返回行数据。"""
        columns = [TableColumn(data_index="name", title="姓名", width=120)]
        table = Table(
            columns=columns,
            row_count=10,
            row_builder=lambda i: {"name": f"用户{i}"},
            scrollbar_mode="never",
        )
        assert table._get_row_data(0) == {"name": "用户0"}
        assert table._get_row_data(9) == {"name": "用户9"}
        # row_builder 模式下不检查边界，始终返回构建结果
        assert table._get_row_data(10) == {"name": "用户10"}


# ============================================================
# 滚轮滚动连续性测试（通过 Table）
# ============================================================
class TestMouseWheelScrolling:
    def test_fixed_height_scroll_to_end(self):
        """固定行高模式下，连续滚轮滚动应能到达底部。"""
        columns = [TableColumn(data_index="name", title="姓名", width=120)]
        data = [{"name": f"用户{i}"} for i in range(100)]
        table = Table(
            columns=columns,
            data_source=data,
            physics=ScrollPhysics.CLAMPING,
            scrollbar_mode="never",
        )
        table.layout(BoxConstraints(0, 400, 0, 400))

        # 模拟连续滚轮滚动
        for _ in range(200):
            table.scroll_offset += 40
            if table.scroll_offset > table.max_scroll:
                table.scroll_offset = table.max_scroll
            table.layout(BoxConstraints(0, 400, 0, 400))

        assert table.scroll_offset == table.max_scroll
        assert table.max_scroll > 0

    def test_scroll_offset_never_negative(self):
        """向上滚动时 scroll_offset 不应为负。"""
        columns = [TableColumn(data_index="name", title="姓名", width=120)]
        data = [{"name": f"用户{i}"} for i in range(100)]
        table = Table(
            columns=columns,
            data_source=data,
            physics=ScrollPhysics.CLAMPING,
            scrollbar_mode="never",
        )
        table.layout(BoxConstraints(0, 400, 0, 400))

        table.scroll_offset = -1000
        table.layout(BoxConstraints(0, 400, 0, 400))
        assert table.scroll_offset == 0
