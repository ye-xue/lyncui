"""测试系统服务门面与子模块抽象接口

覆盖平台/系统服务重构系列提交（bb7df10 / 8647f1b / 732b913 等）：
- ISystemTray / IClipboard / ISystemDialogs / IAutostart / IHotkeys / ISystemTheme
  抽象方法存在性（ABCMeta 强制子类实现）
- ISystem 门面属性（tray/clipboard/dialogs/autostart/hotkeys/theme）
- 平台工厂函数 get_system() 单例与 shutdown_system() 清理
- WindowsAutoStart 4 个方法（通过 winreg mock，不触碰真实注册表）
- WindowsSystem 门面暴露 autostart/tray/dialogs 子模块
"""

import sys
from unittest import mock

import pytest

import lyncui.platform as platform_mod
from lyncui.platform import (
    ActivationReason,
    ClipboardData,
    HotkeyModifiers,
    HotkeySpec,
    IAutostart,
    IClipboard,
    IHotkeys,
    ISystem,
    ISystemDialogs,
    ISystemTheme,
    ISystemTray,
    Key,
    NotificationIcon,
    SystemThemeEvent,
    SystemThemeInfo,
    TrayMenuItem,
    get_system,
    shutdown_system,
)

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows-specific platform tests",
)


# ==================== 辅助函数 ====================


def _abstract_method_names(cls) -> set:
    """收集类（含继承链）所有 @abstractmethod 方法/属性名

    优先使用 ABCMeta 维护的 __abstractmethods__（包含抽象 property），
    回退到扫描 vars 查找 __isabstractmethod__ 标记。
    """
    result = set(getattr(cls, "__abstractmethods__", set()))
    for base in cls.__mro__:
        for name, val in vars(base).items():
            if getattr(val, "__isabstractmethod__", False):
                result.add(name)
    return result


# ==================== 子接口抽象方法存在性 ====================


class TestSubInterfaceAbstractMethods:
    """各子接口应为 ABC 且声明了契约方法"""

    def test_isystem_tray_is_abstract(self):
        with pytest.raises(TypeError):
            ISystemTray()

    def test_isystem_tray_abstract_methods(self):
        abs_methods = _abstract_method_names(ISystemTray)
        expected = {
            "init",
            "show",
            "hide",
            "is_visible",
            "is_available",
            "set_icon",
            "set_tooltip",
            "set_menu",
            "set_double_click_callback",
            "set_activate_callback",
            "show_notification",
            "cleanup",
        }
        assert expected.issubset(abs_methods), f"missing: {expected - abs_methods}"

    def test_iclipboard_is_abstract(self):
        with pytest.raises(TypeError):
            IClipboard()

    def test_iclipboard_abstract_methods(self):
        abs_methods = _abstract_method_names(IClipboard)
        expected = {
            "set_text",
            "get_text",
            "set_rich",
            "get_rich",
            "set_image",
            "get_image",
            "set_files",
            "get_files",
            "set_html",
            "get_html",
            "clear",
        }
        assert expected.issubset(abs_methods), f"missing: {expected - abs_methods}"

    def test_isystem_dialogs_is_abstract(self):
        with pytest.raises(TypeError):
            ISystemDialogs()

    def test_isystem_dialogs_abstract_methods(self):
        abs_methods = _abstract_method_names(ISystemDialogs)
        expected = {"show_confirm", "open_file", "save_file", "open_folder"}
        assert expected.issubset(abs_methods), f"missing: {expected - abs_methods}"

    def test_iautostart_is_abstract(self):
        with pytest.raises(TypeError):
            IAutostart()

    def test_iautostart_abstract_methods(self):
        abs_methods = _abstract_method_names(IAutostart)
        expected = {"enable", "disable", "is_enabled", "get_exec_path"}
        assert expected.issubset(abs_methods), f"missing: {expected - abs_methods}"

    def test_ihotkeys_is_abstract(self):
        with pytest.raises(TypeError):
            IHotkeys()

    def test_ihotkeys_abstract_methods(self):
        abs_methods = _abstract_method_names(IHotkeys)
        expected = {"register", "unregister", "unregister_all", "is_registered"}
        assert expected.issubset(abs_methods), f"missing: {expected - abs_methods}"

    def test_isystem_theme_is_abstract(self):
        with pytest.raises(TypeError):
            ISystemTheme()

    def test_isystem_theme_abstract_methods(self):
        abs_methods = _abstract_method_names(ISystemTheme)
        expected = {
            "get_theme_info",
            "is_dark_mode",
            "get_accent_color",
            "set_theme_change_callback",
            "refresh_from_system",
        }
        assert expected.issubset(abs_methods), f"missing: {expected - abs_methods}"


