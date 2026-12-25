"""Input 文本/光标/选区状态机（T4.2 拆分）

把文本内容、光标位置、选区与纯编辑/移动逻辑从 ``Input`` 拆出。模型不关心
布局、测量、绘制与回调：所有方法只改自身状态并返回新文本（无需变更时返回
``None``）；历史记录、``on_change`` 通知与重绘由 ``Input`` 编排。

``Input.cursor_pos`` / ``selection_start`` / ``selection_end`` 是模型的代理
property（外部读写语义不变）。
"""

from typing import List, Optional, Tuple

from ...core.text_utils import (
    find_next_cluster_boundary,
    find_prev_cluster_boundary,
    get_cluster_boundaries,
    snap_to_cluster_boundary,
)


class InputTextModel:
    """文本 + 光标 + 选区（无 UI 依赖）"""

    def __init__(self, text: str = ""):
        self.text = text
        self.cursor_pos = len(text)
        self.selection_start = -1
        self.selection_end = -1

    # ==================== 状态查询 ====================

    def has_selection(self) -> bool:
        """是否有选中文本（零长度选区不算选区，否则光标会消失）"""
        return (
            self.selection_start != -1
            and self.selection_end != -1
            and self.selection_start != self.selection_end
        )

    def selected_range(self) -> Tuple[int, int]:
        """选区范围 (start, end)，调用方需先确认存在选区"""
        return min(self.selection_start, self.selection_end), max(self.selection_start, self.selection_end)

    def selected_text(self) -> str:
        if not self.has_selection():
            return ""
        start, end = self.selected_range()
        return self.text[start:end]

    def clear_selection(self) -> None:
        self.selection_start = -1
        self.selection_end = -1

    def line_col(self) -> Tuple[int, int]:
        """光标所在逻辑行列 (line_index, col_index)"""
        text_before_cursor = self.text[: self.cursor_pos]
        line_index = text_before_cursor.count("\n")
        last_newline = text_before_cursor.rfind("\n")
        col_index = self.cursor_pos - (last_newline + 1) if last_newline >= 0 else self.cursor_pos
        return line_index, col_index

    def visual_line_col(self, wrapped_lines: List[dict]) -> Tuple[int, int]:
        """根据 wrapped_lines 返回光标所在的视觉行和列"""
        matched_line = None
        for wl in wrapped_lines:
            if wl["char_start"] <= self.cursor_pos < wl["char_end"]:
                return wl["line_index"], self.cursor_pos - wl["char_start"]
            if self.cursor_pos == wl["char_end"] and self.cursor_pos != wl["char_start"]:
                matched_line = wl
        if matched_line:
            return matched_line["line_index"], len(matched_line["text"])
        if wrapped_lines:
            last = wrapped_lines[-1]
            return last["line_index"], self.cursor_pos - last["char_start"]
        return 0, 0

    # ==================== 状态变更 ====================

    def set_text(self, value: str) -> None:
        """整体替换文本，并把光标/选区收敛到新长度内。"""
        self.text = value
        length = len(value)
        self.cursor_pos = max(0, min(self.cursor_pos, length))
        if self.selection_start != -1 and self.selection_end != -1:
            if self.selection_start > length or self.selection_end > length:
                self.clear_selection()

    def select_all(self) -> bool:
        text_len = len(self.text)
        if text_len <= 0:
            return False
        self.selection_start = 0
        self.selection_end = text_len
        self.cursor_pos = text_len
        return True

    def select_word_at(self, pos: int) -> bool:
        """选中光标位置的单词（对齐到簇边界）"""
        text = self.text
        if not text or pos < 0 or pos > len(text):
            return False

        start = pos
        while start > 0 and not text[start - 1].isspace():
            start -= 1

        end = pos
        while end < len(text) and not text[end].isspace():
            end += 1

        boundaries = get_cluster_boundaries(text)
        self.selection_start = snap_to_cluster_boundary(start, boundaries)
        self.selection_end = snap_to_cluster_boundary(end, boundaries)
        self.cursor_pos = self.selection_end
        return True

    def insert_at_cursor(self, text: str) -> str:
        """在光标处插入文本（调用方负责先删除选区），返回新文本。"""
        new_text = self.text[: self.cursor_pos] + text + self.text[self.cursor_pos :]
        self.cursor_pos += len(text)
        self.text = new_text
        return new_text

    def delete_selection(self) -> Optional[str]:
        """删除选中文本；无选区返回 None。"""
        if not self.has_selection():
            return None
        start, end = self.selected_range()
        new_text = self.text[:start] + self.text[end:]
        self.text = new_text
        self.cursor_pos = start
        self.clear_selection()
        return new_text

    def backspace(self) -> Optional[str]:
        """退格删除光标前一个簇；无法删除返回 None。"""
        if self.cursor_pos <= 0:
            return None
        prev_boundary = find_prev_cluster_boundary(self.text, self.cursor_pos)
        new_text = self.text[:prev_boundary] + self.text[self.cursor_pos :]
        self.text = new_text
        self.cursor_pos = prev_boundary
        return new_text

    def delete_forward(self) -> Optional[str]:
        """删除光标后一个簇；无法删除返回 None。"""
        if self.cursor_pos >= len(self.text):
            return None
        next_boundary = find_next_cluster_boundary(self.text, self.cursor_pos)
        new_text = self.text[: self.cursor_pos] + self.text[next_boundary:]
        self.text = new_text
        return new_text

    # ==================== 光标移动 ====================

    def apply_cursor_move(self, target: int, shift: bool) -> None:
        """统一应用移动结果：shift=True 扩展选区，否则折叠选区。"""
        if shift:
            if not self.has_selection():
                self.selection_start = self.cursor_pos
            self.cursor_pos = target
            self.selection_end = target
        else:
            self.cursor_pos = target
            self.clear_selection()

    def move_left(self, shift: bool = False, word: bool = False) -> bool:
        """光标左移一个簇（word=True 按词）；返回是否有移动。"""
        if self.cursor_pos <= 0:
            return False
        if word:
            new_pos = self.find_prev_word_boundary(self.text, self.cursor_pos)
        else:
            new_pos = find_prev_cluster_boundary(self.text, self.cursor_pos)

        if shift:
            if not self.has_selection():
                self.selection_start = self.cursor_pos
            self.cursor_pos = new_pos
            self.selection_end = self.cursor_pos
        elif self.has_selection():
            self.cursor_pos = min(self.selection_start, self.selection_end)
            self.clear_selection()
        else:
            self.cursor_pos = new_pos
        return True

    def move_right(self, shift: bool = False, word: bool = False) -> bool:
        """光标右移一个簇（word=True 按词）；返回是否有移动。"""
        text_len = len(self.text)
        if self.cursor_pos >= text_len:
            return False
        if word:
            new_pos = self.find_next_word_boundary(self.text, self.cursor_pos)
        else:
            new_pos = find_next_cluster_boundary(self.text, self.cursor_pos)

        if shift:
            if not self.has_selection():
                self.selection_start = self.cursor_pos
            self.cursor_pos = new_pos
            self.selection_end = self.cursor_pos
        elif self.has_selection():
            self.cursor_pos = max(self.selection_start, self.selection_end)
            self.clear_selection()
        else:
            self.cursor_pos = new_pos
        return True

    # ==================== 历史快照 ====================

    def snapshot(self) -> tuple:
        return (self.text, self.cursor_pos, self.selection_start, self.selection_end)

    def restore(self, state: tuple) -> None:
        text, cursor_pos, sel_start, sel_end = state
        self.text = text
        self.cursor_pos = max(0, min(cursor_pos, len(text)))
        self.selection_start = sel_start
        self.selection_end = sel_end

    # ==================== 词边界 ====================

    @staticmethod
    def find_prev_word_boundary(text: str, pos: int) -> int:
        """向左查找按词边界（跳过空白再跳过非空白），并对齐到簇边界。"""
        if pos <= 0:
            return 0
        i = pos
        while i > 0 and text[i - 1].isspace():
            i -= 1
        while i > 0 and not text[i - 1].isspace():
            i -= 1
        return snap_to_cluster_boundary(i, get_cluster_boundaries(text))

    @staticmethod
    def find_next_word_boundary(text: str, pos: int) -> int:
        """向右查找按词边界（跳过非空白再跳过空白），并对齐到簇边界。"""
        n = len(text)
        if pos >= n:
            return n
        i = pos
        while i < n and not text[i].isspace():
            i += 1
        while i < n and text[i].isspace():
            i += 1
        return snap_to_cluster_boundary(i, get_cluster_boundaries(text))


__all__ = ["InputTextModel"]
