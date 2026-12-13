"""DragArea：事件期窗口拖拽区域（无边框窗口的自定义标题栏）

**为什么不用静态拖拽区**：在 ``WM_NCHITTEST`` 里把标题栏声明成 ``HTCAPTION``
会让系统把该区域的鼠标消息转成非客户区消息，客户区事件链完全不参与——
盖在标题栏上的浮层（Modal / Dropdown / Tooltip ...）连 hover 与点击都收不到。

``DragArea`` 改为**事件期拖拽**：命中测试照常把事件交给最上层组件，只有确认
"这是在拖拽区（非交互子组件）上拖拽"之后才调用 ``window.begin_drag()``，
由系统接管移动。浮层盖在拖拽区上时，事件根本不会到达本组件，问题从根上消失。

三个判定细节（缺一不可）：

1. **阈值门控**：``MOUSE_DOWN`` 只记录起点，位移超过 :data:`DRAG_THRESHOLD`
   才真正拖。若在按下瞬间就拖拽，系统 move 循环会吞掉后续的抬起，
   双击（框架在 ``MOUSE_UP`` 之后合成）永远无法触发。
2. **子组件守卫**：事件沿 ``parent`` 传播，拖拽区里的按钮 / 输入框会同时
   收到。从 ``event.target`` 到自身之间的任一"指针交互组件"都会拦下拖拽；
   命中子组件时本组件在捕获阶段直接放行，按下照常派发。
3. **双击最大化**：静态 ``HTCAPTION`` 由系统提供的标题栏双击语义没有了，
   这里用框架合成的 ``MOUSE_DOUBLE_CLICK`` 自己切换最大化 / 还原。

布局透明代理（根契约 §8.3）：父约束原样下传，自身尺寸取子组件 ``layout()``
返回值，不做任何额外收缩。

Example:
    >>> from tiny_gui import Container, Row, Text
    >>> from tiny_gui.ui import DragArea
    >>> title_bar = DragArea(
    ...     child=Container(
    ...         height=44,
    ...         child=Row(children=[Text("应用标题"), Spacer(), Button(text="×")]),
    ...     )
    ... )

Args:
    child: 拖拽区内容（通常是自绘标题栏容器）。
    threshold: 开始拖拽的位移阈值（逻辑像素）；None 用 ``DRAG_THRESHOLD``。
    double_click_maximize: 双击是否切换最大化 / 还原（默认 True）。
"""

from typing import Optional, Tuple

from ...core.events import EventType
from ...platform.rendering import IGraphicsContext
from .._metrics import DRAG_THRESHOLD
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component

#: 便捷回调属性：非 None 即表示组件自己消费指针输入。
#:
#: 不能只看 ``_event_callbacks``——基类会给**每个**组件挂上 13 个便捷回调
#: 转发器（``_auto_register_convenience_callbacks``），空组件也有条目。
_POINTER_CALLBACK_ATTRS: Tuple[str, ...] = (
    "on_click",
    "on_mouse_down",
    "on_mouse_up",
    "on_mouse_move",
    "on_mouse_wheel",
    "on_double_click",
    "on_context_menu",
)


