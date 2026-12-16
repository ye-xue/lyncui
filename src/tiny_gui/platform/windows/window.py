"""
Windows 平台窗口实现

WindowsWindow 是 IWindow 的 Windows 平台实现，直接通过 Win32 API 调用
操作窗口。持有窗口句柄 hwnd 和所有每窗口状态（标量属性）。
WindowsWindowManager 作为内部助手，仅提供窗口类注册、WndProc 路由、
共享 COM 资源和进程级方法（显示器/光标）。
"""

import ctypes
import os
from ctypes import (
    POINTER,
    WINFUNCTYPE,
    Structure,
    byref,
    c_long,
    c_uint,
    c_ulonglong,
    c_void_p,
    cast,
    sizeof,
    windll,
    wintypes,
)
from typing import Any, Callable, Dict, List, Literal, Optional, Tuple, Union

from ...core import Rect
from ...core.events import (
    DpiChangedEvent,
    DpiChangedInputEvent,
    DragEvent,
    DragInputEvent,
    DropFilesEvent,
    DropFilesInputEvent,
    Event,
    EventType,
    ImePurpose,
    KeyEvent,
    KeyInputEvent,
    MonitorChangedEvent,
    MonitorChangedInputEvent,
    MouseEvent,
    MouseInputEvent,
    WindowEvent,
    WindowInputEvent,
)
from ...core.frame_clock import FrameClock
from ...core.logger import logger
from ..window import (
    CursorType,
    IRootHost,
    IWindow,
    MonitorInfo,
    TaskbarProgressState,
    WindowSpec,
    WindowState,
)
from .coordinates import (
    decode_point,
    decode_size,
    is_negative_one_point,
    physical_to_logical,
    unsigned_high_word,
    unsigned_low_word,
    wheel_delta,
)
from .drop_target import DropRejectTarget, FileDropTarget
from .frame_pacer import vsync_available, wait_vsync
from .threading_support import assert_ui_thread, current_thread_id
from .window_manager import (
    CW_USEDEFAULT,
    FLASHW_ALL,
    FLASHW_STOP,
    FLASHW_TIMER,
    FLASHWINFO,
    GWL_EXSTYLE,
    GWL_STYLE,
    HTBOTTOM,
    HTBOTTOMLEFT,
    HTBOTTOMRIGHT,
    HTCAPTION,
    HTCLIENT,
    HTLEFT,
    HTRIGHT,
    HTTOP,
    HTTOPLEFT,
    HTTOPRIGHT,
    HWND_NOTOPMOST,
    HWND_TOPMOST,
    LWA_ALPHA,
    MONITOR_DEFAULTTONEAREST,
    MONITOR_DEFAULTTONULL,
    MONITORINFOEXW,
    S_OK,
    SM_CXPADDEDBORDER,
    SM_CXSIZEFRAME,
    SW_MAXIMIZE,
    SW_MINIMIZE,
    SW_RESTORE,
    SW_SHOW,
    SWP_NOACTIVATE,
    SWP_NOZORDER,
    TBPF_ERROR,
    TBPF_INDETERMINATE,
    TBPF_NOPROGRESS,
    TBPF_NORMAL,
    TBPF_PAUSED,
    TME_LEAVE,
    TRACKMOUSEEVENT,
    WINDOWPLACEMENT,
    WM_ACTIVATE,
    WM_ACTIVATEAPP,
    WM_DESTROY,
    WM_DPICHANGED,
    WM_DROPFILES,
    WM_GETMINMAXINFO,
    WM_NCCALCSIZE,
    WM_NCHITTEST,
    WM_NCLBUTTONDOWN,
    WM_SETTINGCHANGE,
    WM_SIZE,
    WNDCLASSEXW,
    WS_CAPTION,
    WS_EX_APPWINDOW,
    WS_EX_LAYERED,
    WS_MAXIMIZE,
    WS_MAXIMIZEBOX,
    WS_MINIMIZE,
    WS_MINIMIZEBOX,
    WS_OVERLAPPEDWINDOW,
    WS_SYSMENU,
    WS_THICKFRAME,
    ITaskbarList3,
    WindowsWindowManager,
    _GetWindowLong,
    _SetWindowLong,
    ensure_app_user_model_id,
    gdi32,
    kernel32,
    shell32,
    user32,
)

# ==================== 窗口消息结构体 ====================


class MINMAXINFO(Structure):
    """WM_GETMINMAXINFO 的尺寸约束结构"""

    _fields_ = [
        ("ptReserved", wintypes.POINT),
        ("ptMaxSize", wintypes.POINT),
        ("ptMaxPosition", wintypes.POINT),
        ("ptMinTrackSize", wintypes.POINT),
        ("ptMaxTrackSize", wintypes.POINT),
    ]


class WINDOWPOS(Structure):
    """WM_NCCALCSIZE 的 lppos（窗口新位置与尺寸，非客户区计算用）"""

    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("hwndInsertAfter", wintypes.HWND),
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("cx", ctypes.c_int),
        ("cy", ctypes.c_int),
        ("flags", wintypes.UINT),
    ]


class NCCALCSIZE_PARAMS(Structure):
    """WM_NCCALCSIZE（wParam=TRUE）的客户区矩形提案"""

    _fields_ = [("rgrc", wintypes.RECT * 3), ("lppos", POINTER(WINDOWPOS))]


class COMPOSITIONFORM(Structure):
    """IME 组合窗口位置（ImmSetCompositionWindow）"""

    _fields_ = [("dwStyle", c_uint), ("ptCurrentPos", wintypes.POINT), ("rcArea", wintypes.RECT)]


class CANDIDATEFORM(Structure):
    """IME 候选窗口位置（ImmSetCandidateWindow）"""

    _fields_ = [
        ("dwIndex", c_uint),
        ("dwStyle", c_uint),
        ("ptCurrentPos", wintypes.POINT),
        ("rcArea", wintypes.RECT),
    ]


# ==================== 进程级 WindowsWindowManager 单例 ====================

_window_manager_instance = None


def frame_clock_enabled() -> bool:
    """``TINY_GUI_FRAME_CLOCK`` 解析：auto/vsync 用合成时钟，timer 强制回退 SetTimer。"""
    from .. import hints

    mode = hints.get_choice(hints.FRAME_CLOCK, ("auto", "vsync", "timer"), "auto")
    return mode != "timer" and vsync_available()


def _get_window_manager() -> WindowsWindowManager:
    """获取进程级 WindowsWindowManager 单例"""
    global _window_manager_instance
    if _window_manager_instance is None:
        _window_manager_instance = WindowsWindowManager()
    return _window_manager_instance


def shutdown_window_manager():
    """进程退出时清理 WindowsWindowManager 单例（COM Release / CoUninitialize）

    由 ``platform.shutdown_system()`` 调用；重复调用安全。
    同时释放进程级共享的 DirectComposition 设备链（若存在）。
    """
    global _window_manager_instance
    if _window_manager_instance is not None:
        manager = _window_manager_instance
        manager.cleanup()
        # 仅在窗口类已全部注销、没有存活 HWND 时丢弃单例；
        # 否则保留实例与 WNDPROC 引用，避免原生回调悬空。
        live_windows = getattr(manager, "_windows", None)
        live_classes = getattr(manager, "_class_names", None)
        if not live_windows and not live_classes:
            _window_manager_instance = None
        else:
            logger.warning("Keeping WindowsWindowManager alive: live windows or window classes remain")

    # 进程级共享 DComp 设备链（懒加载；未使用 DComp 后端时为零开销）
    try:
        from .dcomp_renderer import shutdown_dcomp_shared

        shutdown_dcomp_shared()
    except Exception:
        pass


def _initial_window_styles(title_bar: bool, frame: bool) -> Tuple[int, int]:
    """创建期窗口样式：caption 位始终保留，仅粗边框与 APPWINDOW 按规格增删。"""
    style = WS_OVERLAPPEDWINDOW
    if not frame:
        style &= ~WS_THICKFRAME
    ex_style = 0
    if not title_bar:
        ex_style |= WS_EX_APPWINDOW
    return style, ex_style


def _adjust_window_rect_for_client(
    client_width: int,
    client_height: int,
    *,
    style: int,
    ex_style: int,
    dpi: int,
) -> Tuple[int, int]:
    """按窗口装饰把客户区物理尺寸扩展为窗口外框物理尺寸。

    优先 ``AdjustWindowRectExForDpi``（Win10 1607+，按系统 DPI 计算非客户区），
    旧系统退回 ``AdjustWindowRectEx``；测试桩缺少接口时保持客户区尺寸不变。
    """
    rect = wintypes.RECT(0, 0, client_width, client_height)
    adjust_for_dpi = getattr(user32, "AdjustWindowRectExForDpi", None)
    try:
        if adjust_for_dpi is not None:
            if adjust_for_dpi(byref(rect), style, False, ex_style, dpi):
                return (rect.right - rect.left, rect.bottom - rect.top)
            return (client_width, client_height)
        adjust = getattr(user32, "AdjustWindowRectEx", None)
        if adjust is not None and adjust(byref(rect), style, False, ex_style):
            return (rect.right - rect.left, rect.bottom - rect.top)
    except Exception:
        logger.debug("AdjustWindowRect failed; using client size as window size", exc_info=True)
    return (client_width, client_height)


