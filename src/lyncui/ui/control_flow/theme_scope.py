"""ThemeScope 子树主题作用域组件。

对标 antd ``ConfigProvider`` / Flutter ``Theme`` 的局部主题：子树内组件在
挂载 / 布局 / 绘制 / 事件回调期间读取 ``theme_manager.current_theme`` 时得到
作用域主题；作用域外仍是全局主题。与 ``Provider`` 一致，采用单 child builder、
布局透传；主题沿 ``logical_parent``（声明链）继承，被浮层宿主采用的子树仍
继承声明处的主题。

使用示例：
    from lyncui.theme import SeedTokens, Theme
    from lyncui.ui import ThemeScope

    scoped = Theme(SeedTokens(name="brand", color_primary="rgb(114, 46, 209)"))
    ThemeScope(theme=scoped, child=lambda: Page())

    # 也可以按注册名引用
    theme_manager.register(scoped)
    ThemeScope(theme="brand", child=lambda: Page())
"""

from typing import Callable, Optional, Union, cast

from ...theme import Theme, theme_manager, theme_scope
from ..core import Component
from ._base import _SingleChildControlFlow


class ThemeScope(_SingleChildControlFlow):
    """子树主题作用域。

    Args:
        theme: 主题对象或已注册的主题名；只影响该子树。
        child: 子树 builder thunk（返回**单个** Component）。
        key: 组件标识键。

    主题变化（运行期赋值）会重建子树，保证构造期读取主题的组件（如 Card
    标题字号）也同步；全局 ``set_theme`` 不改变作用域主题，但作用域内组件
    仍会收到主题变更通知并在作用域主题下重建（``ThemeManager._notify``）。
    """

    _theme: Optional[Theme]
    _child_builder: Optional[Callable[[], Component]]

    @property
    def theme(self) -> Theme:
        return cast(Theme, self._theme)

    @theme.setter
    def theme(self, value: Union[Theme, str]):
        if isinstance(value, str):
            resolved = theme_manager.get(value)
        elif isinstance(value, Theme):
            resolved = value
        else:
            raise TypeError(
                "ThemeScope.theme 必须是 Theme 或已注册主题名，"
                f"收到 {type(value).__name__}"
            )
        if self._theme is resolved:
            return
        previous = self._theme
        self._theme = resolved
        # 子组件沿 logical_parent 解析 _theme_override；先更新再重建
        self._theme_override = resolved
        if self._is_mounted:
            # 旧子树在旧主题下卸载（on_unmount 读主题时语义正确），
            # 新子树在新主题下构建
            with theme_scope(previous):
                self._destroy_child()
            self._build_child()
            self.request_layout()

    @property
    def child(self) -> Optional[Callable[[], Component]]:
        return self._child_builder

    @child.setter
    def child(self, value: Optional[Callable[[], Component]]):
        if value is not None and not callable(value):
            raise TypeError(
                "ThemeScope 的 child 必须是返回 Component 的 builder 函数（thunk），"
                f"收到 {type(value).__name__}"
            )
        if value is self._child_builder:
            return
        self._child_builder = value
        if self._is_mounted:
            self._build_child()

    def __init__(
        self,
        theme: Union[Theme, str],
        child: Optional[Callable[[], Component]] = None,
        key=None,
    ):
        super().__init__(key=key)

        # property setter 依赖字段：super 后、setter 前初始化
        self._theme = None
        self._child_builder = None
        self._theme_override = None

        self.theme = theme  # type: ignore[assignment]  # setter 接受 Theme | 注册名
        self.child = child

    # ---------------- 子树构建 ----------------

    def _build_child(self) -> None:
        """在当前作用域主题下（重）建子树"""
        with theme_scope(self._theme):
            self._destroy_child()

            if self._child_builder is None:
                self.visible = False
                return

            child, owner = self._build_single_child(self._child_builder, label="child")
            assert child is not None
            self._child_owner = owner
            self.add_child(child)

        self.visible = True
        self.request_layout()

    # ---------------- 生命周期 ----------------

    def mount(self):
        with theme_scope(self._theme):
            super().mount()
            self._build_child()

    def unmount(self):
        with theme_scope(self._theme):
            self._destroy_child()
            super().unmount()

    # ---------------- 布局 ----------------

    def get_preferred_size(self):
        # 透传子组件固有尺寸（ThemeScope 是透明包装器）
        with theme_scope(self._theme):
            if self._children:
                return self._children[0].get_preferred_size()
            return (0, 0)

    def layout(self, constraints):
        # 子树布局期间保持作用域主题（layout 内读取 metrics / 主题色）
        with theme_scope(self._theme):
            return super().layout(constraints)


__all__ = ["ThemeScope"]
