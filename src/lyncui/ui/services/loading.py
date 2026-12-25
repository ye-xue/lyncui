"""Loading 服务（O3.3）

``window.loading`` 是 per-window 全局 loading facade：

- ``show(text=None)`` / ``hide()``：**引用计数**（多次 show 需同样次数 hide）；
- 视图懒创建并采用到 ``"loading"`` 命名层（层预设有 barrier / focus trap）；
  ``show()`` 显示即置顶（在已打开的 modal 之后显示时盖住 modal）；
- 默认**阻塞命中/焦点**（条目声明 barrier，遮罩拦截鼠标/键盘）；视觉提示型
  场景用 ``show(blocking=False)`` 放行穿透；
- 窗口销毁时自动清理视图与计数。

局部 loading 请直接用 ``Spin`` 组件（内联），不要用本服务。
"""

from typing import TYPE_CHECKING, Optional

from ...core import Color, Rect
from ...theme import theme_manager
from .._metrics import loading_metrics
from ..core import BoxConstraints, Component
from .base import OverlayService

if TYPE_CHECKING:  # pragma: no cover
    from ...platform.rendering import IGraphicsContext


class _LoadingView(Component):
    """全窗 loading 视图：半透明遮罩 + 居中 Spin + 可选文本。

    主题色/字号在 render/layout 时动态读取（切主题无需重建）。
    遮罩默认直接使用主题 ``bg_mask`` 自带 alpha（阻塞 / 非阻塞一致，F-INFRA-05）；
    ``overlay_opacity`` 可显式覆盖（0–1，None = 不覆盖）。
    """

    def __init__(
        self,
        text: Optional[str] = None,
        blocking: bool = True,
        overlay_opacity: Optional[float] = None,
        **kwargs,
    ):
        super().__init__(**kwargs)
        from ..display import Text
        from ..feedback.loading import Spin

        self._blocking = bool(blocking)
        # 遮罩不透明度覆盖值（None = 直接使用 bg_mask 自带 alpha；见 _mask_color）
        self._overlay_opacity: Optional[float] = None
        metrics = loading_metrics()
        self._spinner_size = float(metrics["spinner_size"])
        self._gap = float(metrics["gap"])
        self._spinner = Spin(size=int(self._spinner_size))
        # 遮挡层上的文字色：text_light_solid（默认与 white 同值，但可被主题覆盖），
        # 在 layout 时重读而非构造期快照（B3-10）。
        self._label = Text("", color=theme_manager.current_theme.text_light_solid)
        self.add_child(self._spinner)
        self.add_child(self._label)
        self.set_text(text)
        self.overlay_opacity = overlay_opacity
        self.visible = False

    @property
    def blocking(self) -> bool:
        return self._blocking

    @blocking.setter
    def blocking(self, value: bool):
        value = bool(value)
        if self._blocking == value:
            return
        self._blocking = value
        self.request_layout()
        self.request_repaint()

    @property
    def text(self) -> str:
        return str(self._label.text)

    def set_text(self, text: Optional[str]) -> None:
        value = text or ""
        if self._label.text == value:
            return
        self._label.text = value
        self._label.visible = bool(value)
        self.request_layout()

    # ==================== 遮罩不透明度 ====================

    @property
    def overlay_opacity(self) -> Optional[float]:
        """遮罩不透明度覆盖值（0–1）；None（默认）= 不覆盖主题 ``bg_mask``。"""
        return self._overlay_opacity

    @overlay_opacity.setter
    def overlay_opacity(self, value: Optional[float]):
        override = None if value is None else max(0.0, min(1.0, float(value)))
        if self._overlay_opacity == override:
            return
        self._overlay_opacity = override
        self.request_repaint()

    def _mask_color(self) -> Color:
        """遮罩颜色：默认使用主题 ``bg_mask`` 原值（显式覆盖时只改 alpha）。

        阻塞 / 非阻塞共用同一来源，不再派生自造系数（F-INFRA-05）；显式
        ``overlay_opacity`` 仍按 0–1 覆盖 alpha（与 Spin 的 F-LO-02 同语义）。
        """
        mask = theme_manager.current_theme.bg_mask
        if self._overlay_opacity is None:
            return mask
        return mask.with_alpha(int(round(self._overlay_opacity * 255)))

    # ==================== 布局 / 绘制 / 命中 ====================

    def layout(self, constraints: BoxConstraints):
        # 尺寸 / 文字色在 layout 时按当前主题重读（B3-10：懒创建后跨主题复用不冻结）
        metrics = loading_metrics()
        self._spinner_size = float(metrics["spinner_size"])
        self._gap = float(metrics["gap"])
        self._spinner.size = int(metrics["spinner_size"])
        self._label.color = theme_manager.current_theme.text_light_solid

        self.width, self.height = constraints.constrain(
            constraints.max_width, constraints.max_height
        )
        width, height = self.width, self.height

        label = self._label
        label_w = label_h = 0.0
        if label.visible:
            label_w, label_h = label.layout(BoxConstraints.loose(width, height))

        block_h = self._spinner_size + ((self._gap + label_h) if label.visible else 0.0)
        top = max(0.0, (height - block_h) / 2.0)

        self._spinner.layout(BoxConstraints.loose(width, height))
        self._spinner.set_bounds_internal(
            max(0.0, (width - self._spinner_size) / 2.0),
            top,
            self._spinner_size,
            self._spinner_size,
        )
        if label.visible:
            label.set_bounds_internal(
                max(0.0, (width - label_w) / 2.0),
                top + self._spinner_size + self._gap,
                label_w,
                label_h,
            )
        return (self.width, self.height)

    def render(self, context: "IGraphicsContext"):
        context.draw_rectangle(
            Rect(0, 0, self.width, self.height), fill_color=self._mask_color()
        )
        for child in self._children:
            if child.visible:
                child.paint(context)

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        # 非阻塞：命中穿透（焦点/键盘不受影响）；阻塞时由宿主 barrier 统一拦截
        if not self._blocking:
            return None
        return super().find_component_at(x, y)


