"""真实窗口：无边框窗口（title_bar=False）系统集成验收

覆盖 A 方案移入库内的四项系统行为：
- WM_NCCALCSIZE：客户区铺满整个窗口（不再留系统边框缝）
- WM_NCCALCSIZE：最大化客户区贴合窗口所在显示器工作区（不盖任务栏）
- WM_NCHITTEST：仅四边/四角缩放热区；客户区其余位置一律 HTCLIENT
  （窗口拖拽走事件期 ``start_drag()``，不在命中测试里声明 HTCAPTION 区域）
- SetWindowRgn 圆角：普通状态裁切，最大化/最小化/恢复标题栏时取消

需交互式桌面：``--windows-gui`` 或 ``TINY_GUI_REAL_WINDOW_TESTS=1`` 启用。
"""

import ctypes
from ctypes import wintypes

import pytest

pytestmark = pytest.mark.windows_gui

WM_NCHITTEST = 0x0084
HTCLIENT = 1
HTCAPTION = 2
HTLEFT = 10
HTRIGHT = 11
HTTOP = 12
HTTOPLEFT = 13
HTBOTTOM = 15
HTBOTTOMLEFT = 16
HTBOTTOMRIGHT = 17

# 扩展样式：显式声明窗口属于任务栏
WS_EX_APPWINDOW = 0x00040000


def _new_windows_window(title: str, width: int, height: int):
    from tiny_gui.platform.windows import WindowsWindow

    return WindowsWindow(title, width, height)


def _user32():
    from tiny_gui.platform.windows.window_manager import user32

    return user32


def _pump() -> None:
    user32 = _user32()
    msg = wintypes.MSG()
    for _ in range(20):
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))


def _window_rect(window):
    rect = wintypes.RECT()
    _user32().GetWindowRect(window.handle, ctypes.byref(rect))
    return (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)


def _client_size(window):
    rect = wintypes.RECT()
    _user32().GetClientRect(window.handle, ctypes.byref(rect))
    return (rect.right - rect.left, rect.bottom - rect.top)


def _hit_test(window, x: int, y: int) -> int:
    left, top, _, _ = _window_rect(window)
    lparam = ((top + y) << 16) | ((left + x) & 0xFFFF)
    return int(_user32().SendMessageW(window.handle, WM_NCHITTEST, 0, lparam))


def _region_type(window) -> int:
    """GetWindowRgn 返回值：0=无区域，非 0=已裁切"""
    gdi32 = ctypes.windll.gdi32
    region = gdi32.CreateRectRgn(0, 0, 0, 0)
    try:
        return int(_user32().GetWindowRgn(window.handle, region))
    finally:
        gdi32.DeleteObject(region)


def _ex_style(window) -> int:
    return int(_user32().GetWindowLongW(window.handle, -20)) & 0xFFFFFFFF


@pytest.fixture
def frameless_window():
    from tiny_gui.platform.windows import WindowsWindow

    window = WindowsWindow("tiny_gui frameless", 360, 240)
    try:
        window.show()
        window.set_title_bar_visible(False)
        _pump()
        yield window
    finally:
        window.destroy()


def test_client_area_fills_window(frameless_window):
    """WM_NCCALCSIZE：客户区铺满窗口（尺寸与窗口矩形一致）"""
    _, _, width, height = _window_rect(frameless_window)
    assert _client_size(frameless_window) == (width, height)


def test_maximize_fits_monitor_work_area(frameless_window):
    """WM_NCCALCSIZE：最大化客户区贴合所在显示器工作区（winit 语义）"""
    frameless_window.maximize()
    _pump()

    assert frameless_window.is_maximized() is True
    work = frameless_window.get_monitor().work_rect
    client_width, client_height = _client_size(frameless_window)

    # 窗口矩形保留系统最大化外扩（含不可见边框），可见客户区 == 工作区
    assert (client_width, client_height) == (int(work.width), int(work.height))


