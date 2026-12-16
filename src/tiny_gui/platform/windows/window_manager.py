"""
Windows 平台窗口管理器（内部助手）

重构后仅作为 WindowsWindow 的内部助手，不再持有每窗口状态。
职责：
1. 窗口类注册（register_window_class）
2. WndProc 路由（hwnd → WindowsWindow，通过 _windows 路由表）
3. 共享 COM 资源（ITaskbarList3 缓存，_get_taskbar_list）
4. 进程级方法（显示器枚举/查询、全局光标查询）

每窗口方法已迁移至 WindowsWindow（直接调用 Win32 API）。
本模块同时定义 Windows 平台所需的 Win32 常量、结构体、DLL 句柄与
argtypes 设置，供 WindowsWindow 导入使用。
"""

import atexit
import ctypes
import hashlib
import os
import sys
from ctypes import (
    CFUNCTYPE,
    POINTER,
    WINFUNCTYPE,
    Structure,
    byref,
    c_int,
    c_long,
    c_short,
    c_ubyte,
    c_uint,
    c_ulong,
    c_ushort,
    c_void_p,
    c_wchar,
    c_wchar_p,
    cast,
    sizeof,
    windll,
    wintypes,
)
from typing import Any, Callable, List, Optional, Tuple

from ...core import Rect
from ...core.logger import logger
from ..window import MonitorInfo
from .threading_support import acquire_com_apartment, current_thread_id, release_com_apartment

# ==================== Windows API常量定义 ====================

WS_OVERLAPPEDWINDOW = 0x00CF0000
WS_VISIBLE = 0x10000000
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_SYSMENU = 0x00080000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
CS_HREDRAW = 0x0002
CS_VREDRAW = 0x0001
CS_DBLCLKS = 0x0008
IDC_ARROW = 32512
WHITE_BRUSH = 0
SW_SHOW = 5
SW_HIDE = 0
SW_MINIMIZE = 6
SW_MAXIMIZE = 3
SW_RESTORE = 9
CW_USEDEFAULT = 0x80000000

# 窗口状态检查常量
GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_MINIMIZE = 0x20000000
WS_MAXIMIZE = 0x01000000

# 全屏相关常量
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
MONITOR_DEFAULTTONULL = 0
MONITOR_DEFAULTTONEAREST = 2

# DPI 感知相关常量
PROCESS_PER_MONITOR_DPI_AWARE = 2  # Per-Monitor DPI Aware (Windows 8.1+)
PROCESS_SYSTEM_DPI_AWARE = 1  # System DPI Aware

# 分层窗口相关常量
WS_EX_LAYERED = 0x00080000
LWA_ALPHA = 0x00000002
LWA_COLORKEY = 0x00000001

# 扩展样式：显式声明窗口属于任务栏（无边框窗口不再依赖 WS_CAPTION 推断）
WS_EX_APPWINDOW = 0x00040000

# === 拖放 ===
WM_DROPFILES = 0x0233

# === DPI 变化 ===
WM_DPICHANGED = 0x02E0

# === 应用前后台 / 窗口焦点 ===
WM_ACTIVATEAPP = 0x001C
WM_ACTIVATE = 0x0006
WM_DESTROY = 0x0002

# === 系统设置变化 ===
WM_SETTINGCHANGE = 0x001A

# === 非客户区命中测试 ===
WM_NCHITTEST = 0x0084
HTCLIENT = 1
HTCAPTION = 2
# 缩放热区（四边 + 四角，DefWindowProc 的 HT* 约定）
HTLEFT = 10
HTRIGHT = 11
HTTOP = 12
HTTOPLEFT = 13
HTTOPRIGHT = 14
HTBOTTOM = 15
HTBOTTOMLEFT = 16
HTBOTTOMRIGHT = 17
WM_NCLBUTTONDOWN = 0xA1

# === 无边框窗口（title_bar=False）：客户区铺满 / 最大化贴工作区 / 圆角 ===
WM_SIZE = 0x0005
WM_GETMINMAXINFO = 0x0024
WM_NCCALCSIZE = 0x0083
SM_CXSIZEFRAME = 32
SM_CXPADDEDBORDER = 92

# === SetWindowPos 标志 ===
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010

# === RegisterHotKey 修饰键 ===
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

# === WM_HOTKEY ===
WM_HOTKEY = 0x0312

# === 任务栏进度状态标志 (ITaskbarList3::SetProgressState) ===
TBPF_NOPROGRESS = 0x00000000
TBPF_INDETERMINATE = 0x00000001
TBPF_NORMAL = 0x00000002
TBPF_ERROR = 0x00000004
TBPF_PAUSED = 0x00000008

# === FlashWindowEx 标志 ===
FLASHW_STOP = 0x00000000
FLASHW_CAPTION = 0x00000001
FLASHW_TRAY = 0x00000002
FLASHW_ALL = FLASHW_CAPTION | FLASHW_TRAY
FLASHW_TIMER = 0x00000004
FLASHW_TIMERNOFG = 0x0000000C  # 持续闪烁直到窗口获得焦点

# === COM 相关常量 ===
CLSCTX_INPROC_SERVER = 0x1
S_OK = 0
S_FALSE = 1


# ==================== Windows结构体定义 ====================


