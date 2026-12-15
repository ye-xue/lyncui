"""
平台抽象层
支持不同操作系统的后端实现
提供四大核心能力的抽象接口：
1. 系统服务 (ISystem)：进程级单例，组合系统服务子模块（托盘/剪贴板/对话框/
   自启动/热键/主题）与进程级窗口无关方法（显示器枚举/全局光标/全局鼠标）
2. 每窗口抽象 (IWindow)：绑定具体窗口句柄，方法无需传 hwnd
3. 消息循环 (IMessageLoop)：进程/主线程级，负责阻塞获取、唤醒与非阻塞排空
   平台消息；由 get_message_loop() 提供进程内单例
4. 渲染系统 (IRenderer/IGraphicsContext)：Windows Direct2D 硬件加速 / headless 桩

目录结构：
- 本目录（platform/）：平台无关的抽象接口与数据类型
    - system.py / window.py / message_loop.py / rendering.py
- windows/ 子包：Windows 平台的具体实现（内部，不对外暴露）
    - system.py（WindowsSystem）、window.py（WindowsWindow）、
      message_loop.py（WindowsMessageLoop）、
      window_manager.py（WindowsWindowManager）、renderer_factory.py（PlatformRenderer 工厂）、
      d2d_renderer.py、font_fallback.py

Windows 后端（多窗口：每窗口 WindowsWindow + 进程级 hwnd 路由）：
- WindowsWindow 实现 IWindow：构造即建窗，直接调用 Win32 API，持有全部每窗口
  状态（标量属性）。UI 层通过 PlatformWindow 别名使用。
- WindowsWindowManager 为内部助手：窗口类注册、WndProc 路由（hwnd→WindowsWindow）、
  共享 COM 资源、进程级显示器/光标方法。不对外暴露。
- WindowsMessageLoop 实现 IMessageLoop：线程消息循环 + 隐藏唤醒窗口；
  UI 层通过 ``get_message_loop()`` 获取进程内单例。
- WindowsSystem 实现 ISystem：聚合系统服务子模块 + 委托 WindowsWindowManager 的
  进程级窗口无关方法。
- **多窗口**：App 持有唯一 EventLoop / 线程级消息循环；WindowsWindowManager
  通过 hwnd 路由表支持多 HWND，D2D 工厂按 renderer 引用计数共享。

UI 层仅依赖 PlatformWindow / PlatformSystem / PlatformRenderer 三个别名，
以及 ``get_message_loop()`` 返回的 ``IMessageLoop``。
Windows 渲染后端基于 Direct2D 硬件加速，含两个渲染器实现（由渲染器工厂选择）：
- DCompRenderer：DirectComposition 分层合成（Win8.1+），支持 ``IRenderer`` 分层
  协议，按脏层局部重绘（浮层隔离）；
- D2DRenderer：DC Render Target 单层渲染（Win7 兼容回退）。

后端选择（**首次解析**时按候选链选择，导入期不再解析）：
- 默认：win32 候选链为 ``["windows"]``；非 win32 无默认候选，首次解析抛
  NotImplementedError（提示设置 ``TINY_GUI_BACKEND=headless``）。
- 显式选择：``TINY_GUI_BACKEND`` 支持单个后端名或逗号分隔候选链
  （如 ``windows,headless``），从左到右尝试直到成功；未知名字立即 ValueError。
  ``auto`` 或未设置等价于按平台默认候选。
- ``PlatformWindow`` / ``PlatformSystem`` / ``PlatformRenderer`` 通过模块级
  ``__getattr__`` 惰性解析（PEP 562）：``import tiny_gui`` 不触发后端选择，
  首次实际使用（构造 Window / get_system / get_message_loop / 访问别名）才解析。
- ``get_platform_backend()`` 查询当前后端名（触发解析）；
  ``list_platform_backends()`` 列出当前平台可用后端。
- 配置读取统一走 ``platform/hints.py``（程序化覆盖 > 环境变量）。

Windows 渲染器选择（``TINY_GUI_RENDERER``，创建首个渲染器时读取）：
- 默认 auto：Win8.1+ 且 DComp 设备探测成功 → DCompRenderer，否则回退 D2DRenderer；
- ``dcomp``：强制分层渲染（不可用时显式报错）；``d2d``：强制 DC 渲染器。

事件处理通过组件的 handle_event() 方法直接实现冒泡机制，无需全局事件管理器。
Windows 消息由 WindowsWindow 转换为事件对象，经 ``IRootHost.dispatch_event()``
投递到 UI 事件循环。
"""

