"""Window 托盘控制器（T4.1 拆分）

托盘绑定状态（是否绑定 / 是否启动最小化 / 是否已隐藏）与「关闭隐藏到托盘」
流程从 ``Window`` 拆出；``Window`` 保留 ``bind_tray`` / ``hide_to_tray`` /
``show_from_tray`` / ``is_hidden_to_tray`` 公开入口（薄委托）以及
``_tray_bound`` / ``_start_minimized`` 兼容只读属性。
"""

from typing import TYPE_CHECKING, Callable, List, Optional

from ...core.logger import logger
from ...platform.system import ActivationReason, TrayMenuItem

if TYPE_CHECKING:
    from .window import Window


class WindowTrayController:
    """托盘绑定与「隐藏到托盘」状态（托盘服务本身由 platform 单例提供）"""

    def __init__(self, window: "Window"):
        self._window = window
        self.bound = False  # 是否已绑定托盘（绑定后关闭窗口隐藏到托盘）
        self.start_minimized = False  # 启动时是否最小化到托盘
        self.hidden = False  # 是否已隐藏到托盘

    def bind(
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
        """绑定系统托盘，启用「关闭窗口隐藏到托盘」流程

        应在 ``run()`` / ``open()`` 之前调用。绑定后：
        - 关闭窗口（WINDOW_CLOSE 事件）将隐藏到托盘而非退出程序
        - 托盘图标立即显示（除非 start_minimized，此时窗口隐藏、托盘可见）
        - 双击托盘图标默认恢复窗口（on_double_click 为 None 时）

        App 已存在时走应用级托盘（单图标 + 多窗口菜单，双击激活当前窗口）；
        App 尚未创建时由本窗口独立配置，窗口关闭时隐藏图标。
        """
        from ...platform import get_capabilities, get_system

        if not get_capabilities().tray:
            logger.warning("bind_tray: system tray is not supported by the current backend, binding ignored")
            return False

        window = self._window
        system = get_system()
        window._system = system
        app = getattr(window, "_app", None)

        # 解析默认值
        if tooltip is None:
            tooltip = window.title

        if icon is None:
            if window.icon_path:
                icon = window.icon_path
            elif type(window)._default_icon_data:
                icon = type(window)._default_icon_data
                icon_width = icon_width or type(window)._default_icon_size
                icon_height = icon_height or type(window)._default_icon_size

        if app is not None:
            # 应用级托盘：一个图标 + 动态多窗口菜单；后续窗口共享同一图标。
            # 双击默认交给 App（激活当前窗口），不钉死在本窗口。
            ok = app._ensure_tray_for_window(
                window,
                tooltip=tooltip,
                icon=icon,
                icon_width=icon_width,
                icon_height=icon_height,
                on_double_click=on_double_click,
                on_activate=on_activate,
                menu_items=menu_items,
            )
            if ok:
                self.bound = True
                self.start_minimized = start_minimized
            return bool(ok)

        if menu_items is None:
            menu_items = [
                TrayMenuItem(text="显示主窗口", callback=window.show_from_tray),
                TrayMenuItem(separator=True),
                TrayMenuItem(text="退出", callback=window.close),
            ]

        if on_double_click is None:
            on_double_click = window.show_from_tray

        # 一次性配置托盘并显示
        system.tray.init(
            tooltip=tooltip,
            icon=icon,
            icon_width=icon_width,
            icon_height=icon_height,
            on_double_click=on_double_click,
            on_activate=on_activate,
            menu_items=menu_items,
        )
        system.tray.show()

        self.bound = True
        self.start_minimized = start_minimized
        return True

    def hide_to_tray(self) -> None:
        """隐藏窗口到系统托盘（同时挂起帧循环，托盘隐藏后不再按 vsync 出帧）"""
        if self._window._platform_window is None:
            return

        # 托盘已由 bind 配置并显示，此处仅隐藏窗口；走 Window.hide 统一挂起帧循环
        self._window.hide()
        self.hidden = True

    def show_from_tray(self) -> None:
        """从系统托盘恢复窗口（恢复帧循环）"""
        if self._window._platform_window is None:
            return

        self._window.show()
        self._window._platform_window.focus()
        self.hidden = False

    def is_hidden_to_tray(self) -> bool:
        """检查窗口是否隐藏在托盘中"""
        return self.hidden

    def release(self) -> None:
        """关闭流程：解除本窗口的托盘绑定。

        - 单窗口（无 App）：隐藏图标并清理绑定；
        - 多窗口（App 级托盘）：只解除本窗口；没有其他绑定窗口时才隐藏图标；
        - App 创建前绑定的窗口（App 未配置托盘）：图标由本窗口独立配置，
          App 不知情，释放时直接隐藏，避免孤儿图标与失效菜单。
        """
        window = self._window
        app = getattr(window, "_app", None)
        was_bound = self.bound
        system = window._system

        self.bound = False
        self.hidden = False

        if app is not None:
            window._system = None
            if was_bound:
                if app._tray_configured:
                    app._on_tray_window_released(window)
                elif system is not None:
                    system.tray.hide()
            return

        if was_bound and system is not None:
            system.tray.hide()
        window._system = None


__all__ = ["WindowTrayController"]
