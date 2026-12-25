"""交互层 Mixin 独立测试

验证 interaction/ 目录拆分后的：
1. 导入路径正确（从 interaction 子包可导入各 Mixin）
2. Mixin 类定义位置正确
3. 纯逻辑方法（如 _next_visible_col）行为正确

选择/编辑/事件的集成行为已由 test_table.py 覆盖，
此处聚焦拆分后的模块独立性与无需 GUI 环境的纯逻辑。
"""


from lyncui.ui.display.virtual_table.interaction import (
    VirtualTableEditMixin,
    VirtualTableEventsMixin,
    VirtualTableSelectionMixin,
)
from lyncui.ui.display.virtual_table.interaction.edit_mixin import (
    VirtualTableEditMixin as EditDirect,
)
from lyncui.ui.display.virtual_table.interaction.events_mixin import (
    VirtualTableEventsMixin as EventsDirect,
)
from lyncui.ui.display.virtual_table.interaction.selection_mixin import (
    VirtualTableSelectionMixin as SelectionDirect,
)


class TestModuleImport:
    """验证拆分后导入路径兼容"""

    def test_selection_mixin_same_class(self):
        assert VirtualTableSelectionMixin is SelectionDirect

    def test_edit_mixin_same_class(self):
        assert VirtualTableEditMixin is EditDirect

    def test_events_mixin_same_class(self):
        assert VirtualTableEventsMixin is EventsDirect

    def test_module_paths(self):
        assert VirtualTableSelectionMixin.__module__ == "lyncui.ui.display.virtual_table.interaction.selection_mixin"
        assert VirtualTableEditMixin.__module__ == "lyncui.ui.display.virtual_table.interaction.edit_mixin"
        assert VirtualTableEventsMixin.__module__ == "lyncui.ui.display.virtual_table.interaction.events_mixin"


class TestMixinClassStructure:
    """验证 Mixin 类结构"""

    def test_selection_mixin_has_methods(self):
        for method in (
            "frozen_col_count",
            "select_row",
            "deselect_row",
            "clear_selected",
            "get_selected_rows",
            "_apply_row_selection",
            "_toggle_row_selection",
            "_toggle_select_all",
            "_is_selection_column",
            "_render_selection_cell",
            "_render_selection_header",
            "get_visible_columns",
            "_is_cell_selected",
            "_get_checkbox_col_state",
            "_render_header_checkbox",
            "_toggle_checkbox_all",
        ):
            assert hasattr(VirtualTableSelectionMixin, method), f"missing: {method}"

    def test_edit_mixin_has_methods(self):
        for method in (
            "on_cell_edit",
            "get_cell_value",
            "set_cell_value",
            "scroll_to_row",
            "_start_editing",
            "_create_editor_component",
            "_commit_edit",
            "_cancel_edit",
            "undo_edit",
            "redo_edit",
            "_render_editor",
            "_render_editor_overlay",
        ):
            assert hasattr(VirtualTableEditMixin, method), f"missing: {method}"

    def test_events_mixin_has_methods(self):
        for method in (
            "on_row_click",
            "on_cell_click",
            "_handle_mouse_move",
            "_handle_mouse_leave",
            "_handle_mouse_down",
            "_handle_mouse_up",
            "_handle_double_click",
            "_handle_key_down",
            "_handle_edit_key",
            "_handle_navigation_key",
            "_next_visible_col",
            "_handle_right_click",
            "close_context_menu",
            "_handle_mouse_wheel",
            "_update_scroll_thumbs",
            "_on_scrollbar_scroll",
            "_on_h_scrollbar_scroll",
            "find_component_at",
        ):
            assert hasattr(VirtualTableEventsMixin, method), f"missing: {method}"


class TestNextVisibleCol:
    """_next_visible_col 纯逻辑方法测试

    该方法仅依赖 self._columns 的 visible 属性，可通过构造最小 mock 对象测试。
    """

    def _make_host(self, visible_flags):
        """构造仅含 _columns 属性的 mock host"""

        class _Col:
            def __init__(self, visible):
                self.visible = visible

        class _Host:
            def __init__(self):
                self._columns = [_Col(v) for v in visible_flags]

        return _Host()

    def test_forward_skip_hidden(self):
        """向前查找应跳过隐藏列"""
        # 列: [可见, 隐藏, 可见, 隐藏, 可见]
        host = self._make_host([True, False, True, False, True])
        result = VirtualTableEventsMixin._next_visible_col(host, 0, 1)
        assert result == 2  # 跳过隐藏的列 1

    def test_backward_skip_hidden(self):
        """向后查找应跳过隐藏列"""
        host = self._make_host([True, False, True, False, True])
        result = VirtualTableEventsMixin._next_visible_col(host, 4, -1)
        assert result == 2  # 跳过隐藏的列 3

    def test_no_visible_ahead(self):
        """前方无可见列时保持原位"""
        host = self._make_host([True, False, False])
        result = VirtualTableEventsMixin._next_visible_col(host, 0, 1)
        assert result == 0

    def test_no_visible_behind(self):
        """后方无可见列时保持原位"""
        host = self._make_host([False, False, True])
        result = VirtualTableEventsMixin._next_visible_col(host, 2, -1)
        assert result == 2

    def test_at_boundary_forward(self):
        """在最后一列向前查找应保持原位"""
        host = self._make_host([True, True])
        result = VirtualTableEventsMixin._next_visible_col(host, 1, 1)
        assert result == 1

    def test_at_boundary_backward(self):
        """在第一列向后查找应保持原位"""
        host = self._make_host([True, True])
        result = VirtualTableEventsMixin._next_visible_col(host, 0, -1)
        assert result == 0

    def test_all_visible(self):
        """全部可见时正常移动"""
        host = self._make_host([True, True, True, True])
        assert VirtualTableEventsMixin._next_visible_col(host, 0, 1) == 1
        assert VirtualTableEventsMixin._next_visible_col(host, 2, 1) == 3
        assert VirtualTableEventsMixin._next_visible_col(host, 3, -1) == 2

    def test_empty_columns(self):
        """空列列表时保持原位"""
        host = self._make_host([])
        result = VirtualTableEventsMixin._next_visible_col(host, 0, 1)
        assert result == 0
