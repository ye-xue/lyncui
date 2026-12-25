"""
系统服务抽象接口（进程单例）

ISystem 作为平台层的统一入口，组合系统服务子模块：
托盘/剪贴板/对话框/自启动/热键/主题。
另含窗口无关的进程级方法（显示器枚举/全局光标/全局鼠标）。

窗口相关的进程级方法（消息循环/退出消息）见 IWindow（platform/window.py），
由 Window 通过自身持有的 PlatformWindow 调用。

设计动机：
- 各系统服务都是进程单例，合并为单一门面避免心智负担
- WM_SETTINGCHANGE 等系统消息由 WindowsWindow 转发到 System.theme
- 托盘/热键的隐藏消息窗口与 WindowManager 的窗口类注册可共享进程级资源

每窗口 API 见 IWindow（window.py），Windows 平台由 WindowsWindow 直接调用
Win32 API 实现；WindowsSystem 的进程级窗口无关方法委托 WindowsWindowManager。

跨平台实现对照：
- Windows: Shell_NotifyIconW + 隐藏消息窗口 + MessageBox + 注册表 Run 键 +
           RegisterHotKey + 隐藏消息窗口 + 注册表主题读取
- Linux:   StatusNotifierItem (D-Bus) + ~/.config/autostart/*.desktop +
           X11 GlobalKey + dbus 主题属性
- macOS:   NSStatusItem + ~/Library/LaunchAgents/*.plist +
           Carbon RegisterEventHotKey + NSUserDefaults 主题
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum, auto
from typing import TYPE_CHECKING, Any, Callable, List, Optional, Union

from .keys import HotkeyModifiers, Key
from .window import IWindow, MonitorInfo

if TYPE_CHECKING:
    from ..core.graphics import Color


class NotificationIcon(Enum):
    """通知图标类型"""

    NONE = auto()
    INFORMATION = auto()
    WARNING = auto()
    CRITICAL = auto()


class ActivationReason(Enum):
    """托盘图标激活原因（参考 Qt QSystemTrayIcon::ActivationReason）"""

    UNKNOWN = auto()
    DOUBLE_CLICK = auto()  # 双击
    TRIGGER = auto()  # 单击/选择
    CONTEXT = auto()  # 右键菜单
    MIDDLE_CLICK = auto()  # 中键点击


@dataclass
class TrayMenuItem:
    """托盘菜单项"""

    text: str = ""
    callback: Optional[Callable[[], None]] = None
    separator: bool = False
    enabled: bool = True
    checked: bool = False


# ==================== 子模块抽象接口 ====================


class ISystemTray(ABC):
    """托盘子系统抽象接口

    聚合托盘图标管理与气泡通知（气泡通知复用托盘的隐藏消息窗口与 NOTIFYICONDATAW 结构）。
    托盘是有状态的可视化资源，需显式 show()/hide() 控制生命周期。

    典型用法：构造无参 → 调用 init(...) 一次性配置 → 调用 show() 显示。
    也可通过各 setter 在 show() 前后增量修改单项配置。
    """

    @abstractmethod
    def init(
        self,
        tooltip: str = "",
        icon=None,
        icon_width: int = 0,
        icon_height: int = 0,
        on_double_click: Optional[Callable[[], None]] = None,
        on_activate: Optional[Callable[[ActivationReason], None]] = None,
        menu_items: Optional[List[TrayMenuItem]] = None,
    ):
        """一次性配置托盘参数（应在 show() 之前调用）

        等价于依次调用 set_tooltip / set_icon / set_double_click_callback /
        set_activate_callback / set_menu，便于绑定方一次完成配置。

        Args:
            tooltip: 提示文本
            icon: 图标（str=路径 / bytes=BGRA / int=HICON）
            icon_width: 图标宽度（仅 bytes 类型需要）
            icon_height: 图标高度（仅 bytes 类型需要）
            on_double_click: 双击回调
            on_activate: 激活回调（参数为激活原因）
            menu_items: 右键菜单项列表
        """
        pass

    @abstractmethod
    def show(self):
        """显示托盘图标"""
        pass

    @abstractmethod
    def hide(self):
        """隐藏托盘图标"""
        pass

    @abstractmethod
    def is_visible(self) -> bool:
        """托盘图标是否已显示"""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """当前平台/环境是否支持托盘"""
        pass

    @abstractmethod
    def set_icon(self, icon, width: int = 0, height: int = 0):
        """设置托盘图标

        Args:
            icon: str=文件路径 / bytes=BGRA像素数据 / int=HICON句柄
            width: 图标宽度（仅 bytes 类型需要）
            height: 图标高度（仅 bytes 类型需要）
        """
        pass

    @abstractmethod
    def set_tooltip(self, tooltip: str):
        """设置托盘提示文本"""
        pass

    @abstractmethod
    def set_menu(self, items: List[TrayMenuItem]):
        """设置右键菜单项"""
        pass

    @abstractmethod
    def set_double_click_callback(self, callback: Optional[Callable[[], None]]):
        """设置双击回调"""
        pass

    @abstractmethod
    def set_activate_callback(self, callback: Optional[Callable[[ActivationReason], None]]):
        """设置激活回调（参数为激活原因）"""
        pass

    @abstractmethod
    def show_notification(
        self, title: str, message: str, icon: NotificationIcon = NotificationIcon.NONE, timeout_ms: int = 10000
    ):
        """显示气泡通知（依赖托盘窗口）"""
        pass

    @abstractmethod
    def cleanup(self):
        """清理托盘资源（销毁图标、菜单、隐藏窗口）"""
        pass


class ClipboardData:
    """剪贴板富内容（值类型）

    承载多种格式的剪贴板数据。各字段独立可选：
    - text：纯文本
    - image_bgra / image_width / image_height：BGRA 像素数据
    - files：文件路径列表
    - html：HTML 片段

    可同时承载多种格式（如同时写入 text + html），由 set_rich 一次性提交。
    """

    __slots__ = ("text", "image_bgra", "image_width", "image_height", "files", "html")

    def __init__(
        self,
        text: Optional[str] = None,
        image_bgra: Optional[bytes] = None,
        image_width: int = 0,
        image_height: int = 0,
        files: Optional[List[str]] = None,
        html: Optional[str] = None,
    ):
        self.text = text
        self.image_bgra = image_bgra
        self.image_width = image_width
        self.image_height = image_height
        self.files = list(files) if files is not None else None
        self.html = html


class IClipboard(ABC):
    """剪贴板抽象接口（无状态）

    提供 set_text/get_text 兼容旧接口，并提供富内容 API：
    set_rich/get_rich（多格式批量）、set_image/get_image（图像）、
    set_files/get_files（文件列表）、set_html/get_html（HTML）。
    """

    @abstractmethod
    def set_text(self, text: str) -> bool:
        """复制文本到剪贴板，返回是否成功"""
        pass

    @abstractmethod
    def get_text(self) -> str:
        """从剪贴板获取文本，失败返回空字符串"""
        pass

    @abstractmethod
    def set_rich(self, data: ClipboardData) -> bool:
        """批量写入富内容

        同时写入 ClipboardData 中所有非空字段对应的格式，便于跨应用粘贴时
        优先匹配最丰富的格式。

        Args:
            data: 剪贴板富内容数据

        Returns:
            至少一种格式写入成功返回 True，全部失败返回 False
        """
        pass

    @abstractmethod
    def get_rich(self) -> ClipboardData:
        """读取富内容

        按可用格式填充 ClipboardData 各字段。无任何可用格式时返回默认实例
        （所有字段为 None）。

        Returns:
            ClipboardData 实例
        """
        pass

    @abstractmethod
    def set_image(self, bgra_data: bytes, width: int, height: int) -> bool:
        """写入 BGRA 图像

        Args:
            bgra_data: BGRA 像素数据（从上到下，行序与显示一致）
            width: 图像宽度（像素）
            height: 图像高度（像素）

        Returns:
            写入成功返回 True，失败返回 False
        """
        pass

    @abstractmethod
    def get_image(self) -> Optional[tuple]:
        """读取图像

        Returns:
            (bgra_bytes, width, height) 元组，无图像时返回 None
        """
        pass

    @abstractmethod
    def set_files(self, files: List[str]) -> bool:
        """写入文件列表

        Args:
            files: 文件绝对路径列表

        Returns:
            写入成功返回 True，失败返回 False
        """
        pass

    @abstractmethod
    def get_files(self) -> List[str]:
        """读取文件列表

        Returns:
            文件路径列表，无文件返回空列表
        """
        pass

    @abstractmethod
    def set_html(self, html: str, text: str = "") -> bool:
        """写入 HTML 片段

        Args:
            html: HTML 片段
            text: 纯文本回退（同时写入 CF_TEXT，便于不支持 HTML 的应用）

        Returns:
            写入成功返回 True，失败返回 False
        """
        pass

    @abstractmethod
    def get_html(self) -> Optional[str]:
        """读取 HTML 片段

        Returns:
            HTML 字符串，无 HTML 返回 None
        """
        pass

    @abstractmethod
    def clear(self) -> bool:
        """清空剪贴板所有格式

        Returns:
            清空成功返回 True，失败返回 False
        """
        pass


class ISystemDialogs(ABC):
    """系统对话框抽象接口（文件对话框 + 确认对话框，均为模态）

    ``owner`` 是本次对话框的宿主窗口（``IWindow``）：对话框只在 owner 窗口上
    模态，不保存到进程单例。无窗口场景传 ``None``。
    """

    @abstractmethod
    def show_confirm(
        self,
        title: str,
        message: str,
        icon: NotificationIcon = NotificationIcon.NONE,
        *,
        owner: Optional[IWindow] = None,
    ) -> bool:
        """显示确认对话框，返回用户是否确认"""
        pass

    @abstractmethod
    def open_file(
        self,
        title: str = "打开文件",
        filters: Optional[list] = None,
        initial_dir: str = "",
        multi_select: bool = False,
        *,
        owner: Optional[IWindow] = None,
    ) -> Optional[Union[str, List[str]]]:
        """打开文件选择对话框

        Returns:
            单选返回路径 str，多选返回 List[str]，取消返回 None
        """
        pass

    @abstractmethod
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
        """打开保存文件对话框，取消返回 None"""
        pass

    @abstractmethod
    def open_folder(
        self,
        title: str = "选择文件夹",
        initial_dir: str = "",
        *,
        owner: Optional[IWindow] = None,
    ) -> Optional[str]:
        """打开文件夹选择对话框，取消返回 None"""
        pass


class IAutostart(ABC):
    """开机自启动抽象接口"""

    @abstractmethod
    def enable(self, name: str, exec_path: str, args: str = "") -> bool:
        """启用自启动"""
        pass

    @abstractmethod
    def disable(self, name: str) -> bool:
        """禁用自启动"""
        pass

    @abstractmethod
    def is_enabled(self, name: str) -> bool:
        """是否已启用自启动"""
        pass

    @abstractmethod
    def get_exec_path(self, name: str) -> str:
        """获取已注册的执行路径，未注册返回空字符串"""
        pass


# ==================== 全局快捷键 ====================


@dataclass
class HotkeySpec:
    """快捷键规格（值类型）

    modifiers 为 ``HotkeyModifiers`` 位掩码（接受 int；数值与 Win32 MOD_* 一致）；
    key 为 ``Key`` 可移植逻辑键（接受 int，即枚举数值）。
    兼容只读别名 ``vk`` 返回键码整数。
    """

    id: int                                              # 应用层分配的唯一 ID
    modifiers: int                                       # 修饰键位掩码（HotkeyModifiers）
    key: Union[Key, int]                                 # 可移植逻辑键（Key）
    callback: Optional[Callable[[], None]] = None       # 触发回调

    @property
    def vk(self) -> int:
        """兼容别名：键码整数（等同于 ``int(self.key)``）。"""
        return int(self.key)


class IHotkeys(ABC):
    """全局快捷键抽象接口

    全局快捷键不依赖窗口焦点，按下组合键即可触发回调。
    实现需创建隐藏消息窗口接收平台热键消息（Windows: WM_HOTKEY），
    并按 id 路由到注册的回调。

    注意：全局快捷键是系统级资源，可能被其他应用占用导致注册失败。
    """

    @abstractmethod
    def register(
        self,
        hotkey_id: int,
        modifiers: Union[HotkeyModifiers, int],
        key: Union[Key, int],
        callback: Callable[[], None],
    ) -> bool:
        """注册全局快捷键

        Args:
            hotkey_id: 应用层分配的唯一 ID（用于后续 unregister）
            modifiers: 修饰键位掩码（``HotkeyModifiers`` 的或；接受 int）
            key: 可移植逻辑键（``Key``；接受 int 即枚举数值）
            callback: 触发时的回调函数

        Returns:
            注册成功返回 True，已被占用或失败返回 False
        """
        pass

    @abstractmethod
    def unregister(self, hotkey_id: int) -> bool:
        """注销全局快捷键

        Args:
            hotkey_id: register 时分配的 ID

        Returns:
            注销成功返回 True，ID 未注册返回 False
        """
        pass

    @abstractmethod
    def unregister_all(self):
        """注销所有已注册的全局快捷键"""
        pass

    @abstractmethod
    def is_registered(self, hotkey_id: int) -> bool:
        """检查指定 ID 的快捷键是否已注册

        Args:
            hotkey_id: register 时分配的 ID

        Returns:
            已注册返回 True，否则返回 False
        """
        pass


# ==================== 系统主题 ====================


class SystemThemeEvent(Enum):
    """系统主题变化类型"""

    DARK_MODE_CHANGED = auto()       # 暗黑/浅色模式切换
    ACCENT_COLOR_CHANGED = auto()    # 强调色变化


@dataclass
class SystemThemeInfo:
    """系统主题信息（值类型）

    is_dark_mode 表示系统当前是否为暗黑模式。
    accent_color 为系统强调色（RGB），不可用时为 None。
    """

    is_dark_mode: bool
    accent_color: Optional["Color"] = None


class ISystemTheme(ABC):
    """系统主题抽象接口

    提供系统暗黑模式、强调色查询，以及变化通知。
    变化通知的接收机制是平台特定的（Windows 由主窗口收到 WM_SETTINGCHANGE 后
    调用 refresh_from_system；Linux/macOS 平台实现自行订阅 DBus/NSUserDefaults
    通知并调用 refresh_from_system），抽象层不定义平台特定的消息接收方法。

    无窗口场景下，调用方可定期调用 get_theme_info 主动轮询。
    """

    @abstractmethod
    def get_theme_info(self) -> SystemThemeInfo:
        """获取当前系统主题信息

        Returns:
            SystemThemeInfo 实例
        """
        pass

    @abstractmethod
    def is_dark_mode(self) -> bool:
        """是否暗黑模式

        Returns:
            True 表示当前为暗黑模式
        """
        pass

    def is_reduced_motion(self) -> bool:
        """系统是否要求"减少动态效果"（Web ``prefers-reduced-motion`` 的等价物）

        供 UI 层动效策略（``ui/motion.py``）作为默认档位来源：True 时关闭
        过渡 / 入场 / 离场与装饰循环。默认返回 False（无此偏好的平台）；
        Windows 实现读取 ``SPI_GETCLIENTAREAANIMATION``（"在 Windows 中显示动画"）。
        """
        return False

    @abstractmethod
    def get_accent_color(self) -> Optional["Color"]:
        """获取系统强调色

        Returns:
            强调色 Color 实例，不可用时返回 None
        """
        pass

    @abstractmethod
    def set_theme_change_callback(
        self, callback: Optional[Callable[[SystemThemeEvent, SystemThemeInfo], None]]
    ):
        """设置主题变化回调

        Args:
            callback: 主题变化时调用，参数为 (事件类型, 新主题信息)；
                      传入 None 取消回调
        """
        pass

    @abstractmethod
    def refresh_from_system(self) -> None:
        """提示子系统"系统设置可能已变化"，实现重新读取并与缓存比对

        平台层收到原生主题变化信号（Windows: WM_SETTINGCHANGE）后经抽象接口
        调用本方法，调用方无需感知平台消息。实现应在主题确实变化时触发
        set_theme_change_callback 注册的回调，无变化时静默。
        """
        pass


# ==================== 系统服务门面 ====================


class ISystem(ABC):
    """系统服务门面（进程单例）

    作为平台层的统一入口，组合系统服务子模块（tray/clipboard/dialogs/
    autostart/hotkeys/theme）。进程级窗口无关方法（显示器枚举/全局光标/
    全局鼠标）直接由本接口提供（Windows 实现委托内部 WindowsWindowManager）；
    窗口相关的进程级方法（消息循环/退出消息）见 IWindow。

    典型用法：
        system = get_system()
        system.tray.show()                       # 托盘（子模块）
        system.clipboard.set_text(...)           # 剪贴板（子模块）
        system.dialogs.open_file(..., owner=w)   # 对话框（owner 为 IWindow）
        system.hotkeys.register(...)             # 全局快捷键（子模块）
        system.theme.is_dark_mode()              # 系统主题（子模块）

    一个程序只需一个实例，推荐使用 platform.get_system() 获取全局单例。
    托盘为按需配置的可视化资源：调用方在需要时通过 ISystemTray.init(...) 一次性
    配置参数（或通过各 setter 增量修改），再调用 show() 显示。
    """

    @property
    @abstractmethod
    def tray(self) -> ISystemTray:
        """托盘子系统（含气泡通知）"""
        pass

    @property
    @abstractmethod
    def clipboard(self) -> IClipboard:
        """剪贴板"""
        pass

    @property
    @abstractmethod
    def dialogs(self) -> ISystemDialogs:
        """系统对话框（文件对话框 + 确认对话框）"""
        pass

    @property
    @abstractmethod
    def autostart(self) -> IAutostart:
        """开机自启动"""
        pass

    @property
    @abstractmethod
    def hotkeys(self) -> IHotkeys:
        """全局快捷键"""
        pass

    @property
    @abstractmethod
    def theme(self) -> ISystemTheme:
        """系统主题"""
        pass

    # === 进程级窗口无关方法 ===

    @abstractmethod
    def get_cursor_position(self) -> tuple:
        """获取鼠标光标的全局屏幕坐标（不依赖窗口焦点）

        Returns:
            (x, y) 元组，表示光标在屏幕上的坐标
        """
        pass

    @abstractmethod
    def is_mouse_button_pressed(self, button: str = "left") -> bool:
        """检查鼠标按键是否处于按下状态（全局检测，不限于本窗口）

        Args:
            button: 按键名称，支持 'left', 'right', 'middle'

        Returns:
            True 表示按键当前按下中
        """
        pass

    @abstractmethod
    def get_monitors(self) -> List[MonitorInfo]:
        """枚举所有显示器

        Returns:
            显示器信息列表
        """
        pass

    @abstractmethod
    def get_monitor_info(self, monitor_id: int) -> Optional[MonitorInfo]:
        """查询指定显示器信息

        Args:
            monitor_id: 显示器 ID（``MonitorInfo.id``）

        Returns:
            显示器信息，ID 无效返回 None
        """
        pass

    def open_url(self, url: str) -> bool:
        """用系统默认浏览器打开 URL（非抽象：所有后端共享 webbrowser 实现）。

        Returns:
            True 表示已成功发起打开请求。
        """
        import webbrowser

        try:
            return bool(webbrowser.open(url))
        except Exception:
            from ..core.logger import logger

            logger.warning("[System] open_url 失败: %s", url, exc_info=True)
            return False

    @abstractmethod
    def cleanup(self):
        """清理所有子模块资源（程序退出时由 shutdown_system() 调用）"""
        pass
