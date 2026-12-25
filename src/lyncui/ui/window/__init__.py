"""Window 子系统包。

窗口组件本体（``window.py``）与平台转发 / 事件路由 / 绘制管线 / 托盘 /
系统对话框门面按职责拆分在同一包内；对外统一通过
``lyncui.ui.window.Window``（或顶层 ``lyncui.ui.Window``）使用。
"""

from .window import Window

__all__ = ["Window"]
