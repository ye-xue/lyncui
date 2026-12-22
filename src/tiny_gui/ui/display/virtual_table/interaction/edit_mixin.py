"""编辑器 + 撤销重做 mixin for VirtualTable"""

from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Tuple, cast

from .....core import Font, Rect
from .....core.events import EventType
from .....core.logger import logger
from .....platform.rendering import IGraphicsContext
from .....theme import theme_manager
from ...._focus_ring import register_focusable
from ...._metrics import resolve_component_tokens
from ....core import BoxConstraints, Component
from ..column import TableColumn

if TYPE_CHECKING:
    from .._typing import VirtualTableHost


class VirtualTableEditMixin:
    """编辑器 + 撤销重做 mixin for VirtualTable"""

    # 宿主属性类型声明：逻辑像素滚动偏移统一为 float（VT16）
    scroll_offset: float
    # 可空编辑/焦点状态（初始化赋 None，运行期写入 tuple）
    _edit_error: Optional[str]
    _editing_cell: Optional[Tuple[int, int]]
    _focused_cell: Optional[Tuple[int, int]]

    # ===== 焦点可达（F-TB-06） =====

    def on_mount(self: "VirtualTableHost") -> None:
        """挂载时注册 FocusManager（Tab 可聚焦表格），并安装焦点进入初始化。

        F-TB-06：此前 Table 从不注册 FocusManager，只能依赖「无焦点时的树遍历」
        接受键盘事件；一旦焦点在其他组件上（或用户按 Tab 遍历）表格即键盘不可达。
        这里走 ``on_mount``（不是 ``__init__``：构造期 ``get_root_window()`` 恒 None）。
        """
        # 显式调用 Component 钩子而非 super()：本 mixin 的 self 标注为宿主
        # Protocol（mixin 类型检查约定），untyped mixin 内 super() 链无法通过
        # mypy；MRO 上本 mixin 与 Component 之间没有其它定义 on_mount 的 mixin，
        # 行为等价（Table.on_mount 已负责 super() 转发）。
        Component.on_mount(cast(Any, self))
        register_focusable(cast(Any, self))
        if not getattr(self, "_table_focus_listener_installed", False):
            setattr(self, "_table_focus_listener_installed", True)
            host = cast(Any, self)
            host.on(EventType.FOCUS_IN, host._handle_table_focus_in)

    def _handle_table_focus_in(self: "VirtualTableHost", event=None) -> None:
        """获得焦点时若无焦点单元格，则初始化到 (0, 0) 使方向键立即可用。"""
        if self._editing_cell is not None or self._focused_cell is not None:
            return
        if not getattr(self, "_keyboard_navigation_enabled", True):
            return
        if not self._columns or self._get_total_row_count() <= 0:
            return
        self._focused_cell = (0, 0)
        self.request_repaint()

    @property
    def on_cell_edit(self: "VirtualTableHost") -> Optional[Callable]:
        return self._on_cell_edit

    # ===== 可变配置 =====

    def get_cell_value(self: "VirtualTableHost", col: int, row: int) -> Any:
        """获取指定单元格的值"""
        if col < 0 or col >= len(self._columns):
            return None
        row_data = self._get_row_data(row)
        if row_data is None:
            return None
        return row_data.get(self._columns[col].data_index)

    def set_cell_value(
        self: "VirtualTableHost",
        col: int,
        row: int,
        value: Any,
        _suppress_repaint: bool = False,
    ):
        """设置指定单元格的值（仅 data 模式）

        Args:
            _suppress_repaint: 内部参数，批量写入时设为 True 抑制单次重绘，由调用方统一请求
        """
        if not self._data:
            return
        real_index = self._resolve_row_index(row)
        if 0 <= real_index < len(self._data) and 0 <= col < len(self._columns):
            col_def = self._columns[col]
            col_key = col_def.key
            field = col_def.data_index
            old_val = self._data[real_index].get(field)
            self._data[real_index][field] = value
            # 内容版本号递增：AUTO/MAX 列宽缓存随之失效（VT9），
            # 原地修改不再被旧签名（行数 / 数据 id）漏掉。
            self._invalidate_content_cache()
            # 增量更新 checkbox 计数缓存（避免全表重扫）
            self._update_checkbox_count_cache(col_key, old_val, value)
            # 动态行高可能依赖单元格内容：仅标记该显示行为脏行，
            # 下帧增量重算并刷新内容总高 / max_scroll（VT8）。
            self._invalidate_row_heights_row(row)
            self.request_layout()
            if not _suppress_repaint:
                self.request_repaint()

    def scroll_to_row(self: "VirtualTableHost", row: int):
        """滚动到指定行（真实纵向定位；不实现横向滚动定位）。"""
        total = self._get_total_row_count()
        if row < 0 or row >= total:
            return
        # 动态行高：用累积偏移
        if self._row_height_func is not None:
            self._ensure_row_heights_cache(total)
            target_offset = self._get_row_y_position(row)
            row_h = self._get_row_height_at(row)
        else:
            target_offset = row * self._row_height
            row_h = self._row_height

        viewport_body_height = self.height - self._header_height - self._summary_height - self._h_scrollbar_height
        # 确保目标行完整可见
        if target_offset < self.scroll_offset:
            self.scroll_offset = target_offset
        elif target_offset + row_h > self.scroll_offset + viewport_body_height:
            self.scroll_offset = target_offset + row_h - viewport_body_height
        self.scroll_offset = max(0, min(self.scroll_offset, self.max_scroll))
        self.request_layout()
        self.request_repaint()

    # ===== 事件处理 =====

    def _start_editing(self: "VirtualTableHost", row_idx: int, col_idx: int):
        """开始编辑单元格，创建对应的编辑器组件

        VT11：已有编辑态时先提交旧编辑器，避免 ``_editor_component`` 被覆盖后
        旧 Input 残留在 ``_children`` 与 FocusManager 中（编辑器泄漏）。
        """
        if self._editing_cell is not None:
            self._commit_edit()
            if self._editing_cell is not None:
                return  # 校验未通过，保持当前编辑器，不创建新实例
        col = self._columns[col_idx]
        row_data = self._get_row_data(row_idx)
        if row_data is None:
            return
        old_value = row_data.get(col.data_index, "")
        self._editing_cell = (row_idx, col_idx)
        self._editing_value = "" if old_value is None else str(old_value)
        self._edit_error = None
        self._focused_cell = (row_idx, col_idx)

        # 根据列配置创建编辑器组件
        self._editor_component = self._create_editor_component(col, old_value)
        # 将编辑器加入组件树（自然接收键盘/鼠标事件）并请求焦点
        if self._editor_component is not None:
            self.add_child(self._editor_component)
            window = self.get_root_window()
            if window:
                window.focus_manager.register(self._editor_component)
                window.focus_manager.request_focus(self._editor_component)
        self.request_layout()  # VT16：新编辑器需要一次 layout 才能定位
        self.request_repaint()

    def _create_editor_component(self: "VirtualTableHost", col: TableColumn, old_value: Any):
        """根据列的 editor 类型创建对应的编辑器组件

        支持的 editor 类型:
        - text: Input 文本输入框（默认）
        - number: Input 文本输入框（数字校验）
        - date: Input 文本输入框（日期字符串）
        """
        from ....form.input import Input

        old_str = "" if old_value is None else str(old_value)

        def on_input_change(text):
            self._editing_value = text
            self._edit_error = None

        def on_input_submit(event):
            self._commit_edit()

        return Input(
            value=old_str,
            variant="borderless",
            on_change=on_input_change,
            on_press_enter=on_input_submit,
            on_blur=self._on_editor_focus_out,  # VT11：失焦提交
        )

    def _validate_cell_input(self: "VirtualTableHost", col: TableColumn, raw_value: Any, row_data: Dict, row_idx: int) -> Tuple[bool, Any, Optional[str]]:
        """校验并转换单元格输入值

        Returns:
            (ok, converted_value, error_message)
            - ok=True 时 converted_value 为转换后的值，error_message 为 None
            - ok=False 时 converted_value 为 None，error_message 为错误提示
        """
        # 类型转换
        new_value = raw_value
        if col.editor == "number" and isinstance(raw_value, str):
            try:
                new_value = float(raw_value) if "." in raw_value else int(raw_value)
            except ValueError:
                return (False, None, "请输入有效数字")

        # 校验
        if col.validator is not None:
            try:
                result = col.validator(new_value, row_data, row_idx)
                if result is False:
                    return (False, None, "校验失败")
                elif isinstance(result, str):
                    return (False, None, result)
            except Exception as e:
                return (False, None, str(e))

        return (True, new_value, None)

    def _teardown_editor(self: "VirtualTableHost"):
        """统一拆除编辑器：先清编辑态，再从 FocusManager / 组件树摘除（VT11）。

        顺序很重要：unregister / remove_child 可能触发 FOCUS_OUT，若编辑态未清，
        on_blur 回调会再次 ``_commit_edit`` 形成递归。
        """
        editor = self._editor_component
        self._editing_cell = None
        self._editing_value = ""
        self._edit_error = None
        self._editor_component = None
        if editor is None:
            return
        window = self.get_root_window()
        if window is not None:
            window.focus_manager.unregister(editor)
        if editor in self._children:
            self.remove_child(editor)

    def _on_editor_focus_out(self: "VirtualTableHost", event=None):
        """编辑器失焦 → 提交编辑（VT11）；拆除过程触发的失焦被状态判空吞掉。"""
        if self._editing_cell is None:
            return
        self._commit_edit()

    def _commit_edit(self: "VirtualTableHost"):
        """提交编辑（校验并保存）"""
        if self._editing_cell is None:
            return
        row_idx, col_idx = self._editing_cell
        col = self._columns[col_idx]
        row_data = self._get_row_data(row_idx)
        if row_data is None:
            self._cancel_edit()
            return

        data_idx = self._resolve_row_index(row_idx)
        row_key = self._get_row_key(data_idx)
        old_value = row_data.get(col.data_index, "")

        # 类型转换 + 校验（复用统一入口）
        ok, new_value, err = self._validate_cell_input(col, self._editing_value, row_data, row_idx)
        if not ok:
            self._edit_error = err
            self.request_repaint()
            return

        # 保存到历史栈（用于撤销）
        self._edit_history.append(
            {
                "row_key": row_key,
                "col_key": col.key,
                "data_index": col.data_index,
                "old_value": old_value,
                "new_value": new_value,
            }
        )
        self._redo_history.clear()

        # 先拆除编辑器（清状态 + 释放焦点 + 摘除组件），再写数据（VT11）
        self._teardown_editor()

        # 更新数据
        row_data[col.data_index] = new_value
        self._update_checkbox_count_cache(col.key, old_value, new_value)
        sort_affected = self._sort_affected_by(col_key=col.key, field=col.data_index)
        if sort_affected:
            self._invalidate_sort()
        self._invalidate_content_cache()  # VT9：编辑器提交同样改变内容
        if sort_affected:
            self._invalidate_row_heights()  # 排序重建后显示映射变化，需整体失效
        else:
            self._invalidate_row_heights_row(row_idx)  # VT8：动态行高按脏行增量重算
        self.request_layout()
        self.request_repaint()

        # 触发回调
        if self._on_cell_edit:
            self._on_cell_edit(row_key, col.key, new_value, old_value, row_data)

    def _cancel_edit(self: "VirtualTableHost"):
        """取消编辑（走统一拆除路径，VT11）"""
        self._teardown_editor()
        self.request_repaint()

    # ===== 字符输入转发（编辑模式下） =====

    def handle_char_input(self: "VirtualTableHost", char_code: int) -> bool:
        """处理字符输入：编辑模式下转发给编辑器组件"""
        if self._editing_cell is not None and self._editor_component is not None:
            if hasattr(self._editor_component, "handle_char_input"):
                return bool(self._editor_component.handle_char_input(char_code))
        return False

    def _handle_ime_composition(self: "VirtualTableHost", text: str):
        """IME 组合文本变化：编辑模式下转发给编辑器组件"""
        if self._editing_cell is not None and self._editor_component is not None:
            if hasattr(self._editor_component, "_handle_ime_composition"):
                self._editor_component._handle_ime_composition(text)

    def _handle_ime_composition_end(self: "VirtualTableHost", text: str):
        """IME 组合结束：编辑模式下转发给编辑器组件"""
        if self._editing_cell is not None and self._editor_component is not None:
            if hasattr(self._editor_component, "_handle_ime_composition_end"):
                self._editor_component._handle_ime_composition_end(text)

    def _handle_ime_end_composition(self: "VirtualTableHost"):
        """IME 组合取消：编辑模式下转发给编辑器组件"""
        if self._editing_cell is not None and self._editor_component is not None:
            if hasattr(self._editor_component, "_handle_ime_end_composition"):
                self._editor_component._handle_ime_end_composition()

    def undo_edit(self: "VirtualTableHost"):
        """撤销上一次编辑（支持批量动作）"""
        if not self._edit_history:
            return
        action = self._edit_history.pop()
        entries = action.get("batch") or [action]  # 统一为列表处理
        # VT10：batch 来自一次粘贴，条目对应互不重叠的单元格，正序回滚与倒序等价；
        # redo_entries 保持同一顺序，redo_edit 正序恢复即可完整还原。
        redo_entries = []
        any_changed = False
        sort_affected = False
        identity_rows = (
            not getattr(self, "_tree_active", False) and self._sorted_indices is None
        )
        dirty_rows: Optional[List[int]] = [] if identity_rows else None
        for entry in entries:
            row_key = entry["row_key"]
            col_key = entry["col_key"]
            field = entry.get("data_index", col_key)
            old_value = entry["old_value"]
            new_value = entry["new_value"]
            data_idx = self._get_data_index_by_key(row_key)
            if 0 <= data_idx < len(self._data):
                current_value = self._data[data_idx].get(field)
                self._data[data_idx][field] = old_value
                self._update_checkbox_count_cache(col_key, current_value, old_value)
                redo_entries.append(
                    {
                        "row_key": row_key,
                        "col_key": col_key,
                        "data_index": field,
                        "old_value": old_value,
                        "new_value": current_value,
                    }
                )
                any_changed = True
                if dirty_rows is not None:
                    dirty_rows.append(data_idx)
                if self._sort_affected_by(col_key=col_key, field=field):
                    sort_affected = True
                if self._on_cell_edit:
                    self._on_cell_edit(row_key, col_key, old_value, new_value, self._data[data_idx])
        if redo_entries:
            self._redo_history.append({"batch": redo_entries})
        if any_changed:
            if sort_affected:
                self._invalidate_sort()
            self._invalidate_content_cache()  # VT9：撤销/重做同样改变内容
            if dirty_rows is not None and not sort_affected:
                self._invalidate_row_heights_rows(dirty_rows)
            else:
                self._invalidate_row_heights()  # VT8：撤销/重做同样改变内容
            self.request_layout()
            self.request_repaint()

    def redo_edit(self: "VirtualTableHost"):
        """重做上一次撤销的编辑（支持批量动作）"""
        if not self._redo_history:
            return
        action = self._redo_history.pop()
        entries = action.get("batch") or [action]
        undo_entries = []
        any_changed = False
        sort_affected = False
        identity_rows = (
            not getattr(self, "_tree_active", False) and self._sorted_indices is None
        )
        dirty_rows: Optional[List[int]] = [] if identity_rows else None
        for entry in entries:
            row_key = entry["row_key"]
            col_key = entry["col_key"]
            field = entry.get("data_index", col_key)
            old_value = entry["old_value"]
            new_value = entry["new_value"]
            data_idx = self._get_data_index_by_key(row_key)
            if 0 <= data_idx < len(self._data):
                current_value = self._data[data_idx].get(field)
                self._data[data_idx][field] = new_value
                self._update_checkbox_count_cache(col_key, current_value, new_value)
                undo_entries.append(
                    {
                        "row_key": row_key,
                        "col_key": col_key,
                        "data_index": field,
                        "old_value": current_value,
                        "new_value": new_value,
                    }
                )
                any_changed = True
                if dirty_rows is not None:
                    dirty_rows.append(data_idx)
                if self._sort_affected_by(col_key=col_key, field=field):
                    sort_affected = True
                if self._on_cell_edit:
                    self._on_cell_edit(row_key, col_key, new_value, old_value, self._data[data_idx])
        if undo_entries:
            self._edit_history.append({"batch": undo_entries})
        if any_changed:
            if sort_affected:
                self._invalidate_sort()
            self._invalidate_content_cache()  # VT9：撤销/重做同样改变内容
            if dirty_rows is not None and not sort_affected:
                self._invalidate_row_heights_rows(dirty_rows)
            else:
                self._invalidate_row_heights()  # VT8：撤销/重做同样改变内容
            self.request_layout()
            self.request_repaint()

    def _layout_editor_component(self: "VirtualTableHost"):
        """layout 阶段布局并定位编辑器子组件（VT16）。

        render 路径不再对编辑器执行 ``layout()`` / ``set_bounds_internal()``；
        列坐标与 custom_render 组件一致，统一走 ``_col_x_start``。
        """
        if self._editing_cell is None or self._editor_component is None:
            return
        row_idx, col_idx = self._editing_cell
        col_widths = self._get_col_widths(self.width - self._v_scrollbar_width)
        if not 0 <= col_idx < len(col_widths):
            return
        cx = self._col_x_start(col_idx, col_widths)
        row_y = self._header_height + self._get_row_y_position(row_idx) - self.scroll_offset
        row_h = self._get_row_height_at(row_idx)
        try:
            self._editor_component.layout(
                BoxConstraints.tight(max(1, col_widths[col_idx] - 4), max(1, row_h - 4))
            )
        except Exception as e:
            logger.debug(f"editor component layout 失败: {e}")
            return
        self._editor_component.set_bounds_internal(
            cx + 2, row_y + 2, self._editor_component.width, self._editor_component.height
        )

    def _render_editor(self: "VirtualTableHost", context: IGraphicsContext, cx: float, row_y: float, col_width: float, row_height: float):
        """渲染单元格编辑器（使用现有 Input/Select 组件）"""
        if self._editing_cell is None:
            return

        # 编辑框背景（表内容器表面 token）
        edit_bg = self._tokens()["bg"]
        context.draw_rectangle(Rect(cx, row_y, col_width, row_height), fill_color=edit_bg)

        # 编辑框边框（蓝色聚焦）
        border_color = theme_manager.current_theme.primary
        context.draw_rectangle(
            Rect(cx, row_y, col_width, row_height),
            fill_color=None,
            border_color=border_color,
            border_width=int(theme_manager.current_theme.line_width_bold),
        )

        # 编辑器组件已在 layout() 阶段布局/定位，render 只 paint（VT16）
        if self._editor_component is not None:
            # 裁剪区域
            context.save_clip()
            context.clip_rect(cx, row_y, col_width, row_height)
            try:
                self._editor_component.paint(context)
            except Exception as e:
                logger.debug(f"editor component render 失败: {e}")
            context.restore_clip()

        # 校验错误提示
        if self._edit_error:
            error_size = int(resolve_component_tokens("Table", self._size)["edit_error_font_size"])
            error_font = Font(size=error_size)
            error_color = theme_manager.current_theme.error
            # 文案槽高跟随字号（12），贴单元格底部；不越出编辑行
            error_h = float(error_size)
            error_rect = Rect(cx + 2, row_y + max(0.0, row_height - error_h - 2), col_width - 4, error_h)
            context.draw_text(self._edit_error, error_rect, error_font, error_color)

    # ===== 键盘导航 =====

    def _render_editor_overlay(self: "VirtualTableHost", context: IGraphicsContext, col_widths: List[float]):
        """渲染编辑器覆盖层（列坐标统一走 _col_x_start，VT5）"""
        if self._editing_cell is None:
            return
        row_idx, col_idx = self._editing_cell
        if col_idx < 0 or col_idx >= len(col_widths):
            return

        cx = self._col_x_start(col_idx, col_widths)
        row_y = self._header_height + self._get_row_y_position(row_idx) - self.scroll_offset
        row_h = self._get_row_height_at(row_idx)

        self._render_editor(context, cx, row_y, col_widths[col_idx], row_h)
