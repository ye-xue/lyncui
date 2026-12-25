"""
Windows 系统服务实现
参考 Qt QSystemTrayIconSys 的设计：

1. 创建隐藏消息窗口接收托盘事件
2. 使用 Shell_NotifyIconW 管理图标
3. 支持 NOTIFYICON_VERSION_4 (Vista+)
4. 处理 TaskbarCreated 消息（Explorer 重启后恢复图标）
5. 使用 ChangeWindowMessageFilterEx 允许 UIPI 消息通过
6. 双击时忽略第二次鼠标释放（ignoreNextMouseRelease）

本模块采用组合门面模式，将系统服务拆分为多个职责清晰的子模块：
- WindowsSystemTray：托盘图标 + 气泡通知
- WindowsClipboard：剪贴板读写
- WindowsSystemDialogs：文件对话框 + 确认对话框
- WindowsAutoStart：开机自启动（通过注册表
  HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run 实现，无需管理员权限）

WindowsSystem 作为门面类聚合上述子模块，对外通过 ISystem 统一暴露。
"""

import ctypes
import os
from ctypes import (
    CFUNCTYPE,
    POINTER,
    Structure,
    byref,
    c_int,
    c_long,
    c_ubyte,
    c_uint,
    c_ulong,
    c_ushort,
    c_void_p,
    c_wchar_p,
    cast,
    create_unicode_buffer,
    memset,
    sizeof,
    windll,
    wintypes,
)
from typing import Any, Callable, List, Optional, Union

from ...core.logger import logger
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
from .threading_support import acquire_com_apartment, release_com_apartment
from .window import _get_window_manager
from .window_manager import create_message_window

# ==================== Windows API 常量 ====================

# Shell_NotifyIcon 消息类型
NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIM_SETVERSION = 0x00000004

# NOTIFYICONDATA 标志
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
NIF_INFO = 0x00000010
NIF_SHOWTIP = 0x00000080

# 通知图标类型
NIIF_NONE = 0x00000000
NIIF_INFO = 0x00000001
NIIF_WARNING = 0x00000002
NIIF_ERROR = 0x00000003

# NOTIFYICON 版本
NOTIFYICON_VERSION = 3
NOTIFYICON_VERSION_4 = 4

# NOTIFYICON_VERSION_4 事件通知
NIN_SELECT = 0x0400  # WM_USER + 0
NIN_KEYSELECT = 0x0401  # WM_USER + 1
NIN_BALLOONTIMEOUT = 0x0404  # WM_USER + 4
NIN_BALLOONUSERCLICK = 0x0405  # WM_USER + 5

# 鼠标消息
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_MBUTTONUP = 0x0208

# 窗口消息
WM_APP = 0x8000
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_COMMAND = 0x0111

# 窗口样式
WS_OVERLAPPED = 0x00000000

# 菜单标志
MF_STRING = 0x00000000
MF_SEPARATOR = 0x00000800
MF_GRAYED = 0x00000001
MF_CHECKED = 0x00000008
MF_POPUP = 0x00000010
TPM_LEFTALIGN = 0x0000
TPM_RIGHTBUTTON = 0x0002

# 系统指标
SM_CXSMICON = 49
SM_CYSMICON = 50

# 图标加载
LR_LOADFROMFILE = 0x00000010
LR_DEFAULTSIZE = 0x00000040
IMAGE_ICON = 1

# ChangeWindowMessageFilter
MSGFLT_ALLOW = 1

# MessageBox 标志
MB_OK = 0x00000000
MB_YESNO = 0x00000004
MB_OKCANCEL = 0x00000001
MB_YESNOCANCEL = 0x00000003
MB_ICONERROR = 0x00000010
MB_ICONWARNING = 0x00000030
MB_ICONINFORMATION = 0x00000040
MB_SETFOREGROUND = 0x00010000
IDOK = 1
IDYES = 6
IDCANCEL = 2
IDNO = 7

# === 全局快捷键 ===
WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

# === 剪贴板富内容 ===
CF_DIB = 8
CF_HDROP = 15
GMEM_MOVEABLE = 0x0002

# === 系统主题 ===
WM_SETTINGCHANGE = 0x001A

# ==================== DLL ====================

user32 = windll.user32
kernel32 = windll.kernel32
shell32 = windll.shell32
gdi32 = windll.gdi32

# ==================== 结构体 ====================


class NOTIFYICONDATAW(Structure):
    """NOTIFYICONDATAW 结构体（完整版本）"""

    _fields_ = [
        ("cbSize", c_uint),
        ("hWnd", wintypes.HWND),
        ("uID", c_uint),
        ("uFlags", c_uint),
        ("uCallbackMessage", c_uint),
        ("hIcon", c_void_p),
        ("szTip", ctypes.c_wchar * 128),
        ("dwState", c_uint),
        ("dwStateMask", c_uint),
        ("szInfo", ctypes.c_wchar * 256),
        ("uVersion", c_uint),  # union with uTimeout
        ("szInfoTitle", ctypes.c_wchar * 64),
        ("dwInfoFlags", c_uint),
    ]


# Vista 之前的 NOTIFYICONDATA_V2_SIZE
NOTIFYICONDATA_V2_SIZE = (
    ctypes.sizeof(NOTIFYICONDATAW) - ctypes.sizeof(ctypes.c_wchar * 256) + ctypes.sizeof(ctypes.c_wchar * 64)
)

# ==================== 图标创建辅助结构体 ====================


class BITMAPINFOHEADER(Structure):
    """位图信息头（用于从像素数据创建图标）"""

    _fields_ = [
        ("biSize", c_uint),
        ("biWidth", c_long),
        ("biHeight", c_long),
        ("biPlanes", c_ushort),
        ("biBitCount", c_ushort),
        ("biCompression", c_uint),
        ("biSizeImage", c_uint),
        ("biXPelsPerMeter", c_long),
        ("biYPelsPerMeter", c_long),
        ("biClrUsed", c_uint),
        ("biClrImportant", c_uint),
    ]


class ICONINFO(Structure):
    """图标信息结构体"""

    _fields_ = [
        ("fIcon", c_int),
        ("xHotspot", c_uint),
        ("yHotspot", c_uint),
        ("hbmMask", c_void_p),
        ("hbmColor", c_void_p),
    ]


def create_icon_from_bgra(data: bytes, width: int, height: int):
    """从 BGRA 像素数据创建 HICON

    Args:
        data: BGRA 格式像素数据（每像素4字节，从上到下逐行排列）
        width: 图标宽度
        height: 图标高度

    Returns:
        HICON 句柄，失败返回 None
    """
    if not data or width <= 0 or height <= 0:
        return None

    expected_size = width * height * 4
    if len(data) < expected_size:
        logger.error("Icon data too small: got %d, expected %d", len(data), expected_size)
        return None

    # 创建颜色位图（BGRA 像素，需要翻转行序因为 DIB 是从下到上）
    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = width
    bmi.biHeight = -height  # 负值表示从上到下排列
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bmi.biCompression = 0  # BI_RGB

    # 创建颜色位图
    hdc = user32.GetDC(None)
    ppv_bits = c_void_p()
    h_color = gdi32.CreateDIBSection(
        hdc,
        byref(bmi),
        0,  # DIB_RGB_COLORS
        byref(ppv_bits),
        None,
        0,
    )

    if h_color and ppv_bits.value:
        # 复制像素数据到位图
        ctypes.memmove(ppv_bits.value, data, expected_size)
    else:
        user32.ReleaseDC(None, hdc)
        return None

    # 创建掩码位图（1bpp，全零表示所有像素可见）
    h_mask = gdi32.CreateBitmap(width, height, 1, 1, None)

    user32.ReleaseDC(None, hdc)

    # 创建图标
    icon_info = ICONINFO()
    icon_info.fIcon = True  # 图标（非光标）
    icon_info.xHotspot = 0
    icon_info.yHotspot = 0
    icon_info.hbmMask = h_mask
    icon_info.hbmColor = h_color

    h_icon = user32.CreateIconIndirect(byref(icon_info))

    # 清理位图（CreateIconIndirect 会复制数据）
    gdi32.DeleteObject(h_color)
    gdi32.DeleteObject(h_mask)

    return h_icon


# ==================== 回调类型 ====================

WNDPROC = CFUNCTYPE(c_long, wintypes.HWND, c_uint, wintypes.WPARAM, wintypes.LPARAM)


# ==================== 文件对话框 COM 结构体/常量 ====================

HRESULT = c_long


class GUID(Structure):
    _fields_ = [
        ("Data1", c_uint),
        ("Data2", c_ushort),
        ("Data3", c_ushort),
        ("Data4", c_ubyte * 8),
    ]


