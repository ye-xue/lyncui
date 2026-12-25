"""Table 组合场景回归测试基线（TODO VT0–VT18）

本文件固化 Table 只读代码审查中发现的缺陷，覆盖审查时单功能测试
触及不到的组合场景：筛选×排序、真实事件分发、冻结列×水平滚动、可见列区间、
带 summary 的 layout、动态行高×编辑、AUTO 列宽×编辑、Enter 提交事件链。

约定：每个 VT0-x 用例对应 TODO.md 中的一组复现；后续 VT1–VT18 的专项回归
追加在文件末尾对应小节，全部用例最终保持常绿。

``VT_FIXED`` 是整改进度表：某任务完成后把对应值置 True，``pending`` 生成的
``xfail(strict=True)`` 即失效，用例转为必须常绿。修复前全部为红（xfail）。
"""

import pytest

from lyncui.core.events import EventType, KeyEvent, MouseEvent, MouseInputEvent
from lyncui.ui import BoxConstraints
from lyncui.ui.display.virtual_table import Table, TableColumn
from lyncui.ui.enums import ScrollbarMode, TableColumnWidthMode

VT_FIXED = {
    "VT1": True,
    "VT2": True,
    "VT3": True,
    "VT4": True,
    "VT5": True,
    "VT6": True,
    "VT7": True,
    "VT8": True,  # VT1 的显示映射重建早退分支已失效行高；VT8 任务补齐完整失效链
    "VT9": True,
    "VT10": False,
    "VT11": False,
    "VT12": False,
    "VT13": False,
    "VT14": False,
    "VT15": False,
    "VT16": False,
    "VT17": False,
    "VT18": False,
}


def pending(vt):
    """缺陷未修复时标记 xfail(strict=True)，修复后用例必须真正通过。"""
    return pytest.mark.xfail(condition=not VT_FIXED[vt], reason=f"{vt} 待修复", strict=True)


def _cols(n, width=100, **kwargs):
    return [TableColumn(data_index=f"c{i}", title=f"c{i}", width=width, **kwargs) for i in range(n)]


def _rows(n, n_cols=1, value="x"):
    return [{f"c{i}": value for i in range(n_cols)} for _ in range(n)]


# ==================== VT0 · 8 组缺陷复现 ====================


class TestVT0Regressions:
    @pending("VT3")
    def test_vt0_2_wheel_event_registered_once(self):
        """VT3：真实事件分发下一次滚轮只走一格（40）"""
        t = Table(columns=_cols(3), data_source=_rows(100, 3), scrollbar_mode=ScrollbarMode.NEVER)
        t.layout(BoxConstraints.tight(500, 300))
        assert t.max_scroll > 40
        evt = MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(x=200, y=150, wheel_delta=-120))
        t.handle_event(evt)
        cb_count = len(
            [cb for cb in t._event_callbacks.get(EventType.MOUSE_WHEEL, []) if not getattr(cb, "_is_convenience_handler", False)]
        )
        assert cb_count == 1, f"MOUSE_WHEEL 回调数={cb_count}，期望 1"
        assert t.scroll_offset == 40, f"实际 scroll_offset={t.scroll_offset}，期望 40"

    @pending("VT5")
    def test_vt0_3_frozen_col_hit_after_horizontal_scroll(self):
        """VT5：水平滚动后点击冻结列区域应命中冻结列"""
        t = Table(columns=_cols(20), data_source=_rows(10, 20), frozen_col_count=1)
        t.layout(BoxConstraints.tight(500, 300))
        t._h_max_scroll = 1500
        t._h_scroll_offset = 60
        assert t._get_col_at(50) == 0, f"实际命中列={t._get_col_at(50)}，期望 0"

    @pending("VT6")
    def test_vt0_4_visible_col_range_uses_absolute_baseline(self):
        """VT6：水平偏移 500 时可见列区间应约为 (3, 11)（含 overscan=2）"""
        t = Table(
            columns=_cols(20), data_source=_rows(10, 20), overscan_count=2, scrollbar_mode=ScrollbarMode.NEVER
        )
        t.layout(BoxConstraints.tight(500, 300))
        t._h_max_scroll = 1500
        t._h_scroll_offset = 500
        widths = t._get_col_widths(500 - t._v_scrollbar_width)
        start, end = t._get_visible_col_range(widths)
        assert (start, end) == (3, 11), f"实际可见列区间={(start, end)}，期望 (3, 11)"

    @pending("VT7")
    def test_vt0_5_summary_height_counts_in_preferred_size(self):
        """VT7：带汇总行时不应凭空产生垂直滚动，3 行应全部可见"""
        t = Table(
            columns=_cols(1),
            data_source=_rows(3),
            summary={"height": 40, "cells": {}},
            scrollbar_mode=ScrollbarMode.NEVER,
        )
        t.layout(BoxConstraints.loose(500, 600))
        assert t.height == 204, f"实际 height={t.height}，期望 204（44+120+40）"
        assert t.max_scroll == 0, f"实际 max_scroll={t.max_scroll}，期望 0"
        assert t._get_visible_row_range() == (0, 2), f"实际可见行={t._get_visible_row_range()}"

    @pending("VT8")
    def test_vt0_6_dynamic_row_height_invalidated_by_edit(self):
        """VT8：依赖单元格内容的动态行高在写入后应重算"""
        t = Table(
            columns=_cols(1),
            data_source=[{"c0": "x"}],
            row_height_func=lambda r, i: 40.0 if r["c0"] == "x" else 100.0,
        )
        assert t._get_row_height_at(0) == 40.0
        t.set_cell_value(0, 0, "LONG")
        got = t._get_row_height_at(0)
        assert got == 100.0, f"编辑后行高={got}，期望 100.0"

    @pending("VT9")
    def test_vt0_7_auto_col_width_invalidated_by_edit(self):
        """VT9：AUTO 列内容变长后内容宽应重新估算"""
        col = TableColumn(data_index="c0", title="c0", width_mode=TableColumnWidthMode.AUTO)
        t = Table(columns=[col], data_source=[{"c0": "x"} for _ in range(5)])
        before = t._estimate_content_width(col)
        assert before == 60, f"初始内容宽={before}，期望 60"
        t.set_cell_value(0, 0, "A" * 200)
        after = t._estimate_content_width(col)
        assert after > before, f"编辑后内容宽={after}，编辑前={before}，期望增大"

    @pending("VT4")
    def test_vt0_8_enter_submit_does_not_reopen_editor(self):
        """VT4：编辑器 on_submit 后同一 KEY_DOWN 冒泡不应重开编辑器"""
        col = TableColumn(data_index="c0", title="c0", width=100, editable=True)
        t = Table(columns=[col], data_source=[{"c0": "x"}])
        t.layout(BoxConstraints.tight(300, 200))
        t._focused_cell = (0, 0)
        t._start_editing(0, 0)
        editor = t._editor_component
        t._commit_edit()
        assert t._editing_cell is None

        class _EnterBubble:
            key = KeyEvent(13)
            target = editor

            def stop_propagation(self):
                pass

        t._handle_key_down(_EnterBubble())
        assert t._editing_cell is None, f"Enter 冒泡后编辑器重开于 {t._editing_cell}"


