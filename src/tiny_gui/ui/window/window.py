"""Window 窗口组件

窗口层是 UI 逻辑的入口：作为平台/框架根组件（hwnd、渲染器、事件循环、
焦点、动画与帧调度），把内容与浮层的布局/绘制/命中委托给唯一子组件
``OverlayHost``（内容收敛到 BaseLayer，命名语义层承载浮层条目）。
其余 UI 组件按职能拆分在 form/、display/、layouts/、navigation/、
feedback/、control_flow/ 等子包中，由 ui/__init__.py 统一导出。
"""

# Window 组件保留在此文件中，因为它与窗口管理紧密相关。
# 平台转发 / 事件路由 / 绘制管线 / 托盘职责拆在 window_platform / window_events /
# window_pipeline / window_tray，Window 只做生命周期、公开 API 与依赖组装。
import math
from typing import TYPE_CHECKING, Any, Callable, List, Optional, Tuple, cast

from ...core import (
    Color,
    Event,
    EventLoop,
    FocusManager,
    TaskPriority,
    TimerManager,
    get_active_window,
    get_current_app,
    set_active_window,
)
from ...core.frame_metrics import FrameMetrics
from ...core.logger import logger
from ...core.scheduler import SchedulerBinding
from ...platform import IRootHost, WindowSpec
from ...platform.system import ActivationReason, TrayMenuItem
from ...theme import theme_manager
from ..core import BoxConstraints, Component
from ..motion import refresh_system_motion_preference
from ..overlay import OverlayHandle, OverlayHost, OverlayPlacement
from ..services.base import WindowServices
from ..services.context_menu import ContextMenuService
from ..services.dialog import ModalService
from ..services.drawer import DrawerService
from ..services.fullscreen import FullscreenService
from ..services.loading import LoadingService
from ..services.message import MessageService
from ..services.modal import ModalMaskService
from ..services.notification import NotificationService
from ..services.perf_overlay import PerfOverlayService
from .click_synthesizer import ClickSynthesizer
from .event_dispatcher import EventDispatcher
from .window_dialogs import WindowSystemDialogs
from .window_events import WindowEventRouter
from .window_pipeline import WindowRenderPipeline
from .window_platform import WindowPlatformFacade
from .window_tray import WindowTrayController

if TYPE_CHECKING:
    from ...core.animation import AnimationManager
    from ...core.perf_stats import PerfStats
    from ...platform.system import ISystem
    from ..application import App
    from ..media_query import MediaQueryData


def PlatformWindow(*args: Any, **kwargs: Any) -> Any:
    """平台窗口类的惰性入口。

    模块导入不得触发平台后端选择（见 ``platform/__init__.py`` 的惰性解析），
    因此不在模块顶部导入别名，首次构造窗口时才解析。保留模块级名字，
    便于测试通过 monkeypatch 替换。
    """
    from ...platform import PlatformWindow as window_cls

    return window_cls(*args, **kwargs)


def PlatformRenderer(*args: Any, **kwargs: Any) -> Any:
    """平台渲染器工厂的惰性入口（同上）。"""
    from ...platform import PlatformRenderer as renderer_factory

    return renderer_factory(*args, **kwargs)