class WindowsWindow(IWindow):
    """Windows 平台窗口实现

    持有窗口句柄 hwnd 和所有每窗口状态（标量属性），直接通过 Win32 API
    操作窗口。WindowsWindowManager 仅作为内部助手，提供窗口类注册、
    WndProc 路由、共享 COM 资源和进程级方法。
    """

    def __init__(
        self,
        title: str = "",
        width: int = 0,
        height: int = 0,
        x: Optional[int] = 100,
        y: Optional[int] = 100,
        icon_path: Optional[str] = None,
        *,
        spec: Optional[WindowSpec] = None,
    ):
        initial_scale_factor = 1.0
        if spec is not None:
            title = spec.title
            width = spec.width
            height = spec.height
            icon_path = spec.icon_path
            initial_title_bar = bool(spec.title_bar)
            initial_frame = bool(spec.frame)
            initial_corner_radius = max(0.0, float(spec.corner_radius))
            try:
                initial_scale_factor = float(spec.scale_factor)
            except (TypeError, ValueError):
                initial_scale_factor = 1.0
            if initial_scale_factor <= 0:
                initial_scale_factor = 1.0
        else:
            initial_title_bar = True
            initial_frame = True
            initial_corner_radius = 0.0

        # 获取进程级 WindowManager（窗口类注册 / WndProc 路由 / 共享 COM）
        self._wm = _get_window_manager()
        # UI 线程亲和性（debug 构建下关键窗口方法会校验）
        self._ui_thread_id = current_thread_id()
        self._destroyed = False

        class_name = "PythonGUIWindow"

        # 注册窗口类（如果尚未注册）
        if class_name not in self._wm._class_names:
            self._wm.register_window_class(class_name, icon_path=icon_path)
        elif icon_path:
            # 如果已经注册但提供了新图标，重新注册
            logger.debug("Window class already registered, icon will be set after creation")

        # ✅ 计算 DPI（hwnd 尚未创建，使用系统 DPI 路径）
        hdc = user32.GetDC(None)
        dpi = gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX
        user32.ReleaseDC(None, hdc)
        dpi_scale = dpi / 96.0
        self._wm._dpi_scale = dpi_scale

        # === 初始化每窗口状态（标量属性）===
        self._root_component: Optional[IRootHost] = None
        self._fullscreen_state: Optional[Dict[str, Any]] = None  # {"style": int, "ex_style": int, "rect": RECT} 全屏前状态
        self._size_constraints: Optional[Dict[str, int]] = None  # {"min_width", "min_height", "max_width", "max_height"}
        self._cursor_override: Optional[CursorType] = None
        self._ime_cursor_cache: Optional[Tuple[int, int, int, int]] = None  # (x, y, w, h)（物理像素）
        self._ime_caret_created = False
        self._ime_allowed = True
        self._ime_purpose = ImePurpose.NORMAL
        # 本窗口持有的原生资源（替换/销毁时释放，避免句柄泄漏）
        self._owned_icon: Optional[int] = None  # HICON（仅限本窗口创建/加载的图标）
        # 帧调度守卫：已有动画帧定时器在途时重复 schedule_repaint 为 no-op
        self._frame_timer_active = False
        # VSync 帧节拍器（惰性创建）：DWM 合成时钟对齐；不可用时回退 SetTimer
        self._frame_clock: Optional[FrameClock] = None
        self._frame_clock_enabled = frame_clock_enabled()
        self._scale_factor = initial_scale_factor
        self._title_bar_visible: Optional[bool] = initial_title_bar
        # 无 caption 时由平台接管客户区铺满 / 缩放热区 / 最大化贴工作区 / 圆角
        self._frameless = not initial_title_bar
        # 系统粗边框（WS_THICKFRAME）：缩放 / 投影 / Aero Snap，与 caption 正交
        self._frame_visible = initial_frame
        # 是否由本窗口补的 WS_EX_APPWINDOW（恢复标题栏时只撤销自己补的那一个）
        self._appwindow_added = False
        self._corner_radius = initial_corner_radius
        self._file_drop_enabled = False
        # 禁用拖放时的 OLE 拒绝目标：让外部拖拽悬停显示“禁止”光标
        self._drop_reject_target: Optional[DropRejectTarget] = None
        # 启用拖放时的 OLE 接受目标：产出悬停 / 离开 / 落下事件
        self._drop_accept_target: Optional[FileDropTarget] = None
        self._current_dpi = dpi  # 当前 DPI（用于检测变化）
        # WM_DPICHANGED 应用建议矩形期间抑制自触发的 WM_SIZE → WINDOW_RESIZE：
        # 新客户区尺寸由随后的 DPI_CHANGED 事件一次性携带。
        self._in_dpi_change = False
        self._last_monitor: Optional[int] = None  # HMONITOR 上次所在显示器
        self._tracking_mouse_leave = False  # WM_MOUSELEAVE 追踪是否已武装（TME_LEAVE 一次性）

        # 【关键】不使用 WS_VISIBLE，避免窗口创建后立即接收事件
        style, ex_style = _initial_window_styles(initial_title_bar, initial_frame)
        if ex_style & WS_EX_APPWINDOW:
            self._appwindow_added = True

        # 逻辑客户区尺寸 → 物理外框尺寸：总缩放（系统 DPI × 自定义缩放）
        # 换算客户区，再按初始装饰扩展非客户区（非客户区只随系统 DPI 缩放）
        total_scale = dpi_scale * self._scale_factor
        physical_client_width = max(1, int(round(width * total_scale)))
        physical_client_height = max(1, int(round(height * total_scale)))
        if initial_title_bar:
            chrome_width, chrome_height = _adjust_window_rect_for_client(
                0, 0, style=style, ex_style=ex_style, dpi=dpi
            )
        else:
            # 无标题栏由 WM_NCCALCSIZE 让客户区铺满，非客户区为 0
            chrome_width, chrome_height = 0, 0
        physical_width = physical_client_width + chrome_width
        physical_height = physical_client_height + chrome_height
        if spec is not None:
            if spec.x is not None and spec.y is not None:
                create_x = int(round(spec.x * total_scale))
                create_y = int(round(spec.y * total_scale))
            else:
                create_x = 100
                create_y = 100
        elif x is not None and y is not None:
            create_x = int(round(x * total_scale))
            create_y = int(round(y * total_scale))
        else:
            create_x = x if x is not None else CW_USEDEFAULT
            create_y = y if y is not None else CW_USEDEFAULT

        # 任务栏身份：未显式设置时补一个按入口路径派生的 AppUserModelID，
        # 否则任务栏按钮取解释器（python.exe / pythonw.exe）的图标而不是窗口图标
        ensure_app_user_model_id()

        hwnd = user32.CreateWindowExW(
            ex_style,  # dwExStyle
            class_name,  # lpClassName
            title,  # lpWindowName
            style,  # dwStyle
            create_x,
            create_y,
            physical_width,  # nWidth (物理像素)
            physical_height,  # nHeight (物理像素)
            None,  # hWndParent
            None,  # hMenu
            kernel32.GetModuleHandleW(None),  # hInstance
            None,  # lpParam
        )

        if not hwnd:
            raise RuntimeError(f"Failed to create window: {kernel32.GetLastError()}")

        self._hwnd = hwnd

        # 保持 WndProc 引用，防止被垃圾回收（窗口类已持有实际使用的 WndProc）
        self._wndproc = self._wm._create_window_proc()

        # 注册到 WindowManager 路由表（hwnd → WindowsWindow）
        self._wm._register_window(self._hwnd, self)

        # 创建期已写入装饰样式；非标准装饰还需触发一次 WM_NCCALCSIZE / 圆角区域
        if spec is not None and (self._frameless or not self._frame_visible):
            self._apply_chrome_styles()

        # 默认禁用文件拖放：注册拒绝目标，外部拖拽悬停时显示禁止光标
        self._install_drop_reject_target()

        # 如果窗口类已存在但提供了图标，在创建后设置
        if icon_path and class_name in self._wm._class_names:
            self.set_icon(icon_path)

    @property
    def handle(self) -> Any:
        return self._hwnd

    # === 窗口生命周期 ===

    def show(self):
        """显示窗口（异步重绘，不绕过帧调度）"""
        assert_ui_thread(self, "show")
        user32.ShowWindow(self._hwnd, SW_SHOW)

    def show_after_first_paint(self):
        """先在隐藏状态绘制首帧，再显示窗口（避免空白窗口闪现）。"""
        assert_ui_thread(self, "show_after_first_paint")
        root = self._root_component
        if root is not None and self._hwnd and not self._destroyed:
            root.on_paint_requested(self._hwnd)
        self.show()

    def hide(self):
        """隐藏窗口"""
        assert_ui_thread(self, "hide")
        user32.ShowWindow(self._hwnd, 0)  # SW_HIDE

    def destroy(self):
        """销毁窗口并释放窗口级原生资源（幂等）

        重复调用不再向失效句柄发送消息；WM_DESTROY 在 ``_hwnd`` 仍有效时
        同步处理（路由注销依赖句柄），销毁完成后清空 ``_hwnd``。
        """
        assert_ui_thread(self, "destroy")
        if self._destroyed or not self._hwnd:
            return
        self._destroyed = True
        hwnd = self._hwnd
        self._release_window_resources()
        user32.DestroyWindow(hwnd)
        self._hwnd = None

    def _release_window_resources(self):
        """释放本窗口持有的原生资源：OLE 拖放目标、IME caret、自有 HICON（幂等）"""
        # OLE 拖放目标必须先于 HWND 销毁注销
        self._remove_drop_accept_target()
        self._remove_drop_reject_target()
        # IME caret：部分 IME 依赖其定位组合窗口；窗口销毁时必须释放
        if self._ime_caret_created:
            try:
                user32.DestroyCaret()
            except Exception:
                logger.debug("DestroyCaret failed", exc_info=True)
            self._ime_caret_created = False
        # 本窗口创建/加载的 HICON（外部传入的句柄不释放）
        if self._owned_icon:
            try:
                user32.DestroyIcon(self._owned_icon)
            except Exception:
                logger.debug("DestroyIcon failed", exc_info=True)
            self._owned_icon = None

    def _track_owned_icon(self, h_icon):
        """记录自有图标句柄；替换时释放上一个，避免 HICON 持续增长"""
        if self._owned_icon and self._owned_icon != h_icon:
            try:
                user32.DestroyIcon(self._owned_icon)
            except Exception:
                logger.debug("DestroyIcon failed", exc_info=True)
        self._owned_icon = h_icon or None

    def register_root_component(self, component: IRootHost):
        """
        注册窗口的根组件

        Args:
            component: 根组件（实现 IRootHost，通常是 Window 对象）
        """
        self._root_component = component

    # === 标题/位置/尺寸 ===

    def set_title(self, title: str):
        """设置窗口标题"""
        user32.SetWindowTextW(self._hwnd, title)

    def get_title(self) -> str:
        """获取窗口标题"""
        buffer = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(self._hwnd, buffer, 256)
        return buffer.value

    def _chrome_size_delta(self) -> Tuple[int, int]:
        """当前窗口装饰占用的非客户区物理尺寸 (宽, 高)。

        无标题栏窗口（``_frameless``）由 ``WM_NCCALCSIZE`` 让客户区铺满，按 0
        处理；标准窗口用实时样式与系统 DPI 计算——非客户区随系统 DPI 缩放，
        不乘自定义 ``scale_factor``。
        """
        if getattr(self, "_frameless", False):
            return (0, 0)
        adjust_for_dpi = getattr(user32, "AdjustWindowRectExForDpi", None)
        adjust_legacy = getattr(user32, "AdjustWindowRectEx", None)
        if adjust_for_dpi is None and adjust_legacy is None:
            return (0, 0)  # 无 Win32 接口（测试桩 / 非 Windows 宿主）
        try:
            style = _GetWindowLong(self._hwnd, GWL_STYLE)
            ex_style = _GetWindowLong(self._hwnd, GWL_EXSTYLE)
        except Exception:
            style, ex_style = _initial_window_styles(
                not getattr(self, "_frameless", False),
                bool(getattr(self, "_frame_visible", True)),
            )
        dpi = int(round(self.get_dpi_scale() * 96.0)) or 96
        return _adjust_window_rect_for_client(0, 0, style=style, ex_style=ex_style, dpi=dpi)

    def _client_to_window_size(self, width: int, height: int) -> Tuple[int, int]:
        """逻辑客户区尺寸 → 物理窗口外框尺寸（含当前装饰的非客户区）。"""
        total_scale = self.get_total_scale()
        physical_client_width = max(1, int(round(width * total_scale)))
        physical_client_height = max(1, int(round(height * total_scale)))
        chrome_width, chrome_height = self._chrome_size_delta()
        return (physical_client_width + chrome_width, physical_client_height + chrome_height)

    def set_position(self, x: int, y: int):
        """
        设置窗口位置

        Args:
            x: 新的 x 坐标（逻辑像素，屏幕坐标）
            y: 新的 y 坐标（逻辑像素，屏幕坐标）
        """
        assert_ui_thread(self, "set_position")
        # 逻辑像素 → 物理像素（口径与 set_size 一致：系统 DPI × 自定义缩放）
        total_scale = self.get_total_scale()
        physical_x = int(x * total_scale)
        physical_y = int(y * total_scale)
        flags = 0x0010  # SWP_NOACTIVATE - 不激活窗口
        flags |= 0x0001  # SWP_NOSIZE - 不改变大小
        flags |= 0x0004  # SWP_NOZORDER - 不改变 Z 顺序

        result = user32.SetWindowPos(self._hwnd, None, physical_x, physical_y, 0, 0, flags)

        if not result:
            logger.error("Failed to set window position to (%s, %s) (logical)", x, y)

    def set_size(self, width: int, height: int):
        """
        设置窗口客户区大小

        Args:
            width: 新的客户区宽度（逻辑像素，含系统 DPI 与自定义缩放）
            height: 新的客户区高度（逻辑像素，含系统 DPI 与自定义缩放）
        """
        assert_ui_thread(self, "set_size")
        # 逻辑客户区 → 物理外框（总缩放 + 当前装饰的非客户区）
        physical_width, physical_height = self._client_to_window_size(width, height)

        flags = 0x0010  # SWP_NOACTIVATE - 不激活窗口
        flags |= 0x0002  # SWP_NOMOVE - 不移动位置
        flags |= 0x0004  # SWP_NOZORDER - 不改变 Z 顺序

        result = user32.SetWindowPos(self._hwnd, None, 0, 0, physical_width, physical_height, flags)

        if not result:
            logger.error("Failed to set window size to %sx%s (logical)", width, height)

    def set_bounds(self, x: int, y: int, width: int, height: int):
        """
        同时设置窗口位置和大小

        Args:
            x: 窗口左上角 x 坐标（逻辑像素，屏幕坐标）
            y: 窗口左上角 y 坐标（逻辑像素，屏幕坐标）
            width: 新的客户区宽度（逻辑像素，含系统 DPI 与自定义缩放）
            height: 新的客户区高度（逻辑像素，含系统 DPI 与自定义缩放）
        """
        assert_ui_thread(self, "set_bounds")
        # 位置：逻辑屏幕坐标 × 总缩放；尺寸：逻辑客户区 → 物理外框
        total_scale = self.get_total_scale()
        physical_x = int(round(x * total_scale))
        physical_y = int(round(y * total_scale))
        physical_width, physical_height = self._client_to_window_size(width, height)

        flags = 0x0010  # SWP_NOACTIVATE - 不激活窗口
        flags |= 0x0004  # SWP_NOZORDER - 不改变 Z 顺序

        result = user32.SetWindowPos(self._hwnd, None, physical_x, physical_y, physical_width, physical_height, flags)

        if not result:
            logger.error("Failed to set window bounds to (%s, %s, %sx%s) (logical)", x, y, width, height)
        else:
            logger.debug(
                "Window bounds set to (%s, %s, %sx%s) logical / (%s, %s, %sx%s) physical",
                x,
                y,
                width,
                height,
                physical_x,
                physical_y,
                physical_width,
                physical_height,
            )

    def get_position(self) -> tuple:
        """
        获取窗口位置

        Returns:
            (x, y) 元组，窗口左上角的屏幕坐标（逻辑像素）
        """
        rect = wintypes.RECT()
        if user32.GetWindowRect(self._hwnd, byref(rect)):
            total_scale = self.get_total_scale()
            return (int(rect.left / total_scale), int(rect.top / total_scale))
        else:
            logger.error("Failed to get window position")
            return (0, 0)

    def get_size(self) -> tuple:
        """
        获取窗口客户区大小（物理像素）

        Returns:
            (width, height) 元组，表示客户区的物理宽度和高度
        """
        rect = wintypes.RECT()
        if user32.GetClientRect(self._hwnd, byref(rect)):
            width = rect.right - rect.left
            height = rect.bottom - rect.top
            return (width, height)
        else:
            logger.error("Failed to get window size")
            return (0, 0)

    def get_client_rect(self) -> Rect:
        """获取客户区矩形 - 返回逻辑像素（含系统 DPI × 自定义缩放换算）"""
        rect = wintypes.RECT()
        user32.GetClientRect(self._hwnd, byref(rect))

        # ✅ 物理像素 → 逻辑像素（口径与窗口层逻辑尺寸换算一致）
        physical_width = rect.right - rect.left
        physical_height = rect.bottom - rect.top
        total_scale = self.get_total_scale()
        logical_width = int(physical_width / total_scale)
        logical_height = int(physical_height / total_scale)

        return Rect(rect.left, rect.top, logical_width, logical_height)

    # === 绘制 ===

    def invalidate_rect(self, rect: Optional[Rect] = None):
        """使区域无效，触发重绘 - rect是逻辑像素，需转为物理像素"""
        assert_ui_thread(self, "invalidate_rect")
        if rect:
            dpi_scale = self.get_dpi_scale()
            physical_x = int(rect.x * dpi_scale)
            physical_y = int(rect.y * dpi_scale)
            physical_width = int(rect.width * dpi_scale)
            physical_height = int(rect.height * dpi_scale)

            win_rect = wintypes.RECT(physical_x, physical_y, physical_x + physical_width, physical_y + physical_height)
            user32.InvalidateRect(self._hwnd, byref(win_rect), False)
        else:
            user32.InvalidateRect(self._hwnd, None, False)

    def update(self):
        """强制立即更新窗口（同步发送 WM_PAINT 并等待完成）

        ⚠️ 内部调试/测试用途：绕过帧调度，直接同步绘制。
        常规帧请求请使用 ``schedule_repaint()``（动画）或
        ``invalidate_rect()``（事件驱动重绘）。
        """
        assert_ui_thread(self, "update")
        user32.UpdateWindow(self._hwnd)

    def schedule_repaint(self):
        """调度下一帧重绘（模拟Flutter的scheduleFrame机制）

        Flutter的scheduleFrame()核心设计：
        1. 不立即重绘，而是向系统请求下一个VSync信号
        2. VSync到来时才执行动画+渲染
        3. _hasScheduledFrame防止重复请求

        本实现的帧时钟有两条路径：

        - **首选：DWM 合成时钟**（``FrameClock`` + ``DwmFlush``，见
          ``core/frame_clock.py`` 与 ``frame_pacer.py``）。节拍线程在每个垂直同步
          通过 ``event_loop.post_event`` 把帧交付投递回 UI 线程，帧间隔与显示器
          刷新率一致（实测 60Hz 下 16.6ms，抖动 < 1ms），绘制耗时不叠加到帧周期。
        - **回退：``SetTimer`` + ``WM_TIMER``**（无 DWM / ``TINY_GUI_FRAME_CLOCK=timer``）。
          该路径受系统时钟节拍（默认 15.6ms）量化，16ms 定时器实际在
          15.6/31.2ms 跳变。

        两条路径都用 `_frame_timer_active` 防重复：已有帧在途时直接返回。
        """
        assert_ui_thread(self, "schedule_repaint")
        if self._frame_timer_active:
            return
        clock = self._ensure_frame_clock()
        if clock is not None:
            self._frame_timer_active = True
            clock.request()
            return
        ANIMATION_TIMER_ID = 1
        refresh_rate = self.get_monitor_refresh_rate()
        frame_interval_ms = max(1000 // refresh_rate, 1)
        if user32.SetTimer(self._hwnd, ANIMATION_TIMER_ID, frame_interval_ms, None):
            self._frame_timer_active = True

    def _ensure_frame_clock(self) -> Optional[FrameClock]:
        """惰性创建帧节拍器；不可用时返回 None（调用方回退 SetTimer）"""
        if not getattr(self, "_frame_clock_enabled", False):
            return None
        if not self._hwnd or self._root_component is None:
            return None
        clock = getattr(self, "_frame_clock", None)
        if clock is None:
            clock = FrameClock(
                wait_vsync,
                self._notify_frame,
                name=f"tiny-gui-frame-clock-{self._hwnd}",
            )
            self._frame_clock = clock
        return clock

    def stop_animation_timer(self):
        """停止动画帧调度（动画结束时调用，类似Flutter取消scheduleFrame）

        当没有活跃动画时，应调用此方法停止帧调度，
        避免不必要的定时器消息/节拍请求占用资源。已投递但未处理的帧交付
        由 ``_deliver_frame`` 依据 ``_frame_timer_active`` 丢弃。
        """
        assert_ui_thread(self, "stop_animation_timer")
        if not self._frame_timer_active:
            return
        ANIMATION_TIMER_ID = 1
        # 节拍器路径：取消未投递的请求
        clock = getattr(self, "_frame_clock", None)
        if clock is not None:
            clock.cancel()
        # 回退路径：无定时器时 KillTimer 返回 0，属预期
        user32.KillTimer(self._hwnd, ANIMATION_TIMER_ID)
        self._frame_timer_active = False

    # === DPI/缩放 ===

    def get_dpi_scale(self) -> float:
        """获取系统 DPI 缩放比例（不含自定义缩放因子）

        用于逻辑像素 ↔ 物理像素 之间的转换：
            physical = logical * dpi_scale * custom_scale

        Returns:
            DPI 缩放比例（1.0 = 96 DPI, 1.25 = 120 DPI, 1.5 = 144 DPI, 2.0 = 192 DPI）
        """
        try:
            # 优先尝试 GetDpiForWindow（Win10 1607+），失败则用 GetDeviceCaps
            try:
                dpi = user32.GetDpiForWindow(self._hwnd)
            except (AttributeError, OSError):
                hdc = user32.GetDC(self._hwnd)
                if hdc:
                    dpi = gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX
                    user32.ReleaseDC(self._hwnd, hdc)
                else:
                    hdc = user32.GetDC(None)
                    dpi = gdi32.GetDeviceCaps(hdc, 88)
                    user32.ReleaseDC(None, hdc)

            # 标准 DPI 是 96
            scale = float(dpi) / 96.0
            self._wm._dpi_scale = scale
            return scale
        except Exception:
            logger.warning("Failed to get DPI scale, using cached value %s", self._wm._dpi_scale, exc_info=True)
            return self._wm._dpi_scale

    def get_total_scale(self) -> float:
        """获取总缩放比例（系统 DPI * 自定义缩放）

        Returns:
            总缩放比例
        """
        return self.get_dpi_scale() * self._scale_factor

    # ---- 消息坐标解码（统一 GET_X/Y_LPARAM 有符号语义）----

    def _client_point_from_lparam(self, lparam: int) -> Tuple[int, int]:
        """lparam 客户区坐标（物理像素）→ 逻辑像素

        lparam 低/高 16 位为有符号客户区坐标：
        - 拖拽出窗口时 x/y 为负（如 -5）
        - 无符号解码会把 -5 变成 65531（历史 bug）
        """
        x, y = decode_point(lparam)
        return physical_to_logical(x, y, self.get_total_scale())

    def _screen_point_from_lparam(self, lparam: int) -> Tuple[int, int]:
        """lparam 屏幕坐标（物理像素）→ 客户区逻辑像素

        lparam 低/高 16 位为有符号屏幕坐标（多屏负坐标），
        先 ScreenToClient 转换为客户区物理像素，再换算为逻辑像素。
        """
        x, y = decode_point(lparam)
        pt = wintypes.POINT(x, y)
        user32.ScreenToClient(self._hwnd, byref(pt))
        return physical_to_logical(pt.x, pt.y, self.get_total_scale())

    def set_scale_factor(self, scale: float):
        """设置自定义缩放因子

        Args:
            scale: 缩放比例
        """
        self._scale_factor = scale

    def get_scale_factor(self) -> float:
        """获取自定义缩放因子

        Returns:
            缩放比例，默认 1.0
        """
        return self._scale_factor

    def get_monitor_refresh_rate(self) -> int:
        """获取窗口所在显示器的刷新率(Hz)

        使用 GetDeviceCaps(VREFRESH) 查询，适配不同刷新率的显示器。
        对于多显示器环境，查询窗口所在显示器的刷新率。
        返回值0或1表示默认刷新率，此时回退到60Hz。
        """
        hdc = user32.GetDC(self._hwnd)
        if hdc:
            VREFRESH = 116
            refresh_rate = gdi32.GetDeviceCaps(hdc, VREFRESH)
            user32.ReleaseDC(self._hwnd, hdc)
            if refresh_rate <= 1:
                return 60
            return int(refresh_rate)
        return 60

    # === IME ===

    def set_ime_cursor_area(self, x: float, y: float, width: float, height: float):
        """设置 IME 光标区域，参考 Qt 的实现方案

        Qt 方案:
        - Composition: CFS_FORCE_POSITION — 强制在 ptCurrentPos 显示
        - Candidate: CFS_EXCLUDE — 候选窗口避开 rcArea 区域（显示在下方）
        - 创建不可见 caret，部分中文输入法依赖 caret 位置定位窗口

        Args:
            x: 光标区域左上角 x（客户区坐标，逻辑像素）
            y: 光标区域左上角 y（客户区坐标，逻辑像素）
            width: 光标区域宽度（逻辑像素）
            height: 光标区域高度（逻辑像素）
        """
        try:
            dpi_scale = self.get_dpi_scale()
            x_physical = int(x * dpi_scale)
            y_physical = int(y * dpi_scale)
            w_physical = max(1, int(width * dpi_scale))
            h_physical = max(1, int(height * dpi_scale))

            self._ime_cursor_cache = (x_physical, y_physical, w_physical, h_physical)

            self._create_ime_caret(x_physical, y_physical, h_physical)
            self._apply_ime_position_sync()
        except Exception:
            pass

    def _create_ime_caret(self, x: int, y: int, h: int):
        """创建不可见 caret，参考 Qt 实现：部分中文输入法依赖 caret 定位窗口

        caret 由窗口持有，销毁窗口时通过 ``_release_window_resources`` 调用
        ``DestroyCaret`` 释放（系统同时回收 caret 位图），避免 GDI 资源泄漏。
        """
        try:
            if not self._ime_caret_created:
                bmp_data = ctypes.c_uint32(0)
                transparent_bmp = windll.gdi32.CreateBitmap(2, 2, 1, 1, ctypes.byref(bmp_data))
                if transparent_bmp:
                    created = windll.user32.CreateCaret(self._hwnd, transparent_bmp, 0, 0)
                    if created:
                        self._ime_caret_created = True
                    else:
                        # CreateCaret 失败：位图未被 caret 接管，必须自行删除
                        windll.gdi32.DeleteObject(transparent_bmp)
            windll.user32.SetCaretPos(x, y + h)
            windll.user32.ShowCaret(self._hwnd)
        except Exception:
            pass

    def _apply_ime_position_sync(self):
        """同步设置 IME 组合窗口和候选窗口位置，参考 Qt 方案"""
        cached = self._ime_cursor_cache
        if not cached:
            return

        x, y, w, h = cached

        himc = windll.imm32.ImmGetContext(self._hwnd)
        if not himc:
            return

        try:
            comp_form = COMPOSITIONFORM()
            comp_form.dwStyle = 0x0020  # CFS_FORCE_POSITION: 强制在指定位置显示
            comp_form.ptCurrentPos = wintypes.POINT(x, y + h)
            comp_form.rcArea = wintypes.RECT(x, y, x + w, y + h)
            windll.imm32.ImmSetCompositionWindow(himc, byref(comp_form))

            cand_form = CANDIDATEFORM()
            cand_form.dwIndex = 0
            cand_form.dwStyle = 0x0001  # CFS_EXCLUDE: 候选窗口避开 rcArea
            cand_form.ptCurrentPos = wintypes.POINT(x, y + h)
            cand_form.rcArea = wintypes.RECT(x, y, x + w, y + h)
            windll.imm32.ImmSetCandidateWindow(himc, byref(cand_form))
        finally:
            windll.imm32.ImmReleaseContext(self._hwnd, himc)

    def set_ime_allowed(self, allowed: bool):
        """启用或禁用 IME 输入，与 winit 的 set_ime_allowed 接口保持一致

        Args:
            allowed: True 启用 IME，False 禁用 IME
        """
        self._ime_allowed = allowed

        if allowed:
            windll.imm32.ImmAssociateContextEx(self._hwnd, None, 0x0010)
        else:
            windll.imm32.ImmAssociateContextEx(self._hwnd, None, 0)

    def set_ime_purpose(self, purpose: ImePurpose):
        """设置 IME 输入目的，与 winit 的 set_ime_purpose 接口保持一致

        Args:
            purpose: IME 输入目的（NORMAL / PASSWORD / TERMINAL）
        """
        self._ime_purpose = purpose

        if purpose == ImePurpose.PASSWORD:
            self.set_ime_allowed(False)
        else:
            self.set_ime_allowed(True)

    # === 窗口状态 ===

    def minimize(self):
        """最小化窗口"""
        assert_ui_thread(self, "minimize")
        user32.ShowWindow(self._hwnd, SW_MINIMIZE)

    def maximize(self):
        """最大化窗口"""
        assert_ui_thread(self, "maximize")
        user32.ShowWindow(self._hwnd, SW_MAXIMIZE)

    def restore(self):
        """恢复窗口（从最小化/最大化状态恢复）"""
        assert_ui_thread(self, "restore")
        user32.ShowWindow(self._hwnd, SW_RESTORE)

    def is_visible(self) -> bool:
        """检查窗口是否可见

        Returns:
            如果窗口可见返回 True，否则返回 False
        """
        return bool(user32.IsWindowVisible(self._hwnd) != 0)

    def is_minimized(self) -> bool:
        """检查窗口是否最小化

        Returns:
            如果窗口最小化返回 True，否则返回 False
        """
        style = _GetWindowLong(self._hwnd, GWL_STYLE)
        return bool((style & WS_MINIMIZE) != 0)

    def is_maximized(self) -> bool:
        """检查窗口是否最大化

        Returns:
            如果窗口最大化返回 True，否则返回 False
        """
        # 使用 GetWindowLong 获取窗口样式
        style = _GetWindowLong(self._hwnd, GWL_STYLE)
        return bool((style & WS_MAXIMIZE) != 0)

    def enter_fullscreen(self):
        """进入全屏模式（安全的全屏实现）"""
        assert_ui_thread(self, "enter_fullscreen")
        # 如果已经在全屏模式，不重复操作
        if self._fullscreen_state is not None:
            logger.debug("Already in fullscreen")
            return

        # 保存当前窗口状态
        style = _GetWindowLong(self._hwnd, GWL_STYLE)
        ex_style = _GetWindowLong(self._hwnd, GWL_EXSTYLE)

        rect = wintypes.RECT()
        user32.GetWindowRect(self._hwnd, byref(rect))

        # 保存状态
        self._fullscreen_state = {"style": style, "ex_style": ex_style, "rect": rect}

        logger.debug(
            "Fullscreen saved: pos=(%s,%s) size=%sx%s",
            rect.left,
            rect.top,
            rect.right - rect.left,
            rect.bottom - rect.top,
        )

        screen_width = user32.GetSystemMetrics(0)
        screen_height = user32.GetSystemMetrics(1)

        logger.debug("Fullscreen screen size: %sx%s", screen_width, screen_height)

        # 第1步：移除窗口装饰样式，只保留 WS_POPUP
        logger.debug("Fullscreen step 1: Setting WS_POPUP style")
        new_style = 0x80000000  # WS_POPUP
        _SetWindowLong(self._hwnd, GWL_STYLE, new_style)
        _SetWindowLong(self._hwnd, GWL_EXSTYLE, 0)

        # 第2步：设置窗口位置和大小为整个屏幕，并置顶
        logger.debug("Fullscreen step 2: Setting fullscreen position")
        user32.SetWindowPos(
            self._hwnd,
            HWND_TOPMOST,
            0,
            0,
            screen_width,
            screen_height,
            0x0040,  # SWP_SHOWWINDOW
        )

        # 第3步：显示窗口（异步重绘，不绕过帧调度）
        logger.debug("Fullscreen step 3: Showing and invalidating window")
        user32.ShowWindow(self._hwnd, 3)  # SW_MAXIMIZE
        # 全屏时取消圆角裁切（最大化分支会返回直角）
        self._apply_window_region()
        user32.InvalidateRect(self._hwnd, None, False)

        logger.debug("Fullscreen activated successfully")

    def exit_fullscreen(self):
        """退出全屏模式"""
        assert_ui_thread(self, "exit_fullscreen")
        # 如果不在全屏模式，不操作
        if self._fullscreen_state is None:
            logger.debug("Not in fullscreen")
            return

        logger.debug("Restoring from fullscreen...")

        try:
            # 恢复之前的状态
            state = self._fullscreen_state
            self._fullscreen_state = None

            rect = state["rect"]
            width = rect.right - rect.left
            height = rect.bottom - rect.top

            logger.debug("Exit fullscreen target: pos=(%s,%s) size=%sx%s", rect.left, rect.top, width, height)

            logger.debug("Exit fullscreen step 1: Restoring window state")
            user32.ShowWindow(self._hwnd, SW_RESTORE)
            # 不再用 time.sleep 等待恢复动画：SetWindowPos 会同步发送
            # WM_WINDOWPOSCHANGING/CHANGED，后续定位/尺寸以最新窗口状态为准；
            # 阻塞 UI 线程只会冻结消息循环（T3.4）。
            # 检查全屏前是否处于置顶状态，退出时保留
            WS_EX_TOPMOST = 0x00000008
            was_topmost = (state["ex_style"] & WS_EX_TOPMOST) != 0
            insert_after = HWND_TOPMOST if was_topmost else HWND_NOTOPMOST
            logger.debug("Exit fullscreen: was_topmost=%s", was_topmost)

            logger.debug("Exit fullscreen step 2: Setting position and size")
            result = user32.SetWindowPos(
                self._hwnd, insert_after, rect.left, rect.top, width, height, 0x0040 | 0x0020
            )

            if result == 0:
                error_code = windll.kernel32.GetLastError()
                logger.error("Exit fullscreen SetWindowPos failed: %s", error_code)
            else:
                logger.debug("Exit fullscreen SetWindowPos succeeded")

            # 第3步：现在恢复窗口样式
            logger.debug("Exit fullscreen step 3: Restoring window styles")
            _SetWindowLong(self._hwnd, GWL_STYLE, state["style"])
            _SetWindowLong(self._hwnd, GWL_EXSTYLE, state["ex_style"])

            # 第4步：再次设置位置和大小（确保生效）
            logger.debug("Exit fullscreen step 4: Re-applying position and size")
            user32.SetWindowPos(
                self._hwnd,
                insert_after,
                rect.left,
                rect.top,
                width,
                height,
                0x0040 | 0x0020,  # SWP_SHOWWINDOW | SWP_FRAMECHANGED
            )

            # 第4.1步：按当前 title_bar / frame 状态重算样式
            # 全屏期间若用过 set_title_bar_visible / set_frame_visible，存下的
            # 旧样式会把那次修改回滚掉，这里以当前状态为准重新落一次。
            self._apply_chrome_styles()

            # 验证窗口是否真的恢复了
            new_rect = wintypes.RECT()
            user32.GetWindowRect(self._hwnd, byref(new_rect))
            actual_width = new_rect.right - new_rect.left
            actual_height = new_rect.bottom - new_rect.top
            logger.debug(
                "Exit fullscreen actual: pos=(%s,%s) size=%sx%s",
                new_rect.left,
                new_rect.top,
                actual_width,
                actual_height,
            )

            # 第5步：异步请求重绘（不绕过帧调度）
            logger.debug("Exit fullscreen step 5: Invalidating window")
            # 退出全屏后恢复无边框圆角裁切
            self._apply_window_region()
            user32.InvalidateRect(self._hwnd, None, False)

            logger.debug("Exit fullscreen success")
        except Exception as e:
            logger.exception("Exit fullscreen error: %s", e)

    def is_fullscreen(self) -> bool:
        """检查窗口是否处于全屏模式

        Returns:
            如果窗口全屏返回 True，否则返回 False
        """
        return self._fullscreen_state is not None

    # === 透明度/置顶 ===

    def set_opacity(self, opacity: float) -> bool:
        """设置窗口透明度

        Args:
            opacity: 透明度 (0.0-1.0)，1.0 为完全不透明，0.0 为完全透明

        Returns:
            是否成功
        """
        if not 0.0 <= opacity <= 1.0:
            raise ValueError("Opacity must be between 0.0 and 1.0")

        try:
            # 获取当前扩展样式
            ex_style = _GetWindowLong(self._hwnd, GWL_EXSTYLE)

            # 添加 WS_EX_LAYERED 样式（如果还没有）
            if not (ex_style & WS_EX_LAYERED):
                _SetWindowLong(self._hwnd, GWL_EXSTYLE, ex_style | WS_EX_LAYERED)

            # 设置透明度 (0-255)
            alpha = int(opacity * 255)
            result = user32.SetLayeredWindowAttributes(
                self._hwnd,
                0,  # crKey - 颜色键（不使用）
                alpha,  # bAlpha - 透明度
                LWA_ALPHA,  # 使用 Alpha 通道
            )

            if result:
                logger.debug("Window opacity set to %.2f (%s/255)", opacity, alpha)
            else:
                error_code = windll.kernel32.GetLastError()
                logger.error("Failed to set window opacity: %s", error_code)

            return bool(result != 0)
        except Exception as e:
            logger.error("Window opacity error: %s", e)
            return False

    def get_opacity(self) -> float:
        """获取窗口透明度

        Returns:
            透明度值 (0.0-1.0)，失败返回 1.0
        """
        try:
            flags = wintypes.DWORD()
            color_key = wintypes.COLORREF()
            alpha = wintypes.BYTE()

            result = user32.GetLayeredWindowAttributes(self._hwnd, byref(color_key), byref(alpha), byref(flags))

            if result and (flags.value & LWA_ALPHA):
                opacity = alpha.value / 255.0
                return opacity
            else:
                return 1.0  # 默认不透明
        except Exception as e:
            logger.error("Error getting window opacity: %s", e)
            return 1.0

    def set_topmost(self, topmost: bool = True):
        """设置窗口置顶

        参考 Qt 和 Microsoft PowerToys 的实现：
        1. 先显式设置/清除 WS_EX_TOPMOST 扩展样式（通过 _SetWindowLong）
        2. 再调用 SetWindowPos 调整 Z-order

        Args:
            topmost: True 为置顶，False 为取消置顶
        """
        WS_EX_TOPMOST = 0x00000008

        ex_style = _GetWindowLong(self._hwnd, GWL_EXSTYLE)
        if topmost:
            ex_style |= WS_EX_TOPMOST
        else:
            ex_style &= ~WS_EX_TOPMOST
        _SetWindowLong(self._hwnd, GWL_EXSTYLE, ex_style)

        hwnd_insert_after = HWND_TOPMOST if topmost else HWND_NOTOPMOST

        result = user32.SetWindowPos(
            self._hwnd,
            hwnd_insert_after,
            0,
            0,
            0,
            0,
            0x0001 | 0x0002 | 0x0010,  # SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
        )

        if result:
            status = "topmost" if topmost else "normal"
            logger.debug("Window topmost set to %s", status)
        else:
            error_code = windll.kernel32.GetLastError()
            logger.error("Failed to set window topmost: %s", error_code)

    def is_topmost(self) -> bool:
        """检查窗口是否置顶

        Returns:
            如果窗口置顶返回 True，否则返回 False
        """
        try:
            ex_style = _GetWindowLong(self._hwnd, GWL_EXSTYLE)
            # WS_EX_TOPMOST = 0x00000008
            return bool((ex_style & 0x00000008) != 0)
        except Exception as e:
            logger.error("Error checking window topmost: %s", e)
            return False

    # === 标题栏 / 系统边框 ===

    def set_title_bar_visible(self, visible: bool):
        """设置窗口标题栏（caption）是否可见

        对齐 winit 的 Windows 实现：**始终保留 caption 样式位**
        （``WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX``，
        它们同时是 Aero Snap 等系统行为所需的框架样式），隐藏标题栏时只通过
        ``WM_NCCALCSIZE`` 去掉非客户区；显示标题栏时恢复默认非客户区。
        这样 DWM 仍按“有框架窗口”绘制系统投影（阴影由 ``set_frame_visible``
        的 1px 顶部非客户区触发）。

        无标题栏时补 ``WS_EX_APPWINDOW`` 显式声明任务栏条目（不再依赖标题栏
        样式推断）；恢复标题栏时只撤销本窗口补的那一份。

        本方法**只控制 caption**；系统粗边框 / 阴影 / Aero Snap 由
        ``set_frame_visible`` 独立控制（对齐 Electron ``frame`` + ``thickFrame``）。

        Args:
            visible: True 显示标题栏，False 隐藏标题栏
        """
        self._title_bar_visible = bool(visible)
        # 无 caption 时由平台接管客户区与命中测试（``_frameless``）
        self._frameless = not self._title_bar_visible
        self._set_appwindow_style(self._frameless)
        self._apply_chrome_styles()
        logger.debug(
            "Title bar set to %s (frameless=%s, frame=%s)",
            "visible" if visible else "hidden",
            self._frameless,
            self._frame_visible,
        )

    def set_frame_visible(self, visible: bool):
        """设置系统边框（``WS_THICKFRAME``）是否可见

        - ``True``：保留可拖拽缩放的粗边框，并在无 caption 时由
          ``WM_NCCALCSIZE`` 顶部/底部各留 1px 非客户区以触发 DWM 系统投影
          （对齐 winit 的 ``undecorated_shadow``：代价是窗口顶部 1px 描边）。
          由 ``WM_NCHITTEST`` 返回 ``HTLEFT`` / ``HTTOP`` 等热区让系统缩放。
        - ``False``：移除粗边框，窗口变为固定尺寸、无系统投影 / 贴边分屏；
          无 caption 时也不留 1px 非客户区，不再提供缩放热区。

        语义对齐 Electron 的 ``thickFrame``：只在无装饰 / 自绘标题栏时
        才改变观感，标准窗口下移除粗边框表现为固定尺寸对话框。

        Args:
            visible: True 保留系统边框，False 移除系统边框
        """
        self._frame_visible = bool(visible)
        self._apply_chrome_styles()
        logger.debug(
            "Frame set to %s (title_bar=%s, frameless=%s)",
            "visible" if visible else "hidden",
            self._title_bar_visible,
            self._frameless,
        )

    def is_frame_visible(self) -> bool:
        """检查系统边框（``WS_THICKFRAME``）是否可见"""
        return bool(self._frame_visible)

    def _apply_chrome_styles(self) -> None:
        """按 ``_title_bar_visible`` + ``_frame_visible`` 统一写入窗口样式

        对齐 winit：caption / 系统菜单 / 最小化 / 最大化样式位**始终保留**
        （隐藏标题栏只改 ``_frameless``，由 ``WM_NCCALCSIZE`` 决定客户区），
        只有粗边框由 ``_frame_visible`` 增删。所有样式变更**必须**经此出口，
        避免多处各写一套样式计算而互相覆盖。
        """
        if not self._hwnd:
            return

        style = _GetWindowLong(self._hwnd, GWL_STYLE)

        # caption / 系统菜单 / 最小化 / 最大化：始终保留（winit 语义）。
        # 无标题栏时非客户区由 WM_NCCALCSIZE 吃掉，不靠样式位隐藏。
        style |= WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX

        # 系统边框：粗边框（缩放 / 1px 投影触发 / Snap）独立开关
        if self._frame_visible:
            style |= WS_THICKFRAME
        else:
            style &= ~WS_THICKFRAME

        _SetWindowLong(self._hwnd, GWL_STYLE, style & 0xFFFFFFFF)

        # 通知 Windows 窗口框架已改变，需要重新计算非客户区
        # SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED | SWP_NOACTIVATE
        user32.SetWindowPos(self._hwnd, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020 | 0x0010)

        # 圆角区域：仅无 caption 的窗口裁切，恢复标题栏时清空
        self._apply_window_region()

        # 强制重绘
        user32.InvalidateRect(self._hwnd, None, 1)

    def _set_appwindow_style(self, enabled: bool):
        """补 / 撤 ``WS_EX_APPWINDOW``：无边框窗口必须保留任务栏按钮

        无边框窗口靠 ``WM_NCCALCSIZE`` 隐藏非客户区（caption 样式位仍保留）；
        若应用随后给窗口设置了属主（owner），系统仍可能把它当作不可切换窗口
        而不创建任务栏按钮。
        ``WS_EX_APPWINDOW`` 显式声明「该窗口属于任务栏」，使无边框窗口在样式
        变化、运行期切换后依然有任务栏条目。只在首次显示前设置最稳妥，因此
        ``set_title_bar_visible(False)`` 内同步补齐。

        应用自行声明的 ``WS_EX_APPWINDOW`` 不会在恢复标题栏时被撤销（只撤本
        窗口补的那一个）。
        """
        if not self._hwnd:
            return
        ex_style = _GetWindowLong(self._hwnd, GWL_EXSTYLE)
        if enabled:
            if ex_style & WS_EX_APPWINDOW:
                return
            _SetWindowLong(self._hwnd, GWL_EXSTYLE, ex_style | WS_EX_APPWINDOW)
            self._appwindow_added = True
        elif self._appwindow_added:
            _SetWindowLong(self._hwnd, GWL_EXSTYLE, ex_style & ~WS_EX_APPWINDOW)
            self._appwindow_added = False

    def is_title_bar_visible(self) -> bool:
        """检查窗口标题栏是否可见

        Returns:
            如果标题栏可见返回 True，否则返回 False
        """
        # 优先从缓存中获取
        if self._title_bar_visible is not None:
            return self._title_bar_visible

        # caption 样式位始终保留（winit 语义），不能再用 style bit 推断
        try:
            return not self._frameless
        except Exception as e:
            logger.error("Error checking title bar visibility: %s", e)
            return True

    # === 无边框窗口：圆角 / 客户区 / 缩放热区 / 最大化矩形 ===

    def set_corner_radius(self, radius: float):
        """设置窗口圆角半径（逻辑像素，0 表示直角）

        仅无边框窗口（``set_title_bar_visible(False)``）生效；最大化 / 最小化
        或恢复标题栏时自动取消裁切。
        """
        try:
            value = float(radius)
        except (TypeError, ValueError):
            value = 0.0
        self._corner_radius = max(0.0, value)
        self._apply_window_region()

    def get_corner_radius(self) -> float:
        """当前窗口圆角半径（逻辑像素，0 表示直角）"""
        return self._corner_radius

    def _frameless_active(self) -> bool:
        """无边框消息处理是否生效（全屏期间让位给系统全屏语义）。"""
        return bool(self._frameless and self._hwnd and self._fullscreen_state is None)

    def _apply_window_region(self) -> None:
        """按当前状态应用/清除圆角窗口区域（SetWindowRgn 成功后区域归系统所有）

        以「无 caption」为门槛（对齐 Electron ``roundedCorners``：无边框窗口
        即使保留 ``WS_THICKFRAME`` 也应有圆角）。有 caption 时外观归系统
        负责，应用再套一层 ``SetWindowRgn`` 会盖掉系统投影与圆角。
        """
        hwnd = self._hwnd
        if not hwnd:
            return
        if (
            self._corner_radius <= 0.0
            or not self._frameless
            or bool(user32.IsZoomed(hwnd))
            or bool(user32.IsIconic(hwnd))
        ):
            user32.SetWindowRgn(hwnd, None, True)
            return
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, byref(rect)):
            return
        width = rect.right - rect.left
        height = rect.bottom - rect.top
        if width <= 0 or height <= 0:
            return
        diameter = max(2, int(round(self._corner_radius * self.get_total_scale() * 2.0)))
        # 半径再大也不超过短边（避免区域参数越界）
        diameter = min(diameter, width, height)
        region = gdi32.CreateRoundRectRgn(0, 0, width + 1, height + 1, diameter, diameter)
        if not region:
            return
        if not user32.SetWindowRgn(hwnd, region, True):
            gdi32.DeleteObject(region)

    def _frame_border_logical(self) -> float:
        """缩放热区宽度（逻辑像素）：按当前 DPI 的系统边框度量换算。"""
        dpi = 0
        try:
            dpi = int(user32.GetDpiForWindow(self._hwnd) or 0)
        except Exception:
            dpi = 0
        if not dpi:
            dpi = self._current_dpi or 96
        frame = 0
        try:
            frame = int(user32.GetSystemMetricsForDpi(SM_CXSIZEFRAME, dpi)) + int(
                user32.GetSystemMetricsForDpi(SM_CXPADDEDBORDER, dpi)
            )
        except (AttributeError, OSError, ValueError):
            frame = 0
        if frame <= 0:
            frame = 8  # 旧系统兜底：Win10 默认缩放框约 8px
        scale = self.get_total_scale() or 1.0
        return max(4.0, frame / scale)

    def _client_size_logical(self) -> Tuple[float, float]:
        """客户区尺寸（逻辑像素）"""
        rect = wintypes.RECT()
        if not user32.GetClientRect(self._hwnd, byref(rect)):
            return (0.0, 0.0)
        scale = self.get_total_scale() or 1.0
        return ((rect.right - rect.left) / scale, (rect.bottom - rect.top) / scale)

    def _on_nccalc_size(self, wparam: int, lparam: int) -> Optional[int]:
        """WM_NCCALCSIZE：无标题栏窗口的客户区计算（对齐 winit）

        只在 ``wParam != 0`` 且无标题栏（非全屏）时接管：

        - 最大化：客户区取所在显示器工作区（winit 用 ``MonitorFromRect``，
          避免窗口矩形包含已不存在的非客户区）；
        - 保留系统边框：客户区顶部/底部各下移 1px，留出 1px 非客户区让 DWM
          绘制系统投影（winit 的 ``undecorated_shadow`` hack；代价是顶部 1px
          描边）；其余情况客户区保持窗口矩形（铺满）。

        ``wParam == 0`` / 全屏交给 DefWindowProc，与 winit 的分支一致。
        """
        if not self._frameless_active() or not wparam:
            return None

        params = cast(lparam, POINTER(NCCALCSIZE_PARAMS)).contents

        if bool(user32.IsZoomed(self._hwnd)):
            monitor = user32.MonitorFromRect(byref(params.rgrc[0]), MONITOR_DEFAULTTONULL)
            info = MONITORINFOEXW()
            info.cbSize = sizeof(MONITORINFOEXW)
            if monitor and user32.GetMonitorInfoW(monitor, byref(info)):
                params.rgrc[0] = info.rcWork
        elif self._frame_visible:
            # winit HACK：稍微缩小客户区以保留 DWM 投影（顶部 1px 描边）。
            params.rgrc[0].top += 1
            params.rgrc[0].bottom += 1

        return 0

    def _on_get_min_max_info(self, lparam: int) -> int:
        """WM_GETMINMAXINFO：逻辑客户区约束 → 当前缩放下的物理外框约束

        每次调用按当前总缩放与非客户区重新换算，DPI / 自定义缩放变化后
        无需重设约束即可生效；最大化矩形交给 WM_NCCALCSIZE。
        """
        info = cast(lparam, POINTER(MINMAXINFO)).contents
        constraints = self._size_constraints
        if constraints:
            scale = self.get_total_scale()
            chrome_width, chrome_height = self._chrome_size_delta()

            def to_outer_px(logical: int, chrome: int) -> int:
                return max(1, int(round(logical * scale))) + chrome

            if constraints["min_width"] > 0:
                info.ptMinTrackSize.x = to_outer_px(constraints["min_width"], chrome_width)
            if constraints["min_height"] > 0:
                info.ptMinTrackSize.y = to_outer_px(constraints["min_height"], chrome_height)
            if constraints["max_width"] > 0:
                info.ptMaxTrackSize.x = to_outer_px(constraints["max_width"], chrome_width)
            if constraints["max_height"] > 0:
                info.ptMaxTrackSize.y = to_outer_px(constraints["max_height"], chrome_height)
        return 0

    def _frameless_hit_test(self, lparam: int) -> int:
        """无 caption 窗口的 WM_NCHITTEST：四边/四角缩放，其余按客户区处理

        ``_frameless`` 让 ``WM_NCCALCSIZE`` 吃掉非客户区（保留系统边框时
        顶部 1px 留给 DWM 投影），系统原有缩放热区随之消失，因此**被保留**的
        系统边框（``_frame_visible=True``）必须由这里自绘热区补回；边框被
        移除时（``_frame_visible=False``）窗口按设计变为固定尺寸，不再提供缩放。

        最大化状态不提供缩放手柄。客户区**一律返回 HTCLIENT**：标题栏拖拽
        走事件期拖拽（``DragArea`` → ``start_drag()``），不在命中测试里声明
        静态 ``HTCAPTION`` 区域——那会让盖在标题栏上的浮层连点击都收不到。
        """
        x, y = self._screen_point_from_lparam(lparam)
        if self._frame_visible and not bool(user32.IsZoomed(self._hwnd)):
            width, height = self._client_size_logical()
            border = self._frame_border_logical()
            if width > 0 and height > 0:
                border = min(border, width / 3.0, height / 3.0)
                left = x < border
                right = x >= width - border
                top = y < border
                bottom = y >= height - border
                if top and left:
                    return HTTOPLEFT
                if top and right:
                    return HTTOPRIGHT
                if bottom and left:
                    return HTBOTTOMLEFT
                if bottom and right:
                    return HTBOTTOMRIGHT
                if left:
                    return HTLEFT
                if right:
                    return HTRIGHT
                if top:
                    return HTTOP
                if bottom:
                    return HTBOTTOM
        return HTCLIENT

    # === 约束/焦点 ===

    def set_size_constraints(
        self, min_width: int = 0, min_height: int = 0, max_width: int = 0, max_height: int = 0
    ):
        """设置窗口大小约束

        Args:
            min_width: 最小客户区宽度（逻辑像素，0 表示无限制）
            min_height: 最小客户区高度（逻辑像素，0 表示无限制）
            max_width: 最大客户区宽度（逻辑像素，0 表示无限制）
            max_height: 最大客户区高度（逻辑像素，0 表示无限制）
        """
        self._size_constraints = {
            "min_width": max(0, min_width),
            "min_height": max(0, min_height),
            "max_width": max(0, max_width),
            "max_height": max(0, max_height),
        }
        logger.debug(
            "Window size constraints set for window %s: min=%sx%s, max=%sx%s",
            self._hwnd,
            min_width,
            min_height,
            max_width,
            max_height,
        )

    def clear_size_constraints(self):
        """清除窗口大小约束"""
        if self._size_constraints is not None:
            self._size_constraints = None
            logger.debug(
                "Window size constraints cleared for window %s",
                self._hwnd,
            )

    def focus(self):
        """将焦点设置到窗口"""
        # 如果窗口最小化，先恢复
        if self.is_minimized():
            self.restore()

        # 设置前台窗口
        result = user32.SetForegroundWindow(self._hwnd)

        if result:
            logger.debug("Focus set to window %s", self._hwnd)
        else:
            # SetForegroundWindow 可能因权限问题失败，尝试其他方法
            user32.ShowWindow(self._hwnd, SW_RESTORE)
            user32.BringWindowToTop(self._hwnd)
            logger.debug("Attempted to focus window %s", self._hwnd)

    def has_focus(self) -> bool:
        """检查窗口是否有焦点

        Returns:
            如果窗口有焦点返回 True，否则返回 False
        """
        try:
            # 获取当前前景窗口
            foreground = user32.GetForegroundWindow()
            return bool(foreground == self._hwnd)
        except Exception as e:
            logger.error("Error checking focus: %s", e)
            return False

    # === 图标 ===

    def set_icon(self, icon, width: int = 0, height: int = 0) -> bool:
        """设置窗口图标（统一接口，内部自动判断类型）

        Args:
            icon: str=文件路径 / bytes=BGRA像素数据 / int=HICON句柄
            width: 图标宽度（仅 bytes 类型需要）
            height: 图标高度（仅 bytes 类型需要）

        Returns:
            是否成功
        """
        if isinstance(icon, str):
            # 文件路径
            return self._set_icon_from_path(icon)
        elif isinstance(icon, (bytes, bytearray)):
            # BGRA 像素数据
            return self._set_icon_from_data(bytes(icon), width, height)
        elif isinstance(icon, int):
            # HICON 句柄
            return self._set_icon_from_handle(icon)
        else:
            logger.warning("Unsupported icon type: %s", type(icon))
            return False

    def _set_icon_from_path(self, icon_path: str) -> bool:
        """从文件路径设置窗口图标"""
        if not icon_path or not os.path.exists(icon_path):
            logger.warning("Icon file not found: %s", icon_path)
            return False

        h_icon = user32.LoadImageW(
            None,  # hinst - NULL 表示从文件加载
            icon_path,  # lpszName - 文件路径
            1,  # uType - IMAGE_ICON
            0,
            0,  # cx, cy - 0 表示使用实际大小
            0x0010 | 0x0000,  # fuLoad - LR_LOADFROMFILE
        )

        if not h_icon:
            error_code = windll.kernel32.GetLastError()
            logger.error("Failed to load icon: %s", error_code)
            return False

        self._track_owned_icon(h_icon)
        user32.SendMessageW(self._hwnd, 0x0080, 1, h_icon)  # ICON_BIG
        user32.SendMessageW(self._hwnd, 0x0080, 0, h_icon)  # ICON_SMALL

        logger.debug("Icon set successfully from %s", icon_path)
        return True

    def _set_icon_from_data(self, data: bytes, width: int, height: int) -> bool:
        """从 BGRA 像素数据设置窗口图标"""
        from .system import create_icon_from_bgra

        h_icon = create_icon_from_bgra(data, width, height)
        if not h_icon:
            logger.error("Failed to create icon from pixel data")
            return False

        self._track_owned_icon(h_icon)
        user32.SendMessageW(self._hwnd, 0x0080, 1, h_icon)  # ICON_BIG
        user32.SendMessageW(self._hwnd, 0x0080, 0, h_icon)  # ICON_SMALL
        return True

    def _set_icon_from_handle(self, handle) -> bool:
        """从 HICON 句柄设置窗口图标"""
        if not handle:
            return False

        # 外部传入的句柄由调用方持有，本窗口不接管所有权（仅释放之前自有的图标）
        self._track_owned_icon(None)
        user32.SendMessageW(self._hwnd, 0x0080, 1, handle)  # ICON_BIG
        user32.SendMessageW(self._hwnd, 0x0080, 0, handle)  # ICON_SMALL
        return True

    # ==================== 任务栏状态控制 ====================

    def set_taskbar_progress(self, current: int, total: int) -> bool:
        """在任务栏按钮上显示进度"""
        if total <= 0:
            return False
        taskbar = self._wm._get_taskbar_list()
        if taskbar is None:
            return False

        interface = cast(taskbar, POINTER(ITaskbarList3)).contents
        vt = interface.lpVtbl.contents
        # HRESULT SetProgressValue(HWND, ULONGLONG completed, ULONGLONG total)
        set_progress = WINFUNCTYPE(c_long, c_void_p, c_void_p, c_ulonglong, c_ulonglong)(vt.SetProgressValue)
        hr = set_progress(taskbar, self._hwnd, int(current), int(total))
        if hr != S_OK:
            logger.error("SetProgressValue failed: 0x%08X", hr & 0xFFFFFFFF)
            return False
        return True

    def set_taskbar_progress_state(self, state: TaskbarProgressState) -> bool:
        """设置任务栏进度状态（颜色/动画）"""
        state_map = {
            TaskbarProgressState.NONE: TBPF_NOPROGRESS,
            TaskbarProgressState.NORMAL: TBPF_NORMAL,
            TaskbarProgressState.PAUSED: TBPF_PAUSED,
            TaskbarProgressState.ERROR: TBPF_ERROR,
            TaskbarProgressState.INDETERMINATE: TBPF_INDETERMINATE,
        }
        flag = state_map.get(state)
        if flag is None:
            logger.warning("Unknown TaskbarProgressState: %s", state)
            return False

        taskbar = self._wm._get_taskbar_list()
        if taskbar is None:
            return False

        interface = cast(taskbar, POINTER(ITaskbarList3)).contents
        vt = interface.lpVtbl.contents
        # HRESULT SetProgressState(HWND, TBPFLAG)
        set_state = WINFUNCTYPE(c_long, c_void_p, c_void_p, c_uint)(vt.SetProgressState)
        hr = set_state(taskbar, self._hwnd, flag)
        if hr != S_OK:
            logger.error("SetProgressState failed: 0x%08X", hr & 0xFFFFFFFF)
            return False
        return True

    def clear_taskbar_progress(self) -> bool:
        """清除任务栏进度显示"""
        return self.set_taskbar_progress_state(TaskbarProgressState.NONE)

    def flash_taskbar(self, count: int = 3, timeout_ms: int = 0) -> bool:
        """闪烁任务栏按钮以请求用户注意"""
        fwi = FLASHWINFO()
        fwi.cbSize = sizeof(FLASHWINFO)
        fwi.hwnd = self._hwnd
        if count == 0:
            # 持续闪烁直到调用 stop_flash_taskbar（FLASHW_TIMER）
            fwi.dwFlags = FLASHW_ALL | FLASHW_TIMER
        else:
            # 闪烁指定次数（uCount 控制，无需 TIMER）
            fwi.dwFlags = FLASHW_ALL
        fwi.uCount = count
        fwi.dwTimeout = timeout_ms
        return bool(user32.FlashWindowEx(byref(fwi)))

    def stop_flash_taskbar(self) -> bool:
        """停止任务栏闪烁"""
        fwi = FLASHWINFO()
        fwi.cbSize = sizeof(FLASHWINFO)
        fwi.hwnd = self._hwnd
        fwi.dwFlags = FLASHW_STOP
        fwi.uCount = 0
        fwi.dwTimeout = 0
        return bool(user32.FlashWindowEx(byref(fwi)))

    def supports_taskbar_progress(self) -> bool:
        """Windows 7+ 支持任务栏进度"""
        return True

    def supports_taskbar_flash(self) -> bool:
        """Windows 支持任务栏闪烁"""
        return True

    # === 鼠标/光标 ===

    def capture_mouse(self):
        """捕获鼠标输入

        当组件需要跟踪鼠标拖拽等操作时，即使鼠标移出组件范围也能接收事件。
        """
        user32.SetCapture(self._hwnd)

    def release_mouse_capture(self):
        """释放鼠标捕获

        恢复正常的鼠标事件分发。
        """
        user32.ReleaseCapture()

    def _arm_mouse_leave_tracking(self):
        """武装 WM_MOUSELEAVE 追踪（TME_LEAVE 为一次性，需在每次离开后重新武装）"""
        if self._tracking_mouse_leave:
            return
        self._tracking_mouse_leave = True
        try:
            tme = TRACKMOUSEEVENT()
            tme.cbSize = sizeof(TRACKMOUSEEVENT)
            tme.dwFlags = TME_LEAVE
            tme.hwndTrack = self._hwnd
            tme.dwHoverTime = 0
            user32.TrackMouseEvent(byref(tme))
        except Exception as e:
            logger.debug("TrackMouseEvent failed: %s", e)
            self._tracking_mouse_leave = False

    def set_cursor(self, cursor_type: CursorType):
        """设置鼠标光标形状

        Args:
            cursor_type: 光标类型（CursorType 枚举）
        """
        # ✅ 检查是否与当前设置相同，避免重复设置
        if self._cursor_override == cursor_type:
            return

        # ✅ 只保存光标设置，由 WM_SETCURSOR 消息统一处理
        # 不立即调用 SetCursor，避免与 WM_SETCURSOR 冲突导致闪烁
        self._cursor_override = cursor_type

    # === 显示器 ===

    def get_monitor(self) -> Optional[MonitorInfo]:
        """获取窗口所在显示器"""
        if not self._hwnd:
            return None
        hmon = user32.MonitorFromWindow(self._hwnd, MONITOR_DEFAULTTONEAREST)
        if not hmon:
            return None
        return self._wm._build_monitor_info(hmon)

    def move_to_monitor(self, monitor_id: int) -> bool:
        """将窗口移动到指定显示器（monitor_id 为 MonitorInfo.id）

        保持窗口在源工作区的相对位置比例，迁移到目标工作区的对应位置。
        若目标显示器 DPI 不同，由系统发送 WM_DPICHANGED 触发重布局。
        """
        if not self._hwnd or not monitor_id:
            return False
        target = self._wm._build_monitor_info(monitor_id)
        if target is None:
            return False

        # 源工作区相对位置比例迁移到目标工作区
        src = self.get_monitor()
        cur_rect = wintypes.RECT()
        user32.GetWindowRect(self._hwnd, byref(cur_rect))
        cur_w = max(1, cur_rect.right - cur_rect.left)
        cur_h = max(1, cur_rect.bottom - cur_rect.top)

        if src and src.work_rect.width > 0 and src.work_rect.height > 0:
            rel_x = (cur_rect.left - src.work_rect.x) / src.work_rect.width
            rel_y = (cur_rect.top - src.work_rect.y) / src.work_rect.height
            new_x = int(target.work_rect.x + rel_x * target.work_rect.width)
            new_y = int(target.work_rect.y + rel_y * target.work_rect.height)
        else:
            new_x = int(target.work_rect.x)
            new_y = int(target.work_rect.y)

        # 确保不超出目标工作区
        new_x = max(int(target.work_rect.x), min(new_x, int(target.work_rect.right) - cur_w))
        new_y = max(int(target.work_rect.y), min(new_y, int(target.work_rect.bottom) - cur_h))

        user32.SetWindowPos(
            self._hwnd,
            None,
            new_x,
            new_y,
            cur_w,
            cur_h,
            SWP_NOZORDER | SWP_NOACTIVATE,
        )
        self._last_monitor = monitor_id
        return True

    # === 拖拽 ===

    def start_drag(self):
        """启动无边框窗口拖拽

        通过 ReleaseCapture + SendMessage(WM_NCLBUTTONDOWN, HTCAPTION) 实现，
        调用后由系统接管鼠标拖拽流程，窗口跟随鼠标移动。

        lParam 传**当前光标的屏幕坐标**（而非 0）：负坐标副屏 / 非 100% DPI 下
        系统按该点计算拖拽起始偏移，传 0 会把窗口拽向主屏原点。

        本方法阻塞到拖拽结束；期间的鼠标消息由系统 move 循环消费，
        不会再到达客户区（UI 层须在调用前清空按下态）。
        """
        if not self._hwnd:
            return
        point = wintypes.POINT()
        if user32.GetCursorPos(byref(point)):
            lparam = ((point.y & 0xFFFF) << 16) | (point.x & 0xFFFF)
        else:
            lparam = 0
        user32.ReleaseCapture()
        user32.SendMessageW(self._hwnd, WM_NCLBUTTONDOWN, HTCAPTION, lparam)

    # === 状态持久化 ===

    def save_state(self) -> Optional[WindowState]:
        """保存窗口状态快照

        包含位置、尺寸、最大化/最小化状态，可用于应用退出时持久化。

        Returns:
            窗口状态快照，失败返回 None
        """
        if not self._hwnd:
            return None
        wp = WINDOWPLACEMENT()
        wp.length = sizeof(WINDOWPLACEMENT)
        if not user32.GetWindowPlacement(self._hwnd, byref(wp)):
            return None
        r = wp.rcNormalPosition
        return WindowState(
            x=r.left,
            y=r.top,
            width=r.right - r.left,
            height=r.bottom - r.top,
            show_state=int(wp.showCmd),
            flags=int(wp.flags),
        )

    def restore_state(self, state: WindowState) -> bool:
        """恢复窗口状态

        Args:
            state: save_state 返回的状态快照

        Returns:
            恢复成功返回 True，失败返回 False
        """
        if not self._hwnd or state is None:
            return False
        wp = WINDOWPLACEMENT()
        wp.length = sizeof(WINDOWPLACEMENT)
        wp.showCmd = state.show_state if state.show_state else 1  # SW_RESTORE=1
        wp.flags = state.flags
        wp.rcNormalPosition = wintypes.RECT(
            state.x,
            state.y,
            state.x + state.width,
            state.y + state.height,
        )
        return bool(user32.SetWindowPlacement(self._hwnd, byref(wp)))

    # === 拖放 ===

    def enable_file_drop(self, enabled: bool = True):
        """启用或禁用文件拖放

        启用后，从外部拖入文件会触发 DRAG_ENTER / DRAG_OVER / DRAG_LEAVE
        悬停事件与 DROP_FILES 落下事件，悬停显示复制光标；
        禁用后注册 OLE 拒绝目标，悬停显示禁止光标（Windows 后端）。

        Args:
            enabled: True 启用，False 禁用
        """
        if not self._hwnd:
            return
        enabled = bool(enabled)
        self._file_drop_enabled = enabled
        if enabled:
            self._remove_drop_reject_target()
            # 统一走 OLE IDropTarget 以获得悬停事件；WM_DROPFILES 仅作回退
            shell32.DragAcceptFiles(self._hwnd, False)
            self._install_drop_accept_target()
        else:
            self._remove_drop_accept_target()
            shell32.DragAcceptFiles(self._hwnd, False)
            self._install_drop_reject_target()

    def _install_drop_reject_target(self) -> None:
        """注册禁用拖放的 OLE 目标（幂等；注册失败时保持旧行为）。"""
        if getattr(self, "_drop_reject_target", None) is not None or not self._hwnd:
            return
        target = DropRejectTarget(self._hwnd)
        if target.register():
            self._drop_reject_target = target

    def _remove_drop_reject_target(self) -> None:
        """注销禁用拖放的 OLE 目标（幂等）。"""
        target = getattr(self, "_drop_reject_target", None)
        if target is None:
            return
        target.revoke()
        self._drop_reject_target = None

    def _install_drop_accept_target(self) -> None:
        """注册启用拖放的 OLE 目标（幂等；注册失败回退 WM_DROPFILES 仅落下）。"""
        if getattr(self, "_drop_accept_target", None) is not None or not self._hwnd:
            return
        target = FileDropTarget(
            self._hwnd,
            on_enter=lambda files, x, y: self._post_drag_event(EventType.DRAG_ENTER, files, x, y),
            on_over=lambda files, x, y: self._post_drag_event(EventType.DRAG_OVER, files, x, y),
            on_leave=lambda files, x, y: self._post_drag_event(EventType.DRAG_LEAVE, files, x, y),
            on_drop=lambda files, x, y: self._post_drop_files_event(files, x, y),
        )
        if target.register():
            self._drop_accept_target = target
        else:
            # OLE 不可用：退回 DragAcceptFiles + WM_DROPFILES（只有 DROP_FILES）
            shell32.DragAcceptFiles(self._hwnd, True)

    def _remove_drop_accept_target(self) -> None:
        """注销启用拖放的 OLE 目标（幂等）。"""
        target = getattr(self, "_drop_accept_target", None)
        if target is None:
            return
        target.revoke()
        self._drop_accept_target = None

    def _post_drag_event(self, event_type: EventType, files, screen_x: int, screen_y: int) -> None:
        """OLE 拖放回调 → DRAG_ENTER / DRAG_OVER / DRAG_LEAVE 事件（异步入队）。"""
        if not self._root_component or not self._hwnd:
            return
        lx, ly = self._screen_to_client_logical(screen_x, screen_y)
        self._post_window_event(
            DragInputEvent(
                event_type,
                DragEvent(files=list(files), x=lx, y=ly),
                source=self._hwnd,
            )
        )

    def _post_drop_files_event(self, files, screen_x: int, screen_y: int) -> None:
        """OLE Drop 回调 → DROP_FILES 事件（异步入队）。"""
        if not self._root_component or not self._hwnd:
            return
        lx, ly = self._screen_to_client_logical(screen_x, screen_y)
        self._post_window_event(
            DropFilesInputEvent(
                EventType.DROP_FILES,
                DropFilesEvent(files=list(files), x=lx, y=ly),
                source=self._hwnd,
            )
        )

    def _screen_to_client_logical(self, screen_x: int, screen_y: int) -> Tuple[int, int]:
        """屏幕物理坐标 → 客户区逻辑坐标（OLE 拖放回调使用 32 位 POINTL）。"""
        point = wintypes.POINT(screen_x, screen_y)
        user32.ScreenToClient(self._hwnd, byref(point))
        scale = self.get_total_scale() or 1.0
        return round(point.x / scale), round(point.y / scale)

    # 消息循环已移至 WindowsMessageLoop（platform/windows/message_loop.py）；
    # 本类只负责窗口级消息转换与 WndProc 路由。

    # ==================== WndProc 派发（由 WindowsWindowManager 路由调用）====================

    def _dispatch_message(self, msg: int, wparam: int, lparam: int) -> int:
        """
        窗口消息派发入口（由 WindowManager 的 WndProc 路由调用）

        职责：
        1. 接收 Windows 消息
        2. 尝试处理特殊消息（如 WM_ERASEBKGND）
        3. 将其他消息转换为 Event 并分发给根组件
        4. 未处理的消息交给 DefWindowProc

        严格遵循平台层职责：只做消息转发，不包含 UI 业务逻辑
        """
        try:
            # 第1步：尝试处理特殊消息（WM_PAINT、WM_DESTROY等需要立即响应的消息）
            special_result = self._handle_special_message(msg, wparam, lparam)
            if special_result is not None:
                return special_result

            # 第2步：将平台消息转换为 Event 并入队（一条消息可能产生多个事件）
            events = self._convert_message_to_events(msg, wparam, lparam)

            if events:
                # 第3步：找到根组件，经 IRootHost 投递到 UI 事件循环
                root = self._root_component
                if root:
                    for event in events:
                        root.dispatch_event(event)

                    # WM_RBUTTONUP 被本类消费后不再交给 DefWindowProc，系统不会
                    # 自动生成 WM_CONTEXTMENU（Win32 默认行为由 DefWindowProc
                    # 在处理 WM_RBUTTONUP 时生成）；鼠标右键在此补发一次。
                    if msg == 0x0205 and isinstance(events[0], MouseInputEvent):
                        root.dispatch_event(
                            MouseInputEvent(EventType.CONTEXT_MENU, events[0].mouse, source=self._hwnd)
                        )

                    # 返回0表示已接收（实际处理在下一轮循环）
                    return 0

            # 第4步：未处理的消息交给默认窗口过程
            return int(
                user32.DefWindowProcW(
                    ctypes.c_void_p(self._hwnd), ctypes.c_uint(msg), ctypes.c_void_p(wparam), ctypes.c_void_p(lparam)
                )
            )
        except Exception:
            # ✅ WndProc 中任何异常都不能向外抛（ctypes 会吞掉异常并返回 0，
            # 对 WM_NCHITTEST 等消息返回 0 = HTNOWHERE 会导致窗口无法操作）。
            # 记录日志后回退到 DefWindowProcW，确保窗口保持响应。
            logger.error("[WndProc] Error dispatching message 0x%04X (wparam=0x%X)", msg, wparam, exc_info=True)
            return int(
                user32.DefWindowProcW(
                    ctypes.c_void_p(self._hwnd), ctypes.c_uint(msg), ctypes.c_void_p(wparam), ctypes.c_void_p(lparam)
                )
            )

    def _handle_special_message(self, msg: int, wparam: int, lparam: int) -> Optional[int]:
        """
        处理必须在窗口过程中直接处理的特殊 Windows 消息

        这些消息不能转换为 Event，必须在窗口过程中立即处理。
        遵循平台层职责：只做必要的系统级处理，不包含 UI 业务逻辑。

        Args:
            msg: Windows 消息类型
            wparam: 消息参数
            lparam: 消息参数

        Returns:
            如果消息已处理，返回结果值；否则返回 None（继续正常流程）
        """
        # ✅ WM_PAINT = 0x000F - 必须在 window_proc 中立即处理
        # 因为 WM_PAINT 必须调用 EndPaint 来验证区域，否则 Windows 会不断生成新的 WM_PAINT
        # 只通过 IRootHost 窄接口驱动 UI，不访问 UI 私有状态
        if msg == 0x000F:
            return self._handle_wm_paint()

        # ✅ WM_TIMER = 0x0113 - 定时器消息（通用定时器 / 无 DWM 时的帧回退）
        if msg == 0x0113:
            self._on_frame_timer(wparam)
            return 0

        # === WM_MOUSELEAVE = 0x02A3 - 鼠标离开客户区 ===
        # 由 TrackMouseEvent(TME_LEAVE) 触发，通知 UI 层清理悬停状态。
        elif msg == 0x02A3:
            self._tracking_mouse_leave = False
            root = self._root_component
            if root:
                root.on_pointer_leave()
            return 0

        # === WM_CAPTURECHANGED = 0x0215 - 鼠标捕获转移 ===
        # 捕获被系统/其他窗口夺走（如 Alt+Tab）时清理逻辑捕获状态，
        # 避免后续鼠标事件被错误路由给已结束拖拽的组件。
        elif msg == 0x0215:
            if lparam != self._hwnd:
                root = self._root_component
                if root:
                    root.on_capture_lost()
            return None  # 继续默认处理

        # WM_ERASEBKGND = 0x0014 - 背景擦除消息
        # 告诉 Windows 我们自己处理背景，避免闪烁
        if msg == 0x0014:
            return 1

        # ✅ WM_SETCURSOR = 0x0020 - 设置光标消息
        # lParam: LOWORD = hit-test code, HIWORD = 鼠标消息标识符
        # 参考 MSDN 标准做法: https://learn.microsoft.com/en-us/windows/win32/learnwin32/setting-the-cursor-image
        elif msg == 0x0020:
            hit_test_code = unsigned_low_word(lparam)  # LOWORD = hit-test code

            # ✅ 非客户区（标题栏、边框等）：交给 DefWindowProc 处理
            # HTCLIENT = 1，客户区由我们自行处理
            if hit_test_code != 1:
                return int(
                    user32.DefWindowProcW(
                        ctypes.c_void_p(self._hwnd),
                        ctypes.c_uint(msg),
                        ctypes.c_void_p(wparam),
                        ctypes.c_void_p(lparam),
                    )
                )

            # ✅ 客户区：直接设置光标，不调用 DefWindowProc
            # 避免 DefWindowProc 先将光标设为窗口类光标（IDC_ARROW）再被我们覆盖，导致闪烁
            if cursor_type := self._cursor_override:
                cursor_map = {
                    "arrow": 32512,  # IDC_ARROW
                    "ibeam": 32513,  # IDC_IBEAM
                    "hand": 32649,  # IDC_HAND
                    "wait": 32514,  # IDC_WAIT
                    "cross": 32515,  # IDC_CROSS
                    "size_ns": 32645,  # IDC_SIZENS
                    "size_we": 32644,  # IDC_SIZEWE
                    "size_nwse": 32642,  # IDC_SIZENWSE
                    "size_nesw": 32643,  # IDC_SIZENESW
                    "no": 32648,  # IDC_NO
                    "move": 32646,  # IDC_SIZEALL
                }
                cursor_id = cursor_map.get(cursor_type.value, 32512)
            else:
                cursor_id = 32512  # IDC_ARROW

            h_cursor = user32.LoadCursorW(None, cursor_id)
            user32.SetCursor(h_cursor)
            return 1  # 消息已处理

        # WM_GETMINMAXINFO = 0x0024 - 获取最小/最大尺寸信息
        # （无边框窗口额外把最大化矩形改成所在显示器工作区，避免盖住任务栏）
        elif msg == WM_GETMINMAXINFO:
            return self._on_get_min_max_info(lparam)

        # WM_NCCALCSIZE = 0x0083 - 无边框窗口客户区铺满整个窗口
        if msg == WM_NCCALCSIZE and self._frameless:
            return self._on_nccalc_size(wparam, lparam)

        # WM_SIZE = 0x0005 - 尺寸变化后重算圆角区域（最大化/最小化时自动取消）
        if msg == WM_SIZE and (self._frameless or self._corner_radius > 0.0):
            self._apply_window_region()
        if msg == WM_SIZE and getattr(self, "_in_dpi_change", False):
            # DPI 变化期间的 WM_SIZE 由 DPI_CHANGED 统一通知，不重复派发 WINDOW_RESIZE
            return 0

        # === IME 消息同步处理 ===
        # 关键：IME 窗口在 WM_IME_STARTCOMPOSITION 时创建，必须在此之前同步设置位置
        # 否则 IME 使用默认 (0,0) 位置，显示在屏幕左上角
        ime_handled, ime_result = self._on_ime_message(msg, wparam)
        if ime_handled:
            return ime_result

        # === WM_NCHITTEST - 非客户区命中测试（无边框窗口拖拽）===
        if msg == WM_NCHITTEST:
            # 全屏：不提供缩放 / 拖拽语义，全部按客户区处理
            if self._fullscreen_state is not None:
                return HTCLIENT
            # 无边框窗口自行负责四边缩放（客户区已铺满，无系统框）。
            # 拖拽不在命中测试里声明：静态 HTCAPTION 会吞掉客户区事件，
            # 让盖在标题栏上的浮层无法交互；改由 UI 事件期调用 start_drag()。
            if self._frameless_active():
                return self._frameless_hit_test(lparam)
            # 有系统标题栏：拖拽 / 缩放交给默认处理
            return None

        # === WM_DPICHANGED - DPI 变化（应用系统建议的新矩形）===
        if msg == WM_DPICHANGED:
            self._on_dpi_changed(wparam, lparam)
            return 0  # 已处理（应用了建议矩形）

        # === WM_SETTINGCHANGE - 系统设置变化（经 ISystemTheme 公共接口转发）===
        if msg == WM_SETTINGCHANGE:
            # 区域过滤是 Windows 平台实现细节：仅 "ImmersiveColorSet"（主题变化）
            # 需要通知主题子系统；抽象层只暴露 refresh_from_system() 公共入口。
            try:
                region = ctypes.c_wchar_p(lparam).value if lparam else None
                if region == "ImmersiveColorSet":
                    from .. import get_system

                    get_system().theme.refresh_from_system()
            except Exception:
                logger.debug("WM_SETTINGCHANGE forward failed", exc_info=True)
            return None  # 继续让默认处理

        # === WM_DESTROY - 窗口销毁：先释放窗口级原生资源（事件由转换层生成）===
        if msg == WM_DESTROY:
            self._cleanup_after_destroy()
            return None  # 继续走事件转换，投递 WINDOW_DESTROY

        # 其他消息不在此处理
        return None

    def _handle_wm_paint(self) -> Optional[int]:
        """WM_PAINT：由根组件立即处理（必须 EndPaint 验证区域）。"""
        root = self._root_component
        if root:
            root.on_paint_requested(self._hwnd)
        else:
            # 没有根组件：交给 DefWindowProc（会调用 EndPaint 验证区域）
            return None
        return 0  # 消息已处理

    def _on_frame_timer(self, wparam: int) -> None:
        """WM_TIMER：通用定时器；无 DWM 时兼作动画帧回退路径

        WM_TIMER 是最低优先级消息，只有用户事件处理完后才触发，
        确保"先处理输入，再渲染"的 Flutter 风格行为；帧定时器触发后立即
        KillTimer，由 UI 根组件按需重新调度。

        仅在存在在途帧请求（``_frame_timer_active``）时回调根组件：
        ``stop_animation_timer`` 之后队列里残留的 WM_TIMER 必须被忽略，
        保证「stop 后不再回调」的帧契约。
        """
        ANIMATION_TIMER_ID = 1
        root = self._root_component
        if wparam == ANIMATION_TIMER_ID:
            user32.KillTimer(self._hwnd, ANIMATION_TIMER_ID)
            if not self._frame_timer_active:
                return
            self._frame_timer_active = False
            if root:
                root.on_animation_timer()
            else:
                user32.InvalidateRect(self._hwnd, None, False)
        elif root:
            root.on_timer(wparam)

    def _notify_frame(self) -> None:
        """帧节拍线程：把一次帧交付投递到 UI 事件循环（线程安全）。

        不再向窗口投递私有消息：经 ``IRootHost.post_frame_callback`` 走
        ``event_loop.post_event``，与输入事件共享同一条优先级队列与唤醒机制。
        """
        root = self._root_component
        if root is not None:
            root.post_frame_callback(self._deliver_frame)

    def _deliver_frame(self) -> None:
        """UI 线程：一次垂直同步帧交付（等价旧帧消息处理）

        语义与 WM_TIMER 帧路径一致（复位帧守卫 + 请求重绘），区别有两点：

        - 投递时刻由 DWM 合成时钟对齐显示器垂直同步，帧间隔稳定；
        - 用 ``UpdateWindow`` 同步出帧：帧交付在事件队列中先于后续输入处理，
          立即绘制可避免本帧被后续消息挤后。

        ``stop_animation_timer`` 之后残留的投递（请求已取消但事件已入队）
        依据 ``_frame_timer_active`` 直接丢弃，保证帧契约。
        """
        if not self._frame_timer_active:
            return
        self._frame_timer_active = False
        root = self._root_component
        if root:
            root.on_animation_timer()
        elif self._hwnd:
            user32.InvalidateRect(self._hwnd, None, False)
        if self._hwnd:
            user32.UpdateWindow(self._hwnd)

    def _on_ime_message(self, msg: int, wparam: int) -> Tuple[bool, Optional[int]]:
        """IME 窗口定位消息的同步处理。

        Returns:
            (handled, result)：handled=False 表示不是 IME 同步消息。
        """
        # WM_IME_SETCONTEXT = 0x0281 - IME 上下文切换
        if msg == 0x0281:
            if wparam:
                self._apply_ime_position_sync()
            return True, None  # 让 DefWindowProc 正确初始化 IME 上下文

        # WM_IME_STARTCOMPOSITION = 0x010D - IME 开始组合（窗口即将显示）
        if msg == 0x010D:
            self._apply_ime_position_sync()
            return True, None  # 继续派发事件给组件

        # WM_IME_COMPOSITION = 0x010F - IME 组合更新（部分 IME 在此重设位置）
        if msg == 0x010F:
            self._apply_ime_position_sync()
            return True, None  # 继续派发事件给组件

        # WM_IME_NOTIFY = 0x0282 - IME 通知事件
        if msg == 0x0282:
            IMN_OPENCANDIDATE = 0x0004
            if wparam == IMN_OPENCANDIDATE:
                self._apply_ime_position_sync()
            return True, 0

        # WM_IME_ENDCOMPOSITION = 0x010E - IME 结束组合
        if msg == 0x010E:
            return True, None  # 继续派发事件给组件

        return False, None

    def _on_dpi_changed(self, wparam: int, lparam: int) -> None:
        """WM_DPICHANGED：应用系统建议矩形并投递 DPI_CHANGED 事件。"""
        # wparam 低字 = 新 x DPI，高字 = 新 y DPI
        new_dpi_x = unsigned_low_word(wparam)
        new_dpi_y = unsigned_high_word(wparam)
        new_dpi = new_dpi_x if new_dpi_x else new_dpi_y
        old_dpi = self._current_dpi or 96
        # lparam 指向建议的新窗口矩形（物理像素）
        suggested = ctypes.cast(lparam, ctypes.POINTER(wintypes.RECT)).contents
        self._in_dpi_change = True
        try:
            user32.SetWindowPos(
                self._hwnd,
                None,
                suggested.left,
                suggested.top,
                suggested.right - suggested.left,
                suggested.bottom - suggested.top,
                SWP_NOZORDER | SWP_NOACTIVATE,
            )
        finally:
            self._in_dpi_change = False
        self._current_dpi = new_dpi
        # DPI 变化后圆角像素半径随缩放变化，重新裁切
        self._apply_window_region()
        width, height = self._client_size_for_dpi(new_dpi)
        event = DpiChangedInputEvent(
            EventType.DPI_CHANGED,
            DpiChangedEvent(
                old_dpi=old_dpi,
                new_dpi=new_dpi,
                scale=new_dpi / 96.0,
                width=width,
                height=height,
            ),
            source=self._hwnd,
        )
        self._post_window_event(event)

    def _client_size_for_dpi(self, dpi: int) -> Tuple[int, int]:
        """按指定系统 DPI 换算当前客户区逻辑尺寸（含自定义缩放）。"""
        rect = wintypes.RECT()
        user32.GetClientRect(self._hwnd, byref(rect))
        scale = (dpi / 96.0) * self._scale_factor
        if scale <= 0:
            scale = 1.0
        return int((rect.right - rect.left) / scale), int((rect.bottom - rect.top) / scale)

    def _cleanup_after_destroy(self) -> None:
        """WM_DESTROY 的窗口级清理（释放原生资源、状态标量、路由注册；幂等）。"""
        self._release_window_resources()
        clock = getattr(self, "_frame_clock", None)
        if clock is not None:
            clock.stop()
            self._frame_clock = None
        self._frame_timer_active = False
        self._file_drop_enabled = False
        self._current_dpi = 96
        self._last_monitor = None
        self._wm._unregister_window(self._hwnd)

    def _post_window_event(self, event):
        """将 Event 投递到窗口的事件循环（异步入队）

        供 _handle_special_message 中需同步处理但又需投递事件的消息使用
        （如 WM_DPICHANGED 已应用建议矩形后通知 UI 重布局）。
        复用 _dispatch_message 中的入队逻辑。
        """
        root = self._root_component
        if root:
            root.dispatch_event(event)

    def _check_monitor_changed(self):
        """检查窗口是否跨屏移动，变化时投递 MONITOR_CHANGED 事件

        在 WM_MOVE / WM_SIZE(SIZE_RESTORED) 中调用。
        首次记录不触发事件，仅初始化 _last_monitor。
        """
        if not self._hwnd:
            return
        hmon = user32.MonitorFromWindow(self._hwnd, MONITOR_DEFAULTTONEAREST)
        if not hmon:
            return
        last = self._last_monitor
        if last is None:
            # 首次记录，不触发事件
            self._last_monitor = hmon
            return
        if hmon != last:
            self._last_monitor = hmon
            event = MonitorChangedInputEvent(
                EventType.MONITOR_CHANGED,
                MonitorChangedEvent(monitor_handle=hmon, reason="window_moved"),
                source=self._hwnd,
            )
            self._post_window_event(event)

    def _mouse_input(
        self,
        event_type: EventType,
        lparam: int,
        *,
        button: Literal["left", "right", "middle"] = "left",
        click_count: int = 1,
    ) -> MouseInputEvent:
        """把鼠标按键消息转为 MouseInputEvent（客户区坐标 → 逻辑像素 + 修饰键）。"""
        x, y = self._client_point_from_lparam(lparam)
        return MouseInputEvent(
            event_type,
            self._modified_mouse_event(x, y, button=button, click_count=click_count),
            source=self._hwnd,
        )

    def _current_key_modifiers(self) -> Tuple[bool, bool, bool]:
        """读取当前修饰键状态（ctrl, shift, alt），供键盘 / 鼠标事件快照使用。"""
        get_key_state = windll.user32.GetKeyState
        ctrl_pressed = (get_key_state(0x11) & 0x8000) != 0  # VK_CONTROL
        shift_pressed = (get_key_state(0x10) & 0x8000) != 0  # VK_SHIFT
        alt_pressed = (get_key_state(0x12) & 0x8000) != 0  # VK_MENU (Alt)
        return ctrl_pressed, shift_pressed, alt_pressed

    def _modified_mouse_event(
        self,
        x: int,
        y: int,
        *,
        button: Literal["left", "right", "middle"] = "left",
        click_count: int = 1,
        wheel_delta: int = 0,
        wheel_delta_horizontal: int = 0,
    ) -> MouseEvent:
        """构造带当前修饰键快照（ctrl / shift / alt）的 MouseEvent。"""
        ctrl_pressed, shift_pressed, alt_pressed = self._current_key_modifiers()
        return MouseEvent(
            x=x,
            y=y,
            button=button,
            click_count=click_count,
            wheel_delta=wheel_delta,
            wheel_delta_horizontal=wheel_delta_horizontal,
            shift=shift_pressed,
            ctrl=ctrl_pressed,
            alt=alt_pressed,
        )

    def _make_key_event(
        self,
        event_type: EventType,
        key_code: int,
        *,
        char: Optional[str] = None,
        repeat: bool = False,
        modifiers: Optional[Tuple[bool, bool, bool]] = None,
    ) -> KeyInputEvent:
        """构造带修饰键快照的 KeyInputEvent（默认读取当前系统状态）。"""
        ctrl_pressed, shift_pressed, alt_pressed = (
            modifiers if modifiers is not None else self._current_key_modifiers()
        )
        return KeyInputEvent(
            event_type,
            KeyEvent(
                key_code=key_code,
                char=char,
                ctrl=ctrl_pressed,
                shift=shift_pressed,
                alt=alt_pressed,
                repeat=repeat,
            ),
            source=self._hwnd,
        )

    def _wheel_input(self, wparam: int, lparam: int, *, horizontal: bool = False) -> MouseInputEvent:
        """把滚轮消息转为 MOUSE_WHEEL 事件（屏幕坐标 → 客户区逻辑像素）。"""
        delta = wheel_delta(wparam)
        x, y = self._screen_point_from_lparam(lparam)
        return MouseInputEvent(
            EventType.MOUSE_WHEEL,
            self._modified_mouse_event(
                x,
                y,
                wheel_delta=0 if horizontal else delta,
                wheel_delta_horizontal=delta if horizontal else 0,
            ),
            source=self._hwnd,
        )

    def _convert_message_to_events(self, msg: int, wparam: int, lparam: int) -> List[Event]:
        """将 Windows 消息转换为事件列表（一条消息可能对应多个 UI 事件）。

        WM_IME_COMPOSITION 的 lParam 可同时置 GCS_COMPSTR / GCS_RESULTSTR，
        需要按「预编辑 → 提交结果」顺序产出一个或多个事件，不能只取其中一个。
        """
        if msg == 0x010F:
            return self._convert_ime_composition(lparam)
        event = self._convert_message_to_event(msg, wparam, lparam)
        return [event] if event is not None else []

    def _convert_ime_composition(self, lparam: int) -> List[Event]:
        """WM_IME_COMPOSITION → IME 事件列表（预编辑先于提交结果）

        回归：lParam 同时带 GCS_COMPSTR 与 GCS_RESULTSTR 时，旧实现先处理
        预编辑并直接返回，同一消息里的最终提交文本被丢弃。
        """
        GCS_COMPSTR = 0x0008  # 组合中字符串
        GCS_RESULTSTR = 0x0800  # 最终结果字符串
        if not self._ime_allowed:
            return []

        himc = windll.imm32.ImmGetContext(self._hwnd)
        if not himc:
            return []

        events: List[Event] = []
        modifiers = self._current_key_modifiers()
        try:
            if lparam & GCS_COMPSTR:
                preedit_text = self._read_ime_string(himc, GCS_COMPSTR)
                events.append(
                    self._make_key_event(
                        EventType.IME_PREEDIT,
                        0,
                        char=preedit_text,
                        modifiers=modifiers,
                    )
                )
            if lparam & GCS_RESULTSTR:
                ime_text = self._read_ime_string(himc, GCS_RESULTSTR)
                if ime_text:
                    events.append(
                        self._make_key_event(
                            EventType.IME_COMPOSITION_END,
                            0,
                            char=ime_text,
                            modifiers=modifiers,
                        )
                    )
        finally:
            windll.imm32.ImmReleaseContext(self._hwnd, himc)
        return events

    @staticmethod
    def _read_ime_string(himc: Any, flag: int) -> str:
        """读取 ImmGetCompositionStringW 指定 flag 的字符串（长度按字节）。"""
        byte_length = windll.imm32.ImmGetCompositionStringW(himc, flag, None, 0)
        if byte_length <= 0:
            return ""
        buffer = ctypes.create_unicode_buffer(byte_length // 2 + 1)
        windll.imm32.ImmGetCompositionStringW(himc, flag, buffer, byte_length)
        return buffer.value

    def _convert_message_to_event(self, msg: int, wparam: int, lparam: int) -> Optional[Event]:
        """将 Windows 消息转换为单个 Event（WM_PAINT 与 WM_DESTROY 的清理在特殊消息路径处理）"""
        # ✅ 获取总缩放比例（系统 DPI * 自定义缩放）
        total_scale = self.get_total_scale()

        #  WM_PAINT = 0x000F - 不转换为 Event，由 window_proc 直接处理
        # 因为 WM_PAINT 必须立即处理并调用 EndPaint，否则 Windows 会不断生成新的 WM_PAINT
        if msg == 0x000F:
            return None  # 不转换为 Event

        # ✅ WM_CLOSE = 0x0010 - 窗口关闭消息（用户点击标题栏X按钮）
        # 转换为 WINDOW_CLOSE 事件，让 Window 层决定如何处理
        elif msg == 0x0010:
            return WindowInputEvent(EventType.WINDOW_CLOSE, WindowEvent(), source=self._hwnd)

        # WM_LBUTTONDOWN = 0x0201
        if msg == 0x0201:
            return self._mouse_input(EventType.MOUSE_DOWN, lparam, button="left")

        # WM_LBUTTONUP = 0x0202
        elif msg == 0x0202:
            return self._mouse_input(EventType.MOUSE_UP, lparam, button="left")

        # WM_LBUTTONDBLCLK = 0x0203
        # ✅ 双击由框架层合成，此处将 DBLCLK 当作第二次 MOUSE_DOWN 处理
        # Windows 双击消息序列：DOWN → UP → DBLCLK → UP
        elif msg == 0x0203:
            return self._mouse_input(EventType.MOUSE_DOWN, lparam, button="left")

        # WM_RBUTTONDOWN = 0x0204 - 鼠标右键按下
        elif msg == 0x0204:
            return self._mouse_input(EventType.MOUSE_DOWN, lparam, button="right")

        # WM_RBUTTONUP = 0x0205 - 鼠标右键释放
        elif msg == 0x0205:
            return self._mouse_input(EventType.MOUSE_UP, lparam, button="right")

        # WM_CONTEXTMENU = 0x007B - 上下文菜单（右键菜单键或Shift+F10）
        elif msg == 0x007B:
            # 键盘唤出：坐标为 (-1, -1)（有符号解码后才可能命中），使用当前光标位置
            if is_negative_one_point(decode_point(lparam)):
                cursor = wintypes.POINT()
                user32.GetCursorPos(byref(cursor))
                pt = cursor
                user32.ScreenToClient(self._hwnd, byref(pt))
                x, y = physical_to_logical(pt.x, pt.y, total_scale)
            else:
                x, y = self._screen_point_from_lparam(lparam)
            return MouseInputEvent(
                EventType.CONTEXT_MENU,
                self._modified_mouse_event(x, y, button="right"),
                source=self._hwnd,
            )

        # WM_MOUSEMOVE = 0x0200
        elif msg == 0x0200:
            x, y = self._client_point_from_lparam(lparam)
            # ✅ 武装 WM_MOUSELEAVE 追踪：鼠标移出客户区时通知 UI 清理悬停状态
            self._arm_mouse_leave_tracking()
            return MouseInputEvent(
                EventType.MOUSE_MOVE,
                self._modified_mouse_event(x, y),
                source=self._hwnd,
            )

        # WM_KEYDOWN = 0x0100
        elif msg == 0x0100:
            # 检测 Shift 和 Ctrl 键状态
            ctrl_pressed, shift_pressed, alt_pressed = self._current_key_modifiers()
            # lParam bit 30：前一条消息该键已按下（自动重复）
            repeat = bool(lparam & 0x40000000)

            # ✅ 使用 ToUnicode 获取按键对应的字符
            char = None
            try:
                # 准备缓冲区
                buf = ctypes.create_unicode_buffer(5)

                # 获取当前键盘状态
                keyboard_state = ctypes.create_string_buffer(256)
                windll.user32.GetKeyboardState(keyboard_state)

                # 调用 ToUnicode 将虚拟键码转换为字符
                result = windll.user32.ToUnicode(
                    ctypes.c_uint(wparam),  # 虚拟键码
                    ctypes.c_uint(lparam >> 16 & 0xFF),  # 扫描码
                    keyboard_state,  # 键盘状态
                    buf,  # 输出缓冲区
                    ctypes.c_int(5),  # 缓冲区大小
                    ctypes.c_uint(0),  # 标志
                )

                if result > 0:
                    char = buf.value
            except Exception:
                # 如果转换失败，char 保持为 None
                pass

            # ✅ 创建键盘事件，包含字符信息
            return self._make_key_event(
                EventType.KEY_DOWN,
                wparam,
                char=char,
                repeat=repeat,
                modifiers=(ctrl_pressed, shift_pressed, alt_pressed),
            )

        # WM_KEYUP = 0x0101
        elif msg == 0x0101:
            return self._make_key_event(EventType.KEY_UP, wparam)

        # WM_CHAR = 0x0102 - 字符输入（包括中文、数字、字母等）
        elif msg == 0x0102:
            # wparam 包含字符的 Unicode 码点
            char_code = wparam

            # 过滤掉控制字符（Backspace=8, Tab=9, Enter=13, Escape=27, Delete=127 等）
            # 只处理可打印字符（>= 32）
            if char_code < 32:
                return None  # 控制字符，不转换为事件

            # 检查是否是 CJK 字符（中文、日文、韩文）
            # CJK 统一汉字：0x4E00-0x9FFF
            # CJK 扩展 A：0x3400-0x4DBF
            # CJK 兼容汉字：0xF900-0xFAFF
            is_cjk = 0x3400 <= char_code <= 0x4DBF or 0x4E00 <= char_code <= 0x9FFF or 0xF900 <= char_code <= 0xFAFF

            # 如果是 CJK 字符，忽略 WM_CHAR，由 IME 完成事件处理
            # 这样可以避免中文输入重复
            if is_cjk:
                return None

            # 创建字符输入事件
            char = chr(char_code)
            return self._make_key_event(EventType.CHAR_INPUT, char_code, char=char)

        # WM_SIZE = 0x0005
        # wparam: SIZE_RESTORED=0, SIZE_MINIMIZED=1, SIZE_MAXIMIZED=2, SIZE_MAXSHOW=4, SIZE_MAXHIDE=6
        # ✅ 修复：物理像素 → 逻辑像素（与鼠标事件坐标保持一致）
        elif msg == 0x0005:
            width_physical, height_physical = decode_size(lparam)
            width = round(width_physical / total_scale)
            height = round(height_physical / total_scale)
            size_type = unsigned_low_word(wparam)
            if size_type == 1:
                return WindowInputEvent(
                    EventType.WINDOW_MINIMIZE, WindowEvent(width=width, height=height), source=self._hwnd
                )
            elif size_type == 2:
                return WindowInputEvent(
                    EventType.WINDOW_MAXIMIZE, WindowEvent(width=width, height=height), source=self._hwnd
                )
            else:
                # SIZE_RESTORED：普通调整大小（或从最大化/最小化恢复）
                # 同步检查跨屏变化
                self._check_monitor_changed()
                return WindowInputEvent(
                    EventType.WINDOW_RESIZE, WindowEvent(width=width, height=height), source=self._hwnd
                )

        # WM_MOVE = 0x0003
        # ✅ 修复：物理像素 → 逻辑像素 + 跨屏检测
        elif msg == 0x0003:
            # 屏幕坐标可能为负（多屏左侧/上方监视器）：必须按有符号 16 位解码
            x_physical, y_physical = decode_point(lparam)
            x = round(x_physical / total_scale)
            y = round(y_physical / total_scale)
            self._check_monitor_changed()
            return WindowInputEvent(EventType.WINDOW_MOVE, WindowEvent(x=x, y=y), source=self._hwnd)

        # WM_MOUSEWHEEL = 0x020A - 鼠标滚轮
        elif msg == 0x020A:
            return self._wheel_input(wparam, lparam)

        # ✅ WM_MOUSEHWHEEL = 0x020E - 水平鼠标滚轮
        elif msg == 0x020E:
            return self._wheel_input(wparam, lparam, horizontal=True)

        # IME 消息 - 支持中文输入法
        # WM_IME_COMPOSITION (0x010F) 需要预编辑 + 提交结果多事件，由
        # _convert_message_to_events → _convert_ime_composition 处理。

        # WM_IME_STARTCOMPOSITION = 0x010D - IME 开始组合
        elif msg == 0x010D:
            return self._make_key_event(EventType.IME_COMPOSITION_START, 0, char="")

        # WM_IME_ENDCOMPOSITION = 0x010E - IME 结束组合
        elif msg == 0x010E:
            return self._make_key_event(EventType.IME_COMPOSITION_END, 0, char="")

        # === WM_DROPFILES - 文件拖放 ===
        elif msg == WM_DROPFILES:
            hdrop = wparam  # HDROP 句柄
            # 查询文件数量（0xFFFFFFFF 表示查询总数）
            file_count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
            files = []
            for i in range(file_count):
                # 先查长度（不含 NULL）
                length = shell32.DragQueryFileW(hdrop, i, None, 0)
                buf = ctypes.create_unicode_buffer(length + 1)
                shell32.DragQueryFileW(hdrop, i, buf, length + 1)
                files.append(buf.value)
            # 查询拖放点（客户区坐标，物理像素）
            pt = wintypes.POINT()
            shell32.DragQueryPoint(hdrop, byref(pt))
            shell32.DragFinish(hdrop)
            # 转逻辑像素
            lx = round(pt.x / total_scale)
            ly = round(pt.y / total_scale)
            return DropFilesInputEvent(
                EventType.DROP_FILES,
                DropFilesEvent(files=files, x=lx, y=ly),
                source=self._hwnd,
            )

        # === WM_ACTIVATEAPP - 应用前后台切换 ===
        elif msg == WM_ACTIVATEAPP:
            # wparam: TRUE = 即将进入前台, FALSE = 即将进入后台
            is_foreground = bool(wparam)
            if is_foreground:
                return WindowInputEvent(EventType.APP_FOREGROUND, WindowEvent(), source=self._hwnd)
            else:
                return WindowInputEvent(EventType.APP_BACKGROUND, WindowEvent(), source=self._hwnd)

        # === WM_ACTIVATE - 窗口激活/失活 ===
        elif msg == WM_ACTIVATE:
            # 低字: WA_INACTIVE=0 / WA_ACTIVE=1 / WA_CLICKACTIVE=2
            activate_state = unsigned_low_word(wparam)
            if activate_state == 0:
                return WindowInputEvent(EventType.WINDOW_BLUR, WindowEvent(), source=self._hwnd)
            else:
                return WindowInputEvent(EventType.WINDOW_FOCUS, WindowEvent(), source=self._hwnd)

        # === WM_DESTROY - 窗口销毁（资源清理已在特殊消息路径完成）===
        elif msg == WM_DESTROY:
            return WindowInputEvent(EventType.WINDOW_DESTROY, WindowEvent(), source=self._hwnd)

        return None