# ==================== 排序映射（排序后编辑/选择/复制共用单一映射） ====================

class TestRowBuilderIdentityMapping:
    def test_row_builder_mode_keeps_identity_mapping(self):
        """懒构建模式下排序不可用，但不应改变恒等映射"""
        t = Table(columns=_cols(1), row_count=3, row_builder=lambda i: {"c0": i})
        assert t._get_total_row_count() == 3
        assert [t._get_row_data(i)["c0"] for i in range(3)] == [0, 1, 2]
        t._toggle_sort("c0")
        assert [t._get_row_data(i)["c0"] for i in range(3)] == [0, 1, 2]


# ==================== VT3 · 滚轮事件单注册 ====================


class TestVT3WheelSingleRegistration:
    @staticmethod
    def _table():
        t = Table(columns=_cols(3), data_source=_rows(100, 3), scrollbar_mode=ScrollbarMode.NEVER)
        t.layout(BoxConstraints.tight(500, 300))
        return t

    @staticmethod
    def _wheel(**kwargs):
        return MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(x=200, y=150, **kwargs))

    def test_vertical_wheel_advances_one_notch(self):
        t = self._table()
        callbacks = [
            cb
            for cb in t._event_callbacks.get(EventType.MOUSE_WHEEL, [])
            if not getattr(cb, "_is_convenience_handler", False)
        ]
        assert len(callbacks) == 1, f"MOUSE_WHEEL 回调数={len(callbacks)}，期望 1"
        t.handle_event(self._wheel(wheel_delta=-120))
        assert t.scroll_offset == 40, f"一次滚轮 scroll_offset={t.scroll_offset}，期望 40"

    def test_wrapper_hit_test_uses_window_coordinates(self):
        """基类包装器用窗口绝对坐标 hit_test，表格有绝对偏移时仍应滚动"""
        t = self._table()
        t.set_bounds_internal(100, 50, 500, 300)
        assert t.hit_test(200, 150)
        t.handle_event(self._wheel(wheel_delta=-120))
        assert t.scroll_offset == 40

    def test_shift_wheel_advances_one_notch_horizontally(self):
        t = self._table()
        t._h_max_scroll = 1000
        t.handle_event(self._wheel(wheel_delta=-120, shift=True))
        assert t._h_scroll_offset == 40, f"Shift+滚轮水平偏移={t._h_scroll_offset}，期望 40"

    def test_horizontal_wheel_advances_one_notch(self):
        t = self._table()
        t._h_max_scroll = 1000
        t.handle_event(self._wheel(wheel_delta_horizontal=120))
        assert t._h_scroll_offset == 40, f"水平滚轮偏移={t._h_scroll_offset}，期望 40"

    def test_scrollbar_drag_sets_offset_once(self):
        t = self._table()
        t._on_scrollbar_scroll(80)
        assert t.scroll_offset == 80


# ==================== VT4 · Enter 提交事件链 ====================


class _KeyEvt:
    def __init__(self, key_code, target):
        self.key = KeyEvent(key_code)
        self.target = target

    def stop_propagation(self):
        pass


def _editable_table():
    col = TableColumn(data_index="c0", title="c0", width=100, editable=True)
    t = Table(columns=[col], data_source=[{"c0": "x"}])
    t.layout(BoxConstraints.tight(300, 200))
    t._focused_cell = (0, 0)
    return t


class TestVT4EnterSubmitChain:
    def test_enter_from_editor_does_not_reopen(self):
        t = _editable_table()
        t._start_editing(0, 0)
        editor = t._editor_component
        t._editing_value = "y"
        t._commit_edit()
        assert t._data[0]["c0"] == "y"
        t._handle_key_down(_KeyEvt(13, editor))
        assert t._editing_cell is None

    def test_enter_from_table_still_opens_editor(self):
        """守卫只拦来自子编辑器的 Enter，表格自身的 Enter 导航不受影响"""
        t = _editable_table()
        t._handle_key_down(_KeyEvt(13, t))
        assert t._editing_cell == (0, 0)

    def test_escape_from_editor_still_cancels(self):
        t = _editable_table()
        t._start_editing(0, 0)
        editor = t._editor_component
        t._editing_value = "y"
        t._handle_key_down(_KeyEvt(27, editor))
        assert t._editing_cell is None
        assert t._data[0]["c0"] == "x", "Escape 不应提交编辑值"

    def test_f2_from_table_opens_editor(self):
        t = _editable_table()
        t._handle_key_down(_KeyEvt(113, t))
        assert t._editing_cell == (0, 0)