class WNDCLASS(Structure):
    """窗口类结构"""

    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", c_void_p),
        ("cbClsExtra", c_int),
        ("cbWndExtra", c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", c_void_p),  # HICON
        ("hCursor", c_void_p),  # HCURSOR
        ("hbrBackground", c_void_p),  # HBRUSH
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class WNDCLASSEXW(Structure):
    """扩展窗口类结构（Unicode版本）"""

    _fields_ = [
        ("cbSize", c_uint),
        ("style", c_uint),
        ("lpfnWndProc", c_void_p),
        ("cbClsExtra", c_int),
        ("cbWndExtra", c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", c_void_p),
        ("hCursor", c_void_p),
        ("hbrBackground", c_void_p),
        ("lpszMenuName", c_wchar_p),
        ("lpszClassName", c_wchar_p),
        ("hIconSm", c_void_p),
    ]


class MONITORINFOEXW(Structure):
    """显示器信息结构（Unicode 版本）"""

    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", c_wchar * 32),
    ]


class WINDOWPLACEMENT(Structure):
    """窗口位置与状态结构"""

    _fields_ = [
        ("length", wintypes.UINT),
        ("flags", wintypes.UINT),
        ("showCmd", wintypes.UINT),
        ("ptMinPosition", wintypes.POINT),
        ("ptMaxPosition", wintypes.POINT),
        ("rcNormalPosition", wintypes.RECT),
    ]


class FLASHWINFO(Structure):
    """FlashWindowEx 参数结构"""

    _fields_ = [
        ("cbSize", c_uint),
        ("hwnd", c_void_p),
        ("dwFlags", c_uint),
        ("uCount", c_uint),
        ("dwTimeout", c_uint),
    ]


# ==================== COM 接口结构定义 ====================


class _GUID(Structure):
    """Windows GUID/CLSID/IID"""

    _fields_ = [
        ("Data1", c_ulong),
        ("Data2", c_ushort),
        ("Data3", c_ushort),
        ("Data4", c_ubyte * 8),
    ]


# CLSID/IID 常量
CLSID_TaskbarList = _GUID(0x56FDF344, 0xFD6D, 0x11D0, (0x95, 0x8A, 0x00, 0x60, 0x97, 0xC9, 0xA0, 0x90))
IID_ITaskbarList3 = _GUID(0xEA1AFB91, 0x9E28, 0x4B86, (0x90, 0xE9, 0x9E, 0x9F, 0x8A, 0x5E, 0xEF, 0xAF))


# --- COM 接口 vtable 定义 ---
# 每个 COM 接口的第一个字段是指向 vtable 的指针，vtable 中按声明顺序排列虚函数指针。


class ITaskbarList3Vtbl(Structure):
    """ITaskbarList3 vtable（含 IUnknown + ITaskbarList + ITaskbarList2 + ITaskbarList3）"""

    _fields_ = [
        # IUnknown
        ("QueryInterface", c_void_p),
        ("AddRef", c_void_p),
        ("Release", c_void_p),
        # ITaskbarList
        ("HrInit", c_void_p),
        ("AddTab", c_void_p),
        ("DeleteTab", c_void_p),
        ("ActivateTab", c_void_p),
        ("SetActiveAlt", c_void_p),
        # ITaskbarList2
        ("MarkFullscreenWindow", c_void_p),
        # ITaskbarList3
        ("SetProgressValue", c_void_p),
        ("SetProgressState", c_void_p),
        ("RegisterTab", c_void_p),
        ("UnregisterTab", c_void_p),
        ("SetTabOrder", c_void_p),
        ("SetTabOrderActivate", c_void_p),
        ("SetTabActive", c_void_p),
        ("ThumbBarAddButtons", c_void_p),
        ("ThumbBarSetImageList", c_void_p),
        ("SetOverlayIcon", c_void_p),
        ("SetThumbnailTooltip", c_void_p),
        ("SetThumbnailClip", c_void_p),
    ]


class ITaskbarList3(Structure):
    _fields_ = [("lpVtbl", POINTER(ITaskbarList3Vtbl))]


# ==================== Windows DLL加载 ====================

user32 = windll.user32
gdi32 = windll.gdi32
kernel32 = windll.kernel32
ole32 = windll.ole32
shell32 = windll.shell32
shcore: Any
try:
    shcore = windll.shcore
except (FileNotFoundError, OSError):
    shcore = None  # shcore.dll 仅在 Windows 8.1+ 可用

# 设置 GlobalAlloc 和 GlobalLock 的返回类型
kernel32.GlobalAlloc.restype = c_void_p
kernel32.GlobalLock.restype = c_void_p
kernel32.GetLastError.restype = wintypes.DWORD

# COM 相关函数签名（CoInitializeEx / CoUninitialize 统一由 threading_support 管理）
ole32.CoCreateInstance.argtypes = [c_void_p, c_void_p, c_uint, c_void_p, POINTER(c_void_p)]
ole32.CoCreateInstance.restype = c_long  # HRESULT

# FlashWindowEx 函数签名
user32.FlashWindowEx.argtypes = [POINTER(FLASHWINFO)]
user32.FlashWindowEx.restype = wintypes.BOOL

# ✅ 设置 SetWindowPos 的 argtypes/restype（64位兼容）
user32.SetWindowPos.argtypes = [
    wintypes.HWND,  # hWnd
    wintypes.HWND,  # hWndInsertAfter
    ctypes.c_int,  # X
    ctypes.c_int,  # Y
    ctypes.c_int,  # cx
    ctypes.c_int,  # cy
    wintypes.UINT,  # uFlags
]
user32.SetWindowPos.restype = wintypes.BOOL

# ✅ 设置 GetWindowLong/SetWindowLong（32位/64位兼容）
# 64位系统使用 Ptr 版本，32位系统使用普通版本
_is_64bit = sys.maxsize > 2**32
if _is_64bit:
    _GetWindowLong = user32.GetWindowLongPtrW
    _GetWindowLong.argtypes = [wintypes.HWND, ctypes.c_int]
    _GetWindowLong.restype = ctypes.c_longlong
    _SetWindowLong = user32.SetWindowLongPtrW
    _SetWindowLong.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_longlong]
    _SetWindowLong.restype = ctypes.c_longlong
