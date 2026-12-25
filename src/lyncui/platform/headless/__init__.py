"""无头（Headless）测试后端

完整实现 ``IGraphicsContext`` / ``IRenderer`` / ``IWindow`` / ``ISystem`` / ``IMessageLoop``
五套平台抽象接口的纯 Python 桩实现，用于在无需启动真实图形窗口、不依赖具体操作系统平台的环境下进行
界面相关的测试。

设计目标：
1. **跨平台可运行**：不依赖 Win32 / Direct2D / X11 / Cocoa，可在 Windows、Linux、macOS、
   CI 容器中运行。配合 ``pytest`` 实现 UI 测试的真正可移植。
2. **可断言渲染输出**：``HeadlessGraphicsContext`` 记录所有绘制调用，测试可通过
   ``texts()`` / ``rects()`` / ``method_count()`` 等查询辅助断言组件渲染结果。
3. **驱动完整生命周期**：``HeadlessRunner`` 镜像 ``Window.run()`` 的 mount + 帧调度 + 事件分发
   流程，但**不**创建真实窗口、**不**进入阻塞消息循环。

模块结构：
- ``context``  — ``HeadlessGraphicsContext`` + ``HeadlessPath``
- ``renderer`` — ``HeadlessRenderer``（IRenderer 桩）+ ``HeadlessLayeredRenderer``
- ``window``   — ``HeadlessWindow``（IWindow 桩）
- ``message_loop`` — ``HeadlessMessageLoop``（IMessageLoop 桩，非阻塞）
- ``system``   — ``HeadlessSystem`` + 子接口桩（ISystem 桩）
- ``runner``   — ``HeadlessRunner``（测试运行器）

覆盖边界：
- 不产生像素输出（只记录逻辑坐标的绘制调用）；
- 分层协议仅模拟状态机，不模拟表面合成 / 脏区局部更新 / 设备丢失；
- DPI 由 runner 传播到 window / renderer / context（逻辑尺寸稳定，物理尺寸变化），
  记录坐标仍为逻辑像素。

用法::

    from lyncui.platform.headless import HeadlessRunner
    from lyncui.ui import Window, Text

    win = Window(title="Test", width=400, height=300, child=Text("Hello"))
    with HeadlessRunner(win) as runner:
        ctx = runner.pump_frame()
        assert "Hello" in ctx.texts()

也可通过 pytest fixtures 使用（见 ``tests/conftest.py`` 中 ``headless_runner`` 与
``headless_window``）。

注意：本子包是测试专用工具，**不**在生产代码中导入。它作为 ``platform/`` 的兄弟子包
存在以遵循"一个平台后端一个文件夹"的约定，并通过 ``from lyncui.platform.headless import ...``
显式导入。当 ``LYNCUI_BACKEND=headless`` 时，``lyncui.platform`` 顶层别名
（``PlatformWindow`` / ``PlatformRenderer`` / ``PlatformSystem``）指向本子包的桩实现；
默认 win32 后端下这些别名保持 Windows 行为不变。
"""

from ..capabilities import BackendCapabilities
from .app_runner import HeadlessAppRunner
from .context import HeadlessGraphicsContext, HeadlessPath
from .message_loop import HeadlessMessageLoop
from .renderer import HeadlessLayeredRenderer, HeadlessRenderer
from .runner import HeadlessRunner
from .system import (
    HeadlessAutostart,
    HeadlessClipboard,
    HeadlessDialogs,
    HeadlessHotkeys,
    HeadlessSystem,
    HeadlessTheme,
    HeadlessTray,
)
from .window import HeadlessWindow


def get_backend_capabilities() -> BackendCapabilities:
    """Headless 后端能力声明。

    桩实现覆盖 API 面并记录调用（``calls``）供测试断言：可模拟的能力全部
    为 True（语义是"支持对应 API 的行为契约（模拟）"，而非"原生集成"）；
    任务栏进度/闪烁在无任务栏环境中无意义，且 ``HeadlessWindow`` 明确返回
    不支持（False），因此声明为 False。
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
        taskbar_progress=False,
        taskbar_flash=False,
        ime=True,
        drag_drop_files=True,
        title_bar_control=True,
        # headless 无原生边框：只记录状态，不声明真实边框控制能力
        frame_control=False,
        frameless_chrome=False,
        window_opacity=True,
        multi_monitor=True,
        dpi_change_events=True,
    )


def shutdown_platform_resources() -> None:
    """Headless 后端进程级资源清理钩子（与 Windows 后端同形，no-op）。

    Headless 不持有原生资源，保留该钩子是为了让 ``lyncui.platform`` 的
    进程级清理路径（``shutdown_system`` → 后端清理钩子）对两套后端统一。
    """


__all__ = [
    "shutdown_platform_resources",
    "get_backend_capabilities",
    "HeadlessGraphicsContext",
    "HeadlessPath",
    "HeadlessMessageLoop",
    "HeadlessRenderer",
    "HeadlessLayeredRenderer",
    "HeadlessWindow",
    "HeadlessSystem",
    "HeadlessTray",
    "HeadlessClipboard",
    "HeadlessDialogs",
    "HeadlessAutostart",
    "HeadlessHotkeys",
    "HeadlessTheme",
    "HeadlessRunner",
    "HeadlessAppRunner",
]