# ==================== VT5 · 冻结列坐标系统一 ====================


class _MoveEvt:
    def __init__(self, x, y):
        self.mouse = MouseEvent(x=x, y=y)
        self.local_x = x
        self.local_y = y


class TestVT5FrozenColumnCoordinates:
    @staticmethod
    def _table(frozen, offset, cols=6):
        t = Table(columns=_cols(cols), data_source=_rows(3, cols), frozen_col_count=frozen)
        t.layout(BoxConstraints.tight(500, 300))
        t._h_max_scroll = (cols - 3) * 100
        t._h_scroll_offset = offset
        return t

    @pytest.mark.parametrize("frozen", [0, 1, 2])
    @pytest.mark.parametrize("offset", [0, 60, 300])
    def test_frozen_columns_stay_at_fixed_x(self, frozen, offset):
        t = self._table(frozen, offset)
        widths = t._get_col_widths(500 - t._v_scrollbar_width)
        starts = t._col_x_starts(widths)
        for i in range(frozen):
            assert starts[i] == i * 100, f"frozen={frozen} offset={offset} 列{i} x={starts[i]}"
            assert t._get_col_at(starts[i] + 50) == i

    @pytest.mark.parametrize("frozen", [0, 1, 2])
    @pytest.mark.parametrize("offset", [0, 60, 300])
    def test_non_frozen_hit_matches_render_x(self, frozen, offset):
        t = self._table(frozen, offset)
        widths = t._get_col_widths(500 - t._v_scrollbar_width)
        starts = t._col_x_starts(widths)
        frozen_width = sum(widths[:frozen])
        for i in range(frozen, len(widths)):
            x = starts[i] + widths[i] / 2
            if x < frozen_width or not 0 <= x < 500:
                continue  # 被冻结列覆盖或不在视口内
            assert t._get_col_at(x) == i, f"frozen={frozen} offset={offset} x={x} 应命中列{i}"

    def test_header_hover_and_divider_use_same_coordinates(self, monkeypatch):
        t = self._table(1, 60)
        monkeypatch.setattr(t, "set_cursor", lambda cursor: None)
        monkeypatch.setattr(t, "_check_header_tooltip_needed", lambda x: None)
        # 冻结列中心 (50, 22)：命中冻结列 0
        t._handle_mouse_move(_MoveEvt(50, 22))
        assert t._hovered_col == 0, f"冻结列 hover 实际={t._hovered_col}"
        # 冻结列右边界 100：分割线热区命中列 0
        t._handle_mouse_move(_MoveEvt(100, 22))
        assert t._hovered_divider == 0, f"分割线热区实际={t._hovered_divider}"

    @pytest.mark.parametrize("col_idx", [0, 2])
    def test_editor_overlay_x_matches_col_x_start(self, monkeypatch, col_idx):
        t = self._table(1, 60)
        widths = t._get_col_widths(500 - t._v_scrollbar_width)
        captured = []
        monkeypatch.setattr(t, "_render_editor", lambda ctx, cx, y, w, h: captured.append(cx))
        t._editing_cell = (0, col_idx)
        t._render_editor_overlay(None, widths)
        assert captured == [t._col_x_start(col_idx, widths)], f"编辑器 cx 实际={captured}"


# ==================== VT6 · 可见列区间坐标基准 ====================


class TestVT6VisibleColRange:
    @staticmethod
    def _table(widths, h_offset, overscan=2, viewport=500, hidden=()):
        cols = []
        for i, w in enumerate(widths):
            cols.append(TableColumn(data_index=f"c{i}", title=f"c{i}", width=w, visible=i not in hidden))
        t = Table(
            columns=cols,
            data_source=[{f"c{i}": "x" for i in range(len(cols))}],
            overscan_count=overscan,
            scrollbar_mode=ScrollbarMode.NEVER,
        )
        t.layout(BoxConstraints.tight(viewport, 300))
        t._h_max_scroll = max(1, sum(widths) - viewport)
        t._h_scroll_offset = h_offset
        return t

    @staticmethod
    def _assert_covers_visible(t, widths, start, end, overscan, min_col=0):
        viewport = t.width - t._v_scrollbar_width
        starts = t._col_x_starts(widths)
        visible = {
            i
            for i, w in enumerate(widths)
            if i >= min_col and w > 0 and starts[i] < viewport and starts[i] + w > 0
        }
        rendered = set(range(start, end + 1))
        assert visible <= rendered, f"可见列 {sorted(visible)} 未被渲染区间 {(start, end)} 覆盖"
        assert start >= max(0, min(visible) - overscan), f"起点 {start} 超出 overscan"
        assert end <= min(len(widths) - 1, max(visible) + overscan), f"终点 {end} 超出 overscan"

    @pytest.mark.parametrize("h_offset", [0, 1, 500, 1000, 1500])
    def test_uniform_columns_all_offsets(self, h_offset):
        widths = [100] * 20
        t = self._table(widths, h_offset)
        start, end = t._get_visible_col_range(t._get_col_widths(500))
        if h_offset == 500:
            assert (start, end) == (3, 11), f"h_offset=500 实际={(start, end)}"
        self._assert_covers_visible(t, widths, start, end, 2)

    @pytest.mark.parametrize("h_offset", [0, 1, 100, 250])
    def test_varied_widths(self, h_offset):
        widths = [50, 150, 80, 200, 60, 140, 90, 110, 70, 180]
        t = self._table(widths, h_offset)
        cw = t._get_col_widths(500)
        start, end = t._get_visible_col_range(cw)
        self._assert_covers_visible(t, cw, start, end, 2)

    @pytest.mark.parametrize("h_offset", [0, 100, 600])
    def test_hidden_zero_width_columns(self, h_offset):
        widths = [100] * 12
        t = self._table(widths, h_offset, hidden=(1, 5))
        cw = t._get_col_widths(500)
        assert cw[1] == 0 and cw[5] == 0
        start, end = t._get_visible_col_range(cw)
        self._assert_covers_visible(t, cw, start, end, 2)

    def test_frozen_range_starts_after_frozen_columns(self):
        widths = [100] * 20
        t = Table(
            columns=_cols(20), data_source=_rows(3, 20), frozen_col_count=2, overscan_count=2
        )
        t.layout(BoxConstraints.tight(500, 300))
        t._h_max_scroll = 1500
        t._h_scroll_offset = 500
        start, end = t._get_visible_col_range(t._get_col_widths(500), min_col=2)
        assert start >= 2, f"冻结列渲染区间起点={start}，应不早于冻结列数"
        self._assert_covers_visible(t, widths, start, end, 2, min_col=2)


