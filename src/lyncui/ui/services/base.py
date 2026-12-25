"""窗口级服务基础设施（O3.1）

服务是 **per-window** 的能力 facade，不是全局单例：

- ``WindowServices`` 容器：懒创建、按 window 隔离、可注入、随窗口销毁；
- ``OverlayService`` 基类：封装 ``adopt`` / ``release`` / ``dispose``
  （owner 默认 Window / 服务自身），子类实现业务逻辑；
- 测试可 ``set`` 注入 fake 服务，禁止模块级单例。

目标模型（ADR 0004）：服务创建的消息 / 对话框仍是宿主层里的普通组件，
服务不引入第二棵树；``window.message`` / ``notification`` / ``loading`` /
``dialog`` 在 O3.2–O3.5 接入。
"""

from typing import TYPE_CHECKING, Callable, Dict, Generic, Optional, TypeVar

from ...core.logger import logger

if TYPE_CHECKING:  # pragma: no cover - 仅类型检查
    from ..core import Component
    from ..overlay import OverlayHandle, OverlayPlacement
    from ..window import Window

V = TypeVar("V", bound="Component")


class OverlayService(Generic[V]):
    """窗口级服务基类（无全局状态；随窗口销毁清理定时器/条目）。"""

    #: 服务视图默认采用的宿主层（子类覆盖）
    default_layer: Optional[str] = None
    #: 服务视图（懒创建，由 ``_ensure_view`` 采用到 ``default_layer``）
    _view: Optional[V] = None

    def __init__(self, window: "Window"):
        self._window = window
        self._disposed = False

    @property
    def window(self) -> "Window":
        return self._window

    @property
    def is_disposed(self) -> bool:
        return self._disposed

    # ==================== 宿主操作封装 ====================

    def _host(self):
        return self._window.overlay_host

    def adopt(
        self,
        component: "Component",
        *,
        layer: Optional[str] = None,
        placement: Optional["OverlayPlacement"] = None,
        barrier: Optional[bool] = None,
        dismiss_on_outside_click: bool = False,
        consume_outside_press: bool = False,
        owner: Optional["Component"] = None,
        show: bool = True,
    ) -> "OverlayHandle":
        """采用组件到宿主层（owner 默认本服务所属 Window）。"""
        handle: "OverlayHandle" = self._host().adopt(
            component,
            layer=layer,
            placement=placement,
            barrier=barrier,
            dismiss_on_outside_click=dismiss_on_outside_click,
            consume_outside_press=consume_outside_press,
            owner=owner if owner is not None else self._window,
            show=show,
        )
        return handle

    def release(self, component: "Component") -> None:
        """隐藏并保留层内实例（服务条目复用）。"""
        self._host().release(component)

    def dispose(self, component: "Component") -> None:
        """销毁层内条目（终态）。"""
        self._host().dispose(component)

    # ==================== 懒视图 ====================

    def _ensure_view(self) -> V:
        """懒创建服务视图并采用到 ``default_layer``（子类实现 ``_create_view``）。

        宿主终态销毁（``clear_children`` / owner 级联 / ``handle.dispose``）后，
        缓存的视图已出层卸载：必须丢弃并重建，否则新条目写进不可见幽灵视图。
        """
        if self._disposed:
            raise RuntimeError(f"{type(self).__name__} is disposed; window is closing or closed")
        if self._view is not None and not self._view_is_alive(self._view):
            self._view = None
        if self._view is None:
            view = self._create_view()
            # 服务视图可自带放置描述（如 PerformanceOverlay 的窗口四角停靠）；
            # 其余视图为 None，行为不变。
            self.adopt(
                view,
                layer=self.default_layer,
                placement=getattr(view, "overlay_placement", None),
            )
            self._view = view
        return self._view

    def _view_is_alive(self, view: V) -> bool:
        """视图是否仍在宿主层内（未被终态销毁）。"""
        host = getattr(self._window, "overlay_host", None)
        if host is None:
            return False
        try:
            return bool(host.is_overlay_component(view)) and getattr(view, "parent", None) is not None
        except Exception:
            return False

    def _create_view(self) -> V:
        """构建视图组件（子类实现；不负责采用到宿主）。"""
        raise NotImplementedError

    # ==================== 自动关闭定时器 ====================

    def _start_timer(self, item, delay_ms: int) -> None:
        """为条目启动一次性自动关闭定时器（``item`` 需提供 ``timer_id``/``duration``）。"""
        if item.timer_id is not None:
            return
        timer_manager = getattr(self.window, "timer_manager", None)
        if timer_manager is None:
            logger.warning("%s: 窗口未提供 timer_manager，条目不会自动关闭", type(self).__name__)
            return
        def expire():
            if item.timer_id == timer_id:
                self._close_item(item)

        timer_id = timer_manager.set_timer(expire, delay_ms)
        item.timer_id = timer_id

    def _stop_timer(self, item) -> None:
        """停止条目的自动关闭定时器（幂等）。"""
        if item.timer_id is None:
            return
        timer_manager = getattr(self.window, "timer_manager", None)
        if timer_manager is not None:
            timer_manager.kill_timer(item.timer_id)
        item.timer_id = None

    def _pause_timer(self, item) -> None:
        if item.timer_id is None:
            return
        remaining = self.window.timer_manager.get_remaining_time_ms(item.timer_id)
        self._stop_timer(item)
        item.remaining_ms = remaining if remaining is not None else 0

    def _resume_timer(self, item) -> None:
        remaining = item.remaining_ms
        item.remaining_ms = None
        if remaining is not None and not item.closing:
            self._start_timer(item, remaining)

    def _close_item(self, item) -> None:
        """定时器到点关闭条目（子类实现）。"""
        raise NotImplementedError

    # ==================== 生命周期 ====================

    def dispose_service(self) -> None:
        """销毁服务（窗口关闭 / 显式替换时调用，幂等）。"""
        if self._disposed:
            return
        self._disposed = True
        try:
            self.on_dispose()
        finally:
            self._after_dispose()

    def on_dispose(self) -> None:
        """子类清理：定时器、条目、订阅等（窗口主机此时仍可用）。"""

    def _after_dispose(self) -> None:
        """框架清理钩子（当前为空，保留给后续服务）。"""


