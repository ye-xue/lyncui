"""数据层 Mixin 独立测试

验证 data/ 目录拆分后的：
1. 导入路径正确（从 data 子包可导入各 Mixin）
2. _sort_key_safe 排序安全包装器
3. Mixin 类定义位置正确

数据 CRUD / 排序 / 筛选的集成行为已由 test_table.py 覆盖，
此处聚焦拆分后的模块独立性与纯函数逻辑。
"""


from lyncui.ui.display.virtual_table.data import (
    VirtualTableClipboardMixin,
    VirtualTableDataMixin,
    VirtualTableSortMixin,
    _sort_key_safe,
)
from lyncui.ui.display.virtual_table.data.clipboard_mixin import (
    VirtualTableClipboardMixin as ClipboardDirect,
)
from lyncui.ui.display.virtual_table.data.data_mixin import (
    VirtualTableDataMixin as DataDirect,
)
from lyncui.ui.display.virtual_table.data.sort_mixin import (
    VirtualTableSortMixin as SortDirect,
)
from lyncui.ui.display.virtual_table.data.sort_mixin import (
    _sort_key_safe as _sort_key_direct,
)


class TestModuleImport:
    """验证拆分后导入路径兼容"""

    def test_data_mixin_same_class(self):
        assert VirtualTableDataMixin is DataDirect

    def test_sort_mixin_same_class(self):
        assert VirtualTableSortMixin is SortDirect

    def test_clipboard_mixin_same_class(self):
        assert VirtualTableClipboardMixin is ClipboardDirect

    def test_sort_key_safe_same_function(self):
        assert _sort_key_safe is _sort_key_direct

    def test_module_paths(self):
        assert VirtualTableDataMixin.__module__ == "lyncui.ui.display.virtual_table.data.data_mixin"
        assert VirtualTableSortMixin.__module__ == "lyncui.ui.display.virtual_table.data.sort_mixin"
        assert VirtualTableClipboardMixin.__module__ == "lyncui.ui.display.virtual_table.data.clipboard_mixin"


class TestSortKeySafe:
    """_sort_key_safe 排序安全包装器

    返回元组 (类型优先级, 排序键)：
    - None -> (2, "")  排最后
    - 数字 -> (0, float(val))  按数值大小排序
    - 字符串 -> (1, str(val))  按字典序排序
    """

    def test_none_sorts_last(self):
        """None 应排到最后（返回 (2, '')，优先级最低）"""
        assert _sort_key_safe(None) == (2, "")

    def test_string_returns_dict_order(self):
        """字符串返回 (1, str)，按字典序排序"""
        assert _sort_key_safe("hello") == (1, "hello")

    def test_int_numeric_sort(self):
        """整数返回 (0, float)，按数值大小排序"""
        result = _sort_key_safe(5)
        assert result == (0, 5.0)

    def test_float_numeric_sort(self):
        """浮点数返回 (0, float)，按数值大小排序"""
        result = _sort_key_safe(3.14)
        assert result == (0, 3.14)
        # 验证浮点数排序正确性
        values = [3.14, 1.5, 2.7]
        sorted_values = sorted(values, key=_sort_key_safe)
        assert sorted_values == [1.5, 2.7, 3.14]

    def test_int_sort_consistency(self):
        """通过 _sort_key_safe 排序后，数值顺序应正确"""
        values = [10, 2, 1, 20, 100]
        sorted_values = sorted(values, key=_sort_key_safe)
        assert sorted_values == [1, 2, 10, 20, 100]

    def test_mixed_none_and_values(self):
        """None 应排在所有值之后"""
        values = [3, None, 1, None, 2]
        sorted_values = sorted(values, key=_sort_key_safe)
        assert sorted_values == [1, 2, 3, None, None]

    def test_negative_int_numeric_order(self):
        """负数按数值顺序排序（修复了原 zfill 方案的已知限制）"""
        # 原 zfill 方案下 -1 字典序小于 -10（错误），新方案按数值排序正确
        result_neg1 = _sort_key_safe(-1)
        result_neg10 = _sort_key_safe(-10)
        assert result_neg10 < result_neg1  # -10 < -1（数值序）
        # 完整负数排序验证
        values = [-1, -10, -5, -100, -2]
        sorted_values = sorted(values, key=_sort_key_safe)
        assert sorted_values == [-100, -10, -5, -2, -1]

    def test_mixed_types_no_type_error(self):
        """混合类型（数字、字符串、None）排序不抛 TypeError"""
        values = [3, "apple", None, 1, "banana", None, 2]
        # 应成功排序，不抛 TypeError
        sorted_values = sorted(values, key=_sort_key_safe)
        # 数字(0,*) < 字符串(1,*) < None(2,*)
        assert sorted_values == [1, 2, 3, "apple", "banana", None, None]


class TestMixinClassStructure:
    """验证 Mixin 类结构"""

    def test_data_mixin_has_methods(self):
        for method in (
            "data_source",
            "get_record_by_key",
            "get_select_records",
            "get_select_keys",
            "_set_data",
            "_prune_selected_state",
            "_get_row_key",
            "_get_data_index_by_key",
            "_rebuild_key_index",
            "_invalidate_key_index",
            "_get_row_data",
            "_resolve_row_index",
            "_get_total_row_count",
        ):
            assert hasattr(VirtualTableDataMixin, method), f"missing: {method}"

    def test_sort_mixin_has_methods(self):
        for method in (
            "sort_state",
            "multiple_sort",
            "_invalidate_sort",
            "_apply_sort",
            "_toggle_sort",
        ):
            assert hasattr(VirtualTableSortMixin, method), f"missing: {method}"

    def test_clipboard_mixin_has_methods(self):
        for method in (
            "_copy_selection",
            "_paste_clipboard",
        ):
            assert hasattr(VirtualTableClipboardMixin, method), f"missing: {method}"