# ==================== VT7 · summary 高度计入首选尺寸 ====================


class TestVT7SummaryHeight:
    @staticmethod
    def _table(summary, cols=1, rows=3, **kwargs):
        t = Table(columns=_cols(cols), data_source=_rows(rows, cols), summary=summary, **kwargs)
        t.layout(BoxConstraints.loose(500, 600))
        return t

    @staticmethod
    def _assert_summary_not_overlapped(t):
        body_bottom = t._body_clip()[1] + t._body_clip()[3]
        h_sb_h = t._h_scrollbar.fixed_size if (t._h_scrollbar and t._h_max_scroll > 0) else 0
        summary_y = t.height - t._summary_height - h_sb_h
        assert body_bottom <= summary_y + 0.001, f"body 底={body_bottom} 越过汇总行顶={summary_y}"

    def test_no_summary_keeps_original_height(self):
        t = self._table(None, scrollbar_mode=ScrollbarMode.NEVER)
        assert t.height == 164
        assert t.max_scroll == 0

    def test_summary_without_horizontal_scrollbar(self):
        t = self._table({"height": 40, "cells": {}}, scrollbar_mode=ScrollbarMode.NEVER)
        assert t.height == 204
        assert t.max_scroll == 0
        assert t._get_visible_row_range() == (0, 2)
        self._assert_summary_not_overlapped(t)

    def test_summary_with_horizontal_scrollbar(self):
        t = self._table({"height": 40, "cells": {}}, cols=10)
        assert t._h_max_scroll > 0
        h_sb_h = t._h_scrollbar.fixed_size
        assert t.height == 204 + h_sb_h, f"实际 height={t.height}"
        assert t.max_scroll == 0, f"实际 max_scroll={t.max_scroll}"
        assert t._get_visible_row_range() == (0, 2)
        self._assert_summary_not_overlapped(t)

    def test_summary_with_dynamic_row_height(self):
        t = Table(
            columns=_cols(1),
            data_source=[{"c0": "x"} for _ in range(3)],
            summary={"height": 40, "cells": {}},
            row_height_func=lambda r, i: 30.0 + i * 10,
            scrollbar_mode=ScrollbarMode.NEVER,
        )
        t.layout(BoxConstraints.loose(500, 600))
        assert t.height == 44 + 120 + 40
        assert t.max_scroll == 0
        self._assert_summary_not_overlapped(t)


# ==================== VT8 · 编辑后动态行高缓存失效 ====================


class TestVT8DynamicRowHeightInvalidation:
    @staticmethod
    def _table(rows=3):
        col = TableColumn(data_index="c0", title="c0", width=100, editable=True)
        return Table(
            columns=[col],
            data_source=[{"c0": "x"} for _ in range(rows)],
            row_height_func=lambda r, i: 40.0 if r["c0"] == "x" else 100.0,
            scrollbar_mode=ScrollbarMode.NEVER,
            row_key=None,
        )

    @staticmethod
    def _relayout(t):
        # request_layout 只置脏标记（无窗口时不会自动跑下一帧），显式模拟下一帧
        t.layout(BoxConstraints.tight(500, 100))
        return t.max_scroll

    def test_single_cell_edit_updates_offsets_and_max_scroll(self):
        t = self._table()
        assert self._relayout(t) == 64
        t.set_cell_value(0, 0, "LONG")
        assert self._relayout(t) == 124, "内容变高后 max_scroll 应同步"
        assert t._get_row_height_at(0) == 100.0
        assert t._row_offsets_cache[1] == 100.0

    def test_batch_paste_invalidates_heights(self, monkeypatch):
        class _Clipboard:
            @staticmethod
            def get_text():
                return None

        class _System:
            clipboard = _Clipboard()

        monkeypatch.setattr("lyncui.platform.get_system", lambda: _System())
        t = self._table()
        assert self._relayout(t) == 64
        t._focused_cell = (0, 0)
        t._clipboard = "LONG\nLONG"
        t._paste_clipboard()
        assert self._relayout(t) == 184, "批量粘贴后内容总高应整体重算"
        assert t._get_row_height_at(0) == 100.0
        assert t._get_row_height_at(1) == 100.0

    def test_undo_redo_keep_heights_in_sync(self):
        t = self._table()
        assert self._relayout(t) == 64
        t._editing_cell = (0, 0)
        t._editing_value = "LONG"
        t._commit_edit()
        assert self._relayout(t) == 124
        t.undo_edit()
        assert self._relayout(t) == 64
        assert t._get_row_height_at(0) == 40.0
        t.redo_edit()
        assert self._relayout(t) == 124
        assert t._get_row_height_at(0) == 100.0


# ==================== VT9 · AUTO/MAX 列内容宽缓存失效 ====================


