"""全仓 pytest 权限门禁：受限或无法确认权限时在任何用例前拒绝运行。"""

import os

import pytest

from tests import _baseline_permissions as gate


def test_current_baseline_runs_with_full_permissions():
    """实际到达这里的用例必须运行在完整权限下（受限令牌已在入口被拒绝）。"""
    assert gate.full_permission_error() is None
    if os.name == "nt":
        assert gate.is_restricted_windows_token() is False


def test_pytest_configure_hook_enforces_full_permissions(monkeypatch):
    """回归锁定入口接线：不能只写探测函数却没有在 pytest 启动时调用。"""
    import tests.conftest as root_conftest

    monkeypatch.setattr(gate, "is_restricted_windows_token", lambda: True)
    with pytest.raises(pytest.UsageError, match="完整权限"):
        root_conftest.pytest_configure(object())


def test_restricted_token_is_rejected_with_actionable_message(monkeypatch):
    monkeypatch.setattr(gate, "is_restricted_windows_token", lambda: True)
    error = gate.full_permission_error()
    assert error == gate.FULL_PERMISSION_REQUIRED
    assert "完整权限" in error
    assert "受限令牌" in error
    assert "重新执行原 pytest 命令" in error
    assert "充当基线" in error
    with pytest.raises(pytest.UsageError, match="完整权限"):
        gate.require_full_permissions()


def test_unrestricted_token_passes(monkeypatch):
    monkeypatch.setattr(gate, "is_restricted_windows_token", lambda: False)
    assert gate.full_permission_error() is None
    gate.require_full_permissions()


def test_token_probe_failure_refuses_to_guess(monkeypatch):
    def unavailable():
        raise OSError("access denied")

    monkeypatch.setattr(gate, "is_restricted_windows_token", unavailable)
    error = gate.full_permission_error()
    assert error is not None
    assert "无法确认" in error
    assert "完整权限" in error
    with pytest.raises(pytest.UsageError, match="无法确认"):
        gate.require_full_permissions()


def test_non_windows_does_not_require_windows_token(monkeypatch):
    monkeypatch.setattr(gate.sys, "platform", "linux")

    def should_not_be_called():
        raise AssertionError("非 Windows 不应查询 Windows 令牌")

    monkeypatch.setattr(gate, "is_restricted_windows_token", should_not_be_called)
    assert gate.full_permission_error() is None
