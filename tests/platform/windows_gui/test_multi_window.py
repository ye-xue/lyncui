"""真实 Windows 多窗口验收（需交互式桌面，--windows-gui 启用）。

单个 App 生命周期内覆盖：双 HWND、关一存一、最后窗口退出、run() 返回。
不在此文件中重复创建/销毁 App（进程级窗口类与合成设备只初始化一次）。
"""

import pytest

from lyncui import App, Text

pytestmark = pytest.mark.windows_gui


def test_two_hwnd_close_one_keeps_other_then_last_quits():
    from lyncui.platform.windows import window as win_mod

    app = App()
    win_a = app.create_window(
        title="lyncui multi A", width=260, height=180, x=120, y=80, child=Text("A")
    )
    win_b = app.create_window(title="lyncui multi B", width=260, height=180, child=Text("B"))

    try:
        assert win_a.hwnd and win_b.hwnd
        assert win_a.hwnd != win_b.hwnd
        assert app.windows == (win_a, win_b)

        # 位置口径为逻辑像素：set_position 换算物理，get_position 换算回逻辑
        gx, gy = win_a.get_position()
        assert abs(gx - 120) <= 2
        assert abs(gy - 80) <= 2

        hwnd_b = win_b.hwnd
        win_b.close()

        assert app.windows == (win_a,)
        assert win_a.hwnd is not None
        assert app.active_window is win_a
        assert win_mod.user32.IsWindow(win_a.hwnd)
        assert not win_mod.user32.IsWindow(hwnd_b)

        # run() 启动唯一消息循环；A 关闭（最后窗口）触发 App 退出
        win_a.timer_manager.set_timer(win_a.close, 50)
        code = app.run()

        assert code == 0
        assert win_a._closed is True
        assert app.windows == ()
        assert app._shutdown_done is True
    finally:
        app.shutdown()
