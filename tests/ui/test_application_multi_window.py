"""App 多窗口生命周期与归属测试（headless）

覆盖：
- 两个窗口共享 App.event_loop，但焦点/服务/渲染器独立
- 关闭非最后窗口不影响其他窗口；最后窗口关闭才停止循环
- quit_on_last_window_closed=False 的驻留模式
- 组件归属由树解析，跨窗口 reparent 报错
- active window 关闭后按 MRU 回退
- 托盘激活恢复最小化窗口
- shutdown 后 API 守卫与单活动 App 约束
"""

import pytest

from tiny_gui import App, Column, Text, Window
from tiny_gui.core import get_active_window
from tiny_gui.platform.headless import HeadlessAppRunner, HeadlessMessageLoop, HeadlessRunner


def _make_app(quit_on_last=True):
    return App(quit_on_last_window_closed=quit_on_last, message_loop=HeadlessMessageLoop())


def _attach_window(app, title):
    win = app.create_window(
        open=False,
        title=title,
        width=240,
        height=160,
        child=Column(children=[Text(title)]),
    )
    runner = HeadlessRunner(win)
    runner.setup()
    app.attach_window(win)
    runner.pump_frame()
    return win, runner


def test_two_windows_share_loop_and_close_one_keeps_other():
    app = _make_app()
    win_a, runner_a = _attach_window(app, "A")
    win_b, runner_b = _attach_window(app, "B")

    try:
        assert app.windows == (win_a, win_b)
        assert win_a.event_loop is app.event_loop
        assert win_b.event_loop is app.event_loop
        assert app.active_window is win_a

        win_b.close()

        assert app.windows == (win_a,)
        assert not win_b.is_open
        assert win_a.is_open
        assert app.active_window is win_a
        assert app._message_loop.is_stopped is False
        assert "A" in runner_a.pump_frame().texts()
    finally:
        runner_a.teardown()
        runner_b.teardown()
        app.shutdown()


def test_cross_window_overlay_adopt_rejected():
    """A 窗已采用的浮层不得被 B 窗宿主 adopt（§24 跨窗口 reparent 守卫）"""
    from tiny_gui.ui import Container

    app = _make_app()
    win_a, runner_a = _attach_window(app, "A")
    win_b, runner_b = _attach_window(app, "B")

    try:
        panel = Container(width=80, height=60)
        win_a.show_overlay(panel, layer="popover")
        runner_a.pump_frame()

        with pytest.raises(ValueError, match="across windows"):
            win_b.overlay_host.adopt(panel)
    finally:
        runner_a.teardown()
        runner_b.teardown()
        app.shutdown()


def test_last_window_close_stops_loop_once():
    app = _make_app()
    win_a, runner_a = _attach_window(app, "A")
    loop = app._message_loop

    try:
        win_a.close()

        assert app.windows == ()
        assert app._shutdown_done is True
        assert loop.is_stopped is True
    finally:
        runner_a.teardown()
        app.shutdown()


def test_on_window_destroy_fires_once_on_close_and_late_destroy():
    calls = []
    app = _make_app()
    win, runner = _attach_window(app, "A")
    win.on_window_destroy = lambda: calls.append("destroyed")

    try:
        win.close()
        assert calls == ["destroyed"]

        # 平台 WM_DESTROY 迟到（事件队列已不再处理）时不得重复触发
        win._on_destroy()
        assert calls == ["destroyed"]
    finally:
        runner.teardown()
        app.shutdown()


def test_on_window_destroy_fires_on_app_quit():
    calls = []
    app = _make_app()
    win, runner = _attach_window(app, "A")
    win.on_window_destroy = lambda: calls.append("destroyed")

    try:
        app.quit()
        assert calls == ["destroyed"]
    finally:
        runner.teardown()
        app.shutdown()