class TestVT9ContentWidthInvalidation:
    @staticmethod
    def _table(rows=5, **kwargs):
        col = TableColumn(data_index="c0", title="c0", width_mode=TableColumnWidthMode.AUTO, editable=True)
        t = Table(columns=[col], data_source=[{"c0": "x"} for _ in range(rows)], **kwargs)
        t.layout(BoxConstraints.tight(500, 300))
        return t

    @staticmethod
    def _width(t):
        return t._estimate_content_width(t._columns[0])

    def test_edit_recomputes_width(self):
        t = self._table()
        assert self._width(t) == 60
        t.set_cell_value(0, 0, "A" * 200)
        assert self._width(t) > 60

    def test_data_replacement_recomputes_width(self):
        t = self._table()
        assert self._width(t) == 60
        t.data_source = [{"c0": "A" * 200} for _ in range(5)]
        assert self._width(t) > 60

    def test_paste_recomputes_width(self, monkeypatch):
        class _Clipboard:
            @staticmethod
            def get_text():
                return None

        class _System:
            clipboard = _Clipboard()

        monkeypatch.setattr("lyncui.platform.get_system", lambda: _System())
        t = self._table()
        assert self._width(t) == 60
        t._focused_cell = (0, 0)
        t._clipboard = "A" * 200
        t._paste_clipboard()
        assert self._width(t) > 60

    def test_column_change_and_theme_change_clear_cache(self):
        t = self._table()
        self._width(t)
        assert t._col_content_width_cache
        version = t._content_version
        t.columns = [TableColumn(data_index="c0", title="c0", width_mode=TableColumnWidthMode.AUTO)]
        assert t._content_version > version
        assert not t._col_content_width_cache
        self._width(t)
        version = t._content_version
        t._on_theme_changed("light")
        assert t._content_version > version
        assert not t._col_content_width_cache

    def test_sampling_still_caps_at_40_rows(self, monkeypatch):
        t = self._table(rows=100)
        calls = []
        original = t._get_row_data

        def counting(i):
            calls.append(i)
            return original(i)

        monkeypatch.setattr(t, "_get_row_data", counting)
        t._col_content_width_cache.clear()
        t._col_content_sig = None
        self._width(t)
        assert len(calls) == 40, f"采样行数={len(calls)}，期望 40"


# ==================== VT10 · 批量粘贴原子撤销 ====================


def _use_internal_clipboard(monkeypatch):
    """让 _paste_clipboard 回退到组件内部 _clipboard（屏蔽系统剪贴板）"""

    class _Clipboard:
        @staticmethod
        def get_text():
            return None

        @staticmethod
        def set_text(text):
            return None

    class _System:
        clipboard = _Clipboard()

    monkeypatch.setattr("lyncui.platform.get_system", lambda: _System())


class TestVT10AtomicPasteUndo:
    @staticmethod
    def _table():
        cols = [TableColumn(data_index=f"c{i}", title=f"c{i}", width=80, editable=True) for i in range(3)]
        data = [{f"c{i}": f"r{r}c{i}" for i in range(3)} for r in range(4)]
        t = Table(columns=cols, data_source=data, row_key=None)
        t.layout(BoxConstraints.tight(500, 300))
        t._focused_cell = (0, 0)
        return t

    @staticmethod
    def _snapshot(t):
        return [dict(r) for r in t._data]

    @pytest.mark.parametrize(
        ("text", "expected"),
        [("A\tB\nC\tD", 4), ("A\tB\tC", 3), ("A\nB\nC", 3)],
    )
    def test_paste_is_one_undo_step(self, monkeypatch, text, expected):
        _use_internal_clipboard(monkeypatch)
        t = self._table()
        original = self._snapshot(t)
        t._clipboard = text
        t._paste_clipboard()
        pasted = self._snapshot(t)
        assert pasted != original
        assert len(t._edit_history) == 1, f"撤销历史条数={len(t._edit_history)}，期望 1"
        assert len(t._edit_history[0]["batch"]) == expected

        t.undo_edit()
        assert self._snapshot(t) == original, "一次 Ctrl+Z 应完整还原整次粘贴"
        assert len(t._edit_history) == 0
        t.redo_edit()
        assert self._snapshot(t) == pasted, "一次 Ctrl+Y 应完整重做整次粘贴"

    def test_single_cell_edit_history_format_compatible(self):
        t = self._table()
        t._editing_cell = (0, 0)
        t._editing_value = "NEW"
        t._commit_edit()
        assert len(t._edit_history) == 1
        assert "batch" not in t._edit_history[0]
        t.undo_edit()
        assert t._data[0]["c0"] == "r0c0"


# ==================== VT11 · 编辑态结束与重入防护 ====================


class TestVT11EditorReentry:
    @staticmethod
    def _table():
        cols = [TableColumn(data_index=f"c{i}", title=f"c{i}", width=80, editable=True) for i in range(3)]
        data = [{f"c{i}": f"v{i}" for i in range(3)}]
        t = Table(columns=cols, data_source=data, row_key=None)
        t.layout(BoxConstraints.tight(400, 200))
        return t

    @staticmethod
    def _editors(t):
        return [c for c in t._children if type(c).__name__ in ("Input", "Select")]

    def test_consecutive_editing_leaves_one_editor(self):
        t = self._table()
        for col in range(3):
            t._start_editing(0, col)
        assert len(self._editors(t)) == 1, f"编辑器数量={len(self._editors(t))}"
        assert t._editing_cell == (0, 2)

    @pytest.mark.parametrize(("x", "y"), [(50, 22), (200, 100), (390, 190)])
    def test_click_outside_commits_edit(self, x, y):
        """VT4 第四条事件链：点击表头 / 数据区 / 空白均先提交"""
        t = self._table()
        t._start_editing(0, 0)
        t._editing_value = "NEW"
        t._handle_mouse_down(_MoveEvt(x, y))
        assert t._editing_cell is None
        assert t._data[0]["c0"] == "NEW"
        assert not self._editors(t)

    @pytest.mark.parametrize("path", ["enter", "escape", "blur"])
    def test_exit_paths_leave_consistent_state(self, path):
        t = self._table()
        t._start_editing(0, 0)
        editor = t._editor_component
        t._editing_value = "NEW"
        if path == "enter":
            t._commit_edit()
            t._handle_key_down(_KeyEvt(13, editor))
        elif path == "escape":
            t._handle_key_down(_KeyEvt(27, editor))
        else:
            editor.on_blur()
        assert t._editing_cell is None, path
        assert t._editor_component is None, path
        assert not self._editors(t), path