def test_hit_test_edges_and_client_area(frameless_window):
    """WM_NCHITTEST：仅四边/四角缩放，客户区其余位置（含标题栏）一律 HTCLIENT"""
    _, _, width, height = _window_rect(frameless_window)

    assert _hit_test(frameless_window, 2, height // 2) == HTLEFT
    assert _hit_test(frameless_window, width - 3, height // 2) == HTRIGHT
    assert _hit_test(frameless_window, width // 2, 2) == HTTOP
    assert _hit_test(frameless_window, 2, 2) == HTTOPLEFT
    assert _hit_test(frameless_window, width // 2, height - 3) == HTBOTTOM
    assert _hit_test(frameless_window, 2, height - 3) == HTBOTTOMLEFT
    assert _hit_test(frameless_window, width - 3, height - 3) == HTBOTTOMRIGHT
    assert _hit_test(frameless_window, width // 2, height // 2) == HTCLIENT
    # 标题栏区域（自绘拖拽条位置）也是客户区：静态 HTCAPTION 会让盖在上面的
    # 浮层连 hover / 点击都收不到（回归：浮层覆盖拖拽区不可交互）
    assert _hit_test(frameless_window, 100, 20) == HTCLIENT
    assert _hit_test(frameless_window, width // 2, 20) == HTCLIENT


def test_title_bar_area_never_returns_caption(frameless_window):
    """无边框窗口的命中测试不得返回 HTCAPTION（拖拽由 UI 事件期发起）"""
    _, _, width, height = _window_rect(frameless_window)
    for x in (2, width // 4, width // 2, width - 3):
        for y in (1, 10, 20, 39):
            assert _hit_test(frameless_window, x, y) != HTCAPTION


def test_titled_window_keeps_system_hit_test():
    """有系统标题栏时 WM_NCHITTEST 交回默认处理（拖拽 / 缩放仍由系统提供）"""
    from tiny_gui.platform.windows import WindowsWindow

    window = WindowsWindow("titled-hit-test", 360, 240)
    try:
        window.show()
        _pump()
        _, _, width, height = _window_rect(window)

        assert _hit_test(window, 2, height // 2) == HTLEFT
        assert _hit_test(window, width // 2, height // 2) == HTCLIENT
    finally:
        window.destroy()


def test_maximized_has_no_resize_hotspots(frameless_window):
    """最大化后不提供缩放热区（拖拽仍由 UI 事件期发起）"""
    frameless_window.maximize()
    _pump()

    _, _, width, height = _window_rect(frameless_window)
    assert _hit_test(frameless_window, 2, height // 2) == HTCLIENT
    assert _hit_test(frameless_window, width - 3, height // 2) == HTCLIENT
    assert _hit_test(frameless_window, width // 2, 20) == HTCLIENT


def test_corner_region_lifecycle(frameless_window):
    """圆角：普通状态裁切；最大化取消；还原后恢复；半径 0 / 恢复标题栏清空"""
    assert _region_type(frameless_window) == 0

    frameless_window.set_corner_radius(12)
    assert _region_type(frameless_window) != 0

    frameless_window.maximize()
    _pump()
    assert _region_type(frameless_window) == 0

    frameless_window.restore()
    _pump()
    assert _region_type(frameless_window) != 0

    frameless_window.set_title_bar_visible(True)
    _pump()
    assert _region_type(frameless_window) == 0


def test_frameless_declares_appwindow_for_taskbar(frameless_window):
    """无边框窗口补 WS_EX_APPWINDOW（任务栏条目不再依赖标题栏样式推断）"""
    assert _ex_style(frameless_window) & WS_EX_APPWINDOW

    frameless_window.set_title_bar_visible(True)
    _pump()
    assert not (_ex_style(frameless_window) & WS_EX_APPWINDOW)

    frameless_window.set_title_bar_visible(False)
    _pump()
    assert _ex_style(frameless_window) & WS_EX_APPWINDOW


def test_application_appwindow_not_revoked_when_title_bar_restored():
    """应用自行声明的 WS_EX_APPWINDOW 不因恢复标题栏被撤销"""

    window = _new_windows_window("appwindow-owner", 360, 240)
    try:
        _user32().SetWindowLongW(window.handle, -20, _ex_style(window) | WS_EX_APPWINDOW)
        window.show()
        _pump()

        window.set_title_bar_visible(False)
        window.set_title_bar_visible(True)
        _pump()

        assert _ex_style(window) & WS_EX_APPWINDOW
    finally:
        window.destroy()


def test_window_creation_ensures_taskbar_identity(monkeypatch):
    """创建窗口前补 AppUserModelID：任务栏按钮用程序图标而不是解释器图标"""
    import tiny_gui.platform.windows.window as window_module

    calls = []
    monkeypatch.setattr(window_module, "ensure_app_user_model_id", lambda: calls.append(1))

    window = _new_windows_window("taskbar-identity", 240, 160)
    try:
        assert calls == [1]
    finally:
        window.destroy()


# === 系统边框与标题栏正交（Electron frame + thickFrame 语义） ===

WS_CAPTION = 0x00C00000
WS_SYSMENU = 0x00080000
WS_THICKFRAME = 0x00040000


def _style(window) -> int:
    return int(_user32().GetWindowLongW(window.handle, -16)) & 0xFFFFFFFF


def test_frame_and_title_bar_are_independent_style_bits():
    """对齐 winit：caption / sysmenu 始终保留，只有粗边框随 frame 增删"""
    window = _new_windows_window("chrome-matrix", 360, 240)
    try:
        window.show()
        _pump()

        # (title_bar=True, frame=True)：标准窗口
        window.set_title_bar_visible(True)
        window.set_frame_visible(True)
        _pump()
        assert _style(window) & WS_CAPTION
        assert _style(window) & WS_SYSMENU
        assert _style(window) & WS_THICKFRAME

        # (True, False)：固定尺寸对话框——有 caption 无粗边框
        window.set_frame_visible(False)
        _pump()
        assert _style(window) & WS_CAPTION
        assert _style(window) & WS_SYSMENU
        assert not (_style(window) & WS_THICKFRAME)

        # (False, False)：无视觉装饰；caption 样式位仍保留（winit 语义）
        window.set_title_bar_visible(False)
        _pump()
        assert _style(window) & WS_CAPTION
        assert _style(window) & WS_SYSMENU
        assert not (_style(window) & WS_THICKFRAME)

        # (False, True)：自绘标题栏但保留系统缩放框（本次新增能力）
        window.set_frame_visible(True)
        _pump()
        assert _style(window) & WS_CAPTION
        assert _style(window) & WS_SYSMENU
        assert _style(window) & WS_THICKFRAME
    finally:
        window.destroy()


def test_frameless_with_frame_keeps_resize_hotspots(frameless_window):
    """无 caption + 保留系统边框：客户区仍铺满，且四边缩放热区可用"""
    frameless_window.set_frame_visible(True)
    _pump()

    _, _, width, height = _window_rect(frameless_window)
    # 客户区铺满（WM_NCCALCSIZE 仍接管，不因保留 THICKFRAME 而留系统边框）
    assert _client_size(frameless_window) == (width, height)

    # 缩放热区由 WM_NCHITTEST 自绘补回
    assert _hit_test(frameless_window, 2, height // 2) == HTLEFT
    assert _hit_test(frameless_window, width - 3, height // 2) == HTRIGHT
    assert _hit_test(frameless_window, width // 2, 2) == HTTOP
    assert _hit_test(frameless_window, width // 2, height // 2) == HTCLIENT


def test_frameless_without_frame_has_no_resize_hotspots(frameless_window):
    """无 caption + 无系统边框：按设计变为固定尺寸，不再有缩放热区"""
    frameless_window.set_frame_visible(False)
    _pump()

    _, _, width, height = _window_rect(frameless_window)
    assert _client_size(frameless_window) == (width, height)
    assert _hit_test(frameless_window, 2, height // 2) == HTCLIENT
    assert _hit_test(frameless_window, width - 3, height // 2) == HTCLIENT


def _client_origin_screen(window):
    """客户区 (0,0) 的屏幕坐标（用于验证 winit 的 1px 顶部非客户区）"""
    point = wintypes.POINT(0, 0)
    _user32().ClientToScreen(window.handle, ctypes.byref(point))
    return (point.x, point.y)


def test_undecorated_shadow_uses_1px_top_nc_inset(frameless_window):
    """对齐 winit：无标题栏 + 系统边框时顶部留 1px 非客户区触发 DWM 投影"""
    frameless_window.set_frame_visible(True)
    _pump()

    left, top, width, height = _window_rect(frameless_window)
    origin_x, origin_y = _client_origin_screen(frameless_window)
    assert (origin_x, origin_y) == (left, top + 1)
    assert _client_size(frameless_window) == (width, height)

    # 去掉系统边框：不再留 1px，客户区从窗口顶部开始
    frameless_window.set_frame_visible(False)
    _pump()
    left, top, _, _ = _window_rect(frameless_window)
    assert _client_origin_screen(frameless_window) == (left, top)


def test_frame_visible_query_round_trip():
    """is_frame_visible 与 set_frame_visible 往返一致（默认保留系统边框）"""
    window = _new_windows_window("frame-query", 240, 160)
    try:
        assert window.is_frame_visible() is True
        window.set_frame_visible(False)
        assert window.is_frame_visible() is False
        window.set_frame_visible(True)
        assert window.is_frame_visible() is True
    finally:
        window.destroy()


def test_fullscreen_round_trip_preserves_frame_state():
    """全屏退出后按当前 title_bar / frame 重算样式，不回滚全屏期间的修改"""
    window = _new_windows_window("frame-fullscreen", 320, 200)
    try:
        window.show()
        window.set_title_bar_visible(False)
        window.set_frame_visible(False)
        _pump()
        assert not (_style(window) & WS_THICKFRAME)

        # 全屏期间切回保留系统边框
        window.enter_fullscreen()
        _pump()
        window.set_frame_visible(True)
        window.exit_fullscreen()
        _pump()

        assert window.is_frame_visible() is True
        assert _style(window) & WS_THICKFRAME
        # caption 样式位始终保留（winit）：无标题栏由 WM_NCCALCSIZE 表达
        assert _style(window) & WS_CAPTION
    finally:
        window.destroy()