class Window(WindowPlatformFacade, Component, IRootHost):
    """
    窗口组件
    """

    # 显式标记：Window 为 True，用于替代 hasattr(x, 'focus_manager') 判别
    _is_window = True

    # 默认图标缓存（类级别共享）
    _default_icon_data = None
    _default_icon_size = 32

    @staticmethod
    def _generate_default_icon(size=32):
        """生成默认图标：透明背景蓝色 L 字母（BGRA 格式）"""
        data = bytearray(size * size * 4)

        # 蓝色 "L" 字母
        blue_b, blue_g, blue_r = 200, 80, 30
        l_top = size // 5
        l_bottom = size * 4 // 5
        l_left = size // 3
        stem_w = max(size // 5, 3)
        bar_h = max(size // 5, 3)
        bar_right = size * 4 // 5

        for y in range(l_top, l_bottom + bar_h):
            for x in range(l_left, bar_right):
                idx = (y * size + x) * 4
                if y < l_bottom and x < l_left + stem_w:
                    data[idx] = blue_b
                    data[idx + 1] = blue_g
                    data[idx + 2] = blue_r
                    data[idx + 3] = 255
                elif y >= l_bottom and y < l_bottom + bar_h:
                    data[idx] = blue_b
                    data[idx + 1] = blue_g
                    data[idx + 2] = blue_r
                    data[idx + 3] = 255

        return bytes(data)

    # Manager type annotations (for IDE autocomplete when using get_root_window())
    # 浮层容器（高级 API：一般无需直接访问；内容入口是 add_child）
    overlay_host: "OverlayHost"
    focus_manager: "FocusManager"
    animation_manager: "AnimationManager"
    perf_stats: "Optional[PerfStats]"
    frame_metrics: "FrameMetrics"
    hwnd: "Optional[Any]"
    _platform_window: "Optional[Any]"
    event_loop: "Any"
    timer_manager: "Any"

    def __init__(
        self,
        title: str = "Window",
        width: int = 800,
        height: int = 600,
        x: Optional[int] = None,
        y: Optional[int] = None,
        child: Optional[Component] = None,
        children: Optional[list] = None,
        icon_path: Optional[str] = None,
        on_resize: Optional[Callable] = None,
        on_ready: Optional[Callable] = None,
        # ✅ 平台层事件回调（默认 None，赋值即启用；签名见 handle_event 各分支注释）
        on_drop_files: Optional[Callable] = None,
        on_drag_enter: Optional[Callable] = None,
        on_drag_over: Optional[Callable] = None,
        on_drag_leave: Optional[Callable] = None,
        on_dpi_changed: Optional[Callable] = None,
        on_monitor_changed: Optional[Callable] = None,
        on_app_foreground: Optional[Callable] = None,
        on_app_background: Optional[Callable] = None,
        on_window_focus: Optional[Callable] = None,
        on_window_blur: Optional[Callable] = None,
        on_window_move: Optional[Callable] = None,
        on_window_destroy: Optional[Callable] = None,
        renderer=None,
        key=None,
        title_bar: bool = True,
        frame: bool = True,
        corner_radius: float = 0.0,
        router=None,
        app: "Optional[App]" = None,
    ):
        """
        Args:
            title: 窗口标题
            width: 窗口客户区宽度（逻辑像素）
            height: 窗口客户区高度（逻辑像素）
            x: 窗口初始屏幕 X 坐标（逻辑像素；与 y 同时提供时生效）
            y: 窗口初始屏幕 Y 坐标（逻辑像素；与 x 同时提供时生效）
            child: 单个子组件
            children: 多个子组件列表
            icon_path: 窗口图标文件路径（None 使用默认图标）
            on_resize: 窗口尺寸变化时的回调，接收 (new_w, new_h, old_w, old_h)
            on_ready: 窗口创建完成时的回调，接收 window 实例
            on_drop_files: 文件拖放回调，签名 (files: List[str], x: int, y: int)
                x/y 为客户区逻辑像素坐标
            on_drag_enter: 文件拖入窗口回调，签名 (files, x, y)
            on_drag_over: 文件拖拽移动回调，签名 (files, x, y)
            on_drag_leave: 文件拖拽离开窗口回调（无参）
            on_dpi_changed: DPI 变化回调，签名 (old_dpi: int, new_dpi: int, scale: float)
                scale = new_dpi / 96.0；触发后会自动标记重布局
            on_monitor_changed: 显示器变化回调，签名 (monitor_id, reason: str)
                reason ∈ {"window_moved", "display_change"}；
                monitor_id（MonitorInfo.id）可通过 get_system().get_monitor_info(id) 查询详情
            on_app_foreground: 应用进入前台回调（无参；App 级状态变化时每个
                已登记窗口各触发一次，状态去重由 App 统一负责）
            on_app_background: 应用进入后台回调（无参；语义同 on_app_foreground）
            on_window_focus: 窗口获得焦点回调（无参）
            on_window_blur: 窗口失去焦点回调（无参）
            on_window_move: 窗口移动回调，签名 (x: int, y: int) 逻辑像素客户区坐标
            on_window_destroy: 窗口销毁回调（无参，在内部清理后调用）
            renderer: 平台渲染器实例（None 使用默认渲染器）
            key: 组件标识键
            title_bar: 是否显示系统标题栏（caption：标题文本 / 系统菜单 / 最小化等按钮）
            frame: 是否保留系统边框（可拖拽缩放的粗边框，附带系统投影、Aero Snap
                与最大化 / 最小化动画）。与 ``title_bar`` 正交，四种组合均有效：
                ``(True, True)`` 标准窗口；``(True, False)`` 固定尺寸对话框；
                ``(False, True)`` 自绘标题栏但保留系统缩放与阴影（推荐给自定义
                标题栏应用，对齐 Electron ``frame:false`` + ``thickFrame:true``；
                Windows 下顶部会保留 1px 非客户区用于触发 DWM 投影）；
                ``(False, False)`` 完全无装饰、客户区铺满且固定尺寸。
            corner_radius: 窗口圆角半径（逻辑像素，0 = 直角；仅 ``title_bar=False``
                的无边框窗口可见生效；最大化 / 最小化时自动取消裁切）
            router: Router 实例，子组件可通过 get_router() 获取
            app: 所属 App（多窗口运行时；通常由 App.create_window 注入）

        Note:
            托盘功能请通过 ``bind_tray()`` 方法绑定：绑定后关闭窗口将隐藏到托盘
            而非退出程序。``bind_tray()`` 应在 ``run()`` 之前调用。
        """
        # 例外（合法）：super().__init__() 的 kwargs 循环会通过 title/width/height/icon_path
        # setter 写属性，而这些 setter 读取 _platform_window / _width / _height，必须前置初始化。
        self.hwnd = None
        self._platform_window: Optional[Any] = None  # 由 run()/open() 创建，对应 self.hwnd 的每窗口抽象
        self._platform_binding: Optional[tuple] = None  # attach_platform 前的绑定备份（headless 接入）
        self._children = []
        self._width = 0
        self._height = 0
        self._router = router
        # ✅ 初始化渲染器（Window 持有 renderer 实例，子组件通过 renderer 属性从 Window 获取）
        # 默认实例由窗口拥有（close 时 shutdown）；显式注入的实例归调用方。
        self._owns_renderer = renderer is None
        self._renderer_shutdown = False
        self._renderer: Any = renderer if renderer is not None else PlatformRenderer()
        # attach_platform 注入 renderer 时记录此前的所有权标记，detach 恢复
        self._platform_binding_owns_renderer: Optional[bool] = None
        self._app: Optional["App"] = app
        # 初始屏幕位置（open() 时应用；None = 平台默认位置）
        self._initial_x: Optional[int] = int(x) if x is not None else None
        self._initial_y: Optional[int] = int(y) if y is not None else None

        # ✅ 多窗口架构：事件循环归 App；单窗口兼容路径保留本地 loop。
        # 无 App 的窗口仅在尚无活动 App 时把自身设为 active window，保证
        # Window.run() 之前的 run_in_background 仍能拿到 loop；已有 App 时
        # 不抢占其 MRU（未登记窗口不参与应用级命令目标）。
        self.event_loop = app.event_loop if app is not None else EventLoop()
        if app is None and get_current_app() is None:
            set_active_window(self)

        super().__init__(
            key=key,
            title=title,
            width=width,
            height=height,
            icon_path=icon_path,
        )

        # ✅ 职责协作对象（T4.1 拆分：平台门面由继承提供，其余为组合）
        self._event_router = WindowEventRouter(self)
        self._pipeline = WindowRenderPipeline(self)
        self._tray = WindowTrayController(self)

        # 浮层宿主：OverlayHost 是 Window 唯一的直接子组件（公开组件，O1.2）。
        # 内容区收敛到 BaseLayer；宿主维护命名语义层（只提供预设）与条目插入序
        # （z 序唯一权威，ADR 0005）。
        self.overlay_host = OverlayHost()
        super().add_child(self.overlay_host)

        # 窗口级服务容器（O3.1）：懒创建、per-window、窗口销毁时统一 dispose
        self._services = WindowServices(self)
        self._services.register_factory("message", MessageService)
        self._services.register_factory("notification", NotificationService)
        self._services.register_factory("loading", LoadingService)
        self._services.register_factory("modal", ModalService)
        self._services.register_factory("modal_mask", ModalMaskService)
        self._services.register_factory("fullscreen", FullscreenService)
        self._services.register_factory("drawer", DrawerService)
        self._services.register_factory("context_menu", ContextMenuService)
        self._services.register_factory("perf_overlay", PerfOverlayService)

        # ✅ 分层渲染（可选能力）：窗口层只做组件→视觉组归因与视觉组声明；
        # 层的表面生命周期 / 脏状态 / 重绘调度由渲染器（平台层）统一管理。

        # ✅ 初始化焦点管理器
        # capture_hook：逻辑鼠标捕获与平台层 SetCapture/ReleaseCapture 打通，
        # 保证拖拽出窗口后仍能收到 MOUSE_MOVE / MOUSE_UP（并在窗口外释放时清理捕获）
        self.focus_manager = FocusManager(window=self, capture_hook=self._on_mouse_capture_changed)

        # ✅ 初始化动画管理器（窗口级别）
        from ...core.animation import AnimationManager

        self.animation_manager = AnimationManager(window=self)

        # ✅ 帧调度绑定（参考 Flutter SchedulerBinding）
        self.scheduler = SchedulerBinding()

        # ✅ 事件循环与定时器管理器（构造即创建，run()/open() 只负责启动）
        # App 管理共享 EventLoop；单窗口兼容路径使用本地 EventLoop。
        self.timer_manager = TimerManager()
        self.timer_manager.set_scheduler(self.event_loop.post_event)

        # ✅ 性能统计（延迟创建，仅在 enable_perf_stats=True 时初始化）
        self._enable_perf_stats = False

        # ✅ 帧节奏采样（按需记录，固定容量；性能浮层 / enable_frame_metrics 的数据源）
        self.frame_metrics = FrameMetrics()
        self._frame_metrics_enabled = False
        # 性能浮层等观测者持有时开启分阶段计时（布局 / 绘制 / 事件），关闭时零开销
        self._perf_probe_count = 0

        # ✅ 视口剔除：绘制期间由 _on_paint 写入窗口可见区（逻辑像素），
        # 组件 paint 中据此跳过完全在窗口外的子树（None = 不剔除）
        self._paint_clip_size: Optional[tuple] = None

        # ✅ 主题切换监听：set_theme() 后强制整窗重布局 + 重绘
        theme_manager.add_listener(self._on_theme_changed)

        # ✅ 自定义缩放因子（1.0 为默认大小）
        self._scale_factor = 1.0
        # 客户区大小约束（逻辑像素，四元组 min_w, min_h, max_w, max_h）；
        # 平台窗口尚未附加时暂存，attach_platform 时统一下发
        self._size_constraints_spec: Optional[Tuple[int, int, int, int]] = None

        # ✅ 强制重测标记（用于缩放后强制重新测量文本）
        self._force_remeasure = False

        # ✅ 帧调度标志（类似Flutter的_hasScheduledFrame）
        # 防止在当前帧未完成时重复调度下一帧
        self._frame_scheduled = False

        # ✅ 动画帧循环挂起标志（窗口最小化时暂停；恢复/最大化时重新调度）
        self._animations_paused = False

        # ✅ 布局脏标记（类似Flutter的_markNeedsLayout）
        # True = 需要重新布局，False = 仅重绘（跳过layout计算）
        # 初始为 True，确保首次绘制时执行布局
        self._needs_layout = True

        # ✅ 条目级布局脏组（§1，分层渲染）：token = BASE_LAYER / 条目根组件。
        # 条目内布局失效只重排该条目；隐藏条目的 token 保留到再次可见时重排。
        self._layout_dirty_tokens: set = set()
        self._pending_layout_tokens: set = set()

        # ✅ 绘制期间挂起的 repaint/layout 请求标记
        # _painting=True 时触发的 request_repaint/request_layout 会设此标记
        # _on_paint finally 中检查并补一帧 InvalidateRect
        self._painting = False
        self._pending_repaint = False
        self._pending_needs_layout = False

        # ✅ 事件分发与点击合成（P2-4 拆分：独立模块，Window 仅持有实例并保留委托）
        self._dispatcher = EventDispatcher(self)
        self._click_synthesizer = ClickSynthesizer(dispatch=self._dispatch_event, source=lambda: self.hwnd)

        # ✅ 托盘功能：绑定状态由 WindowTrayController 持有（bind_tray 后启用）
        self._system: Optional["ISystem"] = None  # 全局 system 单例的引用（bind_tray 时获取，便于内部同步状态）

        # ✅ 标题栏 / 系统边框控制（两个维度正交，对齐 Electron frame + thickFrame）
        self._title_bar = title_bar  # 系统标题栏（caption）是否可见
        self._frame = bool(frame)  # 系统边框（缩放 / 投影 / Snap）是否可见
        # ✅ 无边框窗口圆角（逻辑像素；title_bar=True 时平台裁切不生效）
        # 构造期直接写字段（属性 setter 在平台窗口绑定后才转发）；NaN 由 max 归一为 0
        self._corner_radius = max(0.0, float(corner_radius))

        # ✅ 关闭处理器（返回 False 阻止关闭；由 handle_event 的 WINDOW_CLOSE 分支调用）
        self._close_handler: Optional[Callable[[], bool]] = None

        # ✅ 销毁状态（close() 为唯一销毁入口；_closed/_destroyed 保证幂等）
        self._closed = False
        self._destroyed = False
        self._resources_disposed = False
        self._close_in_progress = False
        # on_window_destroy 只触发一次（close 与平台销毁两条路径共用）
        self._destroy_notified = False

        # ✅ resize 回调（用户可通过 Window(on_resize=fn) 设置）
        self.on_resize: Optional[Callable] = on_resize

        # ✅ 平台层事件回调（赋值即启用；签名见 handle_event 各分支注释）
        self.on_drop_files: Optional[Callable] = on_drop_files
        self.on_drag_enter: Optional[Callable] = on_drag_enter
        self.on_drag_over: Optional[Callable] = on_drag_over
        self.on_drag_leave: Optional[Callable] = on_drag_leave
        self.on_dpi_changed: Optional[Callable] = on_dpi_changed
        self.on_monitor_changed: Optional[Callable] = on_monitor_changed
        self.on_app_foreground: Optional[Callable] = on_app_foreground
        self.on_app_background: Optional[Callable] = on_app_background
        self.on_window_focus: Optional[Callable] = on_window_focus
        self.on_window_blur: Optional[Callable] = on_window_blur
        self.on_window_move: Optional[Callable] = on_window_move
        self.on_window_destroy: Optional[Callable] = on_window_destroy

        # ✅ on_ready 回调（窗口创建完成后调用，可设置图标等）
        self._on_ready = on_ready

        # ✅ MediaQuery 数据（懒初始化，首次访问时创建）
        self._media_query_data: Optional["MediaQueryData"] = None

        # 添加子组件并设置 parent 关系（支持单组件和多组件）
        if children:
            for c in children:
                self.add_child(c)
        if child is not None:
            self.add_child(child)

    @property
    def renderer(self):
        """Window 重写 renderer 属性，直接返回自身持有的渲染器实例。"""
        return self._renderer

    @property
    def system(self):
        """对外暴露的全局 system 单例引用（懒初始化）。

        仅获取单例本身，不会自动配置托盘。如需启用关闭窗口到托盘的流程，
        请显式调用 ``bind_tray()``。系统对话框请优先使用 ``system_dialogs``，
        它会自动把当前窗口作为对话框 owner。
        """
        if self._system is None:
            from ...platform import get_system

            self._system = get_system()
        return self._system

    @property
    def system_dialogs(self) -> WindowSystemDialogs:
        """按当前窗口绑定 owner 的系统对话框门面（文件/文件夹/确认框）"""
        return WindowSystemDialogs(self)

    @property
    def on_ready(self) -> Optional[Callable]:
        """窗口创建完成回调（接收 window 实例；可运行时替换/置 None）。"""
        return self._on_ready

    @on_ready.setter
    def on_ready(self, value: Optional[Callable]):
        self._on_ready = value

    @property
    def title(self) -> str:
        return self._title

    @title.setter
    def title(self, value: str):
        if getattr(self, "_title", None) == value:
            return
        self._title = value
        if self._platform_window is not None:
            self._platform_window.set_title(value)
        app = self._app
        if app is not None and app._tray_configured:
            app.refresh_tray_menu()

    @property  # type: ignore[override]
    def width(self) -> int:
        return self._width

    @width.setter
    def width(self, value: float):
        int_value = int(value)
        if self._width == int_value:
            return
        self._width = int_value
        if self._platform_window is not None and not getattr(self, "_skip_window_resize", False):
            self._platform_window.set_size(int_value, int(self._height))

    @property  # type: ignore[override]
    def height(self) -> int:
        return self._height

    @height.setter
    def height(self, value: float):
        int_value = int(value)
        if self._height == int_value:
            return
        self._height = int_value
        if self._platform_window is not None and not getattr(self, "_skip_window_resize", False):
            self._platform_window.set_size(int(self._width), int_value)

    @property
    def icon_path(self) -> Optional[str]:
        return self._icon_path

    @icon_path.setter
    def icon_path(self, value: Optional[str]):
        self._icon_path = value
        if self._platform_window is not None and value:
            self._platform_window.set_icon(value)

    @property
    def title_bar(self) -> bool:
        """系统标题栏（caption）是否可见

        运行期修改等价于调用 ``show_title_bar()`` / ``hide_title_bar()``：
        未附加平台窗口时只记录状态，附加后立即下发给平台。
        """
        return self._title_bar

    @title_bar.setter
    def title_bar(self, value: bool):
        enabled = bool(value)
        if enabled == self._title_bar:
            return
        if enabled:
            self.show_title_bar()
        else:
            self.hide_title_bar()

    @property
    def frame(self) -> bool:
        """系统边框（可缩放粗边框 / 投影 / Aero Snap）是否可见

        与 :attr:`title_bar` 正交。未附加平台窗口时只记录状态，附加后立即
        下发给平台。
        """
        return self._frame

    @frame.setter
    def frame(self, value: bool):
        enabled = bool(value)
        if enabled == self._frame:
            return
        self.set_frame_visible(enabled)

    @property
    def corner_radius(self) -> float:
        """窗口圆角半径（逻辑像素，0 表示直角；仅无边框窗口可见生效）"""
        return self._corner_radius

    @corner_radius.setter
    def corner_radius(self, value: float):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError("corner_radius must be a number")
        radius = float(value)
        if not math.isfinite(radius) or radius < 0:
            raise ValueError("corner_radius must be a finite non-negative number")
        if radius == self._corner_radius:
            return
        self.set_corner_radius(radius)

    @property
    def scale_factor(self) -> float:
        """获取当前窗口的缩放因子"""
        return self._scale_factor

    @scale_factor.setter
    def scale_factor(self, value: float):
        """设置窗口缩放因子并触发重绘

        Args:
            value: 缩放比例，1.0 为原始大小，>1.0 放大，<1.0 缩小
        """
        if value <= 0:
            raise ValueError("scale_factor must be positive")

        old_scale = self._scale_factor
        self._scale_factor = value

        # 如果缩放因子发生变化，执行以下操作：
        if old_scale != value and self._platform_window is not None:
            # ✅ 架构重构：通过标准接口通知各层
            # 1. 通知渲染层
            if self._renderer is not None:
                renderer = self._renderer
                if hasattr(renderer, "set_window_scale_factor"):
                    renderer.set_window_scale_factor(self.hwnd, value)

            # 2. 通知平台层
            self._platform_window.set_scale_factor(value)

            # 3. 递归清除所有子组件的测量缓存
            self._clear_measure_caches()

            # 4. 【核心修复】立即更新窗口的逻辑尺寸
            # 客户区物理尺寸不变，按新总缩放得到新的逻辑客户区尺寸
            client_rect = self._platform_window.get_client_rect()
            new_logical_w = int(client_rect.width)
            new_logical_h = int(client_rect.height)

            # 只有当逻辑尺寸真正变化时才更新，避免无限循环
            if self.width != new_logical_w or self.height != new_logical_h:
                self._skip_window_resize = True
                self.width = new_logical_w
                self.height = new_logical_h
                self._skip_window_resize = False
                # ✅ Flutter风格：不需要标记dirty，下一帧会自动重新布局

            # 5. 设置强制重测标记
            self._force_remeasure = True

            # 6. 触发重绘
            self.request_repaint()

    def enable_perf_stats(self, enabled: bool = True) -> None:
        """启用/禁用帧性能统计（不经过 ``run()`` 的场景使用，如无头基准/嵌入式渲染）。

        Args:
            enabled: True 启用并（首次）创建 ``self.perf_stats``；False 禁用并释放统计实例。

        ``run(enable_perf_stats=True)`` 内部委托本方法。
        """
        self._enable_perf_stats = enabled
        if enabled:
            if getattr(self, "perf_stats", None) is None:
                from ...core.perf_stats import PerfStats

                self.perf_stats = PerfStats()
        else:
            self.perf_stats = None

    def enable_frame_metrics(self, enabled: bool = True) -> None:
        """按需开启/关闭帧节奏采样（``window.frame_metrics``）。

        默认关闭：未开启、未显示性能浮层、未 ``enable_perf_stats`` 时，窗口每帧
        不做任何采样（零额外 ``perf_counter`` / 队列写入）。开启后只记录帧间隔与
        整帧耗时，不开启布局 / 绘制 / 事件分阶段计时（那是性能浮层或
        ``enable_perf_stats`` 的职责）。

        Args:
            enabled: True 开始记录；False 停止记录（已采样本保留，可手动 reset）。
        """
        self._frame_metrics_enabled = bool(enabled)

    @property
    def _frame_metrics_recording(self) -> bool:
        """当前是否需要记录帧节奏样本（手动开关 / 性能浮层 / 显式统计任一）。"""
        return (
            self._frame_metrics_enabled
            or self._perf_probe_count > 0
            or self._enable_perf_stats
        )

    def _begin_perf_probe(self) -> None:
        """开启分阶段性能观测（引用计数；性能浮层显示期间持有）。"""
        self._perf_probe_count += 1

    def _end_perf_probe(self) -> None:
        """释放分阶段性能观测（幂等，计数不会为负）。"""
        self._perf_probe_count = max(0, self._perf_probe_count - 1)

    @property
    def _frame_probe_enabled(self) -> bool:
        """是否有观测者需要布局 / 绘制 / 事件分阶段计时。"""
        return self._perf_probe_count > 0

    @property
    def app(self) -> Optional["App"]:
        """所属 App（单窗口兼容路径在 run() 后才有值）。"""
        return self._app

    @property
    def is_open(self) -> bool:
        """平台窗口是否已创建且未关闭。"""
        return self._platform_window is not None and not self._closed

    def open(self) -> None:
        """创建平台窗口、挂载组件树并登记到 App（不启动消息循环）。

        创建期标题 / 尺寸 / 位置 / 图标 / 标题栏 / 边框 / 圆角经不可变
        :class:`WindowSpec` 一次性传给平台窗口；非最小化启动时优先在隐藏
        状态完成首帧绘制后再显示。

        幂等：已打开时直接返回；关闭后的窗口不可重新打开（需要新建实例）。
        多窗口应用请通过 ``app.create_window()`` 创建窗口；单窗口兼容入口
        ``run()`` 会在内部创建隐式 App 后调用本方法。
        """
        if self._closed:
            raise RuntimeError("cannot open a closed Window; create a new Window instead")
        if self._platform_window is not None:
            return
        if self._app is None:
            raise RuntimeError(
                "Window.open() requires an App; use App.create_window() or Window.run()"
            )

        spec = WindowSpec(
            title=self.title,
            width=int(self.width),  # 逻辑像素
            height=int(self.height),  # 逻辑像素
            x=(
                self._initial_x
                if self._initial_x is not None and self._initial_y is not None
                else None
            ),
            y=(
                self._initial_y
                if self._initial_x is not None and self._initial_y is not None
                else None
            ),
            icon_path=self.icon_path,
            title_bar=bool(self._title_bar),
            frame=bool(self._frame),
            corner_radius=self._corner_radius,
            scale_factor=float(self._scale_factor),
        )
        platform_window = PlatformWindow(spec=spec)

        # 动效档位确定性（AGENTS §8）：系统「减少动态效果」偏好必须在**挂载组件树
        # 之前**读取。惰性读取会在 platform system 初始化前后给出不同答案，导致同一
        # 窗口内先挂载的循环动画按 full 注册、后启动的按 reduced 拒绝注册——症状是
        # "其它 loading 在转、点击后才启动的那个不转"（demo_loading 第 5 节）。
        # 提前固化后，整棵树在同一帧内看到同一个档位。
        refresh_system_motion_preference()

        try:
            # 公开接入点：绑定平台窗口 + 注册根组件/事件 + 挂载组件树
            self.attach_platform(platform_window)
            # 登记后组件 / 后台任务共享 App 的唯一 EventLoop；active window 在首次登记时设置
            self._app.attach_window(self)
            # 平台窗口附加后的通用配置；装饰样式已在创建期由 WindowSpec 应用
            self._finalize_platform_setup(apply_chrome=False)
            # on_ready 在窗口已就绪、尚未 show 时调用（可设置图标 / 托盘等）
            if self._on_ready:
                self._on_ready(self)
            # 启动模式：start_minimized 时保持隐藏，托盘由 bind_tray 负责显示
            if self._tray.bound and self._tray.start_minimized:
                self._tray.hidden = True
            else:
                # 优先让平台先画首帧再显示（隐藏期间绘制，避免空白窗口闪现）
                show_ready = getattr(platform_window, "show_after_first_paint", None)
                if callable(show_ready):
                    show_ready()
                else:
                    platform_window.show()
        except Exception:
            logger.exception("[WINDOW OPEN] Error opening window")
            self.close()
            raise

    def run(self, enable_perf_stats: bool = False):
        """运行单窗口应用（兼容入口，内部创建隐式 App）。

        多窗口请使用 ``App.create_window()`` + ``App.run()``；本方法保持
        0.9 的单窗口行为：最后一个窗口关闭即退出。

        Args:
            enable_perf_stats: 是否启用性能统计输出（默认 False）。
        """
        if enable_perf_stats:
            self.enable_perf_stats(True)

        if self._app is None:
            from ..application import App

            self._app = App(event_loop=self.event_loop)

        if self._app.is_running:
            raise RuntimeError("App is already running; create a second window via App.create_window()")

        self.open()
        self._app.run()

    def resize(self, width: int, height: int):
        """
        调整窗口大小（自动应用 DPI 与自定义缩放）

        Args:
            width: 客户区逻辑宽度（像素）
            height: 客户区逻辑高度（像素）
        """
        if self._platform_window is None:
            return

        old_width, old_height = self._width, self._height
        self._skip_window_resize = True
        self.width = width
        self.height = height
        self._skip_window_resize = False
        self._platform_window.set_size(int(width), int(height))
        # 程序化尺寸写入会先于 _on_paint：尺寸检测届时不再触发，必须在此显式
        # 通知 on_resize / MediaQueryData（否则回调与响应式尺寸永远停在旧值）。
        if (old_width, old_height) != (self._width, self._height):
            self._needs_layout = True
            self._notify_resize(old_width, old_height, self._width, self._height)

    def set_bounds(self, x: int, y: int, width: int, height: int):
        """
        同时设置窗口位置和大小

        Args:
            x: 窗口左上角 x 坐标（逻辑像素屏幕坐标）
            y: 窗口左上角 y 坐标（逻辑像素屏幕坐标）
            width: 新的客户区宽度（逻辑像素）
            height: 新的客户区高度（逻辑像素）
        """
        if self._platform_window is None:
            return

        old_width, old_height = self._width, self._height
        self._skip_window_resize = True
        self.width = width
        self.height = height
        self._skip_window_resize = False
        self._platform_window.set_bounds(x, y, int(width), int(height))
        if (old_width, old_height) != (self._width, self._height):
            self._needs_layout = True
            self._notify_resize(old_width, old_height, self._width, self._height)

    # ==================== 子组件管理（OverlayHost 是唯一直接子组件） ====================
    # Window 的树结构固定为 Window → OverlayHost → (BaseLayer | OverlayLayer...)；
    # 对外的子组件 API 保持兼容：add_child 等操作内容区，浮层经 overlay_host 管理。

    @property
    def children(self):
        """内容区子组件只读视图（不含浮层；浮层用 ``window.overlays``）"""
        return list(self.overlay_host.base_layer.children)

    def add_child(self, child: Component):
        """添加内容子组件（浮层请用 Overlay / show_overlay）。"""
        self.overlay_host.add_content(child)

    def insert_child(self, index: int, child: Component):
        """在内容区指定位置插入子组件（浮层不计入内容索引）"""
        self.overlay_host.insert_content(index, child)

    def remove_child(self, child: Component):
        """移除子组件：浮层卸载层子树，内容从 BaseLayer 移除"""
        manager = self.overlay_host
        if manager.is_overlay_component(child):
            manager.dispose(child)
            return
        manager.remove_content(child)

    def remove_child_at(self, index: int) -> Component:
        """按内容区索引移除子组件（浮层不计入内容索引）"""
        return self.overlay_host.remove_content_at(index)

    def replace_child(self, old_child: Component, new_child: Component):
        """替换子组件（浮层不计入内容索引）"""
        manager = self.overlay_host
        if manager.is_overlay_component(old_child):
            manager.dispose(old_child)
            manager.add_content(new_child)
            return
        manager.replace_content(old_child, new_child)

    def clear_children(self):
        """清空内容与浮层（浮层卸载层子树）"""
        self.overlay_host.clear()
        self.overlay_host.clear_content()

    def swap_children(self, i: int, j: int):
        """交换两个内容区子组件的位置（浮层不计入内容索引）"""
        self.overlay_host.swap_content(i, j)

    def unmount(self):
        """窗口卸载：组件树统一卸载内容区与浮层（浮层也是树子组件）。"""
        # 服务先销毁（清理定时器/条目），再卸载组件树
        services = getattr(self, "_services", None)
        if services is not None:
            services.dispose()
        # 根组件可能尚未挂载（测试/嵌入式场景）但后代已被 adopt 主动挂载：
        # 仍要闭合这些组件的生命周期，避免浮层定时器/订阅泄漏。
        if not self._is_mounted:

            def _force_unmount(node):
                for child in list(node.all_children):
                    if getattr(child, "_is_mounted", False):
                        child.unmount()
                    else:
                        _force_unmount(child)

            _force_unmount(self)
        super().unmount()

    def find_component_at(self, x: float, y: float) -> Optional["Component"]:
        """
        查找包含指定坐标的组件（浮层优先 + barrier 拦截）

        委托 OverlayHost：逆序遍历浮层条目（barrier 未命中即拦截），
        再落到 BaseLayer 内容区；都未命中时返回窗口自身。

        Args:
            x: X坐标（相对于窗口）
            y: Y坐标（相对于窗口）

        Returns:
            找到的组件，如果没有则返回None
        """
        if not self.visible or not self.contains_point(x, y):
            return None

        manager = self.overlay_host
        return manager.find_component_at(
            x - manager.offset_x,
            y - manager.offset_y,
            fallback=self,
        )

    # ==================== 事件期窗口拖拽 ====================

    def begin_drag(self) -> None:
        """从组件事件中启动原生窗口拖拽（事件期拖拽的安全入口）

        与 :meth:`start_drag` 的区别：调用前清空按下态并释放逻辑鼠标捕获，
        调用返回后重新同步悬停状态。原生拖拽期间系统 move 循环消费掉
        按下 / 移动 / 释放，不清理会留下"按下未抬起"的幽灵状态
        （下一次释放可能合成意外 CLICK）。

        普通场景直接用 ``DragArea`` 组件，无需手写事件：它已内置阈值门控
        （区分拖拽与双击）、子组件交互守卫与双击最大化。

        Note:
            本方法**阻塞**到拖拽结束。应在 ``MOUSE_MOVE`` 超过阈值后调用，
            不要在 ``MOUSE_DOWN`` 立即调用——那会让随后的双击（其合成依赖
            MOUSE_UP）永远收不到第二次抬起，双击最大化失效。
        """
        if self._platform_window is None:
            return
        self._click_synthesizer.clear_all_down()
        self.focus_manager.release_mouse_capture()
        self._platform_window.start_drag()
        # 拖拽中窗口整体移动，旧悬停路径已不对应光标下的组件：清空后由
        # 下一次 MOUSE_MOVE 重新派发 ENTER。
        self.handle_mouse_leave()

    # ==================== 浮层宿主 API（公开入口） ====================

    @staticmethod
    def _declaring_host(component: Component) -> "Optional[OverlayHost]":
        """组件所在宿主（沿宿主父链找最近的 OverlayHost；内容组件返回根宿主）。"""
        node = component.parent
        while node is not None:
            if isinstance(node, OverlayHost):
                return node
            node = node.parent
        return None

    def show_overlay(
        self,
        component: Component,
        *,
        layer: str = "modal",
        placement: Optional[OverlayPlacement] = None,
        barrier: Optional[bool] = None,
        dismiss_on_outside_click: bool = False,
        consume_outside_press: bool = False,
        owner: Optional[Component] = None,
    ) -> OverlayHandle:
        """显示浮层并返回句柄（推荐的自定义浮层入口）。

        ``handle.close()`` 隐藏并保留实例（可再次 ``open``）；
        ``handle.dispose()`` 销毁（终态）；``to_front`` / ``to_back`` 调整
        全局 z 序（跨层）。重复调用会把已采用组件提到栈顶。

        Args:
            layer: 命名语义层（``modal`` / ``popover`` / ``tooltip`` 等）。
            owner: 生命周期所有者。默认：已采用组件保留既有声明者（重复 show
                不改变归属）；否则归 Window（全局浮层，随窗口销毁）。
                页面/局部浮层应显式传声明组件，owner 卸载时自动销毁。
            placement: 锚定放置描述（传入后面板参与正常布局并按锚点解析；
                None 保持 (0, 0) loose 语义）。
            barrier: 是否拦截下层命中（None = 按层默认）。
            dismiss_on_outside_click: 点击面板外是否关闭。
            consume_outside_press: 外点关闭后是否消费该点击（False = 继续传给
                下层组件，默认；True = 关闭后不再触发下层交互）。

        Raises:
            TypeError: component 不是 Component。
            ValueError: 组件已声明在**嵌套** OverlayHost 中（不允许跨宿主搬移，
                请在对应宿主内 adopt / 使用 Overlay 包装）。
            RuntimeError: 该实例已被 dispose（终态）。
        """
        if not isinstance(component, Component):
            raise TypeError(f"show_overlay expects a Component, got {type(component).__name__}")

        declaring_host = self._declaring_host(component)
        if declaring_host is not None and declaring_host is not self.overlay_host:
            declaring_window = declaring_host.get_root_window()
            if declaring_window is not None and declaring_window is not self:
                raise ValueError(
                    "cannot show a component declared in another window; "
                    "remove or unmount it there first, then create or remount it in this window"
                )
            raise ValueError(
                "Component is declared inside a nested OverlayHost; "
                "use Overlay.of(component).adopt(...) or declare it in the root host"
            )

        resolved_owner = owner
        if resolved_owner is None:
            # 已采用组件保留既有声明者（重复 show 不改变归属）；否则归 Window
            if self.overlay_host.is_overlay_component(component) and component._logical_parent is not None:
                resolved_owner = component._logical_parent
            else:
                resolved_owner = self
        return self.overlay_host.adopt(
            component,
            layer=layer,
            placement=placement,
            barrier=barrier,
            dismiss_on_outside_click=dismiss_on_outside_click,
            consume_outside_press=consume_outside_press,
            owner=resolved_owner,
        )

    @property
    def overlays(self) -> tuple:
        """当前浮层组件（z 序：条目插入序，自底向顶，只读快照）"""
        return tuple(self.overlay_host.active_overlay_components())

    # ==================== 窗口级服务（O3.2+） ====================

    def _get_service(self, name: str):
        service = self._services.get(name)
        if service is None:
            raise RuntimeError(
                f"Window service {name!r} is unavailable (window closed or service missing)"
            )
        return service

    @property
    def message(self) -> MessageService:
        """全局消息服务（懒创建，窗口级、跨页面）。"""
        return cast(MessageService, self._get_service("message"))

    @property
    def notification(self) -> NotificationService:
        """全局通知服务（懒创建，窗口级、跨页面）。"""
        return cast(NotificationService, self._get_service("notification"))

    @property
    def loading(self) -> LoadingService:
        """全局 loading 服务（引用计数，默认阻塞交互；blocking=False 穿透）。"""
        return cast(LoadingService, self._get_service("loading"))

    @property
    def modal(self) -> ModalService:
        """完整模态服务（与自定义 Modal 共用 modal 层）。"""
        return cast(ModalService, self._get_service("modal"))

    @property
    def modal_mask(self) -> ModalMaskService:
        """裸遮罩命令式入口（无标题/按钮，内容由 child 决定）。"""
        return cast(ModalMaskService, self._get_service("modal_mask"))

    @property
    def fullscreen(self) -> FullscreenService:
        """全屏服务（单实例复用，enter/exit/toggle）。"""
        return cast(FullscreenService, self._get_service("fullscreen"))

    @property
    def drawer(self) -> DrawerService:
        """抽屉命令式入口（modal 层，关闭后自动销毁）。"""
        return cast(DrawerService, self._get_service("drawer"))

    @property
    def context_menu(self) -> ContextMenuService:
        """统一右键菜单入口（popover 层，点锚定，关闭后自动销毁）。"""
        return cast(ContextMenuService, self._get_service("context_menu"))

    @property
    def perf_overlay(self) -> PerfOverlayService:
        """实时性能浮层服务（tooltip 层；show/hide/toggle，FPS 波动图 + 帧耗时）。"""
        return cast(PerfOverlayService, self._get_service("perf_overlay"))

    def set_icon(self, icon, width: int = 0, height: int = 0) -> bool:
        """
        设置窗口图标（统一接口，内部自动判断类型）

        支持多种输入类型：
        - str: 图标文件路径（.ico 文件）
        - bytes/bytearray: BGRA 格式像素数据（需指定 width/height）
        - 平台原生句柄: Windows HICON 等

        Args:
            icon: 图标来源（路径字符串 / BGRA 字节数据 / 平台句柄）
            width: 图标宽度（仅 bytes 类型需要）
            height: 图标高度（仅 bytes 类型需要）

        Returns:
            是否成功
        """
        if self._platform_window is None:
            return False

        result = self._platform_window.set_icon(icon, width, height)
        if result:
            # 直接写缓存字段：icon_path setter 会再调一次平台 set_icon，
            # 导致图标被加载两次且首个 HICON 泄漏。
            self._icon_path = icon if isinstance(icon, str) else None

            # 同步更新托盘图标
            if self._tray.bound and self._system:
                self._system.tray.set_icon(icon, width, height)

        return result  # type: ignore[no-any-return]

    # ==================== 渲染管线（委托 WindowRenderPipeline） ====================

    def _layer_dirty_reports(self, component: Component) -> List[tuple]:
        """归因组件所属视觉组并给出保守脏区提示（详见 WindowRenderPipeline）"""
        return self._pipeline.layer_dirty_reports(component)

    def request_repaint_from(self, component: Component) -> None:
        """组件级重绘请求入口（Component.request_repaint 的统一落点）"""
        self._pipeline.request_repaint_from(component)

    def request_layout_from(self, component: Component) -> None:
        """组件级重布局请求入口（Component.request_layout 的统一落点）"""
        self._pipeline.request_layout_from(component)

    def _on_paint(self, hwnd):
        """帧绘制入口（委托 WindowRenderPipeline）"""
        self._pipeline.on_paint(hwnd)

    def _suspend_frame_loop(self):
        """挂起帧循环（最小化时调用）：停止动画帧定时器"""
        self._pipeline.suspend_frame_loop()

    def _resume_frame_loop(self):
        """恢复帧循环（最小化恢复/最大化时调用）"""
        self._pipeline.resume_frame_loop()

    # ==================== 事件与 IME（委托 WindowEventRouter） ====================

    def _dispatch_event(self, event, target, bubble: bool = True):
        """统一的事件分发入口（委托 EventDispatcher，保留兼容签名）"""
        self._event_router.dispatch_event(event, target, bubble)

    def _route_event(self, event):
        """事件路由主体（由 handle_event 调用）"""
        self._event_router.route_event(event)

    def handle_event(self, event):
        """统一事件入口（三阶段事件流；详见 WindowEventRouter.handle_event）"""
        self._event_router.handle_event(event)

    def _dispatch_key_event(self, event):
        """键盘事件统一派发（KEY_DOWN / KEY_UP 共用）"""
        self._event_router.dispatch_key_event(event)

    def handle_keyboard_event(self, event):
        """处理键盘事件（KEY_DOWN / KEY_UP 直呼入口）"""
        return self._event_router.handle_keyboard_event(event)

    def handle_char_input(self, char_code: int) -> bool:
        """处理字符输入（由平台层调用）"""
        return self._event_router.handle_char_input(char_code)

    def handle_ime_composition(self, composition_text: str):
        """处理 IME 组合事件（由平台层调用）"""
        self._event_router.handle_ime_composition(composition_text)

    def handle_ime_composition_end(self, final_text: str):
        """处理 IME 组合结束事件（由平台层调用）"""
        self._event_router.handle_ime_composition_end(final_text)

    def handle_ime_end_composition(self):
        """处理 IME 结束组合事件（由平台层调用）"""
        self._event_router.handle_ime_end_composition()

    def _synthesize_click_event(self, mouse_data, target):
        """合成点击事件（委托 ClickSynthesizer）"""
        self._event_router.synthesize_click_event(mouse_data, target)

    def handle_mouse_tracking(self, event, current_component):
        """处理鼠标移入/移出追踪（委托 EventDispatcher）"""
        self._event_router.handle_mouse_tracking(event, current_component)

    def _is_component_interactive(self, component: Optional[Component]) -> bool:
        """组件当前是否可接收交互：可见、仍在树内、未被 barrier 浮层遮挡。"""
        return self._event_router.is_component_interactive(component)

    def _focused_interactive_component(self) -> Optional[Component]:
        """当前焦点组件；已不可交互时清除焦点并返回 None。"""
        return self._event_router.focused_interactive_component()

    def refresh_overlay_interaction(self) -> None:
        """浮层出现/隐藏/重排后校正焦点、鼠标捕获与悬停态。"""
        self._event_router.refresh_overlay_interaction()

    def clear_click_down(self, button: str = "left") -> None:
        """取消尚未释放的鼠标按下目标（手势消费该击，不再合成 CLICK）。"""
        self._event_router.clear_click_down(button)

    def refresh_interaction(self) -> None:
        """路由页进入 / 退出过渡等交互态变化后校正焦点、捕获与悬停。"""
        self._event_router.refresh_interaction()

    def _on_mouse_capture_changed(self, captured: bool):
        """FocusManager 鼠标捕获钩子：打通平台层 SetCapture/ReleaseCapture"""
        self._event_router.mouse_capture_changed(captured)

    def handle_capture_lost(self):
        """平台通知：鼠标捕获被系统夺走（WM_CAPTURECHANGED）"""
        self._event_router.handle_capture_lost()

    def handle_mouse_leave(self):
        """处理鼠标离开窗口客户区（由平台层 WM_MOUSELEAVE 调用）"""
        self._event_router.handle_mouse_leave()

    # ==================== IRootHost 窄接口（平台层调用，不暴露私有状态） ====================

    def dispatch_event(self, event: Event) -> None:
        """投递平台事件到窗口事件循环（与组件事件共用同一队列顺序）

        平台事件与帧交付同为 ``HIGH``：同优先级 FIFO 保证已入队的输入/平台
        事件先于后到的帧回调处理，同时不被普通 UI 回调挤压。
        """
        self.event_loop.post_event(lambda: self.handle_event(event), TaskPriority.HIGH)

    def on_paint_requested(self, hwnd):
        """平台请求立即绘制（WM_PAINT 等同步路径）"""
        self._on_paint(hwnd)

    def on_animation_timer(self) -> None:
        """动画帧定时器到达（模拟 VSync）：重置帧调度标志并请求重绘"""
        self._frame_scheduled = False
        if self._platform_window is not None:
            self._platform_window.invalidate_rect()

    def post_frame_callback(self, callback: Callable[[], None]) -> None:
        """IRootHost：帧节拍线程 → UI 事件循环投递（线程安全）

        帧交付使用 ``HIGH`` 优先级：它必须与用户输入同级、先于普通 UI 回调
        执行。用默认 ``NORMAL`` 时，队列里只要积压了成千上万条普通回调
        （后台任务高频 ``post_event``），本帧就会排在它们之后，表现为
        "界面卡住不动"而不是掉帧。

        与 ``dispatch_event`` 共用同一事件队列与优先级序：同优先级内仍是
        FIFO，先入队的输入事件先于帧交付执行（顺序不变，只是不再被普通
        回调挤压）。
        """
        self.event_loop.post_event(callback, TaskPriority.HIGH)

    def on_timer(self, timer_id: int) -> None:
        """通用定时器到达：转发给组件树"""
        self._on_timer(timer_id)

    def on_pointer_leave(self) -> None:
        """鼠标离开窗口客户区（WM_MOUSELEAVE）：投递到事件循环（输入级 HIGH）"""
        self.event_loop.post_event(self.handle_mouse_leave, TaskPriority.HIGH)

    def on_capture_lost(self) -> None:
        """鼠标捕获被系统夺走（WM_CAPTURECHANGED）：投递到事件循环（输入级 HIGH）"""
        self.event_loop.post_event(self.handle_capture_lost, TaskPriority.HIGH)

    def _notify_activation(self) -> None:
        """平台焦点/前台事件：更新 App 的 active window（组件归属不依赖它）。"""
        if self._app is not None:
            self._app._set_active_window(self)
        else:
            set_active_window(self)

    # ==================== 平台绑定（headless / 嵌入式宿主公开接入点） ====================

    def attach_platform(self, platform_window, renderer=None):
        """附加平台窗口：注册根组件、注册事件、挂载组件树

        供 headless 测试与嵌入式宿主使用的公开接入点，避免私有属性注入。
        ``run()`` 内部也通过此方法绑定平台窗口。

        注意：attach 本身只做绑定与挂载；默认图标 / 标题栏 / 文件拖放等
        「附加后配置」由 ``_finalize_platform_setup()`` 统一应用（``run()``
        自动调用，嵌入式宿主如需同等行为请自行调用一次）。

        Args:
            platform_window: IWindow 实现实例
            renderer: 可选渲染器；None 表示保留当前渲染器

        Returns:
            之前的 (platform_window, hwnd, renderer) 绑定，``detach_platform`` 会恢复它
        """
        previous = (self._platform_window, self.hwnd, self._renderer)
        previous_owns = self._owns_renderer
        self._platform_window = platform_window
        self.hwnd = platform_window.handle
        if renderer is not None and renderer is not self._renderer:
            # 注入实例归调用方：窗口不得在 close 时 shutdown 它
            self._renderer = renderer
            self._owns_renderer = False
        platform_window.register_root_component(self)
        if self._size_constraints_spec is not None:
            platform_window.set_size_constraints(*self._size_constraints_spec)
        self.mount()
        self._platform_binding = previous
        self._platform_binding_owns_renderer = previous_owns
        return previous

    def detach_platform(self):
        """卸载组件树并恢复 ``attach_platform`` 之前的平台绑定"""
        self.unmount()
        previous = self._platform_binding
        previous_owns = self._platform_binding_owns_renderer
        self._platform_binding = None
        self._platform_binding_owns_renderer = None
        if previous is not None:
            self._platform_window, self.hwnd, self._renderer = previous
            if previous_owns is not None:
                self._owns_renderer = previous_owns
        else:
            self._platform_window = None
            self.hwnd = None

    def _finalize_platform_setup(self, *, apply_chrome: bool = True):
        """附加平台窗口后的通用配置（``open()`` 自动调用；嵌入式宿主可复用）

        - 默认图标（未指定 ``icon_path`` 时使用内置图标）
        - 标题栏可见性 + 系统边框可见性 + 圆角（仅 ``apply_chrome=True``：
          ``open()`` 已通过 :class:`WindowSpec` 在创建期应用，传 ``False`` 跳过；
          嵌入式宿主后附加平台窗口时用默认 ``True`` 下发构造期装饰配置）
        - 文件拖放自动启用（构造时已提供 ``on_drop_files`` 回调；运行期后赋值
          请显式调用 ``enable_file_drop()``）
        - 托盘模式对话框宿主窗口同步
        """
        platform_window = self._platform_window
        if platform_window is None:
            return

        # 默认图标（类级缓存，进程内只生成一次）
        if not self.icon_path:
            if Window._default_icon_data is None:
                Window._default_icon_data = Window._generate_default_icon(Window._default_icon_size)
            platform_window.set_icon(
                Window._default_icon_data, Window._default_icon_size, Window._default_icon_size
            )

        if apply_chrome:
            # 标题栏 / 系统边框：两个维度独立下发（平台按组合语义应用样式）
            platform_window.set_title_bar_visible(self._title_bar)
            set_frame = getattr(platform_window, "set_frame_visible", None)
            if set_frame is not None:
                set_frame(self._frame)

            # 圆角：仅无边框窗口可见生效；0 表示直角（显式下发一次，便于平台清理旧区域）
            platform_window.set_corner_radius(self._corner_radius)

        # 文件拖放：构造时提供回调则自动启用（平台层 DragAcceptFiles）
        if self.on_drop_files is not None:
            platform_window.enable_file_drop(True)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        """
        Window 布局方法

        Window 作为根组件，其尺寸由操作系统决定（窗口大小）。
        这个方法主要用于：
        1. 确保 Window 的尺寸符合约束
        2. 为子组件创建约束并布局它们
        3. 返回 Window 的实际尺寸

        注意：
        - Window 的 width/height 通常由窗口管理器设置
        - 在实际渲染时，_on_paint() 会直接调用子组件的 layout()
        - 这个方法提供了一个标准的布局入口，符合 Flutter 风格
        """
        # 根窗口尺寸以 OS 为准：布局只做约束闭合，且不得反向调用平台 set_size。
        # 直接写私有字段（公开 setter 会同步平台窗口尺寸，soft 约束下把
        # OS 窗口改小）。
        new_width, new_height = constraints.constrain(float(self._width), float(self._height))
        self._width = int(new_width)
        self._height = int(new_height)

        # 如果有子组件，为它们创建约束并布局
        if self._children:
            # OverlayHost 贴合窗口；内容/浮层子组件的 loose 约束由层内部下发
            child_constraints = BoxConstraints.tight(self.width, self.height)

            # 布局所有直接子组件（当前恒为 OverlayHost）
            for child in self._children:
                if child.visible:
                    # 递归布局：constraints go down, sizes go up
                    child_w, child_h = child.layout(child_constraints)
                    # 设置子组件位置为 (0, 0)
                    child.set_bounds_internal(0, 0, child_w, child_h)

        return (self.width, self.height)

    def _current_dpi_scale(self) -> float:
        """平台 DPI 缩放（headless / 平台不可用时回退 1.0）。"""
        getter = getattr(self._platform_window, "get_dpi_scale", None)
        if getter is None:
            return 1.0
        try:
            return float(getter())
        except Exception:
            return 1.0

    def _notify_resize(self, old_width: int, old_height: int, new_width: int, new_height: int):
        """通知组件层窗口尺寸变化

        当窗口尺寸发生变化时：
        1. 先同步 MediaQueryData（组件钩子内 MediaQuery.of() 读到新尺寸）
        2. 调用 Window 自身的 on_resize 回调
        3. 递归通知所有子组件（调用 on_window_resize 钩子）
        """
        if (int(old_width), int(old_height)) == (int(new_width), int(new_height)):
            # 平台同步回调可能在逻辑尺寸已更新后才到达（old 读到新值）：
            # 无变化不重复通知，避免 on_resize 收到 (new,new) 伪事件。
            return
        # 1. 同步 MediaQueryData（须先于回调，保证 of() 读到本次新尺寸）
        dpi_scale = self._current_dpi_scale()
        if self._media_query_data is None:
            from ..media_query import MediaQueryData

            self._media_query_data = MediaQueryData(
                width=new_width, height=new_height, dpi_scale=dpi_scale
            )
        else:
            self._media_query_data.update(new_width, new_height, dpi_scale=dpi_scale)

        # 2. 调用 Window 级别的 on_resize 回调
        if self.on_resize:
            try:
                self.on_resize(new_width, new_height, old_width, old_height)
            except Exception as e:
                logger.error("[Window] on_resize callback error: %s", e)

        # 3. 递归通知子组件
        def _notify_component(comp):
            if hasattr(comp, "on_window_resize") and callable(comp.on_window_resize):
                try:
                    comp.on_window_resize(new_width, new_height, old_width, old_height)
                except Exception as e:
                    logger.error("[Window] on_window_resize error in %s: %s", type(comp).__name__, e)
            for child in getattr(comp, "all_children", comp._children):
                _notify_component(child)

        for child in self._children:
            _notify_component(child)

    def _get_bg_color(self) -> Color:
        """获取背景色 Color 对象（主题 token 已是 Color 实例）"""
        return theme_manager.current_theme.bg_container

    def _on_theme_changed(self, theme_name: str):
        """主题切换回调：强制整窗重布局 + 重绘（对齐 antd ConfigProvider 行为）"""
        self._needs_layout = True
        self._force_remeasure = True
        self.request_repaint()

    def _clear_measure_caches(self):
        """递归清理组件文本测量缓存（DPI/主题/缩放变化时由 _force_remeasure 触发）"""

        def clear(comp):
            if hasattr(comp, "_measured_size"):
                comp._measured_size = None
            if hasattr(comp, "_layout_cache_key"):
                comp._layout_cache_key = None
            # ``_lines`` 只是部分组件的排版缓存（Text 的折行结果）；Console 用它存放
            # 用户日志数据，清空会丢内容（历史 bug：切主题/改 DPI 后日志消失）。
            if hasattr(comp, "_lines") and getattr(comp, "_lines_are_measure_cache", True):
                comp._lines = []
            if hasattr(comp, "_line_heights"):
                comp._line_heights = []
            if hasattr(comp, "_selection_rects"):
                comp._selection_rects = None
            if hasattr(comp, "_text_size"):
                comp._text_size = None
            if hasattr(comp, "_text_metrics"):
                comp._text_metrics = None
            # 组件自有度量缓存（如 Console 的折行度量）在此统一失效
            hook = getattr(comp, "_on_measure_cache_cleared", None)
            if hook is not None:
                hook()
            for child in getattr(comp, "all_children", []):
                clear(child)

        clear(self)

    def _on_timer(self, timer_id: int):
        """✅ 定时器事件处理 - 转发给组件自己处理"""

        # 递归查找并通知有定时器的组件
        def notify_components(comp):
            # 调用组件的 on_timer 方法
            if hasattr(comp, "on_timer"):
                comp.on_timer(timer_id)

            # 递归处理子组件
            for c in getattr(comp, "children", []):
                notify_components(c)

        manager = self.overlay_host
        for child in manager._content_components():
            if child.visible:
                notify_components(child)
        for comp in manager.active_overlay_components():
            if comp.visible:
                notify_components(comp)

    def close(self):
        """
        关闭窗口并清理所有窗口级资源（幂等）

        多窗口架构下 close() **只关闭自身**：
        - 注销 App 窗口注册与 active window；
        - 清理服务 / 组件树 / 动画 / 焦点 / 定时器 / 浮层 / 主题监听；
        - 释放窗口级 renderer 资源（自有实例 shutdown）；
        - 销毁平台窗口。

        进程级 EventLoop / IMessageLoop / system / D2D 共享工厂由 App 统一
        在最后一个窗口关闭或显式 quit() 时释放。关闭后的窗口不可重新打开。
        """
        if self._closed:
            return
        self._closed = True
        self._close_in_progress = True

        app = self._app
        platform_window = self._platform_window

        self._dispose_window_resources()

        # ✅ 销毁窗口
        if platform_window is not None:
            try:
                platform_window.destroy()
            except Exception as e:
                logger.error("[WINDOW CLOSE] Error destroying window: %s", e)

        # 平台窗口销毁后再释放自有 renderer 实例（DComp/D2D 表面先于工厂）
        self._shutdown_owned_renderer()

        removed = app._unregister(self) if app is not None else False
        if app is not None and removed:
            app._on_window_closed(self)
        elif app is None and get_active_window() is self:
            set_active_window(None)

        # ✅ 重置窗口状态
        self.hwnd = None
        self._platform_window = None
        self._platform_binding = None
        self._close_in_progress = False
        self._fire_window_destroy_callback()

    def _fire_window_destroy_callback(self) -> None:
        """触发 on_window_destroy（close / 平台销毁两条路径共用，仅一次）。

        平台 WM_DESTROY 以事件形式异步入队，quit/shutdown 路径下队列可能
        不再被处理；由 close() 在清理完成后兜底触发，保证回调不丢失。
        """
        if self._destroy_notified:
            return
        self._destroy_notified = True
        if self.on_window_destroy:
            try:
                self.on_window_destroy()
            except Exception:
                logger.exception("[WINDOW] on_window_destroy callback error")

    def _dispose_window_resources(self) -> None:
        """释放窗口级运行时资源（close / 平台销毁路径共用，幂等）。"""
        if self._resources_disposed:
            return
        self._resources_disposed = True

        # 托盘只在当前窗口绑定/owner 时释放；App 级托盘由 App 维护
        self._tray.release()

        # 组件树 / 服务 / 动画 / 焦点 / renderer 窗口资源
        self._teardown_window_runtime()

        timer_manager = getattr(self, "timer_manager", None)
        if timer_manager is not None:
            timer_manager.clear_all_timers()

        perf_stats = getattr(self, "perf_stats", None)
        if perf_stats is not None:
            perf_stats.reset()

        theme_manager.remove_listener(self._on_theme_changed)

        self.overlay_host.clear()

    def _teardown_window_runtime(self):
        """释放窗口级运行时资源（close / 平台销毁路径共用，幂等）

        - 卸载组件树与浮层（订阅 / 生命周期钩子）
        - 清理动画管理器 / 焦点管理器
        - 释放窗口级渲染资源（``renderer.cleanup(hwnd)``，内部 pop，重复调用为 no-op）

        自有 renderer 的 ``shutdown()`` 不在这里执行：必须等平台窗口销毁后
        再释放工厂/合成设备（见 ``close`` / ``_on_destroy``）。
        """
        self.unmount()
        if hasattr(self, "animation_manager"):
            self.animation_manager.cleanup()
        self.focus_manager.cleanup()
        if self._renderer is not None and self.hwnd:
            self._renderer.cleanup(self.hwnd)

    def _shutdown_owned_renderer(self) -> None:
        """释放自有 renderer 实例（注入实例归调用方；幂等）。"""
        if self._owns_renderer and self._renderer is not None and not self._renderer_shutdown:
            try:
                self._renderer.shutdown()
            finally:
                self._renderer_shutdown = True

    def _on_destroy(self):
        """平台销毁事件处理（幂等）

        与 close() 共用窗口级清理段；只注销自身，不停止进程循环。
        最后一个窗口由 App 的退出策略处理。
        """
        if self._destroyed:
            return
        self._destroyed = True
        self._closed = True

        # ✅ 打印性能报告（如果启用了性能统计）
        perf_stats = getattr(self, "perf_stats", None)
        if perf_stats is not None:
            perf_stats.print_full_report()

        app = self._app
        self._dispose_window_resources()
        # 平台窗口已销毁（WM_DESTROY 路径），此时再释放自有 renderer；
        # close() 正在销毁时跳过，由 close() 在 destroy 返回后统一释放。
        if not self._close_in_progress:
            self._shutdown_owned_renderer()

        removed = app._unregister(self) if app is not None else False
        if app is not None and removed:
            app._on_window_closed(self)
        elif app is None and get_active_window() is self:
            set_active_window(None)

        self.hwnd = None
        self._platform_window = None
        self._platform_binding = None
        self._fire_window_destroy_callback()

    # ==================== 托盘功能（委托 WindowTrayController） ====================

    @property
    def _tray_bound(self) -> bool:
        """兼容只读属性：是否已绑定托盘"""
        return self._tray.bound

    @property
    def _start_minimized(self) -> bool:
        """兼容只读属性：启动时是否最小化到托盘"""
        return self._tray.start_minimized

    @property
    def _hidden_to_tray(self) -> bool:
        """兼容只读属性：窗口是否已隐藏到托盘"""
        return self._tray.hidden

    def bind_tray(
        self,
        tooltip: Optional[str] = None,
        icon=None,
        icon_width: int = 0,
        icon_height: int = 0,
        on_double_click: Optional[Callable[[], None]] = None,
        on_activate: Optional[Callable[[ActivationReason], None]] = None,
        menu_items: Optional[List[TrayMenuItem]] = None,
        start_minimized: bool = False,
    ) -> bool:
        """绑定系统托盘，启用「关闭窗口隐藏到托盘」流程（详见 WindowTrayController.bind）

        应在 ``run()`` / ``open()`` 之前调用。App 已存在时复用应用级单图标与
        多窗口菜单；App 尚未创建（如 ``Window.run()`` 之前）时图标由本窗口
        独立管理，窗口关闭时隐藏。绑定成功返回 True；当前后端不支持托盘时返回 False。
        """
        return self._tray.bind(
            tooltip=tooltip,
            icon=icon,
            icon_width=icon_width,
            icon_height=icon_height,
            on_double_click=on_double_click,
            on_activate=on_activate,
            menu_items=menu_items,
            start_minimized=start_minimized,
        )

    def hide_to_tray(self):
        """隐藏窗口到系统托盘"""
        self._tray.hide_to_tray()

    def show_from_tray(self):
        """从系统托盘恢复窗口"""
        self._tray.show_from_tray()

    def is_hidden_to_tray(self) -> bool:
        """检查窗口是否隐藏在托盘中"""
        return self._tray.is_hidden_to_tray()

    # ==================== 系统服务（已迁移至全局单例）====================
    # 文件/文件夹/确认框优先用 ``window.system_dialogs``（自动传入当前窗口 owner）；
    # 托盘通知、自启动、剪贴板等全局服务用 get_system()：
    #     window.system_dialogs.open_file(...)
    #     window.system_dialogs.show_confirm(...)
    #     from tiny_gui.platform import get_system
    #     get_system().tray.show_notification(...)
    #     get_system().autostart.enable(...)
    #     get_system().clipboard.set_text(...)
