"""HeadlessSystem

``ISystem`` 的纯 Python 桩实现，含子接口桩（托盘/剪贴板/对话框/自启动/热键/主题）。

设计要点：
- **不依赖 Win32**：所有子模块仅记录调用、返回 sensible defaults。
- **剪贴板真实工作**：``set_text`` / ``get_text`` 在内存中存储，便于测试剪贴板相关功能。
- **主题可配置**：``HeadlessTheme`` 暴露 ``set_dark_mode()`` / ``set_accent_color()`` 便于测试主题切换。
- **可注入为全局单例**：``install_as_global_singleton()`` 替换 ``lyncui.platform._system_instance``，
  使 ``get_system()`` 返回 headless 实例——用于测试 ``Window.system`` / ``bind_tray`` 等。
"""

from typing import Any, Callable, List, Optional, Union

from ...core.events import ImePurpose  # noqa: F401  (保持导入稳定)
from ...core.graphics import Color, Rect
from ..system import (
    ActivationReason,
    ClipboardData,
    HotkeySpec,
    IAutostart,
    IClipboard,
    IHotkeys,
    ISystem,
    ISystemDialogs,
    ISystemTheme,
    ISystemTray,
    NotificationIcon,
    SystemThemeEvent,
    SystemThemeInfo,
    TrayMenuItem,
)
from ..window import IWindow, MonitorInfo


class HeadlessTray(ISystemTray):
    """托盘子系统桩：记录调用，不显示真实图标。"""

    def __init__(self):
        self.calls: List[dict] = []
        self._visible: bool = False
        self._tooltip: str = ""
        self._icon: Any = None
        self._menu_items: List[TrayMenuItem] = []
        self._on_double_click: Optional[Callable] = None
        self._on_activate: Optional[Callable] = None

    def init(
        self,
        tooltip: str = "",
        icon=None,
        icon_width: int = 0,
        icon_height: int = 0,
        on_double_click: Optional[Callable] = None,
        on_activate: Optional[Callable[[ActivationReason], None]] = None,
        menu_items: Optional[List[TrayMenuItem]] = None,
    ):
        self._tooltip = tooltip
        self._icon = icon
        self._on_double_click = on_double_click
        self._on_activate = on_activate
        self._menu_items = list(menu_items) if menu_items else []
        self.calls.append({"method": "init", "tooltip": tooltip})

    def show(self):
        self._visible = True
        self.calls.append({"method": "show"})

    def hide(self):
        self._visible = False
        self.calls.append({"method": "hide"})

    def is_visible(self) -> bool:
        return self._visible

    def is_available(self) -> bool:
        return True

    def set_icon(self, icon, width: int = 0, height: int = 0):
        self._icon = icon
        self.calls.append({"method": "set_icon"})

    def set_tooltip(self, tooltip: str):
        self._tooltip = tooltip
        self.calls.append({"method": "set_tooltip", "tooltip": tooltip})

    def set_menu(self, items: List[TrayMenuItem]):
        self._menu_items = list(items)
        self.calls.append({"method": "set_menu", "count": len(items)})

    def set_double_click_callback(self, callback: Optional[Callable]):
        self._on_double_click = callback
        self.calls.append({"method": "set_double_click_callback"})

    def set_activate_callback(self, callback: Optional[Callable[[ActivationReason], None]]):
        self._on_activate = callback
        self.calls.append({"method": "set_activate_callback"})

    def show_notification(
        self, title: str, message: str, icon: NotificationIcon = NotificationIcon.NONE, timeout_ms: int = 10000
    ):
        self.calls.append(
            {"method": "show_notification", "title": title, "message": message, "icon": icon}
        )

    def cleanup(self):
        self._visible = False
        self.calls.append({"method": "cleanup"})


