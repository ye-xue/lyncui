"""应用/窗口运行时上下文（多窗口架构）

进程级注册两个运行时引用：

- ``current_app``：当前活动的 :class:`lyncui.ui.application.App`。所有窗口共享
  该实例的 ``EventLoop``；``run_in_background`` 等核心 API 默认使用它。
- ``active_window``：最近获得焦点的窗口（MRU）。仅用于应用级命令（托盘恢复、
  对话框默认 owner 等），**不得**用于组件归属解析。

组件归属必须由组件树解析（``Component.get_root_window`` 的 owner 缓存 + 父链），
因此本模块不再是组件的窗口入口。

测试注意：两者都是进程级全局状态，``tests/conftest.py`` 的 autouse fixture
会在用例前后清理。
"""

from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from ..ui.application import App
    from ..ui.window import Window

_active_window: "Optional[Window]" = None
_current_app: "Optional[App]" = None


def set_active_window(window: "Optional[Window]") -> None:
    """设置最近获得焦点的窗口（由 App / Window 焦点事件维护）。"""
    global _active_window
    _active_window = window


def get_active_window() -> "Optional[Window]":
    """获取最近获得焦点的窗口；无窗口时为 None。"""
    return _active_window


def set_current_app(app: "Optional[App]") -> None:
    """注册当前活动的 App（由 App 构造/关闭维护）。"""
    global _current_app
    _current_app = app


def get_current_app() -> "Optional[App]":
    """获取当前活动的 App；未创建或无活动 App 时为 None。"""
    return _current_app


__all__ = [
    "set_active_window",
    "get_active_window",
    "set_current_app",
    "get_current_app",
]
