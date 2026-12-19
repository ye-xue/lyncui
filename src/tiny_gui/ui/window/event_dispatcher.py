"""事件分发器（P2-4 从 Window 抽取）

实现 Web DOM 标准的三阶段事件流与悬停追踪：

- 捕获阶段：从根（Window）向下传播到目标组件（仅 ``on(capture=True)`` 回调）
- 目标阶段：触发目标组件的回调
- 冒泡阶段：从目标向上传播回根（``on()`` 回调，目标阶段也会触发）

以及 DOM mouseenter/mouseleave 语义的悬停路径管理：
- ENTER/LEAVE 沿公共祖先链分发，父容器在子组件间移动不产生回声
- ENTER/LEAVE 不冒泡（仅捕获 + 目标阶段）

分发器只依赖组件树的 ``logical_parent`` 链（声明关系）与 ``_event_callbacks`` /
``_capture_callbacks``，不感知平台细节；``root`` 为传播边界（Window）。

**命中路径 vs 事件路径（O1.1 / ADR 0004）**：鼠标目标由 ``parent`` 宿主树解析
（layout / paint / hit-test 沿宿主父），而捕获/冒泡沿 ``logical_parent`` 声明链：
在页面里声明的 Dialog 被采用到独立层后，其内部事件仍会冒泡到页面 handler。
悬停 ENTER/LEAVE 由命中路径（宿主树）决定，故仍走 ``parent``。
"""

from typing import List

from ...core.events import Event, EventType, MouseEvent, MouseInputEvent
from ...core.logger import logger
from ...theme import theme_scope


def handler_name(callback) -> str:
    """回调可读名（用于错误日志定位回调本身；闭包/绑定方法取 ``__qualname__``）。"""
    name = getattr(callback, "__qualname__", None) or getattr(callback, "__name__", None)
    return str(name) if name else type(callback).__name__