def test_quit_on_last_window_closed_false_keeps_app_alive():
    app = _make_app(quit_on_last=False)
    win_a, runner_a = _attach_window(app, "A")
    win_b, runner_b = _attach_window(app, "B")

    try:
        win_b.close()
        win_a.close()

        assert app.windows == ()
        assert app._shutdown_done is False
        assert app._message_loop.is_stopped is False

        app.quit()
        assert app._shutdown_done is True
        assert app._message_loop.is_stopped is True
    finally:
        runner_a.teardown()
        runner_b.teardown()
        app.shutdown()


def test_app_quit_closes_all_windows():
    app = _make_app()
    win_a, runner_a = _attach_window(app, "A")
    win_b, runner_b = _attach_window(app, "B")

    try:
        app.quit()
        assert win_a._closed is True
        assert win_b._closed is True
        assert app.windows == ()
        assert app._shutdown_done is True
    finally:
        runner_a.teardown()
        runner_b.teardown()


def test_component_attribution_is_tree_based():
    app = _make_app()
    win_a, runner_a = _attach_window(app, "A")
    win_b, runner_b = _attach_window(app, "B")
    text_a = win_a.find_component_at(1, 1)
    text_b = win_b.find_component_at(1, 1)

    try:
        assert text_a is not None and text_a.get_root_window() is win_a
        assert text_b is not None and text_b.get_root_window() is win_b
        assert text_a.renderer is win_a.renderer
        assert text_b.renderer is win_b.renderer
    finally:
        runner_a.teardown()
        runner_b.teardown()
        app.shutdown()


def test_cross_window_reparent_raises():
    app = _make_app()
    win_a, runner_a = _attach_window(app, "A")
    win_b, runner_b = _attach_window(app, "B")
    child = Text("moved")
    win_a.add_child(child)

    try:
        with pytest.raises(ValueError, match="across windows"):
            win_b.add_child(child)
    finally:
        runner_a.teardown()
        runner_b.teardown()
        app.shutdown()


def test_cross_window_adopt_raises_without_mutation():
    app = _make_app()
    win_a, runner_a = _attach_window(app, "A")
    win_b, runner_b = _attach_window(app, "B")
    child = Text("owned-by-A")
    win_a.add_child(child)

    try:
        with pytest.raises(ValueError, match="across windows"):
            win_b.overlay_host.adopt(child, layer="popover")

        # 预检先于 detach：源窗口树与归属保持不变
        assert child.get_root_window() is win_a
        assert child in win_a.children

        with pytest.raises(ValueError, match="another window"):
            win_b.show_overlay(child, layer="popover")
    finally:
        runner_a.teardown()
        runner_b.teardown()
        app.shutdown()


def test_standalone_window_does_not_steal_active_window():
    app = _make_app()
    win_a, runner_a = _attach_window(app, "A")

    solo = Window(title="solo", width=120, height=80)
    try:
        # 未登记到 App 的窗口不参与应用级命令目标（active window / MRU）
        assert get_active_window() is win_a
        assert app.active_window is win_a
    finally:
        solo.close()
        runner_a.teardown()
        app.shutdown()


def test_headless_app_runner_smoke():
    with HeadlessAppRunner() as runner:
        win_a = runner.create_window(title="A", width=220, height=140, child=Text("A"))
        win_b = runner.create_window(title="B", width=220, height=140, child=Text("B"))

        assert runner.app.windows == (win_a, win_b)
        assert "A" in runner.pump_frame(win_a).texts()
        assert runner.pump_once() is True


def test_attach_window_rejects_pending_tasks_on_foreign_loop():
    from tiny_gui.core import EventLoop

    app = _make_app()
    win = app.create_window(open=False, title="foreign", width=100, height=100)
    win.event_loop = EventLoop()
    win.event_loop.post_event(lambda: None)

    with pytest.raises(ValueError, match="pending tasks"):
        app.attach_window(win)

    win.close()
    app.shutdown()


