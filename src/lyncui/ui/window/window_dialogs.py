"""Window 级系统对话框门面

``ISystemDialogs`` 是进程级服务，但对话框的 owner 是每窗口概念。
本门面把当前窗口的 ``IWindow`` 作为 owner 随每次调用传入，避免把
每窗口状态存进进程单例，也避免 UI 层直接传递 ``hwnd``。
"""

from typing import TYPE_CHECKING, List, Optional, Union

from ...platform import get_system
from ...platform.system import NotificationIcon

if TYPE_CHECKING:
    from ...platform.system import ISystemDialogs
    from .window import Window


class WindowSystemDialogs:
    """按窗口绑定 owner 的系统对话框门面（由 ``Window.system_dialogs`` 返回）"""

    def __init__(self, window: "Window"):
        self._window = window

    def _dialogs(self) -> "ISystemDialogs":
        return get_system().dialogs

    def _owner(self):
        return self._window._platform_window

    def show_confirm(
        self,
        title: str,
        message: str,
        icon: NotificationIcon = NotificationIcon.NONE,
    ) -> bool:
        """显示确认对话框（模态，owner 绑定当前窗口）。

        Args:
            title: 对话框标题
            message: 正文内容
            icon: 图标类型（NotificationIcon，默认 NONE）

        Returns:
            用户点击“是/确定”返回 True；“否/取消”或失败返回 False
        """
        return self._dialogs().show_confirm(title, message, icon, owner=self._owner())

    def open_file(
        self,
        title: str = "打开文件",
        filters: Optional[list] = None,
        initial_dir: str = "",
        multi_select: bool = False,
    ) -> Optional[Union[str, List[str]]]:
        """显示文件打开对话框。

        Args:
            title: 对话框标题
            filters: 过滤器列表 ``[(显示名, "*.png;*.jpg"), ...]``
            initial_dir: 初始目录（空串表示系统默认）
            multi_select: 是否允许多选

        Returns:
            单选返回路径字符串，多选返回路径列表；用户取消返回 None
        """
        return self._dialogs().open_file(
            title=title,
            filters=filters,
            initial_dir=initial_dir,
            multi_select=multi_select,
            owner=self._owner(),
        )

    def save_file(
        self,
        title: str = "保存文件",
        filters: Optional[list] = None,
        initial_dir: str = "",
        default_extension: str = "",
        default_filename: str = "",
    ) -> Optional[str]:
        """显示文件保存对话框。

        Args:
            title: 对话框标题
            filters: 过滤器列表 ``[(显示名, "*.txt"), ...]``
            initial_dir: 初始目录（空串表示系统默认）
            default_extension: 默认扩展名（不含点，如 ``"txt"``）
            default_filename: 默认文件名

        Returns:
            目标路径；用户取消返回 None
        """
        return self._dialogs().save_file(
            title=title,
            filters=filters,
            initial_dir=initial_dir,
            default_extension=default_extension,
            default_filename=default_filename,
            owner=self._owner(),
        )

    def open_folder(self, title: str = "选择文件夹", initial_dir: str = "") -> Optional[str]:
        """显示文件夹选择对话框。

        Args:
            title: 对话框标题
            initial_dir: 初始目录（空串表示系统默认）

        Returns:
            选中文件夹路径；用户取消返回 None
        """
        return self._dialogs().open_folder(
            title=title,
            initial_dir=initial_dir,
            owner=self._owner(),
        )


__all__ = ["WindowSystemDialogs"]