import sys
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..core.events import (
    CustomEvent,
    DpiChangedEvent,
    DpiChangedInputEvent,
    DragEvent,
    DragInputEvent,
    DropFilesEvent,
    DropFilesInputEvent,
    Event,
    EventType,
    KeyEvent,
    KeyInputEvent,
    MonitorChangedEvent,
    MonitorChangedInputEvent,
    MouseEvent,
    MouseInputEvent,
    PaintEvent,
    WindowEvent,
    WindowInputEvent,
)
from ..core.logger import logger
from .capabilities import BackendCapabilities
from .hints import BACKEND as BACKEND_HINT
from .hints import get_normalized_hint
from .keys import HotkeyModifiers, Key
from .message_loop import IMessageLoop
from .rendering import BASE_LAYER, IGraphicsContext, IRenderer
from .system import (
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
from .window import (
    CursorType,
    IRootHost,
    IWindow,
    MonitorInfo,
    TaskbarProgressState,
    WindowSpec,
    WindowState,
)

# ==================== 后端注册与惰性解析 ====================
# 后端选择在**首次解析**时进行（get_platform_backend / 别名访问 / get_system /
# get_message_loop），而不是 import 时：
# - import tiny_gui 在所有平台都成功，纯逻辑模块（core/theme/组件定义）始终可用；
# - 首个真正的平台使用才要求后端可用，失败信息列出候选与可用后端。
#
# 选择规则（对齐 SDL 的候选链 + 强制覆盖思路）：
# - TINY_GUI_BACKEND 未设置或 auto：按平台默认候选（win32 → windows）
# - 显式值：逗号分隔候选链，从左到右尝试；平台不匹配/加载失败则尝试下一个
# - 未知名字：ValueError（快速暴露拼写错误）
# - 全部候选失败：NotImplementedError，错误信息包含各候选失败原因


class _BackendSpec:
    """后端注册信息（名字 / 支持平台 / 说明）。

    platforms 为 None 表示任意平台可用（如 headless）。
    """

    __slots__ = ("name", "platforms", "description")

    def __init__(self, name: str, platforms: Optional[Tuple[str, ...]], description: str):
        self.name = name
        self.platforms = platforms
        self.description = description


class _BackendBundle:
    """一个已解析后端的实现集合（三个别名 + 消息循环工厂 + 能力声明 + 进程清理钩子）。"""

    __slots__ = ("window", "system", "renderer", "message_loop", "capabilities", "shutdown")

    def __init__(
        self,
        window: Callable[..., Any],
        system: Callable[[], ISystem],
        renderer: Callable[..., Any],
        message_loop: Callable[[], IMessageLoop],
        capabilities: Callable[[], BackendCapabilities],
        shutdown: Callable[[], None],
    ):
        self.window = window
        self.system = system
        self.renderer = renderer
        self.message_loop = message_loop
        self.capabilities = capabilities
        self.shutdown = shutdown


_BACKEND_SPECS: Dict[str, _BackendSpec] = {
    "windows": _BackendSpec("windows", ("win32",), "Win32 + Direct2D/DComp"),
    "headless": _BackendSpec("headless", None, "纯 Python 桩（测试/CI）"),
}

_ALIAS_NAMES = ("PlatformWindow", "PlatformSystem", "PlatformRenderer")

_system_instance: Optional[ISystem] = None
_message_loop_instance: Optional[IMessageLoop] = None
_resolved_backend: Optional[str] = None
_bundle: Optional[_BackendBundle] = None


def _default_backend_candidates() -> List[str]:
    """当前平台的默认后端候选链（无默认候选时返回空列表）。"""
    return ["windows"] if sys.platform == "win32" else []


def _requested_backend_candidates() -> List[str]:
    """解析 TINY_GUI_BACKEND 为候选链（含未知名字校验）。"""
    raw = get_normalized_hint(BACKEND_HINT)
    if not raw or raw == "auto":
        return _default_backend_candidates()

    names = [part.strip() for part in raw.split(",") if part.strip()]
    if not names:
        raise ValueError(
            f"Unknown TINY_GUI_BACKEND: {raw!r} (expected 'auto' or comma-separated backends: "
            f"{', '.join(sorted(_BACKEND_SPECS))})"
        )
    for name in names:
        if name not in _BACKEND_SPECS:
            available = ", ".join(sorted(_BACKEND_SPECS))
            raise ValueError(
                f"Unknown TINY_GUI_BACKEND: {name!r} "
                f"(expected 'auto' or comma-separated backends: {available})"
            )
    return names


def _load_backend(name: str) -> _BackendBundle:
    """按名字导入后端实现集合（延迟导入，避免导入期副作用）。"""
    if name == "headless":
        from .headless import (
            HeadlessMessageLoop,
            HeadlessRenderer,
            HeadlessSystem,
            HeadlessWindow,
            get_backend_capabilities,
            shutdown_platform_resources,
        )

        return _BackendBundle(
            HeadlessWindow,
            HeadlessSystem,
            HeadlessRenderer,
            HeadlessMessageLoop,
            get_backend_capabilities,
            shutdown_platform_resources,
        )
    if name == "windows":
        from .windows import (
            WindowsMessageLoop,
            WindowsRendererFactory,
            WindowsSystem,
            WindowsWindow,
            get_backend_capabilities,
            shutdown_window_manager,
        )

        return _BackendBundle(
            WindowsWindow,
            WindowsSystem,
            WindowsRendererFactory,
            WindowsMessageLoop,
            get_backend_capabilities,
            shutdown_window_manager,
        )
    # _requested_backend_candidates() 已校验名字，此处仅防御性兜底
    raise ValueError(f"Unknown platform backend: {name!r}")


def _resolve_backend() -> _BackendBundle:
    """解析并缓存当前后端（候选链从左到右尝试，首次成功后固定）。"""
    global _resolved_backend, _bundle
    if _bundle is not None:
        return _bundle

    candidates = _requested_backend_candidates()
    if not candidates:
        raise NotImplementedError(
            f"Platform {sys.platform} is not supported yet. "
            "Set TINY_GUI_BACKEND=headless for the headless test backend."
        )

    reasons: List[str] = []
    last_error: Optional[BaseException] = None
    for name in candidates:
        spec = _BACKEND_SPECS[name]
        if spec.platforms is not None and sys.platform not in spec.platforms:
            reasons.append(
                f"{name}: only available on {', '.join(spec.platforms)} (current: {sys.platform})"
            )
            continue
        try:
            bundle = _load_backend(name)
        except Exception as exc:  # 候选链容错：当前候选加载失败则继续尝试下一个
            last_error = exc
            reasons.append(f"{name}: {exc}")
            logger.warning("Platform backend %r failed to load: %s", name, exc)
            continue

        _resolved_backend = name
        _bundle = bundle
        logger.info("Platform backend resolved: %s", name)
        return bundle

    # 单候选强制模式：保留原始异常（便于定位真实加载错误）
    if last_error is not None and len(candidates) == 1:
        raise last_error

    detail = "; ".join(reasons) if reasons else "no candidates"
    available = ", ".join(list_platform_backends()) or "none"
    raise NotImplementedError(
        f"Failed to resolve platform backend from candidates {candidates!r}: {detail}. "
        f"Available backends on {sys.platform}: {available}."
    )


def get_platform_backend() -> str:
    """返回当前平台后端名（'windows' 或 'headless'）。

    首次调用触发后端解析（此后保持不变）。
    """
    _resolve_backend()
    assert _resolved_backend is not None
    return _resolved_backend


def list_platform_backends() -> List[str]:
    """列出当前平台可用（已接入）的后端名。

    含显式可选后端（如 headless 在任意平台可用）。
    """
    return [
        name
        for name, spec in _BACKEND_SPECS.items()
        if spec.platforms is None or sys.platform in spec.platforms
    ]


def get_capabilities() -> BackendCapabilities:
    """返回当前后端的能力声明（首次调用触发后端解析）。

    能力声明表达"哪些能力完整可用"；False 表示对应 API 的降级契约
    （查询返回安全默认值 / 操作返回 False / no-op，不抛异常）。
    见 ``platform/capabilities.py``。
    """
    return _resolve_backend().capabilities()


def __getattr__(name: str) -> Any:
    """PEP 562：三个平台别名惰性解析，导入 tiny_gui 不触发后端选择。"""
    if name in _ALIAS_NAMES:
        bundle = _resolve_backend()
        return {
            "PlatformWindow": bundle.window,
            "PlatformSystem": bundle.system,
            "PlatformRenderer": bundle.renderer,
        }[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> List[str]:
    return sorted(set(globals()) | set(_ALIAS_NAMES))


# ==================== System 全局单例工厂 ====================


def get_system() -> "ISystem":
    """获取全局 system 单例（懒初始化）

    合并 ISystem 的全部子模块（托盘/剪贴板/对话框/自启动/热键/主题）
    与进程级窗口无关方法（显示器枚举/全局光标/全局鼠标）。

    首次调用时触发后端解析并以默认参数自动创建。托盘为按需配置的可视化资源，
    调用方在需要时通过 system.tray.init(...) 配置参数后再 show()。

    Returns:
        全局 system 单例
    """
    global _system_instance
    if _system_instance is None:
        _system_instance = _resolve_backend().system()
        logger.info("Global system instance auto-initialized")
    assert _system_instance is not None
    return _system_instance


def try_get_system() -> Optional["ISystem"]:
    """返回已初始化的全局 system 单例；未初始化时返回 None（不触发后端解析）。

    供 UI 层读取系统偏好（如「减少动态效果」）时使用：调用方不希望一个查询就
    拉起整个平台后端（创建托盘 / 隐藏窗口 / COM 等）。
    """
    return _system_instance


def get_message_loop() -> IMessageLoop:
    """获取当前后端的平台消息循环（进程内单例，绑定 UI 线程）

    消息循环不再属于某个 ``IWindow``：Windows 使用线程消息队列，
    macOS/Linux 使用各自的主线程事件循环。首次调用触发后端解析。

    Returns:
        ``IMessageLoop`` 实现实例
    """
    global _message_loop_instance
    if _message_loop_instance is None:
        _message_loop_instance = _resolve_backend().message_loop()
        logger.info("Global message loop auto-initialized")
    return _message_loop_instance


def shutdown_system():
    """清理全局 system 单例与平台消息循环（程序退出时调用）

    会调用 system.cleanup()，移除托盘图标、销毁隐藏窗口等；随后关闭
    消息循环并释放后端进程级共享资源。
    自启动注册表项不会被清理，如需移除请显式调用 disable_autostart()。
    """
    global _system_instance, _message_loop_instance
    if _system_instance is not None:
        _system_instance.cleanup()
        _system_instance = None
        logger.info("Global system instance shutdown")

    if _message_loop_instance is not None:
        _message_loop_instance.close()
        _message_loop_instance = None
        logger.info("Global message loop shutdown")

    # 后端进程级共享资源（如 Windows 任务栏 COM）在应用退出时释放一次。
    # 仅当后端已解析时调用（惰性解析：未使用平台能力的进程无需触发后端加载）。
    if _bundle is not None:
        _bundle.shutdown()


__all__ = [
    "IWindow",
    "IRootHost",
    "IMessageLoop",
    "ISystem",
    "ISystemTray",
    "IClipboard",
    "ISystemDialogs",
    "IAutostart",
    "IHotkeys",
    "ISystemTheme",
    "TrayMenuItem",
    "NotificationIcon",
    "ActivationReason",
    "ClipboardData",
    "HotkeySpec",
    "Key",
    "HotkeyModifiers",
    "SystemThemeEvent",
    "SystemThemeInfo",
    "CursorType",
    "IRenderer",
    "IGraphicsContext",
    "BASE_LAYER",
    "MonitorInfo",
    "WindowState",
    "WindowSpec",
    "Event",
    "MouseEvent",
    "KeyEvent",
    "WindowEvent",
    "EventType",
    "MouseInputEvent",
    "KeyInputEvent",
    "WindowInputEvent",
    "PaintEvent",
    "CustomEvent",
    "DropFilesEvent",
    "DropFilesInputEvent",
    "DragEvent",
    "DragInputEvent",
    "DpiChangedEvent",
    "DpiChangedInputEvent",
    "MonitorChangedEvent",
    "MonitorChangedInputEvent",
    "PlatformWindow",
    "PlatformSystem",
    "PlatformRenderer",
    "BackendCapabilities",
    "get_platform_backend",
    "list_platform_backends",
    "get_capabilities",
    "get_system",
    "try_get_system",
    "get_message_loop",
    "shutdown_system",
]
