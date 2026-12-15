"""App 级前后台生命周期事件归属与多窗口去重测试。"""

from tiny_gui import App, Text
from tiny_gui.core.events import EventType, WindowEvent, WindowInputEvent
from tiny_gui.platform.headless import HeadlessMessageLoop, HeadlessRunner


def _app_event(event_type):
    return WindowInputEvent(event_type, WindowEvent())


def _attach(app, title, **window_kwargs):
    win = app.create_window(
        open=False,
        title=title,
        width=160,
        height=120,
        child=Text(title),
        **window_kwargs,
    )
    runner = HeadlessRunner(win)
    runner.setup()
    app.attach_window(win)
    return win, runner


def test_app_foreground_background_deduplicated_across_windows():
    calls = []
    app = App(
        quit_on_last_window_closed=False,
        message_loop=HeadlessMessageLoop(),
        on_app_foreground=lambda: calls.append("app_fg"),
        on_app_background=lambda: calls.append("app_bg"),
    )
    win_a, runner_a = _attach(
        app,
        "A",
        on_app_foreground=lambda: calls.append("a_fg"),
        on_app_background=lambda: calls.append("a_bg"),
    )
    win_b, runner_b = _attach(
        app,
        "B",
        on_app_foreground=lambda: calls.append("b_fg"),
        on_app_background=lambda: calls.append("b_bg"),
    )
    try:
        assert app.is_foreground is False

        win_a.handle_event(_app_event(EventType.APP_FOREGROUND))
        assert app.is_foreground is True
        assert calls == ["app_fg", "a_fg", "b_fg"]

        # 平台可能向每个窗口各发一次 WM_ACTIVATEAPP：重复事件不再触发回调
        calls.clear()
        win_b.handle_event(_app_event(EventType.APP_FOREGROUND))
        assert calls == []

        win_b.handle_event(_app_event(EventType.APP_BACKGROUND))
        assert app.is_foreground is False
        assert calls == ["app_bg", "a_bg", "b_bg"]

        calls.clear()
        win_a.handle_event(_app_event(EventType.APP_BACKGROUND))
        assert calls == []
    finally:
        runner_a.teardown()
        runner_b.teardown()
        app.shutdown()


def test_app_foreground_does_not_change_active_window():
    app = App(quit_on_last_window_closed=False, message_loop=HeadlessMessageLoop())
    win_a, runner_a = _attach(app, "A")
    win_b, runner_b = _attach(app, "B")
    try:
        app._set_active_window(win_a)
        win_b.handle_event(_app_event(EventType.APP_FOREGROUND))
        assert app.is_foreground is True
        assert app.active_window is win_a
    finally:
        runner_a.teardown()
        runner_b.teardown()
        app.shutdown()


def test_initial_background_is_not_a_transition():
    calls = []
    app = App(
        quit_on_last_window_closed=False,
        message_loop=HeadlessMessageLoop(),
        on_app_background=lambda: calls.append("app_bg"),
    )
    win, runner = _attach(app, "A", on_app_background=lambda: calls.append("win_bg"))
    try:
        win.handle_event(_app_event(EventType.APP_BACKGROUND))
        assert calls == []
        assert app.is_foreground is False
    finally:
        runner.teardown()
        app.shutdown()


def test_app_lifecycle_callback_exception_does_not_block_windows(monkeypatch):
    import tiny_gui.ui.application as app_mod

    monkeypatch.setattr(app_mod.logger, "exception", lambda *args, **kwargs: None)
    calls = []
    app = App(
        quit_on_last_window_closed=False,
        message_loop=HeadlessMessageLoop(),
        on_app_foreground=lambda: (_ for _ in ()).throw(RuntimeError("app boom")),
    )
    win, runner = _attach(app, "A", on_app_foreground=lambda: calls.append("win_fg"))
    try:
        win.handle_event(_app_event(EventType.APP_FOREGROUND))
        assert calls == ["win_fg"]
        assert app.is_foreground is True
    finally:
        runner.teardown()
        app.shutdown()