class WindowServices:
    """一个窗口的服务容器（懒创建 / 可注入 / dispose 幂等）。"""

    def __init__(self, window: "Window"):
        self._window = window
        self._factories: Dict[str, Callable[["Window"], OverlayService]] = {}
        self._instances: Dict[str, OverlayService] = {}
        self._closed = False

    @property
    def window(self) -> "Window":
        return self._window

    @property
    def is_closed(self) -> bool:
        return self._closed

    def register_factory(
        self, name: str, factory: Callable[["Window"], OverlayService]
    ) -> None:
        """注册服务工厂（懒创建；同名覆盖用于测试/定制）。"""
        self._factories[name] = factory
        self._instances.pop(name, None)

    def set(self, name: str, service: Optional[OverlayService]) -> None:
        """直接注入/替换服务实例（``None`` = 移除）；测试注入 fake 用。"""
        if service is None:
            self._instances.pop(name, None)
            return
        self._instances[name] = service

    def has(self, name: str) -> bool:
        return name in self._instances or name in self._factories

    def get(self, name: str) -> Optional[OverlayService]:
        """取服务（懒创建）；未注册返回 None。服务已销毁时返回 None。"""
        if self._closed:
            return None
        instance = self._instances.get(name)
        if instance is not None:
            return instance
        factory = self._factories.get(name)
        if factory is None:
            return None
        instance = factory(self._window)
        self._instances[name] = instance
        return instance

    def dispose(self) -> None:
        """销毁全部服务（窗口关闭时调用；幂等）。"""
        if self._closed:
            return
        self._closed = True
        for service in list(self._instances.values()):
            try:
                service.dispose_service()
            finally:
                pass
        self._instances.clear()
        self._factories.clear()


__all__ = ["OverlayService", "WindowServices"]