class EventDispatcher:
    """三阶段事件流分发器（有状态：记录悬停路径）"""

    def __init__(self, root):
        self._root = root
        self._mouse_tracking = {"last_component": None, "initialized": False}

    # ==================== 三阶段分发 ====================

    def dispatch(self, event, target, bubble: bool = True) -> None:
        """执行完整三阶段事件流

        Args:
            event: 事件对象
            target: 目标组件
            bubble: 是否执行冒泡阶段（合成的 MOUSE_ENTER/LEAVE 传 False）
        """
        self._dispatch_capturing(event, target)

        if not event.is_stopped:
            event.event_phase = Event.AT_TARGET
            event.current_target = target
            callbacks = target._event_callbacks.get(event.type)
            if callbacks:
                with theme_scope(getattr(target, "_resolved_theme", None)):
                    for cb in list(callbacks):
                        try:
                            cb(event)
                        except Exception as e:
                            logger.error(
                                "Error in target handler for %s (%s): %s",
                                type(target).__name__,
                                handler_name(cb),
                                e,
                                exc_info=True,
                            )

        if bubble and not event.is_stopped:
            self._dispatch_bubbling(event, target)

    def _dispatch_capturing(self, event, target) -> None:
        """捕获阶段：从根向下传播到目标组件（仅 capture=True 回调）

        路径沿 ``logical_parent``（声明关系）：被浮层宿主采用的子树仍经过声明者。
        """
        path = []
        current = target
        while current and current is not self._root:
            path.append(current)
            current = current.logical_parent

        path.reverse()

        event.event_phase = Event.CAPTURING_PHASE
        for component in path:
            if event.is_stopped:
                break

            event.current_target = component

            callbacks = component._capture_callbacks.get(event.type)
            if callbacks:
                with theme_scope(getattr(component, "_resolved_theme", None)):
                    for cb in list(callbacks):
                        try:
                            cb(event)
                        except Exception as e:
                            logger.error(
                                "Error in capture handler for %s (%s): %s",
                                type(component).__name__,
                                handler_name(cb),
                                e,
                                exc_info=True,
                            )

    def _dispatch_bubbling(self, event, target) -> None:
        """冒泡阶段：从目标向上传播回根（on() 回调）

        路径沿 ``logical_parent``（声明关系），与捕获路径同源。
        """
        event.event_phase = Event.BUBBLING_PHASE
        current = target.logical_parent
        while current and current is not self._root:
            if event.is_stopped:
                break

            event.current_target = current

            callbacks = current._event_callbacks.get(event.type)
            if callbacks:
                with theme_scope(getattr(current, "_resolved_theme", None)):
                    for cb in list(callbacks):
                        try:
                            cb(event)
                        except Exception as e:
                            logger.error(
                                "Error in bubble handler for %s (%s): %s",
                                type(current).__name__,
                                handler_name(cb),
                                e,
                                exc_info=True,
                            )

            current = current.logical_parent

    def dispatch_key_to_tree(self, event) -> None:
        """无焦点组件时的键盘事件树遍历（深度优先，命中即停；KEY_DOWN / KEY_UP 共用）"""

        def _dispatch_recursive(component) -> bool:
            # 隐藏子树不参与键盘回退分发（命中路径同样按可见性剪枝）
            if not getattr(component, "visible", True):
                return False
            # inert 子树（退场中的旧路由页）不接收无焦点键盘回退
            if getattr(component, "_inert", False):
                return False
            callbacks = getattr(component, "_event_callbacks", {}).get(event.type)
            if callbacks:
                # 与目标阶段语义一致：handler 读到的 target / local_x 必须指向当前组件
                event.target = component
                event.current_target = component
                event.event_phase = Event.AT_TARGET
                with theme_scope(getattr(component, "_resolved_theme", None)):
                    for cb in list(callbacks):
                        try:
                            cb(event)
                        except Exception as e:
                            logger.error(
                                "Error in key handler for %s (%s): %s",
                                type(component).__name__,
                                handler_name(cb),
                                e,
                                exc_info=True,
                            )
                if getattr(event, "is_stopped", False):
                    return True

            for child in getattr(component, "_children", []):
                if _dispatch_recursive(child):
                    return True

            return False

        for child in self._root._children:
            if _dispatch_recursive(child):
                break

    # ==================== 悬停追踪 ====================

    @property
    def tracking_initialized(self) -> bool:
        return bool(self._mouse_tracking["initialized"])

    @property
    def last_component(self):
        return self._mouse_tracking["last_component"]

    def take_last_component(self):
        """取出（并清空）当前悬停路径末端组件"""
        last = self._mouse_tracking["last_component"]
        self._mouse_tracking["last_component"] = None
        return last

    def ancestor_path(self, component) -> List:
        """返回从根到 component 的祖先路径（不含根，根优先）"""
        path: List = []
        current = component
        while current is not None and current is not self._root:
            path.append(current)
            current = current.parent
        path.reverse()
        return path

    def handle_pointer_motion(self, event, current_component) -> None:
        """处理鼠标移入/移出追踪（DOM mouseenter/mouseleave 语义）

        鼠标从 A 移到 B 时，对旧路径公共祖先之外的组件（叶子优先）派发 LEAVE，
        对新路径公共祖先之外的组件（根优先）派发 ENTER；父容器在子组件之间移动
        不会产生 LEAVE/ENTER 抖动。current_component 为 None（移出窗口/空白区）
        时对旧路径全部组件派发 LEAVE。
        """
        tracking = self._mouse_tracking

        if not tracking["initialized"]:
            # 首次追踪视为"从窗口外进入"：让已悬停的组件也能收到 ENTER
            tracking["initialized"] = True
            tracking["last_component"] = None

        # 根自身（空白区域）视为"不在任何组件上"
        if current_component is self._root:
            current_component = None

        last_component = tracking["last_component"]

        if current_component is last_component:
            return

        source_mouse = event.mouse
        mouse_data = MouseEvent(
            x=source_mouse.x,
            y=source_mouse.y,
            shift=bool(getattr(source_mouse, "shift", False)),
            ctrl=bool(getattr(source_mouse, "ctrl", False)),
            alt=bool(getattr(source_mouse, "alt", False)),
        )

        if current_component is None:
            # 鼠标离开窗口/进入空白区域：沿旧路径逐层派发 LEAVE（叶子优先）
            for comp in reversed(self.ancestor_path(last_component)):
                self._dispatch_enter_leave(EventType.MOUSE_LEAVE, comp, mouse_data)
        else:
            old_path = self.ancestor_path(last_component)
            new_path = self.ancestor_path(current_component)

            common_len = 0
            for a, b in zip(old_path, new_path):
                if a is b:
                    common_len += 1
                else:
                    break

            # LEAVE：旧路径公共祖先之外的组件，叶子优先（自内向外）
            for comp in reversed(old_path[common_len:]):
                self._dispatch_enter_leave(EventType.MOUSE_LEAVE, comp, mouse_data)
            # ENTER：新路径公共祖先之外的组件，根优先（自外向内）
            for comp in new_path[common_len:]:
                self._dispatch_enter_leave(EventType.MOUSE_ENTER, comp, mouse_data)

        tracking["last_component"] = current_component

    def _dispatch_enter_leave(self, event_type: EventType, component, mouse_data) -> None:
        """为单个组件派发独立的 MOUSE_ENTER / MOUSE_LEAVE（不冒泡）"""
        if component is None:
            return
        event = MouseInputEvent(event_type, mouse_data, source=None)
        event.target = component
        self.dispatch(event, component, bubble=False)

    def reset(self) -> None:
        """重置悬停追踪状态"""
        self._mouse_tracking = {"last_component": None, "initialized": False}
