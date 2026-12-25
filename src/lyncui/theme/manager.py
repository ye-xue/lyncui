"""
主题管理系统 - Theme Manager
管理命名主题的注册与切换（set_theme 按注册名切换）

参考 Ant Design 5.x 设计，Theme 持有所有属性（扁平），
从 seeds 自动生成。DesignTokens 完全移除。
"""

from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional

from ..core.graphics import set_default_font_family
from ..core.logger import logger
from .theme import SeedTokens, Theme, resolve_primary_font_family


def _apply_font_default(theme: Theme) -> None:
    """把活动主题的 font_family 解析为 Font 默认族（进程级）。"""
    set_default_font_family(resolve_primary_font_family(theme.font_family))


#: 子树主题作用域栈（ThemeScope 经 ``theme_scope`` 压栈；绘制 / 布局 / 挂载 /
#: 事件回调期间 ``current_theme`` 读取栈顶）。栈只在一个 UI 线程上使用。
_scoped_themes: List[Theme] = []


def current_scoped_theme() -> Optional[Theme]:
    """当前生效的子树主题（无 ThemeScope 时返回 ``None``）。"""
    return _scoped_themes[-1] if _scoped_themes else None


@contextmanager
def theme_scope(theme: Optional[Theme]) -> Iterator[None]:
    """在子树操作期间临时覆盖 ``theme_manager.current_theme``。

    ``theme is None``（普通子树）或栈顶已是同一主题时为空操作，可安全嵌套；
    ``ThemeScope`` 在挂载 / 布局 / 绘制 / 事件分发边界调用。主题对象固定，
    不随全局 ``set_theme`` 改变；全局切换通知仍会到达作用域内监听器
    （``ThemeManager._notify`` 按监听器 owner 的 ``_resolved_theme`` 恢复作用域）。
    """
    if theme is None or (_scoped_themes and _scoped_themes[-1] is theme):
        yield
        return
    _scoped_themes.append(theme)
    try:
        yield
    finally:
        _scoped_themes.pop()


class ThemeManager:
    """主题管理器 - 管理多个主题并提供切换功能。"""

    def __init__(self):
        self._themes: Dict[str, Theme] = {}
        self._current_theme: Optional[Theme] = None
        self._listeners: List[Callable[[str], None]] = []
        self._component_validator: Optional[
            Callable[[Mapping[str, Mapping[str, Any]]], None]
        ] = None

    def set_component_validator(
        self, validator: Optional[Callable[[Mapping[str, Mapping[str, Any]]], None]]
    ) -> None:
        """注册组件级覆盖校验器（由 ui 层在导入时注册，避免 theme → ui 依赖）。"""
        self._component_validator = validator

    def register(self, theme: Theme):
        """注册主题（有组件覆盖时先校验，失败则不注册）。"""
        if theme.components and self._component_validator is not None:
            self._component_validator(theme.components)
        self._themes[theme.name] = theme
        if self._current_theme is None:
            self._current_theme = theme
            _apply_font_default(theme)

    def set_theme(self, name: str):
        """切换主题。

        Raises:
            ValueError: 如果主题不存在
        """
        self._current_theme = self.get(name)
        _apply_font_default(self._current_theme)
        self._notify(name)

    def get(self, name: str) -> Theme:
        """按注册名取主题（ThemeScope 接受字符串主题名时使用）。

        Raises:
            ValueError: 如果主题不存在
        """
        try:
            return self._themes[name]
        except KeyError as exc:
            raise ValueError(
                f"Theme '{name}' not registered. Available: {list(self._themes.keys())}"
            ) from exc

    @property
    def current_theme(self) -> Theme:
        """获取当前主题（子树作用域内返回 ThemeScope 主题）。"""
        if _scoped_themes:
            return _scoped_themes[-1]
        assert self._current_theme is not None, "No theme registered"
        return self._current_theme

    def add_listener(self, fn: Callable[[str], None]):
        """添加主题变更监听器。"""
        self._listeners.append(fn)

    def remove_listener(self, fn: Callable[[str], None]):
        """移除主题变更监听器。"""
        if fn in self._listeners:
            self._listeners.remove(fn)

    def _notify(self, theme_name: str):
        """通知所有监听器。

        组件监听器（``theme_manager.add_listener(self._on_theme_changed)``）在
        自身 ``_resolved_theme`` 作用域内执行：ThemeScope 子树用固定主题重建，
        不会读到全局主题；普通组件 ``_resolved_theme is None``，行为不变。
        """
        for fn in self._listeners:
            owner = getattr(fn, "__self__", None)
            scope = getattr(owner, "_resolved_theme", None)
            try:
                with theme_scope(scope):
                    fn(theme_name)
            except Exception:
                logger.exception("Theme change listener error")


# === 全局主题管理器实例 ===
theme_manager = ThemeManager()
theme_manager.register(Theme(SeedTokens(name="light", is_dark=False)))
theme_manager.register(
    Theme(
        SeedTokens(
            name="dark",
            is_dark=True,
            color_bg_base="#000000",
            color_text_base="#FFFFFF",
        )
    )
)