# ==================== ISystem 门面属性契约 ====================


class TestISystemFacadeContract:
    """ISystem 门面应声明 6 个抽象属性作为子模块入口"""

    def test_isystem_is_abstract(self):
        with pytest.raises(TypeError):
            ISystem()

    def test_isystem_declares_submodule_properties(self):
        abs_props = _abstract_method_names(ISystem)
        for name in ("tray", "clipboard", "dialogs", "autostart", "hotkeys", "theme"):
            assert name in abs_props, f"ISystem 缺少子模块属性: {name}"

    def test_isystem_declares_cleanup(self):
        assert "cleanup" in _abstract_method_names(ISystem)


# ==================== 工厂函数 get_system / shutdown_system ====================


@pytest.fixture
def reset_system_singleton():
    """每个测试前后清理全局 system 单例，避免相互污染"""
    shutdown_system()
    yield
    shutdown_system()


class TestSystemFactory:
    """get_system() 单例行为与 shutdown_system() 清理"""

    def test_get_system_returns_singleton(self, reset_system_singleton):
        s1 = get_system()
        s2 = get_system()
        assert s1 is s2

    def test_get_system_returns_isystem_instance(self, reset_system_singleton):
        s = get_system()
        assert isinstance(s, ISystem)

    def test_shutdown_clears_singleton(self, reset_system_singleton):
        s1 = get_system()
        shutdown_system()
        s2 = get_system()
        assert s1 is not s2

    def test_shutdown_when_none_is_noop(self, reset_system_singleton):
        # 未创建单例时 shutdown 不应抛异常
        shutdown_system()
        shutdown_system()

    def test_shutdown_calls_cleanup(self, reset_system_singleton):
        s = get_system()
        with mock.patch.object(s, "cleanup") as m:
            shutdown_system()
            m.assert_called_once()
        # shutdown 后单例已清空，cleanup 不应再被调用
        assert platform_mod._system_instance is None


# ==================== WindowsAutoStart（winreg mock） ====================


@pytest.fixture
def autostart():
    from lyncui.platform.windows.system import WindowsAutoStart

    return WindowsAutoStart()


