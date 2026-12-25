"""WindowsSystemDialogs owner 传递与 MB_TOPMOST 移除"""

import sys

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows-specific platform tests",
)


class _Owner:
    handle = 0x1234


def test_show_confirm_uses_owner_and_not_topmost(monkeypatch):
    from lyncui.platform.windows import system as sys_mod

    calls = []
    monkeypatch.setattr(
        sys_mod.user32,
        "MessageBoxW",
        lambda hwnd, message, title, flags: calls.append((hwnd, message, title, flags)) or sys_mod.IDYES,
    )

    dialogs = sys_mod.WindowsSystemDialogs()
    assert dialogs.show_confirm("T", "M", owner=_Owner()) is True

    hwnd, message, title, flags = calls[0]
    assert hwnd == 0x1234
    assert (message, title) == ("M", "T")
    assert flags & 0x00040000 == 0  # MB_TOPMOST 已移除


def test_show_confirm_without_owner_uses_zero(monkeypatch):
    from lyncui.platform.windows import system as sys_mod

    calls = []
    monkeypatch.setattr(
        sys_mod.user32,
        "MessageBoxW",
        lambda hwnd, message, title, flags: calls.append(hwnd) or sys_mod.IDYES,
    )

    sys_mod.WindowsSystemDialogs().show_confirm("T", "M")
    assert calls == [0]