class LoadingService(OverlayService):
    """全局 loading 服务（引用计数 + 惰性视图）。"""

    default_layer = "loading"

    def __init__(self, window):
        super().__init__(window)
        self._count = 0
        self._view: Optional[_LoadingView] = None

    @property
    def count(self) -> int:
        return self._count

    @property
    def is_visible(self) -> bool:
        return self._count > 0

    @property
    def view(self) -> Optional[_LoadingView]:
        return self._view

    # ==================== API ====================

    def show(
        self,
        text: Optional[str] = None,
        *,
        blocking: bool = True,
        overlay_opacity: Optional[float] = None,
    ) -> "LoadingService":
        """显示 loading（引用计数 +1）；每次按 ``text`` 更新标语（``None`` = 无标语）。

        ``blocking`` 默认 True（遮罩拦截命中/焦点）；``False`` 时仅视觉提示。
        ``overlay_opacity`` 遮罩不透明度覆盖值（0–1）；None（默认）不覆盖，直接
        使用主题 ``bg_mask`` 自带 alpha（F-INFRA-05：阻塞 / 非阻塞同源）。
        """
        if self._disposed:
            raise RuntimeError("LoadingService is disposed; window is closing or closed")
        self._count += 1
        view = self._ensure_loading_view(blocking=blocking)
        view.set_text(text)
        view.blocking = blocking
        view.overlay_opacity = overlay_opacity
        # 统一走宿主显示路径：adopt 校正 barrier、可见性、焦点/鼠标捕获与悬停
        self.adopt(view, layer=self.default_layer, barrier=blocking)
        # 显示即置顶：loading 视图始终盖在已显示的浮层之上
        self._host().move_to_front(view)
        view.request_layout()
        return self

    def hide(self) -> None:
        """隐藏一次引用（计数归零时隐藏视图，实例保留供下次复用）。"""
        if self._count == 0:
            return
        self._count -= 1
        if self._count == 0 and self._view is not None:
            # release：出层显示路径（含焦点/捕获校正），实例与层保留
            self.release(self._view)

    # ==================== 内部 ====================

    def _ensure_loading_view(self, blocking: bool) -> _LoadingView:
        """loading 视图独立于通用 ``_ensure_view``：首次采用时需带上 barrier。"""
        if self._view is not None and not self._view_is_alive(self._view):
            self._view = None
        if self._view is None:
            view = _LoadingView(blocking=blocking)
            self.adopt(
                view,
                layer=self.default_layer,
                barrier=blocking,
            )
            self._view = view
        return self._view

    def on_dispose(self) -> None:
        view = self._view
        self._count = 0
        if view is not None:
            self.dispose(view)
            self._view = None


__all__ = ["LoadingService"]
