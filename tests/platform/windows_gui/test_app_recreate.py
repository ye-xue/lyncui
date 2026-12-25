"""Phase 6.4: 同进程 App 完整 shutdown 后重建回归（--windows-gui）。

上一个 App 的 run() 退出会关闭全部窗口并调用 shutdown_system()：消息循环、
窗口类 / WNDPROC 引用、DComp 共享设备链均被释放。本用例在同一进程再次创建
App 与真实窗口，验证这些进程级资源可以重新初始化（窗口类重新注册、新消息
循环实例、真实 HWND 可创建并正常退出）。
"""

import pytest

from lyncui import App, Text
from lyncui.core import get_current_app

pytestmark = pytest.mark.windows_gui


def _run_single_window_app(title):
    from lyncui.platform.windows import window as win_mod

    app = App()
    win = app.create_window(title=title, width=240, height=160, child=Text(title))
    message_loop = app._ensure_message_loop()

    try:
        assert win.hwnd
        assert win_mod.user32.IsWindow(win.hwnd)

        win.timer_manager.set_timer(win.close, 50)
        code = app.run()

        assert code == 0
        assert app.is_shutdown is True
        assert app.windows == ()
        assert get_current_app() is None
        return message_loop
    finally:
        app.shutdown()


def test_new_app_and_real_window_work_after_full_shutdown():
    first_loop = _run_single_window_app("lyncui recreate 1")
    second_loop = _run_single_window_app("lyncui recreate 2")

    # shutdown_system 释放了消息循环单例；新 App 必须重新创建
    assert second_loop is not first_loop
