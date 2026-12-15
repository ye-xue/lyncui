"""Windows IME 消息转换回归测试（不创建真实窗口）

覆盖 WM_IME_COMPOSITION 的 lParam 多标志组合：
- GCS_COMPSTR | GCS_RESULTSTR 同时置位：预编辑与提交结果都不丢，顺序为预编辑 → 提交
- 只有结果串：产出提交事件
- 只有组合串：产出预编辑事件
- 空组合串：仍产出预编辑清空事件
- IME 禁用：不产出事件
"""

import sys
from types import SimpleNamespace

import pytest

from tiny_gui.core.events import EventType

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows-specific platform tests",
)

WM_IME_COMPOSITION = 0x010F
GCS_COMPSTR = 0x0008
GCS_RESULTSTR = 0x0800


class _FakeImm32:
    """Imm32 替身：按 GCS flag 返回预置字符串并记录上下文释放。"""

    def __init__(self, texts):
        self._texts = texts
        self.released = False

    def ImmGetContext(self, hwnd):
        return 42

    def ImmReleaseContext(self, hwnd, himc):
        self.released = True
        return 1

    def ImmGetCompositionStringW(self, himc, flag, buffer, length):
        text = self._texts.get(flag, "")
        byte_length = len(text.encode("utf-16-le"))
        if buffer is None:
            return byte_length
        buffer.value = text
        return byte_length


class _FakeUser32:
    def __init__(self, ctrl=False, shift=False, alt=False):
        self.ctrl = ctrl
        self.shift = shift
        self.alt = alt

    def GetKeyState(self, vk):
        pressed = {
            0x11: self.ctrl,
            0x10: self.shift,
            0x12: self.alt,
        }.get(vk, False)
        return 0x8000 if pressed else 0


class _Root:
    def __init__(self):
        self.events = []

    def dispatch_event(self, event):
        self.events.append(event)


def _make_window(monkeypatch, texts, *, ime_allowed=True, modifiers=(False, False, False)):
    from tiny_gui.platform.windows import window as win_mod

    fake = _FakeImm32(texts)
    fake_user32 = _FakeUser32(*modifiers)
    monkeypatch.setattr(win_mod, "windll", SimpleNamespace(imm32=fake, user32=fake_user32))
    win = object.__new__(win_mod.WindowsWindow)
    win._hwnd = 0x1234
    win._ime_allowed = ime_allowed
    root = _Root()
    win._root_component = root
    monkeypatch.setattr(win, "_handle_special_message", lambda *args: None)
    return win, root, fake


class TestImeCompositionConversion:
    def test_compstr_and_resultstr_are_both_emitted_in_order(self, monkeypatch):
        """回归：同一 WM_IME_COMPOSITION 同时带预编辑与结果串时不得丢提交文本。"""
        win, root, fake = _make_window(monkeypatch, {GCS_COMPSTR: "ni", GCS_RESULTSTR: "你"})

        assert win._dispatch_message(WM_IME_COMPOSITION, 0, GCS_COMPSTR | GCS_RESULTSTR) == 0

        assert [event.type for event in root.events] == [
            EventType.IME_PREEDIT,
            EventType.IME_COMPOSITION_END,
        ]
        assert root.events[0].key.char == "ni"
        assert root.events[1].key.char == "你"
        assert fake.released is True

    def test_result_only_emits_commit(self, monkeypatch):
        win, _, _ = _make_window(monkeypatch, {GCS_RESULTSTR: "你好"})

        events = win._convert_message_to_events(WM_IME_COMPOSITION, 0, GCS_RESULTSTR)

        assert [event.type for event in events] == [EventType.IME_COMPOSITION_END]
        assert events[0].key.char == "你好"

    def test_compstr_only_emits_preedit(self, monkeypatch):
        win, _, _ = _make_window(monkeypatch, {GCS_COMPSTR: "n"})

        events = win._convert_message_to_events(WM_IME_COMPOSITION, 0, GCS_COMPSTR)

        assert [event.type for event in events] == [EventType.IME_PREEDIT]
        assert events[0].key.char == "n"

    def test_empty_compstr_still_emits_clear_event(self, monkeypatch):
        win, _, _ = _make_window(monkeypatch, {})

        events = win._convert_message_to_events(WM_IME_COMPOSITION, 0, GCS_COMPSTR)

        assert [event.type for event in events] == [EventType.IME_PREEDIT]
        assert events[0].key.char == ""

    def test_disabled_ime_emits_no_events(self, monkeypatch):
        win, _, _ = _make_window(
            monkeypatch,
            {GCS_COMPSTR: "x", GCS_RESULTSTR: "你"},
            ime_allowed=False,
        )

        events = win._convert_message_to_events(WM_IME_COMPOSITION, 0, GCS_COMPSTR | GCS_RESULTSTR)

        assert events == []

    def test_ime_events_carry_modifier_snapshot(self, monkeypatch):
        win, _, _ = _make_window(
            monkeypatch,
            {GCS_COMPSTR: "ni", GCS_RESULTSTR: "你"},
            modifiers=(True, False, True),
        )

        events = win._convert_message_to_events(WM_IME_COMPOSITION, 0, GCS_COMPSTR | GCS_RESULTSTR)

        assert [(e.key.ctrl, e.key.shift, e.key.alt) for e in events] == [
            (True, False, True),
            (True, False, True),
        ]
