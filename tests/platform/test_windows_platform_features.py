"""测试 Windows 平台实现的新功能

仅在 Windows 上运行。覆盖：
- WindowsSystem 门面（hotkeys/theme/clipboard property）
- WindowsClipboard 富内容（HTML / 文本 / 文件）
- WindowsHotkeys 注册/注销/清理
- WindowsSystemTheme 强调色 / 暗黑模式
- WindowsWindowManager 显示器枚举

避免依赖 GUI 事件循环；仅验证 API 契约与数据完整性。
"""

import sys

import pytest

# Windows-only：非 Windows 平台跳过本模块
pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows-specific platform tests",
)


# ==================== WindowsSystem 门面 ====================


def test_windows_system_facade_exposes_hotkeys():
    from lyncui.platform.windows.system import WindowsSystem

    s = WindowsSystem()
    assert s.hotkeys is not None
    # 类型契约：至少应具备 register/unregister/cleanup 方法
    assert hasattr(s.hotkeys, "register")
    assert hasattr(s.hotkeys, "unregister")
    assert hasattr(s.hotkeys, "cleanup")


def test_windows_system_facade_exposes_theme():
    from lyncui.platform.windows.system import WindowsSystem

    s = WindowsSystem()
    assert s.theme is not None
    assert hasattr(s.theme, "is_dark_mode")
    assert hasattr(s.theme, "get_accent_color")


def test_windows_system_facade_exposes_clipboard():
    from lyncui.platform.windows.system import WindowsSystem

    s = WindowsSystem()
    assert s.clipboard is not None
    assert hasattr(s.clipboard, "set_rich")
    assert hasattr(s.clipboard, "get_rich")


def test_windows_system_facade_cleanup_does_not_raise():
    from lyncui.platform.windows.system import WindowsSystem

    s = WindowsSystem()
    # cleanup 应清理 tray + hotkeys，不应抛异常
    s.cleanup()


# ==================== WindowsClipboard 富内容 ====================


@pytest.fixture
def clipboard():
    from lyncui.platform.windows.system import WindowsSystem

    s = WindowsSystem()
    yield s.clipboard


def test_clipboard_html_round_trip(clipboard):
    """set_html 写入 → get_html 读取应保持 HTML 片段完整"""
    html = "<b>Hello</b>"
    assert clipboard.set_html(html, "Hello") is True
    got = clipboard.get_html()
    assert got is not None
    assert "Hello" in got  # 至少应包含片段内容


def test_clipboard_get_rich_returns_text_and_html(clipboard):
    """get_rich 应同时返回 text 与 html 字段（修复后的回归测试）

    历史缺陷：get_rich 调用 get_text() 内部 CloseClipboard 关闭了外层会话，
    导致后续 _get_html_internal 等读取失败返回 None。
    """
    clipboard.set_html("<i>rich</i>", "rich")
    d = clipboard.get_rich()
    assert d.text == "rich"
    # html 字段不应为 None（修复后）
    assert d.html is not None
    assert "rich" in d.html


def test_clipboard_text_round_trip(clipboard):
    clipboard.set_text("plain text 测试")
    assert clipboard.get_text() == "plain text 测试"


def test_clipboard_clear(clipboard):
    """clear 后剪贴板富内容字段应为空"""
    clipboard.set_text("to be cleared")
    assert clipboard.clear() is True
    # get_text 应返回空字符串（无内容）
    assert clipboard.get_text() == ""


def test_clipboard_get_text_internal_does_not_close_clipboard(clipboard):
    """_get_text_internal 不应调用 CloseClipboard（避免影响外层 OpenClipboard 块）

    通过间接方式验证：在 OpenClipboard 块中调用 _get_text_internal，
    紧接着应仍能成功 GetClipboardData（说明剪贴板仍打开）。
    """

    from lyncui.platform.windows.system import user32

    clipboard.set_text("internal test")
    assert user32.OpenClipboard(None)
    try:
        # 调用内部方法（不应关闭剪贴板）
        text = clipboard._get_text_internal()
        assert text == "internal test"
        # 验证剪贴板仍打开：可继续查询格式可用性
        assert user32.IsClipboardFormatAvailable(13)  # CF_UNICODETEXT
    finally:
        user32.CloseClipboard()


# ==================== WindowsHotkeys ====================


def test_hotkey_register_and_unregister():
    from lyncui.platform.windows.system import WindowsSystem

    s = WindowsSystem()
    hk = s.hotkeys
    VK_F9 = 0x78
    MOD_CONTROL = 0x0002
    MOD_NOREPEAT = 0x4000

    # 注册
    assert hk.register(1, MOD_CONTROL | MOD_NOREPEAT, VK_F9, lambda: None) is True
    assert hk.is_registered(1) is True

    # 注销
    assert hk.unregister(1) is True
    assert hk.is_registered(1) is False

    hk.cleanup()


def test_hotkey_double_register_same_id_fails():
    """同一 hotkey_id 二次注册应失败"""
    from lyncui.platform.windows.system import WindowsSystem

    s = WindowsSystem()
    hk = s.hotkeys
    VK_F8 = 0x77
    MOD_ALT = 0x0001

    assert hk.register(2, MOD_ALT, VK_F8, lambda: None) is True
    # 重复注册同 id 应失败
    assert hk.register(2, MOD_ALT, VK_F8, lambda: None) is False

    hk.unregister(2)
    hk.cleanup()


def test_hotkey_unregister_nonexistent_returns_false():
    from lyncui.platform.windows.system import WindowsSystem

    s = WindowsSystem()
    assert s.hotkeys.unregister(999) is False
    s.hotkeys.cleanup()


