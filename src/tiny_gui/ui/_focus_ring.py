"""统一焦点环（focus-visible）绘制设施（GUIDE_design §3.2 / §3.8）。

审计 F-C4-01 / F-DA-09 / F-SEL-02 / F-TB-05 等指出：全仓没有统一的焦点环实现
（Picker 与 Input 各写一份、Table 焦点格是 2px 实心色块、30+ 可交互组件无焦点
视觉）。本模块提供唯一实现：

- 规格：**2px 10% `primary` 扩散外环**（等价 antd ``controlOutlineWidth`` /
  ``controlOutline`` 与 Input ``activeShadow``），可选叠加 **1px `primary` 边框**；
- 绘制期属性：只重绘、不重排；``paint_bounds`` 必须按 :data:`FOCUS_RING_SPREAD`
  外扩（视觉外扩不扩大命中，AGENTS §18）；
- 颜色取当前主题 ``primary``（错误/警告态可传 ``color`` 覆盖），禁止硬编码。

组件接入方式（三步，不引入布局变化）::

    def on_mount(self):
        super().on_mount()
        register_focusable(self)          # 加入 FocusManager（卸载时注销）

    def _on_focus_changed(self, event):
        self.request_repaint()            # 只重绘

    def render(self, context):
        ...                               # 主体
        paint_focus_ring(context, Rect(0, 0, self.width, self.height), radius)

    def paint_bounds(self):
        return focus_ring_bounds(self.width, self.height)
"""

from typing import TYPE_CHECKING, Tuple

from ..core.graphics import Rect
from .core import Component

if TYPE_CHECKING:  # 类型检查期让 mixin 继承 Component 以获得属性/方法声明；
    _MixinBase = Component  # 运行时仍为 object（MRO: 子类 → mixin → Component）
else:
    _MixinBase = object

#: 焦点环扩散宽度（逻辑像素，antd controlOutlineWidth 等价）
FOCUS_RING_SPREAD = 2

#: 焦点环外发光透明度（int alpha，≈10%；antd controlOutline 等价）
FOCUS_RING_ALPHA = 26


def focus_ring_bounds(width: float, height: float, spread: float = FOCUS_RING_SPREAD) -> Tuple[float, float, float, float]:
    """``paint_bounds()`` 返回值：按焦点环外扩宽度扩大绘制边界。

    Args:
        width: 组件布局宽度。
        height: 组件布局高度。
        spread: 外环扩散宽度（默认 :data:`FOCUS_RING_SPREAD`）。

    Returns:
        ``(x, y, width, height)``，左上角外扩 ``-spread``。
    """
    grow = float(spread)
    return (-grow, -grow, float(width) + grow * 2.0, float(height) + grow * 2.0)


def paint_focus_ring(
    context,
    rect,
    radius: float = 0.0,
    *,
    color=None,
    spread: float = FOCUS_RING_SPREAD,
    ring_alpha: int = FOCUS_RING_ALPHA,
    border_width: float = 0.0,
    focus_visible: bool = True,
) -> None:
    """绘制 focus-visible 焦点环（绘制期属性，调用方保证仅在聚焦时调用）。

    外环是**扩散环**而非模糊阴影，等价 antd
    ``box-shadow: 0 0 0 2px rgba(primary, 0.1)``：在 ``rect`` **外侧**画一圈
    ``spread`` 宽的半透明圆角描边，主体内部不着色（与 antd 的 spread shadow
    只在外侧一致）。

    实现说明：图形上下文的描边以路径为中心向两侧各展开 ``width / 2``，因此
    路径矩形取 ``rect`` 外扩 ``spread / 2``、描边宽 ``spread``，得到的色带
    正好覆盖 ``rect`` 到 ``rect + spread`` 的区间；圆角同步取
    ``radius + spread / 2``，外缘半径即 ``radius + spread``。可选
    ``border_width > 0`` 时在 ``rect`` 上再叠 1px ``primary`` 实色边框
    （antd focus-visible 的边框通道）。

    Args:
        focus_visible: focus-visible 输入模态（键盘为 True）。为 False 时整环
            （含 1px 边框）不绘制——指针点选后组件仍持有焦点，但不应出现焦点环。
            直接用模块函数绘制环的组件（非 ``FocusableMixin``）应把
            ``FocusManager.is_focus_visible()`` 传进来。

    tint 仅为绘制期焦点提示，不影响命中与布局（AGENTS §18）。
    """
    if not focus_visible:
        return
    from ..theme import theme_manager

    theme = theme_manager.current_theme
    ring_color = (color if color is not None else theme.primary).with_alpha(int(ring_alpha))
    grow = float(spread)
    if grow > 0 and ring_color.a > 0:
        half = grow / 2.0
        context.draw_rectangle(
            Rect(
                rect.x - half,
                rect.y - half,
                rect.width + grow,
                rect.height + grow,
            ),
            fill_color=None,
            border_color=ring_color,
            border_width=grow,
            radius=float(radius) + half,
        )
    if border_width > 0:
        context.draw_rectangle(
            rect,
            fill_color=None,
            border_color=color if color is not None else theme.primary,
            border_width=float(border_width),
            radius=float(radius),
        )


