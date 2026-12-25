"""
Windows 平台实现层（内部，不对外暴露；UI 层通过 platform 包的 Platform* 别名使用）

本包包含 Windows 平台的具体实现：
- system.py：WindowsSystem（ISystem 实现，聚合系统服务子模块 + 委托 WindowManager
  的进程级窗口无关方法：显示器/光标）
- window.py：WindowsWindow（IWindow 实现，构造即建窗，直接调用 Win32 API，
  持有全部每窗口状态）
- message_loop.py：WindowsMessageLoop（IMessageLoop 实现，线程消息循环 +
  隐藏唤醒窗口；进程级单例）
- window_manager.py：WindowsWindowManager（内部助手：窗口类注册、WndProc 路由、
  共享 COM 资源、进程级显示器/光标方法）
- d2d_renderer.py：D2DRenderer（Direct2D DC 渲染器，单层，Win7 兼容）
- dcomp_renderer.py：DCompRenderer（DirectComposition 分层合成渲染器，Win8.1+，
  IRenderer 分层协议实现；按脏层局部重绘，浮层隔离收益见该模块 docstring）
- renderer_factory.py：WindowsRendererFactory（PlatformRenderer 延迟加载工厂；
  按 LYNCUI_RENDERER 选择 dcomp/d2d，默认自动探测 + 失败回退）
- font_fallback.py：Windows 字体回退（DirectWrite 系统字体集）

抽象接口定义在父包 lyncui.platform 中（ISystem / IWindow / IMessageLoop / IRenderer）。
"""

from ..capabilities import BackendCapabilities
from .message_loop import WindowsMessageLoop
from .renderer_factory import WindowsRendererFactory
from .system import WindowsSystem
from .window import WindowsWindow, shutdown_window_manager
from .window_manager import WindowsWindowManager


def get_backend_capabilities() -> BackendCapabilities:
    """Windows 后端能力声明（全部为原生实现）。

    一致性约束：``tray`` 与 ``ISystemTray.is_available()`` 一致；
    ``taskbar_progress`` / ``taskbar_flash`` 与 IWindow 的
    ``supports_taskbar_*()`` 一致（见 tests/platform/conformance）。
    """
    return BackendCapabilities(
        tray=True,
        tray_notifications=True,
        clipboard_text=True,
        clipboard_image=True,
        clipboard_html=True,
        clipboard_files=True,
        system_dialogs=True,
        autostart=True,
        global_hotkeys=True,
        system_theme=True,
        taskbar_progress=True,
        taskbar_flash=True,
        ime=True,
        drag_drop_files=True,
        title_bar_control=True,
        frame_control=True,
        frameless_chrome=True,
        window_opacity=True,
        multi_monitor=True,
        dpi_change_events=True,
    )


__all__ = [
    "WindowsSystem",
    "WindowsWindow",
    "WindowsWindowManager",
    "WindowsMessageLoop",
    "WindowsRendererFactory",
    "shutdown_window_manager",
    "get_backend_capabilities",
]
