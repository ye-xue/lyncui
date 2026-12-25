"""Phase 3.6: 多窗口浮层 / 服务 / 主题 / 焦点隔离（headless）。

覆盖：
- A/B 各自的 Tooltip、Popover、Modal、Message 归属正确，互不串扰
- theme_manager.set_theme() 后两个窗口各重绘一次；关闭 A 后监听器不泄漏
- 焦点与字符输入按窗口隔离；A 的焦点组件不影响 B
"""

import pytest

from lyncui import App, Column, Text
from lyncui.platform.headless import HeadlessMessageLoop, HeadlessRenderer, HeadlessRunner
from lyncui.theme import theme_manager
from lyncui.ui import Input, Popover, Tooltip


def _make_window(app, title, child):
    renderer = HeadlessRenderer(width=360, height=240)
    win = app.create_window(
        open=False,
        title=title,
        width=360,
        height=240,
        child=child,
        renderer=renderer,
    )
    runner = HeadlessRunner(win)
    runner.setup()
    app.attach_window(win)
    runner.pump_frame()
    return win, runner


@pytest.fixture
def app():
    app = App(quit_on_last_window_closed=False, message_loop=HeadlessMessageLoop())
    yield app
    app.shutdown()


def test_overlays_and_services_are_isolated_per_window(app):
    tip_a = Tooltip(title="tip-a", child=Text("hover-a"))
    pop_a = Popover(title="pop-a", content="content-a", child=Text("click-a"))
    win_a, runner_a = _make_window(
        app, "A", Column(children=[Text("A"), tip_a, pop_a])
    )
    win_b, runner_b = _make_window(app, "B", Column(children=[Text("B")]))
    dialog_handle = None

    try:
        tip_a.show(10, 10)
        pop_a.open = True
        dialog_handle = win_a.modal.confirm("delete-a")
        win_a.message.info("msg-a", duration=0)
        win_b.message.success("msg-b", duration=0)

        overlays_a = win_a.overlays
        overlays_b = win_b.overlays

        assert tip_a._overlay in overlays_a
        assert pop_a._overlay in overlays_a
        assert dialog_handle.component in overlays_a
        assert win_a.message.view in overlays_a
        assert len(overlays_b) == 1
        assert win_b.message.view in overlays_b
        assert not any(component in overlays_b for component in overlays_a)

        runner_b.pump_frame()
        win_b.animation_manager._process_frame(1 / 60)
        texts_b = runner_b.pump_frame().texts()
        assert "msg-b" in texts_b
        assert "msg-a" not in texts_b
        assert "tip-a" not in texts_b
        assert "content-a" not in texts_b

        runner_a.pump_frame()
        win_a.animation_manager._process_frame(1 / 60)
        texts_a = runner_a.pump_frame().texts()
        assert "msg-a" in texts_a
        assert "tip-a" in texts_a
        assert "msg-b" not in texts_a

        # 关闭 A：B 的浮层/消息不受影响
        win_a.close()
        assert not any(component in win_b.overlays for component in overlays_a)
        assert win_b.message.view in win_b.overlays
        assert "msg-b" in runner_b.pump_frame().texts()
    finally:
        if dialog_handle is not None and dialog_handle.is_adopted:
            dialog_handle.dispose()
        for runner in (runner_a, runner_b):
            runner.teardown()


def test_theme_change_repaints_both_windows_and_closing_one_removes_listener(app, monkeypatch):
    win_a, runner_a = _make_window(app, "A", Text("A"))
    win_b, runner_b = _make_window(app, "B", Text("B"))
    repaints = {"a": 0, "b": 0}

    def counting_repaint(window, key):
        original = window.request_repaint

        def wrapper(*args, **kwargs):
            repaints[key] += 1
            return original(*args, **kwargs)

        return wrapper

    monkeypatch.setattr(win_a, "request_repaint", counting_repaint(win_a, "a"))
    monkeypatch.setattr(win_b, "request_repaint", counting_repaint(win_b, "b"))
    original_theme = theme_manager.current_theme.name

    try:
        assert win_a._on_theme_changed in theme_manager._listeners
        assert win_b._on_theme_changed in theme_manager._listeners

        next_name = "dark" if original_theme == "light" else "light"
        theme_manager.set_theme(next_name)

        assert repaints == {"a": 1, "b": 1}

        win_a.close()
        assert win_a._on_theme_changed not in theme_manager._listeners
        assert win_b._on_theme_changed in theme_manager._listeners

        theme_manager.set_theme(original_theme)
        assert repaints["a"] == 1
        assert repaints["b"] == 2
    finally:
        theme_manager.set_theme(original_theme)
        runner_a.teardown()
        runner_b.teardown()


def test_focus_and_char_input_are_isolated_per_window(app):
    input_a = Input(placeholder="A")
    input_b = Input(placeholder="B")
    win_a, runner_a = _make_window(app, "A", Column(children=[input_a]))
    win_b, runner_b = _make_window(app, "B", Column(children=[input_b]))

    try:
        win_a.focus_manager.request_focus(input_a)
        assert win_a.focus_manager.get_focused_component() is input_a
        assert win_b.focus_manager.get_focused_component() is None

        runner_a.type_text("hi")
        assert input_a.value == "hi"
        assert win_b.focus_manager.get_focused_component() is None

        runner_b.type_text("x")
        assert input_b.value == ""
        assert input_a.value == "hi"

        win_b.focus_manager.request_focus(input_b)
        runner_b.type_text("yo")
        assert input_b.value == "yo"
        assert input_a.value == "hi"
        assert win_a.focus_manager.get_focused_component() is input_a
    finally:
        runner_a.teardown()
        runner_b.teardown()
