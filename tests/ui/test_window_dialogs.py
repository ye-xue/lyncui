"""Window.system_dialogs 门面：owner 随调用传递"""

import pytest

from lyncui.platform.headless import HeadlessSystem, HeadlessWindow
from lyncui.ui import Window


@pytest.fixture
def headless_system():
    from lyncui.platform import shutdown_system

    shutdown_system()
    system = HeadlessSystem()
    system.install_as_global_singleton()
    yield system
    shutdown_system()


def _make_window_with_platform():
    win = Window(title="Dialogs", width=200, height=150)
    platform_window = HeadlessWindow("Dialogs", 200, 150)
    win.attach_platform(platform_window)
    return win, platform_window


def test_system_dialogs_passes_window_owner(headless_system):
    win, platform_window = _make_window_with_platform()
    try:
        win.system_dialogs.open_file(title="打开文件")

        call = headless_system.dialogs.calls[-1]
        assert call["method"] == "open_file"
        assert call["owner"] is platform_window
    finally:
        win.detach_platform()


def test_system_dialogs_passes_owner_for_all_methods(headless_system):
    win, platform_window = _make_window_with_platform()
    try:
        win.system_dialogs.show_confirm("T", "M")
        win.system_dialogs.open_folder("选择文件夹")
        win.system_dialogs.save_file("保存文件")

        owners = [call["owner"] for call in headless_system.dialogs.calls]
        assert owners == [platform_window] * 3
    finally:
        win.detach_platform()


def test_system_dialogs_owner_is_none_without_platform(headless_system):
    win = Window(title="Dialogs", width=200, height=150)
    win.system_dialogs.show_confirm("T", "M")

    assert headless_system.dialogs.calls[-1]["owner"] is None