class HeadlessClipboard(IClipboard):
    """剪贴板桩：``set_text`` / ``get_text`` 真实工作（内存存储），便于测试剪贴板相关功能。"""

    def __init__(self):
        self._text: str = ""
        self._image: Optional[tuple] = None
        self._files: List[str] = []
        self._html: Optional[str] = None
        self.calls: List[dict] = []

    def set_text(self, text: str) -> bool:
        self._text = text
        self.calls.append({"method": "set_text", "text": text})
        return True

    def get_text(self) -> str:
        self.calls.append({"method": "get_text"})
        return self._text

    def set_rich(self, data: ClipboardData) -> bool:
        if data.text is not None:
            self._text = data.text
        if data.image_bgra is not None:
            self._image = (data.image_bgra, data.image_width, data.image_height)
        if data.files is not None:
            self._files = list(data.files)
        if data.html is not None:
            self._html = data.html
        self.calls.append({"method": "set_rich"})
        return True

    def get_rich(self) -> ClipboardData:
        self.calls.append({"method": "get_rich"})
        return ClipboardData(
            text=self._text or None,
            image_bgra=self._image[0] if self._image else None,
            image_width=self._image[1] if self._image else 0,
            image_height=self._image[2] if self._image else 0,
            files=list(self._files) if self._files else None,
            html=self._html,
        )

    def set_image(self, bgra_data: bytes, width: int, height: int) -> bool:
        self._image = (bgra_data, width, height)
        self.calls.append({"method": "set_image"})
        return True

    def get_image(self) -> Optional[tuple]:
        self.calls.append({"method": "get_image"})
        return self._image

    def set_files(self, files: List[str]) -> bool:
        self._files = list(files)
        self.calls.append({"method": "set_files", "count": len(files)})
        return True

    def get_files(self) -> List[str]:
        self.calls.append({"method": "get_files"})
        return list(self._files)

    def set_html(self, html: str, text: str = "") -> bool:
        self._html = html
        if text:
            self._text = text
        self.calls.append({"method": "set_html"})
        return True

    def get_html(self) -> Optional[str]:
        self.calls.append({"method": "get_html"})
        return self._html

    def clear(self) -> bool:
        self._text = ""
        self._image = None
        self._files = []
        self._html = None
        self.calls.append({"method": "clear"})
        return True


class HeadlessDialogs(ISystemDialogs):
    """对话框桩：记录调用，返回可配置结果。"""

    def __init__(self):
        self.calls: List[dict] = []
        # 可配置的返回值
        self.confirm_result: bool = True
        self.open_file_result: Optional[Union[str, List[str]]] = None
        self.save_file_result: Optional[str] = "dummy.txt"
        self.open_folder_result: Optional[str] = "C:\\dummy"

    def show_confirm(
        self,
        title: str,
        message: str,
        icon: NotificationIcon = NotificationIcon.NONE,
        *,
        owner: Optional[IWindow] = None,
    ) -> bool:
        self.calls.append({"method": "show_confirm", "title": title, "message": message, "owner": owner})
        return self.confirm_result

    def open_file(
        self,
        title: str = "打开文件",
        filters: Optional[list] = None,
        initial_dir: str = "",
        multi_select: bool = False,
        *,
        owner: Optional[IWindow] = None,
    ) -> Optional[Union[str, List[str]]]:
        self.calls.append({"method": "open_file", "title": title, "multi_select": multi_select, "owner": owner})
        return self.open_file_result

    def save_file(
        self,
        title: str = "保存文件",
        filters: Optional[list] = None,
        initial_dir: str = "",
        default_extension: str = "",
        default_filename: str = "",
        *,
        owner: Optional[IWindow] = None,
    ) -> Optional[str]:
        self.calls.append({"method": "save_file", "title": title, "owner": owner})
        return self.save_file_result

    def open_folder(
        self,
        title: str = "选择文件夹",
        initial_dir: str = "",
        *,
        owner: Optional[IWindow] = None,
    ) -> Optional[str]:
        self.calls.append({"method": "open_folder", "title": title, "owner": owner})
        return self.open_folder_result


