"""真实窗口：文件拖放禁用时的 OLE 拒绝目标注册（--windows-gui 启用）。"""

import pytest

from lyncui import App, Text

pytestmark = pytest.mark.windows_gui


def test_reject_target_toggles_with_file_drop():
    app = App(quit_on_last_window_closed=False)
    win = app.create_window(title="lyncui drop target", width=240, height=160, child=Text("drop"))
    platform_window = win._platform_window
    try:
        target = platform_window._drop_reject_target
        if target is None:
            pytest.skip("RegisterDragDrop unavailable in this environment")
        assert target.is_registered
        assert platform_window._file_drop_enabled is False

        win.enable_file_drop(True)
        assert platform_window._file_drop_enabled is True
        assert platform_window._drop_reject_target is None

        win.enable_file_drop(False)
        target = platform_window._drop_reject_target
        assert target is not None and target.is_registered
        assert platform_window._file_drop_enabled is False
    finally:
        win.close()
        app.shutdown()

    assert platform_window._drop_reject_target is None