CLSID_FileOpenDialog = GUID(0xDC1C5A9C, 0xE88A, 0x4DDE, (0xA5, 0xA1, 0x60, 0xF8, 0x2A, 0x20, 0xAE, 0xF7))
IID_IFileOpenDialog = GUID(0xD57C7288, 0xD4AD, 0x4768, (0xBE, 0x02, 0x9D, 0x96, 0x95, 0x32, 0xD9, 0x60))
IID_IShellItem = GUID(0x43826D1E, 0xE718, 0x42EE, (0xBC, 0x55, 0xA1, 0xE2, 0x61, 0xC3, 0x7B, 0xF0))

SIGDN_FILESYSPATH = 0x80058000
FOS_PICKFOLDERS = 0x00000020
FOS_FORCEFILESYSTEM = 0x00000040
CLSCTX_INPROC_SERVER = 0x1


class OPENFILENAMEW(Structure):
    _fields_ = [
        ("lStructSize", c_uint),
        ("hwndOwner", wintypes.HWND),
        ("hInstance", c_void_p),
        ("lpstrFilter", c_wchar_p),
        ("lpstrCustomFilter", c_wchar_p),
        ("nMaxCustFilter", c_uint),
        ("nFilterIndex", c_uint),
        ("lpstrFile", c_wchar_p),
        ("nMaxFile", c_uint),
        ("lpstrFileTitle", c_wchar_p),
        ("nMaxFileTitle", c_uint),
        ("lpstrInitialDir", c_wchar_p),
        ("lpstrTitle", c_wchar_p),
        ("Flags", c_uint),
        ("nFileOffset", c_ushort),
        ("nFileExtension", c_ushort),
        ("lpstrDefExt", c_wchar_p),
        ("lCustData", c_void_p),
        ("lpfnHook", c_void_p),
        ("lpTemplateName", c_wchar_p),
    ]


class IShellItemVtbl(Structure):
    _fields_ = [
        ("QueryInterface", CFUNCTYPE(HRESULT, c_void_p, POINTER(GUID), POINTER(c_void_p))),
        ("AddRef", CFUNCTYPE(c_ulong, c_void_p)),
        ("Release", CFUNCTYPE(c_ulong, c_void_p)),
        ("BindToHandler", c_void_p),
        ("GetParent", c_void_p),
        ("GetDisplayName", CFUNCTYPE(HRESULT, c_void_p, c_uint, POINTER(c_wchar_p))),
        ("GetAttributes", c_void_p),
        ("Compare", c_void_p),
    ]


class IFileOpenDialogVtbl(Structure):
    _fields_ = [
        ("QueryInterface", CFUNCTYPE(HRESULT, c_void_p, POINTER(GUID), POINTER(c_void_p))),
        ("AddRef", CFUNCTYPE(c_ulong, c_void_p)),
        ("Release", CFUNCTYPE(c_ulong, c_void_p)),
        ("Show", CFUNCTYPE(HRESULT, c_void_p, wintypes.HWND)),
        ("SetFileTypes", c_void_p),
        ("SetFileTypeIndex", c_void_p),
        ("GetFileTypeIndex", c_void_p),
        ("Advise", c_void_p),
        ("Unadvise", c_void_p),
        ("SetOptions", CFUNCTYPE(HRESULT, c_void_p, c_uint)),
        ("GetOptions", c_void_p),
        ("SetDefaultFolder", c_void_p),
        ("SetFolder", CFUNCTYPE(HRESULT, c_void_p, c_void_p)),
        ("GetFolder", c_void_p),
        ("GetCurrentSelection", c_void_p),
        ("SetFileName", c_void_p),
        ("GetFileName", c_void_p),
        ("SetTitle", CFUNCTYPE(HRESULT, c_void_p, c_wchar_p)),
        ("SetOkButtonLabel", c_void_p),
        ("SetFileNameLabel", c_void_p),
        ("GetResult", CFUNCTYPE(HRESULT, c_void_p, POINTER(c_void_p))),
        ("AddPlace", c_void_p),
    ]


# 设置剪贴板函数返回类型（64位兼容）
user32.GetClipboardData.restype = c_void_p
user32.SetClipboardData.restype = c_void_p

# RegisterClipboardFormatW（用于 HTML Format 等自定义格式）
user32.RegisterClipboardFormatW.argtypes = [c_wchar_p]
user32.RegisterClipboardFormatW.restype = c_uint

# 全局快捷键
user32.RegisterHotKey.argtypes = [wintypes.HWND, c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL

# DragQueryFileW / DragQueryPoint / DragFinish（用于剪贴板 CF_HDROP 文件列表解析）
shell32.DragQueryFileW.argtypes = [c_void_p, c_uint, c_wchar_p, c_uint]
shell32.DragQueryFileW.restype = c_uint
shell32.DragQueryPoint.argtypes = [c_void_p, c_void_p]
shell32.DragQueryPoint.restype = wintypes.BOOL
shell32.DragFinish.argtypes = [c_void_p]
shell32.DragFinish.restype = None

# DwmGetColorizationColor（系统强调色）
# 注意：不显式设置 argtypes（ctypes 对此函数显式 argtypes 触发访问违规，
# 可能由于该函数内部使用非标准 ABI）。让 ctypes 自动推断参数类型。
try:
    dwmapi: Any = windll.dwmapi
    # 验证函数存在
    _ = dwmapi.DwmGetColorizationColor
except (AttributeError, OSError):
    dwmapi = None  # 服务器核心版可能不可用


# ==================== 开机自启动实现 ====================

# 注册表路径
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


class WindowsAutoStart(IAutostart):
    """Windows 开机自启动实现（内部类）

    使用注册表 HKCU\\...\\Run 键，无需管理员权限。
    跨平台对照：Linux ~/.config/autostart/*.desktop / macOS ~/Library/LaunchAgents/*.plist

    本类为 WindowsSystem 的内部组合组件，通过 ISystem 对外暴露统一 API。
    """

    def enable(self, name: str, exec_path: str, args: str = "") -> bool:
        """启用开机自启动

        在注册表中添加:
            HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run
                name = "exec_path args"
        """
        try:
            import winreg

            # 确保路径使用绝对路径
            exec_path = os.path.abspath(exec_path)

            # 构建注册表值（路径加引号防止空格问题）
            value = f'"{exec_path}"'
            if args:
                value += f" {args}"

            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE)

            try:
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
                logger.info("AutoStart enabled: %s = %s", name, value)
                return True
            finally:
                winreg.CloseKey(key)

        except Exception as e:
            logger.error("Failed to enable autostart '%s': %s", name, e)
            return False

    def disable(self, name: str) -> bool:
        """禁用开机自启动"""
        try:
            import winreg

            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE)

            try:
                winreg.DeleteValue(key, name)
                logger.info("AutoStart disabled: %s", name)
                return True
            finally:
                winreg.CloseKey(key)

        except FileNotFoundError:
            # 值不存在，视为已禁用
            return True
        except Exception as e:
            logger.error("Failed to disable autostart '%s': %s", name, e)
            return False

    def is_enabled(self, name: str) -> bool:
        """检查是否已启用开机自启动"""
        try:
            import winreg

            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ)

            try:
                value, _ = winreg.QueryValueEx(key, name)
                return True
            except FileNotFoundError:
                return False
            finally:
                winreg.CloseKey(key)

        except Exception as e:
            logger.error("Failed to check autostart '%s': %s", name, e)
            return False

    def get_exec_path(self, name: str) -> str:
        """获取已注册的执行路径"""
        try:
            import winreg

            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ)

            try:
                value, _ = winreg.QueryValueEx(key, name)
                # 解析引号包裹的路径
                if value.startswith('"'):
                    end = value.find('"', 1)
                    if end > 0:
                        return str(value[1:end])
                return str(value.split()[0]) if value else ""
            except FileNotFoundError:
                return ""
            finally:
                winreg.CloseKey(key)

        except Exception:
            return ""


# ==================== 托盘 + 气泡通知实现 ====================


