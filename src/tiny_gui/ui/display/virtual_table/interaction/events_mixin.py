"""事件处理 mixin for VirtualTable"""

from typing import TYPE_CHECKING, Any, Callable, List, Optional, Tuple

from .....core.logger import logger
from .....platform.window import CursorType
from ....command import Command, CommandSet
from ....enums import TableCellType

if TYPE_CHECKING:
    from ....navigation.menu import MenuItem
    from ....overlay import OverlayHandle
    from .._typing import VirtualTableHost


class VirtualTableEventsMixin:
    """事件处理 mixin for VirtualTable"""

    # 宿主属性类型声明：可空状态由运行时赋值决定
    _context_menu: Optional["OverlayHandle"]
    _drag_pending_col: Optional[int]
    _dragging_col_idx: Optional[int]
    _focused_cell: Optional[Tuple[int, int]]
    _hovered_divider: Optional[int]
    _resize_col_idx: Optional[int]
    _tooltip_hovered_cell: Optional[Tuple[int, int]]
    scroll_offset: float

    @property
    def on_row_click(self: "VirtualTableHost") -> Optional[Callable]:
        return self._on_row_click

    @on_row_click.setter
    def on_row_click(self: "VirtualTableHost", value: Optional[Callable]):
        self._on_row_click = value

    @property
    def on_cell_click(self: "VirtualTableHost") -> Optional[Callable]:
        return self._on_cell_click

    @on_cell_click.setter
    def on_cell_click(self: "VirtualTableHost", value: Optional[Callable]):
        self._on_cell_click = value

    @property
    def on_cell_edit(self: "VirtualTableHost") -> Optional[Callable]:
        return self._on_cell_edit

    @on_cell_edit.setter
    def on_cell_edit(self: "VirtualTableHost", value: Optional[Callable]):
        self._on_cell_edit = value

    @property
    def on_cell_double_click(self: "VirtualTableHost") -> Optional[Callable]:
        return self._on_cell_double_click

    @on_cell_double_click.setter
    def on_cell_double_click(self: "VirtualTableHost", value: Optional[Callable]):
        self._on_cell_double_click = value

    @property
    def on_row_double_click(self: "VirtualTableHost") -> Optional[Callable]:
        return self._on_row_double_click

    @on_row_double_click.setter
    def on_row_double_click(self: "VirtualTableHost", value: Optional[Callable]):
        self._on_row_double_click = value

    def _state_blocking(self: "VirtualTableHost") -> bool:
        """loading / error 期间阻断行级交互（hover / 点击 / 滚轮 / 选择）。

        状态视图（Spin / Alert）自身仍可交互（重试按钮），由命中测试优先返回；
        本闸门只拦截表格自绘的行 / 表头交互逻辑。
        """
        return bool(self._loading or self._error)

    def _reset_state_interaction(self: "VirtualTableHost") -> None:
        """进入阻断态时清空瞬时交互锚点并把光标恢复为箭头。"""
        self._hovered_row = -1
        self._hovered_col = -1
        self._hovered_divider = None
        self.set_cursor(CursorType.ARROW)

    def _handle_mouse_move(self: Any, event):
        if not hasattr(event, "mouse") or not event.mouse:
            return
        local_x, local_y = event.local_x, event.local_y

        # loading / error 期间不接受行 / 表头 hover，光标恢复箭头
        if self._state_blocking():
            if (
                self._hovered_row != -1
                or self._hovered_col != -1
                or self._hovered_divider is not None
            ):
                self._hovered_row = -1
                self._hovered_col = -1
                self._hovered_divider = None
                self.request_repaint()
            self.set_cursor(CursorType.ARROW)
            return

        # 处理列宽拖拽调整
        if self._resize_col_idx is not None:
            delta = local_x - self._resize_start_x
            new_width = max(40, self._resize_start_width + delta)
            col_key = self._columns[self._resize_col_idx].key
            self._manual_widths[col_key] = new_width
            self._invalidate_col_widths()
            self.request_layout()
            self.request_repaint()
            return

        # 处理列拖拽排序：拖动中实时将列移动到光标命中的位置
        if self._dragging_col_idx is not None:
            target = self._get_col_at(local_x)
            if 0 <= target < len(self._columns) and target != self._dragging_col_idx:
                self.move_column(self._dragging_col_idx, target)
                self._dragging_col_idx = target
            return

        # 按下未确认：位移超过阈值则进入拖拽模式，并立即执行首次重排
        if self._drag_pending_col is not None:
            if (
                abs(local_x - self._drag_start_x) > self._DRAG_THRESHOLD
                or abs(local_y - self._drag_start_y) > self._DRAG_THRESHOLD
            ):
                self._dragging_col_idx = self._drag_pending_col
                self._drag_pending_col = None
                self.set_cursor(CursorType.MOVE)
                target = self._get_col_at(local_x)
                if 0 <= target < len(self._columns) and target != self._dragging_col_idx:
                    self.move_column(self._dragging_col_idx, target)
                    self._dragging_col_idx = target
                self.request_repaint()
                return

        old_hovered_row = self._hovered_row
        old_hovered_col = self._hovered_col
        old_divider = self._hovered_divider

        if local_y < self._header_height:
            self._hovered_row = -1
            # 检查表头列悬停和分割线悬停
            # 列坐标统一走 _col_x_starts（VT5）：冻结列固定、非冻结列随水平滚动；
            # hover 命中直接复用 _get_col_at，保证与点击 / tooltip / 编辑一致。
            col_widths = self._get_col_widths(self.width - self._v_scrollbar_width)
            starts = self._col_x_starts(col_widths)
            self._hovered_col = self._get_col_at(local_x)
            self._hovered_divider = None

            # 优先检查分割线（宽度 6 像素的检测区域）
            for i, w in enumerate(col_widths):
                divider_x = starts[i] + w
                if abs(local_x - divider_x) <= self._RESIZE_HIT_RADIUS and i < len(self._columns):
                    col = self._columns[i]
                    if col.resizable:
                        self._hovered_divider = i
                        break

            # 设置光标
            if self._hovered_divider is not None:
                self.set_cursor(CursorType.SIZE_WE)
            elif self._hovered_col >= 0:
                self.set_cursor(CursorType.HAND)
            else:
                self.set_cursor(CursorType.ARROW)

            # 表头 tooltip：检查标题省略号 tooltip（由 _check_header_tooltip_needed 管理显示/隐藏生命周期）
            self._tooltip_hovered_cell = None  # 进入表头区域，清除数据单元格 tooltip 缓存
            self._check_header_tooltip_needed(local_x)
        else:
            self._hovered_col = -1
            self._hovered_divider = None
            row_idx = self._get_row_idx_at_y(local_y)
            total = self._get_total_row_count()
            if 0 <= row_idx < total:
                self._hovered_row = row_idx
                # 检查是否需要显示 tooltip
                self._check_tooltip_needed(row_idx, local_x, local_y)
            else:
                self._hovered_row = -1
                self._hide_tooltip()
            self.set_cursor(CursorType.ARROW)

        if (
            self._hovered_row != old_hovered_row
            or self._hovered_col != old_hovered_col
            or self._hovered_divider != old_divider
        ):
            self.request_repaint()

    def _handle_mouse_leave(self: Any, event):
        # 未确认的拖拽在移出组件时取消（拖拽中的状态由鼠标捕获继续驱动）
        if self._drag_pending_col is not None:
            self._drag_pending_col = None
            window = self.get_root_window()
            if window:
                window.focus_manager.release_mouse_capture(self)
        if self._hovered_row != -1 or self._hovered_col != -1 or self._hovered_divider is not None:
            self._hovered_row = -1
            self._hovered_col = -1
            self._hovered_divider = None
            self.set_cursor(CursorType.ARROW)
            self._hide_tooltip()
            self._hide_header_tooltip()
            self.request_repaint()

    def _handle_mouse_down(self: Any, event):
        if not hasattr(event, "mouse") or not event.mouse:
            return
        # 基类 disabled 语义：禁用后不得选中 / 编辑 / 排序 / 拖拽列（红线 12）
        if self.disabled:
            return

        # loading / error 期间行级点击 / 选择 / 编辑 / 排序 / 拖拽全部不生效
        if self._state_blocking():
            return

        # 编辑模式下：点击编辑器区域由 Input 自身处理；点击别处先提交再走选择 /
        # 表头排序 / 列宽拖拽，避免编辑态悬挂（VT11）。
        if self._editing_cell is not None:
            if getattr(event, "target", None) is self._editor_component:
                return
            self._commit_edit()

        local_x, local_y = event.local_x, event.local_y

        # 检查是否点击在分割线上（开始拖拽调整列宽）
        if local_y < self._header_height and self._hovered_divider is not None:
            col_idx = self._hovered_divider
            col_widths = self._get_col_widths(self.width - self._v_scrollbar_width)
            self._resize_col_idx = col_idx
            self._resize_start_x = local_x
            self._resize_start_width = col_widths[col_idx]
            # 捕获鼠标，确保拖拽过程中（即使移出组件边界）仍能接收事件
            window = self.get_root_window()
            if window:
                window.focus_manager.request_mouse_capture(self)
            return

        clicked_col = self._get_col_at(local_x)

        if local_y < self._header_height:
            # 表头点击 - 排序 / 全选复选框 / 列拖拽
            if clicked_col >= 0 and clicked_col < len(self._columns):
                col = self._columns[clicked_col]
                if self._is_row_series_column(col):
                    config = self._row_series_number
                    if (
                        config is not None
                        and config.selection_type == "checkbox"
                        and config.header_type == "checkbox"
                    ):
                        self._toggle_select_all()
                    return
                if self._is_selection_column(col):
                    self._toggle_select_all()
                    return
                if col.cell_type == TableCellType.CHECKBOX:
                    self._toggle_checkbox_all(col)
                    return
                if col.draggable:
                    # 拖拽与排序延迟判定：按下仅记录起点并捕获鼠标，
                    # 移动超过阈值进入拖拽，否则 mouse up 时视为点击触发排序
                    self._drag_pending_col = clicked_col
                    self._drag_start_x = local_x
                    self._drag_start_y = local_y
                    window = self.get_root_window()
                    if window:
                        window.focus_manager.request_mouse_capture(self)
                    return
                if col.sorter:
                    self._toggle_sort(col.key)
            return

        row_idx = self._get_row_idx_at_y(local_y)
        total = self._get_total_row_count()
        if row_idx < 0 or row_idx >= total:
            return

        clicked_row_data = self._get_row_data(row_idx)
        if clicked_row_data is None:
            return

        # row_selection 选择列：切换行选择并消费点击
        if clicked_col >= 0 and clicked_col < len(self._columns) and self._is_selection_column(
            self._columns[clicked_col]
        ):
            self._toggle_row_selection(row_idx)
            self.request_repaint()
            return

        # row_series_number 选择模式：点击行号区域切换行选择并消费点击
        if clicked_col >= 0 and clicked_col < len(self._columns) and self._is_row_series_column(
            self._columns[clicked_col]
        ):
            config = self._row_series_number
            if config is not None and config.selection_type:
                self._toggle_row_selection(row_idx)
                self.request_repaint()
            return

        # 展开行：首列左侧三角热区切换（与渲染共用 _expand_caret_geometry，
        # 首列水平滚出视口后热区同步消失）
        if getattr(self, "_expandable", False) and getattr(self, "_expand_on_row_click", True):
            geometry = self._expand_caret_geometry()
            if geometry is not None and geometry[1] <= local_x < geometry[2]:
                self.toggle_row_expand_at(row_idx)
                event.stop_propagation()
                return

        # on_row 行事件（AntD 风格：返回 {"on_click": fn, ...}）
        row_handlers = self._row_event_handlers(clicked_row_data, row_idx)
        if "on_click" in row_handlers:
            try:
                row_handlers["on_click"](event)
            except Exception:
                logger.exception("Table 行 on_click 回调异常 (row=%s)", row_idx)

        # 设置焦点单元格
        if clicked_col >= 0:
            self._focused_cell = (row_idx, clicked_col)

        # 单元格点击回调
        if clicked_col >= 0 and self._on_cell_click:
            cell_value = self.get_cell_value(clicked_col, row_idx)
            self._on_cell_click(row_idx, clicked_col, cell_value)

        # 行点击回调
        row_data = self._get_row_data(row_idx)
        if row_data is not None and self._on_row_click:
            self._on_row_click(row_idx, row_data)

        # checkbox/radio 点击切换
        if clicked_col >= 0:
            col = self._columns[clicked_col]
            cell_type = col.cell_type
            if cell_type == TableCellType.CHECKBOX:
                row_data = self._get_row_data(row_idx)
                if row_data is not None:
                    current = row_data.get(col.data_index, False)
                    new_val = not current if isinstance(current, bool) else True
                    self.set_cell_value(clicked_col, row_idx, new_val)
                    # 添加编辑历史（用于撤销/重做），并清空 redo 栈
                    data_idx = self._resolve_row_index(row_idx)
                    self._edit_history.append(
                        {
                            "row_key": self._get_row_key(data_idx),
                            "col_key": col.key,
                            "old_value": current,
                            "new_value": new_val,
                        }
                    )
                    self._redo_history.clear()
                    self.request_repaint()
            elif cell_type == TableCellType.RADIO:
                row_data = self._get_row_data(row_idx)
                if row_data is not None:
                    # 同一列的 radio 互斥：清除同列其他行的选中（作为单个原子编辑动作记录）。
                    # 直接改数据并统一失效缓存，避免逐格 set_cell_value（20 万行约 1.2s）。
                    field = col.data_index
                    clicked_data_idx = self._resolve_row_index(row_idx)
                    batch_entries = []
                    changed_rows = []
                    tree_active = bool(getattr(self, "_tree_active", False))
                    use_direct = (
                        not tree_active
                        and self._row_builder is None
                        and self._sorted_indices is None
                        and self._get_total_row_count() == len(self._data)
                    )
                    if use_direct:
                        row_key_col = self._row_key
                        for data_idx, rd in enumerate(self._data):
                            if data_idx == clicked_data_idx:
                                continue
                            if rd is not None and rd.get(field):
                                old_val = rd[field]
                                rd[field] = False
                                batch_entries.append(
                                    {
                                        "row_key": rd.get(row_key_col) if row_key_col else data_idx,
                                        "col_key": col.key,
                                        "old_value": old_val,
                                        "new_value": False,
                                    }
                                )
                                changed_rows.append(data_idx)
                    else:
                        for i in range(self._get_total_row_count()):
                            if i == row_idx:
                                continue
                            rd = self._get_row_data(i)
                            if rd is not None and rd.get(field):
                                old_val = rd[field]
                                if self._data or tree_active:
                                    rd[field] = False
                                cleared_data_idx = self._resolve_row_index(i)
                                batch_entries.append(
                                    {
                                        "row_key": self._get_row_key(cleared_data_idx),
                                        "col_key": col.key,
                                        "old_value": old_val,
                                        "new_value": False,
                                    }
                                )
                                changed_rows.append(i)
                    clicked_old = row_data.get(field)
                    if self._data or tree_active:
                        row_data[field] = True
                    batch_entries.append(
                        {
                            "row_key": self._get_row_key(clicked_data_idx),
                            "col_key": col.key,
                            "old_value": False,
                            "new_value": True,
                        }
                    )
                    changed_rows.append(row_idx)
                    if col.key in self._checkbox_counts_cache:
                        count_delta = (1 if not bool(clicked_old) else 0) - sum(
                            1 for entry in batch_entries[:-1] if bool(entry["old_value"])
                        )
                        if count_delta:
                            ck, tt = self._checkbox_counts_cache[col.key]
                            self._checkbox_counts_cache[col.key] = (max(0, ck + count_delta), tt)
                    if batch_entries:
                        self._edit_history.append({"batch": batch_entries})
                        self._redo_history.clear()
                    # 排序状态下显示行与数据行不一致：脏行索引不可靠，整体失效兜底
                    identity_rows = (
                        not tree_active and self._sorted_indices is None
                    )
                    self._invalidate_content_cache()
                    if identity_rows:
                        self._invalidate_row_heights_rows(changed_rows)
                    else:
                        self._invalidate_row_heights()
                    self.request_layout()
                    self.request_repaint()

    def _handle_mouse_up(self: Any, event):
        if self._resize_col_idx is not None:
            self._resize_col_idx = None
            self.set_cursor(CursorType.ARROW)
            # 释放鼠标捕获
            window = self.get_root_window()
            if window:
                window.focus_manager.release_mouse_capture(self)
            self.request_repaint()

        # 列拖拽结束（拖拽过程中已实时重排）
        if self._dragging_col_idx is not None:
            self._dragging_col_idx = None
            self.set_cursor(CursorType.ARROW)
            window = self.get_root_window()
            if window:
                window.focus_manager.release_mouse_capture(self)
            self.request_repaint()
            return

        # 按下后未发生拖拽 → 普通点击，触发列排序
        if self._drag_pending_col is not None:
            pending = self._drag_pending_col
            self._drag_pending_col = None
            window = self.get_root_window()
            if window:
                window.focus_manager.release_mouse_capture(self)
            col = self._columns[pending]
            if col.sorter:
                self._toggle_sort(col.key)
            return

    def _handle_double_click(self: Any, event):
        """双击进入编辑模式"""
        if not hasattr(event, "mouse") or not event.mouse or self.disabled:
            return
        if self._state_blocking():
            return
        local_x, local_y = event.local_x, event.local_y

        if local_y < self._header_height:
            return

        # 使用统一的列命中方法（考虑水平滚动偏移，相对坐标基准）
        clicked_col = self._get_col_at(local_x)

        if clicked_col < 0 or clicked_col >= len(self._columns):
            return

        row_idx = self._get_row_idx_at_y(local_y)
        total = self._get_total_row_count()
        if row_idx < 0 or row_idx >= total:
            return

        row_data = self._get_row_data(row_idx)
        col = self._columns[clicked_col]

        if self._on_cell_double_click is not None:
            cell_value = self.get_cell_value(clicked_col, row_idx)
            try:
                self._on_cell_double_click(row_idx, clicked_col, cell_value)
            except Exception:
                logger.exception("Table 单元格双击回调异常 (row=%s, col=%s)", row_idx, clicked_col)
        if self._on_row_double_click is not None and row_data is not None:
            try:
                self._on_row_double_click(row_idx, row_data)
            except Exception:
                logger.exception("Table 行双击回调异常 (row=%s)", row_idx)

        if not col.editable:
            return

        if row_data is not None:
            handlers = self._row_event_handlers(row_data, row_idx)
            if "on_double_click" in handlers:
                try:
                    handlers["on_double_click"](event)
                except Exception:
                    logger.exception("Table 行 on_double_click 回调异常 (row=%s)", row_idx)

        self._start_editing(row_idx, clicked_col)

    def _handle_key_down(self: Any, event):
        """键盘事件处理：编辑、导航、复制粘贴、撤销重做"""
        if not hasattr(event, "key") or not event.key or self.disabled:
            return
        # loading / error 期间键盘导航 / 编辑入口 / 选择同样不生效
        if self._state_blocking():
            return

        key = event.key.key_name.lower()
        ctrl = event.key.ctrl

        # Enter 由子编辑器（Input.on_submit → _commit_edit）触发时，同一 KEY_DOWN
        # 会继续冒泡到表格。此刻 _editing_cell 已被清空，导航分支的「Enter 进入编辑」
        # 会把编辑器立刻重开（可无限循环），故来自子组件的 Enter 直接消费掉。
        # Escape / F2 / 方向键等仍按原路径处理；外部直接调用（事件无 target）不受影响。
        if key == "enter" and getattr(event, "target", self) is not self:
            return

        # 编辑模式下的键盘处理
        if self._editing_cell is not None:
            self._handle_edit_key(event, key, ctrl)
            return

        # 全局快捷键
        if ctrl and key == "z" and not event.key.shift:
            self.undo_edit()
            return
        if ctrl and key in ("y", "z") and event.key.shift:
            self.redo_edit()
            return
        if ctrl and key == "c":
            self._copy_selection()
            return
        if ctrl and key == "v":
            self._paste_clipboard()
            return

        # 键盘导航
        if self._keyboard_navigation_enabled and self._focused_cell is not None:
            self._handle_navigation_key(event, key)

    def _handle_edit_key(self: "VirtualTableHost", event, key: str, ctrl: bool):
        """编辑模式下的键盘处理 - 编辑器通过焦点自然接收事件"""
        if key == "escape":
            self._cancel_edit()
        elif key == "enter":
            # 回车提交（Input 的 on_submit 已触发 _commit_edit，此处防御）
            self._commit_edit()
        # 其他键由焦点 Input 自然接收，无需手动转发

    def _handle_navigation_key(self: "VirtualTableHost", event, key: str):
        """键盘导航：方向键移动焦点"""
        if self._focused_cell is None:  # 防御：调用方已判空，此处保证类型收窄
            return
        row, col = self._focused_cell
        total_rows = self._get_total_row_count()
        total_cols = len(self._columns)
        if total_rows == 0 or total_cols == 0:
            # 空表 / 无列时不产生负行索引（VT12）
            self._focused_cell = None
            return

        if key in ("arrowup", "up"):
            row = max(0, row - 1)
        elif key in ("arrowdown", "down"):
            row = min(total_rows - 1, row + 1)
        elif key in ("arrowleft", "left"):
            col = self._next_visible_col(col, -1)
        elif key in ("arrowright", "right"):
            col = self._next_visible_col(col, 1)
        elif key == "enter":
            # Enter 进入编辑
            if col < total_cols and self._columns[col].editable:
                self._start_editing(row, col)
                return
        elif key == " " or key == "space":
            # Space 切换行选择
            if self._row_selection is not None:
                self._toggle_row_selection(row)
                self.request_repaint()
            return
        elif key == "f2":
            # F2 进入编辑
            if col < total_cols and self._columns[col].editable:
                self._start_editing(row, col)
            return
        else:
            return

        self._focused_cell = (row, col)

        # 滚动到焦点单元格
        self.scroll_to_row(row)

        self.request_repaint()

    def _next_visible_col(self: "VirtualTableHost", col: int, direction: int) -> int:
        """从当前列沿 direction 方向查找下一个可见列（跳过隐藏列）"""
        total = len(self._columns)
        c = col + direction
        while 0 <= c < total:
            if self._columns[c].visible:
                return c
            c += direction
        return col  # 未找到可见列，保持原位

    # ===== 右键菜单 =====

    def _build_context_menu_commands(self: "VirtualTableHost") -> CommandSet:
        """右键菜单命令集（状态在菜单打开时快照）。"""
        return CommandSet(
            [
                Command("copy", "复制", self._copy_selection, shortcut="Ctrl+C"),
                Command("paste", "粘贴", self._paste_clipboard, shortcut="Ctrl+V"),
                Command(
                    "edit",
                    "编辑",
                    self._edit_focused_cell,
                    shortcut="F2",
                    enabled=self._can_edit_focused,
                ),
                Command("undo", "撤销", self.undo_edit, shortcut="Ctrl+Z"),
                Command("redo", "重做", self.redo_edit, shortcut="Ctrl+Y"),
            ]
        )

    def _can_edit_focused(self: "VirtualTableHost") -> bool:
        if self._focused_cell is None:
            return False
        _, col = self._focused_cell
        return 0 <= col < len(self._columns) and self._columns[col].editable

    def _edit_focused_cell(self: "VirtualTableHost"):
        if self._focused_cell is None or not self._can_edit_focused():
            return
        row, col = self._focused_cell
        self._start_editing(row, col)

    def _build_context_menu_items(self: "VirtualTableHost") -> List["MenuItem"]:
        """右键菜单项（统一 ContextMenu 数据模型）。"""
        from ....navigation.menu import MenuItem

        return [MenuItem.from_command(command) for command in self._build_context_menu_commands()]

    def _handle_right_click(self: Any, event):
        """右键点击显示上下文菜单（window.context_menu 统一入口）"""
        if not hasattr(event, "mouse") or not event.mouse:
            return
        if self.disabled:
            return
        if self._state_blocking():
            return
        if self._editing_cell is not None:
            # 菜单的 paste/undo/redo/edit 会直接改数据与历史栈，绕过尚未提交的
            # _editing_value（VT18）：先提交；校验未通过则不放行菜单。
            self._commit_edit()
            if self._editing_cell is not None:
                return
        local_x, local_y = event.local_x, event.local_y

        if local_y < self._header_height:
            return

        # 使用统一的列命中方法（考虑水平滚动偏移，相对坐标基准）
        clicked_col = self._get_col_at(local_x)

        row_idx = self._get_row_idx_at_y(local_y)
        total = self._get_total_row_count()
        if row_idx < 0 or row_idx >= total:
            return

        window = self.get_root_window()
        if window is None:
            # 未挂载（测试 / 预挂载）：没有浮层宿主，无法打开菜单
            return

        self._focused_cell = (row_idx, max(0, clicked_col))
        self.request_repaint()
        from ....navigation.menu import MenuItem

        commands = self._build_context_menu_commands()

        def _on_select(info: dict) -> None:
            commands.execute(info["key"])

        self._context_menu = window.context_menu.show(
            [MenuItem.from_command(command) for command in commands],
            x=float(event.mouse.x),
            y=float(event.mouse.y),
            on_select=_on_select,
            on_close=self._on_context_menu_closed,
            owner=self,
        )

    def _on_context_menu_closed(self: "VirtualTableHost"):
        self._context_menu = None

    def close_context_menu(self: "VirtualTableHost"):
        """关闭右键菜单（外点 / 滚动 / 数据变化 / 卸载时调用）"""
        handle = self._context_menu
        if handle is None:
            return
        self._context_menu = None
        handle.close()

    def _on_viewport_changed(self: "VirtualTableHost"):
        """视口 / 数据变化统一清理交互锚点（VT15）。

        滚轮、滚动条拖动、排序、数据替换、列拖拽都会让「记住的坐标」
        指向别的行/列：hover、tooltip 锚点、右键菜单必须一起失效，否则
        菜单 action 会作用于滚动前的旧行，tooltip 锚点也停在旧单元格。
        """
        self._hovered_row = -1
        self._hovered_col = -1
        self._hovered_divider = None
        self._tooltip_hovered_cell = None
        self._header_tooltip_col = -1
        self._hide_tooltip()
        self._hide_header_tooltip()
        self.close_context_menu()
        # VT16：编辑器 / render 列 / 展开详情组件的位置都在 layout 阶段计算，
        # 视口变化后必须重跑 layout 才能跟随；只重绘会让它们停在旧坐标并被裁剪掉。
        if (
            self._editing_cell is not None
            or self._expand_components
            or any(col.render is not None for col in self._columns)
        ):
            self.request_layout()
        self.request_repaint()

    # ===== 复制粘贴 =====

    def _handle_mouse_wheel(self: Any, event):
        if self._state_blocking():
            # loading / error 期间滚轮不生效（body 无滚动语义）：消费事件避免穿透
            if hasattr(event, "mouse") and event.mouse:
                event.stop_propagation()
                return True
            return False
        if hasattr(event, "mouse") and event.mouse:
            delta = getattr(event.mouse, "wheel_delta", 0)
            h_delta = getattr(event.mouse, "wheel_delta_horizontal", 0)
            shift_pressed = event.mouse.shift

            if delta != 0 or h_delta != 0:
                changed = False

                # 1. 垂直滚轮（或 Shift+垂直 → 水平滚动）
                if delta != 0:
                    scroll_distance = int(delta / 120 * self._WHEEL_STEP)
                    if shift_pressed and self._h_max_scroll > 0:
                        new_offset = max(0, min(self._h_scroll_offset - scroll_distance, self._h_max_scroll))
                        if new_offset != self._h_scroll_offset:
                            self._h_scroll_offset = new_offset
                            changed = True
                    else:
                        new_offset = max(0, min(self.scroll_offset - scroll_distance, self.max_scroll))
                        if new_offset != self.scroll_offset:
                            self.scroll_offset = new_offset
                            changed = True

                # 2. 水平滚轮（或 Shift+水平 → 垂直滚动）
                if h_delta != 0:
                    h_scroll_distance = int(h_delta / 120 * self._WHEEL_STEP)
                    if shift_pressed and self.max_scroll > 0:
                        # Shift+水平滚轮 → 垂直滚动
                        new_offset = max(0, min(self.scroll_offset + h_scroll_distance, self.max_scroll))
                        if new_offset != self.scroll_offset:
                            self.scroll_offset = new_offset
                            changed = True
                    elif self._h_max_scroll > 0:
                        # 纯水平滚动（tilt wheel / 触控板水平手势）
                        new_offset = max(0, min(self._h_scroll_offset + h_scroll_distance, self._h_max_scroll))
                        if new_offset != self._h_scroll_offset:
                            self._h_scroll_offset = new_offset
                            changed = True

                if changed:
                    self._update_scroll_thumbs()
                    self._on_viewport_changed()  # VT15：hover / tooltip / 右键菜单失效
                    event.stop_propagation()
                    return True
        return False

    def _update_scroll_thumbs(self: "VirtualTableHost"):
        """轻量级更新滚动条滑块位置（避免 request_layout 的开销）"""
        if self.scrollbar and self.max_scroll > 0:
            viewport_body_height = (
                self.height
                - self._header_height
                - self._h_scrollbar_height
                - self._summary_height
            )
            self.scrollbar.update_scroll_state(
                self.scroll_offset, self.max_scroll, viewport_body_height, self._content_size
            )
        if self._h_scrollbar and self._h_max_scroll > 0:
            viewport_width = self.width - self._v_scrollbar_width
            col_widths = self._get_col_widths(viewport_width)
            total_cols_width = sum(col_widths)
            self._h_scrollbar.update_scroll_state(
                self._h_scroll_offset,
                self._h_max_scroll,
                viewport_width,
                total_cols_width,
            )

    def _on_scrollbar_scroll(self: "VirtualTableHost", offset: int):
        self.scroll_offset = offset
        if self.scrollbar:
            self.scrollbar.notify_scroll_active()
        self._update_scroll_thumbs()
        self._on_viewport_changed()  # VT15

    def _on_h_scrollbar_scroll(self: Any, offset: int):
        """水平滚动条回调"""
        self._h_scroll_offset = offset
        if self._h_scrollbar:
            self._h_scrollbar.notify_scroll_active()
        self._update_scroll_thumbs()
        self._on_viewport_changed()  # VT15

    # ===== 布局 =====

    def find_component_at(self: "VirtualTableHost", x: float, y: float):
        if not self.visible or not self.contains_point(x, y):
            return None

        # loading / error 状态视图优先命中共。区域外（表头 / 滚动条）仍返回自身，
        # 阻断行级命中；状态视图内部的「重试」按钮照常可点。
        state_view = self._state_view
        if state_view is not None and state_view.visible:
            child_x = x - state_view.offset_x
            child_y = y - state_view.offset_y
            result = state_view.find_component_at(child_x, child_y)
            if result:
                return result
            return self

        if self.scrollbar and self.scrollbar.visible and self.max_scroll > 0:
            child_x = x - self.scrollbar.offset_x
            child_y = y - self.scrollbar.offset_y
            result = self.scrollbar.find_component_at(child_x, child_y)
            if result:
                return result

        # 水平滚动条
        if self._h_scrollbar and self._h_scrollbar.visible and self._h_max_scroll > 0:
            child_x = x - self._h_scrollbar.offset_x
            child_y = y - self._h_scrollbar.offset_y
            result = self._h_scrollbar.find_component_at(child_x, child_y)
            if result:
                return result

        # 编辑模式下，编辑器组件的点击事件由 Input 自身处理（光标定位等）
        if self._editing_cell is not None and self._editor_component is not None:
            # contains_point 使用局部坐标：转换到编辑器组件的局部坐标系
            editor_x = x - self._editor_component.offset_x
            editor_y = y - self._editor_component.offset_y
            if self._editor_component.contains_point(editor_x, editor_y):
                return self._editor_component

        # custom_render / 展开行子组件已作为表格子组件参与布局与绘制（VT16），
        # 命中测试必须同样下探，否则按钮 / 输入框收不到点击与 hover（P1）。
        result = self._find_body_child_at(x, y)
        if result:
            return result

        return self

    def _find_body_child_at(self: "VirtualTableHost", x: float, y: float):
        """按 body 裁剪区命中 custom_render / 展开行子组件（后加入者优先）。"""
        body = self._body_clip()
        children: List[Any] = []
        children.extend(self._expand_components.values())
        children.extend(self._custom_components.values())
        for child in reversed(children):
            if not getattr(child, "visible", False):
                continue
            # 区域守卫：子组件落在 body 裁剪区外时不可命中（与绘制同源）
            if child.offset_y + child.height <= body[1] or child.offset_y >= body[1] + body[3]:
                continue
            child_x = x - child.offset_x
            child_y = y - child.offset_y
            result = child.find_component_at(child_x, child_y)
            if result:
                return result
        return None

