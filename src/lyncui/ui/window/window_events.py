"""Window 事件路由（T4.1 拆分）

把 ``Window`` 的事件入口从窗口类中拆出：鼠标目标解析、三阶段分发、
点击合成、键盘/字符/IME 路由、悬停与捕获清理、浮层交互态校正。

``Window`` 保留同名公开方法（薄委托），事件分发器与点击合成器仍由
``Window`` 持有（``_dispatcher`` / ``_click_synthesizer``），本类只负责编排。
"""

import time
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from ...core.events import (
    DragEvent,
    DragInputEvent,
    EventType,
    KeyEvent,
    KeyInputEvent,
    ModifiersEvent,
    ModifiersInputEvent,
    MouseEvent,
    MouseInputEvent,
)
from ...core.focus_manager import FocusManager
from ...core.logger import logger

if TYPE_CHECKING:
    from ..core import Component
    from .window import Window


class WindowEventRouter:
    """事件路由编排（持有窗口引用；不含平台细节）"""

    def __init__(self, window: "Window"):
        self._window = window
        # 键盘按下追踪（key_code 插入序）：失焦时按 LIFO 合成 KEY_UP，避免按键状态卡住。
        self._pressed_keys: Dict[int, None] = {}
        # 最近一次键盘事件携带的修饰键快照（ctrl, shift, alt）。
        self._modifiers: Tuple[bool, bool, bool] = (False, False, False)
        # 当前拖拽悬停目标（组件级 ENTER / LEAVE 由目标切换合成，不依赖平台）。
        self._drag_target: Optional[Any] = None
        self._drag_last_data: Optional[Any] = None

    # ==================== 事件入口 ====================

    def handle_event(self, event):
        """统一事件入口（性能统计包裹，实际分派见 ``route_event``）

        事件流三个阶段：
        1. 捕获阶段（Capturing）：从 Window 向下传播到目标父组件
        2. 目标阶段（Target）：触发目标组件的事件
        3. 冒泡阶段（Bubbling）：从目标向上传播回 Window

        注：Window 是三阶段传播的边界节点，其自身 ``on()`` 回调不被派发
        （窗口级事件使用构造回调，如 ``on_resize`` / ``on_window_focus``）。
        """
        perf_stats = getattr(self._window, "perf_stats", None)
        probe = bool(getattr(self._window, "_frame_probe_enabled", False))
        measure = perf_stats is not None or probe
        event_start = time.perf_counter() if measure else 0.0
        try:
            self.route_event(event)
        finally:
            if measure:
                duration_ms = (time.perf_counter() - event_start) * 1000
                if perf_stats is not None:
                    perf_stats.record_event(str(event.type), duration_ms)
                if probe:
                    self._window.frame_metrics.record_event(duration_ms)

    def route_event(self, event):
        """事件路由主体（由 ``handle_event`` 调用，耗时统计由外层负责）"""
        window = self._window

        # ✅ 对于鼠标事件，先查找目标组件
        if isinstance(event, MouseInputEvent):
            mouse_data = event.mouse
            if mouse_data:
                if isinstance(mouse_data, MouseEvent):
                    # 鼠标事件同样携带完整修饰键快照；状态变化时先派发
                    # MODIFIERS_CHANGED，保证只监听状态变化的消费者也能同步。
                    self._apply_modifiers(
                        (bool(mouse_data.ctrl), bool(mouse_data.shift), bool(mouse_data.alt)),
                        source=getattr(event, "source", None),
                    )
                # focus-visible：指针按下进入指针模态（焦点环隐藏）；移动 / 释放
                # 不改变模态，避免拖拽过程反复切换。
                if event.type == EventType.MOUSE_DOWN:
                    window.focus_manager.note_input(FocusManager.MODALITY_POINTER)
                target = None

                # ✅ 检查是否有组件捕获了鼠标（所有鼠标事件类型均需检查）
                mouse_capture = window.focus_manager.get_mouse_capture()
                if mouse_capture is not None and not self.is_component_interactive(mouse_capture):
                    # 捕获者被新出现的 barrier 浮层遮挡：结束捕获，避免拖拽穿透遮罩
                    window.focus_manager.release_mouse_capture(mouse_capture)
                    mouse_capture = None

                # ✅ 点击浮层面板外：在目标解析前交给浮层宿主（不再依赖全屏命中）。
                # 命中面板/barrier 时返回 False，事件继续按正常路径路由。
                if event.type == EventType.MOUSE_DOWN and mouse_capture is None:
                    if window.overlay_host.handle_overlay_outside_press(mouse_data.x, mouse_data.y):
                        window._click_synthesizer.clear_down(mouse_data.button)
                        event.stop_propagation()
                        return

                # ✅ 对于 MOUSE_MOVE 事件，先处理鼠标追踪（触发 MOUSE_ENTER/LEAVE）
                if event.type == EventType.MOUSE_MOVE:
                    # 查找当前鼠标下的组件（用于鼠标追踪）
                    hover_target = window.find_component_at(mouse_data.x, mouse_data.y)

                    # 处理鼠标追踪，触发 MOUSE_ENTER/LEAVE 事件
                    window._dispatcher.handle_pointer_motion(event, hover_target)

                    # 如果有组件捕获了鼠标，MOUSE_MOVE 也发给捕获者
                    if mouse_capture:
                        target = mouse_capture
                    else:
                        target = hover_target
                else:
                    # 其他鼠标事件（DOWN/UP等），正常查找目标
                    if mouse_capture:
                        target = mouse_capture
                    else:
                        # 查找鼠标位置下的组件
                        target = window.find_component_at(mouse_data.x, mouse_data.y)

                if target and target != window:
                    event.target = target

                    # ✅ 记录按下目标（按按键区分），供 CLICK 合成校验 down/up 目标一致性
                    if event.type == EventType.MOUSE_DOWN:
                        window._click_synthesizer.record_down(mouse_data.button, target)

                    self.dispatch_event(event, target)

                    if event.type == EventType.MOUSE_UP and mouse_data.is_left_button:
                        self.synthesize_click_event(mouse_data, target)

                    return

                # ✅ 按下发生在空白区域/窗口自身：清除该按键的按下目标，
                # 避免残留记录导致后续在组件上释放时误判为 CLICK
                if event.type == EventType.MOUSE_DOWN:
                    window._click_synthesizer.clear_down(mouse_data.button)
                    # 点击空白区域清除组件焦点（与 Web / Element Plus 行为一致）
                    window.focus_manager.clear_focus()

        # 处理窗口级别的事件
        if event.type == EventType.WINDOW_CLOSE:
            # ✅ 托盘模式：隐藏到托盘而不是关闭
            if window._tray_bound:
                window.hide_to_tray()
                event.stop_propagation()
                return
            # ✅ 关闭处理器：返回 False 阻止关闭（真实 WM_CLOSE 与 headless 同步路径一致）
            if window._close_handler is not None and not window._close_handler():
                event.stop_propagation()
                return
            # 正常关闭
            window.close()
            event.stop_propagation()
            return

        elif event.type == EventType.WINDOW_DESTROY:
            # 用户销毁回调由 _on_destroy 统一触发（close / 平台销毁两条路径仅一次）
            if hasattr(window, "_on_destroy"):
                window._on_destroy()
            event.stop_propagation()
            return

        elif event.type == EventType.WINDOW_MINIMIZE:
            # 最小化：挂起帧循环（不可见窗口不再持续渲染）
            window._suspend_frame_loop()
            event.stop_propagation()
            return

        elif event.type in (EventType.WINDOW_MAXIMIZE, EventType.WINDOW_RESTORE):
            # 恢复/最大化：标记重布局 + 重绘，并恢复帧循环（有活跃动画时重新调度）
            window._needs_layout = True
            window.request_repaint()
            window._resume_frame_loop()
            event.stop_propagation()
            return

        elif event.type == EventType.WINDOW_RESIZE:
            # 尺寸变化：标记重布局 + 请求重绘。
            # 逻辑尺寸更新与 on_resize 通知由 _on_paint 的尺寸检测统一负责
            # （避免同一尺寸变化被事件与绘制两条路径重复通知）。
            window._needs_layout = True
            window.request_repaint()
            # Windows 把"从最小化恢复"映射为 WINDOW_RESIZE（WINDOW_RESTORE
            # 全仓无发送方），不在这里恢复帧循环会让最小化→恢复后的动画永久冻结。
            # resume_frame_loop 幂等：未挂起时直接返回。
            window._resume_frame_loop()
            event.stop_propagation()
            return

        elif event.type == EventType.WINDOW_MOVE:
            data = event.window
            if data and window.on_window_move:
                # 回调签名：(x: int, y: int) 逻辑像素客户区坐标
                window.on_window_move(data.x, data.y)
            event.stop_propagation()
            return

        elif event.type == EventType.DROP_FILES:
            data = event.drop
            if data:
                self._drag_target = None
                self._drag_last_data = None
                # 先派发给落点组件（Upload 等）；未消费时回退到窗口级回调。
                # 回调签名：(files: List[str], x: int, y: int) 客户区逻辑像素坐标
                target = window.find_component_at(data.x, data.y)
                if target is not None and target is not window:
                    event.target = target
                    self.dispatch_event(event, target)
                if not event.is_stopped and window.on_drop_files:
                    window.on_drop_files(data.files, data.x, data.y)
            event.stop_propagation()
            return

        elif event.type in (EventType.DRAG_ENTER, EventType.DRAG_OVER, EventType.DRAG_LEAVE):
            self._route_drag_event(event)
            return

        elif event.type == EventType.DPI_CHANGED:
            data = event.dpi
            if data:
                # ✅ DPI 变化：标记重布局 + 强制重测文本（缓存测量失效）
                window._needs_layout = True
                window._force_remeasure = True
                if window.on_dpi_changed:
                    # 回调签名：(old_dpi: int, new_dpi: int, scale: float)
                    window.on_dpi_changed(data.old_dpi, data.new_dpi, data.scale)
                # 触发重绘（布局会在下一帧 _on_paint 中重算）
                window.request_repaint()
            event.stop_propagation()
            return

        elif event.type == EventType.MONITOR_CHANGED:
            data = event.monitor
            if data and window.on_monitor_changed:
                # 回调签名：(monitor_id, reason: str)；monitor_id 为 MonitorInfo.id
                # reason ∈ {"window_moved", "display_change"}
                window.on_monitor_changed(data.monitor_handle, data.reason)
            event.stop_propagation()
            return

        elif event.type in (EventType.APP_FOREGROUND, EventType.APP_BACKGROUND):
            foreground = event.type == EventType.APP_FOREGROUND
            app = getattr(window, "_app", None)
            if app is not None:
                # 应用级事件归 App：多窗口收到的 WM_ACTIVATEAPP 在此去重，
                # 状态变化时广播一次 App 级与各窗口级兼容回调。
                app._set_app_foreground(foreground)
            else:
                # 无 App 的独立窗口保留单窗口兼容行为
                if foreground:
                    window._notify_activation()
                    if window.on_app_foreground:
                        window.on_app_foreground()
                elif window.on_app_background:
                    window.on_app_background()
            event.stop_propagation()
            return

        elif event.type == EventType.WINDOW_FOCUS:
            window._notify_activation()
            if window.on_window_focus:
                window.on_window_focus()
            event.stop_propagation()
            return

        elif event.type == EventType.WINDOW_BLUR:
            self._release_pressed_keys_on_blur()
            self._drag_target = None
            self._drag_last_data = None
            if window.on_window_blur:
                window.on_window_blur()
            event.stop_propagation()
            return

        elif event.type in (EventType.KEY_DOWN, EventType.KEY_UP):
            # focus-visible：键盘输入进入键盘模态（焦点环恢复可见）
            window.focus_manager.note_input(FocusManager.MODALITY_KEYBOARD)
            self._track_key_state(event)
            self.dispatch_key_event(event)
            event.stop_propagation()
            return

        elif event.type == EventType.MODIFIERS_CHANGED:
            window.focus_manager.note_input(FocusManager.MODALITY_KEYBOARD)
            modifiers_data = getattr(event, "modifiers", None)
            if modifiers_data is not None:
                self._modifiers = (
                    bool(modifiers_data.ctrl),
                    bool(modifiers_data.shift),
                    bool(modifiers_data.alt),
                )
            self.dispatch_key_event(event)
            event.stop_propagation()
            return

        elif event.type == EventType.CHAR_INPUT:
            # 字符输入交给有焦点的组件
            focused_component = self.focused_interactive_component()
            if focused_component and hasattr(focused_component, "handle_char_input"):
                if focused_component.handle_char_input(ord(event.key.char)):
                    event.stop_propagation()
                    return

        elif event.type == EventType.IME_COMPOSITION_START:
            # IME 开始组合
            focused_component = self.focused_interactive_component()
            if focused_component and hasattr(focused_component, "_handle_ime_composition"):
                focused_component._handle_ime_composition("")
                event.stop_propagation()
                return

        elif event.type == EventType.IME_PREEDIT:
            # IME 预编辑文本变化
            focused_component = self.focused_interactive_component()
            if focused_component and hasattr(focused_component, "_handle_ime_composition"):
                focused_component._handle_ime_composition(event.key.char)
                event.stop_propagation()
                return

        elif event.type == EventType.IME_COMPOSITION_END:
            # IME 组合结束
            focused_component = self.focused_interactive_component()
            if focused_component:
                if event.key.char:  # 有文本内容
                    if hasattr(focused_component, "_handle_ime_composition_end"):
                        focused_component._handle_ime_composition_end(event.key.char)
                else:
                    if hasattr(focused_component, "_handle_ime_end_composition"):
                        focused_component._handle_ime_end_composition()
                event.stop_propagation()
                return

    # ==================== 分发与合成 ====================

    def dispatch_event(self, event, target, bubble: bool = True):
        """统一的事件分发入口（委托 EventDispatcher）

        完整三阶段事件流：捕获（Window→目标）→ 目标 → 冒泡（目标→Window）。
        `bubble=False` 用于合成的 MOUSE_ENTER/LEAVE（DOM 语义不冒泡）。
        """
        self._window._dispatcher.dispatch(event, target, bubble)

    def dispatch_key_event(self, event):
        """键盘事件统一派发（KEY_DOWN / KEY_UP 共用）

        聚焦组件优先；无聚焦组件时按树遍历（深度优先，命中即停）。
        焦点组件已被 barrier 浮层遮挡或已隐藏时先清除焦点，防止输入穿透遮罩。

        Tab / Shift+Tab 走焦点遍历（O1.4）：顺序为「内容逻辑树 → 浮层 z 序」，
        被 barrier 遮挡的组件不参与，``focus_trap`` 层内 Tab 不逃逸；
        非 barrier 交互面板（Picker 面板）注册的焦点作用域同样限制 Tab 顺序
        （宿主 ``focus_order`` 过滤），作用域内无可聚焦件时 Tab 无操作、不逃逸。
        """
        key = getattr(event, "key", None)
        key_name = getattr(key, "key_name", None) if key is not None else None
        if event.type == EventType.KEY_DOWN and key_name == "Tab" and not getattr(event, "is_stopped", False):
            focus_manager = self._window.focus_manager
            host = getattr(self._window, "overlay_host", None)
            in_focus_scope = host is not None and host.focus_scope_root() is not None
            if focus_manager.focus_next(backward=bool(getattr(key, "shift", False))) is not None:
                event.stop_propagation()
                return
            if in_focus_scope:
                # 焦点作用域内无可用目标：Tab 不逃逸（不落到树遍历 / 页面顺序）。
                # 典型场景：Picker 面板打开时焦点停在触发器 Input（面板内无独立
                # 可聚焦件），Tab 若继续下沉会触发触发器 focus-out 并误关面板。
                event.stop_propagation()
                return

        focused = self.focused_interactive_component()
        if focused:
            event.target = focused
            self.dispatch_event(event, focused)
        else:
            self._window._dispatcher.dispatch_key_to_tree(event)

    # ==================== 输入状态（修饰键 / 失焦清理） ====================

    def _track_key_state(self, event) -> None:
        """维护按下键集合与修饰键快照；修饰键变化时先派发 MODIFIERS_CHANGED。"""
        key = getattr(event, "key", None)
        if key is None:
            return
        if event.type == EventType.KEY_DOWN:
            # 同一键的重复 KEY_DOWN 不改变插入序，失焦时仍只合成一次 KEY_UP。
            self._pressed_keys[key.key_code] = None
        elif event.type == EventType.KEY_UP:
            self._pressed_keys.pop(key.key_code, None)
        mods = (bool(key.ctrl), bool(key.shift), bool(key.alt))
        self._apply_modifiers(mods, source=getattr(event, "source", None))

    def _apply_modifiers(self, mods: Tuple[bool, bool, bool], source=None) -> None:
        """更新修饰键快照；仅在变化时派发一次 MODIFIERS_CHANGED。"""
        if mods == self._modifiers:
            return
        self._modifiers = mods
        self._dispatch_modifiers_changed(mods, source=source)

    def _dispatch_modifiers_changed(self, mods: Tuple[bool, bool, bool], source=None) -> None:
        event = ModifiersInputEvent(
            EventType.MODIFIERS_CHANGED,
            ModifiersEvent(ctrl=mods[0], shift=mods[1], alt=mods[2]),
            source=source,
        )
        self.dispatch_key_event(event)

    def _release_pressed_keys_on_blur(self) -> None:
        """窗口失焦：按 LIFO 合成 KEY_UP（is_synthetic=True），再复位修饰键状态。

        键盘输入由系统发给前台窗口，失焦后系统不再投递对应的 KEY_UP；
        不清理会让聚焦组件/快捷键长期以为按键仍按下。
        """
        old_mods = self._modifiers
        pressed_codes: List[int] = list(reversed(list(self._pressed_keys.keys())))
        if not pressed_codes and old_mods == (False, False, False):
            return

        self._pressed_keys.clear()
        self._modifiers = (False, False, False)
        ctrl, shift, alt = old_mods
        for key_code in pressed_codes:
            event = KeyInputEvent(
                EventType.KEY_UP,
                KeyEvent(
                    key_code=key_code,
                    ctrl=ctrl,
                    shift=shift,
                    alt=alt,
                    is_synthetic=True,
                ),
                source=None,
            )
            self.dispatch_key_event(event)
        if old_mods != (False, False, False):
            self._dispatch_modifiers_changed((False, False, False), source=None)

    def synthesize_click_event(self, mouse_data, target):
        """合成点击事件（委托 ClickSynthesizer）"""
        self._window._click_synthesizer.synthesize(mouse_data, target)

    def handle_mouse_tracking(self, event, current_component):
        """处理鼠标移入/移出追踪（委托 EventDispatcher）"""
        self._window._dispatcher.handle_pointer_motion(event, current_component)

    # ==================== 键盘 / 字符 / IME 公开入口 ====================

    def handle_keyboard_event(self, event) -> bool:
        """处理键盘事件（KEY_DOWN / KEY_UP 直呼入口）"""
        self._window.focus_manager.note_input(FocusManager.MODALITY_KEYBOARD)
        if event.type in (EventType.KEY_DOWN, EventType.KEY_UP):
            self._track_key_state(event)
        self.dispatch_key_event(event)
        return bool(getattr(event, "is_stopped", False))

    def handle_char_input(self, char_code: int) -> bool:
        """处理字符输入（由平台层调用）"""
        focused_component = self.focused_interactive_component()

        if focused_component and hasattr(focused_component, "handle_char_input"):
            return bool(focused_component.handle_char_input(char_code))

        return False

    def handle_ime_composition(self, composition_text: str):
        """处理 IME 组合事件（由平台层调用）"""
        focused_component = self.focused_interactive_component()

        if focused_component and hasattr(focused_component, "_handle_ime_composition"):
            focused_component._handle_ime_composition(composition_text)

    def handle_ime_composition_end(self, final_text: str):
        """处理 IME 组合结束事件（由平台层调用）"""
        focused_component = self.focused_interactive_component()

        if focused_component and hasattr(focused_component, "_handle_ime_composition_end"):
            focused_component._handle_ime_composition_end(final_text)

    def handle_ime_end_composition(self):
        """处理 IME 结束组合事件（由平台层调用）"""
        focused_component = self.focused_interactive_component()

        if focused_component:
            # 重置 IME 状态
            if hasattr(focused_component, "_ime_composition_text"):
                focused_component._ime_composition_text = ""
            if hasattr(focused_component, "_ime_composing"):
                focused_component._ime_composing = False
            # 记录 IME 结束时间，用于阻止后续 WM_CHAR
            if hasattr(focused_component, "_ime_end_time"):
                focused_component._ime_end_time = time.time()
            # 触发重绘
            focused_component.request_repaint()

    # ==================== 浮层交互态校正 ====================

    def is_component_interactive(self, component: Optional["Component"]) -> bool:
        """组件当前是否可接收交互：可见、仍在窗口树内、未被 barrier 浮层遮挡。"""
        window = self._window
        if component is None:
            return False
        if not getattr(component, "visible", True):
            return False
        manager = window.overlay_host
        node: Optional["Component"] = component
        while node is not None and node is not manager:
            # 祖先不可见（隐藏浮层 / keep_alive 子树）同样不可交互
            if not getattr(node, "visible", True):
                return False
            # inert 子树（退场中的旧路由页）仍绘制，但鼠标 / 焦点 / 键盘全部失效
            if getattr(node, "_inert", False):
                return False
            node = getattr(node, "parent", None)
        if node is None:
            return False
        return not window.overlay_host.is_blocked_by_opaque(component)

    def focused_interactive_component(self) -> Optional["Component"]:
        """当前焦点组件；已不可交互时清除焦点并返回 None。"""
        window = self._window
        focused: Optional["Component"] = window.focus_manager.get_focused_component()
        if focused is not None and not self.is_component_interactive(focused):
            window.focus_manager.clear_focus()
            return None
        return focused

    def clear_click_down(self, button: str = "left") -> None:
        """手势消费本次按压后清除待合成点击，避免拖动/缩放结束再触发 CLICK。"""
        self._window._click_synthesizer.clear_down(button)

    def refresh_interaction(self) -> None:
        """校正当前交互状态：焦点 / 鼠标捕获 / 悬停路径落在不可交互子树时清理。

        除浮层层级变化（``refresh_overlay_interaction``）外，路由页进入 / 退出
        inert 过渡也复用此入口，保证旧页不继续收到 ENTER/MOVE/UP 等指针事件。
        """
        window = self._window
        focus_manager = getattr(window, "focus_manager", None)
        if focus_manager is not None:
            focused = focus_manager.get_focused_component()
            if focused is not None and not self.is_component_interactive(focused):
                focus_manager.clear_focus()

            captured = focus_manager.get_mouse_capture()
            if captured is not None and not self.is_component_interactive(captured):
                focus_manager.release_mouse_capture(captured)

        synthesizer = getattr(window, "_click_synthesizer", None)
        down_targets = getattr(synthesizer, "_mouse_down_targets", None) if synthesizer is not None else None
        if synthesizer is not None and isinstance(down_targets, dict):
            for button, down_target in list(down_targets.items()):
                if down_target is not None and not self.is_component_interactive(down_target):
                    synthesizer.clear_down(button)

        dispatcher = getattr(window, "_dispatcher", None)
        if dispatcher is None:
            return
        last_component = dispatcher.last_component
        if last_component is None or self.is_component_interactive(last_component):
            return

        # 悬停路径失效：沿旧路径派发 LEAVE（叶子优先）后重置追踪
        for comp in reversed(dispatcher.ancestor_path(last_component)):
            evt = self._synthetic_mouse_leave_event()
            evt.target = comp
            self.dispatch_event(evt, comp, bubble=False)
        dispatcher.reset()

    def refresh_overlay_interaction(self) -> None:
        """浮层出现/隐藏/重排后校正焦点、鼠标捕获与悬停态。

        barrier 浮层出现或层级变化后，下层组件可能已被遮挡但仍持有焦点、
        鼠标捕获或悬停状态；继续向它们派发键盘/鼠标事件会穿透遮罩。
        非 barrier 浮层（tooltip/popover 等）不影响下层交互，校正为空操作。
        """
        self.refresh_interaction()

    def mouse_capture_changed(self, captured: bool):
        """FocusManager 鼠标捕获钩子：打通平台层 SetCapture/ReleaseCapture

        逻辑捕获生效时同步调用平台 SetCapture，保证拖拽出窗口后仍能收到
        MOUSE_MOVE / MOUSE_UP；释放时调用 ReleaseCapture 恢复常规分发。
        """
        window = self._window
        if window._platform_window is None:
            return
        try:
            if captured:
                window._platform_window.capture_mouse()
            else:
                window._platform_window.release_mouse_capture()
        except Exception as e:
            logger.warning("Mouse capture sync error: %s", e)

    def handle_capture_lost(self):
        """平台通知：鼠标捕获被系统夺走（WM_CAPTURECHANGED）

        清理逻辑捕获状态，避免后续鼠标事件被错误路由给已结束拖拽的组件；
        同时清空按下目标（拖拽出窗口后的 MOUSE_UP 不得合成幽灵 CLICK）。
        """
        self._window.focus_manager.release_mouse_capture()
        self._window._click_synthesizer.clear_all_down()

    def handle_mouse_leave(self):
        """处理鼠标离开窗口客户区（由平台层 WM_MOUSELEAVE 调用）

        对当前悬停路径上的全部组件派发 MOUSE_LEAVE（叶子优先），
        并重置追踪状态，使鼠标重新进入时能正常触发 ENTER。
        """
        window = self._window
        dispatcher = window._dispatcher
        if not dispatcher.tracking_initialized:
            return
        last_component = dispatcher.take_last_component()
        if last_component is None:
            return
        for comp in reversed(dispatcher.ancestor_path(last_component)):
            evt = self._synthetic_mouse_leave_event()
            evt.target = comp
            self.dispatch_event(evt, comp, bubble=False)

    def _synthetic_mouse_leave_event(self) -> MouseInputEvent:
        """构造合成的 MOUSE_LEAVE（带当前修饰键快照）。"""
        ctrl, shift, alt = self._modifiers
        return MouseInputEvent(
            EventType.MOUSE_LEAVE,
            MouseEvent(x=-1, y=-1, shift=shift, ctrl=ctrl, alt=alt),
            source=None,
        )

    # ==================== 拖拽悬停路由 ====================

    def _route_drag_event(self, event) -> None:
        """平台拖拽悬停事件 → 组件级 ENTER / OVER / LEAVE + 窗口级回退回调。

        平台只在进入/离开窗口时发事件；组件级 ENTER/LEAVE 由 UI 层在
        命中目标切换时合成（旧目标 LEAVE → 新目标 ENTER），保证落区高亮
        在滑入/滑出组件时可靠更新。
        """
        window = self._window
        data = getattr(event, "drag", None)
        if data is None:
            event.stop_propagation()
            return

        if event.type == EventType.DRAG_LEAVE:
            target = self._drag_target
            self._drag_target = None
            self._drag_last_data = None
            if target is not None and target is not window:
                event.target = target
                self.dispatch_event(event, target)
            if not event.is_stopped and window.on_drag_leave:
                window.on_drag_leave()
            event.stop_propagation()
            return

        target = window.find_component_at(data.x, data.y)
        if target is window:
            target = None
        if target is not self._drag_target:
            old_target = self._drag_target
            self._drag_target = target
            if old_target is not None and old_target is not window:
                last = self._drag_last_data if self._drag_last_data is not None else data
                self._emit_synthetic_drag(EventType.DRAG_LEAVE, last, old_target)
            if target is not None and event.type == EventType.DRAG_OVER:
                self._emit_synthetic_drag(EventType.DRAG_ENTER, data, target)
        self._drag_last_data = data

        if target is not None and target is not window:
            event.target = target
            self.dispatch_event(event, target)
        if not event.is_stopped:
            if event.type == EventType.DRAG_ENTER:
                if window.on_drag_enter:
                    window.on_drag_enter(data.files, data.x, data.y)
            else:
                if window.on_drag_over:
                    window.on_drag_over(data.files, data.x, data.y)
        event.stop_propagation()

    def _emit_synthetic_drag(self, event_type: EventType, data, target) -> None:
        """目标切换时向组件合成拖拽 ENTER / LEAVE（不触发窗口级回调）。"""
        event = DragInputEvent(
            event_type,
            DragEvent(files=list(data.files), x=data.x, y=data.y),
            source=None,
        )
        event.target = target
        self.dispatch_event(event, target)


__all__ = ["WindowEventRouter"]