class WindowsSystemTray(ISystemTray):
    """Windows 托盘子系统实现

    参考 Qt 的 QSystemTrayIconSys 设计：
    - 创建隐藏窗口接收托盘回调消息
    - 支持 NOTIFYICON_VERSION_4 (Vista+)
    - 处理 TaskbarCreated 消息恢复图标
    - 双击时忽略第二次鼠标释放
    """

    # 自定义回调消息（参考 Qt: MYWM_NOTIFYICON = WM_APP + 101）
    _WM_TRAYICON = WM_APP + 101

    # TaskbarCreated 消息（动态注册，所有实例共享）
    _MYWM_TASKBARCREATED = 0

    def __init__(self):
        self._tooltip = ""
        self._icon_path = None
        self._on_double_click = None
        self._on_activate = None
        self._menu_items = []

        self._hwnd = None  # 隐藏消息窗口句柄
        self._h_icon = None  # 图标句柄
        self._visible = False
        self._notify_icon_id = 0  # 托盘图标 ID
        self._wnd_proc_ref = None  # 防止 GC 回收窗口过程
        self._h_menu = None  # 右键菜单句柄

        # ★ 参考 Qt: 忽略双击后的第二次鼠标释放
        self._ignore_next_mouse_release = False

        # ★ 参考 Qt: 根据系统版本选择 NOTIFYICON 版本
        self._version = NOTIFYICON_VERSION_4  # Vista+ 使用 V4
        self._notify_icon_size = ctypes.sizeof(NOTIFYICONDATAW)

        # 注册 TaskbarCreated 消息（只需一次）
        if not WindowsSystemTray._MYWM_TASKBARCREATED:
            WindowsSystemTray._MYWM_TASKBARCREATED = user32.RegisterWindowMessageW("TaskbarCreated")

    # ==================== ISystemTray 接口实现 ====================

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
        """
        self._tooltip = tooltip
        self._on_double_click = on_double_click
        self._on_activate = on_activate
        self._menu_items = menu_items or []
        # set_icon 内部会处理不同类型并更新 _icon_path / _h_icon
        if icon is not None:
            self.set_icon(icon, icon_width, icon_height)
        # 菜单句柄在下次显示时按 _menu_items 重建，此处无需额外处理

    def show(self):
        if self._visible:
            return
        self._create_message_window()
        self._load_icon()
        self._add_icon()
        self._visible = True

    def hide(self):
        if not self._visible:
            return
        self._delete_icon()
        self._destroy_menu()
        self._visible = False

    def is_visible(self) -> bool:
        return self._visible

    def set_icon(self, icon, width: int = 0, height: int = 0):
        """设置托盘图标（统一接口）

        Args:
            icon: str=文件路径 / bytes=BGRA像素数据 / int=HICON句柄
            width: 图标宽度（仅 bytes 类型需要）
            height: 图标高度（仅 bytes 类型需要）
        """
        if isinstance(icon, str):
            # 文件路径
            self._icon_path = icon
            if self._visible:
                old_icon = self._h_icon
                self._load_icon()
                self._modify_icon()
                if old_icon:
                    user32.DestroyIcon(old_icon)
        elif isinstance(icon, (bytes, bytearray)):
            # BGRA 像素数据
            h_icon = create_icon_from_bgra(bytes(icon), width, height)
            if not h_icon:
                logger.error("Failed to create icon from pixel data")
                return
            old_icon = self._h_icon
            self._h_icon = h_icon
            self._icon_path = None
            if self._visible:
                self._modify_icon()
            if old_icon:
                user32.DestroyIcon(old_icon)
        elif isinstance(icon, int):
            # HICON 句柄
            if not icon:
                return
            old_icon = self._h_icon
            self._h_icon = icon
            self._icon_path = None
            if self._visible:
                self._modify_icon()
            # 不销毁旧图标，句柄可能是外部管理的
        else:
            logger.warning("Unsupported icon type: %s", type(icon))

    def set_tooltip(self, tooltip: str):
        self._tooltip = tooltip
        if self._visible:
            self._modify_icon()

    def set_menu(self, items: List[TrayMenuItem]):
        self._menu_items = items
        self._destroy_menu()

    def show_notification(
        self, title: str, message: str, icon: NotificationIcon = NotificationIcon.NONE, timeout_ms: int = 10000
    ):
        if not self._visible or not self._hwnd:
            return

        tnd = NOTIFYICONDATAW()
        memset(byref(tnd), 0, self._notify_icon_size)

        tnd.cbSize = self._notify_icon_size
        tnd.hWnd = self._hwnd
        tnd.uID = self._notify_icon_id
        tnd.uFlags = NIF_INFO | NIF_SHOWTIP

        # 标题最多 63 字符 + NULL
        tnd.szInfoTitle = title[:63]
        # 内容最多 255 字符 + NULL
        tnd.szInfo = message[:255]
        tnd.dwInfoFlags = self._notification_icon_flag(icon)

        shell32.Shell_NotifyIconW(NIM_MODIFY, byref(tnd))

    def is_available(self) -> bool:
        # Windows 始终支持系统托盘
        return True

    # ==================== 托盘回调配置（单例场景）====================

    def set_double_click_callback(self, callback: Optional[Callable[[], None]]):
        self._on_double_click = callback

    def set_activate_callback(self, callback: Optional[Callable[[ActivationReason], None]]):
        self._on_activate = callback

    # ==================== 资源管理 ====================

    def cleanup(self):
        self.hide()
        if self._hwnd:
            user32.DestroyWindow(self._hwnd)
            self._hwnd = None
        if self._h_icon:
            user32.DestroyIcon(self._h_icon)
            self._h_icon = None
        self._wnd_proc_ref = None

    # ==================== 内部实现 ====================

    def _create_message_window(self):
        """创建隐藏消息窗口（参考 Qt: QSystemTrayIconSys 继承 QWidget）"""
        if self._hwnd:
            return

        class_name = f"LyncUI_TrayMsgWND_{id(self)}"
        self._hwnd, self._wnd_proc_ref = create_message_window(
            class_name, self._wnd_proc, window_name="LyncUI_TrayMsgWindow"
        )
        if not self._hwnd:
            logger.error("Failed to create tray message window")
            return

        # ★ 参考 Qt: 允许 TaskbarCreated 消息通过 UIPI 过滤器
        # 低权限进程可能收不到高权限 Explorer 发来的消息
        self._allow_message_filter()

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        """隐藏窗口的消息处理过程（参考 Qt: QSystemTrayIconSys::winEvent）"""
        if msg == self._WM_TRAYICON:
            self._handle_tray_message(wparam, lparam)
            return 0

        # ★ 参考 Qt: 处理 TaskbarCreated 消息（Explorer 重启后恢复图标）
        if self._MYWM_TASKBARCREATED and msg == self._MYWM_TASKBARCREATED:
            logger.debug("TaskbarCreated received, re-adding tray icon")
            self._add_icon()
            return 0

        # 处理菜单命令
        if msg == WM_COMMAND:
            self._handle_menu_command(wparam)
            return 0

        if msg == WM_DESTROY:
            return 0

        return user32.DefWindowProcW(wintypes.HWND(hwnd), c_uint(msg), wintypes.WPARAM(wparam), wintypes.LPARAM(lparam))

    def _handle_tray_message(self, wparam, lparam):
        """处理托盘回调消息（参考 Qt: winEvent 中的 MYWM_NOTIFYICON 分支）"""
        event = 0
        x, y = 0, 0

        if self._version == NOTIFYICON_VERSION_4:
            # ★ V4 格式: lParam 低字=事件, 高字=图标ID; wParam=坐标
            event = lparam & 0xFFFF
            x = wparam & 0xFFFF
            y = (wparam >> 16) & 0xFFFF
            # 处理符号扩展（负坐标）
            if x > 32767:
                x -= 65536
            if y > 32767:
                y -= 65536
        else:
            # 旧版格式: wParam=图标ID, lParam=事件
            event = lparam
            # 旧版没有坐标，需要自己获取
            point = wintypes.POINT()
            user32.GetCursorPos(byref(point))
            x, y = point.x, point.y

        if event == NIN_SELECT or event == NIN_KEYSELECT:
            # ★ 参考 Qt: 单击/键盘选择
            if self._ignore_next_mouse_release:
                self._ignore_next_mouse_release = False
            else:
                if self._on_activate:
                    self._on_activate(ActivationReason.TRIGGER)

        elif event == WM_LBUTTONDBLCLK:
            # ★ 参考 Qt: 双击时设置 ignoreNextMouseRelease
            self._ignore_next_mouse_release = True
            if self._on_double_click:
                self._on_double_click()
            if self._on_activate:
                self._on_activate(ActivationReason.DOUBLE_CLICK)

        elif event == WM_RBUTTONUP:
            # 右键弹出菜单
            self._show_context_menu(x, y)
            if self._on_activate:
                self._on_activate(ActivationReason.CONTEXT)

        elif event == WM_MBUTTONUP:
            if self._on_activate:
                self._on_activate(ActivationReason.MIDDLE_CLICK)

        elif event == NIN_BALLOONUSERCLICK:
            # 气泡被点击
            pass

    def _load_icon(self):
        """加载图标（参考 Qt: QSystemTrayIconSys::createIcon）"""
        self._h_icon = None

        if not self._icon_path or not os.path.exists(self._icon_path):
            # 使用默认应用程序图标
            self._h_icon = self._load_default_icon()
            return

        # 获取系统小图标尺寸
        icon_size_x = user32.GetSystemMetrics(SM_CXSMICON)
        icon_size_y = user32.GetSystemMetrics(SM_CYSMICON)

        # 从文件加载图标
        h_icon = user32.LoadImageW(
            None, self._icon_path, IMAGE_ICON, icon_size_x, icon_size_y, LR_LOADFROMFILE | LR_DEFAULTSIZE
        )

        if h_icon:
            self._h_icon = h_icon
        else:
            logger.warning("Failed to load icon from %s, using default", self._icon_path)
            self._h_icon = self._load_default_icon()

    def _load_default_icon(self):
        """加载默认应用程序图标"""
        # 尝试使用当前模块的可执行文件图标
        h_instance = kernel32.GetModuleHandleW(None)
        if h_instance:
            h_icon = user32.LoadIconW(h_instance, ctypes.c_void_p(1))  # IDI_APPLICATION = 32512
            if h_icon:
                return h_icon
        return user32.LoadIconW(None, ctypes.c_void_p(32512))  # IDI_APPLICATION

    def _add_icon(self):
        """添加托盘图标（参考 Qt: QSystemTrayIconSys::trayMessage(NIM_ADD)）"""
        if not self._hwnd:
            return

        tnd = NOTIFYICONDATAW()
        memset(byref(tnd), 0, self._notify_icon_size)

        tnd.cbSize = self._notify_icon_size
        tnd.hWnd = self._hwnd
        tnd.uID = self._notify_icon_id
        tnd.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP | NIF_SHOWTIP
        tnd.uCallbackMessage = self._WM_TRAYICON
        tnd.hIcon = self._h_icon
        tnd.uVersion = self._version

        # 设置提示文本（最多 127 字符 + NULL）
        if self._tooltip:
            tnd.szTip = self._tooltip[:127]

        success = shell32.Shell_NotifyIconW(NIM_ADD, byref(tnd))
        if success:
            # ★ 参考 Qt: 添加后额外调用 NIM_SETVERSION 设置通知版本
            shell32.Shell_NotifyIconW(NIM_SETVERSION, byref(tnd))
        else:
            logger.error("Shell_NotifyIconW(NIM_ADD) failed")

    def _modify_icon(self):
        """修改托盘图标属性（参考 Qt: QSystemTrayIconSys::trayMessage(NIM_MODIFY)）"""
        if not self._hwnd:
            return

        tnd = NOTIFYICONDATAW()
        memset(byref(tnd), 0, self._notify_icon_size)

        tnd.cbSize = self._notify_icon_size
        tnd.hWnd = self._hwnd
        tnd.uID = self._notify_icon_id
        tnd.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP | NIF_SHOWTIP
        tnd.uCallbackMessage = self._WM_TRAYICON
        tnd.hIcon = self._h_icon

        if self._tooltip:
            tnd.szTip = self._tooltip[:127]

        shell32.Shell_NotifyIconW(NIM_MODIFY, byref(tnd))

    def _delete_icon(self):
        """删除托盘图标"""
        if not self._hwnd:
            return

        tnd = NOTIFYICONDATAW()
        memset(byref(tnd), 0, self._notify_icon_size)
        tnd.cbSize = self._notify_icon_size
        tnd.hWnd = self._hwnd
        tnd.uID = self._notify_icon_id

        shell32.Shell_NotifyIconW(NIM_DELETE, byref(tnd))

    def _show_context_menu(self, x: int, y: int):
        """显示右键菜单"""
        if not self._menu_items:
            return

        self._destroy_menu()
        self._h_menu = user32.CreatePopupMenu()
        if not self._h_menu:
            return

        for i, item in enumerate(self._menu_items):
            if item.separator:
                user32.AppendMenuW(self._h_menu, MF_SEPARATOR, 0, None)
            else:
                flags = MF_STRING
                if not item.enabled:
                    flags |= MF_GRAYED
                if item.checked:
                    flags |= MF_CHECKED
                # 菜单 ID 从 1 开始（0 用于分隔符）
                user32.AppendMenuW(self._h_menu, flags, i + 1, item.text)

        # ★ 参考 Qt: 弹出菜单前设置前台窗口，否则菜单可能不消失
        user32.SetForegroundWindow(self._hwnd)

        # 显示菜单
        user32.TrackPopupMenu(self._h_menu, TPM_LEFTALIGN | TPM_RIGHTBUTTON, x, y, 0, self._hwnd, None)

        # TrackPopupMenu 在非阻塞模式下返回 0
        # 命令通过 WM_COMMAND 消息发送到窗口过程

    def _handle_menu_command(self, wparam):
        """处理菜单命令"""
        menu_id = wparam & 0xFFFF
        if menu_id == 0 or menu_id > len(self._menu_items):
            return

        item = self._menu_items[menu_id - 1]
        if item.callback and item.enabled:
            item.callback()

    def _destroy_menu(self):
        """销毁菜单"""
        if self._h_menu:
            user32.DestroyMenu(self._h_menu)
            self._h_menu = None

    def _allow_message_filter(self):
        """允许 TaskbarCreated 消息通过 UIPI 过滤器

        参考 Qt: QSystemTrayIconSys 构造函数中的 ChangeWindowMessageFilterEx 调用
        低权限进程需要此调用才能接收高权限 Explorer 发来的 TaskbarCreated 消息
        """
        if not self._MYWM_TASKBARCREATED or not self._hwnd:
            return

        try:
            # 优先使用 ChangeWindowMessageFilterEx (Vista+)
            ChangeWindowMessageFilterEx = ctypes.WINFUNCTYPE(
                wintypes.BOOL,
                wintypes.HWND,  # hWnd
                c_uint,  # message
                c_uint,  # action (MSGFLT_ALLOW=1)
                c_void_p,  # pChangeFilterStruct
            )(("ChangeWindowMessageFilterEx", user32))

            if ChangeWindowMessageFilterEx:
                ChangeWindowMessageFilterEx(self._hwnd, self._MYWM_TASKBARCREATED, MSGFLT_ALLOW, None)
                return
        except Exception:
            pass

        try:
            # 降级使用 ChangeWindowMessageFilter (已弃用但仍可用)
            ChangeWindowMessageFilter = ctypes.WINFUNCTYPE(
                wintypes.BOOL,
                c_uint,  # message
                c_uint,  # dwFlag (MSGFLT_ALLOW=1)
            )(("ChangeWindowMessageFilter", user32))

            if ChangeWindowMessageFilter:
                ChangeWindowMessageFilter(self._MYWM_TASKBARCREATED, MSGFLT_ALLOW)
        except Exception:
            pass

    @staticmethod
    def _notification_icon_flag(icon: NotificationIcon) -> int:
        """将 NotificationIcon 转换为 Windows NIIF_* 标志"""
        mapping = {
            NotificationIcon.NONE: NIIF_NONE,
            NotificationIcon.INFORMATION: NIIF_INFO,
            NotificationIcon.WARNING: NIIF_WARNING,
            NotificationIcon.CRITICAL: NIIF_ERROR,
        }
        return mapping.get(icon, NIIF_NONE)


# ==================== 剪贴板实现 ====================


class WindowsClipboard(IClipboard):
    """Windows 剪贴板实现（无状态）"""

    def set_text(self, text: str) -> bool:
        """复制文本到剪贴板"""
        if not text:
            return False

        if not user32.OpenClipboard(None):
            logger.error("Failed to open clipboard")
            return False

        try:
            user32.EmptyClipboard()

            # GHGD = GMEM_MOVEABLE (0x0002) | GMEM_ZEROINIT (0x0040)
            text_bytes = (text + "\0").encode("utf-16-le")
            size = len(text_bytes)

            h_mem = windll.kernel32.GlobalAlloc(0x0042, size)
            if not h_mem:
                logger.debug("[CLIPBOARD] Failed to allocate global memory, size=%s", size)
                return False

            ptr = windll.kernel32.GlobalLock(c_void_p(h_mem))
            if not ptr:
                logger.debug("[CLIPBOARD] Failed to lock global memory")
                windll.kernel32.GlobalFree(h_mem)
                return False

            try:
                ctypes.memmove(ptr, text_bytes, size)
            finally:
                windll.kernel32.GlobalUnlock(c_void_p(h_mem))

            # CF_UNICODETEXT = 13
            result = user32.SetClipboardData(13, c_void_p(h_mem))
            if not result:
                logger.debug("[CLIPBOARD] Failed to set clipboard data")
                windll.kernel32.GlobalFree(c_void_p(h_mem))
                return False

            return True
        except Exception as e:
            logger.exception("Clipboard error: %s", e)
            return False
        finally:
            user32.CloseClipboard()

    def get_text(self) -> str:
        """从剪贴板获取文本"""
        if not user32.OpenClipboard(None):
            logger.error("Failed to open clipboard for reading")
            return ""

        try:
            return self._get_text_internal()
        except Exception as e:
            logger.error("Error reading clipboard: %s", e)
            return ""
        finally:
            user32.CloseClipboard()

    def _get_text_internal(self) -> str:
        """内部文本读取：假设调用方已通过 OpenClipboard 打开剪贴板。

        避免在 get_rich 等已打开剪贴板的上下文中重复 Open/CloseClipboard
        导致后续 GetClipboardData 调用失败。
        """
        # CF_UNICODETEXT = 13, CF_TEXT = 1
        if not user32.IsClipboardFormatAvailable(13):
            if user32.IsClipboardFormatAvailable(1):
                h_mem = user32.GetClipboardData(1)
                if h_mem:
                    ptr = windll.kernel32.GlobalLock(h_mem)
                    if ptr:
                        try:
                            text_bytes = ctypes.string_at(ptr)
                            return text_bytes.decode("gbk", errors="ignore")
                        finally:
                            windll.kernel32.GlobalUnlock(h_mem)
            return ""

        h_mem = user32.GetClipboardData(13)
        if not h_mem:
            return ""

        ptr = windll.kernel32.GlobalLock(c_void_p(h_mem))
        if not ptr:
            return ""

        try:
            return ctypes.wstring_at(ptr)
        finally:
            windll.kernel32.GlobalUnlock(c_void_p(h_mem))

    # ==================== 富内容 API ====================

    def set_rich(self, data: ClipboardData) -> bool:
        """批量写入富内容

        一次性 EmptyClipboard 后批量写入所有非空字段对应的格式。
        至少一种格式写入成功返回 True，全部失败返回 False。
        """
        if not user32.OpenClipboard(None):
            logger.error("Failed to open clipboard for set_rich")
            return False
        try:
            user32.EmptyClipboard()
            ok = False
            # 顺序写入各非空字段
            if data.text is not None:
                ok = self._set_text_internal(data.text) or ok
            if data.image_bgra is not None and data.image_width > 0 and data.image_height > 0:
                ok = self._set_image_internal(data.image_bgra, data.image_width, data.image_height) or ok
            if data.files:
                ok = self._set_files_internal(data.files) or ok
            if data.html is not None:
                ok = self._set_html_internal(data.html, data.text or "") or ok
            return ok
        finally:
            user32.CloseClipboard()

    def get_rich(self) -> ClipboardData:
        """读取富内容（按可用格式填充各字段）"""
        result = ClipboardData()
        if not user32.OpenClipboard(None):
            return result
        try:
            # CF_UNICODETEXT = 13
            if user32.IsClipboardFormatAvailable(13):
                result.text = self._get_text_internal()
            # CF_DIB = 8
            if user32.IsClipboardFormatAvailable(CF_DIB):
                img = self._get_image_internal()
                if img is not None:
                    result.image_bgra, result.image_width, result.image_height = img
            # CF_HDROP = 15
            if user32.IsClipboardFormatAvailable(CF_HDROP):
                result.files = self._get_files_internal()
            # HTML Format（自定义注册格式）
            html_fmt = user32.RegisterClipboardFormatW("HTML Format")
            if html_fmt and user32.IsClipboardFormatAvailable(html_fmt):
                result.html = self._get_html_internal(html_fmt)
            return result
        finally:
            user32.CloseClipboard()

    def set_image(self, bgra_data: bytes, width: int, height: int) -> bool:
        """写入 BGRA 图像（CF_DIB）"""
        if not bgra_data or width <= 0 or height <= 0:
            return False
        if not user32.OpenClipboard(None):
            return False
        try:
            user32.EmptyClipboard()
            return self._set_image_internal(bgra_data, width, height)
        finally:
            user32.CloseClipboard()

    def get_image(self):
        """读取图像，返回 (bgra_bytes, width, height) 或 None"""
        if not user32.OpenClipboard(None):
            return None
        try:
            return self._get_image_internal()
        finally:
            user32.CloseClipboard()

    def set_files(self, files: List[str]) -> bool:
        """写入文件列表（CF_HDROP）"""
        if not files:
            return False
        if not user32.OpenClipboard(None):
            return False
        try:
            user32.EmptyClipboard()
            return self._set_files_internal(files)
        finally:
            user32.CloseClipboard()

    def get_files(self) -> List[str]:
        """读取文件列表"""
        if not user32.OpenClipboard(None):
            return []
        try:
            return self._get_files_internal()
        finally:
            user32.CloseClipboard()

    def set_html(self, html: str, text: str = "") -> bool:
        """写入 HTML 片段（CF_HTML 注册格式）"""
        if not html:
            return False
        if not user32.OpenClipboard(None):
            return False
        try:
            user32.EmptyClipboard()
            return self._set_html_internal(html, text)
        finally:
            user32.CloseClipboard()

    def get_html(self) -> Optional[str]:
        """读取 HTML 片段"""
        html_fmt = user32.RegisterClipboardFormatW("HTML Format")
        if not html_fmt:
            return None
        if not user32.OpenClipboard(None):
            return None
        try:
            if not user32.IsClipboardFormatAvailable(html_fmt):
                return None
            return self._get_html_internal(html_fmt)
        finally:
            user32.CloseClipboard()

    def clear(self) -> bool:
        """清空剪贴板所有格式"""
        if not user32.OpenClipboard(None):
            return False
        try:
            user32.EmptyClipboard()
            return True
        finally:
            user32.CloseClipboard()

    # ==================== 富内容内部实现 ====================

    def _set_text_internal(self, text: str) -> bool:
        """内部文本写入（不打开/关闭剪贴板，假设已打开并 EmptyClipboard）"""
        text_bytes = (text + "\0").encode("utf-16-le")
        size = len(text_bytes)
        h_mem = windll.kernel32.GlobalAlloc(GMEM_MOVEABLE | 0x0040, size)  # GMEM_ZEROINIT
        if not h_mem:
            return False
        ptr = windll.kernel32.GlobalLock(c_void_p(h_mem))
        if not ptr:
            windll.kernel32.GlobalFree(h_mem)
            return False
        try:
            ctypes.memmove(ptr, text_bytes, size)
        finally:
            windll.kernel32.GlobalUnlock(c_void_p(h_mem))
        # CF_UNICODETEXT = 13
        return bool(user32.SetClipboardData(13, c_void_p(h_mem)))

    def _set_image_internal(self, bgra_data: bytes, width: int, height: int) -> bool:
        """内部图像写入：构造 BITMAPINFOHEADER + 像素数据（CF_DIB 要求行序自下而上）"""
        expected = width * height * 4
        if len(bgra_data) < expected:
            logger.error("Image data too small: %d < %d", len(bgra_data), expected)
            return False

        bmi = BITMAPINFOHEADER()
        bmi.biSize = sizeof(BITMAPINFOHEADER)
        bmi.biWidth = width
        bmi.biHeight = height  # 正值 → 自下而上 DIB（CF_DIB 标准）
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = 0  # BI_RGB

        # 输入 BGRA 为自上而下，需翻转为自下而上
        row_size = width * 4
        flipped = bytearray(expected)
        for y in range(height):
            src_off = y * row_size
            dst_off = (height - 1 - y) * row_size
            flipped[dst_off:dst_off + row_size] = bgra_data[src_off:src_off + row_size]

        total = sizeof(BITMAPINFOHEADER) + expected
        h_mem = windll.kernel32.GlobalAlloc(GMEM_MOVEABLE | 0x0040, total)
        if not h_mem:
            return False
        ptr = windll.kernel32.GlobalLock(c_void_p(h_mem))
        if not ptr:
            windll.kernel32.GlobalFree(h_mem)
            return False
        try:
            ctypes.memmove(ptr, byref(bmi), sizeof(BITMAPINFOHEADER))
            ctypes.memmove(ptr + sizeof(BITMAPINFOHEADER), bytes(flipped), expected)
        finally:
            windll.kernel32.GlobalUnlock(c_void_p(h_mem))
        return bool(user32.SetClipboardData(CF_DIB, c_void_p(h_mem)))

    def _get_image_internal(self):
        """内部图像读取：解析 CF_DIB → (bgra_bytes, width, height)，统一为自上而下 BGRA"""
        h_mem = user32.GetClipboardData(CF_DIB)
        if not h_mem:
            return None
        ptr = windll.kernel32.GlobalLock(c_void_p(h_mem))
        if not ptr:
            return None
        try:
            bmi = ctypes.cast(ptr, POINTER(BITMAPINFOHEADER)).contents
            width = bmi.biWidth
            height = bmi.biHeight
            if height < 0:
                # 负值 → 自上而下 DIB（少数情况）
                height = -height
                top_down = True
            else:
                top_down = False
            row_size = width * 4
            # 像素数据紧跟在 BITMAPINFOHEADER 之后
            # 注意：biClrUsed/biCompression 可能引入调色板，这里仅支持 32bpp BI_RGB
            pixel_ptr = ptr + sizeof(BITMAPINFOHEADER)
            raw = ctypes.string_at(pixel_ptr, row_size * height)
            if top_down:
                bgra = bytes(raw)
            else:
                # 自下而上 → 翻转为自上而下
                bgra = bytearray(row_size * height)
                for y in range(height):
                    src_off = y * row_size
                    dst_off = (height - 1 - y) * row_size
                    bgra[dst_off:dst_off + row_size] = raw[src_off:src_off + row_size]
                bgra = bytes(bgra)
            return (bgra, width, height)
        finally:
            windll.kernel32.GlobalUnlock(c_void_p(h_mem))

    def _set_files_internal(self, files: List[str]) -> bool:
        """内部文件列表写入：构造 DROPFILES + 路径数组（CF_HDROP）"""

        class DROPFILES(Structure):
            _fields_ = [
                ("pFiles", c_uint),     # 结构体大小
                ("pt", wintypes.POINT),  # 0,0
                ("fNC", c_int),         # 0
                ("fWide", c_int),       # 1 = Unicode
            ]

        # 编码所有路径为 UTF-16-LE，每条以 \0 结尾，整体以 \0\0 结尾
        encoded = b"".join((f + "\0").encode("utf-16-le") for f in files) + b"\0\0"
        total = sizeof(DROPFILES) + len(encoded)
        h_mem = windll.kernel32.GlobalAlloc(GMEM_MOVEABLE | 0x0040, total)
        if not h_mem:
            return False
        ptr = windll.kernel32.GlobalLock(c_void_p(h_mem))
        if not ptr:
            windll.kernel32.GlobalFree(h_mem)
            return False
        try:
            df = DROPFILES()
            df.pFiles = sizeof(DROPFILES)
            df.pt = wintypes.POINT(0, 0)
            df.fNC = 0
            df.fWide = 1  # Unicode
            ctypes.memmove(ptr, byref(df), sizeof(DROPFILES))
            ctypes.memmove(ptr + sizeof(DROPFILES), encoded, len(encoded))
        finally:
            windll.kernel32.GlobalUnlock(c_void_p(h_mem))
        return bool(user32.SetClipboardData(CF_HDROP, c_void_p(h_mem)))

    def _get_files_internal(self) -> List[str]:
        """内部文件列表读取：通过 DragQueryFileW 枚举 CF_HDROP"""
        h_mem = user32.GetClipboardData(CF_HDROP)
        if not h_mem:
            return []
        # DragQueryFileW 接受 HDROP（直接用剪贴板内存句柄）
        ptr = windll.kernel32.GlobalLock(c_void_p(h_mem))
        if not ptr:
            # 某些情况下 GetClipboardData 返回的句柄可直接使用
            hdrop = h_mem
        else:
            hdrop = h_mem
        try:
            count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
            files = []
            for i in range(count):
                length = shell32.DragQueryFileW(hdrop, i, None, 0)
                buf = create_unicode_buffer(length + 1)
                shell32.DragQueryFileW(hdrop, i, buf, length + 1)
                files.append(buf.value)
            return files
        finally:
            if ptr:
                windll.kernel32.GlobalUnlock(c_void_p(h_mem))

    def _set_html_internal(self, html: str, text: str) -> bool:
        """内部 HTML 写入：构造 CF_HTML 规范格式"""
        # 同时写入纯文本回退
        if text:
            self._set_text_internal(text)

        html_fmt = user32.RegisterClipboardFormatW("HTML Format")
        if not html_fmt:
            return False

        # CF_HTML 头部模板（偏移量占位 10 位，便于精确计算）
        # 注意：偏移量按 UTF-8 字节数计算
        header_template = (
            "Version:0.9\r\n"
            "StartHTML:{:010d}\r\n"
            "EndHTML:{:010d}\r\n"
            "StartFragment:{:010d}\r\n"
            "EndFragment:{:010d}\r\n"
        )
        # 先用占位符计算各段长度
        # 头部固定长度（5 行 × \r\n，每行约 23 字节占位）→ 用 format 计算实际
        # 用 placeholder 占位后 format 填入实际数字
        html_body = (
            "<html><body><!--StartFragment-->"
            + html
            + "<!--EndFragment--></body></html>"
        )

        # 用 0 占位计算头部字节长度
        placeholder_header = header_template.format(0, 0, 0, 0)
        header_len = len(placeholder_header.encode("utf-8"))
        start_html = header_len
        start_fragment = start_html + len(
            "<html><body><!--StartFragment-->".encode("utf-8")
        )
        end_fragment = start_fragment + len(html.encode("utf-8"))
        end_html = start_html + len(html_body.encode("utf-8"))

        full = (
            header_template.format(start_html, end_html, start_fragment, end_fragment)
            + html_body
        )
        data = full.encode("utf-8")

        h_mem = windll.kernel32.GlobalAlloc(GMEM_MOVEABLE | 0x0040, len(data))
        if not h_mem:
            return False
        ptr = windll.kernel32.GlobalLock(c_void_p(h_mem))
        if not ptr:
            windll.kernel32.GlobalFree(h_mem)
            return False
        try:
            ctypes.memmove(ptr, data, len(data))
        finally:
            windll.kernel32.GlobalUnlock(c_void_p(h_mem))
        return bool(user32.SetClipboardData(html_fmt, c_void_p(h_mem)))

    def _get_html_internal(self, html_fmt: int) -> Optional[str]:
        """内部 HTML 读取：解析 CF_HTML，提取 StartFragment/EndFragment 之间的内容"""
        h_mem = user32.GetClipboardData(html_fmt)
        if not h_mem:
            return None
        ptr = windll.kernel32.GlobalLock(c_void_p(h_mem))
        if not ptr:
            return None
        try:
            # CF_HTML 是 UTF-8 编码
            raw = ctypes.string_at(ptr)
            text = raw.decode("utf-8", errors="ignore")
            # 解析 StartFragment:NNNNNNNNNN 与 EndFragment:NNNNNNNNNN
            import re

            m_start = re.search(r"StartFragment:(\d+)", text)
            m_end = re.search(r"EndFragment:(\d+)", text)
            if m_start and m_end:
                start = int(m_start.group(1))
                end = int(m_end.group(1))
                # 偏移量是相对原始 UTF-8 字节流的字节数
                fragment = raw[start:end].decode("utf-8", errors="ignore")
                return fragment
            # 无头部标记，直接返回全部内容
            return text
        finally:
            windll.kernel32.GlobalUnlock(c_void_p(h_mem))


# ==================== 系统对话框实现 ====================


class WindowsSystemDialogs(ISystemDialogs):
    """Windows 系统对话框实现（文件对话框 + 确认对话框，均为模态）"""

    @staticmethod
    def _owner_handle(owner: Optional[IWindow]) -> Optional[int]:
        """IWindow → 原生 HWND；owner 为空时返回 None（无宿主窗口）"""
        return owner.handle if owner is not None else None

    def show_confirm(
        self,
        title: str,
        message: str,
        icon: NotificationIcon = NotificationIcon.NONE,
        *,
        owner: Optional[IWindow] = None,
    ) -> bool:
        """显示确认对话框（Windows MessageBoxW）"""
        flags = MB_YESNO | MB_SETFOREGROUND
        flags |= self._messagebox_icon_flag(icon)

        result = user32.MessageBoxW(self._owner_handle(owner) or 0, message, title, flags)
        return bool(result == IDYES)

    # ==================== 文件对话框 ====================

    def open_file(
        self,
        title: str = "打开文件",
        filters: Optional[list] = None,
        initial_dir: str = "",
        multi_select: bool = False,
        *,
        owner: Optional[IWindow] = None,
    ) -> Optional[Union[str, List[str]]]:
        return self._show_file_dialog(
            title=title,
            filters=filters,
            initial_dir=initial_dir,
            multi_select=multi_select,
            save_mode=False,
            owner=owner,
        )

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
        result = self._show_file_dialog(
            title=title,
            filters=filters,
            initial_dir=initial_dir,
            multi_select=False,
            save_mode=True,
            default_extension=default_extension,
            default_filename=default_filename,
            owner=owner,
        )
        # 保存对话框为单选；防御性处理多选返回
        if isinstance(result, list):
            return result[0] if result else None
        return result

    def open_folder(
        self,
        title: str = "选择文件夹",
        initial_dir: str = "",
        *,
        owner: Optional[IWindow] = None,
    ) -> Optional[str]:
        """打开文件夹选择对话框（使用现代 IFileOpenDialog API）"""
        try:
            ole32 = windll.ole32
            shell32 = windll.shell32

            # COM 套间初始化/归还统一走 threading_support（按线程引用计数）
            com_acquired = acquire_com_apartment()

            try:
                pfd = c_void_p()
                hr = ole32.CoCreateInstance(
                    byref(CLSID_FileOpenDialog), None, CLSCTX_INPROC_SERVER, byref(IID_IFileOpenDialog), byref(pfd)
                )
                if hr < 0:
                    logger.error("Folder dialog error: CoCreateInstance failed 0x%08X", hr)
                    return None

                vtbl = cast(pfd, POINTER(POINTER(IFileOpenDialogVtbl))).contents.contents

                options = FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM
                vtbl.SetOptions(pfd, options)

                vtbl.SetTitle(pfd, title)

                if initial_dir:
                    ppsi = c_void_p()
                    hr = shell32.SHCreateItemFromParsingName(initial_dir, None, byref(IID_IShellItem), byref(ppsi))
                    if hr >= 0 and ppsi:
                        vtbl.SetFolder(pfd, ppsi)
                        psi_vtbl = cast(ppsi, POINTER(POINTER(IShellItemVtbl))).contents.contents
                        psi_vtbl.Release(ppsi)

                hr = vtbl.Show(pfd, self._owner_handle(owner))
                if hr < 0:
                    vtbl.Release(pfd)
                    return None

                ppsi_result = c_void_p()
                hr = vtbl.GetResult(pfd, byref(ppsi_result))
                vtbl.Release(pfd)

                if hr < 0 or not ppsi_result:
                    return None

                psi_vtbl = cast(ppsi_result, POINTER(POINTER(IShellItemVtbl))).contents.contents
                psz_path = c_wchar_p()
                hr = psi_vtbl.GetDisplayName(ppsi_result, SIGDN_FILESYSPATH, byref(psz_path))
                result = psz_path.value if hr >= 0 and psz_path else None
                if psz_path:
                    ole32.CoTaskMemFree(psz_path)
                psi_vtbl.Release(ppsi_result)
                return result

            finally:
                if com_acquired:
                    release_com_apartment()

        except Exception as e:
            logger.error("Folder dialog error: %s", e)
            return None

    def _show_file_dialog(
        self,
        title: str,
        filters: Optional[list],
        initial_dir: str,
        multi_select: bool,
        save_mode: bool,
        default_extension: str = "",
        default_filename: str = "",
        owner: Optional[IWindow] = None,
    ) -> Optional[Union[str, List[str]]]:
        try:
            buf_size = 65536 if multi_select else 260
            file_buf = create_unicode_buffer(buf_size)
            if default_filename:
                file_buf.value = default_filename

            ofn = OPENFILENAMEW()
            ofn.lStructSize = sizeof(OPENFILENAMEW)
            ofn.hwndOwner = self._owner_handle(owner)

            # lpstrFilter uses embedded nulls as Win32 separator, so we must
            # use a buffer instead of a Python string to avoid ctypes
            # "embedded null character" error.
            filter_buf = None
            if filters:
                filter_str = ""
                for desc, pattern in filters:
                    filter_str += f"{desc}\0{pattern}\0"
                filter_str += "\0"
                filter_buf = create_unicode_buffer(filter_str)
                ofn.lpstrFilter = cast(filter_buf, c_wchar_p)
            else:
                ofn.lpstrFilter = None

            ofn.nFilterIndex = 1
            ofn.lpstrFile = cast(file_buf, c_wchar_p)
            ofn.nMaxFile = buf_size
            ofn.lpstrFileTitle = None
            ofn.nMaxFileTitle = 0
            ofn.lpstrInitialDir = initial_dir if initial_dir else None
            ofn.lpstrTitle = title
            ofn.lpstrDefExt = default_extension if default_extension else None

            flags = 0x00080000
            flags |= 0x00002000
            flags |= 0x00001000
            if multi_select:
                flags |= 0x00000200
            ofn.Flags = flags

            comdlg32 = windll.comdlg32
            if save_mode:
                result = comdlg32.GetSaveFileNameW(byref(ofn))
            else:
                result = comdlg32.GetOpenFileNameW(byref(ofn))

            if not result:
                err = ctypes.windll.comdlg32.CommDlgExtendedError()
                if err == 0:
                    return None
                logger.error("File dialog error: %s", err)
                return None

            if multi_select:
                return self._parse_multi_select_result(file_buf, buf_size)
            else:
                return file_buf.value

        except Exception as e:
            logger.error("File dialog error: %s", e)
            return None

    def _parse_multi_select_result(self, file_buf, buf_size: int) -> List[str]:
        raw = file_buf[:]
        dir_end = raw.find("\0")
        if dir_end <= 0:
            return []
        directory = raw[:dir_end]
        rest = raw[dir_end + 1 :]
        double_null = rest.find("\0\0")
        if double_null >= 0:
            rest = rest[:double_null]
        filenames = [f for f in rest.split("\0") if f]
        if not filenames:
            return [directory]
        return [f"{directory}\\{f}" for f in filenames]

    @staticmethod
    def _messagebox_icon_flag(icon: NotificationIcon) -> int:
        """将 NotificationIcon 转换为 Windows MB_ICON* 标志"""
        mapping = {
            NotificationIcon.NONE: 0,
            NotificationIcon.INFORMATION: MB_ICONINFORMATION,
            NotificationIcon.WARNING: MB_ICONWARNING,
            NotificationIcon.CRITICAL: MB_ICONERROR,
        }
        return mapping.get(icon, 0)


# ==================== 全局快捷键实现 ====================


class WindowsHotkeys(IHotkeys):
    """Windows 全局快捷键实现

    使用 RegisterHotKey + 隐藏消息窗口接收 WM_HOTKEY。
    参考系统托盘的隐藏窗口设计（WindowsSystemTray._create_message_window）。
    全局快捷键不依赖窗口焦点，按下组合键即触发回调。
    """

    def __init__(self):
        self._hwnd = None  # 隐藏消息窗口句柄
        self._wnd_proc_ref = None  # 防止 GC 回收窗口过程
        self._hotkeys = {}  # {hotkey_id: HotkeySpec}
        self._class_name = f"LyncUI_HotkeyMsgWND_{id(self)}"
        # 延迟创建窗口：避免在主线程消息循环未启动时阻塞
        # 首次 register 时才创建
        self._window_created = False

    def register(self, hotkey_id, modifiers, key, callback) -> bool:
        """注册全局快捷键

        Args:
            hotkey_id: 应用层分配的唯一 ID
            modifiers: 修饰键位掩码（HotkeyModifiers；数值与 Win32 MOD_* 一致）
            key: 可移植逻辑键（Key；接受 int 即枚举数值）
            callback: 触发回调

        Returns:
            注册成功返回 True，已被占用或失败返回 False
        """
        vk = int(key)
        self._ensure_window()
        if not user32.RegisterHotKey(self._hwnd, hotkey_id, int(modifiers), vk):
            logger.warning("RegisterHotKey failed for id=%s (vk=%s, mod=%s)", hotkey_id, vk, modifiers)
            return False
        self._hotkeys[hotkey_id] = HotkeySpec(
            id=hotkey_id, modifiers=int(modifiers), key=key, callback=callback
        )
        logger.debug("Hotkey registered: id=%s vk=%s mod=%s", hotkey_id, vk, modifiers)
        return True

    def unregister(self, hotkey_id) -> bool:
        """注销全局快捷键"""
        if hotkey_id not in self._hotkeys:
            return False
        user32.UnregisterHotKey(self._hwnd, hotkey_id)
        del self._hotkeys[hotkey_id]
        return True

    def unregister_all(self):
        """注销所有已注册的全局快捷键"""
        for hid in list(self._hotkeys.keys()):
            user32.UnregisterHotKey(self._hwnd, hid)
        self._hotkeys.clear()

    def is_registered(self, hotkey_id) -> bool:
        """检查指定 ID 的快捷键是否已注册"""
        return hotkey_id in self._hotkeys

    def cleanup(self):
        """清理：注销所有快捷键 + 销毁隐藏窗口"""
        self.unregister_all()
        if self._hwnd:
            user32.DestroyWindow(self._hwnd)
            self._hwnd = None
        self._wnd_proc_ref = None
        self._window_created = False

    # ==================== 内部实现 ====================

    def _ensure_window(self):
        """延迟创建隐藏消息窗口（首次 register 时）"""
        if self._window_created:
            return

        self._hwnd, self._wnd_proc_ref = create_message_window(
            self._class_name, self._wnd_proc, window_name="LyncUI_HotkeyMsgWindow"
        )
        if not self._hwnd:
            logger.error("Failed to create hotkey message window")
            return

        self._window_created = True
        logger.debug("Hotkey message window created: hwnd=%s", self._hwnd)

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        """隐藏窗口的消息处理过程"""
        if msg == WM_HOTKEY:
            # wparam = hotkey_id（应用层分配）
            spec = self._hotkeys.get(wparam)
            if spec and spec.callback:
                try:
                    spec.callback()
                except Exception:
                    logger.exception("Hotkey callback error for id=%s", wparam)
            return 0

        if msg == WM_DESTROY:
            return 0

        return user32.DefWindowProcW(
            wintypes.HWND(hwnd), c_uint(msg), wintypes.WPARAM(wparam), wintypes.LPARAM(lparam)
        )


# ==================== 系统主题实现 ====================


class WindowsSystemTheme(ISystemTheme):
    """Windows 系统主题实现

    - 暗黑模式：读取注册表 HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize\\AppsUseLightTheme
    - 强调色：DwmGetColorizationColor()（返回 0xAARRGGBB）
    - 变化监听：主窗口收到 WM_SETTINGCHANGE 后经 ISystemTheme.refresh_from_system
               公共接口通知本类重新读取（ISystemTheme 不创建自己的窗口，借用主窗口转发）
    """

    def __init__(self):
        self._callback = None
        self._cached_theme = None  # 缓存主题信息，用于变化检测

    def get_theme_info(self) -> SystemThemeInfo:
        """获取当前系统主题信息"""
        return SystemThemeInfo(
            is_dark_mode=self.is_dark_mode(),
            accent_color=self.get_accent_color(),
        )

    def is_dark_mode(self) -> bool:
        """读取 AppsUseLightTheme 注册表

        Returns:
            True 表示当前为暗黑模式（AppsUseLightTheme=0）；
            读取失败默认返回 False（浅色模式）
        """
        try:
            import winreg

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                0,
                winreg.KEY_READ,
            )
            try:
                value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
                # 0 = 暗黑模式，1 = 浅色模式
                return bool(value == 0)
            finally:
                winreg.CloseKey(key)
        except FileNotFoundError:
            # 注册表项不存在（旧版 Windows），默认浅色
            return False
        except Exception as e:
            logger.warning("Failed to read dark mode registry: %s", e)
            return False

    def get_accent_color(self):
        """获取系统强调色

        Returns:
            Color 实例，失败返回 None
        """
        # ✅ 优先从注册表读取（最稳定，Win8+ 系统始终维护此键；
        # 系统强调色变化时 DWM 服务会同步更新此值）。
        # DwmGetColorizationColor() 在某些环境下会触发访问违规
        # （ctypes 函数指针 ABI 异常），故仅作为兜底。
        argb = self._read_accent_color_from_registry()
        if argb is None and dwmapi is not None:
            argb = self._read_accent_color_via_dwmapi()
        if argb is None:
            return None
        # 0xAARRGGBB → 提取 RGB（忽略 Alpha）
        from ...core.graphics import Color

        r = (argb >> 16) & 0xFF
        g = (argb >> 8) & 0xFF
        b = argb & 0xFF
        return Color(r=r, g=g, b=b)

    def is_reduced_motion(self) -> bool:
        """"在 Windows 中显示动画"关闭时返回 True（prefers-reduced-motion 等价）。

        读取系统参数 ``SPI_GETCLIENTAREAANIMATION``（0x1042）：返回 0 表示用户
        关闭了窗口/控件动画。查询失败按 False（不降低动效，避免误伤）。
        """
        try:
            enabled = wintypes.BOOL(1)
            ok = windll.user32.SystemParametersInfoW(
                0x1042, 0, byref(enabled), 0
            )
            if ok:
                return not bool(enabled.value)
        except Exception as e:
            logger.debug("Failed to read SPI_GETCLIENTAREAANIMATION: %s", e)
        return False

    @staticmethod
    def _read_accent_color_from_registry():
        """从 HKCU\\Software\\Microsoft\\Windows\\DWM\\ColorizationColor 读取 ARGB 值"""
        try:
            import winreg

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\DWM",
                0,
                winreg.KEY_READ,
            )
            try:
                value, _ = winreg.QueryValueEx(key, "ColorizationColor")
                # value 为 REG_DWORD，可能是负数（带符号 32 位），转为无符号
                return value & 0xFFFFFFFF
            finally:
                winreg.CloseKey(key)
        except FileNotFoundError:
            return None
        except Exception as e:
            logger.debug("Failed to read accent color from registry: %s", e)
            return None

    @staticmethod
    def _read_accent_color_via_dwmapi():
        """通过 DwmGetColorizationColor() 读取 ARGB 值（兜底）"""
        try:
            # 使用独立的 WinDLL 实例，避免 windll.dwmapi 全局单例污染
            _dwm = ctypes.WinDLL("dwmapi")
            fn = _dwm.DwmGetColorizationColor
            fn.restype = ctypes.c_long  # HRESULT
            fn.argtypes = [ctypes.POINTER(wintypes.DWORD)]
            color = wintypes.DWORD(0)
            if fn(byref(color)) == 0:  # S_OK
                return color.value
        except Exception:
            logger.debug("DwmGetColorizationColor failed", exc_info=True)
        return None

    def set_theme_change_callback(self, callback):
        """设置主题变化回调

        Args:
            callback: 主题变化时调用，参数为 (事件类型, 新主题信息)；
                      传入 None 取消回调
        """
        self._callback = callback

    def refresh_from_system(self) -> None:
        """重新读取系统主题并与缓存对比，变化时调用回调（ISystemTheme 契约）

        由 WindowsWindow 在收到 WM_SETTINGCHANGE（区域 "ImmersiveColorSet"）
        时经公共接口调用；也可由调用方主动触发。
        """
        try:
            new_theme = self.get_theme_info()
            old = self._cached_theme
            self._cached_theme = new_theme
            if self._callback and (
                old is None
                or old.is_dark_mode != new_theme.is_dark_mode
                or old.accent_color != new_theme.accent_color
            ):
                self._callback(SystemThemeEvent.DARK_MODE_CHANGED, new_theme)
        except Exception:
            logger.debug("Theme refresh failed", exc_info=True)


# ==================== 系统服务门面 ====================


class WindowsSystem(ISystem):
    """Windows 系统服务门面（进程单例）

    作为 Windows 平台的统一入口，组合系统服务子模块（tray/clipboard/dialogs/
    autostart/hotkeys/theme），并提供窗口无关的进程级方法（显示器枚举/全局光标/
    全局鼠标），委托给 WindowsWindowManager 单例实现。窗口相关的进程级方法
    （消息循环/退出消息）见 IWindow，由 WindowsWindow 实现。

    典型用法：
        system = WindowsSystem()
        system.tray.show()                       # 托盘（子模块）
        system.clipboard.set_text(...)           # 剪贴板（子模块）
        system.dialogs.open_file(..., owner=w)   # 对话框（owner 为 IWindow）
        system.hotkeys.register(...)             # 全局快捷键（子模块）
        system.theme.is_dark_mode()              # 系统主题（子模块）
        system.get_monitors()                    # 显示器枚举（进程级）
        system.get_cursor_position()             # 全局光标（进程级）

    系统服务子模块在构造时初始化，行为不变。

    托盘为按需配置的可视化资源：构造时不接受任何参数，调用方在需要托盘时
    通过 ISystemTray.init(...) 一次性配置参数（或通过各 setter 增量修改），
    再调用 show() 显示。
    """

    def __init__(self):
        self._tray = WindowsSystemTray()
        self._clipboard = WindowsClipboard()
        self._dialogs = WindowsSystemDialogs()
        self._autostart = WindowsAutoStart()
        self._hotkeys = WindowsHotkeys()
        self._theme = WindowsSystemTheme()
        # 进程级窗口无关方法（显示器/光标）委托给 WindowsWindowManager 单例
        self._wm = _get_window_manager()

    @property
    def tray(self) -> ISystemTray:
        return self._tray

    @property
    def clipboard(self) -> IClipboard:
        return self._clipboard

    @property
    def dialogs(self) -> ISystemDialogs:
        return self._dialogs

    @property
    def autostart(self) -> IAutostart:
        return self._autostart

    @property
    def hotkeys(self) -> IHotkeys:
        return self._hotkeys

    @property
    def theme(self) -> ISystemTheme:
        return self._theme

    # === 进程级窗口无关方法 ===

    def get_cursor_position(self) -> tuple:
        """获取鼠标光标的全局屏幕坐标（不依赖窗口焦点）"""
        return self._wm.get_cursor_position()

    def is_mouse_button_pressed(self, button: str = "left") -> bool:
        """检查鼠标按键是否处于按下状态（全局检测，不限于本窗口）"""
        return self._wm.is_mouse_button_pressed(button)

    def get_monitors(self) -> List[MonitorInfo]:
        """枚举所有显示器"""
        return self._wm.get_monitors()

    def get_monitor_info(self, monitor_id: int) -> Optional[MonitorInfo]:
        """查询指定显示器信息（monitor_id 为 MonitorInfo.id）"""
        return self._wm.get_monitor_info(monitor_id)

    def cleanup(self):
        self._tray.cleanup()
        self._hotkeys.cleanup()