# ==================== VT12 · 降序 None 位置 + 空表导航 ====================


class TestVT12NoneSortAndEmptyNavigation:
    @staticmethod
    def _table(data_source=None):
        col = TableColumn(data_index="v", title="v", width=100, sorter=True)
        if data_source is None:
            data_source = [{"v": None}, {"v": 3}, {"v": 1}]
        return Table(columns=[col], data_source=data_source, row_key=None)

    @staticmethod
    def _values(t):
        return [t._get_row_data(i)["v"] for i in range(t._get_total_row_count())]

    @pytest.mark.parametrize(("toggles", "expected"), [(1, [1, 3, None]), (2, [3, 1, None])])
    def test_none_always_last(self, toggles, expected):
        t = self._table()
        for _ in range(toggles):
            t._toggle_sort("v")
        assert self._values(t) == expected, f"实际={self._values(t)}"

    def test_empty_table_navigation_clears_focus(self):
        t = self._table(data_source=[])
        t._focused_cell = (0, 0)
        t._handle_key_down(_KeyEvt(40, t))
        assert t._focused_cell is None, f"空表焦点实际={t._focused_cell}"

    def test_focus_clamped_after_sort_and_clear(self):
        t = self._table(data_source=[{"v": i} for i in range(5)])
        t._focused_cell = (4, 0)
        t._toggle_sort("v")  # asc
        t._toggle_sort("v")  # desc
        assert t._focused_cell is None or 0 <= t._focused_cell[0] < t._get_total_row_count()

        t._focused_cell = (0, 0)
        t.data_source = []
        assert t._focused_cell is None, f"清空数据后焦点={t._focused_cell}"


# ==================== VT13 · 选择态与 row_key 变更 ====================


class TestVT13SelectionKeyConsistency:
    @staticmethod
    def _table(row_key="id", row_selection={"type": "checkbox"}):
        cols = [
            TableColumn(data_index="id", title="id", width=60),
            TableColumn(data_index="code", title="code", width=80),
            TableColumn(data_index="n", title="n", width=80),
        ]
        data = [{"id": i, "code": f"k{i}", "n": f"r{i}"} for i in range(3)]
        return Table(columns=cols, data_source=data, row_key=row_key, row_selection=row_selection)

    def test_row_key_change_invalidates_index_and_clears_selection(self):
        t = self._table()
        t.select_row(1)
        assert len(t.get_select_records()) == 1
        assert t._get_data_index_by_key(1) == 1
        assert t._key_index_cache is not None

        t.row_key = "code"
        assert t._key_index_cache is None
        assert not t._selected_keys
        assert t.get_select_records() == []
        # 换 key 后按新 key 重新选择仍然正常
        t.select_row(2)
        assert t.get_select_records()[0]["code"] == "k2"

    def test_no_row_key_replacement_clears_selection(self):
        t = self._table(row_key="")
        t.select_row(0)
        assert t._selected_keys == {0}
        t.data_source = [{"id": 99, "code": "new", "n": "NEW"}] + [dict(r) for r in t.data_source]
        assert not t._selected_keys, "无稳定 key 时整体替换必须清空选择，避免按位置漂移"

    def test_stable_row_key_keeps_selection_after_reorder(self):
        t = self._table()
        t.select_row(1)
        t.data_source = [dict(r) for r in reversed(t.data_source)]
        assert t.get_select_records()[0]["id"] == 1, "有稳定 row_key 时选择应跟随记录"


# ==================== VT14 · TSV 转义与复制粘贴列口径 ====================


class TestVT14TsvRoundTrip:
    @staticmethod
    def _table(hidden=()):
        cols = [
            TableColumn(data_index=f"c{i}", title=f"c{i}", width=80, editable=True, visible=i not in hidden)
            for i in range(3)
        ]
        data = [{f"c{i}": f"r{r}c{i}" for i in range(3)} for r in range(3)]
        return Table(columns=cols, data_source=data, row_key=None)

    def test_special_characters_survive_copy_paste(self, monkeypatch):
        _use_internal_clipboard(monkeypatch)
        t = self._table()
        t._data[0]["c0"] = "L1\nL2\tB"
        t._focused_cell = (0, 0)
        t._copy_selection()
        assert '"' in t._clipboard, f"含 Tab/换行的字段应被引号包裹: {t._clipboard!r}"
        t._focused_cell = (1, 1)
        t._paste_clipboard()
        assert t._data[1]["c1"] == "L1\nL2\tB"
        assert t._data[1]["c0"] == "r1c0", "不应被拆成第二列"
        assert t._data[0]["c0"] == "L1\nL2\tB", "不应被拆成第二行"

    def test_crlf_and_quoted_fields(self, monkeypatch):
        _use_internal_clipboard(monkeypatch)
        t = self._table()
        t._clipboard = '"A\tX"\r\nB\tC'
        t._focused_cell = (0, 0)
        t._paste_clipboard()
        assert t._data[0]["c0"] == "A\tX"
        assert t._data[0]["c1"] == "r0c1", "第一行只有一列，不应写到 c1"
        assert t._data[1]["c0"] == "B"
        assert t._data[1]["c1"] == "C"

    def test_hidden_columns_share_the_same_mapping(self, monkeypatch):
        _use_internal_clipboard(monkeypatch)
        t = self._table(hidden=(1,))
        t._focused_cell = (0, 0)
        t._clipboard = "A\tB"
        t._paste_clipboard()
        assert t._data[0]["c0"] == "A"
        assert t._data[0]["c1"] == "r0c1", "隐藏列不应接收粘贴"
        assert t._data[0]["c2"] == "B", "第二列应落到下一个可见列"

    def test_row_copy_includes_all_visible_columns(self, monkeypatch):
        _use_internal_clipboard(monkeypatch)
        t = self._table()
        t.row_selection = {"type": "checkbox"}
        t.select_row(0)
        t._copy_selection()
        assert t._clipboard == "r0c0	r0c1	r0c2", f"行复制实际={t._clipboard!r}"


