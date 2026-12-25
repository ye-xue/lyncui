"""Input IME 组合状态控制器（T4.2 拆分）

持有组合态（``composing`` / ``composition_text`` / ``end_time``），负责组合
开始/更新/提交/取消的事件语义，以及 WM_CHAR 去重窗口。候选窗口位置计算
依赖文本测量与布局，仍由 ``Input._set_ime_window_position`` 负责，本类只
在状态变化后触发更新。

``Input`` 保留 ``_handle_ime_composition*`` 委托与 ``_ime_composing`` /
``_ime_composition_text`` / ``_ime_end_time`` 兼容 property（Window 的通用
IME 清理路径通过这些属性复位控制器状态）。
"""

import time
from typing import TYPE_CHECKING

from ...core.events import ImePurpose

if TYPE_CHECKING:
    from .input import Input


class InputImeController:
    """IME 组合状态机"""

    def __init__(self):
        self.composing = False
        self.composition_text = ""
        self.end_time: float = 0.0

    def apply_settings(self, window, allowed: bool, purpose: ImePurpose) -> None:
        """把 IME 设置应用到窗口（``Window`` 提供 set_ime_allowed/purpose）。"""
        if window is None:
            return
        if hasattr(window, "set_ime_allowed"):
            window.set_ime_allowed(allowed)
        if hasattr(window, "set_ime_purpose"):
            window.set_ime_purpose(purpose)

    def composition(self, owner: "Input", text: str) -> None:
        """组合更新：记录预编辑文本并刷新候选窗口位置。"""
        if owner.read_only or not owner.enabled:
            return
        self.composing = True
        self.composition_text = text
        owner._set_ime_window_position()
        owner.request_repaint()

    def composition_end(self, owner: "Input", final_text: str) -> None:
        """组合提交：插入最终文本并退出组合态。"""
        self.composing = False
        if final_text:
            owner._insert_text(final_text)
        self.composition_text = ""
        self.end_time = time.time()  # 记录 IME 结束时间（WM_CHAR 去重窗口）
        owner._set_ime_window_position()
        owner.request_repaint()

    def end_composition(self, owner: "Input") -> None:
        """结束组合（无文字提交，如 Escape 取消）。"""
        self.composing = False
        self.composition_text = ""
        self.end_time = time.time()
        owner.request_repaint()

    def should_ignore_char(self) -> bool:
        """WM_CHAR 是否应被忽略：组合中恒忽略；IME 结束后 100ms 内去重。"""
        if self.composing:
            return True
        if self.end_time <= 0:
            return False
        elapsed_ms = (time.time() - self.end_time) * 1000
        if elapsed_ms < 100:
            return True
        # 超过去重窗口，重置时间戳
        self.end_time = 0.0
        return False


__all__ = ["InputImeController"]