class FocusableMixin(_MixinBase):
    """可聚焦组件共用能力：注册/注销 FocusManager + 焦点态重绘 + 焦点环绘制。

    用法::

        class MyControl(FocusableMixin, Component):
            def __init__(...):
                super().__init__(...)
                self._init_focusable()

            def on_key_down(self, event):        # 子类实现键盘激活（Enter/Space/方向键）
                if event.key in (Key.ENTER, Key.SPACE):
                    self.activate()

            def render(self, context):
                ...                              # 主体
                self.paint_focus_ring(context, Rect(0, 0, self.width, self.height), radius)

            def paint_bounds(self):
                return focus_ring_bounds(self.width, self.height)
    """

    _focus_ring_enabled: bool

    def _init_focusable(self) -> None:
        """初始化焦点订阅（``super().__init__()`` 之后调用一次）。

        注意：``FocusManager._dispatch_focus_event`` 以 **AT_TARGET** 阶段直接派发
        FocusInputEvent，因此这里必须注册在目标阶段（``capture=False``）；用捕获
        阶段会永远收不到回调（F-FOCUS-01）。
        """
        from ..core.events import EventType

        self._focus_ring_enabled = True
        self.on(EventType.FOCUS_IN, self._on_focus_ring_changed)
        self.on(EventType.FOCUS_OUT, self._on_focus_ring_changed)

    def _on_focus_ring_changed(self, event) -> None:
        """焦点变化：只重绘（焦点环是绘制期属性，不触发布局）。"""
        self.request_repaint()

    def on_mount(self) -> None:  # noqa: D401 - 由子类 super().on_mount() 调用
        super().on_mount()
        self._register_focus()

    def on_unmount(self) -> None:
        self._unregister_focus()
        super().on_unmount()

    def _register_focus(self) -> None:
        window = self.get_root_window()
        manager = getattr(window, "focus_manager", None) if window is not None else None
        if manager is not None:
            manager.register(self)

    def _unregister_focus(self) -> None:
        window = self.get_root_window()
        manager = getattr(window, "focus_manager", None) if window is not None else None
        if manager is not None:
            manager.unregister(self)

    def is_focused(self) -> bool:
        """当前是否持有焦点（焦点状态以 FocusManager 为唯一来源）。"""
        window = self.get_root_window()
        manager = getattr(window, "focus_manager", None) if window is not None else None
        return bool(manager is not None and manager.has_focus(self))

    def is_focus_visible(self) -> bool:
        """当前焦点是否应显示焦点环（focus-visible：最近输入为键盘）。

        由窗口事件路由在鼠标按下 / 键盘输入时记录到 ``FocusManager``；
        程序化 ``request_focus`` 保持默认 keyboard，因此既有测试与
        ``request_focus`` 驱动的场景仍绘制焦点环。
        """
        window = self.get_root_window()
        manager = getattr(window, "focus_manager", None) if window is not None else None
        if manager is None:
            return True
        checker = getattr(manager, "is_focus_visible", None)
        return True if checker is None else bool(checker())

    def paint_focus_ring(self, context, rect, radius: float = 0.0, *, border_width: float = 0.0) -> None:
        """聚焦且 focus-visible 时绘制统一焦点环（未聚焦 / 指针模态直接返回）。"""
        if not self.is_focused() or not self.is_focus_visible():
            return
        paint_focus_ring(context, rect, radius, border_width=border_width)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：焦点环外扩（子类覆写时须合并自身溢出部分）。"""
        return focus_ring_bounds(self.width, self.height)


def register_focusable(component: Component) -> None:
    """把组件注册到当前窗口 FocusManager（未挂载时安全跳过）。

    组件应在 ``on_mount`` 调用；``on_unmount`` 调用 :func:`unregister_focusable`。
    """
    window = component.get_root_window()
    manager = getattr(window, "focus_manager", None) if window is not None else None
    if manager is not None:
        manager.register(component)


def unregister_focusable(component: Component) -> None:
    """从当前窗口 FocusManager 注销组件（未挂载时安全跳过）。"""
    window = component.get_root_window()
    manager = getattr(window, "focus_manager", None) if window is not None else None
    if manager is not None:
        manager.unregister(component)


def dispatch_click(component: Component) -> None:
    """键盘激活：向组件派发一次原生 ``MOUSE_CLICK``（复用既有点击回调链）。

    Enter / Space 激活语义与鼠标点击一致：``on_click`` 等便捷回调收到的仍是
    原生 ``Event``（AGENTS §9 / §22），组件无需重复实现点击语义。
    """
    from ..core.events import Event, EventType, MouseEvent, MouseInputEvent

    origin_x, origin_y = component.get_absolute_position()
    root_window = component.get_root_window() if hasattr(component, "get_root_window") else None
    router = getattr(root_window, "_event_router", None) if root_window is not None else None
    ctrl, shift, alt = getattr(router, "_modifiers", (False, False, False))
    mouse = MouseEvent(
        x=int(origin_x + component.width / 2),
        y=int(origin_y + component.height / 2),
        ctrl=ctrl,
        shift=shift,
        alt=alt,
    )
    event = MouseInputEvent(EventType.MOUSE_CLICK, mouse)
    event.target = component
    event.current_target = component
    event.event_phase = Event.AT_TARGET
    component.handle_event(event)


__all__ = [
    "FOCUS_RING_ALPHA",
    "FOCUS_RING_SPREAD",
    "FocusableMixin",
    "dispatch_click",
    "focus_ring_bounds",
    "paint_focus_ring",
    "register_focusable",
    "unregister_focusable",
]