class TestWindowsAutoStart:
    """WindowsAutoStart 通过 winreg mock 测试，不触碰真实注册表"""

    def test_enable_writes_registry_value(self, autostart):
        """enable 应在 HKCU Run 键下 SetValueEx"""
        with mock.patch("winreg.OpenKey") as open_key, \
             mock.patch("winreg.SetValueEx") as set_value, \
             mock.patch("winreg.CloseKey"):
            open_key.return_value = mock.MagicMock()
            result = autostart.enable("MyApp", "/path/to/app.exe", "--minimized")

            assert result is True
            open_key.assert_called_once()
            # SetValueEx 应被调用，且值为引号包裹的绝对路径 + 参数
            args, _ = set_value.call_args
            assert args[0] is open_key.return_value  # key handle
            assert args[1] == "MyApp"  # name
            assert args[4].startswith('"')  # 路径加引号
            assert "--minimized" in args[4]

    def test_enable_without_args(self, autostart):
        with mock.patch("winreg.OpenKey"), \
             mock.patch("winreg.SetValueEx") as set_value, \
             mock.patch("winreg.CloseKey"):
            autostart.enable("PlainApp", "/path/to/app.exe")
            args, _ = set_value.call_args
            # 无参数时值仅为引号包裹的路径
            assert args[4].count('"') == 2

    def test_enable_returns_false_on_exception(self, autostart):
        with mock.patch("winreg.OpenKey", side_effect=Exception("denied")):
            assert autostart.enable("X", "/p") is False

    def test_disable_deletes_value(self, autostart):
        with mock.patch("winreg.OpenKey") as open_key, \
             mock.patch("winreg.DeleteValue") as delete_value, \
             mock.patch("winreg.CloseKey"):
            open_key.return_value = mock.MagicMock()
            assert autostart.disable("MyApp") is True
            delete_value.assert_called_once()

    def test_disable_returns_true_when_not_found(self, autostart):
        """值不存在时视为已禁用，返回 True"""
        with mock.patch("winreg.OpenKey"), \
             mock.patch("winreg.DeleteValue", side_effect=FileNotFoundError), \
             mock.patch("winreg.CloseKey"):
            assert autostart.disable("NoExist") is True

    def test_disable_returns_false_on_exception(self, autostart):
        with mock.patch("winreg.OpenKey", side_effect=Exception("denied")):
            assert autostart.disable("X") is False

    def test_is_enabled_true_when_value_exists(self, autostart):
        with mock.patch("winreg.OpenKey") as open_key, \
             mock.patch("winreg.QueryValueEx", return_value=('"C:\\app.exe"', None)), \
             mock.patch("winreg.CloseKey"):
            open_key.return_value = mock.MagicMock()
            assert autostart.is_enabled("MyApp") is True

    def test_is_enabled_false_when_not_found(self, autostart):
        with mock.patch("winreg.OpenKey"), \
             mock.patch("winreg.QueryValueEx", side_effect=FileNotFoundError), \
             mock.patch("winreg.CloseKey"):
            assert autostart.is_enabled("NoExist") is False

    def test_is_enabled_false_on_exception(self, autostart):
        with mock.patch("winreg.OpenKey", side_effect=Exception("denied")):
            assert autostart.is_enabled("X") is False

    def test_get_exec_path_quoted(self, autostart):
        with mock.patch("winreg.OpenKey") as open_key, \
             mock.patch("winreg.QueryValueEx", return_value=('"C:\\Program Files\\app.exe" --minimized', None)), \
             mock.patch("winreg.CloseKey"):
            open_key.return_value = mock.MagicMock()
            assert autostart.get_exec_path("MyApp") == "C:\\Program Files\\app.exe"

    def test_get_exec_path_unquoted(self, autostart):
        with mock.patch("winreg.OpenKey") as open_key, \
             mock.patch("winreg.QueryValueEx", return_value=("C:\\app.exe --foo", None)), \
             mock.patch("winreg.CloseKey"):
            open_key.return_value = mock.MagicMock()
            assert autostart.get_exec_path("MyApp") == "C:\\app.exe"

    def test_get_exec_path_empty_when_not_found(self, autostart):
        with mock.patch("winreg.OpenKey"), \
             mock.patch("winreg.QueryValueEx", side_effect=FileNotFoundError), \
             mock.patch("winreg.CloseKey"):
            assert autostart.get_exec_path("NoExist") == ""

    def test_get_exec_path_empty_on_exception(self, autostart):
        with mock.patch("winreg.OpenKey", side_effect=Exception("denied")):
            assert autostart.get_exec_path("X") == ""


# ==================== WindowsSystem 门面暴露子模块 ====================