else:
    _GetWindowLong = user32.GetWindowLongW
    _GetWindowLong.argtypes = [wintypes.HWND, ctypes.c_int]
    _GetWindowLong.restype = ctypes.c_long
    _SetWindowLong = user32.SetWindowLongW
    _SetWindowLong.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    _SetWindowLong.restype = ctypes.c_long

# ✅ 设置其他常用函数的 argtypes
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.c_void_p]
user32.GetWindowRect.restype = wintypes.BOOL
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.c_void_p]
user32.GetClientRect.restype = wintypes.BOOL

# shell32 用于拖放（DragAcceptFiles / DragQueryFileW / DragQueryPointW / DragFinish）
shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
shell32.DragAcceptFiles.restype = None
shell32.DragQueryFileW.argtypes = [c_void_p, c_uint, c_wchar_p, c_uint]
shell32.DragQueryFileW.restype = c_uint
# DragQueryPoint 无 W/A 变体（坐标为 int，非字符串）
shell32.DragQueryPoint.argtypes = [c_void_p, c_void_p]
shell32.DragQueryPoint.restype = wintypes.BOOL
shell32.DragFinish.argtypes = [c_void_p]
shell32.DragFinish.restype = None

# 显示器枚举与查询
user32.EnumDisplayMonitors.argtypes = [c_void_p, c_void_p, c_void_p, wintypes.LPARAM]
user32.EnumDisplayMonitors.restype = wintypes.BOOL
user32.GetMonitorInfoW.argtypes = [c_void_p, c_void_p]
user32.GetMonitorInfoW.restype = wintypes.BOOL
# MonitorFromWindow 已是 stdcall 函数，无 argtypes 也能用；显式声明提高 64 位稳定性
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = c_void_p
user32.MonitorFromRect.argtypes = [ctypes.c_void_p, wintypes.DWORD]
user32.MonitorFromRect.restype = c_void_p

# GetDpiForMonitor（Win8.1+，shcore 可用时设置）
if shcore is not None:
    try:
        shcore.GetDpiForMonitor.argtypes = [
            c_void_p,        # HMONITOR
            ctypes.c_int,    # MONITOR_DPI_TYPE (MDT_EFFECTIVE_DPI=0)
            ctypes.POINTER(c_uint),  # dpiX
            ctypes.POINTER(c_uint),  # dpiY
        ]
        shcore.GetDpiForMonitor.restype = ctypes.c_long  # HRESULT
    except (AttributeError, OSError):
        pass

# 窗口状态持久化
user32.GetWindowPlacement.argtypes = [wintypes.HWND, c_void_p]
user32.GetWindowPlacement.restype = wintypes.BOOL
user32.SetWindowPlacement.argtypes = [wintypes.HWND, c_void_p]
user32.SetWindowPlacement.restype = wintypes.BOOL

# 全局光标控制
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.SetCursorPos.restype = wintypes.BOOL
user32.ShowCursor.argtypes = [wintypes.BOOL]
user32.ShowCursor.restype = ctypes.c_int
user32.ClipCursor.argtypes = [c_void_p]
user32.ClipCursor.restype = wintypes.BOOL

# 全局快捷键
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL

# SendMessageW 用于 start_window_drag
user32.SendMessageW.argtypes = [wintypes.HWND, c_uint, wintypes.WPARAM, wintypes.LPARAM]
user32.SendMessageW.restype = ctypes.c_long
user32.ReleaseCapture.argtypes = []
user32.ReleaseCapture.restype = wintypes.BOOL
user32.ScreenToClient.argtypes = [wintypes.HWND, c_void_p]
user32.ScreenToClient.restype = wintypes.BOOL

# === 无边框窗口：缩放热区 / 圆角 / 最大化工作区 ===
user32.GetDpiForWindow.argtypes = [wintypes.HWND]
user32.GetDpiForWindow.restype = wintypes.UINT
user32.IsZoomed.argtypes = [wintypes.HWND]
user32.IsZoomed.restype = wintypes.BOOL
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.SetWindowRgn.argtypes = [wintypes.HWND, c_void_p, wintypes.BOOL]
user32.SetWindowRgn.restype = ctypes.c_int
# GetSystemMetricsForDpi 仅 Win10 1607+ 导出；缺失时调用方回退固定边框宽
try:
    user32.GetSystemMetricsForDpi.argtypes = [ctypes.c_int, wintypes.UINT]
    user32.GetSystemMetricsForDpi.restype = ctypes.c_int
