"""App：进程内 UI 运行时（多窗口）

App 持有唯一的 ``EventLoop`` 与线程级 ``IMessageLoop``，窗口只是注册项。
窗口的焦点、动画、定时器、浮层、服务与渲染器仍保持 per-window。

公开入口::

    app = App()
    app.create_window(title="A", width=800, height=600, child=...)
    app.create_window(title="B", width=400, height=300, child=...)
    app.run()

单窗口兼容入口 ``Window.run()`` 会在内部创建隐式 App。
"""

import threading
from functools import partial
from typing import TYPE_CHECKING, Any, Callable, List, Optional, Tuple

from ..core import EventLoop
from ..core.app_context import (
    get_current_app,
    set_active_window,
    set_current_app,
)
from ..core.logger import logger
from ..platform.system import TrayMenuItem
from .motion import refresh_system_motion_preference

if TYPE_CHECKING:
    from .window import Window

# 自动级联起点与步长（逻辑像素，屏幕坐标）：多窗口未显式指定位置时避免完全重叠。
_DEFAULT_WINDOW_X = 100
_DEFAULT_WINDOW_Y = 100
_CASCADE_STEP = 30
_CASCADE_SLOTS = 10


class App:
    """进程内 UI 运行时：一个 EventLoop + 一个平台消息循环 + 窗口注册表。"""

    def __init__(
        self,
        *,
        quit_on_last_window_closed: bool = True,
        event_loop: Optional[EventLoop] = None,
        message_loop: Optional[Any] = None,
        on_app_foreground: Optional[Callable[[], None]] = None,
        on_app_background: Optional[Callable[[], None]] = None,
    ) -> None:
        self._ui_thread_id = threading.get_ident()
        self._event_loop = event_loop if event_loop is not None else EventLoop()
        self._message_loop = message_loop
        self._message_loop_stopped = False
        self._windows: List["Window"] = []
        self._mru: List["Window"] = []
        self._active_window: Optional["Window"] = None
        self._cascade_index = 0
        self._quit_on_last_window_closed = bool(quit_on_last_window_closed)
        self._running = False
        self._quit_requested = False
        self._exit_code = 0
        self._shutdown_done = False
        self._closing_all = False
        # 应用级前后台状态单一事实来源：平台可能向所有顶层窗口各发一次
        # WM_ACTIVATEAPP，UI 层在此去重，回调每个真实状态变化只触发一次。
        self._is_foreground = False
        self.on_app_foreground = on_app_foreground
        self.on_app_background = on_app_background

        # 应用级托盘（单图标 / 多窗口菜单）。Window.bind_tray 会复用该配置。
        self._tray_configured = False
        self._tray_explicit = False
        self._tray_system: Optional[Any] = None
        self._tray_tooltip = ""
        self._tray_icon: Any = None
        self._tray_icon_width = 0
        self._tray_icon_height = 0
        self._tray_menu_items: Optional[List[TrayMenuItem]] = None
        self._tray_on_double_click: Optional[Callable[[], None]] = None
        self._tray_on_activate: Optional[Callable[[Any], None]] = None

        previous = get_current_app()
        if previous is not None and previous is not self and not previous._shutdown_done:
            raise RuntimeError(
                "Multiple active App instances are not supported; "
                "shut down the previous App before creating a new one"
            )
        set_current_app(self)

    # ==================== 基本属性 ====================

    @property
    def event_loop(self) -> EventLoop:
        return self._event_loop

    @property
    def windows(self) -> Tuple["Window", ...]:
        """已登记窗口（插入序）。"""
        return tuple(self._windows)

    @property
    def active_window(self) -> Optional["Window"]:
        """最近获得焦点的窗口（MRU）；无窗口时为 None。"""
        return self._active_window

    @property
    def quit_on_last_window_closed(self) -> bool:
        return self._quit_on_last_window_closed

    @quit_on_last_window_closed.setter
    def quit_on_last_window_closed(self, value: bool) -> None:
        self._quit_on_last_window_closed = bool(value)

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def is_shutdown(self) -> bool:
        return self._shutdown_done

    @property
    def is_foreground(self) -> bool:
        """应用是否处于前台（由 APP_FOREGROUND / APP_BACKGROUND 事件驱动）。"""
        return bool(self._is_foreground)

    # ==================== 窗口注册 ====================

    def create_window(self, *, open: bool = True, **window_kwargs: Any) -> "Window":
        """构造窗口并默认立即打开；``open=False`` 供先配置托盘再手动 open。

        未显式指定 ``x`` / ``y`` 时按创建序自动级联（30px 步长），避免多窗口完全重叠。
        """
        self._assert_ui_thread("create_window")
        self._assert_not_shutdown("create_window")
        from .window import Window

        x = window_kwargs.get("x")
        y = window_kwargs.get("y")
        if x is None or y is None:
            cascade_x, cascade_y = self._next_window_position()
            window_kwargs["x"] = cascade_x if x is None else x
            window_kwargs["y"] = cascade_y if y is None else y

        window = Window(app=self, **window_kwargs)
        if open:
            window.open()
        return window

    def _next_window_position(self) -> Tuple[int, int]:
        index = self._cascade_index % _CASCADE_SLOTS
        self._cascade_index += 1
        offset = index * _CASCADE_STEP
        return (_DEFAULT_WINDOW_X + offset, _DEFAULT_WINDOW_Y + offset)

    def attach_window(self, window: "Window") -> "Window":
        """登记一个已由宿主 attach/mount 的窗口，不创建平台窗口。

        用于嵌入式宿主与 headless 测试。窗口必须尚未关闭；若它已有自己的
        EventLoop 且队列非空，拒绝登记以避免静默丢任务。
        """
        self._assert_ui_thread("attach_window")
        self._assert_not_shutdown("attach_window")
        if window._closed:
            raise RuntimeError("cannot attach a closed Window")
        if window in self._windows:
            return window
        existing_app = getattr(window, "_app", None)
        if existing_app is not None and existing_app is not self:
            raise RuntimeError("Window already belongs to another App")

        old_loop = getattr(window, "event_loop", None)
        if old_loop is not None and old_loop is not self._event_loop:
            pending = old_loop.get_stats().get("queue_size", 0)
            if pending:
                raise ValueError(
                    "Window has pending tasks on its own EventLoop; create it via App.create_window() "
                    "or drain the loop before attaching"
                )
            window.event_loop = self._event_loop
        window._app = self
        window.timer_manager.set_scheduler(self._event_loop.post_event)
        self._register(window)
        return window

    def _register(self, window: "Window") -> None:
        if window in self._windows:
            return
        self._windows.append(window)
        if window not in self._mru:
            self._mru.append(window)
        if self._active_window is None:
            self._set_active_window(window)
        if self._tray_configured:
            self.refresh_tray_menu()

    def _unregister(self, window: "Window") -> bool:
        if window not in self._windows:
            return False
        self._windows.remove(window)
        if window in self._mru:
            self._mru.remove(window)
        if self._active_window is window:
            next_window = self._mru[0] if self._mru else None
            self._set_active_window(next_window)
        if self._tray_configured:
            self.refresh_tray_menu()
        return True

    def _set_active_window(self, window: Optional["Window"]) -> None:
        self._active_window = window
        if window is not None:
            if window in self._mru:
                self._mru.remove(window)
            self._mru.insert(0, window)
        set_active_window(window)

    def _on_window_closed(self, window: "Window") -> None:
        if self._closing_all or self._shutdown_done:
            return
        if not self._windows and self._quit_on_last_window_closed:
            self.quit()

    def _set_app_foreground(self, foreground: bool) -> None:
        """更新应用级前后台状态并向 App / 各窗口广播一次（状态未变则忽略）。"""
        if self._shutdown_done or self._is_foreground == foreground:
            return
        self._is_foreground = foreground
        app_callback = self.on_app_foreground if foreground else self.on_app_background
        if app_callback is not None:
            try:
                app_callback()
            except Exception:
                logger.exception("[APP] on_app_%s callback error", "foreground" if foreground else "background")
        for window in list(self._windows):
            if getattr(window, "_closed", False):
                continue
            callback = window.on_app_foreground if foreground else window.on_app_background
            if callback is None:
                continue
            try:
                callback()
            except Exception:
                logger.exception(
                    "[APP] on_app_%s callback error (window=%r)",
                    "foreground" if foreground else "background",
                    window,
                )

    # ==================== 运行与退出 ====================

    def run(self) -> int:
        """阻塞运行唯一事件循环，直到 ``quit()`` / 最后窗口关闭策略触发。"""
        self._assert_ui_thread("run")
        if self._running:
            raise RuntimeError("App.run() is already running")
        if self._shutdown_done:
            raise RuntimeError("App has already been shut down")

        message_loop = self._ensure_message_loop()
        self._event_loop.set_platform_message_loop(message_loop)
        # 系统「减少动态效果」偏好（prefers-reduced-motion 等价）：真实应用启动时
        # 读取一次并缓存，作为 ui/motion.py 的默认档位来源（显式策略优先）。
        refresh_system_motion_preference()
        self._running = True
        self._quit_requested = False
        try:
            self._event_loop.run()
        finally:
            self._running = False
            self.close_all()
            self._shutdown_once()
        return self._exit_code

    def pump_once(self) -> bool:
        """非阻塞单步：泵一条平台消息并处理共享 UI 队列（headless / 嵌入）。"""
        self._assert_ui_thread("pump_once")
        if self._shutdown_done:
            return False
        # 嵌入路径没有 ``run()`` 的启动钩子：每次泵步先刷新系统「减少动态效果」
        # 偏好缓存，系统设置变化后 ``should_animate()`` 跟随（F-INFRA-12）。
        # 优先级不变：程序化 ``set_motion_tier()`` > 环境变量 > 主题 > 系统。
        refresh_system_motion_preference()
        message_loop = self._ensure_message_loop()
        self._event_loop.set_platform_message_loop(message_loop)
        should_continue = bool(message_loop.pump())
        self._event_loop.process_events()
        try:
            message_loop.drain()
        except Exception as exc:  # pragma: no cover - 平台桩异常兜底
            logger.error("[APP] drain error: %s", exc)
        self._event_loop.process_events()
        if not should_continue:
            self._message_loop_stopped = True
            self.close_all()
            self._shutdown_once()
        return should_continue

    def quit(self, exit_code: int = 0) -> None:
        """请求退出：运行中停止循环；未运行则同步关闭所有窗口并释放进程资源。"""
        self._assert_ui_thread("quit")
        self._exit_code = int(exit_code)
        self._quit_requested = True
        if self._running:
            self._event_loop.stop()
            self._stop_message_loop()
            return
        self.close_all()
        self._shutdown_once()

    def close_all(self) -> None:
        """关闭全部已登记窗口（快照遍历，幂等，可重入）。

        运行中调用与逐个关闭窗口语义一致：``quit_on_last_window_closed=True``
        会停止事件循环并走正常退出；``False`` 时事件循环继续驻留，需显式
        ``quit()``。
        """
        self._assert_ui_thread("close_all")
        if self._closing_all:
            return
        self._closing_all = True
        try:
            for window in list(reversed(self._windows)):
                try:
                    window.close()
                except Exception:
                    logger.exception("[APP] Error closing window %r", window)
            self._windows.clear()
            self._mru.clear()
            self._set_active_window(None)
        finally:
            self._closing_all = False
        if self._running and self._quit_on_last_window_closed:
            self.quit()

    def _shutdown_once(self) -> None:
        if self._shutdown_done:
            return
        self._shutdown_done = True
        self._stop_message_loop()
        self.close_all()
        if self._tray_configured and self._tray_system is not None:
            try:
                self._tray_system.tray.hide()
            except Exception:
                logger.exception("[APP] tray hide failed")
        try:
            from ..platform import shutdown_system

            shutdown_system()
        except Exception:
            logger.exception("[APP] shutdown_system failed")
        if get_current_app() is self:
            set_current_app(None)
        set_active_window(None)

    def shutdown(self) -> None:
        """显式释放 App（幂等；通常由 run()/quit() 自动调用）。"""
        self._assert_ui_thread("shutdown")
        self.close_all()
        self._shutdown_once()

    # ==================== 应用级托盘 ====================

    def bind_tray(
        self,
        *,
        tooltip: str = "",
        icon: Any = None,
        icon_width: int = 0,
        icon_height: int = 0,
        on_double_click: Optional[Callable[[], None]] = None,
        on_activate: Optional[Callable[[Any], None]] = None,
        menu_items: Optional[List[TrayMenuItem]] = None,
        show: bool = True,
    ) -> bool:
        """配置应用级单托盘图标与多窗口菜单。

        ``menu_items=None`` 时使用动态默认菜单（每个窗口一项 + 退出）。
        多次调用会更新配置；隐藏/关闭单个窗口不会销毁图标。
        ``show=False`` 时只配置不显示，之后用 ``show_tray()`` 显示。
        """
        self._assert_ui_thread("bind_tray")
        self._assert_not_shutdown("bind_tray")
        from ..platform import get_capabilities, get_system

        if not get_capabilities().tray:
            logger.warning("App.bind_tray: system tray is not supported by the current backend")
            return False

        self._tray_system = get_system()
        self._tray_tooltip = tooltip or "Tiny GUI"
        self._tray_icon = icon
        self._tray_icon_width = icon_width
        self._tray_icon_height = icon_height
        self._tray_menu_items = list(menu_items) if menu_items is not None else None
        self._tray_on_double_click = on_double_click
        self._tray_on_activate = on_activate
        self._tray_explicit = True

        menu = self._tray_menu_items if self._tray_menu_items is not None else self._build_tray_menu()
        self._tray_system.tray.init(
            tooltip=self._tray_tooltip,
            icon=icon,
            icon_width=icon_width,
            icon_height=icon_height,
            on_double_click=on_double_click or self._default_tray_double_click,
            on_activate=on_activate,
            menu_items=menu,
        )
        if show:
            self._tray_system.tray.show()
        self._tray_configured = True
        return True

    def refresh_tray_menu(self) -> None:
        """刷新应用托盘菜单（窗口打开/关闭/绑定状态变化时调用）。"""
        if not self._tray_configured or self._tray_system is None:
            return
        menu = self._tray_menu_items if self._tray_menu_items is not None else self._build_tray_menu()
        self._tray_system.tray.set_menu(menu)

    def show_tray(self) -> bool:
        """显示应用托盘图标（需已 ``bind_tray``；幂等）。未配置时返回 False。"""
        self._assert_ui_thread("show_tray")
        self._assert_not_shutdown("show_tray")
        if not self._tray_configured or self._tray_system is None:
            return False
        self._tray_system.tray.show()
        return True

    def hide_tray(self) -> bool:
        """隐藏应用托盘图标（保留配置；幂等）。未配置时返回 False。"""
        self._assert_ui_thread("hide_tray")
        self._assert_not_shutdown("hide_tray")
        if not self._tray_configured or self._tray_system is None:
            return False
        self._tray_system.tray.hide()
        return True

    def _build_tray_menu(self) -> List[TrayMenuItem]:
        items: List[TrayMenuItem] = []
        for window in self._windows:
            if window._closed:
                continue
            items.append(
                TrayMenuItem(
                    text=window.title or "窗口",
                    callback=partial(self._activate_window, window),
                )
            )
        if items:
            items.append(TrayMenuItem(separator=True))
        items.append(TrayMenuItem(text="退出", callback=self.quit))
        return items

    def _default_tray_double_click(self) -> None:
        target = self._active_window
        if target is None and self._windows:
            target = self._windows[-1]
        if target is not None:
            self._activate_window(target)

    def _activate_window(self, window: "Window") -> None:
        """激活窗口（托盘菜单 / 双击回调）：恢复 → 显示 → 聚焦。"""
        if window._closed:
            return
        if window.is_minimized():
            window.restore()
        if window.is_hidden_to_tray():
            window.show_from_tray()
        else:
            window.show()
            window.focus()
        window._notify_activation()

    def _ensure_tray_for_window(
        self,
        window: "Window",
        *,
        tooltip: str = "",
        icon: Any = None,
        icon_width: int = 0,
        icon_height: int = 0,
        on_double_click: Optional[Callable[[], None]] = None,
        on_activate: Optional[Callable[[Any], None]] = None,
        menu_items: Optional[List[TrayMenuItem]] = None,
    ) -> bool:
        """Window.bind_tray 的应用级适配：首次绑定配置图标，后续窗口共享。"""
        if self._tray_configured:
            self.refresh_tray_menu()
            if self._tray_system is not None and not self._tray_system.tray.is_visible():
                self._tray_system.tray.show()
            return True
        ok = self.bind_tray(
            tooltip=tooltip or window.title,
            icon=icon,
            icon_width=icon_width,
            icon_height=icon_height,
            # 双击默认激活当前窗口（不绑定首个窗口：该窗口关闭后双击会失效）
            on_double_click=on_double_click or self._default_tray_double_click,
            on_activate=on_activate,
            menu_items=menu_items,
        )
        self._tray_explicit = False
        return ok

    def _on_tray_window_released(self, window: "Window") -> None:
        self.refresh_tray_menu()
        if self._tray_explicit:
            return
        if not any(getattr(w, "_tray_bound", False) for w in self._windows):
            if self._tray_system is not None:
                self._tray_system.tray.hide()
            # 窗口级绑定全部释放：下次 Window.bind_tray 重新配置图标
            self._tray_configured = False

    # ==================== 内部 ====================

    def _ensure_message_loop(self) -> Any:
        if self._message_loop is None:
            from ..platform import get_message_loop

            self._message_loop = get_message_loop()
            self._message_loop_stopped = False
        return self._message_loop

    def _stop_message_loop(self) -> None:
        if self._message_loop is None or self._message_loop_stopped:
            return
        self._message_loop_stopped = True
        try:
            self._message_loop.stop()
        except Exception as exc:  # pragma: no cover - 平台清理兜底
            logger.error("[APP] message loop stop error: %s", exc)

    def _assert_ui_thread(self, action: str) -> None:
        if threading.get_ident() != self._ui_thread_id:
            raise RuntimeError(
                f"App.{action} must run on the UI thread "
                f"(app thread={self._ui_thread_id})"
            )

    def _assert_not_shutdown(self, action: str) -> None:
        if self._shutdown_done:
            raise RuntimeError(
                f"App.{action} cannot be used after the App has been shut down"
            )


__all__ = ["App"]
