"""浮层句柄与宿主动词（O1.3 / O2.2）

``OverlayHandle`` 是操作**单个**浮层的唯一对象：

- ``close()``：隐藏并保留层内实例（可再次 ``show``）；
- ``dispose()``：摘层 + 卸载（终态）；
- ``is_open``：组件当前是否可见（退出动画期间仍为 True）；
- ``is_adopted``：组件当前是否仍在宿主层内（release 后为 False）；
- ``to_front()`` / ``to_back()``：**全局置顶 / 置底**（跨层，调整条目插入序）。

句柄不拥有组件；组件仍由声明者 / 窗口组件树持有。0.7 的
``ui/overlay_host.py::OverlayHandle`` 在 O2.2 删除并由本类取代。
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - 仅类型检查
    from ..core import Component
    from .host import OverlayHost


class OverlayHandle:
    """``OverlayHost.adopt`` / ``Window.show_overlay`` 返回的浮层句柄。"""

    def __init__(self, host: "OverlayHost", component: "Component"):
        self._host = host
        self._component = component

    @property
    def component(self) -> "Component":
        """句柄对应的浮层组件"""
        return self._component

    @property
    def host(self) -> "OverlayHost":
        """所属宿主"""
        return self._host

    @property
    def is_open(self) -> bool:
        """组件当前是否可见（与 ``component.visible`` 同源，含退出动画期间）"""
        return bool(self._component.visible)

    @property
    def is_adopted(self) -> bool:
        """组件当前是否仍在宿主层内（release 后为 False，dispose 后同样为 False）"""
        return self._host.contains(self._component)

    def close(self) -> None:
        """隐藏浮层并出层（release，保留层内实例，可再次 show）"""
        self._host.release(self._component)

    def dispose(self) -> None:
        """销毁浮层（摘层 + 卸载，终态）"""
        self._host.dispose(self._component)

    def to_front(self) -> None:
        """全局置顶（跨层：之后的绘制 / 命中 / 视觉组都排在最上）"""
        self._host.move_to_front(self._component)

    def to_back(self) -> None:
        """全局置底（跨层：沉到所有浮层之下，仍在内容区之上）"""
        self._host.move_to_back(self._component)

    def __repr__(self) -> str:
        return (
            f"OverlayHandle(component={type(self._component).__name__}, "
            f"layer={getattr(self._host.layer_for(self._component), 'name', None)!r}, "
            f"open={self.is_open}, adopted={self.is_adopted})"
        )


__all__ = ["OverlayHandle"]
