"""
FocusManager - 统一的焦点管理器

负责管理所有可聚焦组件的焦点状态，确保同一时间只有一个组件获得焦点。
支持键盘事件分发到焦点组件。
焦点变化时自动发射 FOCUS_IN / FOCUS_OUT 事件。
"""

from .logger import logger


class FocusManager:
    """
    焦点管理器 - 每个 Window 实例拥有一个独立的焦点管理器

    管理所有可聚焦组件，当新组件获得焦点时自动清除其他组件的焦点。
    支持键盘事件分发到焦点组件。

    focus-visible 输入模态：``note_input("keyboard" | "pointer")`` 由窗口事件
    路由在键盘 / 鼠标按下时更新；``is_focus_visible()`` 为 False 表示当前焦点
    来自指针操作，焦点环不应绘制（antd ``:focus-visible`` 语义）。程序化
    ``request_focus`` 不改变模态，默认 keyboard（保持既有 API / 测试行为）。
    """

    #: 键盘输入模态（焦点环可见）
    MODALITY_KEYBOARD = "keyboard"
    #: 指针输入模态（焦点环不可见）
    MODALITY_POINTER = "pointer"

    def __init__(self, window=None, capture_hook=None):
        self._focused_component = None
        self._mouse_capture_component = None
        self._focusable_components = set()
        self._window = window
        # focus-visible 输入模态：默认键盘（程序化聚焦 / 初始状态可见焦点环）
        self._input_modality = self.MODALITY_KEYBOARD
        # 鼠标捕获生命周期钩子：request_mouse_capture 传 True，release 传 False。
        # 由 Window 注入，用于打通平台层 SetCapture/ReleaseCapture（拖拽出窗口仍能收到事件）。
        self._capture_hook = capture_hook

    def note_input(self, modality: str) -> None:
        """记录最近一次输入模态（keyboard / pointer），并让焦点组件立即重绘。

        模态切换只影响绘制期焦点环，不触发布局；焦点组件通过
        :meth:`FocusableMixin.is_focus_visible` 读取本状态。
        """
        if modality not in (self.MODALITY_KEYBOARD, self.MODALITY_POINTER):
            raise ValueError(f"未知输入模态: {modality!r}")
        if self._input_modality == modality:
            return
        self._input_modality = modality
        focused = self._focused_component
        if focused is not None and hasattr(focused, "request_repaint"):
            focused.request_repaint()

    def is_focus_visible(self) -> bool:
        """当前焦点是否应显示 focus-visible 焦点环（最近输入为键盘）。"""
        return self._input_modality == self.MODALITY_KEYBOARD

    def register(self, component):
        """
        注册可聚焦组件

        Args:
            component: 可聚焦组件实例
        """
        self._focusable_components.add(component)

    def unregister(self, component):
        """
        取消注册组件

        Args:
            component: 组件实例
        """
        if component in self._focusable_components:
            self._focusable_components.remove(component)
        if self._focused_component is component:
            self._focused_component = None

    def request_focus(self, component):
        """
        请求焦点 - 自动清除其他组件的焦点，并发射 FOCUS_IN/OUT 事件

        如果组件被 barrier 浮层遮挡，则拒绝焦点请求。

        Args:
            component: 请求焦点的组件
        """
        if self._focused_component is component:
            return

        if component is not None:
            # 隐藏组件（含祖先隐藏的子树，如隐藏浮层 / keep_alive 页面）不接收焦点
            node = component
            while node is not None:
                if not getattr(node, "visible", True):
                    return
                # 退场中的旧路由页仍可见、仍绘制，但不接收焦点 / 键盘输入。
                if getattr(node, "_inert", False):
                    return
                # 禁用组件不可聚焦（双击 / Tab 绕过交互守卫的历史入口）
                if not getattr(node, "enabled", True):
                    return
                node = getattr(node, "parent", None)

            # Flutter Overlay 风格：检查组件是否被 barrier 浮层遮挡
            if self._window is not None:
                host = getattr(self._window, "overlay_host", None)
                if host is not None and host.is_blocked_by_opaque(component):
                    return

        old_component = self._focused_component
        self._focused_component = component

        if old_component is not None:
            self._dispatch_focus_event(old_component, "focus_out", related_target=component)

        if component is not None:
            self._dispatch_focus_event(component, "focus_in", related_target=old_component)

    def clear_focus(self):
        """清除所有焦点，并发射 FOCUS_OUT 事件"""
        if self._focused_component is not None:
            old_component = self._focused_component
            self._focused_component = None
            self._dispatch_focus_event(old_component, "focus_out")

    def focus_order(self) -> list:
        """当前可聚焦顺序（内容逻辑树在前、浮层按 z 序；被遮挡者排除）。"""
        window = self._window
        host = getattr(window, "overlay_host", None) if window is not None else None
        if host is None:
            return []
        candidates = [
            component
            for component in self._focusable_components
            if getattr(component, "enabled", True) and getattr(component, "visible", True)
            and not self._has_inert_ancestor(component)
        ]
        return list(host.focus_order(candidates))

    @staticmethod
    def _has_inert_ancestor(component) -> bool:
        """组件或其任一祖先是否处于 inert（退场路由页 / 禁用子树）。"""
        node = component
        while node is not None:
            if getattr(node, "_inert", False):
                return True
            node = getattr(node, "parent", None)
        return False

    def focus_next(self, backward: bool = False):
        """焦点遍历（Tab / Shift+Tab）：按 :meth:`focus_order` 前后移动并请求焦点。

        没有候选时返回 None；当前焦点不在顺序中时从首/尾开始。
        modal 等 ``focus_trap`` 层的限制由宿主排序规则保证（Tab 不逃逸）。
        """
        order = self.focus_order()
        if not order:
            return None
        current = self._focused_component
        if current in order:
            index = order.index(current) + (-1 if backward else 1)
        else:
            index = len(order) - 1 if backward else 0
        target = order[index % len(order)]
        self.request_focus(target)
        return target if self._focused_component is target else None

    def _dispatch_focus_event(self, component, event_name, related_target=None):
        """
        向组件派发焦点事件

        Args:
            component: 目标组件
            event_name: 'focus_in' 或 'focus_out'
            related_target: 焦点变化的另一端组件（FOCUS_IN 时为旧组件，FOCUS_OUT 时为新组件）
        """
        from .events import EventType, FocusEvent, FocusInputEvent

        if event_name == "focus_in":
            event_type = EventType.FOCUS_IN
        elif event_name == "focus_out":
            event_type = EventType.FOCUS_OUT
        else:
            return

        focus_data = FocusEvent(component=component, related_target=related_target)
        event = FocusInputEvent(event_type, focus_data)
        event.target = component
        event.current_target = component

        # 通过组件的 handle_event 协议派发，而非直接读私有属性 _event_callbacks。
        # 组件若未实现 handle_event（或未注册对应回调），事件被静默忽略。
        if hasattr(component, "handle_event"):
            try:
                component.handle_event(event)
            except Exception as e:
                logger.error("Error in focus handler for %s: %s", type(component).__name__, e)

    def get_focused(self):
        """获取当前获得焦点的组件"""
        return self._focused_component

    def get_focused_component(self):
        """获取当前获得焦点的组件（别名）"""
        return self._focused_component

    def has_focus(self, component):
        """检查组件是否有焦点"""
        return self._focused_component is component

    def request_mouse_capture(self, component):
        """
        请求鼠标捕获 - 用于拖拽等需要持续接收鼠标事件的场景

        同时通过 ``capture_hook`` 通知平台层执行 SetCapture，
        保证鼠标移出窗口后仍能收到 MOUSE_MOVE / MOUSE_UP。

        Args:
            component: 请求捕获鼠标的组件
        """
        previous = self._mouse_capture_component
        self._mouse_capture_component = component
        if self._capture_hook is not None:
            try:
                self._capture_hook(True)
            except Exception as e:
                logger.error("Mouse capture hook error: %s", e)
        if previous is not None and previous is not component:
            self._notify_mouse_capture_lost(previous)

    def release_mouse_capture(self, component=None):
        """
        释放鼠标捕获

        Args:
            component: 可选，如果指定则只在该组件是当前捕获者时释放
        """
        if component is None or self._mouse_capture_component is component:
            previous = self._mouse_capture_component
            self._mouse_capture_component = None
            if self._capture_hook is not None:
                try:
                    self._capture_hook(False)
                except Exception as e:
                    logger.error("Mouse capture hook error: %s", e)
            if previous is not None:
                self._notify_mouse_capture_lost(previous)

    @staticmethod
    def _notify_mouse_capture_lost(component) -> None:
        """通知失去捕获的组件结束手势；标志先清理，处理器内重入释放为 no-op。"""
        lost = getattr(component, "_on_mouse_capture_lost", None)
        if callable(lost):
            try:
                lost()
            except Exception as e:
                logger.error("Mouse capture lost handler error: %s", e)

    def get_mouse_capture(self):
        """获取当前捕获鼠标的组件"""
        return self._mouse_capture_component

    def has_mouse_capture(self, component):
        """检查组件是否捕获了鼠标"""
        return self._mouse_capture_component is component

    def dispatch_keyboard_event(self, event):
        if self._focused_component:
            event.target = self._focused_component
            event.current_target = self._focused_component
            # 通过组件的 handle_event 协议派发键盘事件
            if hasattr(self._focused_component, "handle_event"):
                try:
                    self._focused_component.handle_event(event)
                except Exception as e:
                    logger.error(
                        "Error in keyboard handler for %s: %s",
                        type(self._focused_component).__name__,
                        e,
                    )
            return getattr(event, "is_stopped", False)
        return False

    def cleanup(self):
        """清理所有注册（用于测试或重置）"""
        self._focusable_components.clear()
        self._focused_component = None
        self._mouse_capture_component = None
