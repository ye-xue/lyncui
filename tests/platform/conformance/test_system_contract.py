"""ISystem 接口契约（headless 与 windows 双后端参数化）

同一组契约断言跑两套后端，验证子模块装配、进程级只读方法的行为形状，
以及"无状态/幂等"语义（不触碰注册表写入、托盘显示等有副作用操作）。
"""

from lyncui.core import Color
from lyncui.platform.system import (
    IAutostart,
    IClipboard,
    IHotkeys,
    ISystem,
    ISystemDialogs,
    ISystemTheme,
    ISystemTray,
    SystemThemeInfo,
)
from lyncui.platform.window import MonitorInfo


class TestSystemContract:
    def test_subclass_and_submodules(self, system):
        assert isinstance(system, ISystem)
        expected = (
            (system.tray, ISystemTray),
            (system.clipboard, IClipboard),
            (system.dialogs, ISystemDialogs),
            (system.autostart, IAutostart),
            (system.hotkeys, IHotkeys),
            (system.theme, ISystemTheme),
        )
        for submodule, abc in expected:
            assert isinstance(submodule, abc)

    def test_submodule_access_stable(self, system):
        """同一 system 实例多次访问子模块应返回同一对象。"""
        assert system.tray is system.tray
        assert system.clipboard is system.clipboard
        assert system.dialogs is system.dialogs
        assert system.autostart is system.autostart
        assert system.hotkeys is system.hotkeys
        assert system.theme is system.theme

    # ==================== 显示器 ====================

    def test_monitors_shape(self, system):
        monitors = system.get_monitors()
        assert isinstance(monitors, list)
        assert monitors, "至少应枚举出一个显示器"
        for monitor in monitors:
            assert isinstance(monitor, MonitorInfo)
            assert isinstance(monitor.id, int) and monitor.id != 0
            assert monitor.name
            assert monitor.dpi_scale > 0
            assert monitor.refresh_rate > 0
            assert monitor.work_rect is not None
            assert monitor.monitor_rect is not None

    def test_monitor_info_lookup_round_trip(self, system):
        monitor = system.get_monitors()[0]
        info = system.get_monitor_info(monitor.id)
        assert info is not None
        assert info.id == monitor.id
        assert info.handle == monitor.handle
        assert info.name == monitor.name

    def test_monitor_info_invalid_handle_returns_none(self, system):
        assert system.get_monitor_info(0xDEADBEEF) is None

    # ==================== 光标 / 鼠标 ====================

    def test_cursor_position_shape(self, system):
        position = system.get_cursor_position()
        assert isinstance(position, tuple)
        assert len(position) == 2
        assert all(isinstance(value, int) for value in position)

    def test_mouse_button_states_are_booleans(self, system):
        # 仅验证契约形状：不测未知按键名（Windows 会回退到 left，headless 返回 False）
        for button in ("left", "right", "middle"):
            assert isinstance(system.is_mouse_button_pressed(button), bool)

    # ==================== 主题 ====================

    def test_theme_info_shape(self, system):
        info = system.theme.get_theme_info()
        assert isinstance(info, SystemThemeInfo)
        assert isinstance(info.is_dark_mode, bool)
        assert isinstance(system.theme.is_dark_mode(), bool)
        accent = system.theme.get_accent_color()
        assert accent is None or isinstance(accent, Color)

    def test_theme_refresh_from_system_safe(self, system):
        # 无变化时应静默；至少不应抛异常
        system.theme.refresh_from_system()

    # ==================== 快捷键 ====================

    def test_hotkeys_unknown_id_semantics(self, system):
        assert system.hotkeys.is_registered(9999) is False
        assert system.hotkeys.unregister(9999) is False

    # ==================== 托盘 / 对话框 / 自启动 ====================

    def test_tray_availability_is_boolean(self, system):
        assert isinstance(system.tray.is_available(), bool)

    def test_dialogs_owner_is_per_call(self, system):
        """owner 随调用传递；进程单例不保存窗口状态"""
        import inspect

        for method_name in ("show_confirm", "open_file", "save_file", "open_folder"):
            sig = inspect.signature(getattr(ISystemDialogs, method_name))
            assert "owner" in sig.parameters
        assert "set_owner_window" not in ISystemDialogs.__abstractmethods__

        for method_name in ("show_confirm", "open_file", "save_file", "open_folder"):
            sig = inspect.signature(getattr(type(system.dialogs), method_name))
            assert "owner" in sig.parameters

    def test_autostart_unknown_name(self, system):
        name = "LyncUI_Conformance_NoSuchEntry"
        assert system.autostart.is_enabled(name) is False
        assert system.autostart.get_exec_path(name) == ""

    # ==================== 生命周期 ====================

    def test_cleanup_idempotent(self, system):
        system.cleanup()
        system.cleanup()
