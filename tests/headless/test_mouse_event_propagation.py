"""鼠标事件传递回归测试

覆盖以下修复：
- #1 MOUSE_ENTER/LEAVE 沿公共祖先链分发（子组件间移动不产生容器级悬停抖动）
- #2 CLICK 合成校验 down/up 目标一致性（跨组件拖放 / 空白按下不产生 click）
- #3 逻辑鼠标捕获与平台层打通（capture_mouse / release_mouse_capture / handle_capture_lost）
- #4 handle_mouse_leave 清理悬停状态（对应平台 WM_MOUSELEAVE）
- #5 首次 MOUSE_MOVE 即触发 ENTER（不再吞掉首帧）
- #7 同一事件类型多回调共存，off(callback) 移除单个
- #8 双击计数校验目标组件一致（跨目标快速点击不产生 DOUBLE_CLICK）
"""

from lyncui.core.events import CustomEvent, Event, EventType
from lyncui.ui import Button, Column, Component, Row, Window


def _button(text, on_click=None):
    return Button(text, on_click=on_click)


# ==================== #1 ENTER/LEAVE 公共祖先链 ====================


class TestEnterLeaveCommonAncestor:
    def _build(self):
        """Window → Column(padding=10) → [ButtonA, ButtonB]，记录各组件 ENTER/LEAVE 次数"""
        events = {"column_enter": 0, "column_leave": 0, "a_enter": 0, "a_leave": 0, "b_enter": 0, "b_leave": 0}

        col = Column(padding=10, spacing=0)
        col.on(EventType.MOUSE_ENTER, lambda e: events.__setitem__("column_enter", events["column_enter"] + 1))
        col.on(EventType.MOUSE_LEAVE, lambda e: events.__setitem__("column_leave", events["column_leave"] + 1))

        btn_a = Button("A")
        btn_a.on(EventType.MOUSE_ENTER, lambda e: events.__setitem__("a_enter", events["a_enter"] + 1))
        btn_a.on(EventType.MOUSE_LEAVE, lambda e: events.__setitem__("a_leave", events["a_leave"] + 1))

        btn_b = Button("B")
        btn_b.on(EventType.MOUSE_ENTER, lambda e: events.__setitem__("b_enter", events["b_enter"] + 1))
        btn_b.on(EventType.MOUSE_LEAVE, lambda e: events.__setitem__("b_leave", events["b_leave"] + 1))

        col.add_child(btn_a)
        col.add_child(btn_b)

        win = Window(title="T", width=400, height=300, child=col)
        return win, events, col, btn_a, btn_b

    def test_move_between_siblings_no_container_flicker(self, headless_runner):
        """ButtonA → ButtonB：容器不收到 LEAVE/ENTER（公共祖先不参与），仅叶子切换"""
        win, events, col, btn_a, btn_b = self._build()
        runner = headless_runner(win)
        runner.pump_frame()

        # 首次移动进入 ButtonA（首帧即触发 ENTER：#5）
        runner.move_mouse(20, 20)  # ButtonA 内（padding=10 偏移后）
        assert events["a_enter"] == 1
        assert events["column_enter"] == 1  # 从窗口外进入 Column 路径

        # 移动到 ButtonB：只有 A LEAVE / B ENTER，Column 无任何事件（悬停保持）
        runner.move_mouse(20, 60)
        assert events["a_leave"] == 1
        assert events["b_enter"] == 1
        assert events["column_enter"] == 1
        assert events["column_leave"] == 0

    def test_move_padding_to_child_no_container_leave(self, headless_runner):
        """Column 内边距 → ButtonA：Column 不收到 LEAVE（鼠标仍在其内部）"""
        win, events, col, btn_a, btn_b = self._build()
        runner = headless_runner(win)
        runner.pump_frame()

        runner.move_mouse(3, 60)  # Column padding 区（x < padding=10）
        assert events["column_enter"] == 1

        runner.move_mouse(20, 20)  # 移到 ButtonA
        assert events["a_enter"] == 1
        assert events["column_leave"] == 0  # 仍悬停在 Column 内

    def test_leave_column_to_window_background(self, headless_runner):
        """ButtonA → 窗口空白区：Column 与 A 都收到 LEAVE（叶子优先）"""
        win, events, col, btn_a, btn_b = self._build()
        runner = headless_runner(win)
        runner.pump_frame()

        runner.move_mouse(20, 20)  # ButtonA
        runner.move_mouse(300, 200)  # 窗口空白（Column 外）
        assert events["a_leave"] == 1
        assert events["column_leave"] == 1
        assert events["b_enter"] == 0

    def test_enter_column_from_window_background(self, headless_runner):
        """窗口空白 → Column padding：Column 收到 ENTER（进入其边界）"""
        win, events, col, btn_a, btn_b = self._build()
        runner = headless_runner(win)
        runner.pump_frame()

        runner.move_mouse(300, 200)  # 空白
        assert events["column_enter"] == 0

        runner.move_mouse(3, 60)  # Column padding
        assert events["column_enter"] == 1