class TestWindowsSystemFacadeSubmodules:
    """WindowsSystem 应通过属性暴露全部 6 个子模块"""

    def test_exposes_tray(self):
        from lyncui.platform.windows.system import WindowsSystem, WindowsSystemTray

        s = WindowsSystem()
        assert isinstance(s.tray, ISystemTray)
        assert isinstance(s.tray, WindowsSystemTray)

    def test_exposes_clipboard(self):
        from lyncui.platform.windows.system import WindowsClipboard, WindowsSystem

        s = WindowsSystem()
        assert isinstance(s.clipboard, IClipboard)
        assert isinstance(s.clipboard, WindowsClipboard)

    def test_exposes_dialogs(self):
        from lyncui.platform.windows.system import WindowsSystem, WindowsSystemDialogs

        s = WindowsSystem()
        assert isinstance(s.dialogs, ISystemDialogs)
        assert isinstance(s.dialogs, WindowsSystemDialogs)

    def test_exposes_autostart(self):
        from lyncui.platform.windows.system import WindowsAutoStart, WindowsSystem

        s = WindowsSystem()
        assert isinstance(s.autostart, IAutostart)
        assert isinstance(s.autostart, WindowsAutoStart)

    def test_exposes_hotkeys(self):
        from lyncui.platform.windows.system import WindowsHotkeys, WindowsSystem

        s = WindowsSystem()
        assert isinstance(s.hotkeys, IHotkeys)
        assert isinstance(s.hotkeys, WindowsHotkeys)

    def test_exposes_theme(self):
        from lyncui.platform.windows.system import WindowsSystem, WindowsSystemTheme

        s = WindowsSystem()
        assert isinstance(s.theme, ISystemTheme)
        assert isinstance(s.theme, WindowsSystemTheme)

    def test_submodule_instances_are_stable(self):
        """同一 system 实例多次访问应返回同一子模块实例"""
        from lyncui.platform.windows.system import WindowsSystem

        s = WindowsSystem()
        assert s.tray is s.tray
        assert s.autostart is s.autostart
        assert s.clipboard is s.clipboard

    def test_cleanup_does_not_raise(self):
        from lyncui.platform.windows.system import WindowsSystem

        s = WindowsSystem()
        s.cleanup()


# ==================== 值类型与枚举契约 ====================


class TestValueTypes:
    """TrayMenuItem / ClipboardData / HotkeySpec / SystemThemeInfo 数据类契约"""

    def test_tray_menu_item_defaults(self):
        item = TrayMenuItem()
        assert item.text == ""
        assert item.callback is None
        assert item.separator is False
        assert item.enabled is True
        assert item.checked is False

    def test_tray_menu_item_construction(self):
        def cb():
            return None

        item = TrayMenuItem(text="退出", callback=cb, separator=False, enabled=False, checked=True)
        assert item.text == "退出"
        assert item.callback is cb
        assert item.enabled is False
        assert item.checked is True

    def test_clipboard_data_defaults_all_none(self):
        d = ClipboardData()
        assert d.text is None
        assert d.image_bgra is None
        assert d.image_width == 0
        assert d.image_height == 0
        assert d.files is None
        assert d.html is None

    def test_clipboard_data_files_copied(self):
        """files 列表应被拷贝（避免外部修改影响内部状态）"""
        src = ["a.txt", "b.txt"]
        d = ClipboardData(files=src)
        src.append("c.txt")
        assert d.files == ["a.txt", "b.txt"]

    def test_hotkey_spec_construction(self):
        def cb():
            return None

        modifiers = int(HotkeyModifiers.CONTROL) | int(HotkeyModifiers.SHIFT)
        hk = HotkeySpec(id=1, modifiers=modifiers, key=Key.F9, callback=cb)
        assert hk.id == 1
        assert hk.modifiers == 0x6
        assert hk.key == Key.F9
        assert hk.vk == 0x78  # 兼容别名：整数键码
        assert hk.callback is cb

    def test_hotkey_spec_accepts_int_key(self):
        """key 接受 int（枚举数值）构造。"""
        hk = HotkeySpec(id=1, modifiers=0, key=0x78)
        assert hk.vk == 0x78
        assert int(hk.key) == 0x78

    def test_system_theme_info_construction(self):
        info = SystemThemeInfo(is_dark_mode=True)
        assert info.is_dark_mode is True
        assert info.accent_color is None

    def test_notification_icon_enum_values(self):
        assert NotificationIcon.NONE.value != NotificationIcon.INFORMATION.value
        assert NotificationIcon.WARNING in NotificationIcon

    def test_activation_reason_enum_values(self):
        assert ActivationReason.DOUBLE_CLICK in ActivationReason
        assert ActivationReason.TRIGGER in ActivationReason

    def test_system_theme_event_enum_values(self):
        assert SystemThemeEvent.DARK_MODE_CHANGED in SystemThemeEvent
        assert SystemThemeEvent.ACCENT_COLOR_CHANGED in SystemThemeEvent
