"""
每窗口的平台抽象接口

IWindow 是绑定到具体窗口句柄的抽象接口。每个实例都对应一个具体窗口，
方法中不再需要传入 window_handle 参数。消息循环是线程/进程级资源，
由 ``IMessageLoop``（``get_message_loop()``）提供，不属于 IWindow。

本模块同时定义窗口相关的平台无关数据类型：
- CursorType：鼠标光标形状枚举（IWindow.set_cursor 的参数类型）
- TaskbarProgressState：任务栏进度状态枚举
- MonitorInfo：显示器信息
- WindowState：窗口状态快照（用于持久化）

窗口无关的进程级方法（显示器枚举/全局光标/全局鼠标）由 ISystem 提供。

对应的 Windows 平台实现见 windows/window.py：WindowsWindow 直接调用 Win32 API，
持有全部每窗口状态；WindowsWindowManager 仅作内部助手（窗口类注册/WndProc 路由/
共享 COM），不对外暴露。
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, List, Optional

from ..core import Rect
from ..core.events import Event, ImePurpose

# ==================== 窗口相关数据类型 ====================


class CursorType(Enum):
    """鼠标光标类型枚举

    用于在组件中设置不同的鼠标光标形状，提升用户体验。
    作为 IWindow.set_cursor 的参数类型。
    """

    # 基本光标
    ARROW = "arrow"  # 箭头（默认）
    IBEAM = "ibeam"  # 文本输入（I型光标）
    HAND = "hand"  # 手型（链接/按钮）
    WAIT = "wait"  # 等待（沙漏/转圈）
    CROSS = "cross"  # 十字光标
    NO = "no"  # 禁止（圆圈斜杠）

    # 调整大小光标
    SIZE_NS = "size_ns"  # 南北调整大小（垂直）
    SIZE_WE = "size_we"  # 东西调整大小（水平）
    SIZE_NWSE = "size_nwse"  # 西北-东南调整大小（对角线）
    SIZE_NESW = "size_nesw"  # 东北-西南调整大小（对角线）

    # 移动光标
    MOVE = "move"  # 移动（四向箭头）

    def __str__(self):
        return self.value


class TaskbarProgressState(Enum):
    """任务栏进度状态"""

    NONE = 0  # 无进度（清除显示）
    NORMAL = 1  # 正常（绿色）
    PAUSED = 2  # 暂停（黄色）
    ERROR = 3  # 错误（红色）
    INDETERMINATE = 4  # 不确定（滚动动画）


@dataclass
class MonitorInfo:
    """显示器信息（值类型）

    所有坐标和尺寸均为物理像素。调用方需要时自行除以 dpi_scale 转换为逻辑像素。

    显示器标识（跨平台契约）：
    - ``id``：不透明显示器 ID（跨平台传递/比较用；0 表示无效）。
    - ``handle``：平台逃逸口（Windows: HMONITOR；headless: 合成整数），
      跨平台代码不得依赖其类型与数值。
    """

    handle: Any                # 平台句柄（逃逸口：HMONITOR / 合成整数）
    id: int                    # 不透明显示器 ID（跨平台契约；0 无效）
    name: str                  # 设备名，如 \\.\DISPLAY1
    is_primary: bool           # 是否主显示器
    work_rect: Rect            # 工作区（不含任务栏），物理像素
    monitor_rect: Rect         # 完整屏幕矩形，物理像素
    dpi_scale: float = 1.0     # DPI 缩放比（1.0 = 96 DPI）
    refresh_rate: int = 60     # 刷新率（Hz）


@dataclass
class WindowState:
    """窗口状态快照（用于持久化）

    show_state 取值参考 Win32 ShowWindow：SW_RESTORE=1, SW_MINIMIZE=6, SW_MAXIMIZE=3。
    """

    x: int
    y: int
    width: int
    height: int
    show_state: int = 1        # SW_RESTORE=1, SW_MINIMIZE=6, SW_MAXIMIZE=3
    flags: int = 0             # 平台特定标志位（Win32 WINDOWPLACEMENT.flags）


@dataclass(frozen=True)
class WindowSpec:
    """窗口创建规格（不可变值类型）。

    ``Window.open()`` 在构造平台窗口时一次性传入，平台在 ``CreateWindowExW``
    阶段应用标题 / 逻辑尺寸 / 位置 / 图标与窗口装饰（标题栏、系统边框、
    圆角），避免创建后再逐个 setter 修改造成的闪现与冗余重排。

    ``width`` / ``height`` 为逻辑像素的客户区尺寸，平台按系统 DPI 与
    ``scale_factor`` 换算为物理像素；``x`` / ``y`` 为逻辑像素的窗口左上角
    屏幕坐标，两者都提供时生效，否则使用平台默认位置（与历史行为一致）。
    ``corner_radius`` 为逻辑像素。``scale_factor`` 为自定义缩放因子
    （默认 1.0），与系统 DPI 相乘后用于逻辑像素 ↔ 物理像素换算。
    """

    title: str
    width: int
    height: int
    x: Optional[int] = None
    y: Optional[int] = None
    icon_path: Optional[str] = None
    title_bar: bool = True
    frame: bool = True
    corner_radius: float = 0.0
    scale_factor: float = 1.0


class IRootHost(ABC):
    """UI 根组件（Window）暴露给平台层的窄接口

    平台层只通过这些方法驱动 UI，不触碰任何 UI 私有状态
    （如 ``_frame_scheduled`` / ``_on_paint`` / ``_on_timer``）：

    - 平台事件投递：``dispatch_event``
    - 绘制请求（WM_PAINT）：``on_paint_requested``
    - 动画帧定时器（模拟 VSync）：``on_animation_timer``
    - 帧节拍线程投递（线程安全）：``post_frame_callback``
    - 通用定时器：``on_timer``
    - 鼠标离开客户区（WM_MOUSELEAVE）：``on_pointer_leave``
    - 鼠标捕获被系统夺走（WM_CAPTURECHANGED）：``on_capture_lost``

    由 ``ui.window.Window`` 实现；headless 及其他后端通过同一接口接入。
    """

    @abstractmethod
    def dispatch_event(self, event: Event) -> None:
        """将平台事件投递到 UI 事件循环（异步处理）

        平台层只负责消息转换与投递；事件与组件事件的先后顺序由 UI 层的
        单一事件队列保证。实现不得直接调用 ``handle_event``。
        """
        pass

    @abstractmethod
    def on_paint_requested(self, hwnd: Any) -> None:
        """请求立即绘制（平台绘制消息的同步路径）"""
        pass

    @abstractmethod
    def on_animation_timer(self) -> None:
        """一帧垂直同步到达（每个 vsync 最多一次，UI 线程）

        实现应复位帧调度标志并请求重绘；重复调用必须幂等。
        """
        pass

    @abstractmethod
    def post_frame_callback(self, callback: Callable[[], None]) -> None:
        """线程安全：把一次帧交付回调投递到 UI 事件循环（帧节拍线程调用）

        实现不得在调用线程直接执行 callback；应在 UI 线程按投递顺序执行。
        帧节拍器用它在垂直同步时刻唤醒消息循环（等价 ``event_loop.post_event``）。
        """
        pass

    @abstractmethod
    def on_timer(self, timer_id: int) -> None:
        """通用定时器到达（转发给组件树）"""
        pass

    @abstractmethod
    def on_pointer_leave(self) -> None:
        """鼠标离开窗口客户区（WM_MOUSELEAVE）"""
        pass

    @abstractmethod
    def on_capture_lost(self) -> None:
        """鼠标捕获被系统夺走（WM_CAPTURECHANGED）"""
        pass


class IWindow(ABC):
    """每窗口的平台抽象接口

    实例在构造时已绑定窗口句柄，方法中不再需要 window_handle 参数。
    对应原 IWindowManager 中带 window_handle/hwnd 参数的每窗口方法（已移除，
    由 IWindow 接管）。窗口销毁由 ``destroy()`` 完成；消息循环退出由
    ``IMessageLoop.stop()`` 负责，二者不属于同一生命周期。
    """

    @property
    @abstractmethod
    def handle(self) -> Any:
        """返回窗口句柄（平台特定类型）"""
        pass

    # === 窗口生命周期 ===

    @abstractmethod
    def show(self):
        """显示窗口"""
        pass

    def show_after_first_paint(self):
        """显示窗口；支持的后端延迟到首帧绘制完成后再真正显示。

        默认实现直接调用 ``show()``。``Window.open()`` 在创建路径优先调用
        本方法，成功完成首帧后再把窗口呈现给用户，避免空白窗口闪现。
        """
        self.show()

    @abstractmethod
    def hide(self):
        """隐藏窗口"""
        pass

    @abstractmethod
    def destroy(self):
        """销毁窗口"""
        pass

    @abstractmethod
    def register_root_component(self, component: IRootHost):
        """注册窗口的根组件

        平台层在收到需要分发给根组件的事件（鼠标、键盘、绘制等）时，
        通过此映射找到对应的根组件并调用其事件处理方法。

        Args:
            component: 根组件（实现 ``IRootHost``，通常是 Window 对象）
        """
        pass

    # === 标题/位置/尺寸 ===

    @abstractmethod
    def set_title(self, title: str):
        """设置窗口标题

        Args:
            title: 新标题
        """
        pass

    @abstractmethod
    def get_title(self) -> str:
        """获取窗口标题

        Returns:
            窗口标题
        """
        pass

    @abstractmethod
    def set_position(self, x: int, y: int):
        """设置窗口位置

        Args:
            x: X坐标（逻辑像素，屏幕坐标；平台负责 DPI 换算）
            y: Y坐标（逻辑像素，屏幕坐标；平台负责 DPI 换算）
        """
        pass

    @abstractmethod
    def set_size(self, width: int, height: int):
        """设置窗口客户区大小

        Args:
            width: 客户区宽度（逻辑像素；平台负责 DPI / 自定义缩放换算）
            height: 客户区高度（逻辑像素；平台负责 DPI / 自定义缩放换算）
        """
        pass

    @abstractmethod
    def get_position(self) -> tuple:
        """获取窗口位置

        Returns:
            (x, y) 元组，窗口左上角屏幕坐标（逻辑像素）
        """
        pass

    @abstractmethod
    def get_size(self) -> tuple:
        """获取窗口客户区大小

        Returns:
            (width, height) 元组，表示客户区的物理像素宽度和高度
        """
        pass

    @abstractmethod
    def set_bounds(self, x: int, y: int, width: int, height: int):
        """同时设置窗口位置和客户区大小

        Args:
            x: 窗口左上角 X 坐标（逻辑像素，屏幕坐标）
            y: 窗口左上角 Y 坐标（逻辑像素，屏幕坐标）
            width: 客户区宽度（逻辑像素）
            height: 客户区高度（逻辑像素）
        """
        pass

    @abstractmethod
    def get_client_rect(self) -> Rect:
        """获取客户区矩形（逻辑像素）

        Returns:
            客户区矩形
        """
        pass

    # === 绘制 ===

    @abstractmethod
    def invalidate_rect(self, rect: Optional[Rect] = None):
        """使区域无效，触发重绘

        Args:
            rect: 需要重绘的区域，None表示整个窗口
        """
        pass

    @abstractmethod
    def update(self):
        """强制立即更新窗口（发送 WM_PAINT 并等待完成）

        用于在布局变化后立即刷新，确保后续输入事件能命中正确的组件边界。
        """
        pass

    @abstractmethod
    def schedule_repaint(self):
        """调度下一帧（对齐 Flutter ``scheduleFrame``）

        **契约**（各平台后端实现必须满足）：

        1. 不立即绘制：向平台请求下一个垂直同步，vsync 到达后才驱动一帧；
        2. 每个垂直同步最多回调一次 ``IRootHost.on_animation_timer()``（UI 线程）；
        3. 无帧请求时不得保持唤醒（空闲零 CPU，不空转）；
        4. ``stop_animation_timer()`` 之后不得再回调。

        平台映射（参考实现）：Windows 用 ``core.frame_clock.FrameClock`` 驱动节拍，
        平台只提供 ``wait_vsync``（``DwmFlush``）与经 ``IRootHost.post_frame_callback``
        的投递钩子（不可用时回退 ``SetTimer``）；macOS 可用 ``CVDisplayLink`` /
        ``CADisplayLink``；Linux 可用 Wayland ``wl_surface.frame`` 回调或 X11
        Present 的 vblank 通知；浏览器/嵌入式宿主可用 ``requestAnimationFrame``
        等价机制。新平台接入只需实现 ``wait_vsync`` 钩子（≤ 30 行）。
        """
        pass

    @abstractmethod
    def stop_animation_timer(self):
        """停止帧调度（动画结束时调用，对齐 Flutter 取消 ``scheduleFrame``）

        必须撤销尚未投递的帧请求；已投递的帧由实现忽略或幂等处理，
        此后不得再调用 ``IRootHost.on_animation_timer()``。
        """
        pass

    # === DPI/缩放 ===

    @abstractmethod
    def get_dpi_scale(self) -> float:
        """获取系统 DPI 缩放比例（不含自定义缩放因子）

        用于逻辑像素 ↔ 物理像素 之间的转换：
            physical = logical * dpi_scale * custom_scale

        Returns:
            DPI 缩放比例（1.0 = 96 DPI, 1.25 = 120 DPI, 1.5 = 144 DPI, 2.0 = 192 DPI）
        """
        pass

    @abstractmethod
    def get_monitor_refresh_rate(self) -> int:
        """获取窗口所在显示器的刷新率(Hz)

        用于计算动画帧间隔，适配不同刷新率的显示器。
        60Hz→16ms, 120Hz→8ms, 144Hz→7ms

        Returns:
            刷新率(Hz)，如60, 120, 144等
        """
        pass

    @abstractmethod
    def set_scale_factor(self, scale: float):
        """设置自定义缩放因子

        Args:
            scale: 缩放比例，1.0 为原始大小，>1.0 放大，<1.0 缩小

        Note:
            - 此方法由 Window 调用，用于通知平台层缩放比例变化
            - 平台层应使用此缩放比例进行 物理像素→逻辑像素 的转换
        """
        pass

    @abstractmethod
    def get_scale_factor(self) -> float:
        """获取自定义缩放因子

        Returns:
            缩放比例，默认 1.0
        """
        pass

    # === IME ===

    @abstractmethod
    def set_ime_cursor_area(self, x: float, y: float, width: float, height: float):
        """设置 IME 光标区域，与 winit 的 set_ime_cursor_area 接口保持一致

        Args:
            x: 光标区域左上角 x（客户区坐标，逻辑像素）
            y: 光标区域左上角 y（客户区坐标，逻辑像素）
            width: 光标区域宽度（逻辑像素）
            height: 光标区域高度（逻辑像素）
        """
        pass

    @abstractmethod
    def set_ime_allowed(self, allowed: bool):
        """启用或禁用 IME 输入，与 winit 的 set_ime_allowed 接口保持一致

        Args:
            allowed: True 启用 IME，False 禁用 IME
        """
        pass

    @abstractmethod
    def set_ime_purpose(self, purpose: ImePurpose):
        """设置 IME 输入目的，与 winit 的 set_ime_purpose 接口保持一致

        Args:
            purpose: IME 输入目的（NORMAL / PASSWORD / TERMINAL）
        """
        pass

    # === 窗口状态 ===

    @abstractmethod
    def minimize(self):
        """最小化窗口"""
        pass

    @abstractmethod
    def maximize(self):
        """最大化窗口"""
        pass

    @abstractmethod
    def restore(self):
        """恢复窗口（从最小化/最大化状态恢复）"""
        pass

    @abstractmethod
    def is_visible(self) -> bool:
        """检查窗口是否可见

        Returns:
            如果窗口可见返回 True，否则返回 False
        """
        pass

    @abstractmethod
    def is_minimized(self) -> bool:
        """检查窗口是否最小化

        Returns:
            如果窗口最小化返回 True，否则返回 False
        """
        pass

    @abstractmethod
    def is_maximized(self) -> bool:
        """检查窗口是否最大化

        Returns:
            如果窗口最大化返回 True，否则返回 False
        """
        pass

    @abstractmethod
    def enter_fullscreen(self):
        """进入全屏模式"""
        pass

    @abstractmethod
    def exit_fullscreen(self):
        """退出全屏模式"""
        pass

    @abstractmethod
    def is_fullscreen(self) -> bool:
        """检查窗口是否处于全屏模式

        Returns:
            如果窗口全屏返回 True，否则返回 False
        """
        pass

    # === 透明度/置顶 ===

    @abstractmethod
    def set_opacity(self, opacity: float) -> bool:
        """设置窗口透明度

        Args:
            opacity: 透明度值 (0.0-1.0)，0.0完全透明，1.0完全不透明

        Returns:
            设置成功返回 True，失败返回 False
        """
        pass

    @abstractmethod
    def get_opacity(self) -> float:
        """获取窗口透明度

        Returns:
            透明度值 (0.0-1.0)
        """
        pass

    @abstractmethod
    def set_topmost(self, topmost: bool = True):
        """设置窗口置顶

        Args:
            topmost: True 置顶，False 取消置顶
        """
        pass

    @abstractmethod
    def is_topmost(self) -> bool:
        """检查窗口是否置顶

        Returns:
            如果窗口置顶返回 True，否则返回 False
        """
        pass

    # === 约束/焦点 ===

    @abstractmethod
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
        pass

    @abstractmethod
    def clear_size_constraints(self):
        """清除窗口大小约束"""
        pass

    @abstractmethod
    def focus(self):
        """将焦点设置到窗口"""
        pass

    @abstractmethod
    def has_focus(self) -> bool:
        """检查窗口是否有焦点

        Returns:
            如果窗口有焦点返回 True，否则返回 False
        """
        pass

    # === 图标 ===

    @abstractmethod
    def set_icon(self, icon, width: int = 0, height: int = 0) -> bool:
        """设置窗口图标（统一接口，内部自动判断类型）

        支持多种输入类型：
        - str: 图标文件路径（.ico格式）
        - bytes/bytearray: BGRA 格式像素数据（需指定 width/height）
        - 平台原生句柄: Windows HICON 等

        Args:
            icon: 图标来源（路径字符串 / BGRA 字节数据 / 平台句柄）
            width: 图标宽度（仅 bytes 类型需要）
            height: 图标高度（仅 bytes 类型需要）

        Returns:
            设置成功返回 True，失败返回 False
        """
        pass

    # === 任务栏 ===

    @abstractmethod
    def set_taskbar_progress(self, current: int, total: int) -> bool:
        """在任务栏按钮上显示进度

        Args:
            current: 当前进度值（>=0）
            total: 总进度值（>0，current/total 为进度比例）

        Returns:
            平台支持且设置成功返回 True，不支持返回 False
        """
        pass

    @abstractmethod
    def set_taskbar_progress_state(self, state: TaskbarProgressState) -> bool:
        """设置任务栏进度状态（颜色/动画）

        Args:
            state: 进度状态

        Returns:
            平台支持且设置成功返回 True，不支持返回 False
        """
        pass

    @abstractmethod
    def clear_taskbar_progress(self) -> bool:
        """清除任务栏进度显示

        Returns:
            平台支持且清除成功返回 True
        """
        pass

    @abstractmethod
    def flash_taskbar(self, count: int = 3, timeout_ms: int = 0) -> bool:
        """闪烁任务栏按钮以请求用户注意

        Args:
            count: 闪烁次数（0 表示持续到窗口获得焦点为止）
            timeout_ms: 闪烁持续时间（ms），0 表示使用系统默认

        Returns:
            平台支持且触发成功返回 True
        """
        pass

    @abstractmethod
    def stop_flash_taskbar(self) -> bool:
        """停止任务栏闪烁

        Returns:
            平台支持且停止成功返回 True
        """
        pass

    @abstractmethod
    def supports_taskbar_progress(self) -> bool:
        """当前平台/窗口是否支持任务栏进度显示"""
        pass

    @abstractmethod
    def supports_taskbar_flash(self) -> bool:
        """当前平台/窗口是否支持任务栏闪烁"""
        pass

    # === 标题栏 / 系统边框 ===
    #
    # 两个维度互相正交（对齐 Electron ``frame`` + ``thickFrame``）：
    # - 标题栏：窗口顶部由系统绘制的 caption（标题文本 / 系统菜单 / 最小化等按钮）
    # - 系统边框：可拖拽缩放的粗边框 + 系统阴影 + Aero Snap + 最大化动画
    #
    # 组合语义由平台实现负责，UI 层只转发两个布尔值：
    #   (True, True)   标准窗口
    #   (True, False)  固定尺寸对话框（有 caption，无粗边框）
    #   (False, True)  自绘标题栏，但保留系统缩放 / 阴影 / 贴边分屏
    #   (False, False) 完全无装饰，客户区铺满（缩放热区需平台自绘）

    @abstractmethod
    def set_title_bar_visible(self, visible: bool):
        """设置窗口标题栏（caption）是否可见

        隐藏标题栏后窗口仍需保留任务栏条目：Windows 实现会补
        ``WS_EX_APPWINDOW``，恢复标题栏时只撤销平台自己补的那一份。
        Windows 实现保留 caption 样式位、只通过 ``WM_NCCALCSIZE`` 去掉视觉
        非客户区（对齐 winit），因此样式位不能再用于推断标题栏可见性。

        本方法**只控制 caption**，不影响系统边框；系统边框由
        ``set_frame_visible`` 独立控制。

        Args:
            visible: True 显示标题栏，False 隐藏标题栏
        """
        pass

    @abstractmethod
    def is_title_bar_visible(self) -> bool:
        """检查窗口标题栏（caption）是否可见

        Returns:
            如果标题栏可见返回 True，否则返回 False
        """
        pass

    @abstractmethod
    def set_frame_visible(self, visible: bool):
        """设置系统边框（可缩放粗边框）是否可见

        关闭系统边框后，平台不再提供缩放热区 / 系统阴影 / Aero Snap。
        无装饰窗口保留系统边框时，Windows 实现会在客户区顶部留 1px 非客户区
        触发 DWM 投影（对齐 winit 的 ``undecorated_shadow``，代价是顶部 1px
        描边）；缩放热区与拖拽由平台 / ``DragArea`` 负责。

        平台不支持时静默降级（不抛异常）。

        Args:
            visible: True 保留系统边框，False 移除系统边框
        """
        pass

    @abstractmethod
    def is_frame_visible(self) -> bool:
        """检查系统边框是否可见

        Returns:
            如果系统边框可见返回 True，否则返回 False
        """
        pass

    @abstractmethod
    def set_corner_radius(self, radius: float):
        """设置窗口圆角半径（逻辑像素，0 表示直角）

        仅在**无装饰窗口**（标题栏与系统边框都关闭）下按半径裁切窗口；
        最大化 / 最小化 / 全屏时自动取消，恢复普通状态后重新裁切。
        平台不支持时静默降级为直角（不抛异常）。

        Args:
            radius: 圆角半径（逻辑像素，负数按 0 处理）
        """
        pass

    # === 鼠标/光标 ===

    @abstractmethod
    def capture_mouse(self):
        """捕获鼠标输入

        当组件需要跟踪鼠标拖拽等操作时，即使鼠标移出组件范围也能接收事件。
        """
        pass

    @abstractmethod
    def release_mouse_capture(self):
        """释放鼠标捕获

        恢复正常的鼠标事件分发。
        """
        pass

    @abstractmethod
    def set_cursor(self, cursor_type: CursorType):
        """设置鼠标光标形状

        Args:
            cursor_type: 光标类型（CursorType 枚举）
        """
        pass

    # === 显示器 ===

    @abstractmethod
    def get_monitor(self) -> Optional[MonitorInfo]:
        """获取窗口所在显示器

        Returns:
            窗口所在显示器信息，失败返回 None
        """
        pass

    @abstractmethod
    def move_to_monitor(self, monitor_id: int) -> bool:
        """将窗口移动到指定显示器

        保持窗口在源工作区的相对位置比例，迁移到目标工作区的对应位置。
        若目标显示器 DPI 不同，由系统发送 WM_DPICHANGED 触发重布局。

        Args:
            monitor_id: 目标显示器 ID（``MonitorInfo.id``）

        Returns:
            移动成功返回 True，ID 无效返回 False
        """
        pass

    # === 拖拽 ===

    @abstractmethod
    def start_drag(self):
        """启动无边框窗口拖拽

        通过 ReleaseCapture + SendMessage(WM_NCLBUTTONDOWN, HTCAPTION) 实现，
        调用后由系统接管鼠标拖拽流程，窗口跟随鼠标移动。
        由 UI 层在客户区事件中调用（``DragArea`` 组件 / ``Window.begin_drag()``）。

        语义（调用方必须知情）：

        - **阻塞**：调用直到用户结束拖拽才返回；
        - 拖拽由系统接管，期间的按下 / 移动 / 释放**不再派发给 UI**，
          因此调用前应清空按下态（``DragArea`` 已处理）；
        - 返回后光标可能已不在原组件上，悬停状态需要重新同步；
        - 系统拖拽自带贴边分屏 / 拖到顶部最大化，但**不含**双击最大化
          （那需要客户区双击事件，由 UI 层合成）。
        """
        pass

    # === 状态持久化 ===

    @abstractmethod
    def save_state(self) -> Optional[WindowState]:
        """保存窗口状态快照

        包含位置、尺寸、最大化/最小化状态，可用于应用退出时持久化。

        Returns:
            窗口状态快照，失败返回 None
        """
        pass

    @abstractmethod
    def restore_state(self, state: WindowState) -> bool:
        """恢复窗口状态

        Args:
            state: save_state 返回的状态快照

        Returns:
            恢复成功返回 True，失败返回 False
        """
        pass

    # === 拖放 ===

    @abstractmethod
    def enable_file_drop(self, enabled: bool = True):
        """启用或禁用文件拖放

        启用后，从外部拖入文件会触发 DRAG_ENTER / DRAG_OVER / DRAG_LEAVE
        悬停事件与 DROP_FILES 事件（后端能力允许时），悬停显示复制光标；
        禁用时，支持该能力的后端应让外部拖拽悬停显示禁止光标（Windows
        后端通过 OLE IDropTarget 返回 DROPEFFECT_NONE 实现）。

        Args:
            enabled: True 启用，False 禁用
        """
        pass