def test_create_window_opens_and_closes_without_process_loop(monkeypatch):
    import tiny_gui.ui.window.window as window_mod
    class FakePlatformWindow:
        _next_handle = 9000

        def __init__(self, *args, **kwargs):
            FakePlatformWindow._next_handle += 1
            self.handle = FakePlatformWindow._next_handle
            self.show_calls = 0
            self.destroy_calls = 0
            self.root = None

        def register_root_component(self, component):
            self.root = component

        def set_icon(self, icon, width=0, height=0):
            return True

        def set_title_bar_visible(self, visible):
            pass

        def set_corner_radius(self, radius):
            pass

        def set_position(self, x, y):
            self.position = (x, y)

        def show(self):
            self.show_calls += 1

        def destroy(self):
            self.destroy_calls += 1

    monkeypatch.setattr(window_mod, "PlatformWindow", lambda *a, **k: FakePlatformWindow())
    app = _make_app()

    win_a = app.create_window(title="A", width=120, height=80)
    win_b = app.create_window(title="B", width=120, height=80)

    try:
        assert app.windows == (win_a, win_b)
        assert win_a.is_open and win_b.is_open
        assert win_a._platform_window.show_calls == 1

        win_a.close()
        assert app.windows == (win_b,)
        assert app.active_window is win_b

        win_b.close()
        assert app.windows == ()
        assert app._shutdown_done is True
    finally:
        app.shutdown()


# ==================== active window（MRU）====================


def test_active_window_uses_mru_after_close():
    app = _make_app(quit_on_last=False)
    win_a, runner_a = _attach_window(app, "A")
    win_b, runner_b = _attach_window(app, "B")
    win_c, runner_c = _attach_window(app, "C")

    try:
        app._set_active_window(win_b)
        assert app.active_window is win_b

        win_b.close()

        assert app.active_window is win_a
        assert get_active_window() is win_a
    finally:
        for runner in (runner_a, runner_b, runner_c):
            runner.teardown()
        app.shutdown()


def test_closing_non_active_window_keeps_active():
    app = _make_app(quit_on_last=False)
    win_a, runner_a = _attach_window(app, "A")
    win_b, runner_b = _attach_window(app, "B")

    try:
        app._set_active_window(win_b)
        win_a.close()

        assert app.active_window is win_b
    finally:
        runner_a.teardown()
        runner_b.teardown()
        app.shutdown()


def test_active_window_cleared_when_all_windows_close():
    app = _make_app(quit_on_last=False)
    win_a, runner_a = _attach_window(app, "A")
    win_b, runner_b = _attach_window(app, "B")

    try:
        win_a.close()
        win_b.close()

        assert app.active_window is None
        assert get_active_window() is None
    finally:
        runner_a.teardown()
        runner_b.teardown()
        app.shutdown()


# ==================== 托盘激活 ====================


def test_tray_activation_restores_minimized_window():
    app = _make_app()
    win, runner = _attach_window(app, "A")

    try:
        win.minimize()
        assert win.is_minimized() is True

        start = len(runner.headless_window.calls)
        app._activate_window(win)
        methods = [call["method"] for call in runner.headless_window.calls[start:]]

        assert methods.index("restore") < methods.index("show") < methods.index("focus")
        assert win.is_minimized() is False
        assert win.is_visible() is True
    finally:
        runner.teardown()
        app.shutdown()


def test_tray_activation_restores_minimized_window_hidden_to_tray():
    app = _make_app(quit_on_last=False)
    win, runner = _attach_window(app, "A")

    try:
        win.hide_to_tray()
        win.minimize()
        assert win.is_hidden_to_tray() is True
        assert win.is_minimized() is True

        start = len(runner.headless_window.calls)
        app._activate_window(win)
        methods = [call["method"] for call in runner.headless_window.calls[start:]]

        assert methods.index("restore") < methods.index("show") < methods.index("focus")
        assert win.is_minimized() is False
        assert win.is_hidden_to_tray() is False
        assert win.is_visible() is True
    finally:
        runner.teardown()
        app.shutdown()


