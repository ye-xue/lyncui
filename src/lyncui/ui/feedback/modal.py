"""
ModalMask 模态遮罩组件（组合式架构）
提供全屏半透明遮罩层，阻止用户与底层内容交互
作为 Dialog、Drawer 等覆盖层组件的基础
"""

from typing import Callable, Optional, Tuple, cast

from ...core import Color
from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from .._color import ColorLike
from .._metrics import resolve_component_tokens
from ..attributes import color_attr, reactive_attr
from ..core import BoxConstraints, Component
from ..overlay.component import _AnimatedOverlayBase
from ._modal_surface import layout_centered_panel, point_in_panel, render_mask


class ModalMask(_AnimatedOverlayBase):
    """
    模态遮罩组件

    组合式架构：
    ModalMask
    └── _child (用户传入的内容组件，居中放置)
    （遮罩层由 Modal 自绘，因需要全屏覆盖 + 动态透明度）

    全屏半透明遮罩层，阻止用户与底层内容交互。
    作为 Dialog、Drawer 等覆盖层组件的基础。

    特性：
    - 全屏覆盖，半透明黑色背景
    - 阻止事件穿透到下层组件
    - 支持点击遮罩关闭（可配置）
    - 支持自定义遮罩颜色和透明度
    - 支持 on_click_mask 回调，由调用方控制关闭行为
    - 显示/隐藏淡入淡出过渡动画（无动画环境时直接跳变）
    - 默认放置到 ``modal`` 命名层（``OverlayComponent`` 惰性 adopt）

    用法：
        mask = ModalMask(child=MyContent())
        mask.show()
        mask.hide()

    """

    default_layer = "modal"

    # ── 声明式属性（reactive_attr）──
    mask_closable = reactive_attr(default=False, invalidates=None)
    mask_color: Optional[Color] = color_attr(default=None)

    # visible/mask_opacity 保留手写 property：visible 代理动画状态，mask_opacity 含值钳制

    _child: Optional["Component"]

    @property
    def child(self) -> Optional[Component]:
        """遮罩内容组件（运行期替换走组件树挂载/卸载）。"""
        return self._child

    @child.setter
    def child(self, value: Optional[Component]):
        if self._child is value:
            return
        old = self._child
        if old is not None and old in self._children:
            self.remove_child(old)
        self._child = value
        if value is not None and value not in self._children:
            self.add_child(value)
        self.request_layout()
        self.request_repaint()

    def __init__(
        self,
        child: Optional[Component] = None,
        mask_closable: bool = False,
        mask_color: Optional[ColorLike] = None,
        mask_opacity: Optional[float] = None,
        on_mask_click: Optional[Callable] = None,
        after_open_change: Optional[Callable[[bool], None]] = None,
        open: bool = False,
        **kwargs,
    ):
        """
        Args:
            child: 子组件
            mask_closable: 点击遮罩是否关闭
            mask_color: 遮罩颜色（None 时使用主题 bg_mask，antd colorBgMask）
            mask_opacity: 遮罩透明度覆盖（None 使用遮罩颜色自带 alpha，主题 bg_mask 为 0.45）
            on_mask_click: 点击遮罩回调（接收 Event；prevent_default 可阻止自动关闭）
            after_open_change: 开合动画完成回调，接收 open 布尔值
            open: 初始是否显示
        """
        super().__init__(**kwargs)

        # 纯内部状态（无 property）
        self._child = child
        self._on_mask_click = on_mask_click
        self._after_open_change = after_open_change
        # mask_opacity setter 有相等守卫（守卫先读字段），super 后、setter 前初始化
        self._mask_opacity: Optional[float] = None

        # 淡入淡出动画（_anim_ctrl / _anim_tween）由 _AnimatedOverlayBase 创建

        # property 参数走 setter
        # Modal 默认不可见（覆盖基类 _visible = True）
        self.mask_closable = mask_closable
        self.mask_opacity = mask_opacity
        self.mask_color = mask_color  # type: ignore[assignment]
        if child:
            self.add_child(child)

        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down)
        self.open = open

    def _on_animation_settled(self, is_open: bool):
        if self._after_open_change is not None:
            self._after_open_change(is_open)

    @property
    def on_mask_click(self) -> Optional[Callable]:
        """遮罩点击回调（接收 Event；可运行时替换/置 None）。"""
        return self._on_mask_click

    @on_mask_click.setter
    def on_mask_click(self, value: Optional[Callable]):
        self._on_mask_click = value

    @property
    def after_open_change(self) -> Optional[Callable[[bool], None]]:
        """开合动画完成回调（接收 open 布尔值；可运行时替换/置 None）。"""
        return self._after_open_change

    @after_open_change.setter
    def after_open_change(self, value: Optional[Callable[[bool], None]]):
        self._after_open_change = value

    @property
    def mask_opacity(self) -> Optional[float]:
        """遮罩透明度覆盖（None 使用遮罩颜色自带 alpha）。"""
        return self._mask_opacity

    @mask_opacity.setter
    def mask_opacity(self, value: Optional[float]):
        clamped = None if value is None else max(0.0, min(1.0, value))
        if self._mask_opacity == clamped:
            return
        self._mask_opacity = clamped
        self.request_repaint()

    @property
    def effective_mask_color(self) -> Color:
        """最终生效的遮罩颜色（未指定时读组件 token ``mask``，默认 ``bg_mask``）。"""
        if self.mask_color is not None:
            return self.mask_color
        return cast(Color, resolve_component_tokens("ModalMask")["mask"])

    def _handle_mouse_down(self, event):
        if not hasattr(event, "mouse") or not event.mouse:
            return

        if point_in_panel(self._child, event.local_x, event.local_y):
            # 面板内点击不消费：事件沿逻辑树继续冒泡（页面里声明的 Dialog
            # 内部点击可被页面 handler 捕获，O1.4）
            return

        if self._on_mask_click is not None:
            self._on_mask_click(event)
        elif not event.is_handled and self.mask_closable:
            self.hide()
        # 遮罩点击：屏障消费事件（不穿透到下层/声明者）
        event.stop_propagation()

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if not self.visible:
            self.width = 0
            self.height = 0
            return (0, 0)

        if self._child and self._child in self._children:
            self.width, self.height = layout_centered_panel(self._child, constraints)
            return (self.width, self.height)

        self.width = constraints.max_width
        self.height = constraints.max_height
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        if not self.visible:
            return

        progress = self._anim_tween.value
        if progress <= 0:
            return

        render_mask(
            context,
            self.width,
            self.height,
            self.effective_mask_color,
            progress,
            self._mask_opacity,
        )

        if self._child and self._child in self._children:
            if progress < 1.0:
                context.set_opacity(progress)
            self._child.paint(context)

    def find_component_at(self, x: float, y: float):
        if not self.visible:
            return None

        if self._child and self._child in self._children:
            child_x = x - self._child.offset_x
            child_y = y - self._child.offset_y
            result = self._child.find_component_at(child_x, child_y)
            if result:
                return result

        return self

    def hit_test(self, window_mouse_x: float, window_mouse_y: float) -> bool:
        if not self.visible:
            return False
        return True