# ==================== #2 CLICK down/up 目标一致性 ====================


class TestClickTargetConsistency:
    def test_drag_between_buttons_no_click(self, headless_runner):
        """A 上按下、B 上释放 → 两个按钮都不产生 CLICK"""
        clicks = []
        btn_a = _button("A", on_click=lambda e=None: clicks.append("a"))
        btn_b = _button("B", on_click=lambda e=None: clicks.append("b"))
        row = Row(spacing=0, children=[btn_a, btn_b])
        win = Window(title="T", width=400, height=300, child=row)
        runner = headless_runner(win)
        runner.pump_frame()

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 20, 16)  # A 上
        runner.dispatch_mouse(EventType.MOUSE_UP, 130, 16)  # B 上（B 位于 A 右侧）
        assert clicks == []

    def test_down_on_empty_up_on_button_no_click(self, headless_runner):
        """空白处按下、按钮上释放 → 不产生 CLICK"""
        clicks = []
        btn = _button("A", on_click=lambda e=None: clicks.append("click"))
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 300, 200)  # 空白
        runner.dispatch_mouse(EventType.MOUSE_UP, 20, 16)  # 按钮上
        assert clicks == []

    def test_same_target_click_fires(self, headless_runner):
        """同一目标按下/释放 → CLICK 正常触发（回归保障）"""
        clicks = []
        btn = _button("A", on_click=lambda e=None: clicks.append("click"))
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(20, 16)
        assert clicks == ["click"]

    def test_down_on_empty_after_previous_click_no_click(self, headless_runner):
        """上次点击后，再在空白处按下、按钮上释放 → 不产生 CLICK（残留记录不误判）"""
        clicks = []
        btn = _button("A", on_click=lambda e=None: clicks.append("click"))
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()

        runner.click(20, 16)  # 正常点击，记录按下目标
        assert clicks == ["click"]

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 300, 200)  # 空白处按下 → 清除记录
        runner.dispatch_mouse(EventType.MOUSE_UP, 20, 16)  # 按钮上释放
        assert clicks == ["click"]  # 不再产生新的 CLICK


# ==================== #3 鼠标捕获与平台层打通 ====================


class TestMouseCapturePlatformSync:
    def test_request_capture_calls_platform(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Button("A"))
        runner = headless_runner(win)
        runner.pump_frame()

        win.focus_manager.request_mouse_capture(win._children[0])
        methods = [c["method"] for c in runner._headless_window.calls]
        assert "capture_mouse" in methods

        win.focus_manager.release_mouse_capture()
        methods = [c["method"] for c in runner._headless_window.calls]
        assert "release_mouse_capture" in methods

    def test_capture_routes_events_until_released(self, headless_runner):
        """捕获期间事件路由给捕获者；handle_capture_lost 后恢复正常"""
        captured_ups = []
        btn = Button("A")
        btn.on(EventType.MOUSE_UP, lambda e: captured_ups.append(1))
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()

        win.focus_manager.request_mouse_capture(btn)
        runner.dispatch_mouse(EventType.MOUSE_UP, 300, 200)  # 空白处释放 → 仍发给捕获者
        assert len(captured_ups) == 1

        win.handle_capture_lost()  # 模拟 WM_CAPTURECHANGED（Alt+Tab 等）
        runner.dispatch_mouse(EventType.MOUSE_UP, 300, 200)
        assert len(captured_ups) == 1  # 不再路由给按钮


# ==================== #4 handle_mouse_leave 清理悬停 ====================