def test_hotkey_cleanup_unregisters_all():
    from lyncui.platform.windows.system import WindowsSystem

    s = WindowsSystem()
    hk = s.hotkeys
    VK_F7 = 0x76
    MOD_SHIFT = 0x0004

    for hid in (10, 11, 12):
        hk.register(hid, MOD_SHIFT, VK_F7, lambda: None)

    hk.cleanup()
    # cleanup 后所有快捷键应已注销
    assert hk.is_registered(10) is False
    assert hk.is_registered(11) is False
    assert hk.is_registered(12) is False


# ==================== WindowsSystemTheme ====================


def test_theme_is_dark_mode_returns_bool():
    from lyncui.platform.windows.system import WindowsSystemTheme

    t = WindowsSystemTheme()
    assert isinstance(t.is_dark_mode(), bool)


def test_theme_get_accent_color_returns_color_or_none():
    """get_accent_color 应返回 Color 实例（修复后不再抛 OSError）

    修复方式：优先从注册表 HKCU\\Software\\Microsoft\\Windows\\DWM\\ColorizationColor
    读取（最稳定），dwmapi 调用作为兜底。
    """
    from lyncui.platform.windows.system import WindowsSystemTheme

    t = WindowsSystemTheme()
    c = t.get_accent_color()
    # 应返回 Color 实例（不是 None）— 这是修复后的关键验收点
    assert c is not None
    assert hasattr(c, "r") and hasattr(c, "g") and hasattr(c, "b")
    # RGB 各分量在合法范围
    assert 0 <= c.r <= 255
    assert 0 <= c.g <= 255
    assert 0 <= c.b <= 255


def test_theme_accent_color_matches_registry():
    """get_accent_color 返回的 RGB 应与注册表值一致"""
    import winreg

    from lyncui.platform.windows.system import WindowsSystemTheme

    t = WindowsSystemTheme()
    color = t.get_accent_color()
    assert color is not None

    # 直接读注册表验证
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\DWM", 0, winreg.KEY_READ)
    try:
        value, _ = winreg.QueryValueEx(key, "ColorizationColor")
    finally:
        winreg.CloseKey(key)
    argb = value & 0xFFFFFFFF
    assert color.r == ((argb >> 16) & 0xFF)
    assert color.g == ((argb >> 8) & 0xFF)
    assert color.b == (argb & 0xFF)


def test_theme_get_theme_info():
    from lyncui.platform.windows.system import WindowsSystemTheme

    t = WindowsSystemTheme()
    info = t.get_theme_info()
    assert info is not None
    assert hasattr(info, "is_dark_mode")
    assert hasattr(info, "accent_color")


def test_theme_set_callback_accepts_callable_and_none():
    from lyncui.platform.windows.system import WindowsSystemTheme

    t = WindowsSystemTheme()
    t.set_theme_change_callback(lambda evt, info: None)
    t.set_theme_change_callback(None)  # 取消回调不应抛异常


# ==================== WindowsWindowManager 显示器枚举 ====================


def test_get_monitors_returns_non_empty_list():
    from lyncui.platform.windows.window_manager import WindowsWindowManager

    w = WindowsWindowManager()
    monitors = w.get_monitors()
    assert isinstance(monitors, list)
    assert len(monitors) >= 1  # 至少一个显示器


def test_get_monitors_returns_monitor_info_objects():
    from lyncui.platform.window import MonitorInfo
    from lyncui.platform.windows.window_manager import WindowsWindowManager

    w = WindowsWindowManager()
    monitors = w.get_monitors()
    for m in monitors:
        assert isinstance(m, MonitorInfo)
        assert m.name  # 设备名非空
        assert m.dpi_scale > 0
        assert m.refresh_rate > 0
        # 工作区与屏幕矩形均为 Rect 实例
        assert m.work_rect is not None
        assert m.monitor_rect is not None


def test_get_monitors_has_primary_monitor():
    """至少一个显示器应标记为主显示器"""
    from lyncui.platform.windows.window_manager import WindowsWindowManager

    w = WindowsWindowManager()
    monitors = w.get_monitors()
    primaries = [m for m in monitors if m.is_primary]
    assert len(primaries) >= 1


def test_get_monitor_info_with_valid_id():
    from lyncui.platform.windows.window_manager import WindowsWindowManager

    w = WindowsWindowManager()
    monitors = w.get_monitors()
    monitor = monitors[0]
    info = w.get_monitor_info(monitor.id)
    assert info is not None
    assert info.id == monitor.id
    assert info.handle == monitor.handle
    # Windows 实现细节：id 等于 HMONITOR 整数值（调用方不得依赖）
    assert info.id == int(monitor.handle)


def test_get_monitor_info_with_invalid_id_returns_none():
    from lyncui.platform.windows.window_manager import WindowsWindowManager

    w = WindowsWindowManager()
    # 0xdeadbeef 几乎肯定不是有效 HMONITOR
    assert w.get_monitor_info(0xDEADBEEF) is None


# ==================== DwmGetColorizationColor 修复回归测试 ====================


def test_dwmapi_module_level_singleton_available():
    """模块级 dwmapi 探测标志应非 None（桌面版 Windows 始终可用）"""
    from lyncui.platform.windows import system as mod

    assert mod.dwmapi is not None


def test_read_accent_color_from_registry_returns_uint():
    """静态方法 _read_accent_color_from_registry 应返回 0xFFFFFFFF 范围内的整数"""
    from lyncui.platform.windows.system import WindowsSystemTheme

    val = WindowsSystemTheme._read_accent_color_from_registry()
    assert val is not None
    assert 0 <= val <= 0xFFFFFFFF
