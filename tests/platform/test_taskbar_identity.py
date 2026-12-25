"""任务栏身份（AppUserModelID）单元测试

未显式设置 AppUserModelID 时，Windows 以进程主模块（python.exe / pythonw.exe）
的身份给任务栏按钮取图标，窗口图标（WM_SETICON）不生效——任务栏显示解释器
图标而不是程序图标。这里覆盖默认 ID 派生与应用自定义 ID 的保留逻辑。
"""

import sys

import pytest

from lyncui.platform.windows import window_manager


def test_default_id_is_stable_and_path_specific():
    first = window_manager.default_app_user_model_id(r"D:\apps\demo.py")
    again = window_manager.default_app_user_model_id(r"D:\apps\demo.py")
    other = window_manager.default_app_user_model_id(r"D:\apps\other.py")

    assert first == again
    assert first != other
    assert first.startswith("lyncui.demo.")
    assert 0 < len(first) <= window_manager.APP_USER_MODEL_ID_MAX_LENGTH


def test_default_id_truncates_long_paths():
    long_path = "C:\\" + ("x" * 300) + "\\app.py"

    app_id = window_manager.default_app_user_model_id(long_path)

    assert len(app_id) <= window_manager.APP_USER_MODEL_ID_MAX_LENGTH
    assert app_id.startswith("lyncui.")


def test_default_id_falls_back_to_interpreter_without_script_path(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["-c"])
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    import os

    expected = os.path.abspath(sys.executable)

    assert window_manager.app_entry_path() == expected
    assert window_manager.default_app_user_model_id() == window_manager.default_app_user_model_id(
        expected
    )


def test_set_rejects_empty_id():
    assert window_manager.set_app_user_model_id("") is False


def test_ensure_keeps_application_defined_id(monkeypatch):
    applied = []
    monkeypatch.setattr(window_manager, "get_app_user_model_id", lambda: "MyCorp.MyApp")
    monkeypatch.setattr(
        window_manager, "set_app_user_model_id", lambda app_id: applied.append(app_id) or True
    )

    assert window_manager.ensure_app_user_model_id() == "MyCorp.MyApp"
    assert applied == []


def test_ensure_applies_derived_id_when_unset(monkeypatch):
    applied = []
    monkeypatch.setattr(window_manager, "get_app_user_model_id", lambda: None)
    monkeypatch.setattr(
        window_manager, "default_app_user_model_id", lambda: "lyncui.Demo.0123456789abcdef"
    )
    monkeypatch.setattr(
        window_manager, "set_app_user_model_id", lambda app_id: applied.append(app_id) or True
    )

    assert window_manager.ensure_app_user_model_id() == "lyncui.Demo.0123456789abcdef"
    assert applied == ["lyncui.Demo.0123456789abcdef"]


def test_ensure_returns_none_when_apply_fails(monkeypatch):
    monkeypatch.setattr(window_manager, "get_app_user_model_id", lambda: None)
    monkeypatch.setattr(window_manager, "default_app_user_model_id", lambda: "lyncui.Demo.abc")
    monkeypatch.setattr(window_manager, "set_app_user_model_id", lambda app_id: False)

    assert window_manager.ensure_app_user_model_id() is None


@pytest.mark.skipif(sys.platform != "win32", reason="AppUserModelID 仅 Windows 平台")
def test_app_user_model_id_roundtrip():
    original = window_manager.get_app_user_model_id()
    target = "lyncui.tests.taskbar-identity"
    try:
        assert window_manager.set_app_user_model_id(target) is True
        assert window_manager.get_app_user_model_id() == target
    finally:
        # 空 ID 不被 shell 接受，原值为空时无法还原：保留测试 ID，
        # 只影响本测试进程后续的任务栏分组身份，不影响任何断言。
        if original:
            window_manager.set_app_user_model_id(original)
