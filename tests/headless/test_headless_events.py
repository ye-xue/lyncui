"""事件分发测试

验证 ``HeadlessRunner`` 的事件分发 API 正确驱动 ``Window.handle_event``：
- ``click()`` 派发 MOUSE_DOWN + MOUSE_UP，触发目标组件的 CLICK
- ``dispatch_mouse()`` 支持不同按键与修饰键
- ``dispatch_key()`` / ``press_key()`` 派发键盘事件
- ``dispatch_char()`` / ``type_text()`` 派发字符输入（Input 组件接收）
- ``move_mouse()`` 派发 MOUSE_MOVE（及衍生 ENTER/LEAVE）
- ``double_click()`` 派发双击序列
- ``resize()`` / ``set_dpi_scale()`` 派发窗口事件
- 未 setup 即调用分发方法应抛 RuntimeError

设计说明：
- 鼠标/键盘原始事件分发用 ``win.handle_event`` spy 断言——我们测试的是
  HeadlessRunner 是否正确构造并投递事件到 Window，而非组件系统本身。
- 高层交互（Button.on_click / Input.value）用真实组件端到端验证。
"""

import pytest

from lyncui.core.events import EventType
from lyncui.platform.headless import HeadlessRunner
from lyncui.ui import Button, Input, Text, Window

# ==================== 测试辅助 ====================


def _spy_window_events(win):
    """在 ``win.handle_event`` 上挂 spy，返回 ``(spy, captured)``。

    ``captured`` 是到达 Window 的事件列表，每项 ``{"type": EventType, "event": event}``。
    """
    captured = []
    original = win.handle_event

    def spy(event):
        captured.append(event)
        return original(event)

    win.handle_event = spy
    return spy, captured


# ==================== click / dispatch_mouse ====================


class TestMouseClick:
    def test_button_on_click_fires(self, headless_runner):
        clicks = []
        btn = Button("Click Me", on_click=lambda e=None: clicks.append(1))
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(50, 20)
        assert len(clicks) == 1

    def test_click_outside_button_does_not_fire(self, headless_runner):
        clicks = []
        btn = Button("Click Me", on_click=lambda e=None: clicks.append(1))
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(390, 290)
        assert len(clicks) == 0

    def test_dispatch_mouse_down_and_up(self, headless_runner):
        """click() 等价于 MOUSE_DOWN + MOUSE_UP 两步。"""
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        _, captured = _spy_window_events(win)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 50, 20)
        runner.dispatch_mouse(EventType.MOUSE_UP, 50, 20)
        types = [e.type for e in captured]
        assert EventType.MOUSE_DOWN in types
        assert EventType.MOUSE_UP in types

    def test_right_button_dispatch(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        _, captured = _spy_window_events(win)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 50, 20, button="right")
        downs = [e for e in captured if e.type == EventType.MOUSE_DOWN]
        assert len(downs) == 1
        assert downs[0].mouse.button == "right"

    def test_modifier_keys_in_mouse_event(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        _, captured = _spy_window_events(win)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 50, 20, shift=True, ctrl=True)
        downs = [e for e in captured if e.type == EventType.MOUSE_DOWN]
        assert len(downs) == 1
        assert downs[0].mouse.shift is True
        assert downs[0].mouse.ctrl is True

    def test_mouse_coordinates_preserved(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        _, captured = _spy_window_events(win)
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 123, 45)
        downs = [e for e in captured if e.type == EventType.MOUSE_DOWN]
        assert len(downs) == 1
        assert downs[0].mouse.x == 123
        assert downs[0].mouse.y == 45

    def test_wheel_delta_in_event(self, headless_runner):
        """dispatch_mouse 的 wheel_delta 传到事件 data。"""
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        _, captured = _spy_window_events(win)
        runner.dispatch_mouse(EventType.MOUSE_WHEEL, 50, 20, wheel_delta=120)
        wheels = [e for e in captured if e.type == EventType.MOUSE_WHEEL]
        assert len(wheels) == 1
        assert wheels[0].mouse.wheel_delta == 120


# ==================== move_mouse ====================