except AttributeError:  # pragma: no cover - 旧系统兜底
    pass
# 客户区 ↔ 外框尺寸换算：优先按窗口 DPI 计算非客户区（Win10 1607+）
try:
    user32.AdjustWindowRectExForDpi.argtypes = [
        ctypes.c_void_p,  # LPRECT
        wintypes.DWORD,  # dwStyle
        wintypes.BOOL,  # bMenu
        wintypes.DWORD,  # dwExStyle
        wintypes.UINT,  # dpi
    ]
    user32.AdjustWindowRectExForDpi.restype = wintypes.BOOL
except AttributeError:  # pragma: no cover - 旧系统兜底
    pass
# 旧系统回退（使用进程 DPI 感知口径）
user32.AdjustWindowRectEx.argtypes = [
    ctypes.c_void_p,  # LPRECT
    wintypes.DWORD,  # dwStyle
    wintypes.BOOL,  # bMenu
    wintypes.DWORD,  # dwExStyle
]
user32.AdjustWindowRectEx.restype = wintypes.BOOL
# GDI 圆角区域：句柄是 64 位指针，必须声明 restype 防止截断
gdi32.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
gdi32.CreateRoundRectRgn.restype = c_void_p
gdi32.DeleteObject.argtypes = [c_void_p]
gdi32.DeleteObject.restype = wintypes.BOOL

# === TrackMouseEvent（WM_MOUSELEAVE 鼠标离开客户区追踪）===
TME_LEAVE = 0x00000002


class TRACKMOUSEEVENT(Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint),
        ("dwFlags", ctypes.c_uint),
        ("hwndTrack", wintypes.HWND),
        ("dwHoverTime", ctypes.c_uint),
    ]


user32.TrackMouseEvent.argtypes = [ctypes.POINTER(TRACKMOUSEEVENT)]
user32.TrackMouseEvent.restype = wintypes.BOOL

# 定义窗口过程函数类型
WNDPROC = CFUNCTYPE(ctypes.c_long, wintypes.HWND, c_uint, wintypes.WPARAM, wintypes.LPARAM)


def create_message_window(
    class_name: str,
    window_proc: Optional[Callable[..., Any]] = None,
    *,
    window_name: Optional[str] = None,
) -> Tuple[Optional[int], Optional[Any]]:
    """创建隐藏消息窗口（托盘 / 全局快捷键 / 唤醒窗口共用）。

    Args:
        class_name: 唯一窗口类名（重复注册会失败，调用方需保证实例唯一）
        window_proc: 窗口过程；None 使用 DefWindowProc
        window_name: 窗口标题（调试用）

    Returns:
        (hwnd, wnd_proc_ref)；失败时 hwnd=None。wnd_proc_ref 需由调用方持有防 GC。
    """
    h_instance = kernel32.GetModuleHandleW(None)
    proc_ref = None
    if window_proc is None:
        proc_value = cast(user32.DefWindowProcW, c_void_p).value
    else:
        proc_ref = WNDPROC(window_proc)
        proc_value = cast(proc_ref, c_void_p).value

    wc = WNDCLASSEXW()
    wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
    wc.style = 0
    wc.lpfnWndProc = proc_value
    wc.cbClsExtra = 0
    wc.cbWndExtra = 0
    wc.hInstance = h_instance
    wc.hIcon = None
    wc.hCursor = None
    wc.hbrBackground = None
    wc.lpszMenuName = None
    wc.lpszClassName = class_name
    wc.hIconSm = None

    if not user32.RegisterClassExW(ctypes.byref(wc)):
        logger.error(
            "RegisterClassExW failed for message window class %s (err=%s)",
            class_name,
            kernel32.GetLastError(),
        )
        return None, None

    hwnd = user32.CreateWindowExW(
        0, class_name, window_name, 0, 0, 0, 0, 0, None, None, ctypes.c_void_p(h_instance), None
    )
    if not hwnd:
        logger.error("CreateWindowExW failed for message window (err=%s)", kernel32.GetLastError())
        user32.UnregisterClassW(class_name, h_instance)
        return None, None

    return hwnd, proc_ref

# 显示器枚举回调类型
MONITORENUMPROC = CFUNCTYPE(
    wintypes.BOOL, c_void_p, c_void_p, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM
)


def _monitor_opaque_id(hmon: Any) -> int:
    """HMONITOR → 不透明显示器 ID（int / c_void_p 兼容）。

    Windows 实现以 HMONITOR 整数值作为 ID（进程内稳定）；这是实现细节，
    调用方不得依赖具体数值。
    """
    if hmon is None:
        return 0
    value = getattr(hmon, "value", hmon)
    return int(value) if value is not None else 0


# ==================== 任务栏身份（AppUserModelID）====================

#: AppUserModelID 长度上限（shell 文档约定，超出部分截断）
APP_USER_MODEL_ID_MAX_LENGTH = 128

try:
    shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [wintypes.LPCWSTR]
    shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
    shell32.GetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.POINTER(c_void_p)]
    shell32.GetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
    ole32.CoTaskMemFree.argtypes = [c_void_p]
    ole32.CoTaskMemFree.restype = None
    _HAS_APP_USER_MODEL_ID = True
