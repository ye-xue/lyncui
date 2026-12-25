"""声明式浮层包装器 ``Overlay``（O2.1）

- 把任意子树按 ``layer=`` 放到最近的 ``OverlayHost`` 命名层（0×0 包装器）；
- ``layer=None`` 时子组件按普通内容内联布局（包装器透明）；
- 调用方 context 作用域保留（adopt 在包装器挂载作用域内执行）；
- ``child`` / ``layer`` 变化时重入：销毁旧子树、采用新子树；
- ``Overlay.of(component)`` 返回组件最近的宿主（供嵌套 host 场景使用）。

0.7 的兼容包装器（0.8 收敛批次已删除）与本组件语义相同：都由包装器持有
child 生命周期，本组件直接复用宿主 ``adopt / release / dispose``；旧包装器
默认 ``layer="modal"``，迁移时必须显式写 ``layer="modal"``。
"""

from typing import Optional

from ...core.context import context_scope
from ...platform.rendering import IGraphicsContext
from ..core import BoxConstraints, Component
from .placement import OverlayPlacement


class Overlay(Component):
    """任意子树的声明式浮层包装器（``layer=None`` 时内联透明）。"""

    def __init__(
        self,
        child: Optional[Component] = None,
        layer: Optional[str] = None,
        placement: Optional[OverlayPlacement] = None,
        barrier: Optional[bool] = None,
        dismiss_on_outside_click: bool = False,
        consume_outside_press: bool = False,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self._overlay_child: Optional[Component] = child
        self._placement = placement
        self._barrier = barrier
        self._dismiss_on_outside_click = bool(dismiss_on_outside_click)
        self._consume_outside_press = bool(consume_outside_press)
        self._adopted = False
        if layer is not None:
            # 显式层：声明式浮层；未传 layer 时 layer 属性保持「未设置」（内联）
            self.layer = layer

    # ==================== 公开属性 ====================

    @property
    def child(self) -> Optional[Component]:
        return self._overlay_child

    @child.setter
    def child(self, value: Optional[Component]):
        if self._overlay_child is value:
            return
        # dispose=True：内联旧子树必须卸载（on_unmount / 定时器 / owner 级联），
        # 只 detach 会留下 "已挂载但无父" 的孤儿（P2）。
        self._release_current(dispose=True)
        self._overlay_child = value
        if self._is_mounted:
            self._attach_current()
        self.request_layout()

    @property
    def placement(self) -> Optional[OverlayPlacement]:
        return self._placement

    @placement.setter
    def placement(self, value: Optional[OverlayPlacement]):
        if self._placement is value:
            return
        self._placement = value
        if self._adopted and self._overlay_child is not None:
            host = self._host()
            if host is not None:
                host.adopt(
                    self._overlay_child,
                    layer=self.effective_layer,
                    placement=value,
                    barrier=self._barrier,
                    dismiss_on_outside_click=self._dismiss_on_outside_click,
                    consume_outside_press=self._consume_outside_press,
                )

    @property
    def barrier(self) -> Optional[bool]:
        return self._barrier

    @barrier.setter
    def barrier(self, value: Optional[bool]):
        self._barrier = value
        if self._adopted and self._overlay_child is not None:
            host = self._host()
            if host is not None:
                host.adopt(
                    self._overlay_child,
                    layer=self.effective_layer,
                    placement=self._placement,
                    barrier=value,
                    dismiss_on_outside_click=self._dismiss_on_outside_click,
                    consume_outside_press=self._consume_outside_press,
                )

    @staticmethod
    def of(component: Component):
        """沿 ``logical_parent`` 返回最近 ``OverlayHost``（嵌套宿主取最近）。"""
        from .host import OverlayHost

        return OverlayHost.of(component)

    # ==================== 生命周期 ====================

    def on_mount(self):
        super().on_mount()
        self._attach_current()

    def on_unmount(self):
        self._release_current(dispose=True)
        super().on_unmount()

    def _on_layer_changed(self) -> None:
        if not self._is_mounted:
            return
        self._release_current(terminal=False)
        self._attach_current()

    # ==================== 内部：采用 / 释放 ====================

    def _host(self):
        from .host import OverlayHost

        host = OverlayHost.of(self)
        if host is None:
            root = self.get_root_window()
            host = getattr(root, "overlay_host", None)
        return host

    def _attach_current(self) -> None:
        child = self._overlay_child
        if child is None:
            self._adopted = False
            return
        if not isinstance(child, Component):
            raise TypeError(
                f"Overlay child must be a Component, got {type(child).__name__}"
            )
        layer = self.effective_layer
        if layer is None:
            # 内联：包装器透明，child 作为普通子组件参与布局
            if child.parent is not self:
                self.add_child(child)
            self._adopted = False
            return

        host = self._host()
        if host is None:
            if getattr(self, "_is_mounted", False):
                raise RuntimeError(
                    "Overlay 需要 OverlayHost：请把 OverlayHost 放进窗口，"
                    "或在宿主子树内声明 Overlay"
                )
            return
        if child.parent is self:
            # 从内联切换到浮层：摘除但不卸载（adopt 会重新挂到层内）
            self.detach_child(child)
        with context_scope(self._effective_context_node()):
            host.adopt(
                child,
                layer=layer,
                placement=self._placement,
                barrier=self._barrier,
                dismiss_on_outside_click=self._dismiss_on_outside_click,
                consume_outside_press=self._consume_outside_press,
                owner=self,
            )
        self._adopted = True

    def _release_current(self, dispose: bool = False, terminal: bool = False) -> None:
        """释放当前 child：内部销毁生命周期，不进入终态（包装器可重挂载）。

        ``dispose=True`` 仅表示"连内联 child 也卸载"；是否标记终态由
        ``terminal`` 控制（用户句柄 dispose 才置 True）。
        """
        child = self._overlay_child
        if child is None:
            return
        if self._adopted:
            host = self._host()
            if host is not None and host.is_overlay_component(child):
                host.dispose(child, terminal=terminal)
            self._adopted = False
            return
        if child.parent is self:
            if dispose:
                # remove_child：卸载 + 清 parent（内联子树不得成为孤儿）
                self.remove_child(child)
            else:
                self.detach_child(child)
        elif dispose and getattr(child, "_is_mounted", False):
            child.unmount()

    # ==================== 布局 / 绘制 / 命中 ====================

    def layout(self, constraints: BoxConstraints):
        child = self._overlay_child
        if self._adopted or child is None:
            self.width = 0
            self.height = 0
            return (0.0, 0.0)
        if not child.visible:
            self.width = 0
            self.height = 0
            return (0.0, 0.0)
        child_w, child_h = child.layout(constraints)
        self.width, self.height = constraints.constrain(child_w, child_h)
        child.set_bounds_internal(0, 0, child_w, child_h)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        child = self._overlay_child
        if not self._adopted and child is not None and child.visible:
            child.paint(context)

    def find_component_at(self, x: float, y: float) -> Optional[Component]:
        # 与基类一致：隐藏 / 越界不命中（隐藏的声明式 Overlay 不得吞点击）
        if not self.visible or not self.contains_point(x, y):
            return None
        child = self._overlay_child
        if self._adopted or child is None or not child.visible:
            return None
        return child.find_component_at(x - child.offset_x, y - child.offset_y)


__all__ = ["Overlay"]
