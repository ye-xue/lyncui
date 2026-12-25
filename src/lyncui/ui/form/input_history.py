"""Input 撤销/重做历史（T4.2 拆分）

快照格式为 ``(text, cursor_pos, selection_start, selection_end)``；本类只维护
两个栈与容量上限，快照生成/恢复由 ``Input``（经 ``InputTextModel``）负责。
"""

from typing import List, Optional


class InputHistory:
    """撤销/重做栈"""

    def __init__(self, limit: int = 200):
        self.limit = limit
        self._undo_stack: List[tuple] = []
        self._redo_stack: List[tuple] = []

    def record(self, state: tuple) -> None:
        """记录编辑前状态（清空 redo 栈）。"""
        self._undo_stack.append(state)
        if len(self._undo_stack) > self.limit:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def undo(self, current_state: tuple) -> Optional[tuple]:
        """返回上一个状态；无历史返回 None。当前状态压入 redo 栈。"""
        if not self._undo_stack:
            return None
        self._redo_stack.append(current_state)
        return self._undo_stack.pop()

    def redo(self, current_state: tuple) -> Optional[tuple]:
        """返回被撤销的状态；无 redo 返回 None。当前状态压入 undo 栈。"""
        if not self._redo_stack:
            return None
        self._undo_stack.append(current_state)
        return self._redo_stack.pop()

    def clear(self) -> None:
        self._undo_stack.clear()
        self._redo_stack.clear()


__all__ = ["InputHistory"]