# ==================== shutdown 守卫 / 单活动 App ====================


def test_app_rejects_api_after_shutdown():
    app = _make_app()
    win, runner = _attach_window(app, "A")
    win.close()
    assert app.is_shutdown is True

    try:
        with pytest.raises(RuntimeError, match="shut down"):
            app.create_window(title="B")
        with pytest.raises(RuntimeError, match="shut down"):
            app.attach_window(win)
        with pytest.raises(RuntimeError, match="shut down"):
            app.bind_tray()
        with pytest.raises(RuntimeError, match="shut down"):
            app.show_tray()
        with pytest.raises(RuntimeError, match="shut down"):
            app.hide_tray()
    finally:
        runner.teardown()


def test_second_active_app_is_rejected():
    app = _make_app(quit_on_last=False)

    try:
        with pytest.raises(RuntimeError, match="Multiple active App"):
            App(message_loop=HeadlessMessageLoop())
    finally:
        app.shutdown()

    # 前一个 App shutdown 后允许创建新 App
    second = App(message_loop=HeadlessMessageLoop())
    second.shutdown()


# ==================== close_all 退出语义 ====================


def test_close_all_while_running_stops_loop_when_last_window_closed():
    app = _make_app()
    win, runner = _attach_window(app, "A")

    try:
        app.event_loop.post_event(app.close_all)
        code = app.run()

        assert code == 0
        assert win._closed is True
        assert app.windows == ()
        assert app.is_shutdown is True
        assert app._message_loop.is_stopped is True
    finally:
        runner.teardown()


def test_close_all_while_running_keeps_loop_when_quit_disabled():
    app = _make_app(quit_on_last=False)
    win, runner = _attach_window(app, "A")
    after_close_all = []

    try:
        app.event_loop.post_event(app.close_all)
        app.event_loop.post_event(lambda: (after_close_all.append(len(app.windows)), app.quit()))
        app.run()

        assert after_close_all == [0]
        assert win._closed is True
        assert app.is_shutdown is True
    finally:
        runner.teardown()


# ==================== 窗口位置 ====================


class _PositionRecordingPlatformWindow:
    instances = []

    def __init__(self, *args, **kwargs):
        self.handle = len(_PositionRecordingPlatformWindow.instances) + 9500
        self.position = None
        self.spec = kwargs.get("spec")
        self.show_calls = 0
        self.destroy_calls = 0
        _PositionRecordingPlatformWindow.instances.append(self)

    def register_root_component(self, component):
        pass

    def set_icon(self, icon, width=0, height=0):
        return True

    def set_title_bar_visible(self, visible):
        pass

    def set_corner_radius(self, radius):
        pass

    def set_position(self, x, y):
        self.position = (x, y)

    def show(self):
        self.show_calls += 1

    def destroy(self):
        self.destroy_calls += 1


def test_create_window_cascades_positions_and_honors_explicit_xy(monkeypatch):
    import tiny_gui.ui.window.window as window_mod

    _PositionRecordingPlatformWindow.instances = []
    monkeypatch.setattr(
        window_mod,
        "PlatformWindow",
        lambda *a, **k: _PositionRecordingPlatformWindow(*a, **k),
    )
    app = _make_app(quit_on_last=False)

    try:
        win_a = app.create_window(title="A", width=120, height=80)
        win_b = app.create_window(title="B", width=120, height=80)
        win_c = app.create_window(title="C", width=120, height=80, x=400, y=300)

        instances = _PositionRecordingPlatformWindow.instances
        assert (instances[0].spec.x, instances[0].spec.y) == (100, 100)
        assert (instances[1].spec.x, instances[1].spec.y) == (130, 130)
        assert (instances[2].spec.x, instances[2].spec.y) == (400, 300)
        assert instances[0].position is None

        assert win_a.is_open and win_b.is_open and win_c.is_open
    finally:
        app.shutdown()