class TestMouseMove:
    def test_move_mouse_dispatches_move_event(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        _, captured = _spy_window_events(win)
        runner.move_mouse(50, 20)
        moves = [e for e in captured if e.type == EventType.MOUSE_MOVE]
        assert len(moves) >= 1
        assert moves[0].mouse.x == 50
        assert moves[0].mouse.y == 20

    def test_move_mouse_multiple_positions(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        _, captured = _spy_window_events(win)
        runner.move_mouse(10, 10)
        runner.move_mouse(100, 50)
        runner.move_mouse(200, 200)
        moves = [e for e in captured if e.type == EventType.MOUSE_MOVE]
        assert len(moves) >= 3


# ==================== double_click ====================


class TestDoubleClick:
    def test_double_click_dispatches_two_click_sequences(self, headless_runner):
        """double_click = 两次 click，共 4 个 MOUSE_DOWN/UP 事件。"""
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        _, captured = _spy_window_events(win)
        runner.double_click(50, 20)
        downs = [e for e in captured if e.type == EventType.MOUSE_DOWN]
        ups = [e for e in captured if e.type == EventType.MOUSE_UP]
        assert len(downs) == 2
        assert len(ups) == 2

    def test_double_click_fires_double_click_event(self, headless_runner):
        """double_click 应触发 Window 合成 MOUSE_DOUBLE_CLICK 事件。

        注意：合成的 CLICK/DOUBLE_CLICK 经 ``_dispatch_event`` 直接派发到目标，
        不经过 ``Window.handle_event``，故在目标组件上用 ``on()`` 注册回调断言。
        点击位置须在 Button 命中区内（Button("Double") 宽约 90px，中心 (20,16) 命中）。
        """
        dbls = []
        btn = Button("Double")
        btn.on(EventType.MOUSE_DOUBLE_CLICK, lambda e: dbls.append(1))
        win = Window(title="T", width=400, height=300, child=btn)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.double_click(20, 16)
        assert len(dbls) >= 1


# ==================== dispatch_key / press_key ====================


class TestKeyEvents:
    def test_dispatch_key_reaches_window(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        _, captured = _spy_window_events(win)
        runner.dispatch_key(EventType.KEY_DOWN, key_code=65)
        runner.dispatch_key(EventType.KEY_UP, key_code=65)
        types = [e.type for e in captured]
        assert EventType.KEY_DOWN in types
        assert EventType.KEY_UP in types

    def test_press_key_dispatches_down_then_up(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        _, captured = _spy_window_events(win)
        runner.press_key(13)  # Enter
        downs = [e for e in captured if e.type == EventType.KEY_DOWN]
        ups = [e for e in captured if e.type == EventType.KEY_UP]
        assert len(downs) == 1
        assert len(ups) == 1

    def test_key_modifier_flags(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        _, captured = _spy_window_events(win)
        runner.dispatch_key(EventType.KEY_DOWN, key_code=65, ctrl=True, shift=True, alt=True)
        downs = [e for e in captured if e.type == EventType.KEY_DOWN]
        assert len(downs) == 1
        kd = downs[0].key
        assert (kd.ctrl, kd.shift, kd.alt) == (True, True, True)

    def test_key_code_preserved(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        _, captured = _spy_window_events(win)
        runner.dispatch_key(EventType.KEY_DOWN, key_code=27)  # Escape
        downs = [e for e in captured if e.type == EventType.KEY_DOWN]
        assert downs[0].key.key_code == 27

    def test_key_char_passed_through(self, headless_runner):
        """dispatch_key 的 char 参数传到事件 key data。"""
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        _, captured = _spy_window_events(win)
        runner.dispatch_key(EventType.KEY_DOWN, key_code=65, char="a")
        downs = [e for e in captured if e.type == EventType.KEY_DOWN]
        assert downs[0].key.char == "a"

    def test_key_up_reaches_focused_component(self, headless_runner):
        """KEY_UP 应派发到聚焦组件（与 KEY_DOWN 同一路径；回归：曾整体丢失）"""
        inp = Input()
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(50, 15)
        received = []
        inp.on(EventType.KEY_UP, lambda e: received.append(e.key.key_code))
        runner.dispatch_key(EventType.KEY_UP, key_code=65)
        assert received == [65]

    def test_key_up_without_focus_falls_back_to_tree(self, headless_runner):
        """无聚焦组件时 KEY_UP 与 KEY_DOWN 一致：树遍历命中即停"""
        received = []
        target = Text("hi")
        target.on(EventType.KEY_UP, lambda e: received.append(1))
        win = Window(title="T", width=400, height=300, child=target)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.dispatch_key(EventType.KEY_UP, key_code=27)
        assert received == [1]


# ==================== dispatch_char / type_text ====================


class TestCharInput:
    def test_type_text_updates_input_text(self, headless_runner):
        inp = Input(placeholder="type here")
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(50, 15)
        runner.type_text("hello")
        assert inp.value == "hello"

    def test_dispatch_char_single_char(self, headless_runner):
        inp = Input()
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(50, 15)
        runner.dispatch_char("A")
        assert inp.value == "A"

    def test_dispatch_char_empty_is_noop(self, headless_runner):
        inp = Input()
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(50, 15)
        runner.dispatch_char("")
        assert inp.value == ""

    def test_type_text_cjk(self, headless_runner):
        inp = Input()
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(50, 15)
        runner.type_text("你好")
        assert inp.value == "你好"

    def test_type_text_appends_to_existing(self, headless_runner):
        inp = Input(value="pre")
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(50, 15)
        runner.type_text("fix")
        assert inp.value == "prefix"

    def test_input_without_focus_does_not_receive_char(self, headless_runner):
        """未聚焦的 Input 不应接收字符输入。"""
        inp = Input()
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.type_text("hello")
        assert inp.value == ""

    def test_backspace_via_press_key(self, headless_runner):
        """Input 聚焦后按 Backspace 删除字符。"""
        inp = Input(value="hello")
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()
        runner.click(50, 15)
        runner.press_key(8)  # VK_BACK
        assert inp.value == "hell"


# ==================== resize / set_dpi_scale ====================


class TestWindowEvents:
    def test_resize_updates_window_dimensions(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        runner.pump_frame()
        runner.resize(500, 400)
        assert win.width == 500
        assert win.height == 400
        ctx = runner.pump_frame()
        assert ctx is not None

    def test_resize_triggers_on_resize_callback(self, headless_runner):
        calls = []
        win = Window(
            title="T", width=400, height=300, child=Text("hi"),
            on_resize=lambda nw, nh, ow, oh: calls.append((nw, nh, ow, oh)),
        )
        runner = headless_runner(win)
        runner.pump_frame()
        runner.resize(500, 400)
        assert len(calls) >= 1
        nw, nh, ow, oh = calls[0]
        assert (nw, nh) == (500, 400)
        assert (ow, oh) == (400, 300)

    def test_set_dpi_scale_dispatches_dpi_changed(self, headless_runner):
        dpi_calls = []
        win = Window(
            title="T", width=400, height=300, child=Text("hi"),
            on_dpi_changed=lambda old, new, scale: dpi_calls.append((old, new, scale)),
        )
        runner = headless_runner(win, dpi_scale=1.0)
        runner.pump_frame()
        runner.set_dpi_scale(2.0)
        assert len(dpi_calls) >= 1
        old, new, scale = dpi_calls[0]
        assert old == 96
        assert new == 192
        assert abs(scale - 2.0) < 0.01

    def test_set_dpi_scale_propagates_to_window_renderer_context(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win, dpi_scale=1.0)
        runner.pump_frame()

        assert runner.headless_window.get_size() == (400, 300)
        assert runner.headless_renderer.get_client_rect(win.hwnd).width == 400

        runner.set_dpi_scale(2.0)

        # runner → window → renderer → context
        assert runner.headless_window.get_dpi_scale() == 2.0
        assert runner.headless_window.get_size() == (800, 600)
        assert runner.headless_renderer.dpi_scale == 2.0
        assert runner.context.dpi_scale == 2.0
        assert runner.headless_renderer.get_client_rect(win.hwnd).width == 800

        # 逻辑布局尺寸保持稳定（物理尺寸翻倍、逻辑不变）
        runner.pump_frame()
        assert (win.width, win.height) == (400, 300)

    def test_resize_to_same_size_is_noop(self, headless_runner):
        calls = []
        win = Window(
            title="T", width=400, height=300, child=Text("hi"),
            on_resize=lambda nw, nh, ow, oh: calls.append((nw, nh, ow, oh)),
        )
        runner = headless_runner(win)
        runner.pump_frame()
        runner.resize(400, 300)
        assert len(calls) == 0


# ==================== 未 setup 即调用分发方法 ====================


class TestRequiresSetup:
    def test_pump_frame_before_setup_raises(self):
        win = Window(title="T", width=100, height=100)
        runner = HeadlessRunner(win)
        with pytest.raises(RuntimeError, match="setup"):
            runner.pump_frame()

    def test_dispatch_mouse_before_setup_raises(self):
        win = Window(title="T", width=100, height=100)
        runner = HeadlessRunner(win)
        with pytest.raises(RuntimeError, match="setup"):
            runner.dispatch_mouse(EventType.MOUSE_DOWN, 0, 0)

    def test_dispatch_key_before_setup_raises(self):
        win = Window(title="T", width=100, height=100)
        runner = HeadlessRunner(win)
        with pytest.raises(RuntimeError, match="setup"):
            runner.dispatch_key(EventType.KEY_DOWN, 65)

    def test_dispatch_char_before_setup_raises(self):
        win = Window(title="T", width=100, height=100)
        runner = HeadlessRunner(win)
        with pytest.raises(RuntimeError, match="setup"):
            runner.dispatch_char("x")

    def test_resize_before_setup_raises(self):
        win = Window(title="T", width=100, height=100)
        runner = HeadlessRunner(win)
        with pytest.raises(RuntimeError, match="setup"):
            runner.resize(200, 200)

    def test_set_dpi_scale_before_setup_raises(self):
        win = Window(title="T", width=100, height=100)
        runner = HeadlessRunner(win)
        with pytest.raises(RuntimeError, match="setup"):
            runner.set_dpi_scale(2.0)


# ==================== 上下文管理器协议 ====================


class TestContextManager:
    def test_with_block_auto_setup_and_teardown(self):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        with HeadlessRunner(win) as runner:
            ctx = runner.pump_frame()
            assert "hi" in ctx.texts()
            assert runner._setup_done is True
        assert runner._setup_done is False

    def test_with_block_does_not_swallow_exception(self):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        with pytest.raises(ValueError, match="boom"):
            with HeadlessRunner(win) as runner:
                runner.pump_frame()
                raise ValueError("boom")


# ==================== setup 幂等性 ====================


class TestSetupIdempotency:
    def test_setup_called_twice_returns_same_renderer(self, headless_runner):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = headless_runner(win)
        r1 = runner.setup()
        r2 = runner.setup()
        assert r1 is r2

    def test_teardown_idempotent(self):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = HeadlessRunner(win)
        runner.setup()
        runner.teardown()
        runner.teardown()

    def test_re_setup_after_teardown(self):
        win = Window(title="T", width=400, height=300, child=Text("hi"))
        runner = HeadlessRunner(win)
        runner.setup()
        runner.teardown()
        r = runner.setup()
        assert r is not None
        ctx = runner.pump_frame()
        assert "hi" in ctx.texts()
        runner.teardown()


# ==================== headless_window fixture ====================


class TestHeadlessWindowFixture:
    def test_fixture_yields_window_and_runner(self, headless_window):
        win, runner = headless_window
        assert win is not None
        assert runner is not None
        assert win.width == 400
        assert win.height == 300
        assert runner._setup_done is True

    def test_fixture_allows_pump_frame(self, headless_window):
        win, runner = headless_window
        win.add_child(Text("from fixture"))
        ctx = runner.pump_frame()
        assert "from fixture" in ctx.texts()


# ==================== 空白点击失焦 ====================


class TestBlankClickBlur:
    """回归：点击窗口空白区域应清除组件焦点（与 Web / Element Plus 一致）"""

    def test_blank_click_clears_input_focus(self, headless_runner):
        inp = Input()
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()

        runner.click(50, 16)
        assert win.focus_manager.get_focused() is inp
        assert inp.focused is True

        # Input 为 200x32，点击窗口右下角空白区域
        runner.click(380, 280)
        assert win.focus_manager.get_focused() is None
        assert inp.focused is False

    def test_click_input_keeps_focus(self, headless_runner):
        inp = Input()
        win = Window(title="T", width=400, height=300, child=inp)
        runner = headless_runner(win)
        runner.pump_frame()

        runner.click(50, 16)
        runner.click(80, 16)
        assert win.focus_manager.get_focused() is inp
        assert inp.focused is True