class TestMouseLeaveWindow:
    def test_leave_clears_hover_then_reenter_fires_enter(self, headless_runner):
        enters, leaves = [], []
        btn = Button("A")
        btn.on(EventType.MOUSE_ENTER, lambda e: enters.append(1))
        btn.on(EventType.MOUSE_LEAVE, lambda e: leaves.append(1))
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()

        runner.move_mouse(20, 16)
        assert len(enters) == 1

        win.handle_mouse_leave()  # 模拟 WM_MOUSELEAVE
        assert len(leaves) == 1

        runner.move_mouse(20, 16)  # 重新进入 → 再次 ENTER
        assert len(enters) == 2


# ==================== #5 首帧 ENTER ====================


class TestFirstFrameEnter:
    def test_first_move_fires_enter(self, headless_runner):
        enters = []
        btn = Button("A")
        btn.on(EventType.MOUSE_ENTER, lambda e: enters.append(1))
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()

        runner.move_mouse(20, 16)  # 首次移动即应触发 ENTER
        assert len(enters) == 1


# ==================== #7 多回调共存 ====================


class TestMultipleCallbacks:
    def test_multiple_callbacks_all_fire(self):
        c = Component()
        calls = []
        c.on(EventType.MOUSE_CLICK, lambda e: calls.append(1))
        c.on(EventType.MOUSE_CLICK, lambda e: calls.append(2))

        event = CustomEvent("t")
        event.type = EventType.MOUSE_CLICK
        event.event_phase = Event.AT_TARGET
        c.handle_event(event)
        assert calls == [1, 2]

    def test_off_removes_single_callback(self):
        c = Component()
        calls = []

        def h1(e):
            calls.append(1)

        def h2(e):
            calls.append(2)

        c.on(EventType.MOUSE_CLICK, h1)
        c.on(EventType.MOUSE_CLICK, h2)
        c.off(EventType.MOUSE_CLICK, h1)

        event = CustomEvent("t")
        event.type = EventType.MOUSE_CLICK
        event.event_phase = Event.AT_TARGET
        c.handle_event(event)
        assert calls == [2]

    def test_off_clears_all(self):
        c = Component()
        calls = []

        def h1(e):
            calls.append(1)

        c.on(EventType.MOUSE_CLICK, h1)
        c.off(EventType.MOUSE_CLICK)
        assert EventType.MOUSE_CLICK not in c._event_callbacks

    def test_user_callback_does_not_override_internal(self, headless_runner):
        """用户 on(MOUSE_DOWN) 不再覆盖 Button 内部 pressed 状态处理"""
        pressed = []

        class TrackingButton(Button):
            def __init__(self, text, **kwargs):
                super().__init__(text, **kwargs)
                self.on(EventType.MOUSE_DOWN, lambda e: pressed.append(1))

        btn = TrackingButton("A", on_click=lambda e=None: None)  # on_click 存在时 Button 注册内部 DOWN/UP 处理
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 20, 16)
        assert len(pressed) == 1
        assert btn._pressed is True  # 内部 handler 仍生效


# ==================== #8 双击目标一致性 ====================


class TestDoubleClickTargetIdentity:
    def test_rapid_clicks_on_different_targets_no_double_click(self, headless_runner):
        dbls_a, dbls_b = [], []
        btn_a = Button("A")
        btn_a.on(EventType.MOUSE_DOUBLE_CLICK, lambda e: dbls_a.append(1))
        btn_b = Button("B")
        btn_b.on(EventType.MOUSE_DOUBLE_CLICK, lambda e: dbls_b.append(1))

        win = Window(title="T", width=400, height=300)
        win.add_child(btn_a)
        win.add_child(btn_b)  # btn_b 位于 btn_a 之上（同位置）
        runner = headless_runner(win)
        runner.pump_frame()

        runner.click(20, 16)  # 命中 btn_b（后添加者在上）
        assert len(dbls_b) == 0

        win.remove_child(btn_b)  # 目标切换为 btn_a
        runner.click(20, 16)
        assert len(dbls_a) == 0  # 跨目标快速点击不累计双击
        assert len(dbls_b) == 0

    def test_same_target_rapid_clicks_fire_double_click(self, headless_runner):
        dbls = []
        btn = Button("A")
        btn.on(EventType.MOUSE_DOUBLE_CLICK, lambda e: dbls.append(1))
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()

        runner.click(20, 16)
        runner.click(20, 16)
        assert len(dbls) == 1