except AttributeError:  # pragma: no cover - 旧系统无此 API
    _HAS_APP_USER_MODEL_ID = False


def app_entry_path() -> str:
    """应用入口绝对路径（frozen exe → 主脚本 → 解释器兜底）。"""
    if getattr(sys, "frozen", False):
        return os.path.abspath(sys.executable)
    argv0 = sys.argv[0] if sys.argv else ""
    if argv0 and os.path.isfile(argv0):
        return os.path.abspath(argv0)
    return os.path.abspath(sys.executable)


def default_app_user_model_id(entry_path: Optional[str] = None) -> str:
    """按入口路径派生默认 AppUserModelID（同路径稳定、不同路径互不相同）。

    取路径哈希保证唯一性，取文件名词干保证可读性；长度不超过 128 字符。
    """
    path = app_entry_path() if entry_path is None else entry_path
    digest = hashlib.sha1(path.encode("utf-8")).hexdigest()[:16]
    stem = "".join(ch for ch in os.path.splitext(os.path.basename(path))[0] if ch.isalnum())
    app_id = "tiny_gui.%s.%s" % (stem[:24] or "App", digest)
    return app_id[:APP_USER_MODEL_ID_MAX_LENGTH]


def get_app_user_model_id() -> Optional[str]:
    """读取进程已显式设置的 AppUserModelID；未设置或 API 不可用时返回 None。"""
    if not _HAS_APP_USER_MODEL_ID:
        return None
    try:
        ptr = c_void_p()
        hr = shell32.GetCurrentProcessExplicitAppUserModelID(byref(ptr))
        if hr != S_OK or not ptr.value:
            return None
        try:
            return str(ctypes.wstring_at(ptr.value))
        finally:
            ole32.CoTaskMemFree(ptr)
    except Exception:  # pragma: no cover - 仅防御
        logger.debug("读取 AppUserModelID 失败", exc_info=True)
        return None


def set_app_user_model_id(app_id: str) -> bool:
    """显式设置进程 AppUserModelID（须在窗口首次显示前调用）。

    Returns:
        是否设置成功（API 不可用 / 空值 / HRESULT 失败返回 False）
    """
    if not app_id or not _HAS_APP_USER_MODEL_ID:
        return False
    try:
        value = app_id[:APP_USER_MODEL_ID_MAX_LENGTH]
        hr = shell32.SetCurrentProcessExplicitAppUserModelID(c_wchar_p(value))
    except Exception:  # pragma: no cover - 仅防御
        logger.debug("设置 AppUserModelID 失败", exc_info=True)
        return False
    if hr != S_OK:
        logger.warning("SetCurrentProcessExplicitAppUserModelID 失败: 0x%08X", hr & 0xFFFFFFFF)
        return False
    return True


def ensure_app_user_model_id() -> Optional[str]:
    """确保进程有显式 AppUserModelID；应用自行设置的值不覆盖。

    未显式设置时 Windows 以进程主模块（``python.exe`` / ``pythonw.exe``）的
    身份给任务栏按钮取图标，窗口图标（``WM_SETICON``）不生效——表现为任务栏
    显示解释器图标而不是程序图标。首次创建窗口前补一个按入口路径派生的 ID。
    """
    existing = get_app_user_model_id()
    if existing:
        return existing
    app_id = default_app_user_model_id()
    return app_id if set_app_user_model_id(app_id) else None


