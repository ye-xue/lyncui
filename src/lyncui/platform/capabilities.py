"""平台后端能力声明（BackendCapabilities）

对齐 SDL 的 ``device_caps`` 思路：后端以显式能力声明表达"哪些能力可用"，
调用方（UI 层 / 应用）可先查询再使用，避免能力缺失时静默走错路径。

语义约定
--------
- **True**：该能力在当前后端/平台上完整可用（原生实现或忠实模拟）。
- **False**：对应 API 的降级契约 —— 查询类 API 返回安全默认值；操作类 API
  返回 False / no-op（不抛异常），必要时写 debug/warning 日志。调用方应先
  查询能力再使用。

两条实现策略（新增部分后端时遵循）：

1. **能模拟的在核心层通用降级**（如主题轮询兜底、纯文本剪贴板兜底）；
2. **不能模拟的定义失败语义**（返回 False / no-op + 日志），不得抛出未文档化
   的异常。

后端必须**显式声明全部字段**（dataclass 无默认值）：新增能力字段会强制每个
后端做出选择，避免"默认可用"的静默假设。

约定：``BackendCapabilities.tray`` 必须与 ``ISystemTray.is_available()`` 一致；
``taskbar_progress`` / ``taskbar_flash`` 必须与 ``IWindow.supports_taskbar_*()``
一致（一致性矩阵断言）。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BackendCapabilities:
    """平台后端能力声明（进程级，不随窗口变化）。

    字段分组对应 ``ISystem`` 子服务与 ``IWindow`` 中平台差异较大的能力。
    """

    # ==================== ISystem 子服务 ====================

    #: 系统托盘图标（显示/隐藏/菜单/激活回调）
    tray: bool
    #: 托盘气泡通知（依赖托盘承载窗口）
    tray_notifications: bool
    #: 剪贴板纯文本
    clipboard_text: bool
    #: 剪贴板图像（BGRA）
    clipboard_image: bool
    #: 剪贴板 HTML 片段
    clipboard_html: bool
    #: 剪贴板文件列表
    clipboard_files: bool
    #: 系统文件/确认对话框
    system_dialogs: bool
    #: 开机自启动注册
    autostart: bool
    #: 全局快捷键（不依赖窗口焦点）
    global_hotkeys: bool
    #: 系统主题查询与变化通知
    system_theme: bool

    # ==================== IWindow ====================

    #: 任务栏进度显示
    taskbar_progress: bool
    #: 任务栏闪烁提醒
    taskbar_flash: bool
    #: 输入法（IME）组合与光标区域
    ime: bool
    #: 文件拖放（DragAcceptFiles / 等价机制）
    drag_drop_files: bool
    #: 标题栏（caption）显示/隐藏控制
    title_bar_control: bool
    #: 系统边框（可缩放粗边框 / 投影 / Aero Snap）显示/隐藏控制，与标题栏正交
    #: （Electron ``thickFrame`` 等价能力；headless 只记录状态）
    frame_control: bool
    #: 无 caption 窗口系统集成：客户区铺满、最大化贴工作区、四边/四角缩放、圆角
    #: （``title_bar=False`` 时由平台消息处理；headless 只记录状态）
    frameless_chrome: bool
    #: 窗口透明度控制
    window_opacity: bool
    #: 多显示器枚举与跨屏移动
    multi_monitor: bool
    #: DPI 变化事件上报（模拟后端可通过测试注入）
    dpi_change_events: bool


__all__ = ["BackendCapabilities"]
