"""真实 Windows 托盘激活路径（--windows-gui 启用）。

``App._activate_window`` 是托盘菜单 / 双击图标的统一激活入口：最小化窗口
必须先 ``restore()`` 再显示聚焦（``SW_SHOW`` 不会恢复最小化状态）。
"""

import pytest

from lyncui import App, Text

pytestmark = pytest.mark.windows_gui


def test_tray_activation_restores_minimized_window():
    app = App()
    win = app.create_window(title="lyncui tray restore", width=240, height=160, child=Text("x"))

    try:
        win.minimize()
        assert win.is_minimized() is True

        app._activate_window(win)

        assert win.is_minimized() is False
        assert win.is_visible() is True
    finally:
        win.close()
        app.shutdown()