class WindowsWindowManager:
    """Windows 窗口管理器（内部助手）

    重构后不再继承抽象基类，也不再持有每窗口状态。本类作为 WindowsWindow
    的内部助手，仅保留以下共享/进程级职责：
    1. 窗口类注册（register_window_class）
    2. WndProc 路由（hwnd → WindowsWindow，通过 _windows 路由表 +
       _create_window_proc 创建的路由 WndProc）
    3. 共享 COM 资源（ITaskbarList3 缓存，_get_taskbar_list / _release_com）
    4. 进程级方法（显示器枚举/查询 get_monitors/get_monitor_info/
       _build_monitor_info/_get_monitor_refresh_rate，全局光标查询
       get_cursor_position/is_mouse_button_pressed）

    所有每窗口方法（含 create_window / DPI / IME / 任务栏 / 状态等）
    已迁移至 WindowsWindow，直接调用 Win32 API。
    """

    def __init__(self):
        # 设置 DPI 感知（必须在创建窗口之前调用）
        self._setup_dpi_awareness()

        # 初始化 COM（任务栏进度与跳转列表需要 COM 支持）。
        # 唯一入口在 threading_support：按线程引用计数，cleanup 必须同线程释放。
        self._com_thread_id = current_thread_id()
        self._com_initialized = acquire_com_apartment()

        self._taskbar_list = None  # 缓存 ITaskbarList3 COM 实例指针
        # 进程退出兜底清理（shutdown_system 亦会显式调用 cleanup）
        atexit.register(self.cleanup)

        self._window_procs = {}  # 存储每个窗口类的 WNDPROC 引用，防止 GC
        self._class_names = set()  # 已注册的窗口类名
        self._windows = {}  # {hwnd: WindowsWindow} WndProc 路由表
        self._dpi_scale = 1.0  # DPI 缩放兜底缓存（各窗口实时查询结果写入；查询失败时使用最近一次值）

        # ✅ 注意：不再在 __init__ 中设置全局定时器调度器
        # 每个窗口应该在 Window.run() 中设置自己的定时器管理器

    def _setup_dpi_awareness(self):
        """
        设置 DPI 感知模式
        优先使用 Per-Monitor DPI Aware（Windows 8.1+）
        如果不支持则降级为 System DPI Aware
        """
        try:
            # 尝试设置为 Per-Monitor DPI Aware v2 (Windows 10 1703+)
            # SetProcessDpiAwarenessContext 是 Windows 10 1703+ 的 API
            DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
            user32.SetProcessDpiAwarenessContext.restype = ctypes.c_bool
            user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_int]

            if user32.SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2):
                logger.debug("DPI set to Per-Monitor DPI Aware v2")
                return
        except Exception:
            logger.debug("Per-Monitor DPI Aware v2 failed, trying fallback", exc_info=True)

        if shcore is not None:
            try:
                shcore.SetProcessDpiAwareness.restype = ctypes.c_long
                shcore.SetProcessDpiAwareness.argtypes = [ctypes.c_int]

                result = shcore.SetProcessDpiAwareness(PROCESS_PER_MONITOR_DPI_AWARE)
                if result == 0:
                    logger.debug("DPI set to Per-Monitor DPI Aware")
                    return
            except Exception:
                logger.debug("Per-Monitor DPI Aware failed, trying fallback", exc_info=True)

        try:
            user32.SetProcessDPIAware.restype = ctypes.c_bool
            if user32.SetProcessDPIAware():
                logger.debug("DPI set to System DPI Aware")
        except Exception:
            logger.debug("System DPI Aware failed", exc_info=True)

    def register_window_class(
        self, class_name: str, window_proc: Optional[Callable[..., Any]] = None, icon_path: Optional[str] = None
    ) -> bool:
        """
        注册窗口类

        Args:
            class_name: 窗口类名
            window_proc: 窗口过程函数（可选）
            icon_path: 图标文件路径（可选），支持 .ico 文件
                      如果为 None，使用默认应用程序图标
        """
        wc = WNDCLASS()
        # CS_DBLCLKS：系统才会生成 WM_LBUTTONDBLCLK / WM_NCLBUTTONDBLCLK
        # （无边框窗口的标题栏双击最大化依赖后者）
        wc.style = CS_HREDRAW | CS_VREDRAW | CS_DBLCLKS

        # 如果没有提供窗口过程，使用带事件处理的默认过程
        if window_proc is None:
            wnd_proc_func = self._create_window_proc()
        else:
            wnd_proc_func = WNDPROC(window_proc)

        wc.lpfnWndProc = cast(wnd_proc_func, c_void_p).value
        wc.cbClsExtra = 0
        wc.cbWndExtra = 0
        wc.hInstance = kernel32.GetModuleHandleW(None)

        # 加载图标
        if icon_path:
            # 加载自定义图标
            h_icon = user32.LoadImageW(
                None,  # hinst - NULL 表示从文件加载
                icon_path,  # lpszName - 文件路径
                1,  # uType - IMAGE_ICON
                0,
                0,  # cx, cy - 0 表示使用实际大小
                0x0010 | 0x0000,  # fuLoad - LR_LOADFROMFILE
            )
            if not h_icon:
                logger.debug("[WINDOW ICON] Failed to load icon from '%s', using default", icon_path)
                h_icon = user32.LoadIconW(None, 0)  # 使用默认图标
            else:
                logger.debug("Loaded custom icon from %s", icon_path)
        else:
            # 使用默认应用程序图标
            h_icon = user32.LoadIconW(None, 0)

        wc.hIcon = h_icon
        wc.hCursor = user32.LoadCursorW(None, IDC_ARROW)
        # NULL_BRUSH - 让Windows不自动填充背景，由我们的WM_PAINT完全控制
        wc.hbrBackground = gdi32.GetStockObject(5)
        wc.lpszMenuName = None
        wc.lpszClassName = class_name

        result = user32.RegisterClassW(byref(wc))

        if result:
            self._class_names.add(class_name)
            # 保存WNDPROC引用，防止被垃圾回收
            self._window_procs[class_name] = wnd_proc_func

        return bool(result != 0)

    # ==================== COM / 任务栏共享资源 ====================

    @staticmethod
    def _release_com(ptr: Any) -> None:
        """调用 COM 对象的 Release 方法（IUnknown vtable 索引 2）"""
        if not ptr:
            return
        try:
            # 读取对象第一个字段（vtable 指针），再读取 vtable 索引 2（Release）
            vt_ptr = cast(ptr, POINTER(POINTER(c_void_p)))[0]
            release_ptr = cast(vt_ptr, POINTER(c_void_p))[2]
            release_func = WINFUNCTYPE(c_ulong, c_void_p)(release_ptr)
            release_func(ptr)
        except Exception as e:
            logger.warning("COM Release failed: %s", e)

    def _get_taskbar_list(self) -> Any:
        """获取或创建 ITaskbarList3 COM 实例（带缓存）"""
        if self._taskbar_list is not None:
            return self._taskbar_list

        ptr = c_void_p()
        hr = ole32.CoCreateInstance(
            byref(CLSID_TaskbarList), None, CLSCTX_INPROC_SERVER, byref(IID_ITaskbarList3), byref(ptr)
        )
        if hr != S_OK or not ptr:
            logger.error("CoCreateInstance(ITaskbarList3) failed: 0x%08X", hr & 0xFFFFFFFF)
            return None

        # 调用 HrInit 初始化（ITaskbarList vtable 索引 3）
        interface = cast(ptr, POINTER(ITaskbarList3)).contents
        vt = interface.lpVtbl.contents
        hr_init = WINFUNCTYPE(c_long, c_void_p)(vt.HrInit)
        hr = hr_init(ptr)
        if hr != S_OK:
            logger.error("ITaskbarList3::HrInit failed: 0x%08X", hr & 0xFFFFFFFF)
            self._release_com(ptr)
            return None

        self._taskbar_list = ptr
        return ptr

    def cleanup(self):
        """进程退出清理（幂等）：注销窗口类 + Release 任务栏 COM + 归还 COM 套间

        由 ``shutdown_system()`` 与 ``atexit`` 兜底调用；重复调用安全。
        窗口类必须在所有 HWND 销毁后注销，否则下一次 App 会复用已释放的
        WndProc 回调（Python 回调对象被 GC → 原生调用访问冲突）。
        COM 对象与 CoUninitialize 只在初始化套间的线程执行；错误线程调用
        只记录 warning 并跳过（跨线程直接调用 COM vtable / CoUninitialize
        都是未定义行为）。
        """
        same_thread = current_thread_id() == getattr(self, "_com_thread_id", None)
        if self._taskbar_list is not None:
            if same_thread:
                self._release_com(self._taskbar_list)
            else:
                logger.warning(
                    "WindowsWindowManager.cleanup on non-COM thread %s; skipping taskbar COM release",
                    current_thread_id(),
                )
            self._taskbar_list = None
        if self._com_initialized:
            if same_thread:
                release_com_apartment()
            else:
                logger.warning(
                    "WindowsWindowManager.cleanup on non-COM thread %s; skipping CoUninitialize",
                    current_thread_id(),
                )
            self._com_initialized = False

        # 注销窗口类：仅在没有存活窗口时执行；失败时保留类名与 WNDPROC 引用，
        # 保证回调对象不会被 GC（宁可泄漏一次直到进程退出，也不能悬空）。
        windows = getattr(self, "_windows", None)
        if windows:
            logger.warning(
                "WindowsWindowManager.cleanup with %d live window(s); window classes kept alive",
                len(windows),
            )
            return
        class_names = getattr(self, "_class_names", None)
        window_procs = getattr(self, "_window_procs", None)
        if not class_names or window_procs is None:
            return
        hinstance = kernel32.GetModuleHandleW(None)
        for class_name in list(class_names):
            if user32.UnregisterClassW(class_name, hinstance):
                class_names.discard(class_name)
                window_procs.pop(class_name, None)
            else:
                logger.warning("UnregisterClassW failed for %s; keeping WNDPROC alive", class_name)

    # ==================== WndProc 路由 ====================

    def _register_window(self, hwnd, window):
        """注册窗口到 WndProc 路由表

        Args:
            hwnd: 窗口句柄
            window: WindowsWindow 实例
        """
        self._windows[hwnd] = window

    def _unregister_window(self, hwnd):
        """从 WndProc 路由表移除窗口

        Args:
            hwnd: 窗口句柄
        """
        self._windows.pop(hwnd, None)

    def _create_window_proc(self):
        """创建窗口过程函数（路由版）

        创建一个通用的 WndProc，通过 self._windows 路由表将消息分发到
        对应的 WindowsWindow._dispatch_message。未注册的窗口交给
        DefWindowProc 处理。

        Returns:
            WNDPROC 实例（调用方需保持引用以防 GC）
        """
        @WNDPROC
        def window_proc(hwnd, msg, wparam, lparam):
            window = self._windows.get(hwnd)
            if window is not None:
                return window._dispatch_message(msg, wparam, lparam)
            # 未注册的窗口（如 CreateWindowExW 期间的 WM_CREATE 等）交给默认处理。
            # ✅ 显式包装参数为指针/无符号类型，避免 lparam 为指针尺寸值时
            # 触发 OverflowError（DefWindowProcW 未设置 argtypes）。
            return user32.DefWindowProcW(
                ctypes.c_void_p(hwnd), ctypes.c_uint(msg), ctypes.c_void_p(wparam), ctypes.c_void_p(lparam)
            )

        return window_proc

    # ==================== 显示器管理（进程级）====================

    def get_monitors(self) -> List[MonitorInfo]:
        """枚举所有显示器

        通过 EnumDisplayMonitors + GetMonitorInfoW 获取所有显示器的信息，
        并补充 Per-Monitor DPI 与刷新率。

        Returns:
            显示器信息列表（主显示器可能不在首位）
        """
        monitors: List[MonitorInfo] = []

        def _enum_proc(hmon, hdc, lprect, lparam):
            info = self._build_monitor_info(hmon)
            if info is not None:
                monitors.append(info)
            return 1  # 继续枚举

        # ✅ 关键：将 CFUNCTYPE 实例赋值给局部变量 cb，防止枚举过程中被 GC
        cb = MONITORENUMPROC(_enum_proc)
        user32.EnumDisplayMonitors(None, None, cb, 0)
        return monitors

    def get_monitor_info(self, monitor_id: int) -> Optional[MonitorInfo]:
        """获取指定显示器信息（monitor_id 为 MonitorInfo.id）"""
        if not monitor_id:
            return None
        return self._build_monitor_info(monitor_id)

    def _build_monitor_info(self, hmon) -> Optional[MonitorInfo]:
        """从 HMONITOR 构造 MonitorInfo（含 DPI / 主屏标志 / 设备名 / 刷新率）"""
        if not hmon:
            return None

        mi = MONITORINFOEXW()
        mi.cbSize = sizeof(MONITORINFOEXW)
        if not user32.GetMonitorInfoW(hmon, byref(mi)):
            return None

        # MONITORINFOF_PRIMARY = 1
        is_primary = (mi.dwFlags & 1) != 0
        # RECT 是 (left, top, right, bottom)；Rect 是 (x, y, width, height)
        monitor_rect = Rect(
            mi.rcMonitor.left,
            mi.rcMonitor.top,
            mi.rcMonitor.right - mi.rcMonitor.left,
            mi.rcMonitor.bottom - mi.rcMonitor.top,
        )
        work_rect = Rect(
            mi.rcWork.left,
            mi.rcWork.top,
            mi.rcWork.right - mi.rcWork.left,
            mi.rcWork.bottom - mi.rcWork.top,
        )

        # DPI（shcore 可用则查 Per-Monitor DPI）
        dpi_scale = 1.0
        if shcore is not None:
            dpi_x = c_uint(0)
            dpi_y = c_uint(0)
            # MDT_EFFECTIVE_DPI = 0
            try:
                if shcore.GetDpiForMonitor(hmon, 0, byref(dpi_x), byref(dpi_y)) == 0:
                    dpi_scale = dpi_x.value / 96.0
            except Exception:
                logger.debug("GetDpiForMonitor failed", exc_info=True)

        # 刷新率
        refresh_rate = self._get_monitor_refresh_rate(mi.szDevice)

        return MonitorInfo(
            handle=hmon,
            id=_monitor_opaque_id(hmon),
            name=mi.szDevice,
            is_primary=is_primary,
            work_rect=work_rect,
            monitor_rect=monitor_rect,
            dpi_scale=dpi_scale,
            refresh_rate=refresh_rate,
        )

    def _get_monitor_refresh_rate(self, device_name: str) -> int:
        """通过 EnumDisplaySettingsW 获取指定设备刷新率

        Args:
            device_name: 设备名（如 \\\\.\\DISPLAY1），空字符串表示主显示器

        Returns:
            刷新率（Hz），失败返回 60
        """
        try:

            class DEVMODE(Structure):
                _fields_ = [
                    ("dmDeviceName", c_wchar * 32),
                    ("dmSpecVersion", wintypes.WORD),
                    ("dmDriverVersion", wintypes.WORD),
                    ("dmSize", wintypes.WORD),
                    ("dmDriverExtra", wintypes.WORD),
                    ("dmFields", wintypes.DWORD),
                    ("dmPosition", c_long * 2),
                    ("dmDisplayOrientation", wintypes.DWORD),
                    ("dmDisplayFixedOutput", wintypes.DWORD),
                    ("dmColor", c_short),
                    ("dmDuplex", c_short),
                    ("dmYResolution", c_short),
                    ("dmTTOption", c_short),
                    ("dmCollate", c_short),
                    ("dmFormName", c_wchar * 32),
                    ("dmLogPixels", wintypes.WORD),
                    ("dmBitsPerPel", wintypes.DWORD),
                    ("dmPelsWidth", wintypes.DWORD),
                    ("dmPelsHeight", wintypes.DWORD),
                    ("dmDisplayFlags", wintypes.DWORD),
                    ("dmDisplayFrequency", wintypes.DWORD),
                ]

            dev_mode = DEVMODE()
            dev_mode.dmSize = sizeof(DEVMODE)

            # ENUM_CURRENT_SETTINGS = -1
            result = windll.user32.EnumDisplaySettingsW(
                device_name if device_name else None, -1, byref(dev_mode)
            )
            if result and dev_mode.dmDisplayFrequency > 0:
                return int(dev_mode.dmDisplayFrequency)
        except Exception as e:
            logger.warning("Failed to get monitor refresh rate: %s", e)
        return 60

    # ==================== 全局光标查询（进程级）====================

    def get_cursor_position(self) -> tuple:
        """
        获取鼠标光标的全局屏幕坐标

        Returns:
            (x, y) 元组，表示光标在屏幕上的坐标
        """
        pt = wintypes.POINT()
        user32.GetCursorPos(byref(pt))
        return (pt.x, pt.y)

    def is_mouse_button_pressed(self, button: str = "left") -> bool:
        """
        检查鼠标按键是否处于按下状态（全局检测，不限于本窗口）

        Args:
            button: 按键名称，支持 'left', 'right', 'middle'

        Returns:
            True 表示按键当前按下中
        """
        vk_map = {"left": 0x01, "right": 0x02, "middle": 0x04}
        vk_code = vk_map.get(button, 0x01)
        return bool((user32.GetAsyncKeyState(vk_code) & 0x8000) != 0)