# ==================== VT15 · 滚动 / 卸载时交互状态清理 ====================


class _FakeContextMenuHandle:
    """只实现 close() 的浮层句柄，用于未挂载表格的状态清理测试。"""

    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


class TestVT15InteractionStateCleanup:
    @staticmethod
    def _table():
        t = Table(columns=_cols(3), data_source=_rows(20, 3), scrollbar_mode=ScrollbarMode.NEVER)
        t.layout(BoxConstraints.tight(500, 300))
        return t

    @staticmethod
    def _mark(t):
        t._hovered_row = 2
        t._hovered_col = 1
        t._hovered_divider = 0
        t._tooltip_hovered_cell = (2, 1)
        t._header_tooltip_col = 1
        t._context_menu = _FakeContextMenuHandle()
        t._dragging_col_idx = 1
        t._drag_pending_col = 1
        t._resize_col_idx = 0

    @staticmethod
    def _assert_clean(t):
        assert t._hovered_row == -1
        assert t._hovered_col == -1
        assert t._hovered_divider is None
        assert t._tooltip_hovered_cell is None
        assert t._context_menu is None

    def test_wheel_clears_hover_tooltip_and_menu(self):
        t = self._table()
        self._mark(t)
        t.handle_event(MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(x=200, y=150, wheel_delta=-120)))
        self._assert_clean(t)

    @pytest.mark.parametrize("callback", ["_on_scrollbar_scroll", "_on_h_scrollbar_scroll"])
    def test_scrollbar_drag_clears_state(self, callback):
        t = self._table()
        self._mark(t)
        getattr(t, callback)(10)
        self._assert_clean(t)

    @pytest.mark.parametrize("action", ["sort", "data", "move_column"])
    def test_data_and_column_changes_close_context_menu(self, action):
        t = self._table()
        self._mark(t)
        if action == "sort":
            t._toggle_sort("c0")
        elif action == "data":
            t.data_source = _rows(10, 3)
        else:
            t.move_column(0, 2)
        self._assert_clean(t)

    def test_unmount_and_remount_reset_interaction_state(self, monkeypatch):
        t = self._table()
        self._mark(t)
        t._start_editing(0, 0)
        assert t._editing_cell == (0, 0)
        t.unmount()
        self._assert_clean(t)
        assert t._editing_cell is None
        assert t._editor_component is None
        assert t._dragging_col_idx is None
        assert t._drag_pending_col is None
        assert t._resize_col_idx is None

        self._mark(t)
        import lyncui.theme as theme_mod

        monkeypatch.setattr(theme_mod.theme_manager, "add_listener", lambda cb: None)
        t.on_mount()
        self._assert_clean(t)


# ==================== VT16 · 布局规范收敛 ====================


class TestVT16LayoutDiscipline:
    def test_render_path_no_longer_lays_out_components(self):
        import inspect

        from lyncui.ui.display.virtual_table.interaction.edit_mixin import VirtualTableEditMixin
        from lyncui.ui.display.virtual_table.render.cells_mixin import VirtualTableCellsMixin
        from lyncui.ui.display.virtual_table.render.render_mixin import VirtualTableRenderMixin

        render_src = inspect.getsource(VirtualTableRenderMixin.render)
        cells_src = inspect.getsource(VirtualTableCellsMixin)
        editor_src = inspect.getsource(VirtualTableEditMixin._render_editor)
        assert ".layout(" not in render_src
        assert "set_bounds_internal(" not in render_src
        assert "component.layout(" not in cells_src
        assert "component.set_bounds_internal(" not in cells_src
        assert ".layout(" not in editor_src, "编辑器 overlay 不得在 render 阶段布局"
        assert "set_bounds_internal(" not in editor_src

    def test_custom_component_is_laid_out_during_layout(self, monkeypatch):
        from lyncui.ui.core import Component

        component = Component()
        layout_calls = []
        original_layout = component.layout

        def spy_layout(constraints):
            layout_calls.append(constraints)
            return original_layout(constraints)

        monkeypatch.setattr(component, "layout", spy_layout)
        col = TableColumn(data_index="c0", title="c0", width=100, render=lambda v, r, i: component)
        t = Table(columns=[col], data_source=[{"c0": "x"}])
        t.layout(BoxConstraints.tight(300, 200))
        assert layout_calls, "custom_render 组件应在 layout() 阶段布局"
        assert component in t._children
        assert (0, "c0") in t._custom_render_cache
        assert t._custom_render_cache[(0, "c0")] is component

    def test_layout_exit_is_constrained(self):
        t = Table(columns=_cols(3), data_source=_rows(50, 3))
        c = BoxConstraints.tight(250, 120)
        result = t.layout(c)
        assert result == c.constrain(*result) == (250, 120)
        assert (t.width, t.height) == (250, 120)
        loose = BoxConstraints.loose(500, 90)
        w, h = t.layout(loose)
        assert (w, h) == loose.constrain(w, h)
        assert h == 90

    def test_scrollbars_go_through_layout(self):
        t = Table(columns=_cols(10), data_source=_rows(100, 10))
        t.layout(BoxConstraints.tight(300, 200))
        assert t.max_scroll > 0 and t._h_max_scroll > 0
        assert t.scrollbar.width == t.scrollbar.fixed_size
        assert t.scrollbar.height > 0
        assert t._h_scrollbar.width > 0
        assert t._h_scrollbar.height == t._h_scrollbar.fixed_size

    def test_editor_follows_viewport_scroll(self, monkeypatch):
        """编辑态滚动必须重跑 layout：编辑器随单元格上移，不能停留在旧坐标（消失）。"""
        t = Table(columns=_cols(1), data_source=_rows(50, 1))
        t.layout(BoxConstraints.tight(300, 200))
        t._start_editing(0, 0)
        t.layout(BoxConstraints.tight(300, 200))
        editor = t._editor_component
        assert editor is not None
        y_before = editor.offset_y

        layout_calls = []
        monkeypatch.setattr(t, "request_layout", lambda: layout_calls.append(True))
        evt = MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(x=100, y=100, wheel_delta=-120))
        t.handle_event(evt)
        assert t.scroll_offset > 0
        assert layout_calls, "编辑态滚动必须请求重新布局，否则编辑器停在旧坐标被裁剪"

        t.layout(BoxConstraints.tight(300, 200))
        assert editor.offset_y == y_before - t.scroll_offset

    def test_render_column_requests_layout_on_scroll(self, monkeypatch):
        """render 列可能返回组件子组件，滚动后必须重跑 layout 才能重新定位。"""
        col = TableColumn(data_index="c0", title="c0", width=100, render=lambda v, r, i: v)
        t = Table(columns=[col], data_source=_rows(50, 1))
        t.layout(BoxConstraints.tight(300, 200))
        layout_calls = []
        monkeypatch.setattr(t, "request_layout", lambda: layout_calls.append(True))
        evt = MouseInputEvent(EventType.MOUSE_WHEEL, MouseEvent(x=100, y=100, wheel_delta=-120))
        t.handle_event(evt)
        assert t.scroll_offset > 0
        assert layout_calls, "render 列滚动必须请求重新布局"

    def test_text_measure_cache_key_includes_font_and_dpi(self):
        from lyncui.core import Font

        class _Ctx:
            def __init__(self, dpi):
                self.dpi_scale = dpi

            def measure_text(self, text, font):
                return (len(text) * font.size * self.dpi_scale + font.weight, 10)

        t = Table(columns=_cols(1), data_source=_rows(2, 1))
        t._set_measure_context(_Ctx(1.0))
        normal = t._measure_text_precise("abc", Font(size=14))
        bold = t._measure_text_precise("abc", Font(size=14, weight=700))
        assert normal != bold, "字重变化必须产生不同的测量结果"
        t._set_measure_context(_Ctx(2.0))
        hidpi = t._measure_text_precise("abc", Font(size=14))
        assert hidpi != normal, "DPI 变化必须失效测量缓存"