class HeadlessAutostart(IAutostart):
    """开机自启动桩：记录注册状态，返回成功。"""

    def __init__(self):
        self.calls: List[dict] = []
        self._entries: dict = {}

    def enable(self, name: str, exec_path: str, args: str = "") -> bool:
        self._entries[name] = {"exec_path": exec_path, "args": args}
        self.calls.append({"method": "enable", "name": name})
        return True

    def disable(self, name: str) -> bool:
        self._entries.pop(name, None)
        self.calls.append({"method": "disable", "name": name})
        return True

    def is_enabled(self, name: str) -> bool:
        return name in self._entries

    def get_exec_path(self, name: str) -> str:
        entry = self._entries.get(name)
        return entry["exec_path"] if entry else ""


class HeadlessHotkeys(IHotkeys):
    """全局快捷键桩：记录注册，可触发回调（供测试模拟热键）。"""

    def __init__(self):
        self.calls: List[dict] = []
        self._hotkeys: dict = {}

    def register(self, hotkey_id: int, modifiers: int, key, callback: Callable) -> bool:
        self._hotkeys[hotkey_id] = HotkeySpec(id=hotkey_id, modifiers=int(modifiers), key=key, callback=callback)
        self.calls.append({"method": "register", "id": hotkey_id})
        return True

    def unregister(self, hotkey_id: int) -> bool:
        existed = self._hotkeys.pop(hotkey_id, None) is not None
        self.calls.append({"method": "unregister", "id": hotkey_id})
        return existed

    def unregister_all(self):
        self._hotkeys.clear()
        self.calls.append({"method": "unregister_all"})

    def is_registered(self, hotkey_id: int) -> bool:
        return hotkey_id in self._hotkeys

    def trigger(self, hotkey_id: int) -> bool:
        """测试辅助：手动触发已注册的热键回调。"""
        spec = self._hotkeys.get(hotkey_id)
        if spec and spec.callback:
            spec.callback()
            return True
        return False


class HeadlessTheme(ISystemTheme):
    """系统主题桩：可配置暗黑模式与强调色。"""

    def __init__(self, is_dark_mode: bool = False, accent_color: Optional[Color] = None):
        self._is_dark_mode = is_dark_mode
        self._accent_color = accent_color or Color.from_rgb(64, 158, 255)
        self._reduced_motion = False
        self._callback: Optional[Callable] = None
        self.calls: List[dict] = []

    def get_theme_info(self) -> SystemThemeInfo:
        return SystemThemeInfo(is_dark_mode=self._is_dark_mode, accent_color=self._accent_color)

    def is_dark_mode(self) -> bool:
        return self._is_dark_mode

    def is_reduced_motion(self) -> bool:
        return self._reduced_motion

    def set_reduced_motion(self, reduced: bool) -> None:
        """测试辅助：模拟系统「减少动态效果」偏好。"""
        self._reduced_motion = bool(reduced)

    def get_accent_color(self) -> Optional[Color]:
        return self._accent_color

    def set_theme_change_callback(self, callback: Optional[Callable[[SystemThemeEvent, SystemThemeInfo], None]]):
        self._callback = callback
        self.calls.append({"method": "set_theme_change_callback"})

    def refresh_from_system(self) -> None:
        """ISystemTheme 契约：无外部系统可重读，仅记录调用（测试可断言）。

        主题变化在桩实现中由测试辅助 ``set_dark_mode()`` / ``set_accent_color()``
        主动触发回调，本方法保留抽象契约完整性。
        """
        self.calls.append({"method": "refresh_from_system"})

    # === 测试辅助：可主动改变主题并通知回调 ===

    def set_dark_mode(self, is_dark: bool):
        """测试辅助：改变暗黑模式并触发回调。"""
        old = self._is_dark_mode
        self._is_dark_mode = is_dark
        if old != is_dark and self._callback is not None:
            self._callback(SystemThemeEvent.DARK_MODE_CHANGED, self.get_theme_info())

    def set_accent_color(self, color: Color):
        """测试辅助：改变强调色并触发回调。"""
        old = self._accent_color
        self._accent_color = color
        if old != color and self._callback is not None:
            self._callback(SystemThemeEvent.ACCENT_COLOR_CHANGED, self.get_theme_info())