class DragArea(Component):
    """事件期拖拽区域（布局透明代理，无自身视觉）"""

    #: 阈值（逻辑像素）；None 表示使用 ``_metrics.DRAG_THRESHOLD``
    threshold: Optional[float] = reactive_attr(default=None, invalidates=None)
    #: 双击是否切换最大化 / 还原
    double_click_maximize: bool = reactive_attr(default=True, invalidates=None)

    def __init__(
        self,
        child: Optional[Component] = None,
        threshold: Optional[float] = None,
        double_click_maximize: bool = True,
        **kwargs,
    ):
        super().__init__(**kwargs)
        # 按下起点（窗口客户区逻辑像素）；None = 当前没有待判定的按下
        self._press_pos: Optional[Tuple[float, float]] = None
        # 原生拖拽进行中（begin_drag 阻塞期间的重入守卫）
        self._dragging = False

        self.threshold = threshold
        self.double_click_maximize = double_click_maximize

        # 捕获阶段拦截按下：拖拽区自己接管空白处的手势，纯展示子组件
        # （如默认 selectable=True 的 Text）不会同时进入按下 / 选择态。
        self.on(EventType.MOUSE_DOWN, self._handle_mouse_down, capture=True)
        self.on(EventType.MOUSE_MOVE, self._handle_mouse_move)
        self.on(EventType.MOUSE_UP, self._handle_mouse_up)
        self.on(EventType.MOUSE_LEAVE, self._handle_mouse_leave)
        # 双击同样在捕获阶段接管：否则标题栏文字会顺带做"双击选词"
        self.on(EventType.MOUSE_DOUBLE_CLICK, self._handle_double_click, capture=True)

        if child is not None:
            self.add_child(child)

    # ==================== 属性 ====================

    @property
    def child(self) -> Optional[Component]:
        """拖拽区内容（首个子组件）。"""
        return self._children[0] if self._children else None

    @child.setter
    def child(self, value: Optional[Component]):
        current = self.child
        if current is value:
            return
        if current is not None and value is not None:
            self.replace_child(current, value)
        elif current is not None:
            self.remove_child(current)
        elif value is not None:
            self.add_child(value)
        self.request_layout()

    @property
    def effective_threshold(self) -> float:
        """最终生效的拖拽位移阈值（逻辑像素，始终为正）。"""
        value = self.threshold
        return DRAG_THRESHOLD if value is None else max(1.0, float(value))

    # ==================== 布局 / 渲染（透明代理） ====================

    def get_preferred_size(self) -> Tuple[float, float]:
        child = self.child
        if child is None or not child.visible:
            return (0.0, 0.0)
        return child.get_preferred_size()

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        child = self.child
        if child is None or not child.visible:
            self.width, self.height = constraints.constrain(0, 0)
            return (self.width, self.height)

        # 父约束原样下传：按自身收缩会让填充型子组件没有布局空间
        child_w, child_h = child.layout(constraints)
        child.set_bounds_internal(0, 0, child_w, child_h)
        self.width, self.height = constraints.constrain(child_w, child_h)
        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        for child in self._children:
            if child.visible:
                child.paint(context)

    # ==================== 拖拽判定 ====================

    def _handle_mouse_down(self, event) -> None:
        """记录按下起点（真正拖拽推迟到位移超阈值）

        在**捕获阶段**执行：确认是可拖拽区域（非交互子组件）后
        ``stop_propagation()``，让按下不再到达子组件——否则可选 Text 会
        进入文本选择拖拽，而原生拖拽期间收不到抬起，选择态会永远卡住。
        """
        mouse = getattr(event, "mouse", None)
        if mouse is None or not mouse.is_left_button:
            return
        if self.disabled or self._target_is_interactive(event.target):
            return
        if self.get_root_window() is None:
            return
        self._press_pos = (mouse.x, mouse.y)
        event.stop_propagation()

    def _handle_mouse_move(self, event) -> None:
        """位移超过阈值 → 交给系统拖拽"""
        start = self._press_pos
        mouse = getattr(event, "mouse", None)
        if start is None or mouse is None or self._dragging:
            return

        threshold = self.effective_threshold
        if abs(mouse.x - start[0]) < threshold and abs(mouse.y - start[1]) < threshold:
            return

        self._press_pos = None
        window = self.get_root_window()
        if window is None:
            return
        self._dragging = True
        try:
            # 阻塞到拖拽结束；内部已清按下态 + 重同步悬停（见 Window.begin_drag）
            window.begin_drag()
        finally:
            self._dragging = False

    def _handle_mouse_up(self, event) -> None:
        """抬手：无论是否拖拽过，都丢弃待判定状态"""
        self._press_pos = None

    def _handle_mouse_leave(self, event) -> None:
        """移出拖拽区 / 离开窗口：按下状态作废（不再继续判定）"""
        self._press_pos = None

    def _handle_double_click(self, event) -> None:
        """双击切换最大化 / 还原（替代系统 HTCAPTION 的双击语义）

        捕获阶段消费：拖拽区内的纯展示子组件不应把双击解释成选词。
        """
        if not self.double_click_maximize or self.disabled:
            return
        if self._target_is_interactive(event.target):
            return
        event.stop_propagation()
        window = self.get_root_window()
        if window is None:
            return
        if window.is_maximized():
            window.restore()
        else:
            window.maximize()

    # ==================== 子组件守卫 ====================

    def _target_is_interactive(self, target) -> bool:
        """``target`` 到自身之间是否存在自行处理指针输入的组件。

        沿 ``parent``（宿主层）上溯：命中链路与事件冒泡都走这条链，
        与 ``logical_parent`` 无关（根契约 §9.4）。
        """
        node = target
        while node is not None and node is not self:
            if not getattr(node, "disabled", False) and self._handles_pointer(node):
                return True
            node = getattr(node, "parent", None)
        return False

    @staticmethod
    def _handles_pointer(node) -> bool:
        """组件是否自己消费指针输入（按钮 / 输入框 / 可选文本等）。

        判据（任一成立即算交互目标）：

        - 具备焦点环能力（``_init_focusable``，即 Button / Input / Checkbox
          这类可键盘激活的控件）；
        - 设置了 ``on_click`` 便捷回调（可点击的普通容器）；
        - 显式注册了 ``MOUSE_CLICK``（自定义可点击组件；基类自动挂的便捷
          转发器不算）。

        注意**不能**用"注册过 MOUSE_DOWN"判定：``Text`` 默认
        ``selectable=True`` 会注册整套指针回调，而标题栏里的文字恰恰必须
        可以拖动。
        """
        if getattr(node, "_focus_ring_enabled", False):
            return True
        for attr in _POINTER_CALLBACK_ATTRS:
            if getattr(node, attr, None) is not None:
                return True
        callbacks = (getattr(node, "_event_callbacks", None) or {}).get(EventType.MOUSE_CLICK, ())
        for callback in callbacks:
            if not getattr(callback, "_is_convenience_handler", False):
                return True
        return False


__all__ = ["DragArea"]