# ==================== VT17 · 死代码与未实现功能收口 ====================


class TestVT17DeadCodeCleanup:
    def test_dead_symbols_removed(self):
        t = Table(columns=_cols(1), data_source=_rows(1, 1))
        for name in ("_last_visible_range", "_calc_header_levels", "_update_single_row_height"):
            assert not hasattr(t, name), f"死代码 {name} 仍存在"

    def test_header_levels_are_clamped_to_two_and_used(self):
        from unittest.mock import MagicMock

        cols = [TableColumn(data_index="a", title="a", width=100), TableColumn(data_index="b", title="b", width=100)]
        deep = [{"title": "L1", "groups": [{"title": "L2", "groups": [{"title": "L3", "cols": ["a"]}]}]}]
        t = Table(columns=cols, data_source=[{"a": 1, "b": 2}], header_groups=deep)
        assert t._header_levels == 2, "更深嵌套应钳制到 2 级（文档化约束）"

        nested = [{"title": "一级", "groups": [{"title": "二级", "cols": ["a", "b"]}]}]
        t2 = Table(columns=cols, data_source=[{"a": 1, "b": 2}], header_groups=nested)
        assert t2._header_levels == 2
        ctx = MagicMock()
        t2._render_header(ctx, t2._get_col_widths(300))
        drawn = [call.args[0] for call in ctx.draw_text.call_args_list]
        assert "一级" in drawn, "嵌套分组标题应被展平绘制，不再因无 cols 被跳过"

    def test_unsupported_capabilities_are_documented(self):
        import inspect

        from lyncui.ui.display.virtual_table import table as table_mod

        src = inspect.getsource(table_mod)
        assert "当前不支持的能力" in src
        assert "frozen_row_count" not in src


# ==================== VT18 · 其余状态一致性 ====================


class TestVT18StateConsistency:
    def test_set_data_same_row_count_still_requests_layout(self, monkeypatch):
        t = Table(columns=_cols(1), data_source=_rows(3, 1))
        calls = []
        monkeypatch.setattr(t, "request_layout", lambda: calls.append(True))
        t.data_source = _rows(3, 1, value="LONG")
        assert calls, "行数不变的原地替换也必须触发重布局"

    def test_row_count_and_row_builder_setters_run_full_invalidation(self, monkeypatch):
        t = Table(columns=_cols(1), data_source=_rows(3, 1))
        seen = []
        names = ("_rebuild_display", "_prune_selected_state", "_invalidate_key_index", "_invalidate_sort")
        for name in names:
            monkeypatch.setattr(t, name, lambda *a, _n=name, **k: seen.append(_n))
        t.row_count = 2
        t.row_builder = lambda i: {"c0": i}
        for name in names:
            assert name in seen, f"{name} 未进入 setter 的失效链"

    def test_right_click_commits_pending_edit(self):
        col = TableColumn(data_index="c0", title="c0", width=100, editable=True)
        t = Table(columns=[col], data_source=[{"c0": "x"}])
        t.layout(BoxConstraints.tight(300, 200))
        t._start_editing(0, 0)
        t._editing_value = "NEW"
        t._handle_right_click(_MoveEvt(50, 100))
        assert t._editing_cell is None
        assert t._data[0]["c0"] == "NEW", "菜单动作不应绕过未提交的编辑值"