class HeadlessSystem(ISystem):
    """``ISystem`` 的桩实现，组合所有子服务桩。

    用法::

        system = HeadlessSystem()
        system.clipboard.set_text("hello")
        assert system.clipboard.get_text() == "hello"

    可通过 ``install_as_global_singleton()`` 替换全局 ``get_system()`` 单例，
    用于测试 ``Window.system`` / ``bind_tray`` 等依赖全局单例的代码路径。
    """

    def __init__(self):
        self._tray = HeadlessTray()
        self._clipboard = HeadlessClipboard()
        self._dialogs = HeadlessDialogs()
        self._autostart = HeadlessAutostart()
        self._hotkeys = HeadlessHotkeys()
        self._theme = HeadlessTheme()
        # 全局鼠标/显示器状态（可配置）
        self._cursor_position: tuple = (0, 0)
        self._mouse_buttons_pressed: dict = {"left": False, "right": False, "middle": False}
        self._monitors: List[MonitorInfo] = [
            MonitorInfo(
                handle=1,
                id=1,
                name="\\\\.\\HEADLESS1",
                is_primary=True,
                work_rect=Rect(0, 0, 1920, 1080),
                monitor_rect=Rect(0, 0, 1920, 1080),
                dpi_scale=1.0,
                refresh_rate=60,
            )
        ]
        self.calls: List[dict] = []

    # === ISystem 属性 ===

    @property
    def tray(self) -> HeadlessTray:
        return self._tray

    @property
    def clipboard(self) -> HeadlessClipboard:
        return self._clipboard

    @property
    def dialogs(self) -> HeadlessDialogs:
        return self._dialogs

    @property
    def autostart(self) -> HeadlessAutostart:
        return self._autostart

    @property
    def hotkeys(self) -> HeadlessHotkeys:
        return self._hotkeys

    @property
    def theme(self) -> HeadlessTheme:
        return self._theme

    # === 进程级窗口无关方法 ===

    def get_cursor_position(self) -> tuple:
        return self._cursor_position

    def is_mouse_button_pressed(self, button: str = "left") -> bool:
        return bool(self._mouse_buttons_pressed.get(button, False))

    def open_url(self, url: str) -> bool:
        """headless 不启动外部程序：仅记录调用并返回 True。"""
        self.calls.append({"method": "open_url", "url": url})
        return True

    def get_monitors(self) -> List[MonitorInfo]:
        return list(self._monitors)

    def get_monitor_info(self, monitor_id: int) -> Optional[MonitorInfo]:
        for m in self._monitors:
            if m.id == monitor_id:
                return m
        return None

    def cleanup(self):
        self._tray.cleanup()
        self._hotkeys.unregister_all()
        self.calls.append({"method": "cleanup"})

    # === 测试辅助 ===

    def set_cursor_position(self, x: int, y: int):
        """测试辅助：配置全局鼠标光标位置。"""
        self._cursor_position = (x, y)

    def set_mouse_button_pressed(self, button: str, pressed: bool):
        """测试辅助：配置鼠标按键按下状态。"""
        self._mouse_buttons_pressed[button] = pressed

    def install_as_global_singleton(self) -> None:
        """替换 ``lyncui.platform._system_instance``，使 ``get_system()`` 返回本实例。

        用于测试 ``Window.system`` / ``bind_tray`` 等通过 ``get_system()`` 获取单例的代码路径。
        测试应在 teardown 时调用 ``shutdown_system()`` 清理。
        """
        # 直接修改 platform 包的私有全局变量
        import lyncui.platform as platform_mod

        platform_mod._system_instance = self
