"""PerfOverlay 服务（window.perf_overlay）

per-window 的实时性能浮层入口：

- ``show()``：懒创建 ``PerformanceOverlay`` 并采用到 ``tooltip`` 层（无 barrier，
  不阻断内容交互）；显示即置顶。首次显示会重置帧采样，得到干净的观测窗口。
- ``hide()`` / ``toggle()`` / ``is_visible``：显隐控制；
- ``show(target_fps=...)``：覆盖目标刷新率（默认自动读取窗口所在显示器）。

浮层可见期间由 ``Animatable`` 驱动连续帧（分层渲染下只重绘浮层视觉组），
因此 ``FPS`` 是窗口真实可达到的提交帧率；隐藏后帧循环自动空闲。
"""

from typing import TYPE_CHECKING, Optional

from .base import OverlayService

if TYPE_CHECKING:  # pragma: no cover - 仅类型检查
    from ..feedback.perf_overlay import PerformanceOverlay


class PerfOverlayService(OverlayService["PerformanceOverlay"]):
    """窗口级性能浮层服务（单实例复用）。"""

    default_layer = "tooltip"

    def __init__(self, window):
        super().__init__(window)
        self._target_fps: Optional[int] = None

    @property
    def is_visible(self) -> bool:
        """浮层当前是否可见。"""
        view = self._view
        return view is not None and bool(view.visible)

    @property
    def view(self) -> Optional["PerformanceOverlay"]:
        """当前浮层组件（尚未 show 过时为 None）。"""
        return self._view

    @property
    def target_fps(self) -> Optional[int]:
        """目标帧率覆盖（None = 自动读取刷新率）。"""
        return self._target_fps

    def set_target_fps(self, target_fps: Optional[int]) -> None:
        """设置目标帧率（None = 自动读取窗口刷新率）。

        运行期调用会同步到已创建的浮层；`None` 用于窗口移动到不同刷新率显示器后
        恢复自动跟随。
        """
        if target_fps is not None:
            value = int(target_fps)
            if value <= 0 or value > 1000:
                raise ValueError("target_fps must be in 1..1000")
            target_fps = value
        self._target_fps = target_fps
        view = self._view
        if view is not None:
            view.target_fps = target_fps

    def show(self, target_fps: Optional[int] = None) -> "PerformanceOverlay":
        """显示性能浮层（首次调用创建实例，之后复用）。

        Args:
            target_fps: 目标帧率；None 保持当前设置（默认自动读取窗口刷新率）。

        Returns:
            ``PerformanceOverlay`` 组件实例。
        """
        if self._disposed:
            raise RuntimeError("PerfOverlayService is disposed; window is closing or closed")
        if target_fps is not None:
            self.set_target_fps(target_fps)

        view = self._ensure_view()
        view.target_fps = self._target_fps
        view.restart_sampling()
        view.show()
        self._host().move_to_front(view)
        return view

    def hide(self) -> None:
        """隐藏性能浮层（保留实例与层，可再次 ``show()``）。"""
        view = self._view
        if view is not None:
            view.hide()

    def toggle(self, target_fps: Optional[int] = None) -> None:
        """翻转显隐状态（尚未创建时等价于 ``show()``）。"""
        if self.is_visible:
            self.hide()
        else:
            self.show(target_fps)

    def _create_view(self) -> "PerformanceOverlay":
        from ..feedback.perf_overlay import PerformanceOverlay

        return PerformanceOverlay(target_fps=self._target_fps)

    def on_dispose(self) -> None:
        view = self._view
        self._view = None
        if view is not None and self._view_is_alive(view):
            self.dispose(view)


__all__ = ["PerfOverlayService"]
